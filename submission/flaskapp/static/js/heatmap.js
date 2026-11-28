/**
 * heatmap.js - wires the page together.
 *
 * Server JSON (<script id="app-config">) says which metrics/filters exist; the
 * controls are rendered by Jinja.  The DOM is the single source of control state.
 * New here: two audiences (renter / Miribeth), Buy/Rent mode, sorting, postcode
 * district filter, and proximity to a user-chosen place.  Proximity is computed
 * in the browser over the ~270 area rows (haversine), so it is instant - it never
 * queries the full house-level Land Registry data, which would be slow.
 */
"use strict";

const CONFIG = JSON.parse(document.getElementById("app-config").textContent);
const HAS_MAP = document.body.dataset.hasMap === "true";
const $ = (id) => document.getElementById(id);

const state = {
  rows: [], map: null, overlay: null, markers: [], pin: null,
  audience: "renter", mode: "buy",
  sort: { key: "score", desc: true },
  loc: null,                       // {lat, lng, label} chosen by the user
};

/* ---- Helpers ------------------------------------------------------------ */

function readControls() {
  const view = document.querySelector('input[name="view"]:checked').value;
  const weights = {};
  document.querySelectorAll("input[data-weight-for]").forEach((s) => { weights[s.dataset.weightFor] = Number(s.value); });
  const enabledFilters = [...document.querySelectorAll("input[data-filter]:checked")].map((b) => b.dataset.filter);
  return { view, weights, enabledFilters };
}

function viewLabel(view) {
  return view === "combined" ? "Combined score" : CONFIG.metrics.find((m) => m.key === view).label;
}

/** Great-circle distance in km. */
function haversine(aLat, aLng, bLat, bLng) {
  const rad = Math.PI / 180;
  const h = Math.sin(((bLat - aLat) * rad) / 2) ** 2 +
    Math.cos(aLat * rad) * Math.cos(bLat * rad) * Math.sin(((bLng - aLng) * rad) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

const gbp = (n) => (n == null ? "-" : "£" + Math.round(n).toLocaleString("en-GB"));
const depositYears = (row) => row.price * (Number($("dep-pct").value) / 100) / (Number($("dep-save").value) * 12);

function cell(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

/* ---- Columns (per audience).  get = display text, val = sort value -------- */

function columns() {
  const metric = (key, head) => ({ id: key, head, get: (a) => a.row.display[key], val: (a) => a.row.raw[key] });
  const score = { id: "score", head: "Score", val: (a) => a.score, get: (a) => String(Math.round(a.score * 100)), bar: true };
  const area = { id: "area", head: "Area", get: (a) => a.row.label, val: (a) => a.row.label };
  if (state.audience === "miribeth") {
    return [
      area,
      { id: "deposit", head: "Time to deposit", get: (a) => depositYears(a.row).toFixed(1) + " yrs", val: (a) => depositYears(a.row) },
      metric("schools", "Schools"), metric("age", "Age 25-44"), metric("stability", "Price stability"), metric("commute", "Transport"),
      { id: "outreach", head: "Recommended outreach", get: (a) => a.row.outreach, val: (a) => a.row.tier, tier: true },
      score,
    ];
  }
  const rent = state.mode === "rent";
  const cols = [
    area,
    { id: "postcode", head: "Postcode", get: (a) => a.row.postcode, val: (a) => a.row.postcode },
    rent ? { id: "rent", head: "Rent / month", get: (a) => gbp(a.row.rent), val: (a) => a.row.rent }
         : { id: "price", head: "House price", get: (a) => gbp(a.row.price), val: (a) => a.row.price },
    metric("schools", "Schools (1.5 km)"),
    { id: "nearest", head: "Nearest school", get: (a) => a.row.nearest_school_km.toFixed(2) + " km", val: (a) => a.row.nearest_school_km },
    metric("commute", "Transport"),
  ];
  if (state.loc) cols.push({ id: "dist", head: "From you", get: (a) => a.dist.toFixed(1) + " km", val: (a) => a.dist });
  cols.push(score);
  return cols;
}

/* ---- Rendering ---------------------------------------------------------- */

function render() {
  if (!state.rows.length) return;
  const c = readControls();
  const district = $("district").value;
  const maxKm = Number($("max-km").value);
  const limited = state.loc && maxKm < Number($("max-km").max);

  let list = Scoring.rankAreas(state.rows, c).map((a) => ({
    ...a, dist: state.loc ? haversine(state.loc.lat, state.loc.lng, a.row.lat, a.row.lng) : null,
  }));
  list = list.filter((a) => (!district || a.row.postcode === district) && (!limited || a.dist <= maxKm));

  const cols = columns();
  if (!cols.some((col) => col.id === state.sort.key)) state.sort = { key: "score", desc: true };
  const sortCol = cols.find((col) => col.id === state.sort.key);
  const dir = state.sort.desc ? -1 : 1;
  list.sort((a, b) => {
    const x = sortCol.val(a), y = sortCol.val(b);
    return dir * (typeof x === "string" ? x.localeCompare(y, "en", { numeric: true }) : (x ?? 0) - (y ?? 0));
  });

  syncSortControls(cols);
  const top = list.slice(0, CONFIG.topN * 3);
  if (state.map) renderMap(list, top);
  renderTable(top, cols, c.view);
  renderStats(list);
  $("status").textContent = `${list.length} of ${state.rows.length} areas shown`;
}

function renderStats(list) {
  const median = (xs) => { const s = xs.filter((v) => v != null).sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)] : null; };
  const items = [
    ["#e53e3e", "BS", `${list.length}`, "areas match your filters"],
    ["#ffe066", "£", gbp(median(list.map((a) => a.row.price))), "median house price"],
    ["#6bc0b0", "Rt", gbp(median(list.map((a) => a.row.rent))), "median est. rent / month"],
    ["#d1d3d4", "Yr", `${median(list.map((a) => depositYears(a.row)))?.toFixed(1) ?? "-"} yrs`, "median time to deposit"],
  ];
  $("stats").replaceChildren(...items.map(([bg, icon, big, small]) => {
    const box = document.createElement("div"); box.className = "stat";
    const i = cell("i", icon); i.style.background = bg;
    const t = document.createElement("div"); t.append(cell("b", big), cell("span", small));
    box.append(i, t); return box;
  }));
}

function renderMap(ranked, top) {
  state.overlay.setPoints(ranked.map((a) => ({ lat: a.row.lat, lng: a.row.lng, s: a.score })));
  state.markers.forEach((m) => m.setMap(null));
  state.markers = top.slice(0, CONFIG.topN).map((a, i) => new google.maps.Marker({
    map: state.map, position: { lat: a.row.lat, lng: a.row.lng }, label: String(i + 1), title: a.row.label,
  }));
}

function renderTable(top, cols, view) {
  const title = cell("h2", `Areas - ranked by ${viewLabel(view)}, sorted by ${cols.find((c) => c.id === state.sort.key).head}`, "results-title");
  const head = document.createElement("tr");
  head.appendChild(cell("th", "#"));
  cols.forEach((col) => {
    const th = cell("th", col.head);
    if (col.id === state.sort.key) th.className = "sorted" + (state.sort.desc ? "" : " asc");
    th.addEventListener("click", () => {
      state.sort = { key: col.id, desc: state.sort.key === col.id ? !state.sort.desc : col.id === "score" };
      render();
    });
    head.appendChild(th);
  });

  const body = document.createElement("tbody");
  top.forEach((a, i) => {
    const tr = document.createElement("tr");
    tr.className = "row";
    tr.appendChild(cell("td", String(i + 1)));
    cols.forEach((col) => {
      const td = cell("td", "");
      if (col.tier) {
        td.className = "wrap";
        td.append(cell("span", a.row.tier, "badge t-" + a.row.tier.split(" ")[0].toLowerCase()), " ", col.get(a).replace(/^[^:]+: /, ""));
      } else if (col.bar) {
        const bar = document.createElement("span"); bar.className = "bar"; bar.style.width = `${Math.round(a.score * 60)}px`;
        td.append(bar, col.get(a));
      } else td.textContent = col.get(a);
      tr.appendChild(td);
    });
    tr.addEventListener("click", () => {
      if (!state.map) return;
      state.map.panTo({ lat: a.row.lat, lng: a.row.lng }); state.map.setZoom(16);
    });
    body.appendChild(tr);
  });

  const table = document.createElement("table");
  const thead = document.createElement("thead"); thead.appendChild(head);
  table.append(thead, body);
  $("results").replaceChildren(title, table);
}

function syncSortControls(cols) {
  const select = $("sort-key");
  select.replaceChildren(...cols.map((col) => { const o = cell("option", col.head); o.value = col.id; return o; }));
  select.value = state.sort.key;
  $("sort-dir").textContent = state.sort.desc ? "High to low" : "Low to high";
}

/* ---- Location search ------------------------------------------------------ */

function setLoc(loc, message) {
  state.loc = loc;
  $("loc-status").textContent = message;
  const slider = $("max-km");
  slider.disabled = !loc;
  if (!loc) { slider.value = slider.max; updateKmLabel(); }
  if (state.map && loc) {
    state.map.panTo(loc); state.map.setZoom(13);
    if (state.pin) state.pin.setMap(null);
    state.pin = new google.maps.Marker({ map: state.map, position: loc, title: "Your search" });
  }
  if (loc && state.sort.key === "score") state.sort = { key: "dist", desc: false };
  render();
}

const centroid = (rows) => ({
  lat: rows.reduce((s, r) => s + r.lat, 0) / rows.length, lng: rows.reduce((s, r) => s + r.lng, 0) / rows.length,
});

/** District (BS3) and area names resolve offline; full postcodes use postcodes.io. */
async function search() {
  const q = $("q").value.trim();
  $("district").value = "";
  if (!q) return setLoc(null, "");
  const upper = q.toUpperCase().replace(/\s+/g, "");
  const inDistrict = state.rows.filter((r) => r.postcode === upper);
  if (inDistrict.length) { $("district").value = upper; return setLoc(centroid(inDistrict), `Showing ${upper}`); }
  const byName = state.rows.filter((r) => r.label.toLowerCase().includes(q.toLowerCase()));
  if (byName.length) return setLoc(centroid(byName), `Matched "${q}" (${byName.length} areas)`);
  try {
    const res = await fetch("https://api.postcodes.io/postcodes/" + encodeURIComponent(q));
    const body = await res.json();
    if (res.ok && body.result) return setLoc({ lat: body.result.latitude, lng: body.result.longitude }, `Distances from ${body.result.postcode}`);
  } catch (e) { /* offline: fall through */ }
  setLoc(state.loc, `Could not find "${q}". Try a district such as BS6, an area name, or a full postcode.`);
}

function locate() {
  if (!navigator.geolocation) return setLoc(state.loc, "Location is not available in this browser.");
  navigator.geolocation.getCurrentPosition(
    (p) => setLoc({ lat: p.coords.latitude, lng: p.coords.longitude }, "Distances from your location"),
    () => setLoc(state.loc, "Could not get your location."));
}

/* ---- Events + start-up ---------------------------------------------------- */

function updateKmLabel() {
  const s = $("max-km");
  $("max-km-out").textContent = Number(s.value) >= Number(s.max) ? "any distance" : `${s.value} km`;
}

function wireControls() {
  document.querySelectorAll('input[name="view"], input[data-filter], #district').forEach((i) => i.addEventListener("change", render));
  document.querySelectorAll("input[data-weight-for]").forEach((slider) => slider.addEventListener("input", () => {
    document.querySelector(`output[data-weight-value="${slider.dataset.weightFor}"]`).textContent = slider.value;
    if (readControls().view === "combined") render();
  }));
  $("max-km").addEventListener("input", () => { updateKmLabel(); render(); });
  $("sort-key").addEventListener("change", (e) => { state.sort = { key: e.target.value, desc: e.target.value === "score" }; render(); });
  $("sort-dir").addEventListener("click", () => { state.sort.desc = !state.sort.desc; render(); });
  $("go").addEventListener("click", search);
  $("q").addEventListener("keydown", (e) => { if (e.key === "Enter") search(); });
  $("locate").addEventListener("click", locate);

  document.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => {
    state.mode = b.dataset.mode;
    document.querySelectorAll("[data-mode]").forEach((x) => x.classList.toggle("on", x === b));
    state.sort = { key: "score", desc: true }; render();
  }));
  document.querySelectorAll("[data-audience]").forEach((b) => b.addEventListener("click", () => {
    state.audience = b.dataset.audience;
    document.querySelectorAll("[data-audience]").forEach((x) => x.classList.toggle("on", x === b));
    $("deposit-box").hidden = state.audience !== "miribeth";
    state.sort = { key: "score", desc: true }; render();
  }));
  for (const [id, out] of [["dep-pct", "dep-pct-out"], ["dep-save", "dep-save-out"]]) {
    $(id).addEventListener("input", () => { $(out).textContent = $(id).value; render(); });
  }
}

function start(map) {
  state.map = map;
  $("dep-pct").value = CONFIG.deposit.pct; $("dep-pct-out").textContent = CONFIG.deposit.pct;
  $("dep-save").value = CONFIG.deposit.monthlySaving; $("dep-save-out").textContent = CONFIG.deposit.monthlySaving;
  if (map) {
    state.overlay = createHeatOverlay();
    state.overlay.setMap(map);
    google.maps.event.addListener(map, "idle", () => state.overlay.draw());
    google.maps.event.addListener(map, "click", (e) =>
      setLoc({ lat: e.latLng.lat(), lng: e.latLng.lng() }, "Distances from the pin you dropped"));
  }
  wireControls();
  fetch("/api/rows")
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status))))
    .then((payload) => {
      state.rows = payload.rows;
      if (!state.rows.length) throw new Error("no rows");
      render();
      if (map) {
        const bounds = new google.maps.LatLngBounds();
        state.rows.forEach((r) => bounds.extend({ lat: r.lat, lng: r.lng }));
        map.fitBounds(bounds);
      }
    })
    .catch((e) => { $("status").textContent = `Could not load /api/rows (${e.message}). Check the Flask console.`; });
}

window.initMap = function initMap() {
  start(new google.maps.Map($("map"), { center: CONFIG.center, zoom: CONFIG.zoom, streetViewControl: false, mapTypeControl: false }));
};
if (!HAS_MAP) document.addEventListener("DOMContentLoaded", () => start(null));
