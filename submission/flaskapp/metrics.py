"""The model definition: which metrics, which filters.  **Edit this file to change the model.**

Everything here is *declarative*: you describe what you want, and the rest of
the app (scoring, API, sidebar sliders, results table, tests) is generated from
these lists.  You never edit HTML or JavaScript to add, remove or re-weight a
metric.

Adding a metric is one entry in :data:`METRICS`::

    Metric(
        key="schools",                       # unique, lowercase, used in URLs/JSON
        label="Good/Outstanding schools nearby",
        short="Schools",                     # column heading / slider label
        column="good_outstanding_schools_within_1_5km",   # CSV column
        better="higher",                     # or "lower"
        weight=2,                            # starting slider position, 0-10
        format="int",                        # see flaskapp/formats.py
    )

If the column name is wrong, the app refuses to start and tells you which
columns do exist (see :func:`flaskapp.dataset.validate_frame`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Mapping

from .errors import ConfigError
from .formats import get_format
from .scoring import DIRECTIONS, check_normaliser_args

_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")

#: Sliders run from 0 to this value.
WEIGHT_MAX = 10


@dataclass(frozen=True)
class Metric:
    """One scored criterion.

    :ivar key: Unique identifier (``[a-z][a-z0-9_]*``).
    :ivar label: Full description shown beside the radio button.
    :ivar short: Short name for slider labels and table headings.
    :ivar column: Name of the source column in the CSV.
    :ivar better: ``"higher"`` or ``"lower"`` - which raw direction is good.
    :ivar weight: Initial slider value, ``0`` to :data:`WEIGHT_MAX`.
    :ivar format: Name of a registered display format.
    :ivar normaliser: Name of a registered normaliser.
    :ivar params: Keyword arguments for the normaliser.
    :ivar in_composite: If ``False`` the metric can be viewed on its own but
        has no slider and is left out of the combined score.
    """

    key: str
    label: str
    short: str
    column: str
    better: str = "higher"
    weight: float = 5
    format: str = "dec1"
    normaliser: str = "percentile_clip"
    params: Mapping[str, float] = field(default_factory=dict)
    in_composite: bool = True

    def __post_init__(self) -> None:
        if not _KEY_PATTERN.match(self.key):
            raise ConfigError(f"Metric key {self.key!r} must match {_KEY_PATTERN.pattern}")
        if self.better not in DIRECTIONS:
            raise ConfigError(f"Metric {self.key!r}: better must be one of {DIRECTIONS}")
        if not 0 <= self.weight <= WEIGHT_MAX:
            raise ConfigError(f"Metric {self.key!r}: weight must be 0-{WEIGHT_MAX}")
        get_format(self.format)  # raises ConfigError if unknown
        check_normaliser_args(self.normaliser, self.params)


@dataclass(frozen=True)
class RowFilter:
    """A yes/no rule applied to areas, which the user can toggle in the sidebar.

    :ivar key: Unique identifier.
    :ivar label: Checkbox text.
    :ivar expression: A pandas expression over CSV columns that is ``True`` for
        areas to **keep**, e.g. ``'owned_pct < 50'``.  Evaluated with
        :meth:`pandas.DataFrame.eval`.
    :ivar enabled: Whether the box starts ticked.
    """

    key: str
    label: str
    expression: str
    enabled: bool = True

    def __post_init__(self) -> None:
        if not _KEY_PATTERN.match(self.key):
            raise ConfigError(f"Filter key {self.key!r} must match {_KEY_PATTERN.pattern}")


#: The scored criteria, in the order they appear in the sidebar.
#: Starting weights follow the High / Medium / Low guidance in PROJECT_CONTEXT.md
#: (High = 8, Medium = 5, Low = 2).
#:
#: Overlaps (Spearman rho on the shipped data) and what was done about them:
#:
#: * price <-> yield about -0.95 and price <-> deposit time exactly 1.0, because rent barely
#:   varies between areas: yield and deposit time are **view-only** (``in_composite=False``);
#:   price carries "cheaper is better" once.
#: * cohort <-> renters 0.99 and cohort <-> rented share 0.97 (the cohort estimate is built
#:   from the renter count): renters and rented share are **view-only**; cohort carries them.
#: * age and salary feed the cohort estimate too, but they vary independently of the renter
#:   count, so they stay in the score; their weights are the judgement call to defend.
METRICS: tuple[Metric, ...] = (
    Metric("yield", "Gross rental yield (view only: mirrors price)", "Yield", "est_gross_yield_pct",
           better="higher", weight=8, format="pct1", in_composite=False),
    Metric("growth", "Price growth, 3 years (mix-adjusted)", "Growth", "mix_adj_3yr_growth_pct",
           better="higher", weight=8, format="pct1"),
    Metric("renters", "Non-student renter households (view only: cohort covers it)", "Renters",
           "est_non_student_renter_hh", better="higher", weight=8, format="int", in_composite=False),
    Metric("price", "Median price (cheaper = better)", "Price", "median_price_gbp",
           better="lower", weight=5, format="gbp_k"),
    Metric("rented_share", "Private-rented share of households (view only)", "Rented %",
           "private_rented_pct", better="higher", weight=5, format="pct1", in_composite=False),
    Metric("age", "Renters aged 25-39 (target cohort age band)", "Age 25-39",
           "cohort_age_pct", better="higher", weight=8, format="pct1"),
    Metric("salary", "Expected salary inside the target band (proxy)", "Salary",
           "expected_salary_gbp", better="higher", weight=6, format="gbp_k",
           normaliser="target_band", params={"low": 30000, "high": 60000, "falloff": 15000}),
    Metric("cohort", "Target-cohort households (renters 25-39 in the salary band)", "Cohort",
           "target_cohort_hh", better="higher", weight=8, format="int"),
    Metric("deposit", "Time to average deposit (view only: mirrors price)", "Deposit time",
           "time_to_deposit_years", better="lower", weight=5, format="yrs1", in_composite=False),
    Metric("stability", "Price stability (steadier = better)", "Stability",
           "price_stability", better="higher", weight=4, format="int"),
    Metric("epc", "Homes rated EPC C or better", "EPC C+", "epc_c_plus_pct",
           better="higher", weight=2, format="pct1"),
    Metric("green", "Green space coverage", "Green", "green_space_pct",
           better="higher", weight=2, format="pct1"),
    Metric("schools", "School proximity: Good/Outstanding schools within 1.5 km", "Schools",
           "good_outstanding_schools_within_1_5km",
           better="higher", weight=4, format="int"),
    Metric("commute", "Transport proximity: distance to Temple Meads (closer = better)",
           "Transport", "dist_temple_meads_km",
           better="lower", weight=4, format="km2"),
    # Off by default (weight 0): the segment presets in outreach.py switch these on.
    Metric("centre", "City-centre proximity (closer = better)", "Centre", "dist_city_centre_km",
           better="lower", weight=0, format="km2"),
    Metric("uwe", "Filton / UWE proximity (closer = better)", "UWE", "dist_filton_uwe_km",
           better="lower", weight=0, format="km2"),
)

#: Toggleable area filters.  The student filter is mandatory per the project
#: brief (students inflate renter numbers but are not the priced-out middle);
#: the thin-sample filter is off by default because the brief says to *flag*,
#: not remove, those areas.
FILTERS: tuple[RowFilter, ...] = (
    RowFilter("no_students", "Exclude student-heavy areas",
              'primary_segment_profile != "Student-Heavy (Filter/Caution)"', enabled=True),
    RowFilter("enough_sales", "Exclude areas with fewer than 30 sales",
              "~low_sales_sample_flag", enabled=False),
)

#: How an area is named in the table and map tooltips.  Any CSV columns may be
#: used inside the braces.
LABEL_TEMPLATE = "{lsoa_name} - {ward_name}"

#: CSV columns holding each area's coordinates.
LAT_COLUMN = "lat"
LON_COLUMN = "lon"


def validate_registry(metrics: tuple[Metric, ...], filters: tuple[RowFilter, ...]) -> None:
    """Check the registries for duplicates and for an empty composite.

    :raises ConfigError: On duplicate keys, or if no metric is in the composite.
    """
    for kind, items in (("metric", metrics), ("filter", filters)):
        keys = [item.key for item in items]
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        if dupes:
            raise ConfigError(f"Duplicate {kind} keys: {dupes}")
    if not any(m.in_composite for m in metrics):
        raise ConfigError("At least one metric must have in_composite=True.")


validate_registry(METRICS, FILTERS)
