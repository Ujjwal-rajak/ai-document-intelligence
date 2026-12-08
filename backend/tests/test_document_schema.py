import app.models
from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey
from sqlalchemy.orm import configure_mappers

from app.db.base import Base


def test_mvp_schema_contains_only_document_assistant_tables() -> None:
    configure_mappers()

    tables = Base.metadata.tables
    assert set(tables) == {
        "documents",
        "conversations",
        "document_chunks",
        "messages",
        "message_chunk_sources",
    }
    assert all("user_id" not in table.c for table in tables.values())


def test_chunks_support_pgvector_and_cascade_from_documents() -> None:
    chunks = Base.metadata.tables["document_chunks"]
    embedding = chunks.c.embedding
    document_foreign_key = next(
        foreign_key
        for foreign_key in chunks.c.document_id.foreign_keys
        if isinstance(foreign_key, ForeignKey)
    )

    assert isinstance(embedding.type, Vector)
    assert document_foreign_key.target_fullname == "documents.id"
    assert document_foreign_key.ondelete == "CASCADE"


def test_messages_and_sources_have_expected_parent_relationships() -> None:
    messages = Base.metadata.tables["messages"]
    sources = Base.metadata.tables["message_chunk_sources"]

    message_foreign_key = next(iter(messages.c.conversation_id.foreign_keys))
    source_targets = {
        foreign_key.target_fullname: foreign_key.ondelete
        for column in (sources.c.message_id, sources.c.chunk_id)
        for foreign_key in column.foreign_keys
    }

    assert message_foreign_key.target_fullname == "conversations.id"
    assert message_foreign_key.ondelete == "CASCADE"
    assert source_targets == {
        "messages.id": "CASCADE",
        "document_chunks.id": "CASCADE",
    }
