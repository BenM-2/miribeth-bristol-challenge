"""Exception types used across the heatmap app.

Everything that can go wrong because of *configuration* (a typo in a column
name, an unknown normaliser, a filter expression that does not parse) raises
:class:`ConfigError`.  It is raised at start-up, never in the middle of a
request, so a broken edit fails loudly the moment the app boots (or the test
suite runs) instead of silently producing a wrong map.
"""


class ConfigError(ValueError):
    """The metric/filter/settings configuration is invalid.

    The message always names the offending item and says how to fix it.
    """
