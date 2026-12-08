from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import get_db_session
from app.main import app
from app.models.conversation import Conversation
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.message import Message
from app.models.message_chunk_source import MessageChunkSource
from app.api import conversations as conversations_service
from app.services.ollama import OllamaError, OllamaTimeoutError
from app.services.rag import RagContext, RetrievedSource


class FakeResult:
    def __init__(self, value: object = None, rows: list[object] | None = None) -> None:
        self.value = value
        self.rows = rows or []

    def scalar_one_or_none(self) -> object:
        return self.value

    def scalar_one(self) -> object:
        return self.value

    def scalars(self) -> FakeResult:
        return self

    def all(self) -> list[object]:
        return self.rows


class MemorySession:
    def __init__(self) -> None:
        self.conversations: dict[UUID, Conversation] = {}
        self.messages: list[Message] = []
        self.chunks: dict[UUID, DocumentChunk] = {}
        self.sources: list[MessageChunkSource] = []
        self.pending: list[object] = []
        self.deleted: Conversation | None = None
        self.fail_queries = False

    async def execute(self, statement: object) -> FakeResult:
        if self.fail_queries:
            raise SQLAlchemyError("simulated database connection failure")

        entity = statement.column_descriptions[0]["entity"]
        criteria = statement._where_criteria

        if entity is Conversation:
            if not criteria:
                conversations = sorted(
                    self.conversations.values(),
                    key=lambda item: (
                        item.updated_at,
                        item.created_at,
                        item.id,
                    ),
                    reverse=True,
                )
                return FakeResult(rows=list(conversations))

            conversation_id = criteria[0].right.value
            conversation = self.conversations.get(conversation_id)
            if conversation is not None and statement._with_options:
                conversation.messages = sorted(
                    (
                        message
                        for message in self.messages
                        if message.conversation_id == conversation_id
                    ),
                    key=lambda message: message.sequence,
                )
            return FakeResult(value=conversation)

        if entity is Message and statement._limit_clause is not None:
            conversation_id = criteria[0].right.value
            messages = sorted(
                (
                    message
                    for message in self.messages
                    if message.conversation_id == conversation_id
                ),
                key=lambda message: message.sequence,
                reverse=True,
            )
            limit = statement._limit_clause
            if limit is not None:
                messages = messages[: limit.value]
            return FakeResult(rows=messages)

        if entity is DocumentChunk:
            return FakeResult(value=None)

        conversation_id = criteria[0].right.value
        max_sequence = max(
            (
                message.sequence
                for message in self.messages
                if message.conversation_id == conversation_id
            ),
            default=0,
        )
        return FakeResult(value=max_sequence)

    def add(self, instance: object) -> None:
        self.pending.append(instance)

    def add_all(self, instances: list[object]) -> None:
        self.pending.extend(instances)

    async def flush(self) -> None:
        now = datetime.now(timezone.utc)
        for instance in self.pending:
            if getattr(instance, "id", None) is None:
                instance.id = uuid4()
            if getattr(instance, "created_at", None) is None:
                instance.created_at = now
            if getattr(instance, "updated_at", None) is None:
                instance.updated_at = now
            if isinstance(instance, MessageChunkSource):
                if instance.message_id is None and instance.message is not None:
                    instance.message_id = instance.message.id
                if instance.chunk is None:
                    instance.chunk = self.chunks.get(instance.chunk_id)

    async def refresh(self, instance: object) -> None:
        return None

    async def commit(self) -> None:
        await self.flush()
        for instance in self.pending:
            if isinstance(instance, Conversation):
                self.conversations[instance.id] = instance
            elif isinstance(instance, Message):
                self.messages.append(instance)
            elif isinstance(instance, MessageChunkSource):
                self.sources.append(instance)
        self.pending.clear()

        if self.deleted is not None:
            conversation_id = self.deleted.id
            self.conversations.pop(conversation_id, None)
            self.messages = [
                message
                for message in self.messages
                if message.conversation_id != conversation_id
            ]
            self.sources = [
                source
                for source in self.sources
                if source.message_id
                in {message.id for message in self.messages}
            ]
            self.deleted = None

    async def rollback(self) -> None:
        self.pending.clear()

    async def get(
        self,
        model: type[Conversation],
        conversation_id: UUID,
    ) -> Conversation | None:
        assert model is Conversation
        return self.conversations.get(conversation_id)

    async def delete(self, instance: Conversation) -> None:
        self.deleted = instance


@pytest.fixture
def api_client() -> Iterator[tuple[TestClient, MemorySession]]:
    session = MemorySession()

    async def override_session() -> Iterator[MemorySession]:
        yield session

    app.dependency_overrides[get_db_session] = override_session
    with TestClient(app) as client:
        yield client, session
    app.dependency_overrides.clear()


def stream_events(response: object) -> list[dict[str, object]]:
    return [
        json.loads(line)
        for line in response.text.splitlines()
        if line.strip()
    ]


def completed_pair(response: object) -> dict[str, object]:
    return next(
        event["data"]
        for event in stream_events(response)
        if event["type"] == "done"
    )


def test_create_and_list_conversations(
    api_client: tuple[TestClient, MemorySession],
) -> None:
    client, session = api_client

    default_response = client.post("/api/v1/conversations", json={})
    titled_response = client.post(
        "/api/v1/conversations",
        json={"title": "  Project notes  "},
    )

    assert default_response.status_code == 201
    assert default_response.json()["title"] == "New conversation"
    assert titled_response.status_code == 201
    assert titled_response.json()["title"] == "Project notes"
    assert len(session.conversations) == 2

    older, newer = list(session.conversations.values())
    older.updated_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    newer.updated_at = older.updated_at + timedelta(minutes=1)

    response = client.get("/api/v1/conversations")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [
        str(newer.id),
        str(older.id),
    ]
    assert set(response.json()[0]) == {
        "id",
        "title",
        "created_at",
        "updated_at",
    }


def test_send_message_persists_both_messages_and_returns_history(
    api_client: tuple[TestClient, MemorySession],
) -> None:
    client, session = api_client
    conversation_response = client.post("/api/v1/conversations", json={})
    conversation_id = conversation_response.json()["id"]

    first_response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": "  First question  "},
    )
    second_response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": "Second question"},
    )

    assert first_response.status_code == 200
    first_events = stream_events(first_response)
    assert first_events[0]["type"] == "token"
    first_pair = completed_pair(first_response)
    assert first_pair["user_message"]["content"] == "First question"
    assert first_pair["assistant_message"]["role"] == "assistant"
    assert "No documents are indexed" in first_pair["assistant_message"]["content"]
    assert second_response.status_code == 200
    assert stream_events(second_response)[-1]["type"] == "done"
    assert [message.sequence for message in session.messages] == [1, 2, 3, 4]

    detail_response = client.get(
        f"/api/v1/conversations/{conversation_id}",
    )

    assert detail_response.status_code == 200
    assert [message["sequence"] for message in detail_response.json()["messages"]] == [
        1,
        2,
        3,
        4,
    ]
    assert detail_response.json()["messages"][0]["content"] == "First question"


def test_send_message_persists_and_returns_retrieved_sources(
    api_client: tuple[TestClient, MemorySession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session = api_client
    conversation_id = client.post(
        "/api/v1/conversations",
        json={},
    ).json()["id"]
    chunk_id = uuid4()
    document = Document(
        id=uuid4(),
        filename="policy.pdf",
        content_type="application/pdf",
        file_size_bytes=100,
        storage_key="policy.pdf",
    )
    session.chunks[chunk_id] = DocumentChunk(
        id=chunk_id,
        document_id=document.id,
        document=document,
        chunk_index=0,
        modality="text",
        content_text="The renewal date is June 1.",
        page_number=4,
        embedding=[0.1] * 1024,
        embedding_model="mxbai-embed-large:latest",
        embedding_dimensions=1024,
    )

    source = RetrievedSource(
        chunk_id=chunk_id,
        filename="policy.pdf",
        page_number=4,
        retrieval_rank=1,
        retrieval_score=0.87,
        content_text="The renewal date is June 1.",
    )

    async def retrieve_with_source(*args: object) -> RagContext:
        return RagContext(
            context_text="The renewal date is June 1.",
            sources=[source],
        )

    async def stream_answer(*args: object):
        yield "The renewal date is June 1."

    monkeypatch.setattr(
        conversations_service,
        "retrieve_context",
        retrieve_with_source,
    )
    monkeypatch.setattr(
        conversations_service,
        "stream_chat_response",
        stream_answer,
    )

    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": "When is the renewal date?"},
    )

    assert response.status_code == 200
    events = stream_events(response)
    assert [event["type"] for event in events] == ["token", "done"]
    pair = completed_pair(response)
    assistant_message = pair["assistant_message"]
    assert assistant_message["content"] == "The renewal date is June 1."
    assert assistant_message["sources"] == [
        {
            "chunk_id": str(chunk_id),
            "filename": "policy.pdf",
            "page_number": 4,
            "retrieval_rank": 1,
            "retrieval_score": 0.87,
        }
    ]
    assert len(session.sources) == 1
    assert session.sources[0].retrieval_rank == 1
    assert session.sources[0].chunk_id == chunk_id

    history = client.get(
        f"/api/v1/conversations/{conversation_id}",
    ).json()["messages"]
    assert history[1]["sources"][0]["filename"] == "policy.pdf"
    assert history[1]["sources"][0]["page_number"] == 4


@pytest.mark.parametrize(
    ("ollama_error", "expected_status"),
    [
        (OllamaError("unavailable"), 503),
        (OllamaTimeoutError("timeout"), 504),
    ],
)
def test_ollama_retrieval_failures_do_not_save_messages(
    api_client: tuple[TestClient, MemorySession],
    monkeypatch: pytest.MonkeyPatch,
    ollama_error: OllamaError,
    expected_status: int,
) -> None:
    client, session = api_client
    conversation_id = client.post(
        "/api/v1/conversations",
        json={},
    ).json()["id"]

    async def fail_retrieval(*args: object) -> RagContext:
        raise ollama_error

    monkeypatch.setattr(
        conversations_service,
        "retrieve_context",
        fail_retrieval,
    )

    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": "What is in my document?"},
    )

    assert response.status_code == expected_status
    assert session.messages == []


def test_streaming_ollama_failure_returns_error_event_without_persisting(
    api_client: tuple[TestClient, MemorySession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session = api_client
    conversation_id = client.post(
        "/api/v1/conversations",
        json={},
    ).json()["id"]

    async def retrieve_context(*args: object) -> RagContext:
        return RagContext(context_text="Document context", sources=[])

    async def fail_stream(*args: object):
        raise OllamaTimeoutError("timeout")
        yield ""

    monkeypatch.setattr(
        conversations_service,
        "retrieve_context",
        retrieve_context,
    )
    monkeypatch.setattr(
        conversations_service,
        "stream_chat_response",
        fail_stream,
    )

    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": "What is in my document?"},
    )

    events = stream_events(response)
    assert response.status_code == 200
    assert events == [
        {
            "type": "error",
            "detail": "Timed out while generating a response.",
        }
    ]
    assert session.messages == []


def test_message_content_must_not_be_empty(
    api_client: tuple[TestClient, MemorySession],
) -> None:
    client, _ = api_client
    conversation_id = client.post(
        "/api/v1/conversations",
        json={},
    ).json()["id"]

    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": "   "},
    )

    assert response.status_code == 422


def test_missing_conversation_returns_404_for_get_send_and_delete(
    api_client: tuple[TestClient, MemorySession],
) -> None:
    client, _ = api_client
    conversation_id = str(uuid4())

    get_response = client.get(f"/api/v1/conversations/{conversation_id}")
    send_response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": "Hello"},
    )
    delete_response = client.delete(
        f"/api/v1/conversations/{conversation_id}",
    )

    assert get_response.status_code == 404
    assert send_response.status_code == 404
    assert delete_response.status_code == 404


def test_database_failure_returns_safe_service_unavailable_response(
    api_client: tuple[TestClient, MemorySession],
) -> None:
    client, session = api_client
    session.fail_queries = True

    response = client.get("/api/v1/conversations")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "The database is temporarily unavailable."
    }


def test_delete_conversation_removes_its_messages(
    api_client: tuple[TestClient, MemorySession],
) -> None:
    client, session = api_client
    conversation_id = client.post(
        "/api/v1/conversations",
        json={},
    ).json()["id"]
    client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": "Please delete this conversation"},
    )

    response = client.delete(f"/api/v1/conversations/{conversation_id}")

    assert response.status_code == 204
    assert UUID(conversation_id) not in session.conversations
    assert session.messages == []
    assert client.get(
        f"/api/v1/conversations/{conversation_id}",
    ).status_code == 404
