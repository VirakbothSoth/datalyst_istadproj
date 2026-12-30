from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from pydantic import ValidationError
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import (
    accuracy_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
)
from sklearn.model_selection import train_test_split

from schemas import (
    DescribeDatasetArgs,
    GetRowsArgs,
    PlotChartArgs,
    QueryDataArgs,
    TrainModelArgs,
)


MAX_RESULT_ROWS = 20
OUTPUT_DIR = Path(__file__).resolve().parent / "outputs"


@dataclass
class DataContext:
    """Holds the DataFrame used by the tools."""

    df: pd.DataFrame


def _json_value(value):
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def _column_error(df, column):
    valid_columns = ", ".join(sorted(df.columns))
    return {
        "error": (
            f"Column '{column}' does not exist. "
            f"Valid columns: {valid_columns}"
        )
    }


def _filter_error(df, column):
    return _column_error(df, column)


def _apply_filter(df, condition):
    column = condition.column
    series = df[column]
    value = condition.value

    if condition.comparator == "eq":
        return series.eq(value) if value is not None else series.isna()
    if condition.comparator == "ne":
        return series.ne(value) if value is not None else series.notna()
    if condition.comparator == "gt":
        return series.gt(value)
    if condition.comparator == "gte":
        return series.ge(value)
    if condition.comparator == "lt":
        return series.lt(value)
    if condition.comparator == "lte":
        return series.le(value)
    if condition.comparator == "contains":
        return series.astype(str).str.contains(str(value), na=False, regex=False)

    return pd.Series(False, index=df.index)


def load_csv(path):
    """Read a CSV and parse text columns that mostly contain dates."""
    df = pd.read_csv(path)
    for column in df.columns:
        if pd.api.types.is_numeric_dtype(df[column]):
            continue
        values = df[column].dropna()
        if values.empty:
            continue
        parsed = pd.to_datetime(values, errors="coerce", format="mixed")
        if parsed.notna().mean() >= 0.8:
            converted = pd.to_datetime(df[column], errors="coerce", format="mixed")
            df[column] = converted
    return df


def describe_dataset(context):
    """Return column names, dtypes, missing counts, and basic statistics."""
    DescribeDatasetArgs.model_validate({})
    df = context.df

    statistics = df.describe(include="all").to_dict()
    clean_statistics = {
        column: {
            statistic: _json_value(value)
            for statistic, value in values.items()
        }
        for column, values in statistics.items()
    }

    return {
        "columns": list(df.columns),
        "dtypes": {
            column: str(dtype) for column, dtype in df.dtypes.items()
        },
        "missing_values": {
            column: int(count)
            for column, count in df.isna().sum().items()
        },
        "basic_statistics": clean_statistics,
    }


def query_data(
    context,
    column,
    operation,
    filters=None,
    group_by=None,
    sort_by_value=None,
):
    """Apply simple filters and aggregate a column."""
    try:
        args = QueryDataArgs.model_validate(
            {
                "column": column,
                "operation": operation,
                "filters": filters,
                "group_by": group_by,
                "sort_by_value": sort_by_value,
            }
        )
    except ValidationError as error:
        return {"error": f"Invalid arguments: {error}"}

    df = context.df
    if args.column not in df.columns:
        return _column_error(df, args.column)
    if args.group_by is not None and args.group_by not in df.columns:
        return _column_error(df, args.group_by)

    if args.operation in {"sum", "mean"} and not pd.api.types.is_numeric_dtype(df[args.column]):
        return {"error": f"Operation '{args.operation}' requires a numeric column; '{args.column}' is not numeric."}

    filtered = df
    if args.filters:
        for condition in args.filters:
            if condition.column not in df.columns:
                return _filter_error(df, condition.column)
            filtered = filtered[_apply_filter(filtered, condition)]

    if args.group_by is None:
        result = getattr(filtered[args.column], args.operation)()
        rows = [{args.column: _json_value(result)}]
        total_rows = 1
    else:
        grouped = filtered.groupby(args.group_by, dropna=False)[args.column]
        result = getattr(grouped, args.operation)()
        rows = [
            {
                args.group_by: _json_value(group),
                args.column: _json_value(value),
            }
            for group, value in result.items()
        ]
        total_rows = len(result)
        if args.sort_by_value is not None:
            present = [row for row in rows if row[args.column] is not None]
            missing = [row for row in rows if row[args.column] is None]
            present.sort(
                key=lambda row: row[args.column],
                reverse=args.sort_by_value == "desc",
            )
            rows = present + missing

    rows = rows[:MAX_RESULT_ROWS]
    return {
        "columns": (
            [args.column]
            if args.group_by is None
            else [args.group_by, args.column]
        ),
        "rows": rows,
        "row_count": len(rows),
        "truncated": len(rows) < total_rows,
    }


def get_rows(
    context,
    sort_by=None,
    order="desc",
    limit=5,
    filters=None,
):
    """Return individual rows, optionally sorted and filtered."""
    try:
        args = GetRowsArgs.model_validate(
            {
                "sort_by": sort_by,
                "order": order,
                "limit": limit,
                "filters": filters,
            }
        )
    except ValidationError as error:
        return {"error": f"Invalid arguments: {error}"}

    df = context.df
    if args.sort_by is not None and args.sort_by not in df.columns:
        return _column_error(df, args.sort_by)

    filtered = df
    if args.filters:
        for condition in args.filters:
            if condition.column not in df.columns:
                return _filter_error(df, condition.column)
            filtered = filtered[_apply_filter(filtered, condition)]

    if args.sort_by is None:
        selected = filtered.head(args.limit) if args.order == "asc" else filtered.tail(args.limit)
    else:
        selected = filtered.sort_values(
            args.sort_by,
            ascending=args.order == "asc",
            na_position="last",
        ).head(args.limit)

    rows = [
        {
            column: _json_value(value)
            for column, value in row.items()
        }
        for row in selected.to_dict("records")
    ]
    return {"rows": rows, "row_count": len(rows)}


def plot_chart(context, x, y=None, kind="bar", aggregation="mean"):
    """Create a chart and return its saved PNG path."""
    try:
        args = PlotChartArgs.model_validate(
            {"x": x, "y": y, "kind": kind, "aggregation": aggregation}
        )
    except ValidationError as error:
        return {"error": f"Invalid arguments: {error}"}

    df = context.df
    if args.x not in df.columns:
        return _column_error(df, args.x)
    if args.y is not None and args.y not in df.columns:
        return _column_error(df, args.y)
    if args.kind != "histogram" and args.y is None:
        return {"error": "A y column is required for this chart kind."}

    x_numeric = pd.api.types.is_numeric_dtype(df[args.x])
    x_datetime = pd.api.types.is_datetime64_any_dtype(df[args.x])
    y_numeric = (
        args.y is not None
        and pd.api.types.is_numeric_dtype(df[args.y])
    )

    if args.kind == "bar" and not y_numeric:
        return {
            "error": "Bar charts require a numeric y column."
        }
    if args.kind == "line" and not ((x_numeric or x_datetime) and y_numeric):
        return {"error": "Line charts require a numeric or datetime x column and a numeric y column."}
    if args.kind == "scatter" and not (x_numeric and y_numeric):
        return {
            "error": (
                "Line and scatter charts require numeric x and y columns."
            )
        }
    if args.kind == "histogram" and not x_numeric:
        return {
            "error": "Histogram charts require a numeric x column."
        }

    figure, axis = plt.subplots()
    try:
        if args.kind == "bar":
            grouped = getattr(df.groupby(args.x)[args.y], args.aggregation)()
            axis.bar(grouped.index.astype(str), grouped.values)
        elif args.kind == "line":
            pairs = df[[args.x, args.y]].dropna()
            pairs = pairs.sort_values(args.x)
            axis.plot(pairs[args.x], pairs[args.y])
        elif args.kind == "scatter":
            pairs = df[[args.x, args.y]].dropna()
            axis.scatter(pairs[args.x], pairs[args.y])
        else:
            axis.hist(df[args.x].dropna())

        axis.set_xlabel(args.x)
        if args.kind != "histogram":
            axis.set_ylabel(args.y)
        title = f"{args.kind.title()} chart"
        if args.kind == "bar":
            title += f" ({args.aggregation})"
        axis.set_title(title)
        figure.tight_layout()

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        file_path = OUTPUT_DIR / f"chart_{uuid4().hex}.png"
        figure.savefig(file_path, bbox_inches="tight")
    finally:
        plt.close(figure)

    return {"file_path": str(file_path)}


def train_model(context, target, task):
    """Train a simple model and return metrics and important features."""
    try:
        args = TrainModelArgs.model_validate(
            {"target": target, "task": task}
        )
    except ValidationError as error:
        return {"error": f"Invalid arguments: {error}"}

    df = context.df
    if args.target not in df.columns:
        return _column_error(df, args.target)

    feature_columns = [
        column
        for column in df.columns
        if column != args.target
        and not pd.api.types.is_datetime64_any_dtype(df[column])
    ]
    used = df[feature_columns + [args.target]].dropna()
    if len(used) < 4:
        return {
            "error": (
                "At least four complete rows are required to train a model."
            )
        }

    feature_values = used[feature_columns].copy()
    for column in feature_values.select_dtypes(
        include=["datetime"]
    ).columns:
        feature_values[column] = (
            feature_values[column].astype("int64") / 1_000_000_000
        )
    features = pd.get_dummies(feature_values, dtype=float)
    labels = used[args.target]

    if args.task == "regression":
        if not pd.api.types.is_numeric_dtype(labels):
            return {
                "error": "Regression requires a numeric target column."
            }
        model = RandomForestRegressor(
            n_estimators=100,
            random_state=42,
        )
    else:
        if labels.nunique() < 2:
            return {
                "error": (
                    "Classification requires a target with at least "
                    "two classes."
                )
            }
        model = RandomForestClassifier(
            n_estimators=100,
            random_state=42,
        )

    stratify = (
        labels
        if (
            args.task == "classification"
            and labels.value_counts().min() >= 2
        )
        else None
    )
    train_features, test_features, train_labels, test_labels = (
        train_test_split(
            features,
            labels,
            test_size=0.25,
            random_state=42,
            stratify=stratify,
        )
    )
    model.fit(train_features, train_labels)
    predictions = model.predict(test_features)

    if args.task == "regression":
        metrics = {
            "r2": float(r2_score(test_labels, predictions)),
            "mae": float(mean_absolute_error(test_labels, predictions)),
        }
    else:
        metrics = {
            "accuracy": float(accuracy_score(test_labels, predictions)),
            "precision": float(
                precision_score(
                    test_labels,
                    predictions,
                    average="weighted",
                    zero_division=0,
                )
            ),
            "recall": float(
                recall_score(
                    test_labels,
                    predictions,
                    average="weighted",
                    zero_division=0,
                )
            ),
        }

    importances = sorted(
        zip(features.columns, model.feature_importances_),
        key=lambda item: item[1],
        reverse=True,
    )
    top_features = [
        {"feature": name, "importance": float(importance)}
        for name, importance in importances[:5]
    ]

    return {
        "task": args.task,
        "target": args.target,
        "rows_used": len(used),
        "metrics": metrics,
        "top_features": top_features,
    }


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "describe_dataset",
            "description": (
                "Describe the loaded dataset's columns, data types, "
                "missing values, and basic statistics."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_rows",
            "description": (
                "Return individual rows, optionally filtered and sorted."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sort_by": {
                        "type": "string",
                        "description": "Column to sort by.",
                    },
                    "order": {
                        "type": "string",
                        "enum": ["asc", "desc"],
                        "description": "Sort direction.",
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 20,
                        "description": "Number of rows to return.",
                    },
                    "filters": {
                        "type": "array",
                        "description": "Optional simple filter conditions.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "column": {"type": "string"},
                                "comparator": {
                                    "type": "string",
                                    "enum": [
                                        "eq",
                                        "ne",
                                        "gt",
                                        "gte",
                                        "lt",
                                        "lte",
                                        "contains",
                                    ],
                                },
                                "value": {
                                    "type": [
                                        "string",
                                        "number",
                                        "integer",
                                        "boolean",
                                        "null",
                                    ]
                                },
                            },
                            "required": [
                                "column",
                                "comparator",
                                "value",
                            ],
                            "additionalProperties": False,
                        },
                    },
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_data",
            "description": (
                "Filter and aggregate one column, optionally grouped by "
                "another column."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "column": {
                        "type": "string",
                        "description": "Column to aggregate.",
                    },
                    "operation": {
                        "type": "string",
                        "enum": [
                            "count",
                            "sum",
                            "mean",
                            "min",
                            "max",
                        ],
                        "description": "Aggregation to perform.",
                    },
                    "filters": {
                        "type": "array",
                        "description": "Optional simple filter conditions.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "column": {"type": "string"},
                                "comparator": {
                                    "type": "string",
                                    "enum": [
                                        "eq",
                                        "ne",
                                        "gt",
                                        "gte",
                                        "lt",
                                        "lte",
                                        "contains",
                                    ],
                                },
                                "value": {
                                    "type": [
                                        "string",
                                        "number",
                                        "integer",
                                        "boolean",
                                        "null",
                                    ]
                                },
                            },
                            "required": ["column", "comparator", "value"],
                            "additionalProperties": False,
                        },
                    },
                    "group_by": {
                        "type": "string",
                        "description": "Optional column to group by.",
                    },
                    "sort_by_value": {
                        "type": "string",
                        "enum": ["asc", "desc"],
                        "description": "Sort grouped results by aggregate value before truncation.",
                    },
                },
                "required": ["column", "operation"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plot_chart",
            "description": (
                "Create a bar, line, scatter, or histogram chart and "
                "return the saved PNG path."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "x": {
                        "type": "string",
                        "description": "Column for the x-axis.",
                    },
                    "y": {
                        "type": "string",
                        "description": (
                            "Column for the y-axis; optional for histogram."
                        ),
                    },
                    "kind": {
                        "type": "string",
                        "enum": [
                            "bar",
                            "line",
                            "scatter",
                            "histogram",
                        ],
                    },
                    "aggregation": {
                        "type": "string",
                        "enum": ["sum", "mean", "count"],
                        "description": "Aggregation used for bar chart values.",
                    },
                },
                "required": ["x", "kind"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "train_model",
            "description": (
                "Train a simple model and return metrics and the top "
                "five important features."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "description": "Target column to predict.",
                    },
                    "task": {
                        "type": "string",
                        "enum": ["regression", "classification"],
                        "description": "Type of model to train.",
                    },
                },
                "required": ["target", "task"],
                "additionalProperties": False,
            },
        },
    },
]
