from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.core.config import Settings
from app.models.document_chunk import DocumentChunk
from app.services import rag
from app.services.ollama import EMBEDDING_DIMENSIONS
from app.services.rag import (
    NO_INDEXED_DOCUMENTS_RESPONSE,
    NO_RELEVANT_CONTEXT_RESPONSE,
    answer_question,
)


class FakeResult:
    def __init__(
        self,
        value: object = None,
        rows: list[tuple[object, ...]] | None = None,
    ) -> None:
        self.value = value
        self.rows = rows or []

    def scalar_one_or_none(self) -> object:
        return self.value

    def all(self) -> list[tuple[object, ...]]:
        return self.rows


class FakeSession:
    def __init__(self, results: list[FakeResult]) -> None:
        self.results = results
        self.statements: list[object] = []
        self.rollback_count = 0

    async def execute(self, statement: object) -> FakeResult:
        self.statements.append(statement)
        return self.results.pop(0)

    async def rollback(self) -> None:
        self.rollback_count += 1


def make_chunk(page_number: int) -> DocumentChunk:
    return DocumentChunk(
        id=uuid4(),
        document_id=uuid4(),
        chunk_index=page_number - 1,
        modality="text",
        content_text=f"Relevant information from page {page_number}.",
        page_number=page_number,
        embedding=[0.1] * EMBEDDING_DIMENSIONS,
        embedding_model="mxbai-embed-large:latest",
        embedding_dimensions=EMBEDDING_DIMENSIONS,
    )


@pytest.mark.anyio
async def test_returns_clear_response_when_no_compatible_documents_exist() -> None:
    session = FakeSession([FakeResult()])
    settings = Settings(_env_file=None)

    result = await answer_question(
        session,
        "What is the renewal date?",
        [],
        settings,
    )

    assert result.content == NO_INDEXED_DOCUMENTS_RESPONSE
    assert result.sources == []
    assert len(session.statements) == 1
    assert session.rollback_count == 1


@pytest.mark.anyio
async def test_retrieves_cosine_matches_with_model_dimension_and_top_k_filters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first_chunk = make_chunk(2)
    second_chunk = make_chunk(3)
    session = FakeSession(
        [
            FakeResult(value=first_chunk.id),
            FakeResult(
                rows=[
                    (
                        first_chunk.id,
                        first_chunk.page_number,
                        first_chunk.content_text,
                        "policy.pdf",
                        0.1,
                    ),
                    (
                        second_chunk.id,
                        second_chunk.page_number,
                        second_chunk.content_text,
                        "policy.pdf",
                        0.7,
                    ),
                ]
            ),
        ]
    )
    settings = Settings(
        _env_file=None,
        rag_top_k=3,
        rag_minimum_similarity=0.5,
    )
    chat_calls: list[tuple[str, str, list[dict[str, str]]]] = []
    monkeypatch.setattr(
        rag,
        "generate_query_embedding",
        lambda question, current_settings: [0.2] * EMBEDDING_DIMENSIONS,
    )
    monkeypatch.setattr(
        rag,
        "generate_chat_response",
        lambda question, context, history, current_settings: (
            chat_calls.append((question, context, history)) or "The date is June 1."
        ),
    )

    result = await answer_question(
        session,
        "When is renewal?",
        [{"role": "user", "content": "Tell me about the policy."}],
        settings,
    )

    statement = session.statements[1]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    parameters = compiled.params.values()
    assert "embedding_model" in sql
    assert "embedding_dimensions" in sql
    assert " <=> " in sql
    assert "LIMIT" in sql
    assert settings.ollama_embedding_model in parameters
    assert EMBEDDING_DIMENSIONS in parameters
    assert settings.rag_top_k in parameters
    assert len(result.sources) == 1
    assert result.sources[0].filename == "policy.pdf"
    assert result.sources[0].page_number == 2
    assert result.sources[0].retrieval_rank == 1
    assert result.sources[0].retrieval_score == pytest.approx(0.9)
    assert result.content == "The date is June 1."
    assert len(chat_calls) == 1
    assert '"page": 2' in chat_calls[0][1]
    assert session.rollback_count == 2


@pytest.mark.anyio
async def test_skips_generation_when_retrieved_chunks_are_not_relevant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chunk = make_chunk(1)
    session = FakeSession(
        [
            FakeResult(value=chunk.id),
            FakeResult(
                rows=[
                    (
                        chunk.id,
                        chunk.page_number,
                        chunk.content_text,
                        "policy.pdf",
                        0.95,
                    )
                ]
            ),
        ]
    )
    monkeypatch.setattr(
        rag,
        "generate_query_embedding",
        lambda question, settings: [0.2] * EMBEDDING_DIMENSIONS,
    )
    monkeypatch.setattr(
        rag,
        "generate_chat_response",
        lambda *args: pytest.fail("Qwen should not be called for irrelevant context"),
    )

    result = await answer_question(
        session,
        "What color is the moon?",
        [],
        Settings(_env_file=None, rag_minimum_similarity=0.25),
    )

    assert result.content == NO_RELEVANT_CONTEXT_RESPONSE
    assert result.sources == []
