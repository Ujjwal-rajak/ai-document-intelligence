from __future__ import annotations

import json
from collections.abc import Callable

import httpx
import pytest

from app.core.config import Settings
from app.services import ollama
from app.services.ollama import (
    EMBEDDING_DIMENSIONS,
    QUERY_EMBEDDING_PREFIX,
    OllamaError,
    OllamaTimeoutError,
)


HttpHandler = Callable[[httpx.Request], httpx.Response]


def use_mock_transport(
    monkeypatch: pytest.MonkeyPatch,
    handler: HttpHandler,
) -> None:
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        ollama,
        "_build_client",
        lambda settings: httpx.Client(
            transport=transport,
            timeout=settings.ollama_timeout_seconds,
        ),
    )


def use_mock_async_transport(
    monkeypatch: pytest.MonkeyPatch,
    handler: HttpHandler,
) -> None:
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        ollama,
        "_build_async_client",
        lambda settings: httpx.AsyncClient(
            transport=transport,
            timeout=settings.ollama_timeout_seconds,
        ),
    )


def test_generates_embedding_vectors_with_configured_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[dict[str, object]] = []
    request_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        request_urls.append(str(request.url))
        return httpx.Response(
            200,
            json={"embeddings": [[0.1] * EMBEDDING_DIMENSIONS]},
        )

    use_mock_transport(monkeypatch, handler)
    settings = Settings(
        _env_file=None,
        ollama_base_url="http://ollama.test/",
        ollama_embedding_model="embedding:test",
    )

    vectors = ollama.generate_embeddings(["document chunk"], settings)

    assert len(vectors) == 1
    assert len(vectors[0]) == EMBEDDING_DIMENSIONS
    assert requests == [
        {"model": "embedding:test", "input": ["document chunk"]}
    ]
    assert request_urls == ["http://ollama.test/api/embed"]


def test_rejects_embedding_with_wrong_dimensions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_mock_transport(
        monkeypatch,
        lambda _: httpx.Response(
            200,
            json={"embeddings": [[0.1] * (EMBEDDING_DIMENSIONS - 1)]},
        ),
    )

    with pytest.raises(OllamaError, match="finite 1024-dimension"):
        ollama.generate_embeddings(["chunk"], Settings(_env_file=None))


def test_query_embedding_uses_retrieval_instruction_prefix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request_payloads: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        request_payloads.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"embeddings": [[0.2] * EMBEDDING_DIMENSIONS]},
        )

    use_mock_transport(monkeypatch, handler)

    result = ollama.generate_query_embedding(
        "What is the renewal date?",
        Settings(_env_file=None),
    )

    assert len(result) == EMBEDDING_DIMENSIONS
    assert request_payloads[0]["input"] == [
        f"{QUERY_EMBEDDING_PREFIX}What is the renewal date?"
    ]


def test_generates_qwen_chat_answer_with_context_and_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request_payloads: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        request_payloads.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "The date is June 1."}},
        )

    use_mock_transport(monkeypatch, handler)
    settings = Settings(
        _env_file=None,
        ollama_chat_model="chat:test",
    )

    answer = ollama.generate_chat_response(
        "When is renewal?",
        '{"filename":"lease.pdf","page":2,"text":"Renewal is June 1."}',
        [{"role": "user", "content": "Tell me about the lease."}],
        settings,
    )

    request_payload = request_payloads[0]
    assert answer == "The date is June 1."
    assert request_payload["model"] == "chat:test"
    assert request_payload["stream"] is False
    assert request_payload["options"] == {"temperature": 0, "num_predict": 256}
    messages = request_payload["messages"]
    assert isinstance(messages, list)
    assert messages[-1]["content"].endswith("Question:\nWhen is renewal?")
    assert messages[-2] == {
        "role": "user",
        "content": "Tell me about the lease.",
    }


@pytest.mark.anyio
async def test_streams_qwen_chat_tokens_with_context_and_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request_payloads: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        request_payloads.append(json.loads(request.content))
        events = [
            {"message": {"content": "The "}, "done": False},
            {"message": {"content": "date is June 1."}, "done": False},
            {"done": True},
        ]
        return httpx.Response(
            200,
            content="".join(json.dumps(event) + "\n" for event in events).encode(),
        )

    use_mock_async_transport(monkeypatch, handler)
    settings = Settings(_env_file=None, ollama_chat_model="chat:test")

    tokens = [
        token
        async for token in ollama.stream_chat_response(
            "When is renewal?",
            '{"text":"Renewal is June 1."}',
            [{"role": "user", "content": "Tell me about the lease."}],
            settings,
        )
    ]

    payload = request_payloads[0]
    assert tokens == ["The ", "date is June 1."]
    assert payload["model"] == "chat:test"
    assert payload["stream"] is True
    assert payload["options"] == {"temperature": 0, "num_predict": 256}
    messages = payload["messages"]
    assert isinstance(messages, list)
    assert messages[-2] == {
        "role": "user",
        "content": "Tell me about the lease.",
    }


@pytest.mark.anyio
async def test_stream_chat_converts_read_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("request timed out", request=request)

    use_mock_async_transport(monkeypatch, handler)

    with pytest.raises(OllamaTimeoutError):
        async for _ in ollama.stream_chat_response(
            "Question",
            "Context",
            [],
            Settings(_env_file=None),
        ):
            pass


@pytest.mark.parametrize(
    ("exception_type", "expected_error"),
    [
        (httpx.ConnectError, OllamaError),
        (httpx.ReadTimeout, OllamaTimeoutError),
    ],
)
def test_reports_ollama_connection_and_timeout_errors(
    monkeypatch: pytest.MonkeyPatch,
    exception_type: type[httpx.HTTPError],
    expected_error: type[OllamaError],
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise exception_type("request failed", request=request)

    use_mock_transport(monkeypatch, handler)

    with pytest.raises(expected_error):
        ollama.generate_embeddings(["chunk"], Settings(_env_file=None))
