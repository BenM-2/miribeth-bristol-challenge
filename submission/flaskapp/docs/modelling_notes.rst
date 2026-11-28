Modelling notes and known weak spots
====================================

Be ready to explain these in Q&A.

Yield and price overlap
-----------------------

``est_monthly_rent_gbp`` varies little between areas (about £1,524 to £2,116)
because it is a Bristol-wide ONS figure apportioned by housing mix, whereas
prices run from about £185k to £900k.  So ``est_gross_yield_pct`` is almost the
inverse of ``median_price_gbp``: on the shipped data their Spearman rank
correlation is about **-0.94**.

Consequence: with both "Yield" (weight 8) and "Price" (weight 5) switched on,
cheapness is effectively counted twice.  Options, all one-line edits in
``metrics.py``:

* lower the weight of one of the two;
* set one to ``in_composite=False`` and keep it as a view-only layer;
* say so openly: the model deliberately favours cheap areas.

Starting weights
----------------

Starting weights follow the High / Medium / Low suggestions in
``PROJECT_CONTEXT.md`` (High = 8, Medium = 5, Low = 2).  They are a starting
point for discussion, not a finding: the sliders exist so the judges can
disagree.

Scaling choices
---------------

The default ``percentile_clip`` normaliser ignores the most extreme 5% at each
end.  This keeps the colour scale useful but means an area at the 99th
percentile scores the same as one at the 95th.  Switch a metric to ``minmax`` to
see the difference.

Filters
-------

The student-heavy filter is on by default (the brief says to exclude those
areas).  The thin-sales filter is off by default because the brief says to *flag*
the three low-sample areas rather than drop them.  Scores are calculated on the
whole dataset so toggling filters never changes a score.

Inherited limitations
---------------------

These come from the dataset, not this app (see ``PROJECT_CONTEXT.md`` section 8):
rents are Bristol-wide estimates, Census 2021 is a COVID-era snapshot, and
distances are straight-line.

Differences from the earlier version
------------------------------------

* The data source is ``Bristol_Focused_Data.csv`` (268 LSOAs) instead of
  ``ranked_houses.csv`` (individual properties).  To go back, point
  ``HEATMAP_DATA_CSV`` at that file and edit ``METRICS`` to its columns
  (``price``, ``nearest_school_km``, ``nearest_business_km``).
* The ``/api/points`` endpoint is gone; ``/api/rows`` replaces both old endpoints.
* Percentile clipping uses interpolated percentiles instead of the nearest sorted
  index; scores can differ in the third decimal place.
* The "Closeness score" precomputed in the CSV is no longer a special case: a
  column like that is just a metric with ``in_composite=False``.
