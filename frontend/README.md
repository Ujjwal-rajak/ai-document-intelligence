# Document AI frontend

The frontend is a Next.js App Router application that connects the chat
workspace to the FastAPI conversations and documents APIs.

## Local setup

From `frontend/`, create `.env.local` from the example if needed:

```powershell
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm run dev
```

Set the API base URL in `.env.local`:

```text
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1
```

Start the backend separately from `backend/`:

```powershell
uvicorn app.main:app --reload --port 8000
```

The frontend API helper reads `NEXT_PUBLIC_API_BASE_URL`. It also accepts the
legacy `NEXT_PUBLIC_API_URL` setting, and defaults to the local API URL above.

## Chat behavior

- Conversations and message history load from the backend.
- New chats, messages, and deletions use the `/api/v1/conversations` endpoints.
- Assistant replies use retrieved document chunks and stream into the chat as
  they are generated.
- Source relationships are persisted by the backend, but the chat UI does not
  render a separate sources list.
- PDF files selected with the attachment control upload to
  `POST /api/v1/documents`.
- Upload progress and server-side processing status are shown in the composer.
- Successfully uploaded PDFs appear as compact chips above the composer until
  a question is submitted. The document manager remains available from the
  composer, where uploaded documents can be deleted.
- Chat search filters the conversations already loaded in the browser.
- Rename is disabled because the API does not provide a rename endpoint.
- Only PDFs are accepted. OCR is not available for scanned/image-only files.
- Answers use the configured Ollama embedding and chat models. Run Ollama and
  make both models available before asking document questions.
- The MVP does not include authentication or user isolation.

## Checks

```powershell
npm run lint
npm run build
```
