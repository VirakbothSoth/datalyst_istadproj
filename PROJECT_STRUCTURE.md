# Data Analyst Agent: Project Structure

## 1. What This Project Is

A web app called "Datalyst" where a user uploads a CSV file (for example, sales or customer data) and asks questions in plain English, such as:

- "Which region had the biggest drop in sales last quarter?"
- "Show me a chart of revenue by month."
- "Which columns best predict whether a customer leaves?"

An **AI agent** answers. Instead of the AI guessing from memory, it is given a small set of **tools** (Python functions that read the data, make charts, or train a simple model). It decides which tool to use, looks at the result, and explains it in plain language.

### Key terms used in this document

| Term | Meaning |
|---|---|
| **LLM** | Large language model, the AI that reads text and writes replies (here: Gemini models) |
| **API** | A way for your code to send a request to an LLM over the internet and get a reply |
| **Tool / function calling** | You describe your Python functions to the LLM. Instead of answering directly, it can reply "please run this function with these arguments". Your code runs it and sends the result back |
| **Agent** | An LLM that can call tools in a loop until it has enough information to answer |
| **Agent loop** | The code that repeats: ask the LLM, run any requested tool, send the result back, until the LLM gives a final answer |
| **Schema** | A structured description of a tool (name, purpose, parameters and their types) that the LLM reads to know how to use it |
| **Eval (evaluation)** | A set of test questions with known correct answers, used to measure how well the agent performs |
| **Rate limit / quota** | The cap a free API puts on how many requests or tokens you can use per minute or day |

---

## 2. Technology Stack

| Layer | Choice | What it does |
|---|---|---|
| Language | Python 3.11+ | All the code |
| Environment | `venv` + `pip`, `requirements.txt` | Isolated, reproducible install |
| LLM client | `openai` Python SDK | Talks to Gemini through its OpenAI-compatible endpoint |
| LLM models | Google Gemini API (free tier) | Primary and fallback models |
| Data handling | `pandas`, `numpy` | Load, clean, filter and aggregate the CSV |
| Machine learning | `scikit-learn` | Train a simple prediction model on request |
| Charts | `matplotlib` | Draw charts and save them as PNG images |
| Validation | `pydantic` | Check that the arguments the LLM sends to a tool are valid before running anything |
| Configuration | `python-dotenv` | Load API keys from a `.env` file |
| User interface | `streamlit` | File upload, chat box, and chart display in a few dozen lines |
| Testing | `pytest` | Automated tests for each tool |
| Evaluation | Plain Python script + JSON test cases | Measure the agent's accuracy |
| Logging | Python `logging` | Record every LLM call and tool call for debugging |

> **Check before you start:** current Gemini model names and the OpenAI-compatible base URL. Free-tier models and limits change, so use Google's docs.

### Deliberately left out
- **Agent frameworks** (LangChain, LangGraph and similar): writing the loop yourself is short (around 30 lines) and teaches how agents actually work.
- **Vector databases and document search**: not needed for this idea.
- **Docker, cloud hosting, databases**: out of scope. A README with run instructions is enough.
- **Letting the LLM write and run its own code**: unsafe and hard to test. Fixed, validated tools are safer and easier to evaluate.

---

## 3. Gemini Primary and Fallback Models

Both models are called through one function, `call_llm(messages, tools)`.

| Situation | Use | Why |
|---|---|---|
| Normal runs and the final demo | **Primary Gemini model** | Usually the stronger or preferred model |
| Primary model hits HTTP 429 or 5xx | **Fallback Gemini model** | Keeps the app working after one primary retry |
| Comparing models in your write-up | **Both configured models** | Run the same test set with a selected primary model |

Practical notes:
- Free tiers have per-minute and daily caps. Keep the test set small (10 to 15 questions) and avoid re-running it after every tiny change.
- Free tiers may let the provider use your inputs to improve its products. Use public or sample CSVs only.
- Smaller or open models can be less reliable at tool calling. Keep tool descriptions short and parameters simple.

### Routing logic
1. Try `GEMINI_MODEL`.
2. On HTTP 429 or 5xx, wait briefly and retry once.
3. If it still fails, switch to `GEMINI_FALLBACK_MODEL` and log the switch.
4. If both model calls fail, show the user a clear error message.

---

## 4. How the Agent Works

```
User question + uploaded CSV
          |
          v
   +--> Send question, conversation so far, and tool descriptions to the LLM
   |      |
   |      v
   |   Does the LLM ask to run a tool?
   |      |                         |
   |     yes                       no
   |      |                         |
   |      v                         v
   |   Validate the arguments   Show the final answer to the user
   |      |
   |      v
   |   Run the tool (pandas / scikit-learn / matplotlib)
   |      |
   +------+  Add the tool's result to the conversation
```

Rules:
- Maximum **6 rounds** per question, then stop with a message, so a confused agent cannot loop forever.
- If a tool fails, the error text goes back to the LLM so it can try a different approach.
- Every LLM call and tool call is written to a log file.

### Example walkthrough
**User:** "What is the average order value by country?"
1. The LLM sees the question and the list of tools. It asks to run `describe_dataset` to learn the column names.
2. The code runs it and returns the column list.
3. The LLM asks to run `query_data` with `column="order_value"`, `operation="mean"`, `group_by="country"`.
4. The code validates the arguments, runs the pandas calculation, and returns a table.
5. The LLM writes a short plain-English summary of the table. Done.

---

## 5. The Agent's Tools

| Tool | Inputs | Returns |
|---|---|---|
| `describe_dataset()` | none | Column names, data types, missing values, basic statistics |
| `query_data(column, operation, filters, group_by)` | Operation from a fixed list: count, sum, mean, min, max | A small results table |
| `plot_chart(x, y, kind)` | `kind` is one of bar, line, scatter, histogram | File path of the saved PNG |
| `train_model(target, task)` | `task` is regression or classification | Accuracy metrics and the most important columns |
| `explain_metric(name)` *(optional)* | A metric such as precision or R-squared | A plain-English explanation |

Each tool has four parts:
1. A short, clear **description** the LLM reads.
2. A **schema** listing its parameters and types.
3. A **pydantic model** that validates the arguments.
4. A **pytest test** with known inputs and expected outputs.

---

## 6. Project Layout

```
data-agent/
├── README.md                 # how to install and run
├── PROJECT_STRUCTURE.md      # this file
├── API_SETUP.md              # getting API keys, environment variables
├── requirements.txt
├── .env                      # your real keys (never commit)
├── .env.example              # template with empty values (commit this)
├── .gitignore
├── app.py                    # Streamlit user interface
├── agent.py                  # the agent loop
├── llm.py                    # call_llm(): model retry and fallback
├── tools.py                  # tool functions and their schemas
├── schemas.py                # pydantic models for tool arguments
├── prompts.py                # system prompt (the agent's instructions)
├── config.py                 # reads environment variables
├── sample_data/              # public CSV files for demo and tests
├── outputs/                  # generated charts
├── logs/                     # run logs
├── tests/
│   └── test_tools.py
└── evals/
    ├── cases.json            # test questions with expected answers
    ├── run_evals.py          # runs the agent on every case and scores it
    └── results/              # saved results, one file per model
```

### `requirements.txt`
```
openai
pandas
numpy
scikit-learn
matplotlib
pydantic
python-dotenv
streamlit
pytest
```

### What each core file does
- **`config.py`**: reads keys, model names, and settings from the environment.
- **`llm.py`**: the only place that talks to Gemini. Handles model retries and fallback.
- **`tools.py` and `schemas.py`**: the real work (data analysis), plus the descriptions the LLM reads.
- **`agent.py`**: the loop from Section 4. It knows nothing about pandas or specific providers.
- **`prompts.py`**: the instructions that tell the LLM its role, for example: "You are a data analyst. Use the tools to answer. Never invent numbers."
- **`app.py`**: the web interface only.

---

## 7. Testing the Agent (Evals)

Unit tests check that each tool works. **Evals** check whether the agent as a whole makes good decisions.

- **Test set:** 10 to 15 questions about one sample dataset, each with a known correct answer and the tool that should be used.
- **What to measure:**
  - *Tool selection accuracy:* did it call the expected tool?
  - *Answer correctness:* does the final answer contain the expected value?
  - *Rounds used* and *failures* (errors or hitting the 6-round cap).
- **Runs:** one run per primary model, saved in `evals/results/`, so you can compare them.
- **Failure notes:** record 2 or 3 real failures and what you changed to fix them. This is valuable material for your write-up.

Example test case (`evals/cases.json`):
```json
{
  "question": "What is the average price by category?",
  "expected_tool": "query_data",
  "expected_answer_contains": "Electronics: 249.50"
}
```

---

## 8. Build Order

1. **Setup:** create the environment, get an API key working (see `API_SETUP.md`), and confirm `call_llm` returns a reply.
2. **First tools:** `describe_dataset` and `query_data`, each with tests.
3. **Agent loop:** one full round trip (question, tool call, result, answer), then add the 6-round cap and error handling.
4. **More tools:** `plot_chart` and `train_model`.
5. **Evals:** write the test cases, run them with selected primary models, save the results.
6. **Interface and polish:** Streamlit app, README, and a short write-up of results and failure cases.

## 9. Scope

- **Must have:** 3 to 4 tools, the agent loop with a round cap and error handling, Gemini model fallback, and eval results.
- **Nice to have:** a polished Streamlit interface, streaming (words appearing as they are generated), and a short model comparison.
- **Out of scope:** long-term memory, multiple cooperating agents, agent frameworks, deployment.