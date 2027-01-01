# Datalyst project structure

## Current stage

Datalyst's primary app is a React single-page application built with Vite in
`frontend/`, backed by a FastAPI service in `backend/`. The older Streamlit
interface remains in `backend/app.py` for local/legacy use; it is not the main
frontend or the deployment entry point. Render configuration currently defines
separate backend and static frontend services in `render.yaml`.

The app supports password-gated access, CSV analysis with fixed Python tools,
document upload and question answering, saved conversations, and Gemini/Groq
provider routing. Uploaded documents and chat records use Neon Postgres through
`backend/chat_store.py`. CSVs are used for tabular analysis; PDF, DOCX, TXT, and
Markdown files provide text context with extraction diagnostics and source
references. The repository also includes API, agent, document, and evaluation
tests and scripts.

## Technology and runtime

| Area | Current implementation |
|---|---|
| Main UI | React 18 + Vite, JavaScript/JSX, Tailwind CSS |
| API | FastAPI + Uvicorn, Python 3.11.9 |
| LLM providers | OpenAI-compatible Python SDK calls to Gemini and optional Groq |
| Agent | Hand-written bounded tool loop; Pydantic validates tool arguments |
| Tabular analysis | pandas, NumPy, scikit-learn, matplotlib |
| Document extraction | pypdf, python-docx, and built-in text handling |
| Persistent records and files | Neon Postgres via psycopg 3 and a connection pool |
| Frontend hosting config | Static Vite build; `render.yaml` and `frontend/vercel.json` are present |
| Backend hosting config | Python web service; `render.yaml` and `backend/Dockerfile` are present |
| Tests and evaluations | pytest under `backend/tests/`; scripts and cases under `backend/evals/` |

The frontend reads `VITE_API_URL` for the API base URL. In local development,
Vite proxies `/api` requests to `http://127.0.0.1:8000` as configured in
`frontend/vite.config.js`. Hosted frontend origins must be included in the
backend's comma-separated `CORS_ORIGINS` setting.

## Runtime flow

```text
Browser
  |
  v
frontend/ (React + Vite; deployed as static files)
  |  VITE_API_URL or local Vite /api proxy
  v
backend/api.py (FastAPI)
  |-- shared-password login and bearer session checks
  |-- upload, document context, dataset, conversation, and chat endpoints
  |-- backend/agent.py for CSV analysis questions
  |     |-- backend/tools.py: fixed pandas/model/chart tools
  |     +-- backend/llm.py: configured Gemini/Groq provider routing
  |-- backend/document_utils.py for extraction and diagnostics
  |-- backend/chat_store.py for saved conversations and document bytes
  v
Neon Postgres (conversations, messages, uploaded document data)
```

The React app calls the API; model credentials stay on the backend unless a
user explicitly supplies a provider key in the UI. The API checks the shared
password and returns bearer tokens. This is a shared workspace: anyone with the
password can see and delete all saved chats and uploaded documents. It does not
provide separate user accounts.

The agent runs only the fixed tools declared in `backend/tools.py`; it does not
execute model-generated Python. Tool inputs are validated before execution.
Document questions use extracted text context and source markers rather than a
separate vector database. PDF extraction can be reprocessed when its extractor
version changes.

## Persistence and deployment notes

- `backend/chat_store.py` creates/updates the Postgres tables and indexes from
  application code. The current tables use the `datalyst_` prefix; there is no
  checked-in `schema.sql` or separate migration framework.
- Conversation messages and uploaded file bytes/text/diagnostics are persisted
  in Neon. The sample sales CSV is added as a default document.
- Login sessions, login-failure counters, and loaded DataFrames are held in
  backend process memory. The backend is configured for one worker in
  `render.yaml` and `backend/Dockerfile`; a process restart clears active
  sessions and in-memory datasets. Saved CSVs can be reloaded from Postgres.
- Generated chart images are written under `backend/outputs/` and served by an
  authenticated API route. This is process-local storage, so chart files are
  not durable across restarts unless regenerated.
- Upload limits and supported formats are implemented in
  `backend/document_utils.py`: 15 MiB per file, CSV/PDF/DOCX/TXT/MD, up to 500
  PDF pages, and bounded extracted text. OCR is not included.
- Keep `backend/.env` and any frontend environment file containing local
  settings out of version control. Configure secrets through the host's
  environment settings; do not put credentials in the frontend bundle.
- Gemini and Groq model availability, quotas, and data terms vary. Upload only
  public or sample documents when using provider tiers whose handling terms
  have not been approved for private data.

## Repository map

```text
datalyst_istadproj/
├── README.md                    # setup, run, tests, evaluations, limitations
├── PROJECT_STRUCTURE.md         # this current-state architecture guide
├── API_SETUP.md                 # API/provider/database configuration notes
├── render.yaml                  # backend and static frontend service definitions
├── examples/
│   └── prompts.md               # prompt examples
├── frontend/
│   ├── package.json             # Vite scripts and React dependencies
│   ├── vite.config.js           # React plugin, alias, local API proxy
│   ├── vercel.json              # SPA route rewrite
│   ├── index.html
│   └── src/
│       ├── main.jsx             # React entry point
│       ├── App.jsx              # app state and API-connected screens
│       ├── AssistantChat.jsx    # chat UI component
│       ├── components/ui.jsx    # shared UI components
│       ├── lib/utils.js         # UI utilities
│       └── styles.css           # application styling
└── backend/
    ├── api.py                   # FastAPI routes and request handling
    ├── app.py                   # legacy Streamlit interface
    ├── agent.py                 # bounded analysis agent loop
    ├── tools.py                 # CSV tools, schemas, chart/model operations
    ├── schemas.py               # Pydantic tool argument models
    ├── llm.py                   # provider calls and fallback behavior
    ├── prompts.py               # agent and document prompt text
    ├── config.py                # environment and Streamlit secret settings
    ├── auth.py                  # shared-password comparison
    ├── chat_store.py            # Neon Postgres persistence helpers
    ├── document_utils.py        # format detection and text extraction
    ├── check_keys.py            # provider configuration check
    ├── run_prompts.py           # manual prompt runner
    ├── requirements.txt         # backend runtime dependencies
    ├── requirements-dev.txt     # runtime plus development/test dependencies
    ├── Dockerfile               # single-worker API container
    ├── sample_data/
    │   └── sample_sales.csv
    ├── tests/                   # API, auth, agent, tools, storage, eval tests
    └── evals/                   # cases, runners, and recorded evaluation output
```

## Local development

From the repository root in PowerShell, install the backend development
dependencies and configure `backend/.env` using the available template:

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
```

Run the API and frontend in separate terminals:

```powershell
venv\Scripts\python.exe -m uvicorn backend.api:app --reload
```

```powershell
cd frontend
npm install
npm run dev
```

The legacy Streamlit UI can be run separately with
`venv\Scripts\python.exe -m streamlit run backend\app.py`.

## Key current limitations

- Access uses one shared password, not individual identities or per-user data
  isolation.
- DataFrames, auth sessions, rate-limit counters, and generated charts have
  process-local state; production scaling beyond one backend worker needs a
  shared session/cache strategy and durable chart storage or regeneration.
- A CSV is the tabular dataset format. Other supported uploads are used as
  document text sources.
- Document context selection is bounded and based on extracted text; scanned
  PDFs without selectable text are not OCR'd.
- Provider quotas and model behavior can affect answer quality. Evaluation
  phrase matching is a screening measure, not a complete quality score.

For setup commands, environment variables, and evaluation workflows, see
[README.md](README.md) and [API_SETUP.md](API_SETUP.md).
