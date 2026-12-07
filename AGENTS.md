# Repository Agent Instructions

## Repository overview

- This is a monorepo for a Document AI platform.
- `frontend/` is a Next.js 16 App Router application using React 19, TypeScript, Tailwind CSS, and the `@/*` alias.
- `backend/` is a FastAPI application using Pydantic and pytest.
- Phase 1 is the health-check foundation. Chat, attachment, authentication, database, and document-processing behavior may be prototype UI only until explicitly implemented.
- Read [README.md](README.md) and [AGENT_WORK_LOG.md](AGENT_WORK_LOG.md) before starting multi-step work.

## Working rules

- Make the smallest complete change that satisfies the request. Preserve existing behavior and avoid unrelated refactoring.
- Keep frontend and backend responsibilities separate: Next.js owns presentation and browser interactions; FastAPI owns HTTP APIs and server-side processing.
- Do not add PostgreSQL, Redis, Ollama, vector search, authentication, or new services unless the task explicitly requests them.
- Use English for code, comments, commits, logs, and documentation.
- Use Windows PowerShell syntax for repository commands. Do not assume Unix shell tools or shell operators.
- Keep generated dependencies and build output out of source changes. The worktree may contain unrelated user changes; do not revert or overwrite them.

## Frontend instructions

- Work from `frontend/` for frontend commands.
- Follow the App Router structure under `src/app/`. Keep reusable UI under `src/components/`.
- Use the existing `@/` import alias and strict TypeScript settings.
- Preserve existing client/server boundaries. Mark components that use hooks or browser APIs with `"use client"`.
- Match the existing Tailwind utility style and the slate/indigo visual language.
- Preserve responsive behavior and accessible labels for controls.
- Next.js 16 APIs, conventions, and file structure may differ from older knowledge. Before changing framework behavior, inspect `frontend/node_modules/next/dist/docs/` and heed deprecation warnings. The `frontend/AGENTS.md` Next.js upgrade and deprecation reminders are also authoritative.
- Do not perform real file uploads or document processing without an explicit backend contract. Keep attachment state in the UI until that contract exists.

### Frontend commands

```powershell
cd frontend
npm install
npm run dev
npm run lint
npm run build
npm run start
```

After a focused frontend change, run `npm run lint` and `npm run build` when dependencies are installed.

## Backend instructions

- Work from `backend/` for backend commands.
- Put API application code in `app/`; FastAPI routes, models, middleware, and app configuration currently live in `app/main.py`.
- Use Pydantic models for request and response schemas.
- Return stable HTTP status codes and JSON error bodies. Preserve CORS behavior for `http://localhost:3000` and `http://127.0.0.1:3000` unless requirements change it.
- Use async route handlers and narrow blocking work with the appropriate async or thread-safe pattern.
- Use typed return values and preserve the existing `/api/v1` route prefix convention.
- Tests use FastAPI `TestClient` and pytest. Add focused tests beside `backend/tests/`.

### Backend commands

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
pytest
```

For health API changes, at minimum run `pytest tests/test_health.py` from `backend/`.

## Validation

- Validate only the smallest relevant test/build surface first, then expand when the change affects shared behavior.
- For full-stack changes, verify both the frontend and backend: run frontend lint/build and backend pytest.
- Report exact commands run and any failures. Do not claim a check passed unless it completed successfully.
- If generated or environment-specific files prevent validation, state the blocker clearly rather than changing dependencies silently.

## Change documentation

- Update `README.md` for setup or public behavior changes.
- Update `AGENT_WORK_LOG.md` only when the user asks for work-log maintenance or when repository practice requires it.
- Do not add planning documents or status summaries unless explicitly requested.
