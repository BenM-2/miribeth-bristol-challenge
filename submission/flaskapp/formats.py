"""Display formatters: how a raw number is shown to a human.

A *format* is a function ``float -> str`` registered under a short name.
Metrics refer to formats **by name** (``Metric(format="gbp_k")``), so adding or
changing how a number looks never touches the metric definitions or the
front end: the server sends pre-formatted strings and the browser only shows
them.

To add a format, write a function and decorate it with :func:`register_format`::

    @register_format("gbp_m")
    def _gbp_millions(value: float) -> str:
        return f"£{value / 1_000_000:.2f}m"
"""

from __future__ import annotations

from typing import Callable

from .errors import ConfigError

Formatter = Callable[[float], str]

#: Registry of all known formats, keyed by name.
FORMATS: dict[str, Formatter] = {}


def register_format(name: str) -> Callable[[Formatter], Formatter]:
    """Register a formatter under ``name`` (decorator).

    :param name: Short identifier used in ``Metric(format=...)``.
    :raises ConfigError: If ``name`` is already registered.
    """

    def decorator(func: Formatter) -> Formatter:
        if name in FORMATS:
            raise ConfigError(f"Format {name!r} is registered twice.")
        FORMATS[name] = func
        return func

    return decorator


def get_format(name: str) -> Formatter:
    """Look up a formatter by name.

    :param name: A name previously passed to :func:`register_format`.
    :returns: The formatter function.
    :raises ConfigError: If the name is unknown (the message lists valid names).
    """
    try:
        return FORMATS[name]
    except KeyError:
        raise ConfigError(
            f"Unknown format {name!r}. Available formats: {sorted(FORMATS)}"
        ) from None


@register_format("int")
def _integer(value: float) -> str:
    """``1234.4`` -> ``1,234``"""
    return f"{value:,.0f}"


@register_format("dec1")
def _one_decimal(value: float) -> str:
    """``3.456`` -> ``3.5``"""
    return f"{value:.1f}"


@register_format("pct1")
def _percent_one_decimal(value: float) -> str:
    """``6.87`` -> ``6.9%`` (the value is already a percentage, not a fraction)."""
    return f"{value:.1f}%"


@register_format("km2")
def _kilometres(value: float) -> str:
    """``1.3`` -> ``1.30 km``"""
    return f"{value:.2f} km"


@register_format("gbp")
def _pounds(value: float) -> str:
    """``265000`` -> ``£265,000``"""
    return f"£{value:,.0f}"


@register_format("gbp_k")
def _pounds_thousands(value: float) -> str:
    """``265000`` -> ``£265k``"""
    return f"£{value / 1000:,.0f}k"


@register_format("yrs1")
def _years(value: float) -> str:
    """``4.2`` -> ``4.2 yrs``"""
    return f"{value:.1f} yrs"
