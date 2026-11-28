"""The Flask application: two routes and no maths.

* ``GET /``          - the page (Jinja2 template ``index.html``).
* ``GET /api/rows``  - every area with its scores, display strings and filter flags.

All real work lives elsewhere: the model in :mod:`flaskapp.metrics`, the
algorithms in :mod:`flaskapp.scoring`, data handling in :mod:`flaskapp.dataset`.
Because the app is built by :func:`create_app` from a :class:`Settings` object,
tests can create as many independent apps as they like.

Run it with ``python -m flaskapp`` or ``flask --app flaskapp run --debug``.
"""

from __future__ import annotations

from typing import Any, Optional

from flask import Flask, jsonify, render_template

from .dataset import DEPOSIT_PCT, MONTHLY_SAVING_GBP, build_rows, load_frame, validate_frame
from .metrics import WEIGHT_MAX
from .settings import Settings


def client_config(settings: Settings) -> dict[str, Any]:
    """The settings the browser needs, as a JSON-serialisable dict.

    This is the *only* description of the model the JavaScript receives, which
    is why the front end contains no metric names at all.

    :param settings: The configuration.
    """
    composite = [m for m in settings.metrics if m.in_composite]
    has_composite = len(composite) >= 2
    return {
        "hasComposite": has_composite,
        "defaultView": "combined" if has_composite else settings.metrics[0].key,
        "metrics": [
            {
                "key": m.key,
                "label": m.label,
                "short": m.short,
                "weight": m.weight,
                "inComposite": m.in_composite,
            }
            for m in settings.metrics
        ],
        "filters": [
            {"key": f.key, "label": f.label, "enabled": f.enabled} for f in settings.filters
        ],
        "topN": settings.top_n,
        "deposit": {"pct": DEPOSIT_PCT, "monthlySaving": MONTHLY_SAVING_GBP},
        "center": {"lat": settings.map_center[0], "lng": settings.map_center[1]},
        "zoom": settings.map_zoom,
    }


def create_app(settings: Optional[Settings] = None) -> Flask:
    """Application factory.

    The dataset is loaded, validated and scored **once, here**, so a
    configuration mistake stops the app from starting rather than failing on the
    first visitor's request.

    :param settings: Configuration; defaults to :meth:`Settings.from_env`.
    :returns: A ready-to-serve Flask app.
    :raises ConfigError: If the model definition does not match the data.
    """
    settings = settings or Settings.from_env()
    frame = load_frame(settings.csv_path)
    validate_frame(frame, settings)
    rows = build_rows(frame, settings)
    config = client_config(settings)

    app = Flask(__name__)
    app.jinja_env.trim_blocks = True    # no blank lines where {% %} tags were
    app.jinja_env.lstrip_blocks = True

    @app.route("/")
    def index() -> str:
        """Render the page.  Without a Maps key a notice replaces the map."""
        return render_template(
            "index.html",
            maps_key=settings.maps_key,
            metrics=settings.metrics,
            filters=settings.filters,
            config=config,
            row_count=len(rows),
            districts=sorted({r["postcode"] for r in rows}, key=lambda d: (len(d), d)),
            weight_max=WEIGHT_MAX,
        )

    @app.route("/api/rows")
    def api_rows():
        """Return ``{"rows": [...]}``; see :func:`flaskapp.dataset.build_rows`."""
        return jsonify({"rows": rows})

    return app
