import argparse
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["gemini", "groq", "auto"], default="auto")
    provider = parser.parse_args().provider
    BACKEND_ROOT = Path(__file__).resolve().parent
    dataframe = load_csv(BACKEND_ROOT / "sample_data" / "sample_sales.csv")
    output = ["# Prompt Run Results", ""]
    for index, question in enumerate(QUESTIONS):
        print(f"\nQuestion: {question}")
        output.extend([f"## {question}", ""])
        try:
            options = {} if provider == "auto" else {"preferred_provider": provider}
            result = run_agent(question, dataframe, **options)
            identity = f"{result.provider or 'unknown'} / {result.model or 'unknown'}"
            tools = "\n".join(
                f"- `{call['name']}`: `{json.dumps(call['arguments'], ensure_ascii=False)}`"
                for call in result.tool_calls
            ) or "- None"
            charts = "\n".join(f"![chart]({path})" for path in result.chart_paths) or "- None"
            print(f"Provider/model: {identity}\nFinal answer: {result.final_answer}")
            print(f"Tools called:\n{tools}\nRounds: {result.rounds_used}")
            output.extend([f"**Provider/model:** {identity}", "", f"**Final answer:** {result.final_answer}", "", "**Tools called:**", tools, "", f"**Rounds:** {result.rounds_used}", "", "**Charts:**", charts, ""])
        except Exception as error:
            print(f"Error: {error}")
            output.extend([f"**Provider/model:** {provider} / unknown", "", f"**Error:** {error}", ""])
        if index < len(QUESTIONS) - 1:
            time.sleep(5)
    results_path = BACKEND_ROOT / "run_results.md"
    results_path.write_text("\n".join(output), encoding="utf-8")
    print(f"\nSaved results to {results_path}")


if __name__ == "__main__":
    main()
