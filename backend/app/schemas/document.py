from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel


class DocumentResponse(BaseModel):
    id: UUID
    filename: str
    content_type: str
    file_size_bytes: int
    checksum_sha256: str | None
    processing_status: Literal[
        "uploaded",
        "queued",
        "processing",
        "processed",
        "failed",
    ]
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class DocumentDetailResponse(DocumentResponse):
    chunk_count: int
