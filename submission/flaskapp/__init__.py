"""Bristol property heatmap: a configurable, weight-adjustable scoring map.

Start here:

* change the model  -> :mod:`flaskapp.metrics`
* change the maths  -> :mod:`flaskapp.scoring`
* change the look   -> ``templates/`` and ``static/``
"""

from .app import create_app

__all__ = ["create_app"]
