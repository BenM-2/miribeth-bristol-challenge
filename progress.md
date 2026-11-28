Quick update: I've read the Flask app's Python, templates and docs, and I'm now reading the front-end JS and remaining docs before I start implementing the changes.md tasks.

Data findings are in. Now writing the shared cohort maths module (used by the data pipeline, the model and the demographics search so they can't drift apart).

Pipeline runs end to end (placeholder mode, since the sandbox has no network). Now the `target_band` normaliser.

Collinearity confirmed: price↔yield −0.95, cohort↔renters 0.99, cohort↔rented share 0.97. Now updating `metrics.py` (new age/salary/cohort/centre/uwe metrics, overlap fixes, segment presets).

Now the JSON-based demographics (defaults file + validation/matching module).

Now cohort-aware outreach (`recommend()` uses tier + channel + angle + cohort size) and the dataset/row builder changes.

Now the Flask routes (demographics API, campaign API) and wiring into `create_app`.

Backend works. Now the front end: I'm checking the existing CSS so the new demographic popup, preset selector and campaign page match it.

Backend accepts only complete demographics today; the popup needs optional features ("select features of the json"). I'm making salary/age/family optional in the validator and matcher first.

Campaign module still assumes every field is present; patching it for optional features.

Now the JavaScript for demographics, presets, popup and the cohort/salary columns.

That `renderCheck` has a needlessly convoluted list expression I wrote; cleaning it up before moving on.

Now the test suite (unittest-based since pytest isn't installable offline; also pytest-compatible).

The implementation is right (20k is 10k below the band → 1/3); my expected value in the test was wrong. Fixing the test.

All 60 tests pass. I can't run a browser here, so I'm statically checking that every element id the JS references exists in the templates.

Static checks pass. Now a CLI wrapper of the copy checker so the whole repo's user-facing wording can be scanned (the pack's `scripts/check_message.py` isn't in the zip).

Mostly false positives (quoted strings in docs/JSON, and my own rules text on the campaign page, which I'll reword to the brief's exact wording).

