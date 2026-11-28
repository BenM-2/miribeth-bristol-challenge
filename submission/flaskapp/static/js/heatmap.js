/**
 * heatmap.js - wires the page together.
 *
 * It knows nothing about specific metrics.  What exists (metrics, filters,
 * default weights) comes from the server as JSON in <script id="app-config">,
 * and the controls themselves are rendered by the Jinja template.  The browser
 * only:
 *
 *   - reads the controls          (readControls)
 *   - ranks areas                 (Scoring.rankAreas, from scoring.js)
 *   - draws the map and the table (renderMap, renderTable)
 *
 * The DOM is the single source of truth for control state.  There is no
 * parallel JavaScript copy of the weights to fall out of sync: every redraw
 * re-reads the sliders.
 *
 * Page start-up
 * -------------
 *   with a Maps key:     Google loads, calls window.initMap -> start(map)
 *   without a Maps key:  DOMContentLoaded -> start(null)  (table only)
 */
"use strict";

const CONFIG = JSON.parse(document.getElementById("app-config").textContent);
const HAS_MAP = document.body.dataset.hasMap === "true";

/** Mutable page state.  Control values are deliberately NOT stored here. */
const state = {
  rows: [],       // areas from /api/rows
  map: null,      // google.maps.Map, or null when there is no key
  overlay: null,  // heat overlay (heat_overlay.js)
  markers: [],    // numbered pins for the current top N
};

const el = {
  status: document.getElementById("status"),
  results: document.getElementById("results"),
};

/* ---- Reading the controls ---------------------------------------------- */

/**
 * Read every control from the DOM.
 *
 * @returns {{view: string, weights: Object<string, number>, enabledFilters: string[]}}
 */
function readControls() {
  const view = document.querySelector('input[name="view"]:checked').value;

  const weights = {};
  document.querySelectorAll("input[data-weight-for]").forEach((slider) => {
    weights[slider.dataset.weightFor] = Number(slider.value);
  });

  const enabledFilters = [...document.querySelectorAll("input[data-filter]:checked")]
    .map((box) => box.dataset.filter);

  return { view, weights, enabledFilters };
}

/** Human-readable name of the current view, for the table heading. */
function viewLabel(view) {
  if (view === "combined") return "Combined score";
  return CONFIG.metrics.find((m) => m.key === view).label;
}

/* ---- Rendering ---------------------------------------------------------- */

/** Recompute everything that depends on the controls. */
function render() {
  if (!state.rows.length) return;
  const controls = readControls();
  const ranked = Scoring.rankAreas(state.rows, controls);
  const top = ranked.slice(0, CONFIG.topN);

  if (state.map) renderMap(ranked, top);
  renderTable(top, controls.view);
  el.status.textContent =
    `${ranked.length} of ${state.rows.length} areas shown`;
}

/**
 * Update the colour layer and the numbered pins.
 *
 * @param {{row: object, score: number}[]} ranked  every visible area
 * @param {{row: object, score: number}[]} top     the best CONFIG.topN
 */
function renderMap(ranked, top) {
  state.overlay.setPoints(ranked.map((a) => ({ lat: a.row.lat, lng: a.row.lng, s: a.score })));

  state.markers.forEach((marker) => marker.setMap(null));
  state.markers = top.map((a, i) => new google.maps.Marker({
    map: state.map,
    position: { lat: a.row.lat, lng: a.row.lng },
    label: String(i + 1),
    title: a.row.label,
  }));
}

/** Create `<tag class="cls">text</tag>`.  Uses textContent, so data is never parsed as HTML. */
function cell(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

/**
 * Draw the ranked table.
 *
 * @param {{row: object, score: number}[]} top
 * @param {string} view
 */
function renderTable(top, view) {
  const title = cell("h2", `Top areas - ranked by: ${viewLabel(view)}`, "results-title");

  const head = document.createElement("tr");
  ["#", "Area", ...CONFIG.metrics.map((m) => m.short), "Score"]
    .forEach((text) => head.appendChild(cell("th", text)));

  const body = document.createElement("tbody");
  top.forEach((area, i) => {
    const tr = document.createElement("tr");
    tr.className = "row";
    tr.appendChild(cell("td", String(i + 1)));
    tr.appendChild(cell("td", area.row.label));
    CONFIG.metrics.forEach((m) => tr.appendChild(cell("td", area.row.display[m.key])));

    const score = document.createElement("td");
    const bar = document.createElement("span");
    bar.className = "bar";
    bar.style.width = `${Math.round(area.score * 60)}px`;
    score.append(bar, String(Math.round(area.score * 100)));
    tr.appendChild(score);

    tr.addEventListener("click", () => {
      if (!state.map) return;
      state.map.panTo({ lat: area.row.lat, lng: area.row.lng });
      state.map.setZoom(16);
    });
    body.appendChild(tr);
  });

  const table = document.createElement("table");
  const thead = document.createElement("thead");
  thead.appendChild(head);
  table.append(thead, body);
  el.results.replaceChildren(title, table);
}

/* ---- Events ------------------------------------------------------------- */

/** Redraw on any control change, and keep each slider's number label current. */
function wireControls() {
  document.querySelectorAll('input[name="view"], input[data-filter]').forEach((input) =>
    input.addEventListener("change", render));

  document.querySelectorAll("input[data-weight-for]").forEach((slider) =>
    slider.addEventListener("input", () => {
      const label = document.querySelector(`output[data-weight-value="${slider.dataset.weightFor}"]`);
      label.textContent = slider.value;
      if (readControls().view === "combined") render();
    }));
}

/* ---- Start-up ----------------------------------------------------------- */

/**
 * Fetch the data and draw the page.
 *
 * @param {google.maps.Map|null} map  null when running without a Maps key
 */
function start(map) {
  state.map = map;
  if (map) {
    state.overlay = createHeatOverlay();
    state.overlay.setMap(map);
    google.maps.event.addListener(map, "idle", () => state.overlay.draw());
  }
  wireControls();

  fetch("/api/rows")
    .then((response) => (response.ok ? response.json() : Promise.reject(new Error("HTTP " + response.status))))
    .then((payload) => {
      state.rows = payload.rows;
      if (!state.rows.length) throw new Error("no rows");
      render();
      if (map) {
        const bounds = new google.maps.LatLngBounds();
        state.rows.forEach((row) => bounds.extend({ lat: row.lat, lng: row.lng }));
        map.fitBounds(bounds);
      }
    })
    .catch((error) => {
      el.status.textContent = `Could not load /api/rows (${error.message}). Check the Flask console.`;
    });
}

/** Google Maps calls this when its script has loaded (see index.html). */
window.initMap = function initMap() {
  start(new google.maps.Map(document.getElementById("map"), {
    center: CONFIG.center,
    zoom: CONFIG.zoom,
    streetViewControl: false,
    mapTypeControl: false,
  }));
};

if (!HAS_MAP) document.addEventListener("DOMContentLoaded", () => start(null));
