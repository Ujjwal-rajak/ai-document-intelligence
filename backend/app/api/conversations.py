import json
import logging
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.message_chunk_source import MessageChunkSource
from app.models.document_chunk import DocumentChunk
from app.schemas.conversation import (
    ConversationCreate,
    ConversationDetailResponse,
    ConversationMessagesResponse,
    ConversationResponse,
    MessageCreate,
    MessageResponse,
    MessageSourceResponse,
)
from app.services.ollama import (
    OllamaError,
    OllamaTimeoutError,
    stream_chat_response,
)
from app.services.rag import RagContext, RetrievedSource, retrieve_context


router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])
logger = logging.getLogger("document-ai-backend.conversations")
SessionDependency = Annotated[AsyncSession, Depends(get_db_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
HISTORY_MESSAGE_LIMIT = 10


def _message_response(
    message: Message,
    sources: list[MessageSourceResponse] | None = None,
) -> MessageResponse:
    if sources is None:
        sources = [
            MessageSourceResponse(
                chunk_id=source.chunk_id,
                filename=source.chunk.document.filename,
                page_number=source.chunk.page_number,
                retrieval_rank=source.retrieval_rank,
                retrieval_score=source.retrieval_score,
            )
            for source in message.sources
        ]
    return MessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        sequence=message.sequence,
        role=message.role,
        content=message.content,
        created_at=message.created_at,
        updated_at=message.updated_at,
        sources=sources,
    )


def _source_response(source: RetrievedSource) -> MessageSourceResponse:
    return MessageSourceResponse(
        chunk_id=source.chunk_id,
        filename=source.filename,
        page_number=source.page_number,
        retrieval_rank=source.retrieval_rank,
        retrieval_score=source.retrieval_score,
    )


def _stream_event(event: dict[str, object]) -> bytes:
    encoded = jsonable_encoder(event)
    return (json.dumps(encoded, ensure_ascii=False) + "\n").encode("utf-8")


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    payload: ConversationCreate,
    session: SessionDependency,
) -> Conversation:
    conversation = Conversation(title=payload.title or "New conversation")
    session.add(conversation)
    await session.commit()
    await session.refresh(conversation)
    return conversation


@router.get("", response_model=list[ConversationResponse])
async def list_conversations(
    session: SessionDependency,
) -> list[Conversation]:
    result = await session.execute(
        select(Conversation).order_by(
            Conversation.updated_at.desc(),
            Conversation.created_at.desc(),
            Conversation.id.desc(),
        )
    )
    return list(result.scalars().all())


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailResponse,
)
async def get_conversation(
    conversation_id: UUID,
    session: SessionDependency,
) -> ConversationDetailResponse:
    result = await session.execute(
        select(Conversation)
        .options(
            selectinload(Conversation.messages)
            .selectinload(Message.sources)
            .selectinload(MessageChunkSource.chunk)
            .selectinload(DocumentChunk.document)
        )
        .where(Conversation.id == conversation_id)
    )
    conversation = result.scalar_one_or_none()
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    return ConversationDetailResponse(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[
            _message_response(message)
            for message in conversation.messages
        ],
    )


@router.post(
    "/{conversation_id}/messages",
)
async def send_message(
    conversation_id: UUID,
    payload: MessageCreate,
    session: SessionDependency,
    settings: SettingsDependency,
) -> StreamingResponse:
    conversation_result = await session.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )
    conversation = conversation_result.scalar_one_or_none()
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    history_result = await session.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.sequence.desc())
        .limit(HISTORY_MESSAGE_LIMIT)
    )
    previous_messages = list(history_result.scalars().all())
    history = [
        {"role": message.role, "content": message.content}
        for message in reversed(previous_messages)
        if message.role in {"user", "assistant"}
    ]
    await session.rollback()

    try:
        rag_context = await retrieve_context(
            session,
            payload.content,
            settings,
        )
    except OllamaTimeoutError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Timed out while generating a response.",
        ) from error
    except OllamaError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The Ollama service is unavailable.",
        ) from error

    async def stream_events() -> AsyncIterator[bytes]:
        answer_parts: list[str] = []
        try:
            if rag_context.fallback_response is not None:
                answer_parts.append(rag_context.fallback_response)
                yield _stream_event(
                    {"type": "token", "content": rag_context.fallback_response}
                )
            else:
                async for token in stream_chat_response(
                    payload.content,
                    rag_context.context_text,
                    history,
                    settings,
                ):
                    answer_parts.append(token)
                    yield _stream_event({"type": "token", "content": token})

            answer = "".join(answer_parts).strip()
            if not answer:
                raise OllamaError("The Ollama chat response did not contain an answer.")

            locked_conversation_result = await session.execute(
                select(Conversation)
                .where(Conversation.id == conversation_id)
                .with_for_update()
            )
            conversation = locked_conversation_result.scalar_one_or_none()
            if conversation is None:
                await session.rollback()
                yield _stream_event(
                    {"type": "error", "detail": "Conversation not found."}
                )
                return

            sequence_result = await session.execute(
                select(func.coalesce(func.max(Message.sequence), 0)).where(
                    Message.conversation_id == conversation_id
                )
            )
            next_sequence = sequence_result.scalar_one() + 1

            user_message = Message(
                conversation_id=conversation_id,
                sequence=next_sequence,
                role="user",
                content=payload.content,
            )
            assistant_message = Message(
                conversation_id=conversation_id,
                sequence=next_sequence + 1,
                role="assistant",
                content=answer,
            )
            session.add_all([user_message, assistant_message])
            conversation.updated_at = datetime.now(timezone.utc)

            await session.flush()
            session.add_all(
                [
                    MessageChunkSource(
                        message=assistant_message,
                        chunk_id=source.chunk_id,
                        retrieval_rank=source.retrieval_rank,
                        retrieval_score=source.retrieval_score,
                    )
                    for source in rag_context.sources
                ]
            )
            await session.commit()
            await session.refresh(user_message)
            await session.refresh(assistant_message)

            response = ConversationMessagesResponse(
                user_message=_message_response(user_message, []),
                assistant_message=_message_response(
                    assistant_message,
                    [_source_response(source) for source in rag_context.sources],
                ),
            )
            yield _stream_event(
                {
                    "type": "done",
                    "data": response,
                }
            )
        except OllamaTimeoutError:
            await session.rollback()
            yield _stream_event(
                {
                    "type": "error",
                    "detail": "Timed out while generating a response.",
                }
            )
        except OllamaError:
            await session.rollback()
            yield _stream_event(
                {
                    "type": "error",
                    "detail": "The Ollama service is unavailable.",
                }
            )
        except SQLAlchemyError as error:
            await session.rollback()
            logger.error("Could not save streamed messages: %s", type(error).__name__)
            yield _stream_event(
                {
                    "type": "error",
                    "detail": "The database is temporarily unavailable.",
                }
            )

    return StreamingResponse(
        stream_events(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_conversation(
    conversation_id: UUID,
    session: SessionDependency,
) -> Response:
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    await session.delete(conversation)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
