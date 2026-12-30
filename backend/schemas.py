from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DescribeDatasetArgs(BaseModel):
    """Arguments for describe_dataset."""

    model_config = ConfigDict(extra="forbid")


class FilterCondition(BaseModel):
    """A simple condition used to filter a DataFrame."""

    model_config = ConfigDict(extra="forbid")

    column: str
    comparator: Literal["eq", "ne", "gt", "gte", "lt", "lte", "contains"]
    value: str | int | float | bool | None


class QueryDataArgs(BaseModel):
    """Arguments for query_data."""

    model_config = ConfigDict(extra="forbid")

    column: str
    operation: Literal["count", "sum", "mean", "min", "max"]
    filters: list[FilterCondition] | None = None
    group_by: str | None = Field(default=None)
    sort_by_value: Literal["asc", "desc"] | None = None


class GetRowsArgs(BaseModel):
    """Arguments for get_rows."""

    model_config = ConfigDict(extra="forbid")

    sort_by: str | None = None
    order: Literal["asc", "desc"] = "desc"
    limit: int = Field(default=5, ge=1, le=20)
    filters: list[FilterCondition] | None = None


class PlotChartArgs(BaseModel):
    """Arguments for plot_chart."""

    model_config = ConfigDict(extra="forbid")

    x: str
    y: str | None = None
    kind: Literal["bar", "line", "scatter", "histogram"]
    aggregation: Literal["sum", "mean", "count"] = "mean"


class TrainModelArgs(BaseModel):
    """Arguments for train_model."""

    model_config = ConfigDict(extra="forbid")

    target: str
    task: Literal["regression", "classification"]
