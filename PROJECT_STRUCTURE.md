# Datalyst: Data Analyst and Document Chat

## 1. Goal and migration status

Datalyst is a Streamlit app for asking plain-English questions about tabular
data and uploaded documents. CSV/XLSX questions use the existing pandas tools;
PDF, DOCX, TXT, and Markdown questions retrieve relevant text chunks and cite
the source document and page or position. Conversations, extracted chunks, and
small CSV/XLSX uploads are stored in Neon Postgres so they survive app restarts.

This document describes the target after migration. The current repository is
still the CSV-focused app; the migration plan at the end separates the additions
into runnable, testable phases.

## 2. Technology stack

| Area | Choice | Reason |
|---|---|---|
| Language | Python 3.11.9 (local `venv`; Community Cloud Python dropdown must match it) | Matches the local virtual environment (3.11.9) and is supported by Community Cloud while receiving security updates. |
| UI and hosting | Streamlit + Streamlit Community Cloud | Keeps the current simple UI and offers a free GitHub-connected deployment. |
| LLM calls | OpenAI Python SDK with Gemini and optional Groq OpenAI-compatible endpoints | Preserves the existing provider routing and avoids provider-specific chat SDKs. |
| Agent | Existing hand-written tool loop | Keeps tool execution explicit, bounded, and testable without an agent framework. |
| Tabular data | pandas, NumPy, scikit-learn, matplotlib | Reuses the existing CSV analysis, optional XLSX loading, model, and chart tools. |
| Document extraction | pypdf, python-docx, built-in text handling | Extracts PDF pages, DOCX paragraphs, and TXT/MD text without OCR or a large document framework. |
| XLSX engine | openpyxl | Required by pandas to read `.xlsx` files. |
| Persistent database | Neon Postgres pooled connection + psycopg 3 | Stores conversations, messages, document text/chunks, and small tabular uploads. `DATABASE_URL` must use Neon's pooled connection string (hostname ends in `-pooler`). The storage layer must reconnect and retry on first use after idle; if prepared-statement errors appear, set psycopg's `prepare_threshold=None`. A direct driver and parameterized SQL avoid ORM complexity. |
| Document retrieval | PostgreSQL full-text search (`tsvector` + GIN) | Simple, no separate vector service or embedding API cost; sufficient for a small homework/demo corpus. |
| Configuration | `python-dotenv`, environment variables, and Streamlit `st.secrets` | Supports local `.env` use and Community Cloud secrets without committing credentials. |
| Validation and tests | Pydantic + pytest with mocked providers | Keeps validated tool schemas and quota-free tests. |
| Results and charts | Streamlit display from memory (`BytesIO`) | Avoids relying on non-persistent app-container files. |

`EMBEDDING_MODEL` is reserved for a later optional vector-search experiment and
is blank by default. Current Gemini documentation lists `gemini-embedding-2`
and `gemini-embedding-001`, but the live free-tier quota is project/model
specific and must be checked in AI Studio. Full-text search avoids relying on
an embedding quota in the baseline.

### Deliberately not included

- Vercel, FastAPI, agent frameworks, and heavy ORM packages.
- OCR: scanned/image-only PDFs are rejected with a clear “no extractable text”
  message rather than silently indexed as empty.
- Persistent charts on local disk. Charts are generated as bytes and shown in
  the current Streamlit session.

## 3. Target architecture

```text
Browser
  |
  v
Streamlit Community Cloud (app.py)
  |-- shared-password gate + display name
  |-- conversation list and chat UI
  |-- upload limits and in-memory chart display
  |
  +--> config.py: st.secrets in Cloud; catches StreamlitSecretNotFoundError
  |                (Streamlit 1.68.0) and falls back to environment/.env
  |
  +--> agent.py: bounded hand-written loop + hand-written tool schemas
  |      |-- CSV/XLSX tools: pandas, scikit-learn, matplotlib
  |      |-- document tools: list, full-text search, section retrieval
  |      +--> llm.py: Gemini primary/fallback, optional Groq
  |
  +--> storage.py (psycopg, parameterized SQL; pooled DATABASE_URL,
  |                reconnect/retry after idle, prepare_threshold=None)
         |
         v
       Neon Postgres
         |-- conversations and messages
         |-- documents and extracted chunks + tsvector index
         +-- small CSV/XLSX originals as BYTEA
```

### Conversation and context rules

- Each conversation belongs to a user-provided display name. This is a simple
  namespace, not verified identity.
- Store every message, tool-call request, and tool result with a timestamp;
  include the answering provider/model when available.
- Send the latest 12 chat message records (roughly six exchanges) plus a compact
  summary of older messages (target: at most 300 words). Keep complete
  assistant-tool/tool-result groups together even if that means slightly
  exceeding 12 records. Do not send the entire database history to the LLM.
- Keep the existing maximum agent-round limit. Add a conservative request cap
  (suggested: 10 user questions per browser session per hour); explain that a
  session-local cap is not strong abuse prevention and can be reset by opening
  a new session.

## 4. Persistence schema proposal

Use one reviewed `schema.sql` file and apply it in the Neon SQL Editor. Do not
add a migration framework or ORM for this project. The proposed tables are:

| Table | Minimal columns and purpose |
|---|---|
| `conversations` | `id` UUID primary key, `display_name`, `title`, `summary`, `created_at`, `updated_at`. Scopes the history to the entered display name. |
| `messages` | `id` BIGSERIAL, `conversation_id` FK, `role`, `content`, `tool_calls` JSONB, `tool_results` JSONB, `provider`, `model`, `created_at`. Store tool arguments and results as JSON, not in executable form. |
| `documents` | `id` UUID primary key, `conversation_id` FK, `name`, `type`, `size_bytes`, `status`, `created_at`, nullable `binary_content` BYTEA. Retain the original only for accepted small CSV/XLSX uploads. |
| `document_chunks` | `id` BIGSERIAL, `document_id` FK, `chunk_index`, `text`, nullable `page_number`, `position`, and `search_vector` TSVECTOR with a GIN index. `position` supports paragraph/section/line references where page numbers do not exist. |

Use parameterized psycopg queries for all values. Use Neon's pooled
`DATABASE_URL` (hostname ends in `-pooler`), reconnect and retry on the first
use after idle, and set psycopg's `prepare_threshold=None` if prepared-statement
errors appear. Create tables/indexes only from the checked-in `schema.sql`;
never interpolate user text into SQL.

## 5. Data and upload boundaries

These are conservative **application limits to implement**, not limits imposed
by Streamlit or Neon:

- Maximum 5 MiB per uploaded file; maximum 50 PDF pages.
- Maximum 2 MiB for CSV/XLSX files retained in `documents.binary_content`.
  Larger tabular files are rejected instead of being kept only in temporary
  container storage.
- Bound extracted text and chunk count (initial target: 500 chunks/document)
  to protect Neon storage and LLM context. Make the actual limit explicit in
  the UI.
- PDFs with no extractable text (likely scanned/image-only) receive a message
  that OCR is unsupported; do not create an apparently successful empty
  document.
- PDF citations use page numbers. DOCX, TXT, and MD citations use a stable
  paragraph/section/line position, because their page layout is not intrinsic
  to the file.
- CSV/XLSX data is reloaded from stored bytes when a conversation is reopened.
  Never depend on Streamlit's local filesystem for a file that must persist.
- Build charts into memory and pass image bytes to Streamlit; do not depend on
  an `outputs/` directory in production.

## 6. Tools and prompt behavior

Keep all current CSV tools, their hand-written OpenAI-compatible tool schemas,
Pydantic argument validation, and mocked tests:

- `describe_dataset()`
- `query_data(column, operation, filters, group_by)`
- `get_rows(sort_by, order, limit, filters)`
- `plot_chart(x, y, kind)` — return/display image bytes instead of a persistent
  path in the deployed app.
- `train_model(target, task)`

Add document tools with equally explicit schemas and Pydantic validation:

- `list_documents()` — list documents attached to the active conversation.
- `search_documents(query, document_id=None, top_k=5)` — full-text search over
  indexed chunks, returning excerpts plus source name and page/position.
- `get_document_section(document_id, page)` — retrieve the requested PDF page
  or corresponding page-like section; for DOCX/TXT/MD, resolve the stored
  `position` and cite that position.

The system prompt should tell the agent to:

1. Use CSV/XLSX tools for numerical questions, aggregates, rows, charts, and
   model training.
2. Use document tools for questions about written content, and cite the
   document name plus PDF page or text position.
3. Use both sets of tools only when a question genuinely combines sources.
4. Answer small talk directly without a tool.
5. Never invent results or claim a document was searched if a tool failed.

## 7. Target repository layout

```text
datalyst_istadproj/
├── README.md
├── PROJECT_STRUCTURE.md
├── API_SETUP.md
├── requirements.txt              # direct dependencies pinned to tested versions
├── .env.example                  # local template only; no real credentials
├── .gitignore                    # ignore .env and .streamlit/secrets.toml
├── .streamlit/
│   └── secrets.toml.example      # template only; never commit secrets.toml
├── app.py                        # Streamlit conversation/document UI
├── agent.py                      # bounded hand-written agent loop
├── llm.py                        # Gemini/Groq routing, retries, model metadata
├── config.py                     # st.secrets in Cloud; dotenv/env locally
├── tools.py                      # existing tabular tools and tool schemas
├── schemas.py                    # Pydantic models for all tool arguments
├── prompts.py                    # CSV/document/small-talk instructions
├── storage.py                    # small psycopg persistence helpers
├── schema.sql                    # one source of truth for Postgres schema/indexes
├── documents.py                  # PDF/DOCX/TXT/MD extraction, chunks, FTS
├── check_keys.py
├── run_prompts.py                # keep; add document and persistence scenarios
├── sample_data/
│   └── sample_sales.csv
├── tests/
│   ├── test_tools.py
│   ├── test_agent.py
│   ├── test_storage.py
│   └── test_documents.py
└── evals/
    ├── cases.json
    ├── run_evals.py               # keep; add document cases
    └── results/
```

The `.streamlit/secrets.toml.example` contents are documented in
[API_SETUP.md](API_SETUP.md). The real `.streamlit/secrets.toml` is local-only
and ignored by `.gitignore`; `.env` is also ignored. Keep both out of Git.

## 8. Free deployment and verified platform constraints

Deploy from GitHub with Community Cloud, select the repository, branch, and
root `app.py` entrypoint. Keep a single root `requirements.txt` with exact
versions of the tested direct dependencies. The local `venv` is Python
**3.11.9**. In Advanced settings, the Community Cloud **Python version dropdown
must match it** by selecting Python **3.11**; the dropdown selects the
major/minor series, while the local patch version is 3.11.9. Community Cloud
currently defaults to Python 3.12. Re-test on the selected version before
deployment.

Current Community Cloud documentation says:

- Apps without traffic sleep after **12 hours**. A viewer can wake one from the
  sleeping page; allow startup time before a demo.
- The resource page lists approximate ranges explicitly dated **February
  2024**: CPU 0.078–2 cores, memory 690 MB–2.7 GB, and storage up to 50 GB.
  These are February 2024 figures and may have changed. The page warns limits
  may change without notice; these are not guaranteed allocations and I could
  not verify a newer published per-app guarantee.
- Community Cloud runs apps in the United States. A process/container restart
  is not durable storage; use Postgres for anything that must survive.
- Only one private app is allowed at a time. A private-repository deployment
  starts private; sharing settings can restrict it to invited viewers.

### Risks for this app

- pandas, scikit-learn, matplotlib, PDF parsing, and Excel parsing can use
  significant memory and increase cold-start/install time. Keep uploads,
  DataFrames, model-training rows, and plot sizes bounded; avoid loading
  multiple large files at once.
- Each agent question may use multiple model calls, tool calls, retries, and
  provider fallbacks. Keep the existing round limit, cap questions, limit the
  history sent to models, and show a busy state.
- Streamlit's local disk is not the database. Generated charts are ephemeral;
  regenerate after reload if needed.
- Neon free tier currently includes 100 CU-hours per project/month, 1 GB Postgres
  storage per project (20 GB total per account), and 5 GB public network egress
  per project/month. `DATABASE_URL` must be Neon's pooled connection string
  (hostname ends in `-pooler`), not the direct string. Neon free computes scale
  to zero after 5 minutes idle and have no uptime SLA, so storage code must
  reconnect and retry on the first use after idle. If prepared-statement errors
  appear through the pooler, set psycopg's `prepare_threshold=None`. Large
  stored files/chunks can exhaust the storage budget.
- Gemini free-tier access is limited to certain models; rate limits depend on
  model/project and change. Gemini's pricing and terms pages say free-tier
  content may be used to improve Google products and may be reviewed by humans.
  Upload only public or sample files; do not send confidential or sensitive
  documents to free model tiers. Confirm Groq's current free-tier data handling
  and quotas before using it with private documents.
- A shared password is a lightweight demo barrier, not real authentication.
  If the app is public, anyone who learns the password can spend the shared
  model quota and submit data. Prefer Community Cloud's private-app access
  controls for a personal or classroom demo.
- This plan uses keyword/full-text retrieval, not semantic retrieval. It may
  miss paraphrases; embedding search is a later option only after checking
  current model availability and free quota.

## 9. Migration plan (each phase has a runnable check)

1. **Freeze the baseline and deployment setup.** Pin the exact direct package
   versions that pass locally; keep `.streamlit/secrets.toml` and `.env`
   ignored and keep `.streamlit/secrets.toml.example` as the template. Confirm
   the local `venv` is Python 3.11.9 and that the Community Cloud Python version
   dropdown is set to match it (Python 3.11). Confirm `config.py` catches
   `StreamlitSecretNotFoundError` (Streamlit 1.68.0) and falls back to
   environment variables and `.env`, the README and Streamlit sidebar privacy
   note say free-tier Gemini content may be used to improve Google products and
   may be reviewed by humans and that only public or sample files should be
   uploaded, and the Community Cloud resource numbers are recorded as February
   2024 figures that may have changed. Document that `DATABASE_URL` must be Neon's
   pooled (`-pooler`) connection string, with reconnect/retry on first use
   after idle and psycopg `prepare_threshold=None` if prepared-statement errors
   appear. Run `python -m pip install -r requirements.txt`,
   `python -m pytest -q`, and `streamlit run app.py`.
2. **Add Neon persistence.** Create the four tables/indexes in `schema.sql`,
   add small `storage.py` methods, and implement local/cloud configuration
   precedence. Run a connection check, apply `schema.sql` in Neon SQL Editor,
   and run mocked storage tests plus a conversation create/read/delete smoke
   test against a development Neon branch.
3. **Persist chat and access controls.** Add conversation selection/new/rename/
   delete, shared-password gate, display-name scope, a per-session request cap,
   and last-12-message-plus-summary context. Verify restart/reload persistence
   and password rejection locally; run all mocked tests.
4. **Support structured uploads.** Add bounded CSV/XLSX ingestion, keep the
   original bytes in Postgres only under 2 MiB, reload them on conversation
   reopen, and preserve the existing tabular tools. Test file-size rejection,
   reload, and existing CSV regression tests.
5. **Add document ingestion and retrieval.** Add PDF/DOCX/TXT/MD extraction,
   page/position-aware chunks, Postgres full-text index, and the three validated
   document tools. Test each format, citations, size/page limits, and scanned
   PDF empty-text handling with fixtures and mocked DB calls.
6. **Integrate and harden.** Update prompt routing, save tool calls/results and
   provider/model metadata, render chart bytes from memory, add request limits,
   and update eval/run_prompts cases. Run `pytest`, a small local demo, and
   `run_prompts.py` without relying on local persistent files.
7. **Deploy and demo.** Push to GitHub, create the Community Cloud app from
   `app.py`, choose the tested Python version, paste secrets in App settings,
   select private access where possible, and verify Neon connection and cold
   start. For a demo, wake the app 10 minutes early, test a small sample file,
   and keep a local run available as backup.

## 10. Existing files: keep, change, add, and retire

**Keep:** `llm.py` provider routing, the hand-written agent-loop design,
`run_prompts.py`, `evals/run_evals.py`, sample CSV, and existing mocked tests.
Preserve and extend all existing CSV tools, schemas, and evaluations.

**Change during migration:** `app.py`, `agent.py`, `config.py`, `tools.py`,
`schemas.py`, `prompts.py`, `requirements.txt`, `.gitignore`, `check_keys.py`,
`run_prompts.py`, eval cases/runner, `README.md`, and this documentation.
`.env.example` gains storage, access, and optional embedding settings.

**Add:** `schema.sql`, `storage.py`, `documents.py`,
`.streamlit/secrets.toml.example`, and focused persistence/document tests.

**Retire after the in-memory chart migration:** production dependence on
`outputs/` and local `logs/` files. No existing source file or application code
is removed in this documentation-only step.

## 11. Sources and limits checked

Checked 2026-12-17:

- [Community Cloud deployment](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
- [Community Cloud app dependencies and Python versions](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)
- [Community Cloud secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)
- [Community Cloud app limits and hibernation](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)
- [Community Cloud sharing and private apps](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app)
- [Streamlit secrets management](https://docs.streamlit.io/develop/concepts/connections/secrets-management)
- [Neon current plans and free limits](https://neon.com/docs/introduction/plans)
- [Neon connection pooling](https://neon.com/docs/connect/connection-pooling)
- [Neon scale to zero](https://neon.com/docs/introduction/scale-to-zero)
- [Neon configuring scale to zero](https://neon.com/docs/guides/scale-to-zero-guide)
- [Neon compute lifecycle](https://neon.com/docs/introduction/compute-lifecycle)
- [Neon Python/psycopg connection guide](https://neon.com/docs/guides/python)
- [Gemini embedding models](https://ai.google.dev/gemini-api/docs/embeddings)
- [Gemini pricing and free-tier terms](https://ai.google.dev/gemini-api/docs/pricing)
- [Gemini API terms](https://ai.google.dev/gemini-api/docs/terms)
- [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
