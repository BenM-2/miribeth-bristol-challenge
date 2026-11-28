"""Rule-based "recommended outreach" for each area (Miribeth's launch planning).

Two parts: a *tier* (when to reach the area, from its default combined score)
and a *play* (channel + message angle, from the area's dominant renter segment).
Copy stays factual: no promises about prices, returns or approval.
"""

from __future__ import annotations

#: segment -> (channel, angle)
PLAYS: dict[str, tuple[str, str]] = {
    "Young Singles & Sharers": ("Social + sharer-house newsletters", "Start your deposit plan"),
    "Young Working Couples": ("Paid social + commuter-rail ads", "Buy together, sooner"),
    "Working Families": ("Schools, nurseries, community groups", "Stay near good schools"),
    "Owner/Social Majority": ("Local press / partner referrals", "Low priority: few private renters"),
    "Student-Heavy (Filter/Caution)": ("None (students excluded)", "Not the priced-out middle"),
}
DEFAULT_PLAY = ("Local digital ads", "Give every UK renter the opportunity to own their home")

#: Share of areas in each tier, best first (cumulative).
TIER_CUTS = ((0.25, "Launch first"), (0.60, "Second wave"), (1.01, "Monitor"))


def tier_for(percentile: float) -> str:
    """Tier name for an area whose score beats ``percentile`` of areas (0 = best)."""
    return next(name for cut, name in TIER_CUTS if percentile < cut)


def recommend(segment: str, tier: str, thin_sample: bool) -> str:
    """One-line recommendation, e.g. ``"Launch first: Social + ... - Start your deposit plan"``."""
    channel, angle = PLAYS.get(segment, DEFAULT_PLAY)
    note = " (thin sales sample)" if thin_sample else ""
    return f"{tier}: {channel} - {angle}{note}"
