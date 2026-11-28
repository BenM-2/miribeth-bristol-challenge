"""Load the CSV, check it against the model definition, and build the API payload.

The flow is::

    CSV --load_frame--> DataFrame --validate_frame--> (errors?) --build_rows--> JSON-ready list

:func:`validate_frame` is the safety net that makes edits to
:mod:`flaskapp.metrics` hard to break: every column name, filter expression
and label placeholder is checked against the real data **before** the server
starts, and each problem is reported in plain English.
"""

from __future__ import annotations

import difflib
import logging
import string
from pathlib import Path
from typing import Any

import pandas as pd

from .errors import ConfigError
from .formats import get_format
from .scoring import score_column
from .settings import Settings

log = logging.getLogger(__name__)

#: Text shown in place of a missing value.
MISSING_TEXT = "-"


def load_frame(path: Path) -> pd.DataFrame:
    """Read the dataset CSV.

    :param path: Location of the CSV.
    :raises ConfigError: If the file does not exist.
    """
    if not Path(path).is_file():
        raise ConfigError(f"Dataset not found: {path}")
    return pd.read_csv(path)


def _suggest(name: str, available: list[str]) -> str:
    """Return a ``" Did you mean 'x'?"`` hint for a mistyped column name."""
    close = difflib.get_close_matches(name, available, n=1)
    return f" Did you mean {close[0]!r}?" if close else ""


def _label_fields(template: str) -> list[str]:
    """Column names used inside a ``{placeholder}`` label template."""
    return [name for _, name, _, _ in string.Formatter().parse(template) if name]


def validate_frame(df: pd.DataFrame, settings: Settings) -> None:
    """Check that ``df`` supports every metric, filter and label in ``settings``.

    All problems are collected and raised together, so one run shows everything
    that needs fixing.

    :param df: The loaded dataset.
    :param settings: The configuration to check against.
    :raises ConfigError: Listing every problem found.
    """
    columns = list(df.columns)
    problems: list[str] = []

    for metric in settings.metrics:
        if metric.column not in columns:
            problems.append(
                f"Metric {metric.key!r}: column {metric.column!r} is not in the CSV."
                + _suggest(metric.column, columns)
            )
        elif not pd.api.types.is_numeric_dtype(df[metric.column]):
            problems.append(
                f"Metric {metric.key!r}: column {metric.column!r} is not numeric "
                f"(dtype {df[metric.column].dtype})."
            )

    for column in (settings.lat_column, settings.lon_column):
        if column not in columns:
            problems.append(f"Coordinate column {column!r} is not in the CSV.")

    for name in _label_fields(settings.label_template):
        if name not in columns:
            problems.append(
                f"label_template uses {{{name}}} but there is no such column."
                + _suggest(name, columns)
            )

    for row_filter in settings.filters:
        try:
            result = df.eval(row_filter.expression)
        except Exception as exc:  # pandas raises many different error types
            problems.append(f"Filter {row_filter.key!r}: cannot evaluate "
                            f"{row_filter.expression!r}: {exc}")
            continue
        if not (isinstance(result, pd.Series) and result.dtype == bool and len(result) == len(df)):
            problems.append(f"Filter {row_filter.key!r}: {row_filter.expression!r} must "
                            "give True/False for every row.")

    if problems:
        raise ConfigError("Configuration does not match the data:\n  - " + "\n  - ".join(problems))


def build_rows(df: pd.DataFrame, settings: Settings) -> list[dict[str, Any]]:
    """Convert the dataset into the JSON the browser consumes.

    Each row looks like::

        {
          "id": 0,
          "label": "Bristol 025E - Central",
          "lat": 51.4593, "lng": -2.59048,
          "scores":  {"yield": 0.62, "price": 0.88, ...},   # 0-1, 1 = best
          "display": {"yield": "6.9%", "price": "£265k", ...},
          "passes":  {"no_students": false, ...}            # does it pass each filter?
        }

    Scores are computed over the **whole** dataset, so toggling a filter in the
    browser never changes any area's score - it only hides areas.

    :param df: A dataset that has passed :func:`validate_frame`.
    :param settings: The configuration.
    :returns: One dict per area with usable coordinates.
    """
    df = df.dropna(subset=[settings.lat_column, settings.lon_column]).reset_index(drop=True)

    scores = {
        m.key: score_column(
            df[m.column],
            normaliser=m.normaliser,
            params=m.params,
            better=m.better,
            missing_score=settings.missing_score,
        )
        for m in settings.metrics
    }
    passes = {f.key: df.eval(f.expression) for f in settings.filters}
    formatters = {m.key: get_format(m.format) for m in settings.metrics}

    rows: list[dict[str, Any]] = []
    for i, record in enumerate(df.to_dict(orient="records")):
        rows.append(
            {
                "id": i,
                "label": settings.label_template.format_map(record),
                "lat": round(float(record[settings.lat_column]), 5),
                "lng": round(float(record[settings.lon_column]), 5),
                "scores": {k: round(float(s.iloc[i]), 4) for k, s in scores.items()},
                "display": {
                    m.key: MISSING_TEXT
                    if pd.isna(record[m.column])
                    else formatters[m.key](record[m.column])
                    for m in settings.metrics
                },
                "passes": {k: bool(p.iloc[i]) for k, p in passes.items()},
            }
        )
    log.info("Built %d rows, %d metrics, %d filters", len(rows), len(scores), len(passes))
    return rows
