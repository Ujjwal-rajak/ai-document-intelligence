# AI Agent Work Log

This file records completed work and decisions in English.

## 2026-12-05

### Repository initialization

- Initialized an empty Git repository in `C:\Chat-gpt`.
- Created the Next.js frontend with TypeScript, Tailwind CSS, and the App Router.
- Created the FastAPI backend in the `backend` directory.
- Added a backend health endpoint at `/api/v1/health`.
- Added a frontend health status screen that calls the backend.
- Added environment examples and repository ignore rules.
- Added a backend unit test for the health endpoint.
- Confirmed Node.js, npm, Python, and Git are available.

### Current status

- Phase 1 foundation is complete and validated.
- PostgreSQL, pgvector, Redis, Ollama, and RAG components are intentionally not added yet.
- Backend health test passed: 1 test passed.
- Frontend lint passed.
- Frontend production build passed.
- Backend health endpoint returned a healthy response over HTTP.
- Frontend root route returned HTTP 200.
- The next step is Phase 2: frontend chat layout, sidebar, chat window, composer, and attachment UI.

### 2026-12-05, Phase 2

- Added a responsive ChatGPT-style chat workspace.
- Added the chat sidebar with new chat, search, rename, delete and profile controls.
- Added a chat message area with starter prompts and empty state.
- Added a message composer with Enter-to-send behavior.
- Added multiple attachment selection and attachment removal controls.
- Added root and `/chat` routes.
- Updated the application title and metadata.
- Frontend lint passed.
- Frontend production build passed.
- Both `/` and `/chat` returned HTTP 200.
- Phase 3 will add database-backed document and conversation storage.

## 2026-12-07

### Phase 1 setup verification

- Verified Node.js 22.12.0, npm 10.9.0, Python 3.10.11 and Git 2.47.1.
- Confirmed the existing backend virtual environment.
- Backend health test passed: 1 test passed.
- Frontend lint passed.
- Frontend production build passed.
- FastAPI health endpoint returned HTTP 200 with a healthy response.
- Next.js `/` and `/chat` routes returned HTTP 200.
- Added basic backend application logging.
- Updated setup verification commands in `README.md`.

### Foundation frontend integration

- Added a frontend health check for `GET /api/v1/health`.
- Added backend availability status to the chat workspace header.
- Added `NEXT_PUBLIC_API_URL` configuration for local frontend development.
- Verified frontend lint and production build.
- Verified backend health test.
- Verified live `/` and `/api/v1/health` responses.

## 2026-12-08

### Phase 4: Backend conversations API

- Added conversation creation, listing, detail/history, message, and deletion
  endpoints under `/api/v1/conversations`.
- Added Pydantic request and response schemas.
- Saves user and placeholder assistant messages in chronological sequence and
  updates the conversation timestamp.
- Added API tests for creation, listing order, history, validation, 404
  responses, and cascading conversation deletion.
- Updated README API documentation.
- Backend tests passed: 11 passed, with one existing Starlette/AnyIO warning.
- API tests use an in-memory session substitute; live PostgreSQL persistence
  was not verified because `DATABASE_URL` is not configured in the workspace.
- No migration was run and no database schema was changed.
- Files changed: `backend/app/api/conversations.py`,
  `backend/app/schemas/conversation.py`, `backend/app/main.py`,
  `backend/tests/test_conversations_api.py`, `README.md`, and
  `AGENT_WORK_LOG.md`.

### Phase 5: Frontend and backend integration

- Added a typed frontend API helper and configured
  `NEXT_PUBLIC_API_BASE_URL` for the local FastAPI API.
- Replaced starter conversations and simulated replies with API-backed
  conversation loading, creation, history, message sending, and deletion.
- Added loading and error states, duplicate-send protection, message ordering
  by sequence, and local conversation search.
- Kept rename disabled and attachments UI-only because the backend does not
  support those operations.
- Updated the root and frontend setup documentation.
- Frontend checks passed: `npm run lint` and `npm run build`.
- Backend tests passed: `.venv\Scripts\python.exe -m pytest` (11 passed, one
  existing Starlette/AnyIO deprecation warning).
- Backend configuration resolved to the PostgreSQL driver and `document_ai`
  database; credentials were not printed.
- Live browser verification against the running API created a conversation,
  sent a message, reloaded and confirmed the saved history, then deleted the
  test conversation. A follow-up GET for that test ID returned HTTP 404.
- No dependencies or database schema changes were introduced.

### Phase 6: PDF document upload and processing

- Added PDF upload, list, detail, and delete endpoints under
  `/api/v1/documents`.
- Added PDF validation, page-aware text extraction, overlapped chunking,
  UUID-based local file storage, and document/chunk persistence using the
  existing schema.
- Added 384-dimensional FastEmbed vectors using
  `BAAI/bge-small-en-v1.5`.
- Connected the chat attachment control to document upload, progress, listing,
  error handling, and deletion.
- Updated root and frontend setup documentation, environment examples, and
  ignored local document storage.
- Backend tests passed: `.venv\Scripts\python.exe -m pytest` (22 passed, one
  existing Starlette/AnyIO deprecation warning).
- Frontend checks passed: `npm run lint` and `npm run build`.
- A real PDF extraction/model check succeeded with one page, one chunk, and a
  finite 384-dimensional vector. Multi-page extraction and page references are
  covered by the backend tests.
- Live PostgreSQL upload verification was attempted using the documented
  Windows Uvicorn reload command. The API returned HTTP 503 because the local
  PostgreSQL credentials were rejected. No migration was run and no document
  record was persisted. Successful live persistence and browser upload
  verification remain blocked until valid local database credentials are set.
- No migration or database schema changes were made. OCR and RAG remain out of
  scope; uploaded documents are not yet used to generate chat responses.
- Files changed for this phase: `.env.example`, `.gitignore`, `README.md`,
  `frontend/README.md`, `backend/app/core/config.py`, `backend/app/main.py`,
  `backend/app/api/documents.py`, `backend/app/schemas/document.py`,
  `backend/app/services/__init__.py`,
  `backend/app/services/document_processing.py`,
  `backend/app/services/document_storage.py`, `backend/requirements.txt`,
  `backend/tests/test_documents_api.py`,
  `frontend/src/lib/api.ts`, and
  `frontend/src/components/chat/ChatWorkspace.tsx`.

### Phase 7: Ollama RAG chat

- Replaced FastEmbed with Ollama `/api/embed` using configurable
  `mxbai-embed-large:latest`; document and query vectors are validated as
  finite 1024-dimensional vectors.
- Added configurable Ollama URL, model names, request timeout, retrieval
  top-k, and minimum similarity settings. Ollama requests use bounded output
  and map service failures/timeouts to HTTP errors.
- Added pgvector cosine retrieval filtered by the configured embedding model
  and dimension. Qwen receives retrieved document context and recent
  conversation turns, and answers without inventing citations.
- Saved assistant messages and ranked chunk sources in the existing
  `message_chunk_sources` table. Conversation responses/history now include
  filename, page number, retrieval rank, and score.
- Updated the frontend to show source filenames and page numbers below
  assistant answers.
- No migration is required: the existing migration defines `embedding` as
  unbounded `vector`, and the existing dimension metadata constraint supports
  the 1024-dimensional vectors. Existing BGE embeddings are preserved and
  filtered out of Mxbai retrieval.
- Removed `fastembed` from backend requirements. No package was installed;
  `httpx` was already a project dependency.
- Automated Ollama HTTP calls are mocked in tests. Live local Ollama checks
  passed: both configured models appeared in `/api/tags`, `/api/embed`
  returned a 1024-dimensional vector, and `/api/chat` returned a non-empty
  answer.
- Backend tests passed: `.venv\Scripts\python.exe -m pytest` (34 passed, one
  existing Starlette/AnyIO deprecation warning).
- Frontend checks passed: `npm run lint` and `npm run build`.
- PostgreSQL was not connected to and no migration was run. Live retrieval,
  message persistence, and source-row persistence against PostgreSQL remain
  unverified.
- Files changed: `.env.example`, `README.md`, `AGENT_WORK_LOG.md`,
  `frontend/README.md`, `backend/app/core/config.py`,
  `backend/app/services/ollama.py`, `backend/app/services/rag.py`,
  `backend/app/services/document_processing.py`,
  `backend/app/api/documents.py`, `backend/app/api/conversations.py`,
  `backend/app/schemas/conversation.py`, `backend/requirements.txt`,
  `backend/tests/test_ollama.py`, `backend/tests/test_rag.py`,
  `backend/tests/test_documents_api.py`,
  `backend/tests/test_conversations_api.py`, `frontend/src/lib/api.ts`, and
  `frontend/src/components/chat/ChatWorkspace.tsx`.

### Phase 8: Completion verification

- Added a FastAPI SQLAlchemy error handler that logs the exception type and
  returns a generic HTTP 503 JSON response. Added a regression test for
  database query failures.
- Backend tests passed: `.venv\Scripts\python.exe -m pytest` (35 passed, one
  existing Starlette/AnyIO deprecation warning).
- Frontend checks passed: `npm run lint` and `npm run build`.
- Live backend API checks passed for conversation creation, the no-indexed-
  documents response, PDF validation failures (415, 422, 422 and 413), upload,
  Mxbai metadata (1024 dimensions), one-page extraction and persisted chunk
  count.
- Live RAG check passed with the installed Ollama models. Qwen answered
  `The project renewal date is 17 March 2032.` The returned source matched
  the uploaded test PDF, page 1, rank 1, with a retrieval score.
- A second question and conversation history confirmed persisted messages,
  sequence ordering, and source data. The test conversation and its test
  document were deleted successfully (204); no pre-existing documents were
  deleted.
- Direct read-only PostgreSQL checks and `alembic current` could not connect
  because the shell's configured database credentials were rejected. No
  migration was run. Database-backed API operations, pgvector retrieval, and
  history/source reads did succeed through the already-running backend, but
  direct extension/table/revision inspection remains unverified.
- Browser verification passed at the configured `http://localhost:3000`
  origin: created a test conversation, uploaded a one-page PDF, received the
  expected Qwen answer and filename/page source, asked a second question,
  refreshed, and confirmed both answers and sources persisted.
- Deleted the test conversation through the UI and confirmed its API GET
  returned 404 while the pre-existing conversation remained. Deleted the
  test PDF through the UI and confirmed its record returned 404, the stored
  file was removed, and the documents list returned to its original count.
- Frontend checks on the alternate port 3001 were blocked by the existing
  CORS allowlist, so no CORS change was made. The intended browser workflow
  was completed on port 3000.
- `git diff --check` reports CRLF line endings as whitespace in the existing
  worktree; `git -c core.whitespace=cr-at-eol diff --check` passes.
- No schema changes, migration, dependency installation, or unrelated code
  changes were made for this phase.
- Files changed for this phase: `README.md`, `AGENT_WORK_LOG.md`,
  `backend/app/main.py`, and `backend/tests/test_conversations_api.py`.

### Streaming chat answers and source-list removal

- Updated the conversation message endpoint to stream answer tokens as
  newline-delimited JSON, followed by a persisted-message event or an error.
- Updated the chat workspace to render answer text as it arrives and removed
  the separate visible Sources list. Source relationships remain persisted
  and available through the API.
- Documented the streaming response contract in the root and frontend READMEs.
- Backend tests passed: `.venv\Scripts\python.exe -m pytest` (38 passed, one
  existing Starlette/AnyIO deprecation warning).
- Frontend checks passed: `npm run lint` and `npm run build`.
- Live browser streaming and PostgreSQL persistence were not re-verified for
  this change.

### Collapsible uploaded-documents panel

- The document list now collapses after a successful upload. The Documents
  header reopens it, keeping document deletion available.
- Failed or mixed-success upload batches stay expanded so upload errors remain
  visible.
- Updated the root and frontend READMEs to describe the panel behavior.
- Frontend checks passed: `npm run lint` and `npm run build`.
- Browser check confirmed the existing document list can be hidden and
  reopened. A new upload was not performed, so the automatic collapse after
  upload was not live-tested.

### Temporary uploaded-PDF chips

- Replaced the persistent document list bar with a compact floating chip for
  newly uploaded PDFs. The chip disappears when a question is submitted.
- Kept a small document-manager button in the composer for viewing and
  deleting uploaded files. Upload progress and failures remain visible.
- Updated the root and frontend READMEs.
- Frontend checks passed: `npm run lint` and `npm run build`.
- Browser check confirmed document management opens from the composer without
  keeping the full list visible by default. Upload-chip appearance and
  post-submit dismissal were not live-tested.
