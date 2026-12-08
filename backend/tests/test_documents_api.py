from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.main import app
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.services import document_processing


class FakeResult:
    def __init__(self, value: object = None, rows: list[object] | None = None) -> None:
        self.value = value
        self.rows = rows or []

    def scalars(self) -> FakeResult:
        return self

    def all(self) -> list[object]:
        return self.rows


class MemoryDocumentSession:
    def __init__(self) -> None:
        self.documents: dict[UUID, Document] = {}
        self.chunks: list[DocumentChunk] = []
        self.pending: list[Document] = []
        self.deleted: Document | None = None
        self.fail_commit = False

    async def execute(self, statement: object) -> FakeResult:
        criteria = statement._where_criteria
        if not criteria:
            ordered = sorted(
                self.documents.values(),
                key=lambda document: (document.created_at, document.id),
                reverse=True,
            )
            return FakeResult(rows=ordered)

        document_id = criteria[0].right.value
        return FakeResult(value=self.documents.get(document_id))

    def add(self, instance: Document) -> None:
        self.pending.append(instance)

    async def refresh(self, instance: Document) -> None:
        return None

    async def get(
        self,
        model: type[Document],
        document_id: UUID,
    ) -> Document | None:
        assert model is Document
        return self.documents.get(document_id)

    async def delete(self, instance: Document) -> None:
        self.deleted = instance

    async def rollback(self) -> None:
        self.pending.clear()

    async def commit(self) -> None:
        if self.fail_commit:
            raise SQLAlchemyError("simulated database failure")

        now = datetime.now(timezone.utc)
        for document in self.pending:
            document.created_at = now
            document.updated_at = now
            self.documents[document.id] = document
            for chunk in document.chunks:
                chunk.id = chunk.id or uuid4()
                chunk.document_id = document.id
                chunk.created_at = now
                chunk.updated_at = now
                self.chunks.append(chunk)
        self.pending.clear()

        if self.deleted is not None:
            deleted_id = self.deleted.id
            self.documents.pop(deleted_id, None)
            self.chunks = [
                chunk for chunk in self.chunks if chunk.document_id != deleted_id
            ]
            self.deleted = None


def create_text_pdf(page_texts: list[str]) -> bytes:
    page_ids = [3 + page_index * 2 for page_index in range(len(page_texts))]
    font_id = 3 + len(page_texts) * 2
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        (
            f"<< /Type /Pages /Kids [{kids}] /Count {len(page_texts)} >>"
        ).encode(),
    ]

    for page_index, page_text in enumerate(page_texts):
        page_id = page_ids[page_index]
        content_id = page_id + 1
        escaped_text = page_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = (
            f"BT /F1 12 Tf 72 720 Td ({escaped_text}) Tj ET"
        ).encode("ascii")
        objects.extend(
            [
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
                    f"/Contents {content_id} 0 R >>"
                ).encode(),
                (
                    f"<< /Length {len(stream)} >>\nstream\n"
                ).encode()
                + stream
                + b"\nendstream",
            ]
        )

    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for object_id, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{object_id} 0 obj\n".encode())
        output.extend(body)
        output.extend(b"\nendobj\n")

    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode()
    )
    return bytes(output)


@pytest.fixture
def api_client(
    tmp_path: Path,
) -> Iterator[tuple[TestClient, MemoryDocumentSession, Settings]]:
    session = MemoryDocumentSession()
    settings = Settings(
        _env_file=None,
        document_storage_dir=tmp_path,
    )

    async def override_session() -> Iterator[MemoryDocumentSession]:
        yield session

    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as client:
        yield client, session, settings
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def use_test_embeddings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        document_processing,
        "generate_embeddings",
        lambda texts, settings=None: [[0.01] * 1024 for _ in texts],
    )


def test_extracts_pages_and_chunks_without_losing_page_references() -> None:
    pdf_content = create_text_pdf(
        [
            "First page contains useful document text.",
            "Second page contains additional document text.",
        ]
    )

    page_count, pages = document_processing.extract_pdf_pages(pdf_content)
    chunks = document_processing.chunk_pages(pages, chunk_size=18, chunk_overlap=4)

    assert page_count == 2
    assert {chunk.page_number for chunk in chunks} == {1, 2}
    for page_number, text in pages:
        page_chunks = [chunk for chunk in chunks if chunk.page_number == page_number]
        assert page_chunks
        assert all(
            second.start_offset < first.end_offset
            for first, second in zip(page_chunks, page_chunks[1:])
        )
        assert all(
            text[chunk.start_offset : chunk.end_offset] == chunk.content_text
            for chunk in page_chunks
        )
        covered = {
            offset
            for chunk in page_chunks
            for offset in range(chunk.start_offset, chunk.end_offset)
        }
        assert all(
            character.isspace() or offset in covered
            for offset, character in enumerate(text)
        )


def test_upload_lists_details_and_deletes_file_and_chunks(
    api_client: tuple[TestClient, MemoryDocumentSession, Settings],
) -> None:
    client, session, settings = api_client
    response = client.post(
        "/api/v1/documents",
        files={
            "file": (
                "two-pages.pdf",
                create_text_pdf(["First page text.", "Second page text."]),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 201
    uploaded = response.json()
    document_id = uploaded["id"]
    assert uploaded["processing_status"] == "processed"
    assert uploaded["content_type"] == "application/pdf"
    assert uploaded["metadata"]["page_count"] == 2
    assert uploaded["metadata"]["chunk_count"] == 2
    assert uploaded["metadata"]["embedding_dimensions"] == 1024
    assert len(session.chunks) == 2
    assert {len(chunk.embedding) for chunk in session.chunks} == {1024}

    stored_file = settings.document_storage_dir / f"{document_id}.pdf"
    assert stored_file.exists()

    list_response = client.get("/api/v1/documents")
    detail_response = client.get(f"/api/v1/documents/{document_id}")
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()] == [document_id]
    assert detail_response.status_code == 200
    assert detail_response.json()["chunk_count"] == 2

    delete_response = client.delete(f"/api/v1/documents/{document_id}")
    assert delete_response.status_code == 204
    assert not stored_file.exists()
    assert session.documents == {}
    assert session.chunks == []
    assert client.get(f"/api/v1/documents/{document_id}").status_code == 404


@pytest.mark.parametrize(
    ("filename", "content", "expected_status"),
    [
        ("report.txt", b"%PDF-1.4", 415),
        ("empty.pdf", b"", 422),
        ("invalid.pdf", b"not a pdf file", 422),
        ("scanned.pdf", create_text_pdf([""]), 422),
    ],
)
def test_rejects_unsupported_empty_invalid_and_textless_files(
    api_client: tuple[TestClient, MemoryDocumentSession, Settings],
    filename: str,
    content: bytes,
    expected_status: int,
) -> None:
    client, session, _ = api_client

    response = client.post(
        "/api/v1/documents",
        files={"file": (filename, content, "application/pdf")},
    )

    assert response.status_code == expected_status
    assert session.documents == {}


def test_rejects_files_over_configured_limit(
    api_client: tuple[TestClient, MemoryDocumentSession, Settings],
) -> None:
    client, session, settings = api_client
    settings.document_max_file_size_bytes = 8

    response = client.post(
        "/api/v1/documents",
        files={"file": ("large.pdf", b"%PDF-1.4 too large", "application/pdf")},
    )

    assert response.status_code == 413
    assert session.documents == {}


def test_document_details_and_delete_return_404_for_missing_records(
    api_client: tuple[TestClient, MemoryDocumentSession, Settings],
) -> None:
    client, _, _ = api_client
    document_id = uuid4()

    assert client.get(f"/api/v1/documents/{document_id}").status_code == 404
    assert client.delete(f"/api/v1/documents/{document_id}").status_code == 404


def test_document_chunk_overlap_must_be_smaller_than_chunk_size() -> None:
    with pytest.raises(ValidationError, match="must be less than"):
        Settings(
            _env_file=None,
            document_chunk_size_chars=20,
            document_chunk_overlap_chars=20,
        )


def test_database_failure_removes_written_file(
    api_client: tuple[TestClient, MemoryDocumentSession, Settings],
) -> None:
    client, session, settings = api_client
    session.fail_commit = True

    response = client.post(
        "/api/v1/documents",
        files={
            "file": (
                "report.pdf",
                create_text_pdf(["Document content."]),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 503
    assert session.documents == {}
    assert list(settings.document_storage_dir.glob("*.pdf")) == []


def test_delete_database_failure_restores_stored_file(
    api_client: tuple[TestClient, MemoryDocumentSession, Settings],
) -> None:
    client, session, settings = api_client
    upload_response = client.post(
        "/api/v1/documents",
        files={
            "file": (
                "report.pdf",
                create_text_pdf(["Document content."]),
                "application/pdf",
            )
        },
    )
    document_id = upload_response.json()["id"]
    stored_file = settings.document_storage_dir / f"{document_id}.pdf"
    session.fail_commit = True

    delete_response = client.delete(f"/api/v1/documents/{document_id}")

    assert delete_response.status_code == 503
    assert UUID(document_id) in session.documents
    assert stored_file.exists()
    assert list(settings.document_storage_dir.glob("*.deleting")) == []
