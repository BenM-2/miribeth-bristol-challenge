"""AI campaign generation: a ~30 second promo video for one demographic.

Flow (each step is a small function so it can be tested without the network):

1. :func:`area_facts` - summarise the demographic's matching areas from the
   dataset (area-level numbers only) and compute the one figure the copy may use:
   the 2% Deposit Fund rule applied to the matching areas' median price, with the
   calculation and source shown (message guide rule 4).
2. :func:`build_script_prompt` / :func:`parse_script` - ask a text model on
   OpenRouter for a 4-scene storyboard (voice-over, on-screen text, a visual
   prompt) as JSON.
3. :func:`check_copy` - the message-guide checker.  Copy that implies tenants own
   their home, contains an invented quote, or has a number that does not trace
   to the brief or Part 1 is **blocked** before any video is paid for.
4. :func:`submit_video_jobs` / :func:`poll_job` - OpenRouter's asynchronous
   video API (``POST /api/v1/videos``, poll, ``GET /videos/{id}/content``).
   Current video models make 4-8 second clips, so ~30 seconds = four 8 s scenes,
   optionally joined by :func:`stitch` when ``ffmpeg`` is installed.
5. :func:`recommend_platforms` / :func:`share_links` - where to post it and
   one-click share links.
6. :func:`log_generation` - appends the tool and prompt used for every asset to
   ``campaign_log/prompts.jsonl`` (a rule of the brief).

Video is generated **without audio** on purpose: generated speech would be
unreviewed copy.  The voice-over is shown as text for a human to record or caption.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
import urllib.parse
from pathlib import Path
from typing import Any, Mapping, Optional

import pandas as pd
import requests

from .demographics import describe

OPENROUTER = "https://openrouter.ai/api/v1"

#: Facts from the brief that copy may use (message guide, "What Miribeth does").
BRIEF_FACTS = (
    "Miribeth buys properties and lets them to tenants at market rent.",
    "Each tenant builds a portable Deposit Fund.",
    "Every full year of the tenancy, the fund grows by 2% (1/50th) of the home's value when the tenancy began.",
    "That equates to £6,000 every year on the average UK house priced at £300,000.",
    "The fund is allocated to the tenant when they leave, and released when they buy a home of their own.",
    "Miribeth pays for the fund by refinancing its portfolio as values rise.",
    "Bristol pilot: 125 homes.",
)

#: Numbers that appear in the brief and so are always allowed (normalised, see _norm_number).
BRIEF_NUMBERS = {"2%", "1/50", "6000", "300000", "125", "50"}

#: The approved mission line (README "Important!"): never flagged.
MISSION_LINE = "give every uk renter the opportunity to own their home"

SCENES = 4
SCENE_SECONDS = 8   # 4 x 8 s = 32 s, "about 30 seconds"
VIDEO_PARAMS = {"resolution": "720p", "aspect_ratio": "9:16", "generate_audio": False}


# ----------------------------------------------------------------------------
# 1. Facts
# ----------------------------------------------------------------------------
def deposit_fund_example(price: float) -> dict[str, Any]:
    """The 2% rule applied to one price, with the calculation spelled out."""
    annual = round(price * 0.02)
    return {"price": round(price), "per_year": annual,
            "calculation": f"2% x £{price:,.0f} = £{annual:,.0f} for each full year of the tenancy"}


def area_facts(frame: pd.DataFrame, ids: list[int],
               households: Optional[Mapping[int, float]] = None) -> dict[str, Any]:
    """Area-level facts about the areas matching a demographic.

    :param frame: The scored dataset (index = area id).
    :param ids: Matching area ids.
    :param households: Optional ``{area id: estimated households in the demographic}``; when
        given, areas are ranked by it (otherwise by the general target-cohort estimate).
    :returns: Names of the top areas, counts and the 2% example with its source.
    """
    if not ids:
        return {"areas": 0, "top_areas": [], "median_price": None, "example": None,
                "cohort_households": 0, "source": "no matching areas"}
    sub = frame.loc[ids]
    weight = pd.Series({i: households[i] for i in ids}) if households else sub["target_cohort_hh"]
    top = sub.loc[weight.sort_values(ascending=False).head(5).index]
    price = float(sub["median_price_gbp"].median())
    return {
        "areas": len(sub),
        "top_areas": [f"{r.ward_name} ({r.bs_district})" for r in top.itertuples()],
        "median_price": round(price),
        "cohort_households": round(float(weight.sum())),
        "example": deposit_fund_example(price),
        "source": "HM Land Registry Price Paid Data 2021-2026, median of the matching LSOAs' median prices",
        "placeholder": bool(sub["cohort_data_source"].astype(str).str.startswith("placeholder").any()),
    }


# ----------------------------------------------------------------------------
# 2. Script prompt + parsing
# ----------------------------------------------------------------------------
SYSTEM_PROMPT = (
    "You write short launch-video storyboards for Miribeth, a UK start-up. "
    "Rules you must follow: (1) Miribeth tenants RENT their home; never say or imply they own it or are "
    "buying it. (2) The Deposit Fund is what tenants take away: a deposit to buy a home of their own, later. "
    "(3) Say 'tenant' for Miribeth's customers and 'renter' for the wider market. "
    "(4) No testimonials, no customer quotes, no invented statistics. The ONLY numbers you may use are those "
    "in the FACTS block. (5) No promises about prices, returns or mortgage approval. "
    "(6) Visual prompts must contain no readable text, no logos, no real or famous people, and no keys being handed over. "
    "Reply with JSON only, no markdown."
)


def build_script_prompt(demo: Mapping[str, Any], facts: Mapping[str, Any]) -> str:
    """User prompt for the storyboard.  Contains area-level data only."""
    lines = ["FACTS (the only facts and numbers you may use):", *[f"- {f}" for f in BRIEF_FACTS]]
    ex = facts.get("example")
    if ex:
        lines.append(f"- Bristol example: {ex['calculation']} (source: {facts['source']}).")
    if facts.get("top_areas"):
        lines.append(f"- Bristol areas that fit this audience best: {', '.join(facts['top_areas'])}.")
    lines += [
        "",
        f"AUDIENCE: {demo['name']}. {demo.get('description', '')}",
        "Audience criteria (for your understanding only; do NOT quote these numbers in the copy): "
        + "; ".join(describe(demo)) + ".",
        "",
        f"Write a {SCENES}-scene storyboard for a {SCENES * SCENE_SECONDS}-second vertical video. Return JSON: "
        '{"title": str, "caption": str (social caption, max 220 chars), "hashtags": [str], "scenes": '
        '[{"voiceover": str (max 25 words), "on_screen": str (max 8 words), "visual": str (what the camera sees, '
        "max 50 words, no text in shot)}]}. Scene 1 hooks the audience, scenes 2-3 explain the Deposit Fund in plain "
        "English, scene 4 invites them to find out more about renting with Miribeth.",
    ]
    return "\n".join(lines)


def parse_script(text: str) -> dict[str, Any]:
    """Parse and normalise the model's JSON reply.

    :raises ValueError: If it is not the expected shape.
    """
    match = re.search(r"\{.*\}", text, flags=re.S)
    if not match:
        raise ValueError("The model did not return JSON")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Model JSON could not be parsed: {exc}") from None
    scenes = data.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != SCENES:
        raise ValueError(f"Expected {SCENES} scenes")
    clean = []
    for i, s in enumerate(scenes, 1):
        if not isinstance(s, dict) or not all(isinstance(s.get(k), str) and s[k].strip()
                                              for k in ("voiceover", "on_screen", "visual")):
            raise ValueError(f"Scene {i} needs voiceover, on_screen and visual text")
        clean.append({k: s[k].strip() for k in ("voiceover", "on_screen", "visual")})
    tags = [str(t).lstrip("#").strip() for t in data.get("hashtags", []) if str(t).strip()][:6]
    return {"title": str(data.get("title", "Miribeth launch")).strip()[:80],
            "caption": str(data.get("caption", "")).strip()[:300], "hashtags": tags, "scenes": clean}


# ----------------------------------------------------------------------------
# 3. Message-guide checker
# ----------------------------------------------------------------------------
#: (severity, rule id, regex).  Matched case-insensitively against copy.
COPY_RULES: tuple[tuple[str, str, str], ...] = (
    ("error", "implies ownership",
     r"\bown (?:your|the|this|that|their|a) (?:home|house|flat|place|property|bristol)\b(?! of)"),
    ("error", "implies ownership", r"\b(?:own|owning) it\b"),
    ("error", "implies ownership", r"\byou(?:'re|’re| are) (?:buying|purchasing)\b"),
    ("error", "implies ownership",
     r"\b(?:buy|buying|purchase|purchasing) (?:your|this|the|their) (?:home|house|flat|place)\b"),
    ("error", "implies ownership", r"\brent[- ]to[- ](?:own|buy)\b"),
    ("error", "implies ownership", r"\b(?:you|tenants?) (?:will |'ll )?own (?:it|the home|your home)\b"),
    ("warn", "ownership wording", r"\bhome ?owners?\b"),
    ("warn", "ownership wording", r"\b(?:keys? to (?:your|this|the)|your (?:first|new|dream) home)\b"),
    ("warn", "ownership wording", r"\bproperty ladder\b"),
    ("warn", "use 'tenant' for Miribeth customers", r"\b(?:our|miribeth) (?:customers?|clients?)\b"),
    ("warn", "use 'tenant' for Miribeth customers", r"\b(?:our|miribeth) renters\b"),
    ("warn", "promise or guarantee", r"\b(?:guarantee[ds]?|risk[- ]free|promise[ds]?|get rich|returns?)\b"),
)

_QUOTE = re.compile(r"[\"“”]([^\"“”]{20,})[\"“”]")
_SAID = re.compile(r"\b(?:said|says|told us|testimonial|reviewed|rated us)\b|[★⭐]", re.I)
_NUMBER = re.compile(r"£?\d[\d,]*(?:\.\d+)?(?:\s?[kKmM]\b|%| ?/ ?\d+)?")


def _norm_number(raw: str) -> str:
    """``£6,000`` -> ``6000``; ``2 %`` -> ``2%``; ``£300k`` -> ``300000``; ``1/50`` -> ``1/50``."""
    s = raw.replace("£", "").replace(",", "").replace(" ", "")
    if s.endswith("%"):
        return s
    if "/" in s:
        return s
    mult = 1
    if s[-1:].lower() == "k":
        mult, s = 1000, s[:-1]
    elif s[-1:].lower() == "m":
        mult, s = 1_000_000, s[:-1]
    try:
        value = float(s) * mult
    except ValueError:
        return s
    return str(int(value)) if value == int(value) else str(value)


def allowed_numbers(facts: Mapping[str, Any]) -> set[str]:
    """Numbers copy may contain: the brief's, plus the shown calculation's."""
    out = set(BRIEF_NUMBERS)
    ex = facts.get("example") if facts else None
    if ex:
        out |= {_norm_number(f"{ex['price']}"), _norm_number(f"{ex['per_year']}")}
        # K-style roundings of the same figures are acceptable: £265k for 265000
        out.add(str(round(ex["price"] / 1000) * 1000))
    return out


def check_copy(texts: list[str], facts: Optional[Mapping[str, Any]] = None,
               check_numbers: bool = True) -> dict[str, Any]:
    """Run the message-guide heuristics over every piece of copy.

    This is an aid, not an approval: a human still has to read everything.

    :param texts: Voice-overs, on-screen text, caption, hashtags.
    :param facts: Output of :func:`area_facts`, for the allowed-number list.
    :param check_numbers: ``False`` for text that is not shown to viewers (visual prompts),
        where counts such as "two friends" are harmless; the ownership rules still apply.
    :returns: ``{"ok": no errors, "issues": [...], "numbers": [...]}``.
    """
    allowed = allowed_numbers(facts or {})
    issues: list[dict[str, str]] = []
    found: list[str] = []
    for raw in texts:
        text = raw.replace("’", "'")
        scrubbed = re.sub(re.escape(MISSION_LINE), " ", text, flags=re.I)
        for severity, rule, pattern in COPY_RULES:
            for m in re.finditer(pattern, scrubbed, flags=re.I):
                issues.append({"severity": severity, "rule": rule, "text": m.group(0)})
        for m in _QUOTE.finditer(scrubbed):
            issues.append({"severity": "error", "rule": "possible invented quote", "text": m.group(0)[:60]})
        for m in _SAID.finditer(scrubbed):
            issues.append({"severity": "error", "rule": "possible invented testimonial", "text": m.group(0)})
        for m in (_NUMBER.finditer(scrubbed) if check_numbers else ()):
            norm = _norm_number(m.group(0).strip())
            found.append(m.group(0).strip())
            if norm not in allowed:
                issues.append({"severity": "error", "rule": "number not traceable to the brief or Part 1",
                               "text": m.group(0).strip()})
    return {"ok": not any(i["severity"] == "error" for i in issues), "issues": issues, "numbers": found}


def check_script(script: Mapping[str, Any], facts: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    """Check a whole script: shown copy fully, visual prompts for ownership wording only.

    Visual prompts matter because the video model turns them into pictures: a scene
    of "keys being handed over" would imply ownership even if no word says so.
    """
    shown = check_copy(script_texts(script), facts)
    visuals = check_copy([s["visual"] for s in script.get("scenes", [])], facts, check_numbers=False)
    issues = shown["issues"] + [{**i, "rule": i["rule"] + " (visual prompt)"} for i in visuals["issues"]]
    for s in script.get("scenes", []):
        for m in _VISUAL_OWNERSHIP.finditer(s["visual"]):
            issues.append({"severity": "error", "rule": "implies ownership (visual prompt)", "text": m.group(0)})
    return {"ok": not any(i["severity"] == "error" for i in issues), "issues": issues, "numbers": shown["numbers"]}


_VISUAL_OWNERSHIP = re.compile(r"\b(?:keys? (?:being )?(?:handed|given|passed)|handing over (?:the )?keys?|"
                               r"sold sign|for sale sign|signing (?:a )?(?:mortgage|purchase)|front door .{0,20}keys?)\b", re.I)


def script_texts(script: Mapping[str, Any]) -> list[str]:
    """Every human-readable string in a script, for :func:`check_copy`."""
    texts = [script.get("title", ""), script.get("caption", ""), " ".join(script.get("hashtags", []))]
    for s in script.get("scenes", []):
        texts += [s["voiceover"], s["on_screen"]]
    return [t for t in texts if t]


# ----------------------------------------------------------------------------
# 4. OpenRouter
# ----------------------------------------------------------------------------
class OpenRouterError(RuntimeError):
    """An OpenRouter call failed; the message is safe to show the user."""


def _headers(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json",
            "X-Title": "Miribeth Bristol finder"}


def _raise_for(resp: requests.Response, what: str) -> None:
    if resp.ok:
        return
    try:
        detail = resp.json().get("error", {}).get("message") or resp.text[:200]
    except ValueError:
        detail = resp.text[:200]
    raise OpenRouterError(f"{what} failed (HTTP {resp.status_code}): {detail}")


def generate_script(key: str, model: str, demo: Mapping[str, Any], facts: Mapping[str, Any],
                    http: Any = requests) -> tuple[dict[str, Any], str]:
    """Ask OpenRouter's chat API for the storyboard.

    :returns: ``(script, prompt)`` - the prompt is returned so it can be logged.
    :raises OpenRouterError: On an API failure or an unusable reply.
    """
    prompt = build_script_prompt(demo, facts)
    try:
        resp = http.post(f"{OPENROUTER}/chat/completions", headers=_headers(key), timeout=90, json={
            "model": model, "temperature": 0.7, "max_tokens": 1200,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
        })
    except requests.RequestException as exc:
        raise OpenRouterError(f"Could not reach OpenRouter: {exc.__class__.__name__}") from None
    _raise_for(resp, "Script generation")
    try:
        content = resp.json()["choices"][0]["message"]["content"]
        return parse_script(content), prompt
    except (KeyError, IndexError, ValueError) as exc:
        raise OpenRouterError(f"Unusable script from the model: {exc}") from None


def scene_video_prompt(scene: Mapping[str, str], demo: Mapping[str, Any]) -> str:
    """The prompt sent to the video model for one scene (also what gets logged)."""
    return (f"{scene['visual']} Cinematic, warm natural light, realistic everyday Bristol, UK setting. "
            "No text, captions, logos or signage in the frame. No recognisable real people. "
            f"Mood suited to {demo['name'].lower()}.")


def submit_video_jobs(key: str, model: str, scenes: list[Mapping[str, str]], demo: Mapping[str, Any],
                      http: Any = requests) -> list[dict[str, str]]:
    """Submit one job per scene.  Returns ``[{"job_id", "prompt"}...]`` in scene order.

    :raises OpenRouterError: On the first failed submission (jobs already
        submitted are returned inside the exception's ``jobs`` attribute so the
        caller can still record them).
    """
    jobs: list[dict[str, str]] = []
    for scene in scenes:
        prompt = scene_video_prompt(scene, demo)
        try:
            resp = http.post(f"{OPENROUTER}/videos", headers=_headers(key), timeout=60, json={
                "model": model, "prompt": prompt, "duration": SCENE_SECONDS, **VIDEO_PARAMS})
        except requests.RequestException as exc:
            err = OpenRouterError(f"Could not reach OpenRouter: {exc.__class__.__name__}")
            err.jobs = jobs  # type: ignore[attr-defined]
            raise err from None
        try:
            _raise_for(resp, "Video submission")
            jobs.append({"job_id": resp.json()["id"], "prompt": prompt})
        except (OpenRouterError, KeyError, ValueError, TypeError) as exc:
            err = exc if isinstance(exc, OpenRouterError) else OpenRouterError("Video submission returned no job id")
            err.jobs = jobs  # type: ignore[attr-defined]
            raise err from None
    return jobs


def poll_job(key: str, job_id: str, http: Any = requests) -> dict[str, Any]:
    """Status of one video job: ``{"status", "progress", "error"}``."""
    try:
        resp = http.get(f"{OPENROUTER}/videos/{urllib.parse.quote(job_id, safe='')}",
                        headers=_headers(key), timeout=30)
    except requests.RequestException as exc:
        raise OpenRouterError(f"Could not reach OpenRouter: {exc.__class__.__name__}") from None
    _raise_for(resp, "Video status")
    try:
        body = resp.json()
    except ValueError:
        raise OpenRouterError("Video status returned unreadable data") from None
    return {"status": body.get("status", "unknown"), "progress": body.get("progress"), "error": body.get("error")}


def fetch_video(key: str, job_id: str, http: Any = requests) -> requests.Response:
    """Streaming response for a completed job's MP4 (the browser cannot send our key)."""
    try:
        resp = http.get(f"{OPENROUTER}/videos/{urllib.parse.quote(job_id, safe='')}/content",
                        headers={"Authorization": f"Bearer {key}"}, timeout=120, stream=True)
    except requests.RequestException as exc:
        raise OpenRouterError(f"Could not reach OpenRouter: {exc.__class__.__name__}") from None
    _raise_for(resp, "Video download")
    return resp


# ----------------------------------------------------------------------------
# 4b. Simulation mode (no API key, no network)
# ----------------------------------------------------------------------------
SIM_TOOL = "simulated (template, no AI call)"
SIM_SECONDS = 6   # how long a simulated clip "renders" for
_SIM_ID = re.compile(r"^sim-(\d{9,12})-(\d)$")


def is_sim_job(job_id: str) -> bool:
    """``True`` for a job id made by :func:`simulate_jobs`."""
    return bool(_SIM_ID.match(job_id))


def simulate_script(demo: Mapping[str, Any], facts: Mapping[str, Any]) -> tuple[dict[str, Any], str]:
    """A template storyboard that stands in for the text model.

    The wording only uses the brief's facts and the one 2% example, so it passes
    :func:`check_script` like real copy must.  Where the group is a family or young the hook changes.

    :returns: ``(script, prompt)`` - the prompt says it is simulated, so the log is honest.
    """
    if demo.get("is_family"):
        hook, visual1 = ("A good school nearby, and a stable place to rent.",
                         "A parent and child walk to a primary school gate on a bright Bristol morning, houses in soft focus behind them.")
        tags = ["BristolFamilies", "RentingInBristol", "DepositFund"]
    elif demo.get("age_max") is not None and demo["age_max"] <= 34:
        hook, visual1 = ("Renting in Bristol and wondering how you will ever save?",
                         "A young person cycles along the harbourside at golden hour, colourful houses on the hill behind.")
        tags = ["BristolRenters", "RentingInBristol", "DepositFund"]
    else:
        hook, visual1 = ("Renting in Bristol, and planning ahead together?",
                         "Two friends share coffee at a sunny kitchen table in a Bristol terrace, the street visible through the window.")
        tags = ["BristolRenters", "RentingInBristol", "DepositFund"]
    wards = [w.split(" (")[0] for w in facts.get("top_areas", [])[:2]]
    wards = [w for w in wards if not re.search(r"\d", w)]
    place = " and ".join(wards) if wards else "Bristol"
    ex = facts.get("example")
    fund = (f"Every full year of the tenancy, the fund grows by 2% of the home's value when the tenancy began. "
            if ex else "The fund grows every full year of the tenancy. ")
    script = {
        "title": "Rent now, build a deposit"[:80],
        "caption": f"Miribeth tenants build a portable Deposit Fund while they rent, in {place} and across Bristol. "
                   "Find out more about renting with Miribeth.",
        "hashtags": tags,
        "scenes": [
            {"voiceover": hook, "on_screen": "Rent now. Build a deposit.",
             "visual": visual1},
            {"voiceover": "Miribeth tenants rent their home at market rent, and each one builds a portable Deposit Fund.",
             "on_screen": "A Deposit Fund for every tenant",
             "visual": "A calm, sunlit living room in a Bristol flat; a tenant relaxes on the sofa with a laptop, plants on the windowsill."},
            {"voiceover": fund + "It is released when the tenant buys a home of their own, later.",
             "on_screen": "Grows with every full year",
             "visual": "Time-lapse of seasons changing outside a Bristol window, light moving across the room, a calendar page turning."},
            {"voiceover": "Find out more about renting with Miribeth in Bristol.",
             "on_screen": "Rent with Miribeth",
             "visual": "Wide shot of the Bristol skyline and Clifton Suspension Bridge at dusk, warm light, gentle camera drift."},
        ],
    }
    prompt = (f"[SIMULATION - no model was called] Template storyboard for audience: {demo['name']}. "
              f"Matching areas used for wording: {place}.")
    return script, prompt


def simulate_jobs(scenes: list[Mapping[str, str]], demo: Mapping[str, Any]) -> list[dict[str, str]]:
    """Fake video jobs (``sim-<unix time>-<scene>``) in the same shape as :func:`submit_video_jobs`."""
    now = int(time.time())
    return [{"job_id": f"sim-{now}-{n}", "prompt": "[SIMULATION - no video made] " + scene_video_prompt(s, demo)}
            for n, s in enumerate(scenes, 1)]


def simulate_poll(job_id: str) -> dict[str, Any]:
    """Status of a fake job: ``processing`` for :data:`SIM_SECONDS` after submission, then ``completed``."""
    m = _SIM_ID.match(job_id)
    age = time.time() - int(m.group(1)) if m else SIM_SECONDS
    done = age >= SIM_SECONDS
    return {"status": "completed" if done else "in_progress",
            "progress": 100 if done else int(100 * max(age, 0) / SIM_SECONDS), "error": None, "simulated": True}


def stitch(scene_files: list[Path], out: Path) -> bool:
    """Join scene clips into one MP4 with ffmpeg.  ``False`` if ffmpeg is unavailable/fails."""
    exe = shutil.which("ffmpeg")
    if not exe or not scene_files:
        return False
    listing = out.with_suffix(".txt")
    listing.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in scene_files), encoding="utf-8")
    try:
        done = subprocess.run([exe, "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                               "-c", "copy", str(out)], capture_output=True, timeout=300)
        return done.returncode == 0 and out.exists()
    except (subprocess.SubprocessError, OSError):
        return False
    finally:
        listing.unlink(missing_ok=True)


# ----------------------------------------------------------------------------
# 5. Platforms and share links
# ----------------------------------------------------------------------------
def recommend_platforms(demo: Mapping[str, Any]) -> list[dict[str, str]]:
    """Rule-based social platform suggestions for a demographic, best first.

    These are **judgement rules, not findings from open data**: the repo has no
    platform-usage data, and the output says so.  Rules: under-35s -> short-form
    video first; families -> community groups and messaging; higher salary bands
    -> add LinkedIn.
    """
    picks: list[tuple[str, str]] = []
    young = demo.get("age_max") is not None and demo["age_max"] <= 34
    if demo.get("is_family"):
        picks += [("Facebook", "Local parent and Bristol community groups reach families where they already talk about schools."),
                  ("WhatsApp", "Easy to forward to a partner; fits a joint decision about where to rent."),
                  ("Instagram", "Reels are a secondary route to parents under 40.")]
    elif young:
        picks += [("TikTok", "Short vertical video suits a 25-34 audience; this video is 9:16."),
                  ("Instagram", "Reels and Stories cover the same audience and allow a link to the landing page."),
                  ("Reddit", "Bristol and renting subreddits discuss deposits; read each community's self-promotion rules first.")]
    else:
        picks += [("Instagram", "Reels reach both partners in a couple."),
                  ("Facebook", "Wider reach across 30-39s and local groups."),
                  ("TikTok", "Secondary: vertical format already suits it.")]
    if (demo.get("salary_max") or 0) >= 50_000:
        picks.append(("LinkedIn", "Higher salary band: professionals follow work-life and finance topics here."))
    return [{"platform": p, "reason": r, "basis": "rule-based judgement, not open data"} for p, r in picks]


def share_links(url: str, text: str) -> list[dict[str, str]]:
    """One-click share links.  Instagram and TikTok have no web share URL: copy the caption instead."""
    u, t = urllib.parse.quote(url, safe=""), urllib.parse.quote(text, safe="")
    return [
        {"platform": "X", "href": f"https://twitter.com/intent/tweet?text={t}&url={u}"},
        {"platform": "Facebook", "href": f"https://www.facebook.com/sharer/sharer.php?u={u}"},
        {"platform": "LinkedIn", "href": f"https://www.linkedin.com/sharing/share-offsite/?url={u}"},
        {"platform": "WhatsApp", "href": f"https://wa.me/?text={t}%20{u}"},
        {"platform": "Reddit", "href": f"https://www.reddit.com/submit?url={u}&title={t}"},
        {"platform": "Telegram", "href": f"https://t.me/share/url?url={u}&text={t}"},
        {"platform": "Email", "href": f"mailto:?subject=Miribeth&body={t}%20{u}"},
    ]


# ----------------------------------------------------------------------------
# 6. Prompt log
# ----------------------------------------------------------------------------
def log_generation(directory: Path, kind: str, tool: str, prompt: str, demographic_id: str,
                   extra: Optional[Mapping[str, Any]] = None) -> None:
    """Append one record (tool + prompt) to ``prompts.jsonl``.  Area-level content only."""
    directory.mkdir(parents=True, exist_ok=True)
    record = {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "kind": kind, "tool": tool,
              "demographic": demographic_id, "prompt": prompt, **(extra or {})}
    with (directory / "prompts.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
