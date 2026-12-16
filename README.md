# Datalyst: Data Analyst Agent

Datalyst is a Streamlit app where a user uploads a CSV and asks questions in
plain English. A Gemini or optional Groq model chooses fixed Python tools to inspect data,
calculate results, create charts, or train a simple model.

The agent loop validates tool arguments and sends tool errors back to the model.
The app never lets the model write or execute arbitrary Python code.

## Setup

Requirements: Python 3.11 or newer.

From the project root in Windows PowerShell:

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Edit `.env` and add:

- `GEMINI_API_KEY`
- `GEMINI_MODEL` for the primary model
- `GEMINI_FALLBACK_MODEL` for the fallback model
- Optionally, `GROQ_API_KEY` and `GROQ_MODEL` to enable Groq
- A non-empty `APP_PASSWORD` to unlock the app

The model names and base URLs should be current provider values. See
[API_SETUP.md](API_SETUP.md) for details.

Check both configured models without using the app:

```powershell
venv\Scripts\python.exe check_keys.py
```

## Run the app

```powershell
venv\Scripts\python.exe -m streamlit run app.py
```

Upload a CSV in the sidebar or use the included fake sample dataset. Enter a
question in the chat box. Tool calls and chart paths appear in the expandable
tool-call section.

## Run tests

Run the full mocked test suite:

```powershell
venv\Scripts\python.exe -m pytest -q
```

Run one test file:

```powershell
venv\Scripts\python.exe -m pytest tests/test_tools.py -q
```

`requirements-dev.txt` installs the pinned runtime requirements plus pytest.
The tests use mocked LLM calls and do not consume API quota.

## Run evaluations

The eval script loads `evals/cases.json`, runs the agent on the included sample
CSV, and saves a timestamped JSON result under `evals/results/`.

Run one case with the default provider order:

```powershell
venv\Scripts\python.exe evals/run_evals.py --provider auto --limit 1
```

Prefer Groq for an evaluation or prompt run:

```powershell
venv\Scripts\python.exe evals/run_evals.py --provider groq
venv\Scripts\python.exe run_prompts.py --provider groq
```

The script prints tool-selection accuracy, answer accuracy, average rounds,
and error count. It does not cache responses.

## Run prompt examples

Edit the question list in `run_prompts.py`, then run:

```powershell
venv\Scripts\python.exe run_prompts.py
```

Choose a preferred provider with `--provider gemini`, `--provider groq`, or
`--provider auto` (the configured order):

```powershell
venv\Scripts\python.exe run_prompts.py --provider groq
```

The script writes its transcript to the local, git-ignored `run_results.md`.
Additional build and debugging prompt templates are in [examples/prompts.md](examples/prompts.md).

## Architecture overview

The agent loop has four main steps:

1. `app.py` collects the CSV and question.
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