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
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs.

## Health Endpoint

`GET /api/v1/health`

## Verify the Setup

```powershell
cd backend
.venv\Scripts\python.exe -m pytest tests/test_health.py
```

```powershell
cd frontend
npm run lint
npm run build
```

Create `frontend/.env.local` for a local frontend configuration:

```text
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```
