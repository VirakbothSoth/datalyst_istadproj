import json
from pathlib import Path

import streamlit as st

from auth import password_matches


st.set_page_config(
    page_title="Datalyst",
    page_icon="📊",
    layout="wide",
)

import config


if not st.session_state.get("authenticated", False):
    st.title("Datalyst")
    st.caption("Enter the shared app password to continue.")

    if not config.APP_PASSWORD:
        st.error(
            "The app password is not configured. Set APP_PASSWORD in "
            "your local .env file or Streamlit secrets."
        )
    else:
        with st.form("password_gate"):
            submitted_password = st.text_input(
                "App password",
                type="password",
            )
            submitted = st.form_submit_button("Unlock app")

        if submitted:
            if password_matches(submitted_password, config.APP_PASSWORD):
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("That password did not match. Please try again.")
    st.stop()

from agent import run_agent
from llm import LLMProviderError
from tools import load_csv


st.title("Datalyst")
st.caption("Explore a CSV with plain-English questions.")

if "messages" not in st.session_state:
    st.session_state.messages = []


def load_dataframe():
    st.sidebar.subheader("Your data")
    st.sidebar.caption("Upload a CSV or start with the included sample.")
    st.sidebar.warning(
        "Privacy: Free-tier Gemini content may be used to improve Google "
        "products and may be reviewed by humans. Upload only public or "
        "sample files."
    )
    uploaded = st.sidebar.file_uploader(
        "Upload a CSV",
        type=["csv"],
    )
    if uploaded is not None:
        try:
            dataframe = load_csv(uploaded)
            st.session_state.dataframe = dataframe
            st.session_state.dataset_source = uploaded.name
        except Exception as error:
            st.sidebar.error(f"Could not read that CSV: {error}")
            return None
    elif "dataframe" not in st.session_state:
        st.session_state.dataframe = load_csv(
            Path(__file__).resolve().parent / "sample_data" / "sample_sales.csv"
        )
        st.session_state.dataset_source = "Sample sales data"

    dataframe = st.session_state.dataframe
    st.session_state.setdefault("dataset_source", "Current dataset")
    st.sidebar.caption(
        f"**{st.session_state.dataset_source}** · "
        f"{len(dataframe):,} rows · {len(dataframe.columns)} columns"
    )
    with st.sidebar.expander("Preview rows", expanded=False):
        st.dataframe(dataframe.head(), width="stretch")
    return dataframe


def show_tool_calls(tool_calls):
    if not tool_calls:
        return

    with st.expander("Show tool calls"):
        for call in tool_calls:
            st.markdown(f"**{call['name']}**")
            st.json(call["arguments"])
            result = call["result"]
            try:
                parsed = json.loads(result)
                st.json(parsed)
                file_path = parsed.get("file_path")
                if file_path and Path(file_path).exists():
                    st.image(file_path)
            except (json.JSONDecodeError, TypeError, AttributeError):
                st.code(result)


def show_message(message):
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message["role"] == "assistant":
            st.caption(
                f"Provider: {message.get('provider', 'unknown')} | "
                f"Model: {message.get('model', 'unknown')} | "
                f"Rounds: {message.get('rounds_used', 0)}"
            )
            show_tool_calls(message.get("tool_calls", []))


df = load_dataframe()

with st.sidebar:
    st.divider()
    st.subheader("Response model")
    st.caption("Choose one of the configured API key slots.")
    model_choices = {
        f'{slot["name"]} ({slot["model"] or slot["fallback_model"] or "model not configured"})': slot["id"]
        for slot in config.API_KEY_SLOTS
        if slot["api_key"]
    }
    if config.GROQ_API_KEY:
        model_choices[f"Groq ({config.GROQ_MODEL or 'model not configured'})"] = "groq"
    if model_choices:
        selected_model = st.selectbox(
            "Preferred API key",
            options=list(model_choices),
            key="selected_model",
        )
        preferred_provider = model_choices[selected_model]
    else:
        st.caption("Configure an API key in the backend environment to start.")
        preferred_provider = None

for message in st.session_state.messages:
    show_message(message)

suggested_question = None
if not st.session_state.messages:
    with st.container(border=True):
        st.subheader("What would you like to find out?")
        st.write(
            "Ask about summaries, trends, individual rows, charts, "
            "or a simple prediction."
        )
        st.caption("Try one of these:")
        starter_questions = [
            "What is the average price by category?",
            "What is the most recent row?",
            "Show me the 3 most expensive orders",
        ]
        starter_columns = st.columns(3)
        for column, starter in zip(starter_columns, starter_questions):
            if column.button(starter, width="stretch"):
                suggested_question = starter

question = st.chat_input(
    "Ask a question about your data...",
    disabled=df is None,
)
question = question or suggested_question

if question and df is not None:
    st.session_state.messages.append(
        {"role": "user", "content": question}
    )
    show_message(st.session_state.messages[-1])

    history = [
        {"role": item["role"], "content": item["content"]}
        for item in st.session_state.messages[:-1]
    ]
    try:
        with st.spinner("Analyzing your data..."):
            result = run_agent(
                question,
                df,
                history=history,
                preferred_provider=preferred_provider,
            )
        assistant_message = {
            "role": "assistant",
            "content": result.final_answer,
            "tool_calls": result.tool_calls,
            "rounds_used": result.rounds_used,
            "provider": result.provider,
            "model": result.model,
        }
        st.session_state.messages.append(assistant_message)
        show_message(assistant_message)
    except LLMProviderError as error:
        st.error(str(error))
    except Exception:
        st.error(
            "The analysis could not be completed. Please try a simpler "
            "question."
        )
