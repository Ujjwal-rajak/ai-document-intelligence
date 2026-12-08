from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.schemas.document import DocumentDetailResponse, DocumentResponse
from app.services.document_processing import (
    NoExtractableTextError,
    PdfValidationError,
    process_pdf,
)
from app.services.document_storage import resolve_storage_path, store_document_file
from app.services.ollama import OllamaError, OllamaTimeoutError


router = APIRouter(prefix="/api/v1/documents", tags=["documents"])
logger = logging.getLogger("document-ai-backend.documents")
SessionDependency = Annotated[AsyncSession, Depends(get_db_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


def _document_response(document: Document) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        filename=document.filename,
        content_type=document.content_type,
        file_size_bytes=document.file_size_bytes,
        checksum_sha256=document.checksum_sha256,
        processing_status=document.processing_status,
        metadata=document.metadata_json,
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: Annotated[UploadFile, File()],
    session: SessionDependency,
    settings: SettingsDependency,
) -> DocumentResponse:
    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not filename or len(filename) > 512:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A valid filename of at most 512 characters is required.",
        )
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF files are supported.",
        )

    content = await file.read(settings.document_max_file_size_bytes + 1)
    if len(content) > settings.document_max_file_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="The PDF exceeds the configured maximum file size.",
        )

    try:
        processed = await run_in_threadpool(
            process_pdf,
            content,
            settings.document_chunk_size_chars,
            settings.document_chunk_overlap_chars,
            settings,
        )
    except PdfValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except NoExtractableTextError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except OllamaTimeoutError as error:
        logger.exception("Timed out while generating embeddings for uploaded PDF.")
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Timed out while generating document embeddings.",
        ) from error
    except OllamaError as error:
        logger.exception("Could not generate embeddings for uploaded PDF.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document embedding is temporarily unavailable.",
        ) from error

    document_id = uuid4()
    storage_key = f"{document_id}.pdf"
    try:
        stored_path = await run_in_threadpool(
            store_document_file,
            settings.document_storage_dir,
            storage_key,
            content,
        )
    except OSError as error:
        logger.exception("Could not store uploaded PDF.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The uploaded PDF could not be stored.",
        ) from error

    document = Document(
        id=document_id,
        filename=filename,
        content_type="application/pdf",
        file_size_bytes=len(content),
        checksum_sha256=hashlib.sha256(content).hexdigest(),
        storage_key=storage_key,
        processing_status="processed",
        metadata_json={
            "page_count": processed.page_count,
            "chunk_count": len(processed.chunks),
            "embedding_model": processed.embedding_model,
            "embedding_dimensions": processed.embedding_dimensions,
            "chunk_size_chars": settings.document_chunk_size_chars,
            "chunk_overlap_chars": settings.document_chunk_overlap_chars,
            "text_extraction": "pypdf",
        },
    )
    document.chunks = [
        DocumentChunk(
            chunk_index=index,
            modality="text",
            content_text=chunk.content_text,
            page_number=chunk.page_number,
            start_offset=chunk.start_offset,
            end_offset=chunk.end_offset,
            metadata_json={},
            embedding=processed.embeddings[index],
            embedding_model=processed.embedding_model,
            embedding_dimensions=processed.embedding_dimensions,
        )
        for index, chunk in enumerate(processed.chunks)
    ]

    saved = False
    try:
        session.add(document)
        try:
            await session.commit()
        except SQLAlchemyError as error:
            await session.rollback()
            logger.exception("Could not save uploaded PDF metadata and chunks.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The document could not be saved to the database.",
            ) from error
        saved = True
        await session.refresh(document)
    finally:
        if not saved:
            try:
                await run_in_threadpool(stored_path.unlink, missing_ok=True)
            except OSError as error:
                logger.exception("Could not clean up an unpersisted PDF.")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="The unpersisted PDF could not be cleaned up.",
                ) from error

    return _document_response(document)


@router.get("", response_model=list[DocumentResponse])
async def list_documents(
    session: SessionDependency,
) -> list[DocumentResponse]:
    result = await session.execute(
        select(Document).order_by(Document.created_at.desc(), Document.id.desc())
    )
    return [_document_response(document) for document in result.scalars().all()]


@router.get(
    "/{document_id}",
    response_model=DocumentDetailResponse,
)
async def get_document(
    document_id: UUID,
    session: SessionDependency,
) -> DocumentDetailResponse:
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    return DocumentDetailResponse(
        **_document_response(document).model_dump(),
        chunk_count=int(document.metadata_json.get("chunk_count", 0)),
    )


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(
    document_id: UUID,
    session: SessionDependency,
    settings: SettingsDependency,
) -> Response:
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    try:
        stored_path = resolve_storage_path(
            settings.document_storage_dir,
            document.storage_key,
        )
    except ValueError as error:
        logger.exception("Document has an invalid storage key.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The document storage reference is invalid.",
        ) from error

    quarantined_path = stored_path.with_name(
        f".{stored_path.name}.{uuid4().hex}.deleting"
    )
    file_quarantined = False
    if stored_path.exists():
        try:
            await run_in_threadpool(os.replace, stored_path, quarantined_path)
            file_quarantined = True
        except OSError as error:
            logger.exception("Could not prepare stored PDF for deletion.")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="The stored PDF could not be prepared for deletion.",
            ) from error

    try:
        await session.delete(document)
        await session.commit()
    except SQLAlchemyError as error:
        await session.rollback()
        if file_quarantined:
            try:
                await run_in_threadpool(
                    os.replace,
                    quarantined_path,
                    stored_path,
                )
            except OSError as restore_error:
                logger.exception("Could not restore the PDF after database failure.")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="The document deletion failed and its file could not be restored.",
                ) from restore_error
        logger.exception("Could not delete document metadata and chunks.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The document could not be deleted from the database.",
        ) from error

    if file_quarantined:
        try:
            await run_in_threadpool(quarantined_path.unlink, missing_ok=True)
        except OSError as error:
            logger.exception("Document row was deleted but file cleanup failed.")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="The document was deleted, but its stored file needs cleanup.",
            ) from error

    return Response(status_code=status.HTTP_204_NO_CONTENT)
