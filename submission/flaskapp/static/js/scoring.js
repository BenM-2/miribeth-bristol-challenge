/**
 * scoring.js - the only maths the browser does.
 *
 * The server has already turned every metric into a score between 0 and 1
 * (1 = best), so all that is left to do live, while a slider moves, is:
 *
 *   1. take a weighted average of an area's scores,
 *   2. hide areas that fail an enabled filter,
 *   3. sort and keep the top N.
 *
 * Nothing here knows about any particular metric, and nothing touches the DOM,
 * so the file can be loaded in the browser (as `window.Scoring`) or in Node
 * (`require`) - tests/test_scoring_parity.py uses the latter to prove it gives
 * the same answers as `flaskapp.scoring.weighted_mean` in Python.
 *
 * Row shape (from /api/rows):
 *   { id, label, lat, lng,
 *     scores:  { metricKey: 0..1 },
 *     display: { metricKey: "text" },
 *     passes:  { filterKey: boolean } }
 */
(function (root) {
  "use strict";

  /**
   * Weighted average of per-metric scores.  Mirrors `weighted_mean` in Python.
   *
   * @param {Object<string, number>} scores   metric key -> score (0..1)
   * @param {Object<string, number>} weights  metric key -> weight (>= 0)
   * @returns {number} combined score in 0..1; 0 if every weight is zero
   */
  function weightedMean(scores, weights) {
    let total = 0;
    let sum = 0;
    for (const key of Object.keys(weights)) {
      total += weights[key];
      sum += weights[key] * scores[key];
    }
    return total > 0 ? sum / total : 0;
  }

  /**
   * Score one area for the current view.
   *
   * @param {object} row      an area from /api/rows
   * @param {string} view     "combined" or a single metric key
   * @param {Object<string, number>} weights  weights used when view is "combined"
   * @returns {number} score in 0..1
   */
  function scoreRow(row, view, weights) {
    return view === "combined" ? weightedMean(row.scores, weights) : row.scores[view];
  }

  /**
   * Keep only areas that pass every enabled filter.
   *
   * @param {object[]} rows
   * @param {string[]} enabledFilters  keys of the filters currently ticked
   * @returns {object[]}
   */
  function applyFilters(rows, enabledFilters) {
    return rows.filter((row) => enabledFilters.every((key) => row.passes[key]));
  }

  /**
   * Score, filter and sort areas best-first.
   *
   * @param {object[]} rows
   * @param {{view: string, weights: Object<string, number>, enabledFilters: string[]}} controls
   * @returns {{row: object, score: number}[]} every visible area, best first
   */
  function rankAreas(rows, controls) {
    return applyFilters(rows, controls.enabledFilters)
      .map((row) => ({ row, score: scoreRow(row, controls.view, controls.weights) }))
      .sort((a, b) => b.score - a.score);
  }

  const api = { weightedMean, scoreRow, applyFilters, rankAreas };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api; // Node (tests)
  } else {
    root.Scoring = api; // browser
  }
})(this);
