"""Demographics: JSON-defined target groups, and the area-level search they drive.

A *demographic* is a small JSON object describing a group of renters Miribeth might
reach.  Only ``id`` and ``name`` are required; every criterion is **optional** so the
popup can select "features of the json" (changes.md section 6):

==============  ==========================================================================
Field           Meaning
==============  ==========================================================================
``salary_min``  Bottom of the salary range, GBP a year.  ``salary_max`` is the top.
``age_min``     Youngest age.  ``age_max`` is the oldest (25-44 is what the data covers).
``school_max_km``  Furthest acceptable distance to the nearest school (closeness requirement).
``is_family``   ``true`` = households with children, ``false`` = without, ``null`` = either.
``preset``      Key of a where-they-want-to-live weight preset (:mod:`flaskapp.outreach`).
==============  ==========================================================================

**Only area-level numbers are used** (one row per LSOA).  The search never reads or stores
anything about an individual, and a demographic is a description of a *group*.

How an area is matched (:func:`match`), in plain English: for every non-student area,

* estimate the households in the group:
  ``non-student renter households x share aged [age_min, age_max] x share paid [salary_min,
  salary_max] x family factor``;
* keep areas where the nearest school is within ``school_max_km`` (if set) and the estimate
  is at least :data:`MIN_GROUP_HH`;
* rank by that estimate.

Assumptions (state them in Q&A): age share assumes ages are spread evenly inside the census
25-44 band; salary share uses the same log-normal assumption as :mod:`flaskapp.cohort`;
the family factor is the area's share of households with dependent children (or its
complement).  A resident age share is applied to households, an approximation.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Mapping, Optional

import pandas as pd

from . import cohort
from .errors import ConfigError

DEFAULTS_PATH = Path(__file__).resolve().parent / "data" / "demographics.json"

#: Ages the data can speak to (the census band the CSV holds).
DATA_AGE_MIN, DATA_AGE_MAX = 25, 44

#: Areas estimated to hold fewer households than this are not "matches".
MIN_GROUP_HH = 5.0

FIELDS = ("salary_min", "salary_max", "age_min", "age_max", "school_max_km", "is_family", "preset")
_TEXT_OK = re.compile(r"^[\w\s,.'&/()-]*$")
_ID_OK = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")


class DemographicError(ValueError):
    """A demographic is not valid; ``errors`` lists every problem in plain English."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _number(raw: Mapping[str, Any], key: str, errors: list[str], low: float, high: float) -> Optional[float]:
    value = raw.get(key)
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        errors.append(f"{key} must be a number")
        return None
    if not low <= value <= high:
        errors.append(f"{key} must be between {low:g} and {high:g}")
        return None
    return float(value)


def validate_demographic(raw: Any, presets: Optional[set[str]] = None) -> dict[str, Any]:
    """Check one demographic and return a clean copy with every field present (``None`` = unused).

    Free text is restricted to letters, digits and basic punctuation because the name and
    description are sent to a text model: this keeps odd instructions out of the prompt.

    :param raw: The decoded JSON object.
    :param presets: Valid preset keys; ``None`` skips that check.
    :raises DemographicError: Listing every problem.
    """
    if not isinstance(raw, Mapping):
        raise DemographicError(["a demographic must be a JSON object"])
    errors: list[str] = []
    did = str(raw.get("id", "")).strip()
    name = str(raw.get("name", "")).strip()
    desc = str(raw.get("description", "") or "").strip()
    if not _ID_OK.match(did):
        errors.append("id must be 1-40 characters: lowercase letters, digits, - or _")
    if not 1 <= len(name) <= 60 or not _TEXT_OK.match(name):
        errors.append("name must be 1-60 characters of letters, digits and basic punctuation")
    if len(desc) > 240 or not _TEXT_OK.match(desc):
        errors.append("description must be at most 240 characters of letters, digits and basic punctuation")

    clean: dict[str, Any] = {"id": did, "name": name, "description": desc}
    clean["salary_min"] = _number(raw, "salary_min", errors, 0, 500_000)
    clean["salary_max"] = _number(raw, "salary_max", errors, 0, 500_000)
    clean["age_min"] = _number(raw, "age_min", errors, 16, 100)
    clean["age_max"] = _number(raw, "age_max", errors, 16, 100)
    clean["school_max_km"] = _number(raw, "school_max_km", errors, 0.1, 20)
    for lo, hi, label in (("salary_min", "salary_max", "salary"), ("age_min", "age_max", "age")):
        if clean[lo] is not None and clean[hi] is not None and clean[lo] >= clean[hi]:
            errors.append(f"{label} range must have {lo} below {hi}")
    fam = raw.get("is_family")
    if fam is not None and not isinstance(fam, bool):
        errors.append("is_family must be true, false or null")
        fam = None
    clean["is_family"] = fam
    preset = raw.get("preset")
    if preset in ("", None):
        preset = None
    elif presets is not None and preset not in presets:
        errors.append(f"preset must be one of {sorted(presets)}")
    clean["preset"] = preset
    if errors:
        raise DemographicError(errors)
    return clean


def load_defaults(path: Path = DEFAULTS_PATH, presets: Optional[set[str]] = None) -> list[dict[str, Any]]:
    """Read and validate the default demographics file.

    :raises ConfigError: If the file is missing, not JSON, or any entry is invalid.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ConfigError(f"Cannot read demographics file {path}: {exc}") from None
    items = data.get("demographics") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        raise ConfigError(f"{path}: expected an object with a non-empty 'demographics' list")
    out, seen = [], set()
    for i, raw in enumerate(items):
        try:
            demo = validate_demographic(raw, presets)
        except DemographicError as exc:
            raise ConfigError(f"{path}: demographic #{i + 1}: {exc}") from None
        if demo["id"] in seen:
            raise ConfigError(f"{path}: duplicate demographic id {demo['id']!r}")
        seen.add(demo["id"])
        out.append(demo)
    return out


def describe(demo: Mapping[str, Any]) -> list[str]:
    """Human-readable criteria, e.g. ``["salary £30,000-£40,000", "age 25-32", ...]``."""
    parts = []
    lo, hi = demo.get("salary_min"), demo.get("salary_max")
    if lo is not None or hi is not None:
        parts.append("salary " + (f"£{lo:,.0f}" if lo is not None else "any") + "-"
                     + (f"£{hi:,.0f}" if hi is not None else "any"))
    lo, hi = demo.get("age_min"), demo.get("age_max")
    if lo is not None or hi is not None:
        parts.append("age " + (f"{lo:.0f}" if lo is not None else "any") + "-" + (f"{hi:.0f}" if hi is not None else "any"))
    if demo.get("school_max_km") is not None:
        parts.append(f"nearest school within {demo['school_max_km']:g} km")
    if demo.get("is_family") is True:
        parts.append("households with children")
    elif demo.get("is_family") is False:
        parts.append("households without children")
    return parts


def age_share(age_pct_25_44: pd.Series, age_min: Optional[float], age_max: Optional[float]) -> pd.Series:
    """Share (0-1) of residents in ``[age_min, age_max]`` assuming an even spread over 25-44.

    :param age_pct_25_44: ``age_25_44_pct`` per area.
    """
    lo = DATA_AGE_MIN if age_min is None else max(age_min, DATA_AGE_MIN)
    hi = (DATA_AGE_MAX + 1) if age_max is None else min(age_max + 1, DATA_AGE_MAX + 1)
    years = max(hi - lo, 0)
    return age_pct_25_44 / 100.0 * years / (DATA_AGE_MAX + 1 - DATA_AGE_MIN)


def group_households(frame: pd.DataFrame, demo: Mapping[str, Any]) -> pd.Series:
    """Estimated households in the demographic, per area (``NaN`` where inputs are missing)."""
    base = frame["est_non_student_renter_hh"].astype(float)
    ages = age_share(frame["age_25_44_pct"].astype(float), demo.get("age_min"), demo.get("age_max"))
    if demo.get("salary_min") is None and demo.get("salary_max") is None:
        band = pd.Series(1.0, index=frame.index)
    else:
        band = cohort.share_in_band(frame["expected_salary_gbp"], demo.get("salary_min") or 1.0,
                                    demo.get("salary_max") or 1e7)
    fam = frame["families_with_kids_pct"].astype(float) / 100.0
    factor = fam if demo.get("is_family") is True else (1 - fam) if demo.get("is_family") is False else 1.0
    return base * ages * band * factor


def match(frame: pd.DataFrame, demo: Mapping[str, Any], min_hh: float = MIN_GROUP_HH) -> dict[str, Any]:
    """Areas matching a demographic, best first.

    :param frame: The prepared frame (index = area id, as in ``/api/rows``).
    :param demo: A validated demographic.
    :returns: ``{"ids": [...], "households": {id: n}, "total": n, "criteria": [...]}``.
    """
    hh = group_households(frame, demo)
    ok = (frame["primary_segment_profile"] != "Student-Heavy (Filter/Caution)") & (hh >= min_hh)
    if demo.get("school_max_km") is not None:
        ok &= frame["nearest_school_km"] <= demo["school_max_km"]
    hits = hh[ok].sort_values(ascending=False)
    return {
        "ids": [int(i) for i in hits.index],
        "households": {int(i): round(float(v), 1) for i, v in hits.items()},
        "total": round(float(hits.sum())),
        "criteria": describe(demo),
    }
