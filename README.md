# Datalyst: Data Analyst Agent

Datalyst's primary application is a React + Vite frontend backed by a FastAPI
service in `backend/`. Users can upload CSV and document files, ask questions,
and use fixed Python tools to inspect data, calculate results, create charts,
or train a simple model. `backend/app.py` is an older Streamlit interface that
is still available separately.

The agent loop validates tool arguments and sends tool errors back to the model.
The app never lets the model write or execute arbitrary Python code.

## Setup

Requirements: Python 3.11.9 (matching the local `venv`; the Community Cloud
Python version dropdown must match it).

From the project root in Windows PowerShell:

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
```

Edit `backend\.env` and add:

- `ALPHA_API_KEY`, `ALPHA_MODEL`, and optionally `ALPHA_FALLBACK_MODEL`
- `BETA_API_KEY` and `BETA_MODEL`, plus optional Gamma equivalents
- Optionally, `GROQ_API_KEY` and `GROQ_MODEL` to enable Groq
- Configure distinct `ALPHA_API_KEY`, `BETA_API_KEY`, and `GAMMA_API_KEY`
  values for the three Gemini key slots. Each slot has its own model and can
  optionally set a fallback model; credentials remain backend-only.
- A non-empty `APP_PASSWORD` to unlock the app

The model names and base URLs should be current provider values. See
[API_SETUP.md](API_SETUP.md) for details.

Check both configured models without using the app:

```powershell
venv\Scripts\python.exe backend\check_keys.py
```

## Run the React + FastAPI app

Start the API from the project root:

```powershell
venv\Scripts\python.exe -m uvicorn backend.api:app --reload
```

In a second terminal, start the frontend:

```powershell
cd frontend
npm install
npm run dev
```

Configure `VITE_API_URL` in `frontend/.env` when the API is not available at
the local Vite proxy address.

## Older Streamlit app

Streamlit UI:

```powershell
venv\Scripts\python.exe -m streamlit run backend\app.py
```

Upload a CSV in the sidebar or use the included fake sample dataset. Enter a
question in the chat box. Tool calls and chart paths appear in the expandable
tool-call section.

## Data privacy

The workspace password is shared. Anyone who has it can see and delete every
saved chat and uploaded document. The app does not provide separate user
accounts or per-person data access.

Free-tier Gemini content may be used to improve Google products and may be
reviewed by humans. Upload only public or sample files. Do not upload
sensitive, confidential, or personal data.

## Run tests

Run the full mocked test suite:

```powershell
venv\Scripts\python.exe -m pytest backend\tests -q
```

Run one test file:

```powershell
venv\Scripts\python.exe -m pytest backend\tests\test_tools.py -q
```

`backend\requirements-dev.txt` installs the pinned runtime requirements plus pytest.
The tests use mocked LLM calls and do not consume API quota.

## Run evaluations

The eval script loads `backend\evals\cases.json`, runs the agent on the included sample
CSV, and saves a timestamped JSON result under `backend\evals\results\`.

Run one case with the default provider order:

```powershell
venv\Scripts\python.exe backend\evals\run_evals.py --provider auto --limit 1
```

Prefer Groq for an evaluation or prompt run:

```powershell
venv\Scripts\python.exe backend\evals\run_evals.py --provider groq
venv\Scripts\python.exe backend\run_prompts.py --provider groq
```

The script prints tool-selection accuracy, answer accuracy, average rounds,
and error count. It does not cache responses.

Run the model-free document extraction baseline:

```powershell
venv\Scripts\python.exe backend\evals\run_document_evals.py
```

The 30 synthetic cases cover text, Markdown, CSV, DOCX, and PDF, including
multilingual text, tables, long files, rotated and scan-like PDFs, malformed
files, and limits. Results are recorded in
`backend\evals\document_baseline.json`. The report measures extraction,
diagnostics, and whether expected answer evidence survived parsing; it does
not measure LLM answer quality or citation accuracy.

Run the model-backed document answer and citation evaluation:

```powershell
venv\Scripts\python.exe backend\evals\run_document_answer_evals.py --provider auto --delay 1
```

This sends 29 synthetic questions to the configured provider order and records
answers, provider/model, latency, expected answer evidence, source citations,
page citations, quoted evidence, and the not-found path in
`backend\evals\document_answer_v2.json`. Provider calls may use API quota.
The v1 filename-only run is preserved in
`backend\evals\document_answer_pre_v2.json`. These phrase and exact-match
metrics are screening measures; review individual outputs before treating
them as semantic accuracy.

## Run prompt examples

Edit the question list in `backend\run_prompts.py`, then run:

```powershell
venv\Scripts\python.exe backend\run_prompts.py
```

Choose a preferred provider with `--provider gemini`, `--provider groq`, or
`--provider auto` (the configured order):

```powershell
venv\Scripts\python.exe backend\run_prompts.py --provider groq
```

The script writes its transcript to the local, git-ignored `backend\run_results.md`.
Additional build and debugging prompt templates are in [examples/prompts.md](examples/prompts.md).

## Architecture overview

- `backend/`: Python analysis engine (`agent.py`, `tools.py`, `llm.py`, `config.py`), Streamlit UI (`app.py`), FastAPI API (`api.py`, `chat_store.py`, `document_utils.py`), tests, evals, and sample data.
- `frontend/`: React + Vite + Tailwind UI (`src/`).

The agent loop has four main steps:

1. `backend\app.py` (or `backend\api.py`) collects the CSV and question.
2. `agent.py` adds the system prompt, history, and question to a message list.
3. `call_llm()` tries the configured providers in `PROVIDER_ORDER`. On HTTP
   429, 5xx, or timeout, it retries the current attempt once before continuing.
4. If the model requests a tool, `agent.py` validates the arguments with
   Pydantic, runs the fixed Python function, and sends its JSON result back to
   the model. It loops until the model gives a final answer or reaches the
   configured round limit.

The fixed tools are:

- `describe_dataset`: columns, types, missing values, and statistics
- `query_data`: filters and fixed aggregations
- `get_rows`: return individual rows, optionally sorted and filtered
- `plot_chart`: save a PNG chart
- `train_model`: simple classification or regression

## Limitations

- Gemini and Groq rate limits and model availability can change.
- Smaller models can choose the wrong tool or send malformed arguments.
- The app works with one CSV at a time.
- The sample dataset is fake and public; do not upload sensitive data.
- Evaluation answer matching is simple substring matching, so it is not a
  complete measure of answer quality.

## One-page write-up skeleton

### Goal

What problem does Datalyst solve? What user question or homework goal does the
project demonstrate? Add a short description of the intended audience.

### Design choices

Why was a manual agent loop used instead of an agent framework?

Why use fixed tools instead of allowing arbitrary code?

- The model cannot invent Python or execute untrusted commands.
- Tool arguments are validated before execution.
- Tool behavior can be tested independently.
- Errors can be returned to the model as text.

Why use the configured provider order and optional Groq fallback? What
trade-offs did the project consider?

### Evaluation results

Run the evaluation with the selected primary model and record actual results.
Do not fill these placeholders until the JSON files have been inspected.

| Run | Tool selection accuracy | Answer accuracy | Average rounds | Errors |
|---|---:|---:|---:|---:|
| Preferred provider: Gemini | `[value]` | `[value]` | `[value]` | `[value]` |
| Preferred provider: Groq | `[value]` | `[value]` | `[value]` | `[value]` |

For both model runs, list the case count and the result JSON filename.

### Failure cases and fixes

Add 2 to 3 real failures from evaluation logs or test runs.

1. **Failure:** `[describe what happened]`
   **Cause:** `[observed root cause]`
   **Fix:** `[smallest change made]`
   **Result:** `[what changed after re-running]`

2. **Failure:** `[describe what happened]`
   **Cause:** `[observed root cause]`
   **Fix:** `[smallest change made]`
   **Result:** `[what changed after re-running]`

3. **Failure:** `[describe what happened]`
   **Cause:** `[observed root cause]`
   **Fix:** `[smallest change made]`
   **Result:** `[what changed after re-running]`

### What I would improve next

- Add better answer-quality scoring beyond substring checks.
- Improve tool descriptions and schemas from real failures.
- Add a more complete Streamlit error and loading experience.
- Expand the eval set without exceeding free-tier limits.
