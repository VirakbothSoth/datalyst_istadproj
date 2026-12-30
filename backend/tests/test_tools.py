from pathlib import Path

import pandas as pd
import pytest
from pydantic import ValidationError

import tools
from schemas import (
    DescribeDatasetArgs,
    GetRowsArgs,
    PlotChartArgs,
    QueryDataArgs,
    TrainModelArgs,
)
from tools import (
    DataContext,
    describe_dataset,
    get_rows,
    load_csv,
    plot_chart,
    query_data,
    train_model,
)


def load_sample_data():
    return load_csv(Path(__file__).resolve().parents[1] / "sample_data" / "sample_sales.csv")


def test_describe_dataset_normal_case():
    context = DataContext(load_sample_data())

    result = describe_dataset(context)

    assert result["columns"] == [
        "date",
        "region",
        "category",
        "price",
        "quantity",
        "customer_churned",
    ]
    assert result["dtypes"]["price"] == "float64"
    assert result["missing_values"]["price"] == 0
    assert result["basic_statistics"]["price"]["count"] == 50


def test_describe_dataset_includes_missing_values():
    df = load_sample_data()
    df.loc[0, "price"] = None
    context = DataContext(df)

    result = describe_dataset(context)

    assert result["missing_values"]["price"] == 1
    assert result["basic_statistics"]["price"]["count"] == 49


def test_describe_dataset_validates_empty_arguments():
    args = DescribeDatasetArgs.model_validate({})

    assert args.model_dump() == {}


def test_query_data_normal_grouped_case():
    context = DataContext(load_sample_data())

    result = query_data(
        context,
        column="price",
        operation="mean",
        group_by="region",
    )

    assert result["columns"] == ["region", "price"]
    assert result["row_count"] == 4
    assert {row["region"] for row in result["rows"]} == {
        "North",
        "South",
        "East",
        "West",
    }


def test_query_data_missing_column_lists_valid_columns():
    context = DataContext(load_sample_data())

    result = query_data(
        context,
        column="unknown",
        operation="count",
    )

    assert "unknown" in result["error"]
    assert "Valid columns:" in result["error"]
    assert "region" in result["error"]


def test_query_data_invalid_operation_returns_error():
    context = DataContext(load_sample_data())

    result = query_data(
        context,
        column="price",
        operation="median",
    )

    assert "Invalid arguments" in result["error"]
    assert "operation" in result["error"]


def test_query_data_applies_simple_filters():
    context = DataContext(load_sample_data())

    result = query_data(
        context,
        column="quantity",
        operation="sum",
        filters=[
            {
                "column": "region",
                "comparator": "eq",
                "value": "North",
            }
        ],
    )

    assert result["rows"][0]["quantity"] == 81


def test_query_data_sorts_groups_by_value_before_truncating():
    df = pd.DataFrame({"group": [f"g{i:02}" for i in range(22)], "value": list(range(22))})
    df.loc[len(df)] = ["g00", 100]

    result = query_data(DataContext(df), "value", "sum", group_by="group", sort_by_value="desc")

    assert result["rows"][0] == {"group": "g00", "value": 100}
    assert result["row_count"] == 20
    assert result["truncated"] is True


@pytest.mark.parametrize("operation", ["sum", "mean"])
def test_query_data_rejects_sum_and_mean_on_text(operation):
    result = query_data(DataContext(pd.DataFrame({"label": ["a", "b"]})), "label", operation)

    assert "numeric" in result["error"].lower()


def test_contains_treats_parentheses_as_literal_text():
    result = query_data(
        DataContext(pd.DataFrame({"label": ["item (one)", "item two"]})),
        "label", "count", filters=[{"column": "label", "comparator": "contains", "value": "("}],
    )

    assert result["rows"][0]["label"] == 1


def test_query_data_model_rejects_extra_arguments():
    with pytest.raises(ValidationError, match="extra"):
        QueryDataArgs.model_validate(
            {
                "column": "price",
                "operation": "mean",
                "unknown": True,
            }
        )


def test_tool_argument_models_accept_new_sort_and_aggregation_arguments():
    query = QueryDataArgs.model_validate({
        "column": "value", "operation": "sum", "sort_by_value": "desc",
    })
    chart = PlotChartArgs.model_validate({
        "x": "group", "y": "value", "kind": "bar", "aggregation": "sum",
    })

    assert query.sort_by_value == "desc"
    assert chart.aggregation == "sum"


def test_plot_chart_saves_png(monkeypatch, tmp_path):
    monkeypatch.setattr(tools, "OUTPUT_DIR", tmp_path)
    context = DataContext(load_sample_data())

    result = plot_chart(
        context,
        x="region",
        y="price",
        kind="bar",
    )

    path = Path(result["file_path"])
    assert path.exists()
    assert path.suffix == ".png"


def test_plot_chart_accepts_datetime_x_and_sorts_line_data(monkeypatch, tmp_path):
    monkeypatch.setattr(tools, "OUTPUT_DIR", tmp_path)
    context = DataContext(pd.DataFrame({"when": pd.to_datetime(["2025-02-02", "2025-02-01"]), "value": [2, 1]}))

    result = plot_chart(context, x="when", y="value", kind="line")

    assert Path(result["file_path"]).exists()


def test_plot_chart_bar_uses_requested_aggregation_and_titles_it(monkeypatch, tmp_path):
    captured = {}

    class Axis:
        def bar(self, labels, values):
            captured["values"] = list(values)

        def set_xlabel(self, _value):
            pass

        def set_ylabel(self, _value):
            pass

        def set_title(self, value):
            captured["title"] = value

    class Figure:
        def tight_layout(self):
            pass

        def savefig(self, _path, bbox_inches=None):
            pass

    monkeypatch.setattr(tools, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(tools.plt, "subplots", lambda: (Figure(), Axis()))
    monkeypatch.setattr(tools.plt, "close", lambda _figure: None)

    plot_chart(
        DataContext(pd.DataFrame({"group": ["a", "a", "b"], "value": [2, 3, 8]})),
        x="group", y="value", kind="bar", aggregation="sum",
    )

    assert captured["values"] == [5, 8]
    assert captured["title"] == "Bar chart (sum)"


def test_plot_chart_missing_column_returns_error():
    context = DataContext(load_sample_data())

    result = plot_chart(
        context,
        x="unknown",
        y="price",
        kind="bar",
    )

    assert "unknown" in result["error"]
    assert "Valid columns:" in result["error"]


def test_train_model_classification_returns_metrics():
    context = DataContext(load_sample_data())

    result = train_model(
        context,
        target="customer_churned",
        task="classification",
    )

    assert result["task"] == "classification"
    assert set(result["metrics"]) == {
        "accuracy",
        "precision",
        "recall",
    }
    assert len(result["top_features"]) <= 5
    assert all(
        "date" not in item["feature"].lower()
        for item in result["top_features"]
    )


def test_train_model_regression_returns_metrics():
    context = DataContext(load_sample_data())

    result = train_model(
        context,
        target="price",
        task="regression",
    )

    assert result["task"] == "regression"
    assert set(result["metrics"]) == {"r2", "mae"}
    assert len(result["top_features"]) <= 5


def test_train_model_bad_target_returns_error():
    context = DataContext(load_sample_data())

    result = train_model(
        context,
        target="unknown",
        task="classification",
    )

    assert "unknown" in result["error"]
    assert "Valid columns:" in result["error"]


def test_new_tool_models_reject_invalid_values():
    with pytest.raises(ValidationError):
        PlotChartArgs.model_validate(
            {"x": "price", "y": "quantity", "kind": "pie"}
        )

    with pytest.raises(ValidationError):
        TrainModelArgs.model_validate(
            {"target": "price", "task": "clustering"}
        )


def test_get_rows_latest_by_date():
    context = DataContext(load_sample_data())

    assert pd.api.types.is_datetime64_any_dtype(context.df["date"])
    result = get_rows(
        context,
        sort_by="date",
        order="desc",
        limit=1,
    )

    assert result["row_count"] == 1
    assert result["rows"][0]["date"].startswith("2025-02-19")


def test_get_rows_last_row_without_sort():
    context = DataContext(load_sample_data())

    result = get_rows(context, limit=1)

    assert result["rows"][0]["date"].startswith("2025-02-19")
    assert result["rows"][0]["region"] == "South"


def test_get_rows_ascending_without_sort_returns_first_rows():
    context = DataContext(load_sample_data())

    result = get_rows(context, order="asc", limit=1)

    assert result["rows"][0]["date"].startswith("2025-01-01")


def test_load_csv_does_not_parse_numeric_columns_with_date_time_names(tmp_path):
    path = tmp_path / "values.csv"
    path.write_text("date,lifetime_value,overtime_hours,candidate_score\n2025-01-01,100,8,42\n2025-01-02,150,9,87\n")

    frame = load_csv(path)

    assert pd.api.types.is_datetime64_any_dtype(frame["date"])
    assert pd.api.types.is_numeric_dtype(frame["lifetime_value"])
    assert pd.api.types.is_numeric_dtype(frame["overtime_hours"])
    assert pd.api.types.is_numeric_dtype(frame["candidate_score"])


def test_get_rows_invalid_column_lists_valid_columns():
    context = DataContext(load_sample_data())

    result = get_rows(context, sort_by="unknown")

    assert "unknown" in result["error"]
    assert "Valid columns:" in result["error"]
    assert "date" in result["error"]


def test_get_rows_limit_too_high_is_invalid():
    with pytest.raises(ValidationError, match="less than or equal to 20"):
        GetRowsArgs.model_validate({"limit": 21})
