Modelling notes and known weak spots
====================================

Be ready to explain these in Q&A.

Target cohort (age + salary)
----------------------------

The *target cohort* is the group Miribeth most wants to reach first: **renters aged 25-39 earning
£30k-£60k, excluding students** (the brief says 25-40; census bands stop at 39).  The headline number
is ``target_cohort_hh``, households per LSOA::

   est_non_student_renter_hh  x  cohort_age_pct / 100  x  share_in_salary_band

* **Age.**  ``age_25_39_pct`` = Census 2021 TS007A bands 25-29 + 30-34 + 35-39.
  ``renter_age_25_39_pct`` (tenure by age, renters only) is preferred when a custom Nomis
  extract is supplied; ``cohort_age_pct`` is whichever is available.  A *resident* age share is
  applied to *households*: an approximation.
* **Salary is a proxy.**  Census 2021 has no LSOA income table.  ``expected_salary_gbp`` is the
  area's occupation mix (TS063) x ONS ASHE median pay by occupation group.  Within an area pay is
  assumed log-normal with spread 0.45 (``flaskapp/cohort.py``), which gives ``share_in_salary_band``.
  Both the pay table (``pipeline/reference/ashe_median_pay_by_soc.csv``, **approximate figures**) and the
  spread are assumptions, not measurements.  The band (30-60k) is a judgement: change ``--low/--high``
  and the ``salary`` metric's ``params`` together.
* **Current data is PLACEHOLDER.**  The build sandbox had no network, so the shipped CSV uses the
  stop-gap in changes.md: age = ``age_25_44_pct`` x 15/20, salary from ``prof_managers_pct``.  The
  ``cohort_data_source`` column and an on-page banner say so.  Salary then varies little between areas
  (about £29k-£40k), so the ``salary`` metric barely separates them until real occupation data is loaded.
* **Not yet verified against real data:** the Nomis column-name matching in ``pipeline/build_cohort_data.py``
  was written from the table documentation and has not run against the real files.

Overlap fixes (Spearman rho, shipped data): price/yield about -0.95 and price/deposit time exactly 1 ->
yield and deposit time are view-only, price counts once; cohort/renters 0.99 and cohort/rented share 0.97 ->
renters and rented share are view-only, cohort counts once.  Age and salary feed the cohort estimate but vary
independently of the renter count, so they stay in the score (weights 8 and 6: a judgement to defend).

Where they want to live
-----------------------

Presets (``outreach.py``) set the sliders per segment: singles/sharers weight city centre and transport,
couples weight price and growth, families weight schools and green space.  They are **judgement, not
findings**: no open dataset says what a segment wants.  Tiers are capped by cohort size: an area with
fewer than 10 cohort households cannot be "Launch first".

Demographic search
------------------

``flaskapp/data/demographics.json`` defines target groups (salary range, age range, school closeness,
family flag, preset; all optional).  An area's group size is renters x age share x salary share x family
factor.  Age share assumes ages spread evenly across the census 25-44 band; the family factor is the
share of households with dependent children (or its complement).  Matches need at least 5 estimated
households and (if set) the nearest school within the stated distance.  Added demographics live in the
browser session only.

Campaign
--------

Copy is checked by heuristics (``campaign.check_script``): ownership wording, invented quotes or
testimonials, and any number not in the brief or the shown 2% calculation.  It blocks bad copy before video
is paid for but is **not an approval**: a person must read everything.  Video is made without audio.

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
