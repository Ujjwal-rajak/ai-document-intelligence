import pytest

from app.core.config import Settings, validate_migration_database_url
from app.db import session
from app.db.session import get_engine


def test_database_engine_requires_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        session,
        "get_settings",
        lambda: Settings(_env_file=None),
    )

    with pytest.raises(RuntimeError, match="DATABASE_URL must be set"):
        get_engine()


def test_migration_database_url_must_match_configured_target() -> None:
    validate_migration_database_url(
        "postgresql+psycopg://user:password@localhost:5432/document_ai",
        "document_ai",
    )

    with pytest.raises(RuntimeError, match="must target the database named"):
        validate_migration_database_url(
            "postgresql+psycopg://user:password@localhost:5432/postgres",
            "document_ai",
        )
