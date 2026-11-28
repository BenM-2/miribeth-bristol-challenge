"""Target-cohort maths shared by the data pipeline, the model and the demographic search.

The *target cohort* is the group Miribeth most wants to reach first: renters aged
25-39 earning inside a salary band (default £30k-£60k), excluding students.
Everything here works on **area-level** numbers only (one row per LSOA); no
individual's data is read or stored.

Three small, separately testable pieces:

* :func:`share_in_band` - from an area's *expected* salary, the share of its
  earners who fall inside ``[low, high]`` (a log-normal assumption, see below).
* :func:`expected_salary` - occupation mix x median pay by occupation.
* :func:`target_cohort_households` - the headline "how many households" number.

Salary assumption (say this out loud in Q&A)
--------------------------------------------
Census 2021 has no income table at LSOA level, so salary is a **proxy**:
the area's occupation mix (TS063) multiplied by median pay per occupation group
(ONS ASHE).  Within an area we then assume pay is log-normally distributed
around that expected salary with spread :data:`SALARY_SIGMA`.  Both the
occupation-pay table and the spread are assumptions, not measurements; change
them in ``pipeline/reference/`` and below.
"""

from __future__ import annotations

import math
from typing import Mapping

import numpy as np
import pandas as pd

#: Default salary band for the target cohort (GBP a year).
SALARY_LOW = 30_000.0
SALARY_HIGH = 60_000.0

#: Spread (sigma of ln(pay)) of earnings *within* one area.  ASSUMPTION: about
#: 0.45 matches the dispersion of UK full-time pay; it is not derived from data.
SALARY_SIGMA = 0.45

#: Census 2021 5-year age bands that make up the target age range.
AGE_BANDS = ("25-29", "30-34", "35-39")

#: Raw census column the placeholder uses when real age bands are unavailable.
PLACEHOLDER_AGE_FACTOR = 15 / 20  # 25-39 is 15 of the 20 years in the 25-44 band

_erf = np.vectorize(math.erf, otypes=[float])


def _normal_cdf(z: pd.Series | np.ndarray) -> np.ndarray:
    """Standard normal CDF, vectorised (no SciPy needed)."""
    return 0.5 * (1.0 + _erf(np.asarray(z, dtype=float) / math.sqrt(2.0)))


def share_in_band(
    expected: pd.Series | float,
    low: float = SALARY_LOW,
    high: float = SALARY_HIGH,
    sigma: float = SALARY_SIGMA,
) -> pd.Series | float:
    """Share of earners (0-1) whose pay lies in ``[low, high]``.

    Pay is modelled as log-normal with *mean* equal to the area's
    ``expected`` salary and log-spread ``sigma``.  Missing or non-positive
    expected salaries give ``NaN``.

    :param expected: Expected salary per area (Series) or one value.
    :param low: Bottom of the band, GBP.
    :param high: Top of the band, GBP.
    :param sigma: Within-area log-spread (assumption, see module docstring).
    :raises ValueError: If ``low >= high`` or ``sigma <= 0``.
    """
    if not low < high:
        raise ValueError(f"low must be below high, got {low} >= {high}")
    if sigma <= 0:
        raise ValueError("sigma must be positive")
    scalar = not isinstance(expected, pd.Series)
    series = pd.Series([expected] if scalar else expected, dtype=float)
    valid = series.where(series > 0)
    mu = np.log(valid) - sigma**2 / 2.0
    share = _normal_cdf((np.log(high) - mu) / sigma) - _normal_cdf((np.log(low) - mu) / sigma)
    result = pd.Series(share, index=series.index).where(valid.notna())
    return float(result.iloc[0]) if scalar else result


def expected_salary(mix: pd.DataFrame, pay: Mapping[str, float]) -> pd.Series:
    """Occupation-mix-weighted median pay for each area.

    :param mix: One column per occupation group (counts or shares) and one row
        per area.  Column names must be keys of ``pay``.
    :param pay: Median annual pay per occupation group, GBP.
    :returns: Expected salary per area; ``NaN`` where the area has no occupation data.
    """
    columns = list(pay)
    missing = [c for c in columns if c not in mix.columns]
    if missing:
        raise ValueError(f"Occupation columns missing from mix: {missing}")
    weights = mix[columns].astype(float)
    totals = weights.sum(axis=1)
    weighted = sum(weights[c] * pay[c] for c in columns)
    return (weighted / totals.where(totals > 0)).astype(float)


def target_cohort_households(
    non_student_renter_hh: pd.Series,
    age_pct: pd.Series,
    band_share: pd.Series,
) -> pd.Series:
    """Estimated households in the target cohort.

    ``non_student_renter_hh x (age 25-39 %) / 100 x (share in salary band)``

    Households and people are different units: applying a *resident* age share
    to *households* is an approximation (a stated weak spot).
    """
    return non_student_renter_hh * age_pct / 100.0 * band_share
