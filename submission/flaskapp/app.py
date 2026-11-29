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

import hashlib
import json
import re
from typing import Any, Optional

from flask import Flask, Response, abort, jsonify, render_template, request, send_from_directory, stream_with_context

from .dataset import DEPOSIT_PCT, MONTHLY_SAVING_GBP, build_rows, load_frame, prepare_frame, validate_frame
from . import campaign, demographics
from .outreach import PRESETS, preset_by_key
from .metrics import WEIGHT_MAX
from .settings import Settings


def client_config(settings: Settings, data_source: str = "") -> dict[str, Any]:
    """The settings the browser needs, as a JSON-serialisable dict.

    This is the *only* description of the model the JavaScript receives, which
    is why the front end contains no metric names at all.

    :param settings: The configuration.
    :param data_source: ``cohort_data_source`` of the dataset; ``placeholder...`` shows a warning.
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
        "presets": [{"key": p.key, "label": p.label, "why": p.why, "weights": dict(p.weights)} for p in PRESETS],
        "cohortSource": data_source,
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
    area_frame = prepare_frame(frame, settings)   # index = the ids used in /api/rows
    rows = build_rows(frame, settings)
    config = client_config(settings, str(area_frame["cohort_data_source"].iloc[0])
                           if "cohort_data_source" in area_frame else "")
    preset_keys = {p.key for p in PRESETS}
    defaults = demographics.load_defaults(presets=preset_keys)
    config["demographics"] = defaults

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

    # ---- Demographic search (changes.md section 6) ------------------------------
    def _demo_from_request() -> dict[str, Any]:
        """The validated ``demographic`` in a JSON body, or a 400 listing the problems."""
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            abort(Response(json.dumps({"error": "Send a JSON body."}), 400, mimetype="application/json"))
        try:
            return demographics.validate_demographic(body.get("demographic"), preset_keys)
        except demographics.DemographicError as exc:
            abort(Response(json.dumps({"error": "Invalid demographic", "details": exc.errors}), 400,
                           mimetype="application/json"))

    @app.get("/api/demographics")
    def api_demographics():
        """The default demographics (from ``data/demographics.json``)."""
        return jsonify({"demographics": defaults})

    @app.post("/api/demographics/match")
    def api_demographics_match():
        """Validate a demographic and return its matching areas and its search defaults."""
        demo = _demo_from_request()
        result = demographics.match(area_frame, demo)
        preset = preset_by_key(demo["preset"]) if demo["preset"] else None
        result["demographic"] = demo
        result["defaults"] = {"preset": demo["preset"], "weights": dict(preset.weights) if preset else None,
                              "maxSchoolKm": demo["school_max_km"]}
        return jsonify(result)

    # ---- AI campaign (changes.md section 7) --------------------------------------
    key_hint = "Set OPENROUTER_API_KEY (in the environment or a .env file) and restart to enable generation."
    sim_hint = ("Simulation mode: no API key is used. The storyboard comes from a template and the clips are "
                "placeholders. Set OPENROUTER_API_KEY (and unset CAMPAIGN_SIMULATE) for real generation.")
    job_id_ok = re.compile(r"^[A-Za-z0-9_-]{1,120}$")

    def _fail(message: str, status: int):
        return jsonify({"error": message}), status

    def _facts_for(demo: dict[str, Any]) -> dict[str, Any]:
        found = demographics.match(area_frame, demo)
        return campaign.area_facts(area_frame, found["ids"], {int(k): v for k, v in found["households"].items()})

    @app.get("/campaign")
    def campaign_page() -> str:
        """The separate campaign page."""
        return render_template("campaign.html", maps_key=None, config=config,
                               has_key=bool(settings.openrouter_key), key_hint=key_hint,
                               simulate=settings.simulate, sim_hint=sim_hint,
                               text_model=settings.text_model, video_model=settings.video_model)

    @app.post("/api/campaign/script")
    def api_campaign_script():
        """Storyboard + caption for a demographic, checked against the message guide."""
        demo = _demo_from_request()
        if not settings.simulate and not settings.openrouter_key:
            return _fail(key_hint, 503)
        facts = _facts_for(demo)
        if settings.simulate:
            tool = campaign.SIM_TOOL
            script, prompt = campaign.simulate_script(demo, facts)
        else:
            tool = settings.text_model
            try:
                script, prompt = campaign.generate_script(settings.openrouter_key, settings.text_model, demo, facts)
            except campaign.OpenRouterError as exc:
                return _fail(str(exc), 502)
        campaign.log_generation(settings.campaign_dir, "script", tool, prompt, demo["id"])
        check = campaign.check_script(script, facts)
        text = f"{script['title']} - {script['caption']}"
        return jsonify({
            "script": script, "facts": facts, "check": check, "blocked": not check["ok"],
            "platforms": campaign.recommend_platforms(demo),
            "share": campaign.share_links(request.host_url.rstrip("/") + "/campaign", text),
            "tool": tool, "simulated": settings.simulate,
        })

    @app.post("/api/campaign/video")
    def api_campaign_video():
        """Submit one video job per scene.  The copy is re-checked here: the browser is not trusted."""
        demo = _demo_from_request()
        if not settings.simulate and not settings.openrouter_key:
            return _fail(key_hint, 503)
        try:
            script = campaign.parse_script(json.dumps((request.get_json(silent=True) or {}).get("script")))
        except (ValueError, TypeError) as exc:
            return _fail(f"Script rejected: {exc}", 400)
        check = campaign.check_script(script, _facts_for(demo))
        if not check["ok"]:
            return jsonify({"error": "The copy breaks the message guide, so no video was made.",
                            "check": check}), 422
        if settings.simulate:
            jobs = campaign.simulate_jobs(script["scenes"], demo)
            for n, job in enumerate(jobs, 1):
                campaign.log_generation(settings.campaign_dir, "video-scene", campaign.SIM_TOOL,
                                        job["prompt"], demo["id"], {"job_id": job["job_id"], "scene": n})
            return jsonify({"jobs": [j["job_id"] for j in jobs], "simulated": True})
        try:
            jobs = campaign.submit_video_jobs(settings.openrouter_key, settings.video_model, script["scenes"], demo)
        except campaign.OpenRouterError as exc:
            for job in getattr(exc, "jobs", []):
                campaign.log_generation(settings.campaign_dir, "video-scene", settings.video_model,
                                        job["prompt"], demo["id"], {"job_id": job["job_id"]})
            return _fail(str(exc), 502)
        for n, job in enumerate(jobs, 1):
            campaign.log_generation(settings.campaign_dir, "video-scene", settings.video_model,
                                    job["prompt"], demo["id"], {"job_id": job["job_id"], "scene": n})
        return jsonify({"jobs": [j["job_id"] for j in jobs]})

    @app.get("/api/campaign/job/<job_id>")
    def api_campaign_job(job_id: str):
        """Status of one scene's video job."""
        if campaign.is_sim_job(job_id):
            return jsonify(campaign.simulate_poll(job_id))
        if not job_id_ok.match(job_id) or not settings.openrouter_key:
            return _fail("Unknown job or no API key.", 404)
        try:
            return jsonify(campaign.poll_job(settings.openrouter_key, job_id))
        except campaign.OpenRouterError as exc:
            return _fail(str(exc), 502)

    @app.get("/api/campaign/video/<job_id>")
    def api_campaign_video_file(job_id: str):
        """Stream a finished scene's MP4 (the API key stays on the server)."""
        if campaign.is_sim_job(job_id):
            return _fail("Simulated clips have no video file.", 404)
        if not job_id_ok.match(job_id) or not settings.openrouter_key:
            return _fail("Unknown job or no API key.", 404)
        try:
            upstream = campaign.fetch_video(settings.openrouter_key, job_id)
        except campaign.OpenRouterError as exc:
            return _fail(str(exc), 502)
        return Response(stream_with_context(upstream.iter_content(65536)), mimetype="video/mp4")

    @app.post("/api/campaign/stitch")
    def api_campaign_stitch():
        """Join the finished scenes into one MP4 (needs ``ffmpeg`` on the server's PATH)."""
        ids = (request.get_json(silent=True) or {}).get("jobs")
        if isinstance(ids, list) and any(isinstance(i, str) and campaign.is_sim_job(i) for i in ids):
            return _fail("These are simulated clips, so there is nothing to join.", 400)
        if (not settings.openrouter_key or not isinstance(ids, list) or not 1 <= len(ids) <= 8
                or not all(isinstance(i, str) and job_id_ok.match(i) for i in ids)):
            return _fail("Send up to 8 valid job ids (and set the API key).", 400)
        folder = settings.campaign_dir / "videos"
        folder.mkdir(parents=True, exist_ok=True)
        files = []
        try:
            for i in ids:
                path = folder / f"{i}.mp4"
                if not path.exists():
                    with campaign.fetch_video(settings.openrouter_key, i) as upstream:
                        path.write_bytes(b"".join(upstream.iter_content(65536)))
                files.append(path)
        except campaign.OpenRouterError as exc:
            return _fail(str(exc), 502)
        name = "campaign_" + hashlib.sha1(",".join(ids).encode()).hexdigest()[:10] + ".mp4"
        if not campaign.stitch(files, folder / name):
            return _fail("Could not join the scenes (is ffmpeg installed?). Download them one by one instead.", 501)
        return jsonify({"url": f"/campaign/files/{name}"})

    @app.get("/campaign/files/<name>")
    def campaign_file(name: str):
        """Serve a stitched video (name pattern is fixed, so no path tricks)."""
        if not re.fullmatch(r"campaign_[0-9a-f]{10}\.mp4", name):
            abort(404)
        return send_from_directory(settings.campaign_dir / "videos", name)

    return app
