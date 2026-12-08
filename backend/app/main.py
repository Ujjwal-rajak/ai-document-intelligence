from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.api.documents import router as documents_router
from app.api.conversations import router as conversations_router
from app.db.session import close_database_engine


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger("document-ai-backend")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await close_database_engine()


app = FastAPI(
    title="Document AI Platform",
    version="0.1.0",
    lifespan=lifespan,
)


@app.exception_handler(SQLAlchemyError)
async def handle_database_error(
    _: Request,
    error: SQLAlchemyError,
) -> JSONResponse:
    logger.error("Database request failed: %s", type(error).__name__)
    return JSONResponse(
        status_code=503,
        content={"detail": "The database is temporarily unavailable."},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(conversations_router)
app.include_router(documents_router)


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


@app.get("/api/v1/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    logger.info("Health check requested")
    return HealthResponse(
        status="healthy",
        service="document-ai-backend",
        version="0.1.0",
    )
