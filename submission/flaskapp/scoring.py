"""The scoring algorithms.  **This is the file to edit to change the maths.**

A metric's score is produced in two small, separate steps:

1. **Normalise** - a *normaliser* turns a column of raw numbers into values in
   ``[0, 1]`` where ``1`` means "largest raw value".  Normalisers are plain
   functions kept in the :data:`NORMALISERS` registry.
2. **Orient** - if the metric is "lower is better" (e.g. price) the result is
   flipped (``1 - x``) so that, for every metric, **1 always means best**.

The weighted combination of those scores (:func:`weighted_mean`) is the only
other piece of maths.  It is deliberately tiny, because the browser repeats it
live while the user drags the sliders (see ``static/js/scoring.js``; a test
checks the two implementations agree).

Adding a normaliser
-------------------
Write a function whose first argument is a :class:`pandas.Series` and which
returns a Series of the same index with values in ``[0, 1]``, then register it::

    @register_normaliser("log_minmax")
    def log_minmax(values: pd.Series) -> pd.Series:
        return minmax(np.log1p(values))

Any extra keyword arguments become tunable ``params`` on a metric:
``Metric(..., normaliser="percentile_clip", params={"lower": 10, "upper": 90})``.
"""

from __future__ import annotations

import inspect
import logging
from typing import Callable, Mapping

import numpy as np
import pandas as pd

from .errors import ConfigError

log = logging.getLogger(__name__)

Normaliser = Callable[..., pd.Series]

#: Registry of all known normalisers, keyed by name.
NORMALISERS: dict[str, Normaliser] = {}

#: Allowed values for ``Metric.better``.
DIRECTIONS = ("higher", "lower")


def register_normaliser(name: str) -> Callable[[Normaliser], Normaliser]:
    """Register a normaliser under ``name`` (decorator).

    :param name: Identifier used in ``Metric(normaliser=...)``.
    :raises ConfigError: If ``name`` is already registered.
    """

    def decorator(func: Normaliser) -> Normaliser:
        if name in NORMALISERS:
            raise ConfigError(f"Normaliser {name!r} is registered twice.")
        NORMALISERS[name] = func
        return func

    return decorator


def check_normaliser_args(name: str, params: Mapping[str, float]) -> None:
    """Verify that ``name`` exists and accepts exactly the keyword ``params``.

    Called when a :class:`~flaskapp.metrics.Metric` is created, so a typo such
    as ``params={"lowr": 5}`` fails at import time with a clear message rather
    than as a ``TypeError`` deep inside a request.

    :param name: Normaliser name.
    :param params: Keyword arguments that will be passed to the normaliser.
    :raises ConfigError: If the name is unknown or the arguments do not fit.
    """
    if name not in NORMALISERS:
        raise ConfigError(
            f"Unknown normaliser {name!r}. Available normalisers: {sorted(NORMALISERS)}"
        )
    try:
        inspect.signature(NORMALISERS[name]).bind(pd.Series(dtype=float), **params)
    except TypeError as exc:
        raise ConfigError(f"Bad params {dict(params)} for normaliser {name!r}: {exc}") from None
    # Run it once on a tiny sample so value errors (e.g. low >= high) surface at start-up too.
    NORMALISERS[name](pd.Series([1.0, 2.0, 3.0]), **params)


# --------------------------------------------------------------------------
# Normalisers.  Each returns values in [0, 1], where 1 == largest raw value.
# --------------------------------------------------------------------------
def _scale(values: pd.Series, low: float, high: float) -> pd.Series:
    """Linearly map ``[low, high]`` to ``[0, 1]``, clipping outside values.

    If ``high == low`` (a constant column) every value gets ``0.5`` instead of
    dividing by zero, so a flat metric neither helps nor hurts any area.
    """
    if not np.isfinite(low) or not np.isfinite(high) or high == low:
        log.warning("Constant or empty column: scoring every row as 0.5")
        return pd.Series(0.5, index=values.index)
    return ((values - low) / (high - low)).clip(0.0, 1.0)


@register_normaliser("minmax")
def minmax(values: pd.Series) -> pd.Series:
    """Linear scale from the column minimum to its maximum.

    Simple, but one extreme outlier squashes everyone else towards 0 or 1.
    """
    return _scale(values, values.min(), values.max())


@register_normaliser("percentile_clip")
def percentile_clip(values: pd.Series, lower: float = 5, upper: float = 95) -> pd.Series:
    """Linear scale between two percentiles; values beyond them are clipped.

    This is the default.  It stops a handful of extreme areas (a £900k outlier,
    say) from flattening the colour scale for everything else.

    :param values: Raw column.
    :param lower: Percentile (0-100) that maps to 0.
    :param upper: Percentile (0-100) that maps to 1.
    """
    if not 0 <= lower < upper <= 100:
        raise ConfigError(f"percentile_clip needs 0 <= lower < upper <= 100, got {lower}, {upper}")
    return _scale(values, values.quantile(lower / 100), values.quantile(upper / 100))


@register_normaliser("rank")
def rank(values: pd.Series) -> pd.Series:
    """Percentile rank: the share of rows this row is at or above.

    Ignores *how far apart* values are, only their order.  Robust to outliers
    and skew, but a tiny difference between two rows can look like a big one.
    """
    return values.rank(pct=True, method="average")


@register_normaliser("target_band")
def target_band(values: pd.Series, low: float, high: float, falloff: float) -> pd.Series:
    """1.0 inside ``[low, high]``, falling linearly to 0 at ``falloff`` outside it.

    For targets that are a *range* rather than "more is better" - the salary band
    of Miribeth's target cohort, say.  With ``low=30000, high=60000, falloff=15000``:
    £45k -> 1.0, £30k -> 1.0, £22.5k -> 0.5, £15k or below -> 0.0, £67.5k -> 0.5.

    Use it with ``better="higher"`` (1 is already "best").  Unlike the other
    normalisers it does not depend on the rest of the column, so a score never
    changes when other areas change.

    :param values: Raw column.
    :param low: Bottom of the target band.
    :param high: Top of the target band.
    :param falloff: Distance outside the band at which the score reaches 0 (> 0).
    :raises ConfigError: If ``low >= high`` or ``falloff <= 0``.
    """
    if not low < high:
        raise ConfigError(f"target_band needs low < high, got {low}, {high}")
    if falloff <= 0:
        raise ConfigError(f"target_band needs falloff > 0, got {falloff}")
    distance = np.maximum(low - values, values - high).clip(lower=0.0)
    return (1.0 - distance / falloff).clip(0.0, 1.0)


# --------------------------------------------------------------------------
# Pipeline
# --------------------------------------------------------------------------
def score_column(
    values: pd.Series,
    *,
    normaliser: str,
    params: Mapping[str, float],
    better: str,
    missing_score: float,
) -> pd.Series:
    """Turn one raw column into scores in ``[0, 1]`` where 1 is best.

    :param values: Raw numeric column (may contain NaN).
    :param normaliser: Key into :data:`NORMALISERS`.
    :param params: Extra keyword arguments for the normaliser.
    :param better: ``"higher"`` or ``"lower"`` - which raw direction is good.
    :param missing_score: Score given to rows whose raw value is NaN.  ``0.5``
        is neutral: a missing value neither helps nor hurts.
    :returns: A Series aligned with ``values``, no NaN, all in ``[0, 1]``.
    :raises ConfigError: If ``better`` is not one of :data:`DIRECTIONS`.
    """
    if better not in DIRECTIONS:
        raise ConfigError(f"better must be one of {DIRECTIONS}, got {better!r}")
    scores = NORMALISERS[normaliser](values.astype(float), **params)
    if better == "lower":
        scores = 1.0 - scores
    return scores.fillna(missing_score).clip(0.0, 1.0)


def weighted_mean(scores: Mapping[str, float], weights: Mapping[str, float]) -> float:
    """Weighted average of per-metric scores.

    Mirrors ``weightedMean`` in ``static/js/scoring.js``.  Metrics absent from
    ``weights`` are ignored.  If every weight is zero the result is ``0.0``.

    :param scores: ``{metric_key: score in [0, 1]}`` for one area.
    :param weights: ``{metric_key: non-negative weight}``.
    :returns: Combined score in ``[0, 1]``.
    """
    total = sum(weights.values())
    if total <= 0:
        return 0.0
    return sum(w * scores[k] for k, w in weights.items()) / total
