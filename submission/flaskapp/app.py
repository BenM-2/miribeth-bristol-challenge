import os
from functools import cache
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template

load_dotenv()
app = Flask(__name__)

# app.py is in submission/flaskapp/, the CSV is two levels up (project root)
CSV_PATH = Path(__file__).resolve().parents[2] / "ranked_houses.csv"

# CSV column -> API field. Edit the left-hand names if your CSV changes.
REQUIRED_COLUMNS: dict[str, str] = {
    "postcode": "postcode",
    "lat": "lat",
    "lon": "lng",
    "price": "price",
    "nearest_school_km": "school_km",
    "closeness_score": "closeness",
}
# Shown on the page automatically once the ranking script writes this column.
OPTIONAL_COLUMNS: dict[str, str] = {"nearest_business_km": "business_km"}


def load_points(path: Path = CSV_PATH) -> list[dict[str, float]]:
    df = pd.read_csv(path, usecols=["lat", "lon", "closeness_score"]).dropna()
    return (
        df.rename(columns={"lon": "lng", "closeness_score": "value"})
        .to_dict(orient="records")
    )


@cache
def load_properties(path: Path = CSV_PATH) -> list[dict[str, Any]]:
    """Per-property metrics for the heatmap page (separate from /api/points)."""
    header = list(pd.read_csv(path, nrows=0).columns)
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise ValueError(f"{path.name} is missing {missing} (found: {header})")
    mapping = {**REQUIRED_COLUMNS, **{c: n for c, n in OPTIONAL_COLUMNS.items() if c in header}}
    df = pd.read_csv(path, usecols=list(mapping)).dropna().rename(columns=mapping)
    df[["lat", "lng"]] = df[["lat", "lng"]].round(5)
    for col in ("school_km", "business_km"):
        if col in df:
            df[col] = df[col].round(3)
    df["closeness"] = df["closeness"].round(4)
    return df.to_dict(orient="records")


POINTS = load_points()


@app.route("/")
def index():
    key = os.environ.get("GOOGLE_MAPS_API_KEY")
    if not key:
        raise RuntimeError("GOOGLE_MAPS_API_KEY is not set")
    return render_template("index.html", maps_key=key)


@app.route("/api/points")
def points():
    return jsonify(POINTS)


@app.route("/api/properties")
def properties():
    return jsonify(load_properties())


if __name__ == "__main__":
    app.run(debug=True)