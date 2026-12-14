# Example Prompts for AI Coding Assistants

Ready-to-paste prompts for building the Data Analyst Agent with Claude Code, Cursor, GitHub Copilot, or similar tools. They follow the build order in `PROJECT_STRUCTURE.md`.

## How to use these

1. Put `PROJECT_STRUCTURE.md` and `API_SETUP.md` in your project folder so the assistant can read them.
2. Paste **Prompt 0** into your assistant's standing-instructions file (see the table below).
3. Run the prompts **one at a time, in order**. Review what it wrote, run it, and commit before moving on.
4. Never paste your real API keys into a chat. Keys live only in your local `.env` file.

| Tool | Where Prompt 0 goes |
|---|---|
| Claude Code | `CLAUDE.md` in the project root |
| Cursor | `.cursor/rules/project.mdc` (or Rules settings) |
| GitHub Copilot | `.github/copilot-instructions.md` |
| Any chat-based assistant | Paste at the start of the conversation |

> This is homework, so make sure you understand every file you keep. Use the "Understand it" prompts in Section 3 after each step. You will probably be asked to explain your code.

---

## 1. Prompt 0: Project Context (standing instructions)

```text
You are helping me build a "Data Analyst Agent" as a homework project.

WHAT IT IS
A Streamlit app where a user uploads a CSV and asks questions in plain English.
An LLM answers by calling tools (Python functions) in a loop. Read
PROJECT_STRUCTURE.md for the full design and API_SETUP.md for configuration.

RULES
- Python 3.11+. Use only these libraries: openai, pandas, numpy, scikit-learn,
  matplotlib, pydantic, python-dotenv, streamlit, pytest. Ask before adding any other.
- Do NOT use agent frameworks (LangChain, LangGraph, etc.). Write the agent loop by hand.
- Do NOT let the LLM write or execute arbitrary code. Only fixed, validated tools.
- All LLM calls go through one function, call_llm(messages, tools), in llm.py.
  The primary and fallback Gemini models are reached via the openai SDK with the
  same base URL and API key. Never import provider-specific SDKs.
- Never hardcode API keys, model names, or base URLs. Read them from environment
  variables through config.py (see API_SETUP.md for the variable names).
- Every tool needs: a short description for the LLM, a JSON schema, a pydantic
  model that validates its arguments, and a pytest test.
- The agent loop stops after MAX_AGENT_ITERATIONS rounds (default 6).
- Tool errors are returned to the LLM as text, not raised to the user.
- Log every LLM call and tool call with Python's logging module. Never log API keys.
- Keep the code simple, readable, and commented where the logic is not obvious.
  This is a learning project: prefer clarity over cleverness.
- Follow the file layout in PROJECT_STRUCTURE.md. Do not create extra files
  unless needed, and tell me when you do.
- Work on one task at a time. After finishing, summarize what you changed and how
  to run it.
```

---

## 2. Build Prompts

### Prompt 1: Scaffold and configuration

```text
Set up the project skeleton described in PROJECT_STRUCTURE.md, section 6.

Create:
- the folder structure (empty placeholder files are fine for files we have not built yet)
- requirements.txt with exactly the libraries listed
- .gitignore (include .env, venv/, __pycache__/, outputs/, logs/)
- .env.example exactly as shown in API_SETUP.md
- config.py that loads variables with python-dotenv and exposes them as constants,
  with the defaults listed in API_SETUP.md
- a small sample_data/ CSV (about 50 rows, columns such as date, region, category,
  price, quantity, customer_churned) that is clearly fake and safe to share

Do not write any LLM or agent code yet. Show me how to create a venv and install
requirements.
```

### Prompt 2: LLM layer with fallback

```text
Write llm.py.

Requirements:
- A function call_llm(messages, tools=None) that returns the model's response message.
- It uses the openai SDK, creating one client with the Gemini key and base URL from
  config.py.
- The primary model is GEMINI_MODEL and the fallback is GEMINI_FALLBACK_MODEL.
- On a rate-limit error (429) or server error (5xx), wait briefly, retry the primary
  model once, then fall back to GEMINI_FALLBACK_MODEL. Log each retry and fallback.
- If both models fail, raise a clear custom exception.
- It must support tool calling (the tools parameter in the OpenAI chat format).
- Include a function that tells me which model actually answered, so the UI and
  the evals can record it.

Also write check_keys.py (as in API_SETUP.md, section 5) and a pytest test for the
fallback logic that uses mocked clients, so it does not use real API quota.
```

### Prompt 3: First tools

```text
Write the first two tools in tools.py and their pydantic models in schemas.py:

1. describe_dataset(): returns column names, dtypes, missing-value counts, and basic
   statistics for the loaded DataFrame.
2. query_data(column, operation, filters, group_by): operation must be one of
   count, sum, mean, min, max. filters is an optional list of simple conditions
   (column, comparator, value). group_by is optional. Return a small result table
   as a dict or JSON-friendly structure (cap the number of rows returned).

Requirements:
- The DataFrame is passed in or held in a small context object, not read from a
  global.
- Validate arguments with pydantic. If a column does not exist, return a helpful
  error message listing valid columns.
- Provide a TOOL_SCHEMAS list in the OpenAI function-calling format, with short,
  clear descriptions.
- Write tests/test_tools.py with at least 3 tests per tool using sample_data
  (normal case, missing column, invalid operation).
```

### Prompt 4: The agent loop

```text
Write agent.py with the agent loop.

Requirements:
- A function run_agent(question, df, history=None) that:
  1. builds the messages (system prompt from prompts.py, history, the question)
  2. calls call_llm with TOOL_SCHEMAS
  3. if the model requests tool calls, validates and runs each one, appends the
     tool results to the messages in the correct format, and loops
  4. returns the final answer when the model replies without a tool call
- Stop after MAX_AGENT_ITERATIONS and return a polite message explaining it could
  not finish.
- If a tool raises or fails validation, send the error text back to the model as
  the tool result so it can try again.
- Return a result object containing: final answer, list of tool calls made (name,
  arguments, result), number of rounds used, and which provider answered.

Also write prompts.py with a system prompt that tells the model it is a careful data
analyst, must use the tools to get numbers, must never invent values, should call
describe_dataset first when unsure about columns, and should explain results briefly
in plain English.

Add a small script or test that runs the loop with a fake call_llm (scripted
responses) so we can verify the loop logic without any API calls.
```

### Prompt 5: Remaining tools

```text
Add two more tools to tools.py, schemas.py, and TOOL_SCHEMAS:

1. plot_chart(x, y, kind): kind is one of bar, line, scatter, histogram. Use
   matplotlib, save a PNG to outputs/ with a unique filename, close the figure, and
   return the file path. Validate that columns exist and are suitable for the chart.
2. train_model(target, task): task is regression or classification. Use scikit-learn
   with a train/test split. Handle categorical columns with simple encoding and drop
   rows with missing values in used columns. Return the metrics (R-squared and MAE
   for regression; accuracy, precision, recall for classification) and the top 5
   most important features. Keep the model simple (for example, linear/logistic
   regression or a small random forest).

Write pytest tests for both, including at least one bad-input case each.
```

### Prompt 6: Evals

```text
Create the evaluation system in evals/.

1. evals/cases.json: write 12 cases for sample_data. Each case has: question,
   expected_tool, and expected_answer_contains (a string or number that must appear in
   the final answer). Include simple lookups, a group-by, a chart request, a
   model-training request, and 2 cases that should NOT need any tool (for example
   asking what a metric means).
2. evals/run_evals.py: a script that takes a --model option,
   loads the cases, runs the agent on each one, and records: whether the expected
   tool was called, whether the answer contains the expected value, rounds used,
   and any error.
3. Print a summary table and save the full results as JSON in evals/results/ with the
   model and a timestamp in the filename.
4. Cache nothing that would hide real failures, but add a --limit option so I can run
   just a few cases and save free-tier quota.

Compute the numbers by comparing actual outputs, never by assuming.
```

### Prompt 7: Streamlit interface

```text
Write app.py using Streamlit.

Features:
- Sidebar: CSV upload, a preview of the first rows, and a field to choose the
  primary Gemini model.
- Main area: a chat interface. Keep the conversation in st.session_state.
- Show the assistant's answer, and below it an expandable "Show tool calls" section
  listing each tool, its arguments, and its result.
- If a tool produced a chart (PNG path), display the image.
- Show which model answered and how many rounds were used.
- Show friendly error messages (no stack traces) if both models fail.
- Do not log or display API keys.

Keep it under about 150 lines. Tell me the command to run it.
```

### Prompt 8: README and write-up

```text
Write README.md for this project:
- what it does (2 to 3 sentences)
- setup steps (venv, install, .env, check_keys.py)
- how to run the app, the tests, and the evals
- an architecture overview (the agent loop in short)
- a Limitations section with honest notes (free-tier limits, smaller models can pick
  the wrong tool, only works on one CSV at a time)

Then draft a one-page write-up skeleton with headings for: goal, design choices
(including why fixed tools instead of arbitrary code), eval results table for both
providers, 2 to 3 failure cases and fixes, and what I would improve next. Leave
placeholders for results; do not invent numbers.
```

---

## 3. Utility Prompts (use any time)

### Understand it
```text
Explain agent.py to me as if I am new to agents. Walk through the code in the order
it runs, using the example question "What is the average price by region?". Then
ask me 3 questions to check that I understood it.
```

### Review it
```text
Review the code in this project for: bugs, security problems (especially anything
that could leak API keys or run untrusted input), unclear code, and missing tests.
List findings by priority. Do not change any files yet.
```

### Fix a failing test
```text
This test fails: [paste the test name and the error output].
First explain the root cause in plain language. Then propose the smallest fix and
apply it. Do not change the test unless the test itself is wrong, and tell me if so.
```

### Debug the agent
```text
The agent gave a wrong or unexpected answer for this question: "[question]".
Here is the log output: [paste the relevant log lines].
Explain what the model did at each round, identify why it went wrong (bad tool
description, bad schema, bad system prompt, tool bug, or model weakness), and suggest
the smallest improvement. Do not rewrite the whole agent.
```

### Improve tool descriptions
```text
Our eval shows the model picks the wrong tool for these questions: [list]. Look at
the tool descriptions and schemas in tools.py. Suggest clearer wording, and explain
why each change should help. Then I will re-run the evals.
```

### Model comparison
```text
Using two JSON result files in evals/results/ [filenames], produce a comparison
table: tool-selection accuracy, answer accuracy, average rounds, and number of
errors for each model. Only use the numbers in the files. Then list the cases
where the models disagreed and what the difference might be.
```

---

## 4. Tips for Getting Good Results

- **Small steps beat big ones.** One prompt per file or feature produces code you can actually review.
- **Run it after every step.** If tests fail, paste the error into the "Fix a failing test" prompt rather than rewriting from scratch.
- **Commit after each working step.** It gives you an easy way to undo a bad change.
- **Keep Prompt 0 updated.** If you change a rule (for example, a new library), update the standing instructions so the assistant stays consistent.
- **Free-tier friendly:** the assistant's tests should use mocked LLM calls. Only the evals and manual runs should use real API quota.
- **Check the numbers.** If an assistant reports eval results, open the JSON and verify them yourself.