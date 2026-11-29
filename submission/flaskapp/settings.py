"""Runtime settings: file locations, API key and a few tunables.

Everything is gathered into one frozen :class:`Settings` object that is passed
to :func:`flaskapp.app.create_app`.  Nothing else in the code base reads
environment variables or hard-codes paths, which keeps tests simple (they build
their own ``Settings``) and keeps "where does this value come from?" to a
single file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from . import metrics as model
from .errors import ConfigError
from .metrics import Metric, RowFilter

#: Name of the dataset file searched for when no path is given.
DEFAULT_CSV_NAME = "Bristol_Focused_Data.csv"


def find_csv(start: Path, name: str = DEFAULT_CSV_NAME) -> Path:
    """Search ``start`` and its parent folders for a CSV called ``name``.

    This works whether the app sits in ``submission/flaskapp/`` with the CSV in
    the project root, or next to the CSV in a flat checkout.

    :param start: Folder to begin searching from.
    :param name: File name to look for.
    :raises ConfigError: If the file is not found anywhere above ``start``.
    """
    for folder in (start, *start.parents):
        candidate = folder / name
        if candidate.is_file():
            return candidate
    raise ConfigError(
        f"Could not find {name!r} in {start} or any parent folder. "
        "Set HEATMAP_DATA_CSV to its full path."
    )


@dataclass(frozen=True)
class Settings:
    """All tunable runtime values.

    :ivar csv_path: Dataset to load.
    :ivar maps_key: Google Maps JavaScript API key, or ``None`` (the page then
        shows a notice instead of a map; the API still works).
    :ivar top_n: How many ranked areas are listed and numbered on the map.
    :ivar missing_score: Score for a missing raw value; ``0.5`` is neutral.
    :ivar metrics: The scored criteria (see :mod:`flaskapp.metrics`).
    :ivar filters: The toggleable area filters.
    :ivar label_template: How an area is named; may use any CSV column.
    :ivar lat_column: CSV column with latitude.
    :ivar lon_column: CSV column with longitude.
    :ivar map_center: Initial map centre as ``(lat, lng)``.
    :ivar map_zoom: Initial zoom before the map fits itself to the data.
    :ivar openrouter_key: OpenRouter API key, or ``None`` (the campaign page then explains how
        to set it; everything else works).  Read from the environment only, never sent to the browser.
    :ivar text_model: OpenRouter model id for the storyboard.  Model ids change: check openrouter.ai/models.
    :ivar video_model: OpenRouter video model id.  UNVERIFIED default - check openrouter.ai/models
        for a current video model and set ``OPENROUTER_VIDEO_MODEL``.
    :ivar simulate: Simulation mode: the campaign page writes a template storyboard and shows placeholder
        clips, with no API key and no network.  On when ``CAMPAIGN_SIMULATE`` is set or there is no key.
    :ivar campaign_dir: Where ``prompts.jsonl`` (tool + prompt for every asset) and videos are kept.
    """

    csv_path: Path
    maps_key: Optional[str] = None
    top_n: int = 10
    missing_score: float = 0.5
    metrics: tuple[Metric, ...] = model.METRICS
    filters: tuple[RowFilter, ...] = model.FILTERS
    label_template: str = model.LABEL_TEMPLATE
    lat_column: str = model.LAT_COLUMN
    lon_column: str = model.LON_COLUMN
    map_center: tuple[float, float] = (51.4545, -2.5879)
    map_zoom: int = 12
    openrouter_key: Optional[str] = None
    text_model: str = "openai/gpt-4o-mini"
    video_model: str = "google/veo-3.1"
    simulate: bool = True
    campaign_dir: Path = Path(__file__).resolve().parent.parent / "campaign_log"

    def __post_init__(self) -> None:
        if self.top_n < 1:
            raise ConfigError("top_n must be at least 1")
        if not 0.0 <= self.missing_score <= 1.0:
            raise ConfigError("missing_score must be between 0 and 1")
        model.validate_registry(self.metrics, self.filters)

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings from environment variables (and a ``.env`` file).

        =====================  ==========================================
        Variable               Meaning
        =====================  ==========================================
        ``HEATMAP_DATA_CSV``   Full path to the dataset (optional)
        ``GOOGLE_MAPS_API_KEY``  Maps JavaScript API key (optional)
        ``HEATMAP_TOP_N``      Number of ranked areas to list (default 10)
        ``OPENROUTER_API_KEY``   Enables the campaign page's AI generation
        ``OPENROUTER_TEXT_MODEL``   Storyboard model id (optional)
        ``OPENROUTER_VIDEO_MODEL``  Video model id (optional)
        ``CAMPAIGN_SIMULATE``   ``1`` forces simulation mode (it is also on whenever there is no key)
        =====================  ==========================================
        """
        try:  # python-dotenv is a convenience, not a requirement
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass

        explicit = os.environ.get("HEATMAP_DATA_CSV")
        csv_path = Path(explicit) if explicit else find_csv(Path(__file__).resolve().parent)
        try:
            top_n = int(os.environ.get("HEATMAP_TOP_N", "10"))
        except ValueError:
            raise ConfigError("HEATMAP_TOP_N must be a whole number") from None
        key = os.environ.get("OPENROUTER_API_KEY") or None
        simulate = os.environ.get("CAMPAIGN_SIMULATE", "").strip().lower() in {"1", "true", "yes", "on"} or not key
        return cls(
            csv_path=csv_path,
            simulate=simulate,
            maps_key=os.environ.get("GOOGLE_MAPS_API_KEY") or None,
            top_n=top_n,
            openrouter_key=key,
            text_model=os.environ.get("OPENROUTER_TEXT_MODEL") or cls.text_model,
            video_model=os.environ.get("OPENROUTER_VIDEO_MODEL") or cls.video_model,
        )
