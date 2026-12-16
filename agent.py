import json
import logging
from dataclasses import dataclass

from pydantic import ValidationError

import config
from llm import call_llm, get_last_model, get_last_provider
from prompts import SYSTEM_PROMPT
from schemas import (
    DescribeDatasetArgs,
    GetRowsArgs,
    PlotChartArgs,
    QueryDataArgs,
    TrainModelArgs,
)
from tools import (
    DataContext,
    TOOL_SCHEMAS,
    describe_dataset,
    get_rows,
    plot_chart,
    query_data,
    train_model,
)


logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """The final response and details from one agent run."""

    final_answer: str
    tool_calls: list[dict]
    rounds_used: int
    provider: str | None
    model: str | None
    chart_paths: list[str]


def build_schema_summary(df):
    """Build a short schema summary for the system prompt."""
    columns = ", ".join(
        f"{column} ({df[column].dtype})" for column in df.columns
    )
    return (
        f"Dataset schema: {len(df)} rows. "
        f"Columns: {columns}."
    )


def _get_field(value, name, default=None):
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _parse_arguments(arguments):
    if isinstance(arguments, dict):
        return arguments
    return json.loads(arguments)


def _assistant_message(message):
    tool_calls = []
    for tool_call in message.tool_calls or []:
        function = _get_field(tool_call, "function")
        serialized_call = {
            "id": _get_field(tool_call, "id"),
            "type": "function",
            "function": {
                "name": _get_field(function, "name"),
                "arguments": _get_field(function, "arguments"),
            },
        }
        extra_content = _get_field(tool_call, "extra_content")
        if extra_content is not None:
            serialized_call["extra_content"] = extra_content
        tool_calls.append(serialized_call)

    result = {
        "role": "assistant",
        "content": message.content or "",
    }
    if tool_calls:
        result["tool_calls"] = tool_calls
    return result


def _run_tool(context, name, arguments):
    if name == "describe_dataset":
        DescribeDatasetArgs.model_validate(arguments)
        return describe_dataset(context)

    if name == "query_data":
        validated = QueryDataArgs.model_validate(arguments)
        return query_data(context, **validated.model_dump())

    if name == "get_rows":
        validated = GetRowsArgs.model_validate(arguments)
        return get_rows(context, **validated.model_dump())

    if name == "plot_chart":
        validated = PlotChartArgs.model_validate(arguments)
        return plot_chart(context, **validated.model_dump())

    if name == "train_model":
        validated = TrainModelArgs.model_validate(arguments)
        return train_model(context, **validated.model_dump())

    raise ValueError(f"Unknown tool: {name}")


def run_agent(question, df, history=None, preferred_provider=None):
    """Run the tool-calling loop and return its final result."""
    context = DataContext(df)
    schema_summary = build_schema_summary(df)
    messages = [
        {
            "role": "system",
            "content": f"{SYSTEM_PROMPT}\n\n{schema_summary}",
        }
    ]
    messages.extend(history or [])
    messages.append({"role": "user", "content": question})

    tool_calls_made = []
    chart_paths = []

    for round_number in range(1, config.MAX_AGENT_ITERATIONS + 1):
        if preferred_provider is None:
            response_message = call_llm(messages, tools=TOOL_SCHEMAS)
        else:
            response_message = call_llm(
                messages,
                tools=TOOL_SCHEMAS,
                preferred_provider=preferred_provider,
            )
        tool_calls = response_message.tool_calls or []

        if not tool_calls:
            return AgentResult(
                final_answer=response_message.content or "",
                tool_calls=tool_calls_made,
                rounds_used=round_number,
                provider=get_last_provider(),
                model=get_last_model(),
                chart_paths=chart_paths,
            )

        messages.append(_assistant_message(response_message))

        for tool_call in tool_calls:
            tool_call_id = _get_field(tool_call, "id")
            function = _get_field(tool_call, "function")
            name = _get_field(function, "name")
            raw_arguments = _get_field(function, "arguments", "{}")

            try:
                arguments = _parse_arguments(raw_arguments)
                result = _run_tool(context, name, arguments)
                result_text = json.dumps(result)
                if name == "plot_chart" and result.get("file_path"):
                    chart_paths.append(result["file_path"])
            except (json.JSONDecodeError, ValidationError, ValueError) as error:
                arguments = raw_arguments
                result_text = str(error)
                logger.exception("Tool call failed: name=%s", name)
            except Exception as error:
                arguments = raw_arguments
                result_text = str(error)
                logger.exception("Tool call failed: name=%s", name)

            tool_calls_made.append(
                {
                    "name": name,
                    "arguments": arguments,
                    "result": result_text,
                }
            )
            logger.info(
                "Tool call name=%s arguments=%s result=%s",
                name,
                arguments,
                result_text,
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call_id,
                    "content": result_text,
                }
            )

    return AgentResult(
        final_answer=(
            "I could not finish the analysis within the allowed number "
            "of rounds. Please try a simpler or more specific question."
        ),
        tool_calls=tool_calls_made,
        rounds_used=config.MAX_AGENT_ITERATIONS,
        provider=get_last_provider(),
        model=get_last_model(),
        chart_paths=chart_paths,
    )