# API, Storage, and Streamlit Community Cloud Setup

This is the deployment plan for the post-migration app. The current app does
not yet persist conversations or accept all document formats; follow the
phased plan in [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md) before deploying
those features.

## 1. Configuration values

Local development reads `.env` (loaded with `python-dotenv`) and environment
variables. When hosted on Streamlit Community Cloud, `config.py` reads
`st.secrets`. In the current implementation, process environment variables
(including values loaded from `.env`) are checked first, then `st.secrets`,
then safe non-secret defaults. Streamlit 1.68.0 raises
`StreamlitSecretNotFoundError` when no `secrets.toml` exists; `config.py`
catches that exception so local environment variables and `.env` continue to
work. Never log or display key values.

| Name | Required | Purpose |
|---|---|---|
| `ALPHA_API_KEY` | For Alpha | Alpha's Gemini API key |
| `ALPHA_MODEL` | For Alpha | Primary Gemini chat model |
| `ALPHA_FALLBACK_MODEL` | Recommended | Alpha's fallback Gemini chat model |
| `ALPHA_BASE_URL` | No | Defaults to `https://generativelanguage.googleapis.com/v1beta/openai/` |
| `BETA_API_KEY` / `BETA_MODEL` | Optional | Beta's separate Gemini key and primary model |
| `BETA_FALLBACK_MODEL` / `BETA_BASE_URL` | No | Optional Beta fallback model and API base URL |
| `GAMMA_API_KEY` / `GAMMA_MODEL` | Optional | Gamma's separate Gemini key and primary model |
| `GAMMA_FALLBACK_MODEL` / `GAMMA_BASE_URL` | No | Optional Gamma fallback model and API base URL |
| `GROQ_API_KEY` | Optional | Enables Groq attempts |
| `GROQ_MODEL` | Optional | Groq chat model |
| `GROQ_BASE_URL` | No | Defaults to `https://api.groq.com/openai/v1` |
| `PROVIDER_ORDER` | No | Defaults to `alpha,alpha:fallback,beta,beta:fallback,gamma,gamma:fallback,groq` |
| `DATABASE_URL` | Required after persistence phase | Neon Postgres pooled SSL connection string (hostname ends in `-pooler`); reconnect and retry on first use after idle |
| `APP_PASSWORD` | Required for public/demo gate | Shared password; not a user account |
| `EMBEDDING_MODEL` | Optional, unused with initial full-text retrieval | Reserved for a future vector-search option |
| `MAX_AGENT_ITERATIONS` | No | Agent round cap; current default is `6` |
| `LOG_LEVEL` | No | Logging verbosity; current default is `INFO` |

### Local `.env`

Copy the tracked template, then edit your private local copy:

```powershell
Copy-Item .env.example .env
```

Set distinct Alpha, Beta, and Gamma Gemini keys and the model names for each
configured slot. Groq remains optional; if used, set both its key and model.
After creating a Neon database, set `DATABASE_URL` to Neon's pooled
connection string (the hostname ends in `-pooler`). Set a long, non-reused
`APP_PASSWORD` for local tests of the password gate. Leave `EMBEDDING_MODEL`
empty while using PostgreSQL full-text search.

### Streamlit secrets template

The tracked template is `.streamlit/secrets.toml.example`:

```toml
ALPHA_API_KEY = ""
ALPHA_MODEL = ""
ALPHA_FALLBACK_MODEL = ""
ALPHA_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
BETA_API_KEY = ""
BETA_MODEL = ""
BETA_FALLBACK_MODEL = ""
BETA_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GAMMA_API_KEY = ""
GAMMA_MODEL = ""
GAMMA_FALLBACK_MODEL = ""
GAMMA_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GROQ_API_KEY = ""
GROQ_MODEL = "openai/gpt-oss-20b"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
PROVIDER_ORDER = "alpha,alpha:fallback,beta,beta:fallback,gamma,gamma:fallback,groq"
DATABASE_URL = ""
APP_PASSWORD = ""
EMBEDDING_MODEL = ""
MAX_AGENT_ITERATIONS = 6
LOG_LEVEL = "INFO"
```

Never commit the real `.streamlit/secrets.toml`. `.gitignore` already ignores
both `.env` and `.streamlit/secrets.toml`.

## 2. Create and connect Neon Postgres

1. Sign in at [Neon Console](https://console.neon.tech/) and create a project.
   Choose a region near the app's users; Community Cloud currently hosts apps
   in the United States, so a US region is a sensible demo default.
2. In the project, open **Connect**, select the branch, database, and role, and
   copy the **pooled** connection string. `DATABASE_URL` must be Neon's pooled
   connection string; its hostname ends in `-pooler`. Do not use the direct
   connection string for the app. Keep the SSL parameters Neon provides
   (typically `sslmode=require`; current strings may also include
   `channel_binding=require`).
3. Store that value as `DATABASE_URL` in local `.env`. For Streamlit Cloud, add
   the same key/value to the app's Secrets settings. Do not paste it into source
   files or GitHub.
4. Apply the single reviewed `schema.sql` from the Neon SQL Editor. The app will
   use psycopg 3 with parameterized SQL; there is no ORM or migration tool.
5. Test a create/read/delete conversation flow against a development branch
   before pointing the app at the branch holding demo data.

Because Neon Free computes scale to zero after **5 minutes** idle, the first
database use after an idle period may need to wake the compute and open a fresh
connection. The storage layer should reconnect and retry on first use after
idle. If prepared-statement errors appear through the pooler, set psycopg's
`prepare_threshold=None`; this disables automatic prepared statements. Do not
use SQL-level `PREPARE`/`EXECUTE` through the pooler.

Neon's current Free plan (checked 2026-12-17) includes **100 CU-hours per
project/month**, **1 GB Postgres storage per project** (20 GB total per
account), and **5 GB public network egress per project/month**. Free compute
scales to zero after **5 minutes** idle and the free plan has no uptime SLA.
These limits change; check Neon's plan page before relying on them. Store small
CSV/XLSX originals only, with an application cap of **2 MiB per spreadsheet
or CSV**. This cap is deliberately below the database ceiling because
documents, chunks, indexes, chat history, and indexes also consume storage.

## 3. Upload and document limits

Initial application policy (not a Streamlit platform quota):

- At most **5 MiB per uploaded file**.
- At most **50 pages per PDF**.
- Retain CSV/XLSX source bytes in Postgres only when at most **2 MiB**.
- Do not add OCR in the first release. If PDF extraction produces no text,
  show: “No selectable text was found. This may be a scanned PDF; scanned
  documents are not supported yet.”
- Cite PDFs as `filename, page N`; cite DOCX/TXT/MD using a stable stored
  section/paragraph/line position.

Keep these limits explicit in the uploader and reject oversize files before
parsing. Parse spreadsheets with pandas/openpyxl and keep memory use bounded.

## 4. Document search and embeddings

Start with PostgreSQL full-text search (`tsvector`, GIN index) on extracted
chunks. It avoids embedding calls, extra services, and embedding vectors in
Postgres; for this small prototype it is the simplest reliable first step.
Expect keyword search to miss some paraphrases.

`EMBEDDING_MODEL` is deliberately optional and blank in the templates. Current
Gemini docs list `gemini-embedding-2` as the latest embedding model and
`gemini-embedding-001` for text. However, the docs say model limits vary by
project/model and must be checked in AI Studio; I could not verify a guaranteed
free-tier quota for the selected embedding models. Do not enable vector search
until the active model's free access and quota are confirmed in the project's
AI Studio rate-limit view. If later enabled, use the same model for all indexed
chunks and queries, and plan a re-embedding migration when it changes.

## 5. Streamlit Community Cloud deployment

### Prepare GitHub

- Push the app to the GitHub repository. The app entrypoint `app.py` and one
  `requirements.txt` should be at the repository root.
- Pin exact versions for all direct Python dependencies in `requirements.txt`
  after testing them together locally. The migrated app will need the existing
  libraries plus `psycopg[binary]`, `pypdf`, `python-docx`, and `openpyxl`.
  Keep test and runtime dependencies explicit; do not check in a `venv`.
- Run the full mocked test suite, verify the local app, and ensure the real
  `.env` and `.streamlit/secrets.toml` are ignored before pushing.

### Create the app

1. Sign into [Streamlit Community Cloud](https://share.streamlit.io/) with
   GitHub and select **Create app** → **Yup, I have an app**.
2. Select this GitHub repository, the deployment branch (usually `main`), and
   `app.py` as the main file path.
3. Open **Advanced settings**. The local `venv` is Python **3.11.9**. Community
   Cloud's Python version dropdown must match it: select Python **3.11** (the
   dropdown selects the major/minor series, while the local patch version is
   3.11.9). The current docs say Community Cloud defaults to Python 3.12 and
   supports released Python versions still receiving security updates. If
   3.11 is unavailable, choose a supported version and test the pinned
   dependencies on that exact version first.
4. Paste the contents of the secrets template (with real values filled in)
   into the **Secrets** field, then deploy. Afterward, update them under the
   app workspace → **Settings** → **Secrets**. Never upload the real file to
   GitHub.
5. Check the Cloud logs, test a small CSV and a short text document, and verify
   that a conversation still appears after a browser refresh/restart.

Community Cloud redeploys from GitHub when the repository changes. Keep
`requirements.txt` at the root and avoid conflicting dependency manifests.

### Privacy, password gate, and request cap

- Recommended: deploy from a **private GitHub repository** and set the app's
  Sharing setting to **Only specific people can view this app**. Community
  Cloud currently permits one private app at a time; invited viewers sign in.
- If the app must be public, require the shared `APP_PASSWORD` from
  `st.secrets` before showing the chat. Then ask for a display name to scope
  conversations. A display name is user-entered and not verified identity.
- Add an initial cap of **10 questions per Streamlit browser session per
  hour**, in addition to the existing maximum agent rounds. Explain that
  session-local limits are a speed bump, not abuse-resistant rate limiting:
  visitors can open a new session and a shared password can be forwarded.
- Free-tier Gemini content may be used to improve Google products and may be
  reviewed by humans. Upload only public or sample files; do not upload
  sensitive, confidential, or personal information to Gemini's free tier.
  Confirm the current Groq terms before using Groq with private data.

### Cold starts and demo readiness

Community Cloud sleeps apps after **12 hours without traffic**. A visitor can
request that the app wake; startup and dependency initialization then take
time. Neon Free separately sleeps idle database compute after five minutes, so
the first database operation may also have wake latency; the storage code must
reconnect and retry on that first use after idle. For a demo, visit the app
about 10 minutes early, wait for it to load, run a small test question, and
keep a local run/sample dataset ready as a backup. Do not promise a fixed
wake-up time.

### Current platform limits and risks

The current Community Cloud management page publishes approximate resource
ranges from **February 2024** that may have changed: **0.078–2 CPU cores**,
**690 MB to 2.7 GB memory**, and **up to 50 GB storage**. The page warns that
limits may change without notice and apps may be throttled or stopped for
exceeding them. I could not verify a newer guaranteed per-app allocation; treat
these as February 2024 approximate ranges, not current capacity guarantees.
Community Cloud runs apps in the US and hibernates after 12 idle hours.

Pandas, scikit-learn, matplotlib, openpyxl, and PDF parsing all compete for
limited app memory. Large uploads, multiple simultaneous DataFrames, model
training, long histories, and six-round tool loops can make the app slow or
exceed resources. Enforce the application file/page caps, limit model rows,
keep only bounded context, and render charts in memory instead of writing
production files.

Neon Free's 1 GB database size and 100 CU-hour compute budget are also shared
constraints. Uploaded tabular bytes and document chunks persist and can fill
storage; provide a delete-conversation/document workflow and monitor Neon
usage. Neither Cloud nor Neon free service guarantees uninterrupted uptime.

## 6. References checked on 2026-12-17

- [Community Cloud deploy, Python selector, and secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
- [Community Cloud app resource limits and 12-hour hibernation](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)
- [Community Cloud private/public sharing](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app)
- [Community Cloud secrets management](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)
- [Streamlit secrets management](https://docs.streamlit.io/develop/concepts/connections/secrets-management)
- [Neon plans and free limits](https://neon.com/docs/introduction/plans)
- [Neon connection pooling](https://neon.com/docs/connect/connection-pooling)
- [Neon scale to zero](https://neon.com/docs/introduction/scale-to-zero)
- [Neon configuring scale to zero](https://neon.com/docs/guides/scale-to-zero-guide)
- [Neon compute lifecycle](https://neon.com/docs/introduction/compute-lifecycle)
- [Neon Python and psycopg connection guide](https://neon.com/docs/guides/python)
- [Gemini embedding models](https://ai.google.dev/gemini-api/docs/embeddings)
- [Gemini free tier and pricing](https://ai.google.dev/gemini-api/docs/pricing)
- [Gemini API terms](https://ai.google.dev/gemini-api/docs/terms)
- [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
