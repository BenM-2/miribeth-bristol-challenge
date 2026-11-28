# Miribeth hackathon pack

Find where in Bristol Miribeth should launch first and which renters to reach first, then build an AI-generated launch campaign for them.

## Start here
1. Read [the challenge brief](CHALLENGE.md): what to build and how it is judged.
2. Read [the message guide](docs/message-guide.md) before you write any campaign copy.
3. Get your data: see [data sources](docs/data-sources.md) and [data/](data/).
4. Check [tools and access](docs/tools-and-access.md) for AI tools and model access.
5. Check [submission and judging](docs/submission-and-judging.md) before you finish.

Use any language or stack. Two teams take this challenge and work independently.

## Repo map
| Path | What it is |
| --- | --- |
| [CHALLENGE.md](CHALLENGE.md) | The full challenge brief |
| [docs/](docs/) | Message guide, data sources, tools and access, submission and judging, original PDF brief |
| [data/](data/) | Where raw data goes (git-ignored) and how to name it |
| [scripts/](scripts/) | Helpers: download data, check data is in place, check campaign copy |
| [tests/](tests/) | Reference checks for the copy checker |
| [submission/](submission/) | Optional place to put your final deliverables |
| [requirements.txt](requirements.txt) | Optional Python starter packages |

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python scripts/download_data.py      # fetches what can be automated, lists the manual downloads
python scripts/check_data.py         # shows which datasets are in data/raw/
```
Before you submit, you can run the copy checker over your campaign files:
```bash
python scripts/check_message.py submission/
```

## What you must submit
- [ ] Code repository with a README explaining how to re-run the pipeline
- [ ] Map and ranked shortlist of areas and segments
- [ ] Campaign assets for each target segment (plus video, if attempted)
- [ ] Pitch slides for the 3-minute demo

Deadline: **10:00 on day 2**. Demo at **10:15**: 3-minute pitch and 2 minutes of Q&A.

## Sample data and licences
Everything here is open data (mostly Open Government Licence v3.0). Note each dataset's licence in your own README. No personal data about individuals.

## Important!
The tool used to check the wording could wrongly flag the mission statement "Give every UK renter the opportunity to own their home". This line however is approved anc considered correct, and can be used by your team