/**
 * campaign.js - the campaign page.  All generation happens on the server (the API key never
 * reaches the browser); this file only calls /api/campaign/* and shows the results.
 * Everything from the server is written with textContent, never innerHTML.
 */
"use strict";

const CONFIG = JSON.parse(document.getElementById("app-config").textContent);
const $ = (id) => document.getElementById(id);
const el = (tag, text, cls) => { const n = document.createElement(tag); if (text != null) n.textContent = text; if (cls) n.className = cls; return n; };
const state = { demos: [], script: null, jobs: [], simulated: false };

function currentTheme() {
  return document.documentElement.getAttribute("data-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
}
function applyTheme(theme, persist) {
  document.documentElement.setAttribute("data-theme", theme);
  if (persist) { try { localStorage.setItem("theme", theme); } catch (e) { /* blocked */ } }
  $("theme-toggle").textContent = theme === "dark" ? "☀️" : "🌙";
}

function sessionDemos() {
  try { return JSON.parse(sessionStorage.getItem("miribeth.demographics") || "[]"); } catch (e) { return []; }
}

const current = () => state.demos.find((d) => d.id === $("c-demo").value);

async function post(url, body) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  let data = {};
  try { data = await res.json(); } catch (e) { /* non-JSON error page */ }
  return { ok: res.ok, status: res.status, data };
}

function showCriteria() {
  const d = current();
  $("c-criteria").textContent = d ? (d.description || "") : "";
}

function renderScript(payload) {
  const { script, check, facts } = payload;
  $("c-title").textContent = script.title;
  $("c-caption").textContent = script.caption;
  $("c-tags").textContent = script.hashtags.map((t) => "#" + t).join(" ");
  $("c-scenes").replaceChildren(...script.scenes.map((s, i) => {
    const box = el("div", null, "scene");
    box.append(el("b", `Scene ${i + 1}`), el("span", "Voice-over (text only)", "tag"), el("div", s.voiceover),
      el("span", "On screen", "tag"), el("div", s.on_screen), el("span", "Visual prompt", "tag"), el("div", s.visual));
    box.id = `scene-${i}`;
    return box;
  }));
  const issues = check.issues.length
    ? check.issues.map((i) => el("div", `${i.severity.toUpperCase()}: ${i.rule} - "${i.text}"`, "issue " + i.severity))
    : [el("div", "No issues found by the automatic check. A person still needs to read it.", "issue")];
  $("c-check").replaceChildren(...issues);
  $("c-video").disabled = payload.blocked;
  $("c-facts").textContent = facts.example
    ? `The only figure the copy may add: ${facts.example.calculation}. Source: ${facts.source}.` +
      (facts.placeholder ? " (Area ranking uses placeholder age/salary estimates.)" : "")
    : "No matching areas for this group, so no local example figure is available.";
  $("c-script-card").hidden = false;

  $("c-platforms").replaceChildren(...payload.platforms.map((p) => {
    const row = el("p"); row.append(el("b", p.platform + ": "), p.reason + " ", el("span", `(${p.basis})`, "note")); return row;
  }));
  $("c-share").replaceChildren(...payload.share.map((s) => {
    const a = el("a", s.platform); a.href = s.href; a.target = "_blank"; a.rel = "noopener noreferrer"; return a;
  }));
  $("c-share-card").hidden = false;
}

async function writeScript() {
  const demo = current();
  if (!demo) return;
  $("c-status").textContent = "Writing the storyboard…";
  $("c-script").disabled = true;
  const { ok, data } = await post("/api/campaign/script", { demographic: demo });
  $("c-script").disabled = false;
  if (!ok) { $("c-status").textContent = data.error || "Something went wrong."; return; }
  state.script = data.script;
  state.simulated = !!data.simulated;
  $("c-status").textContent = data.blocked ? "Blocked: the copy breaks the message guide (see below). Write it again." : "Storyboard ready.";
  renderScript(data);
}

async function makeVideo() {
  const demo = current();
  $("c-video").disabled = true;
  $("c-status").textContent = state.simulated ? "Simulating four scenes (no video model is called)…" : "Submitting four scenes to the video model…";
  const { ok, data } = await post("/api/campaign/video", { demographic: demo, script: state.script });
  if (!ok) { $("c-status").textContent = data.error || "Video submission failed."; $("c-video").disabled = false; return; }
  state.jobs = data.jobs;
  $("c-status").textContent = "Generating. Videos usually take a few minutes; this page checks every 10 seconds.";
  poll();
}

async function poll() {
  let pending = 0;
  for (const [i, job] of state.jobs.entries()) {
    const box = $(`scene-${i}`);
    if (box.dataset.done) continue;
    let info;
    try { info = await (await fetch(`/api/campaign/job/${encodeURIComponent(job)}`)).json(); } catch (e) { info = { status: "unknown" }; }
    if (info.status === "completed" && info.simulated) {
      const clip = el("div", null, "simclip");
      clip.append(el("small", "Simulated clip"), el("strong", state.script.scenes[i].on_screen), el("small", "no video generated"));
      box.append(clip); box.dataset.done = "1";
    } else if (info.status === "completed") {
      const v = document.createElement("video"); v.controls = true; v.src = `/api/campaign/video/${encodeURIComponent(job)}`;
      box.append(v); box.dataset.done = "1";
    } else if (info.status === "failed" || info.status === "cancelled" || info.status === "expired") {
      box.append(el("div", `Scene failed: ${info.error || info.status}`, "issue error")); box.dataset.done = "1";
    } else pending += 1;
  }
  if (pending) return void setTimeout(poll, state.simulated ? 1500 : 10000);
  if (state.simulated) { $("c-status").textContent = "Simulation finished: placeholder clips only, no video was made."; return; }
  $("c-status").textContent = "Finished. Download each scene, or join them below.";
  $("c-join").hidden = false;
}

async function joinScenes() {
  $("c-status").textContent = "Joining scenes…";
  const { ok, data } = await post("/api/campaign/stitch", { jobs: state.jobs });
  if (!ok) { $("c-status").textContent = data.error || "Could not join."; return; }
  const v = document.createElement("video"); v.controls = true; v.src = data.url;
  const a = el("a", "Download the joined video"); a.href = data.url; a.download = "miribeth-campaign.mp4";
  $("c-status").textContent = "Joined.";
  $("c-script-card").append(v, a);
}

applyTheme(currentTheme(), false);
$("theme-toggle").addEventListener("click", () => applyTheme(currentTheme() === "dark" ? "light" : "dark", true));
state.demos = [...CONFIG.demographics, ...sessionDemos()];
$("c-demo").replaceChildren(...state.demos.map((d) => { const o = el("option", d.name); o.value = d.id; return o; }));
$("c-demo").addEventListener("change", showCriteria);
$("c-script").addEventListener("click", writeScript);
$("c-video").addEventListener("click", makeVideo);
$("c-join").addEventListener("click", joinScenes);
showCriteria();
