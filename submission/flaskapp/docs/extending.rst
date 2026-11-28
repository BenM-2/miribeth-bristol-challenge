Changing the model
==================

Every recipe below is an edit to **one Python file**.  After editing, run::

   python -m unittest discover -s tests -t .

Add a metric
------------

Add one entry to ``METRICS`` in ``metrics.py``:

.. code-block:: python

   Metric(
       key="floor_area",                    # unique; lowercase letters, digits, _
       label="Median floor area",           # shown beside the radio button
       short="Floor area",                  # slider label and table heading
       column="median_floor_area_sqm",      # column in the CSV
       better="higher",                     # or "lower"
       weight=3,                            # starting slider position, 0-10
       format="dec1",                       # see formats.py
   )

The radio button, slider, table column and API field all appear automatically.
No HTML or JavaScript changes are needed.

.. tip::

   Use ``in_composite=False`` for a metric you want to *view* on the map but
   keep out of the combined score (it gets a radio button but no slider).

Remove or re-weight a metric
----------------------------

Delete its entry, or change ``weight=`` (the slider's starting position).
Weights only matter *relative to each other*: ``8, 4`` behaves the same as
``4, 2``.

Change how a metric is scaled
-----------------------------

Every metric names a *normaliser* that turns raw numbers into 0-1:

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Name
     - Behaviour
   * - ``percentile_clip`` (default)
     - Linear between the 5th and 95th percentile; extremes are clipped, so one
       £900k outlier cannot flatten everything else.  Tune with
       ``params={"lower": 10, "upper": 90}``.
   * - ``minmax``
     - Linear from smallest to largest.  Simple, but sensitive to outliers.
   * - ``rank``
     - Percentile rank.  Only the order matters, not the gaps.

.. code-block:: python

   Metric("price", ..., normaliser="rank")
   Metric("growth", ..., normaliser="percentile_clip", params={"lower": 10, "upper": 90})

Add a new normaliser
--------------------

In ``scoring.py``, write a function that takes a :class:`pandas.Series` and
returns a Series in the range 0-1, and register it:

.. code-block:: python

   @register_normaliser("log_minmax")
   def log_minmax(values: pd.Series) -> pd.Series:
       """Compress very skewed counts before scaling."""
       return minmax(np.log1p(values))

Use it with ``normaliser="log_minmax"``.  The test
``test_every_registered_normaliser_stays_in_unit_range`` automatically checks
your function on awkward input (negatives, NaN, huge values); you do not need
to write a new test.

.. note::

   Do **not** handle "lower is better" inside a normaliser.  Return the scale
   as if higher were better; the ``better=`` setting flips it.

Add or change a filter
----------------------

Add a ``RowFilter`` to ``FILTERS`` in ``metrics.py``.  The expression is a
pandas expression that is ``True`` for areas to **keep**:

.. code-block:: python

   RowFilter("renter_heavy", "Only areas that are 30%+ rented",
             "private_rented_pct >= 30", enabled=False)

It appears as a checkbox.  ``enabled`` sets whether it starts ticked.

Add a display format
--------------------

In ``formats.py``:

.. code-block:: python

   @register_format("sqm")
   def _square_metres(value: float) -> str:
       return f"{value:.0f} m²"

Change how areas are named
--------------------------

Edit ``LABEL_TEMPLATE`` in ``metrics.py``.  Any CSV column may be used:
``"{lsoa_name} ({bs_district}) - {ward_name}"``.

Use a different dataset
-----------------------

Point ``HEATMAP_DATA_CSV`` at it, then update ``METRICS``, ``FILTERS``,
``LABEL_TEMPLATE``, ``LAT_COLUMN`` and ``LON_COLUMN`` to match its columns.
The app will refuse to start and list every mismatch if you miss one.

What the safety net catches
---------------------------

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Mistake
     - Result
   * - Misspelt column name
     - Start-up error: ``column 'est_gros_yield_pct' is not in the CSV. Did you mean 'est_gross_yield_pct'?``
   * - Metric column holds text
     - Start-up error naming the column and its type
   * - Unknown normaliser or format
     - Error listing the valid names
   * - Misspelt normaliser parameter
     - Error as soon as ``metrics.py`` is imported
   * - Duplicate metric key
     - Error naming the duplicates
   * - Weight outside 0-10
     - Error (it would not fit the slider)
   * - Filter expression that does not parse, or is not true/false
     - Start-up error quoting the expression
   * - Constant column
     - Scored as 0.5 for everyone, with a warning; no divide-by-zero
   * - Missing values in a metric column
     - Neutral score (``missing_score``, default 0.5) and ``-`` in the table
   * - A new normaliser returning values outside 0-1
     - Caught by the automatic contract test
