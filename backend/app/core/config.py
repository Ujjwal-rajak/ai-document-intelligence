from pathlib import Path

from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
DEFAULT_DOCUMENT_STORAGE_DIR = (
    Path(__file__).resolve().parents[2] / "storage" / "documents"
)


class Settings(BaseSettings):
    database_url: str | None = None
    migration_target_database: str = "document_ai"
    document_storage_dir: Path = DEFAULT_DOCUMENT_STORAGE_DIR
    document_max_file_size_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    document_chunk_size_chars: int = Field(default=1200, gt=0)
    document_chunk_overlap_chars: int = Field(default=150, ge=0)
    ollama_base_url: str = "http://localhost:11434"
    ollama_embedding_model: str = "mxbai-embed-large:latest"
    ollama_chat_model: str = "qwen2:1.5b"
    ollama_timeout_seconds: float = Field(default=300, gt=0)
    rag_top_k: int = Field(default=5, gt=0, le=20)
    rag_minimum_similarity: float = Field(default=0.25, ge=-1, le=1)

    model_config = SettingsConfigDict(
        extra="ignore",
        env_file=ROOT_ENV_FILE,
        env_file_encoding="utf-8",
    )

    @model_validator(mode="after")
    def validate_chunk_settings(self) -> "Settings":
        if self.document_chunk_overlap_chars >= self.document_chunk_size_chars:
            raise ValueError(
                "DOCUMENT_CHUNK_OVERLAP_CHARS must be less than "
                "DOCUMENT_CHUNK_SIZE_CHARS."
            )
        return self


def get_settings() -> Settings:
    return Settings()


def validate_migration_database_url(
    database_url: str,
    expected_database: str,
) -> None:
    try:
        target_database = make_url(database_url).database
    except ArgumentError:
        raise RuntimeError("DATABASE_URL must be a valid SQLAlchemy URL.") from None

    if target_database != expected_database:
        raise RuntimeError(
            "DATABASE_URL must target the database named "
            f"'{expected_database}' before running migrations."
        )
