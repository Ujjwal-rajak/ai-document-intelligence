from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.config import Settings, get_settings
from app.services.ollama import (
    EMBEDDING_DIMENSIONS,
    generate_embeddings as generate_ollama_embeddings,
)


class PdfValidationError(ValueError):
    pass


class NoExtractableTextError(ValueError):
    pass


@dataclass(frozen=True)
class TextChunk:
    page_number: int
    content_text: str
    start_offset: int
    end_offset: int


@dataclass(frozen=True)
class ProcessedPdf:
    page_count: int
    chunks: list[TextChunk]
    embeddings: list[list[float]]
    embedding_model: str
    embedding_dimensions: int


def extract_pdf_pages(content: bytes) -> tuple[int, list[tuple[int, str]]]:
    if not content:
        raise PdfValidationError("The uploaded PDF is empty.")
    if b"%PDF-" not in content[:1024]:
        raise PdfValidationError("The uploaded file is not a valid PDF.")

    try:
        reader = PdfReader(BytesIO(content), strict=True)
        if reader.is_encrypted:
            raise PdfValidationError(
                "Password-protected PDFs are not supported."
            )
        page_count = len(reader.pages)
        extracted_pages = [
            (page_number, page.extract_text() or "")
            for page_number, page in enumerate(reader.pages, start=1)
        ]
    except PdfValidationError:
        raise
    except (PdfReadError, ValueError) as error:
        raise PdfValidationError("The uploaded PDF could not be read.") from error

    pages_with_text = [
        (page_number, text.replace("\x00", "").strip())
        for page_number, text in extracted_pages
        if text and text.replace("\x00", "").strip()
    ]
    if not pages_with_text:
        raise NoExtractableTextError(
            "No extractable text was found. Scanned PDFs require OCR, which is not enabled."
        )

    return page_count, pages_with_text


def chunk_pages(
    pages: list[tuple[int, str]],
    chunk_size: int,
    chunk_overlap: int,
) -> list[TextChunk]:
    if chunk_size <= 0 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("Chunk overlap must be non-negative and smaller than chunk size.")

    chunks: list[TextChunk] = []
    for page_number, text in pages:
        start = 0
        while start < len(text):
            hard_end = min(start + chunk_size, len(text))
            end = hard_end
            if hard_end < len(text):
                boundary = text.rfind(" ", start + 1, hard_end)
                if boundary > start:
                    end = boundary

            raw_chunk = text[start:end]
            leading_whitespace = len(raw_chunk) - len(raw_chunk.lstrip())
            trailing_whitespace = len(raw_chunk) - len(raw_chunk.rstrip())
            content_start = start + leading_whitespace
            content_end = end - trailing_whitespace
            content = text[content_start:content_end]
            if content:
                chunks.append(
                    TextChunk(
                        page_number=page_number,
                        content_text=content,
                        start_offset=content_start,
                        end_offset=content_end,
                    )
                )

            if end >= len(text):
                break

            next_start = max(end - chunk_overlap, start + 1)
            while next_start < len(text) and text[next_start].isspace():
                next_start += 1
            start = next_start

    return chunks


def generate_embeddings(
    texts: list[str],
    settings: Settings | None = None,
) -> list[list[float]]:
    return generate_ollama_embeddings(texts, settings)


def process_pdf(
    content: bytes,
    chunk_size: int,
    chunk_overlap: int,
    settings: Settings | None = None,
) -> ProcessedPdf:
    current_settings = settings or get_settings()
    page_count, pages = extract_pdf_pages(content)
    chunks = chunk_pages(pages, chunk_size, chunk_overlap)
    embeddings = generate_embeddings(
        [chunk.content_text for chunk in chunks],
        current_settings,
    )
    return ProcessedPdf(
        page_count=page_count,
        chunks=chunks,
        embeddings=embeddings,
        embedding_model=current_settings.ollama_embedding_model,
        embedding_dimensions=EMBEDDING_DIMENSIONS,
    )
