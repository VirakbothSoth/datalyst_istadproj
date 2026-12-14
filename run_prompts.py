import json
import time
from pathlib import Path

from agent import run_agent
from tools import load_csv
QUESTIONS = [
    "What is the most recent row?",
    "Show me the 3 most expensive orders",
    "What is the mean price by region?",
]
def format_tools(calls):
    return "\n".join(
        f"- `{call['name']}`: "
        f"`{json.dumps(call['arguments'], ensure_ascii=False)}`"
        for call in calls
    ) or "- None"
def format_charts(paths):
    return "\n".join(f"![chart]({path})" for path in paths) or "- None"
def main():
    dataframe = load_csv("sample_data/sample_sales.csv")
    output = ["# Prompt Run Results", ""]
    for index, question in enumerate(QUESTIONS):
        print(f"\nQuestion: {question}")
        output.extend([f"## {question}", ""])
        try:
            result = run_agent(question, dataframe)
            print(f"Final answer: {result.final_answer}")
            print("Tools called:")
            print(format_tools(result.tool_calls))
            print(f"Rounds: {result.rounds_used}")
            print("Charts:")
            print(format_charts(result.chart_paths))
            output.extend([
                f"**Final answer:** {result.final_answer}",
                "",
                "**Tools called:**",
                format_tools(result.tool_calls),
                "",
                f"**Rounds:** {result.rounds_used}",
                "",
                "**Charts:**",
                format_charts(result.chart_paths),
                "",
            ])
        except Exception as error:
            print(f"Error: {error}")
            output.extend([f"**Error:** {error}", ""])
        if index < len(QUESTIONS) - 1:
            time.sleep(5)
    Path("run_results.md").write_text(
        "\n".join(output),
        encoding="utf-8",
    )
    print("\nSaved results to run_results.md")
if __name__ == "__main__":
    main()
