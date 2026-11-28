Architecture
============

Data flow
---------

.. code-block:: text

   Bristol_Focused_Data.csv
            |
            v   dataset.load_frame
      pandas DataFrame
            |
            v   dataset.validate_frame     <- stops start-up if metrics.py
            |                                 does not match the data
            v   dataset.build_rows
      scoring.score_column  (per metric: normalise, then orient)
            |
            v
      list of "rows"  ---- GET /api/rows ---->  browser
                                                  |
                                    scoring.js:  weighted mean of the 0-1 scores,
                                                 filter, sort, top N
                                                  |
                                      heat_overlay.js + table + pins

Where each concern lives
------------------------

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - File
     - Responsibility
   * - ``metrics.py``
     - **The model**: which metrics, directions, starting weights, display
       formats, and which filters.  Declarative only; no logic.
   * - ``scoring.py``
     - **The algorithms**: normalisers (how a raw number becomes 0-1), the
       direction flip, and the weighted mean.
   * - ``formats.py``
     - How numbers are displayed (``gbp_k`` -> ``£265k``).
   * - ``dataset.py``
     - Reading the CSV, checking it against the model, building the JSON.
   * - ``settings.py``
     - Paths, API key and tunables, gathered into one object.
   * - ``cohort.py``
     - Target-cohort maths shared by the pipeline, the model and the demographic search.
   * - ``demographics.py`` + ``data/demographics.json``
     - JSON-defined target groups, validation, and the area-level search.
   * - ``campaign.py``
     - Storyboard prompt, message-guide checker, OpenRouter text/video calls, platform advice, prompt log.
   * - ``app.py``
     - Routes (page, rows, demographics, campaign).  No maths.
   * - ``templates/``
     - Jinja2 page.  The sidebar is generated from the metric list.
   * - ``static/js/``
     - ``scoring.js`` (live maths), ``heat_overlay.js`` (colour layer),
       ``heatmap.js`` (wiring).  No metric names anywhere.

Design rules (why it is hard to break)
--------------------------------------

**One definition of the model.**
   Metric names, labels, weights and filters exist only in ``metrics.py``.  The
   server turns them into HTML controls and JSON; the browser discovers them at
   run time.  There is no second list in JavaScript to forget to update.

**Every score is 0 to 1, and 1 is always best.**
   Normalisers produce 0-1; the direction flip makes "cheaper is better" and
   "more renters is better" mean the same thing.  After that point nothing in
   the code needs to know whether a metric was inverted.

**Fail at start-up, not mid-demo.**
   Column names, filter expressions, label placeholders, normaliser names and
   normaliser parameters are all checked before the server accepts a request.
   Problems are collected and reported together, with "did you mean" hints.

**Scores never depend on the filters.**
   Scores are computed over the whole dataset once.  Ticking or unticking a
   filter only hides areas, so a slider move or a filter toggle can never
   silently rescale the colours.

**The DOM is the only copy of control state.**
   ``heatmap.js`` re-reads the sliders on every redraw rather than keeping its
   own copy of the weights.

**The two weighted means are tested against each other.**
   Python's :func:`~flaskapp.scoring.weighted_mean` and JavaScript's
   ``weightedMean`` are checked for agreement by running the real JS file under
   Node (``tests/test_scoring_parity.py``).
