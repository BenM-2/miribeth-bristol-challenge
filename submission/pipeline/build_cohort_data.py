"""Add the target-cohort columns to ``Bristol_Focused_Data.csv`` (changes.md section 1).

Run from ``submission/``::

    python -m pipeline.build_cohort_data              # download if possible, else placeholder
    python -m pipeline.build_cohort_data --offline    # never touch the network
    python -m pipeline.build_cohort_data --raw data/raw --low 30000 --high 60000

Columns written (all area-level, one row per LSOA; nothing about individuals):

===========================  ==================================================
``age_25_39_pct``            Census 2021 TS007A: 25-29 + 30-34 + 35-39, % of residents
``renter_age_25_39_pct``     tenure-by-age (renters only) if supplied, else blank
``cohort_age_pct``           the one the model uses: renter-age if present, else all-resident age
``expected_salary_gbp``      TS063 occupation mix x ASHE median pay by occupation
``share_in_salary_band``     share of earners inside [low, high] (log-normal assumption)
``target_cohort_hh``         ``est_non_student_renter_hh x cohort_age_pct/100 x share_in_salary_band``
``cohort_data_source``       ``census2021`` or ``placeholder (...)`` so no one mistakes stand-ins for data
===========================  ==================================================

Sources (all OGL v3.0, per ``data-sources.md``; confirm the table codes on the source page):

* Census 2021 TS007A age by five-year bands, TS063 occupation - Nomis bulk tables,
  https://www.nomisweb.co.uk/sources/census_2021_bulk (LSOA-level CSVs).
* ONS ASHE median annual pay by SOC major group - see ``reference/ashe_median_pay_by_soc.csv``
  (the figures shipped there are approximations and flagged as such).
* Optional tenure-by-age: a custom Nomis extract saved as ``data/raw/tenure_by_age_lsoa.csv``
  with columns ``lsoa_code, renters_25_39, renters_total``.

If the files are not in ``data/raw/`` the script tries to download them.  If that fails (no
network) it falls back to **placeholder** columns derived from columns already in the CSV, and
says so on screen and in ``cohort_data_source``.
"""

from __future__ import annotations

import argparse
import io
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from flaskapp import cohort

HERE = Path(__file__).resolve().parent
SUBMISSION = HERE.parent
DEFAULT_CSV = SUBMISSION / "flaskapp" / "Bristol_Focused_Data.csv"
DEFAULT_RAW = SUBMISSION.parent / "data" / "raw"
REFERENCE = HERE / "reference" / "ashe_median_pay_by_soc.csv"

NOMIS = "https://www.nomisweb.co.uk/output/census/2021/{code}.zip"
TABLES = {"census2021-ts007a": "age", "census2021-ts063": "occupation"}

DERIVED = ["age_25_39_pct", "renter_age_25_39_pct", "cohort_age_pct", "cohort_age_source",
           "expected_salary_gbp", "share_in_salary_band", "target_cohort_hh", "cohort_data_source"]


def load_pay(path: Path = REFERENCE) -> dict[str, float]:
    """``{"1": 46000.0, ...}`` from the reference file."""
    ref = pd.read_csv(path, dtype={"soc_major_group": str})
    return dict(zip(ref["soc_major_group"], ref["median_annual_pay_gbp"].astype(float)))


def download(raw: Path) -> list[str]:
    """Try to fetch the census tables into ``raw``.  Returns the problems (empty = fine)."""
    import requests  # imported here so offline use needs nothing extra

    raw.mkdir(parents=True, exist_ok=True)
    problems = []
    for code in TABLES:
        target = raw / f"{code}-lsoa.csv"
        if target.exists():
            continue
        try:
            resp = requests.get(NOMIS.format(code=code), timeout=60)
            resp.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                name = next(n for n in zf.namelist() if n.endswith("-lsoa.csv"))
                target.write_bytes(zf.read(name))
        except Exception as exc:  # noqa: BLE001 - any failure means "fall back and say so"
            problems.append(f"{code}: {exc.__class__.__name__}: {str(exc)[:80]}")
    return problems


def _find(columns: list[str], pattern: str) -> str:
    hits = [c for c in columns if re.search(pattern, c, flags=re.I)]
    if len(hits) != 1:
        raise ValueError(f"expected one column matching {pattern!r}, found {hits}")
    return hits[0]


def read_age(path: Path) -> pd.Series:
    """% of residents aged 25-39 per LSOA from the TS007A LSOA file."""
    df = pd.read_csv(path)
    cols = list(df.columns)
    code = _find(cols, r"geography code")
    total = _find(cols, r"^age: total")
    parts = [_find(cols, rf"aged {a} to {b} years") for a, b in ((25, 29), (30, 34), (35, 39))]
    return pd.Series(100 * df[parts].sum(axis=1).values / df[total].values, index=df[code], name="age_25_39_pct")


def read_occupation(path: Path) -> pd.DataFrame:
    """Occupation counts per LSOA, one column per SOC major group (``"1"`` ... ``"9"``)."""
    df = pd.read_csv(path)
    cols = list(df.columns)
    code = _find(cols, r"geography code")
    out = pd.DataFrame(index=df[code])
    for g in range(1, 10):
        out[str(g)] = df[_find(cols, rf"occupation \(current\): {g}\.")].values
    return out


def read_renter_age(path: Path) -> pd.Series:
    """% of renting residents aged 25-39 from the optional custom extract."""
    df = pd.read_csv(path)
    return pd.Series(100 * df["renters_25_39"].values / df["renters_total"].where(df["renters_total"] > 0).values,
                     index=df["lsoa_code"], name="renter_age_25_39_pct")


def add_cohort_columns(frame: pd.DataFrame, *, age: pd.Series | None, occupation: pd.DataFrame | None,
                       renter_age: pd.Series | None, pay: dict[str, float],
                       low: float, high: float) -> pd.DataFrame:
    """Return ``frame`` with the :data:`DERIVED` columns (pure function, easy to test).

    When ``age`` / ``occupation`` are ``None`` the corresponding placeholder is used:

    * age        -> ``age_25_44_pct x 15/20`` (25-39 is 15 of the 20 years in 25-44);
    * occupation -> a two-group mix from ``prof_managers_pct`` (SOC 1-3 share) against the
      average pay of SOC 4-9, i.e. the stop-gap named in changes.md.
    """
    out = frame.drop(columns=[c for c in DERIVED if c in frame.columns]).copy()
    codes = out["lsoa_code"]
    notes = []

    if age is not None:
        out["age_25_39_pct"] = codes.map(age).astype(float)
    else:
        out["age_25_39_pct"] = out["age_25_44_pct"] * cohort.PLACEHOLDER_AGE_FACTOR
        notes.append("age")
    out["renter_age_25_39_pct"] = codes.map(renter_age).astype(float) if renter_age is not None else np.nan
    out["cohort_age_pct"] = out["renter_age_25_39_pct"].fillna(out["age_25_39_pct"])
    out["cohort_age_source"] = np.where(out["renter_age_25_39_pct"].notna(), "renters 25-39 (tenure by age)",
                                        "all residents 25-39" if age is not None else "placeholder: 25-44 x 15/20")

    if occupation is not None:
        mix = occupation.reindex(codes).reset_index(drop=True)
        out["expected_salary_gbp"] = cohort.expected_salary(mix, pay).values
    else:
        senior = np.mean([pay[g] for g in ("1", "2", "3")])
        other = np.mean([pay[g] for g in ("4", "5", "6", "7", "8", "9")])
        share = (out["prof_managers_pct"] / 100.0).clip(0, 1)
        out["expected_salary_gbp"] = share * senior + (1 - share) * other
        notes.append("salary")

    out["share_in_salary_band"] = cohort.share_in_band(out["expected_salary_gbp"], low, high)
    out["target_cohort_hh"] = cohort.target_cohort_households(
        out["est_non_student_renter_hh"], out["cohort_age_pct"], out["share_in_salary_band"])
    out["cohort_data_source"] = "census2021" if not notes else "placeholder (" + ", ".join(notes) + ")"
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    p.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    p.add_argument("--low", type=float, default=cohort.SALARY_LOW)
    p.add_argument("--high", type=float, default=cohort.SALARY_HIGH)
    p.add_argument("--offline", action="store_true", help="do not try to download")
    args = p.parse_args(argv)

    frame = pd.read_csv(args.csv)
    if not args.offline:
        problems = download(args.raw)
        for line in problems:
            print(f"  could not download {line}")

    age = occupation = renter_age = None
    try:
        age = read_age(args.raw / "census2021-ts007a-lsoa.csv")
        occupation = read_occupation(args.raw / "census2021-ts063-lsoa.csv")
        print("Using Census 2021 TS007A + TS063 from", args.raw)
    except (OSError, ValueError, StopIteration) as exc:
        age = occupation = None
        print(f"Census tables unavailable ({exc.__class__.__name__}); building PLACEHOLDER columns.")
        print("Manual downloads needed for real values (Nomis bulk, LSOA csv):")
        print("  census2021-ts007a-lsoa.csv  (age, five-year bands)")
        print("  census2021-ts063-lsoa.csv   (occupation)")
        print(f"  save both in {args.raw}")
    extra = args.raw / "tenure_by_age_lsoa.csv"
    if extra.is_file():
        renter_age = read_renter_age(extra)

    out = add_cohort_columns(frame, age=age, occupation=occupation, renter_age=renter_age,
                             pay=load_pay(), low=args.low, high=args.high)
    out.to_csv(args.csv, index=False)
    print(f"Wrote {len(out)} areas to {args.csv}; source = {out['cohort_data_source'].iloc[0]}; "
          f"cohort households = {out['target_cohort_hh'].sum():,.0f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
