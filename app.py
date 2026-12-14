import json
from pathlib import Path

import streamlit as st

import config
from agent import run_agent
from llm import LLMProviderError
from tools import load_csv


st.set_page_config(page_title="Datalyst", page_icon="📊")
st.title("Datalyst")
st.caption("Ask questions about your CSV using fixed analysis tools.")

if "messages" not in st.session_state:
    st.session_state.messages = []


def load_dataframe():
    uploaded = st.sidebar.file_uploader(
        "Upload a CSV",
        type=["csv"],
    )
    if uploaded is not None:
        try:
            dataframe = load_csv(uploaded)
            st.session_state.dataframe = dataframe
        except Exception:
            st.sidebar.error("Could not read that CSV.")
            return None
    elif "dataframe" not in st.session_state:
        st.session_state.dataframe = load_csv(
            "sample_data/sample_sales.csv"
        )

    dataframe = st.session_state.dataframe
    st.sidebar.dataframe(dataframe.head(), use_container_width=True)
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
                f"Model: {message.get('model', 'unknown')} | "
                f"Rounds: {message.get('rounds_used', 0)}"
            )
            show_tool_calls(message.get("tool_calls", []))


df = load_dataframe()

with st.sidebar:
    model = st.text_input(
        "Primary Gemini model",
        value=config.GEMINI_MODEL or "",
    )
    if model:
        config.GEMINI_MODEL = model

for message in st.session_state.messages:
    show_message(message)

question = st.chat_input(
    "Ask a question about the data",
    disabled=df is None,
)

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
        result = run_agent(question, df, history=history)
        assistant_message = {
            "role": "assistant",
            "content": result.final_answer,
            "tool_calls": result.tool_calls,
            "rounds_used": result.rounds_used,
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