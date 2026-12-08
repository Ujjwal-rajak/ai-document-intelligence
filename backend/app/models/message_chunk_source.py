from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    PrimaryKeyConstraint,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.document_chunk import DocumentChunk
    from app.models.message import Message


class MessageChunkSource(TimestampMixin, Base):
    __tablename__ = "message_chunk_sources"
    __table_args__ = (
        PrimaryKeyConstraint("message_id", "chunk_id"),
        UniqueConstraint(
            "message_id",
            "retrieval_rank",
            name="uq_message_chunk_sources_rank",
        ),
        CheckConstraint(
            "retrieval_rank > 0",
            name="ck_message_chunk_sources_rank_positive",
        ),
    )

    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=False,
    )
    retrieval_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    retrieval_score: Mapped[float | None] = mapped_column(Float)

    message: Mapped[Message] = relationship(back_populates="sources")
    chunk: Mapped[DocumentChunk] = relationship(back_populates="message_sources")
