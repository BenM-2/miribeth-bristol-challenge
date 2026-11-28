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
from .outreach import PRESETS, cap_for_cohort, recommend, tier_for, validate_presets
from .metrics import WEIGHT_MAX
from .scoring import score_column, weighted_mean
from .settings import Settings

log = logging.getLogger(__name__)

#: Text shown in place of a missing value.
MISSING_TEXT = "-"

#: Segment the brief says to exclude from targeting.
STUDENT_SEGMENT = "Student-Heavy (Filter/Caution)"
OWNER_SEGMENT = "Owner/Social Majority"


#: Sanity ranges for the cohort columns, checked by :func:`validate_frame`.
COHORT_RANGES = (
    ("age_25_39_pct", 0, 100), ("renter_age_25_39_pct", 0, 100), ("cohort_age_pct", 0, 100),
    ("expected_salary_gbp", 5_000, 500_000), ("share_in_salary_band", 0, 1), ("target_cohort_hh", 0, 1e6),
)

#: Assumptions behind "time to deposit" (the page lets the user change them live).
DEPOSIT_PCT = 10.0
MONTHLY_SAVING_GBP = 600.0


def add_derived(df: pd.DataFrame) -> pd.DataFrame:
    """Add the columns that are calculated rather than read from the CSV.

    * ``time_to_deposit_years`` - years to save ``DEPOSIT_PCT`` % of the median price.
    * ``price_stability`` - 0-100, higher = steadier.  Averages two ranks: small
      absolute 3-year growth (little movement) and a narrow price spread
      ((p75 - p25) / median).
    """
    out = df.copy()
    out["time_to_deposit_years"] = (
        out["median_price_gbp"] * DEPOSIT_PCT / 100 / (MONTHLY_SAVING_GBP * 12)
    )
    movement = out["mix_adj_3yr_growth_pct"].abs().rank(pct=True)
    spread = ((out["price_p75_gbp"] - out["price_p25_gbp"]) / out["median_price_gbp"]).rank(pct=True)
    out["price_stability"] = 100 * (1 - (movement + spread) / 2)
    return out


def load_frame(path: Path) -> pd.DataFrame:
    """Read the dataset CSV and add the derived columns.

    :param path: Location of the CSV.
    :raises ConfigError: If the file does not exist.
    """
    if not Path(path).is_file():
        raise ConfigError(f"Dataset not found: {path}")
    return add_derived(pd.read_csv(path))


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

    try:
        validate_presets({m.key for m in settings.metrics}, WEIGHT_MAX)
    except ConfigError as exc:
        problems.append(str(exc))

    for column, low, high in COHORT_RANGES:
        if column in columns and pd.api.types.is_numeric_dtype(df[column]):
            bad = df[column].dropna()
            bad = bad[(bad < low) | (bad > high)]
            if len(bad):
                problems.append(f"Column {column!r} has {len(bad)} value(s) outside {low}-{high} "
                                f"(e.g. {bad.iloc[0]}). Re-run python -m pipeline.build_cohort_data.")
    for required in ("families_with_kids_pct", "primary_segment_profile", "low_sales_sample_flag"):
        if required not in columns:
            problems.append(f"Column {required!r} is needed for tiers/demographics but is not in the CSV.")

    if problems:
        raise ConfigError("Configuration does not match the data:\n  - " + "\n  - ".join(problems))


def prepare_frame(df: pd.DataFrame, settings: Settings) -> pd.DataFrame:
    """The frame the rows are built from: areas without coordinates dropped, index = row id.

    The demographic search and the campaign page use this same frame, so the ``id`` in
    ``/api/rows`` always means the same area everywhere.
    """
    return df.dropna(subset=[settings.lat_column, settings.lon_column]).reset_index(drop=True)


def _num(value: Any) -> Any:
    """``None`` for a missing number (JSON has no NaN), otherwise a rounded float."""
    return None if pd.isna(value) else round(float(value), 3)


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
    df = prepare_frame(df, settings)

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

    weights = {m.key: m.weight for m in settings.metrics if m.in_composite}
    default = pd.Series([weighted_mean({k: s.iloc[i] for k, s in scores.items()}, weights)
                         for i in range(len(df))])
    student = df["primary_segment_profile"].eq(STUDENT_SEGMENT)
    cohort = df["target_cohort_hh"] if "target_cohort_hh" in df else pd.Series(float("nan"), index=df.index)
    cohort_cut = cohort[~student].quantile(0.8) if cohort[~student].notna().any() else float("inf")
    # Tiers rank only the non-student areas; student-heavy areas are "Excluded".
    percentile = (default[~student].rank(ascending=False, pct=True)
                  - 1 / max((~student).sum(), 1)).reindex(df.index)

    rows: list[dict[str, Any]] = []
    for i, record in enumerate(df.to_dict(orient="records")):
        cohort_hh = None if pd.isna(cohort.iloc[i]) else float(cohort.iloc[i])
        tier = "Excluded" if student.iloc[i] else cap_for_cohort(tier_for(float(percentile.iloc[i])), cohort_hh)
        if record["primary_segment_profile"] == OWNER_SEGMENT:
            tier = "Monitor"  # few private renters: never a launch-first area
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
                "postcode": str(record["bs_district"]),
                "ward": str(record["ward_name"]),
                "segment": str(record["primary_segment_profile"]),
                "price": _num(record["median_price_gbp"]),
                "rent": _num(record["est_monthly_rent_gbp"]),
                "nearest_school_km": _num(record["nearest_school_km"]),
                "cohort_hh": None if cohort_hh is None else round(cohort_hh, 1),
                "families_pct": _num(record["families_with_kids_pct"]),
                "raw": {m.key: _num(record[m.column]) for m in settings.metrics},
                "tier": tier,
                "outreach": recommend(
                    str(record["primary_segment_profile"]), tier,
                    bool(record["low_sales_sample_flag"]),
                    cohort_hh, bool(cohort_hh is not None and cohort_hh >= cohort_cut),
                ),
            }
        )
    log.info("Built %d rows, %d metrics, %d filters", len(rows), len(scores), len(passes))
    return rows
