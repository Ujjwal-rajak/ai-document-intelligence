from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=255)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None

        return value.strip() or None


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class MessageCreate(BaseModel):
    content: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1),
    ]


class MessageSourceResponse(BaseModel):
    chunk_id: UUID
    filename: str
    page_number: int | None
    retrieval_rank: int
    retrieval_score: float | None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    sequence: int
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    created_at: datetime
    updated_at: datetime
    sources: list[MessageSourceResponse] = Field(default_factory=list)


class ConversationDetailResponse(ConversationResponse):
    messages: list[MessageResponse]


class ConversationMessagesResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse
