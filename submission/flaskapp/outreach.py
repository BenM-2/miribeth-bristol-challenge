"""Rule-based "recommended outreach" and "where they want to live" presets (Miribeth launch planning).

Three parts:

* a *tier* (when to reach the area, from its default combined score; see :func:`tier_for`
  and :func:`cap_for_cohort`);
* a *play* (channel + message angle, from the area's dominant renter segment, plus the
  size of the target cohort there);
* per-segment **weight presets** (:data:`PRESETS`): what each kind of renter says they
  want from an area, expressed as slider positions, so "where would singles want to
  live?" is one click in the Miribeth view.

The presets are **judgement, not findings**: nothing in the open data says what a
segment wants, so each preset states its reasoning and the judges can move the sliders.
Copy stays factual: no promises about prices, returns or approval.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .errors import ConfigError


@dataclass(frozen=True)
class Preset:
    """A named set of slider positions for one renter segment.

    :ivar key: Identifier used by the page and API.
    :ivar label: Button text.
    :ivar segment: The ``primary_segment_profile`` value this preset belongs to.
    :ivar why: One sentence of reasoning (shown on the page; it is an assumption).
    :ivar weights: ``{metric key: 0-10}``.  Metrics not listed keep their default weight.
    """

    key: str
    label: str
    segment: str
    why: str
    weights: Mapping[str, float]


#: Segment presets.  Columns behind each metric: ``centre`` = dist_city_centre_km,
#: ``commute`` = dist_temple_meads_km, ``uwe`` = dist_filton_uwe_km, ``green`` =
#: green_space_pct, ``growth`` = mix_adj_3yr_growth_pct, ``schools`` = Good/Outstanding schools in 1.5 km.
PRESETS: tuple[Preset, ...] = (
    Preset("singles", "Singles / sharers", "Young Singles & Sharers",
           "Assumed to want the city centre, rail and UWE, and to care little about schools.",
           {"centre": 9, "commute": 8, "uwe": 5, "schools": 0, "green": 1, "price": 5, "growth": 3}),
    Preset("couples", "Couples", "Young Working Couples",
           "Assumed to trade location for price and growth, with a rail link for the commute.",
           {"price": 8, "growth": 8, "commute": 5, "centre": 3, "uwe": 0, "schools": 2, "green": 3}),
    Preset("families", "Families", "Working Families",
           "Assumed to put schools and green space first and the city centre last.",
           {"schools": 9, "green": 7, "price": 5, "growth": 5, "centre": 0, "commute": 2, "uwe": 0}),
)


def preset_by_key(key: str) -> Preset:
    """Look a preset up by key.

    :raises ConfigError: If there is no such preset.
    """
    for p in PRESETS:
        if p.key == key:
            return p
    raise ConfigError(f"Unknown preset {key!r}. Available presets: {[p.key for p in PRESETS]}")


def validate_presets(metric_keys: set[str], weight_max: float) -> None:
    """Check every preset only names real metrics, with weights in range.

    :raises ConfigError: Listing every problem.
    """
    problems = []
    for p in PRESETS:
        for k, w in p.weights.items():
            if k not in metric_keys:
                problems.append(f"Preset {p.key!r} names unknown metric {k!r}")
            elif not 0 <= w <= weight_max:
                problems.append(f"Preset {p.key!r}: weight for {k!r} must be 0-{weight_max}")
    if problems:
        raise ConfigError("Presets do not match the model:\n  - " + "\n  - ".join(problems))


#: segment -> (channel, angle)
PLAYS: dict[str, tuple[str, str]] = {
    "Young Singles & Sharers": ("Social + sharer-house newsletters", "Start your deposit plan"),
    "Young Working Couples": ("Paid social + commuter-rail ads", "Build a deposit together"),
    "Working Families": ("Schools, nurseries, community groups", "Stay near good schools while a deposit grows"),
    "Owner/Social Majority": ("Local press / partner referrals", "Low priority: few private renters"),
    "Student-Heavy (Filter/Caution)": ("None (students excluded)", "Not the priced-out middle"),
}
DEFAULT_PLAY = ("Local digital ads", "Give every UK renter the opportunity to own their home")

#: Share of areas in each tier, best first (cumulative).
TIER_CUTS = ((0.25, "Launch first"), (0.60, "Second wave"), (1.01, "Monitor"))

#: Cohort households below which an area cannot be "Launch first" (there is nobody to reach).
MIN_COHORT_HH_FOR_LAUNCH = 10


def tier_for(percentile: float) -> str:
    """Tier name for an area whose score beats ``percentile`` of areas (0 = best)."""
    return next(name for cut, name in TIER_CUTS if percentile < cut)


def cap_for_cohort(tier: str, cohort_hh: float | None) -> str:
    """Cohort-aware cap: a thin cohort cannot be ``"Launch first"``.

    Missing cohort numbers leave the tier alone (no data is not evidence of no cohort).
    """
    if tier == "Launch first" and cohort_hh is not None and cohort_hh < MIN_COHORT_HH_FOR_LAUNCH:
        return "Second wave"
    return tier


def _cohort_note(cohort_hh: float | None, in_cohort_top: bool) -> str:
    if cohort_hh is None:
        return ""
    size = f"about {cohort_hh:,.0f} target-cohort households"
    return f" [{size}{', a core pocket' if in_cohort_top else ''}]"


def recommend(segment: str, tier: str, thin_sample: bool, cohort_hh: float | None = None,
              cohort_top: bool = False) -> str:
    """One-line recommendation, e.g. ``"Launch first: Social + ... - Start your deposit plan [...]"``.

    Reflects the cohort three ways: the tier (already capped by :func:`cap_for_cohort`),
    the channel/angle for the segment, and the estimated cohort size in the area.

    :param segment: ``primary_segment_profile`` of the area.
    :param tier: Output of :func:`tier_for` / :func:`cap_for_cohort`.
    :param thin_sample: Whether the area has fewer than 30 sales.
    :param cohort_hh: Estimated target-cohort households in the area (``None`` = unknown).
    :param cohort_top: ``True`` for the areas holding the most cohort households.
    """
    channel, angle = PLAYS.get(segment, DEFAULT_PLAY)
    if cohort_top and tier in ("Launch first", "Second wave") and segment != "Owner/Social Majority":
        channel = f"{channel} + door-to-door / local partner lettings agents"
    note = " (thin sales sample)" if thin_sample else ""
    return f"{tier}: {channel} - {angle}{_cohort_note(cohort_hh, cohort_top and tier != 'Excluded')}{note}"
