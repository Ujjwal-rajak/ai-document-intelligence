# Document AI Platform

This repository is a modular monolith for a multimodal document intelligence platform.

## Phase 1

- Next.js frontend
- FastAPI backend
- Frontend health check
- Backend health endpoint
- Docker support
- English repository documentation
- Detailed agent work log

## Run Locally

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000.

### Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
if (-not (Test-Path ..\.env)) { Copy-Item ..\.env.example ..\.env }
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs.
Set the database connection in the repository root `.env` file.

For the frontend, copy `frontend/.env.example` to `frontend/.env.local`.

## Health Endpoint

`GET /api/v1/health`

## Backend Database

The backend uses PostgreSQL through SQLAlchemy and Psycopg. It reads
`DATABASE_URL` from the process environment or the repository root `.env` file.
Process environment values take precedence. Do not commit database credentials.

The Alembic migration target is checked against `MIGRATION_TARGET_DATABASE`,
which defaults to `document_ai`. The database must have the pgvector extension
enabled before applying migrations.

From `backend/`, apply migrations only after confirming the target database:

```powershell
.venv\Scripts\python.exe -m alembic upgrade head
```

Database migrations are explicit. The application does not create tables or
run migrations automatically at startup.
Database-dependent API requests return HTTP 503 with a generic JSON error when
PostgreSQL is unavailable.

The MVP schema stores documents, conversations, document chunks with pgvector
embeddings, messages, and message-to-chunk source references. It currently has
no users, authentication, or ownership partitioning.

## PDF document processing

The backend stores uploaded PDFs under `backend/storage/documents` by default.
Set `DOCUMENT_STORAGE_DIR` to an absolute path to use a different local folder.
Only generated UUID-based storage keys are used for file paths; the original
filename is kept as metadata. The storage folder is git-ignored.

Uploads are limited to 20 MiB by default. Configure `DOCUMENT_MAX_FILE_SIZE_BYTES`
to change the limit. The API validates the `.pdf` extension, PDF signature and
PDF structure. `pypdf` extracts text page by page. Image-only/scanned PDFs are
rejected with a useful error because OCR is not included.

Text is split per page into 1,200-character chunks with a 150-character
overlap. Configure `DOCUMENT_CHUNK_SIZE_CHARS` and
`DOCUMENT_CHUNK_OVERLAP_CHARS` as needed. Each chunk keeps its page number and
character offsets.

Ollama generates 1024-dimensional vectors with `mxbai-embed-large:latest`,
stored in the existing pgvector column. Configure the Ollama URL, embedding
model, chat model, and request timeout with `OLLAMA_BASE_URL`,
`OLLAMA_EMBEDDING_MODEL`, `OLLAMA_CHAT_MODEL`, and `OLLAMA_TIMEOUT_SECONDS` in
the repository root `.env`. Both models must be available to that Ollama
server.

## Conversations API

The unauthenticated MVP chat API provides:

- `POST /api/v1/conversations` to create a conversation.
- `GET /api/v1/conversations` to list conversations by most recently updated.
- `GET /api/v1/conversations/{conversation_id}` to get a conversation and its
  chronological message history.
- `POST /api/v1/conversations/{conversation_id}/messages` to save a user
  message, retrieve relevant document chunks, stream a grounded assistant
  answer, and persist its source relationships.
- `DELETE /api/v1/conversations/{conversation_id}` to delete a conversation
  and its messages.

The messages endpoint returns newline-delimited JSON events: `token` events
contain incremental answer text, followed by a `done` event with the saved
messages, or an `error` event if generation or persistence fails. Source
metadata remains in the API and database, but the chat UI does not display a
separate sources list. Configure `RAG_TOP_K` for the maximum context chunks and
`RAG_MINIMUM_SIMILARITY` for the relevance threshold.

## Documents API

- `POST /api/v1/documents` accepts one multipart PDF in the `file` field,
  extracts text, creates chunks and embeddings, stores the file and database
  rows, then returns the processed document.
- `GET /api/v1/documents` lists processed documents.
- `GET /api/v1/documents/{document_id}` returns document metadata and chunk
  count.
- `DELETE /api/v1/documents/{document_id}` removes the stored file, document,
  and associated chunks/source references.

The API processes a PDF synchronously. Invalid, empty, unsupported and
textless PDFs are rejected. The database schema already contains the storage
key, page/offset fields and pgvector column required by this flow, so no
migration was changed or run.

Existing BGE vectors are preserved and excluded from Mxbai retrieval by the
embedding model and dimension filters. Existing chunks must be re-embedded
before they can be used by the Mxbai-based chat.

## Frontend chat integration

The Next.js chat workspace uses the FastAPI conversation API through a typed
helper in `frontend/src/lib/api.ts`. It loads and lists conversations, loads
history, creates conversations, sends messages, and deletes conversations.
Conversation search is local to the loaded list.

Set `NEXT_PUBLIC_API_BASE_URL` in `frontend/.env.local`:

```text
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1
```

Run the backend and frontend in separate PowerShell terminals:

```powershell
cd backend
uvicorn app.main:app --reload --port 8000
```

```powershell
cd frontend
npm run dev
```

Rename is not supported by the backend and is disabled in the chat menu.
PDF attachments upload through the Documents API and show upload/processing
status. Successfully uploaded PDFs appear as compact chips above the composer
until a question is submitted. The document manager remains available from the
composer. Assistant replies use Qwen and stream into the chat; source
relationships are retained by the backend but are not shown below the answer.

## Verify the Setup

```powershell
cd backend
.venv\Scripts\python.exe -m pytest
```

```powershell
cd frontend
npm run lint
npm run build
```

Create `frontend/.env.local` for local frontend configuration:

```text
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1
```
