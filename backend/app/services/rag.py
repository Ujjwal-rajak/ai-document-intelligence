from __future__ import annotations

import json
import math
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.services.ollama import (
    EMBEDDING_DIMENSIONS,
    generate_chat_response,
    generate_query_embedding,
)


NO_INDEXED_DOCUMENTS_RESPONSE = (
    "No documents are indexed with the active embedding model. Upload a PDF "
    "or re-embed an existing document before asking questions."
)
NO_RELEVANT_CONTEXT_RESPONSE = (
    "I couldn't find relevant information in the indexed documents to answer "
    "this question."
)


@dataclass(frozen=True)
class RetrievedSource:
    chunk_id: UUID
    filename: str
    page_number: int | None
    retrieval_rank: int
    retrieval_score: float
    content_text: str


@dataclass(frozen=True)
class RagAnswer:
    content: str
    sources: list[RetrievedSource]


@dataclass(frozen=True)
class RagContext:
    context_text: str
    sources: list[RetrievedSource]
    fallback_response: str | None = None


def _compatible_chunks(settings: Settings):
    return (
        DocumentChunk.embedding_model == settings.ollama_embedding_model,
        DocumentChunk.embedding_dimensions == EMBEDDING_DIMENSIONS,
        DocumentChunk.embedding.is_not(None),
        DocumentChunk.content_text.is_not(None),
        DocumentChunk.modality == "text",
    )


async def retrieve_context(
    session: AsyncSession,
    question: str,
    settings: Settings,
) -> RagContext:
    compatible_chunk = await session.execute(
        select(DocumentChunk.id)
        .where(*_compatible_chunks(settings))
        .limit(1)
    )
    if compatible_chunk.scalar_one_or_none() is None:
        await session.rollback()
        return RagContext("", [], NO_INDEXED_DOCUMENTS_RESPONSE)
    await session.rollback()

    query_embedding = await run_in_threadpool(
        generate_query_embedding,
        question,
        settings,
    )
    distance = DocumentChunk.embedding.cosine_distance(query_embedding)
    statement = (
        select(
            DocumentChunk.id,
            DocumentChunk.page_number,
            DocumentChunk.content_text,
            Document.filename,
            distance.label("cosine_distance"),
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(*_compatible_chunks(settings))
        .order_by(distance.asc())
        .limit(settings.rag_top_k)
    )
    result = await session.execute(statement)
    rows = result.all()
    await session.rollback()

    sources: list[RetrievedSource] = []
    for chunk_id, page_number, content_text, filename, cosine_distance in rows:
        similarity = 1.0 - float(cosine_distance)
        if not math.isfinite(similarity):
            continue
        if similarity < settings.rag_minimum_similarity:
            break
        sources.append(
            RetrievedSource(
                chunk_id=chunk_id,
                filename=filename,
                page_number=page_number,
                retrieval_rank=len(sources) + 1,
                retrieval_score=similarity,
                content_text=content_text or "",
            )
        )

    if not sources:
        return RagContext("", [], NO_RELEVANT_CONTEXT_RESPONSE)

    context = "\n\n".join(
        json.dumps(
            {
                "source": source.retrieval_rank,
                "filename": source.filename,
                "page": source.page_number,
                "text": source.content_text,
            },
            ensure_ascii=False,
        )
        for source in sources
    )

    return RagContext(context, sources)


async def answer_question(
    session: AsyncSession,
    question: str,
    history: list[dict[str, str]],
    settings: Settings,
) -> RagAnswer:
    rag_context = await retrieve_context(session, question, settings)
    if rag_context.fallback_response is not None:
        return RagAnswer(rag_context.fallback_response, [])

    answer = await run_in_threadpool(
        generate_chat_response,
        question,
        rag_context.context_text,
        history,
        settings,
    )
    return RagAnswer(answer, rag_context.sources)
