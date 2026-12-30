# Datalyst Frontend

This folder contains the React + Tailwind workspace with ShadCN-style UI primitives, backed by the Python analysis, Streamlit, and FastAPI services in `../backend`.

## Requirements

- Python **3.11.9**, matching the root `venv`. If the Streamlit app (`backend/app.py`) is deployed on Streamlit Community Cloud, its Python version dropdown must match (select Python 3.11).
- Node.js and npm for the React frontend.

## Start locally

From the repository root, install the backend requirements and the frontend packages:

```powershell
venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm.cmd install
```

In one terminal, start the FastAPI server from `backend`:

```powershell
cd backend
..\venv\Scripts\python.exe -m uvicorn api:app --reload --port 8000
```

In another terminal, start Vite from `frontend`:

```powershell
cd frontend
npm.cmd run dev
```

Open the local Vite URL. The frontend proxies `/api` requests to `http://127.0.0.1:8000`.

The API reads `backend/.env` through the shared `backend/config.py`. The shared config catches `StreamlitSecretNotFoundError` (Streamlit 1.68.0) when no `secrets.toml` exists and falls back to environment variables and `.env`. Set `APP_PASSWORD` to a non-empty value and configure at least one LLM provider before using the app. Provider API keys stay on the server. CSVs are loaded in API memory for analysis and are limited to 15 MB; uploaded CSVs are also saved in Neon. Chart PNGs are written to `backend/outputs/`.

## Data privacy

Free-tier Gemini content may be used to improve Google products and may be reviewed by humans. Upload only public or sample files. Do not upload sensitive, confidential, or personal data.

## Shared configuration and platform notes

- Chat history and uploaded documents are saved in Neon. The API creates its `datalyst_conversations`, `datalyst_messages`, and `datalyst_documents` tables automatically. Documents retain their original file and extracted text; supported types are CSV, PDF, DOCX, TXT, and Markdown, up to 15 MB each. CSV documents can be opened as searchable, paginated tables. Documents and conversations are shared by users of this single-password workspace.
- Referenced document excerpts are sent to the configured LLM provider to answer questions. Upload only files you are permitted to share; Gemini free-tier privacy terms apply.
- CSVs are loaded into API memory for analysis and their original files are stored in Neon. The sample sales CSV is seeded as the default document and sample dataset.
- `DATABASE_URL` must be Neon's pooled connection string (hostname ends in `-pooler`). The API retries transient connection errors and uses psycopg's `prepare_threshold=None`.
- Community Cloud resource figures in the parent project docs are from February 2024 and may have changed.

## Production build & deployment

```powershell
npm.cmd run build
```

Two ways to deploy the split `backend/` + `frontend/` stack:

1. **Render Blueprint (`../render.yaml`):** Connect the repository in Render to provision both `datalyst-backend` (`rootDir: backend`, `--workers 1`) and `datalyst-frontend` (`rootDir: frontend`, static site). Set `VITE_API_URL` on the frontend to the backend URL, and set `CORS_ORIGINS` on the backend to the frontend URL (along with `APP_PASSWORD`, `DATABASE_URL`, and LLM provider keys).
2. **Vercel (`frontend/`) + Render / Railway / Fly.io (`backend/Dockerfile`):**
   - Deploy `backend/` as a single-worker persistent service (`--workers 1` is required because `SESSIONS`, `DATASETS`, and generated `outputs/` charts are stored per instance).
   - Deploy `frontend/` on Vercel (uses `frontend/vercel.json`) with `VITE_API_URL=https://<your-backend-host>`.
   - Set `CORS_ORIGINS=https://<your-frontend-host>` on the backend.

## API endpoints

- `POST /api/login`, `POST /api/logout`
- `GET /api/providers`
- `GET /api/conversations`, `GET /api/conversations/{id}`, `DELETE /api/conversations/{id}`
- `GET /api/documents`, `POST /api/documents`, `DELETE /api/documents/{id}`
- `POST /api/documents/{id}/open`, `GET /api/datasets/{id}/table`
- `POST /api/datasets/sample`
- `POST /api/chat` (saves the completed turn and referenced document IDs to Neon)
- `GET /api/charts/{filename}`
