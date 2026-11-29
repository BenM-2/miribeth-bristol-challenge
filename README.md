# Miribeth Challenge Group 302

Find where in Bristol Miribeth should launch first and which renters to reach first, then build an AI-generated launch campaign for them.

## Repo map
| Path | What it is |
|------|------------|
| submission/ | Final outputs, campaign logs and generated prompts |
| submission/campaign_log/ | Stored campaign generation runs and prompt history |
| submission/flaskapp/ | Flask web application for exploring cohorts, campaigns and outreach targeting |
| submission/flaskapp/data/ | Processed datasets used by the web app |
| submission/flaskapp/docs/ | Project documentation and supporting assets |
| submission/flaskapp/static/ | CSS, JavaScript and other static web assets |
| submission/flaskapp/templates/ | Jinja2 HTML templates for the user interface |
| submission/flaskapp/app.py | Flask application entry point |
| submission/flaskapp/cohort.py | Cohort creation and audience segmentation logic |
| submission/flaskapp/campaign.py | Campaign construction and message generation |
| submission/flaskapp/dataset.py | Dataset loading and preparation utilities |
| submission/flaskapp/demographics.py | Demographic analysis and enrichment functions |
| submission/flaskapp/metrics.py | Campaign scoring and performance metrics |
| submission/flaskapp/outreach.py | Outreach channel and delivery recommendations |
| submission/flaskapp/scoring.py | Audience ranking and prioritisation engine |
| submission/flaskapp/settings.py | Application configuration |
| submission/flaskapp/Bristol_Focused_Data.csv | Main Bristol-focused working dataset |
| pipeline/ | Data engineering and cohort-building pipeline |
| pipeline/build_cohort_data.py | Generates campaign-ready audience cohorts |
| pipeline/reference/ | Reference datasets and supporting files |
| tests/ | Validation and regression tests |
| FEATURES.md | Overview of platform features and capabilities |
| fetch_businesses.py | Business discovery and enrichment utility |
| rank_houses.py | Housing opportunity ranking workflow |
| rank_houses2.py | Alternative housing ranking implementation |
| .env | Local environment variables (not committed) GOOGLE_MAPS_API_KEY,OPENROUTER_API_KEY,CAMPAIGN_SIMULATE=1|
| pyproject.toml | Python project configuration and dependencies |
| README.md | Project overview, setup and usage guide |
| setup_windows.ps1 | Windows development environment setup |
| setup_ubuntu.sh | Ubuntu/Linux setup script |
| setup_darwin.sh | macOS setup script |
| uv.lock | Locked dependency versions for reproducible builds |
## Quick start
# Setup 
## Windows 
Run all commands from the project root.

1. Run setup script:
    ``` powershell
    powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1
    ```

2. if `uv` is not installed it will promt you with:
    ``` powershell
    uv is not installed. Run: winget install --id=astral-sh.uv -e                                                                         
    ```
    Run the command shown, Restart your terminal then run `powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1` again. 
> [!NOTE] 
> If you are using vs code close and open the whole window to ensure the terminal has fully restarted.

3. Once the script finishes, activate the virtual environment:
    ``` powershell
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    .\.venv\Scripts\Activate.ps1
    ```
    You will need to run this command in each new terminal session. Run `deactivate` to leave the environment 

## Mac

Run all commands from the project root

1. Run setup script:
    ``` bash
        chmod -x setup_darwin.sh
        ./setup_darwin.sh
    ```

2. If UV is not installed then run:
    ``` bash
        brew install pipx && pipx install uv
    ```

3. To activate the venv, run: 
    ``` bash
        source .venv/bin/activate
    ```

    You will need to run this command in each new terminal session. Run `deactivate` to leave the environment 

## Linux (Debian/Ubuntu-based)

Run all commands from the project root.

1. Run setup script:
    ``` bash
    chmod -x setup_ubuntu.sh
    ./setup_ubuntu
    ```

2. If `uv` is not installed it will promt you with:
    ``` bash
    uv is not installed. Run: sudo apt install pipx && pipx install uv
    ```
    Run the command shown, then run `./setup_ubuntu` again. If `uv` isn't found afterwards run `pipx ensurepath` and restart your terminal

3. Once the script finsishes, activate the virtual environment:
    ``` bash 
    source .venv/bin/activate
    ```
    You will need to run this command in each new terminal session. Run `deactivate` to leave the environment 

# Running the webApp
> [!IMPORTANT]
> Run this command from under submission/
``` bash
uv run flask --app flaskapp.app run
```

Before you submit, you can run the copy checker over your campaign files:
```bash
python scripts/check_message.py submission/
```

## What you must submit
- [x] Code repository with a README explaining how to re-run the pipeline
- [x] Map and ranked shortlist of areas and segments
- [x] Campaign assets for each target segment (plus video, if attempted)
- [x] Pitch slides for the 3-minute demo

Deadline: **10:00 on day 2**. Demo at **10:15**: 3-minute pitch and 2 minutes of Q&A.

## Sample data and licences

| Source | What it gives you | Geography | Where | Licence |
| --- | --- | --- | --- | --- |
| HM Land Registry Price Paid Data | Sale prices by property, type and date | Postcode | https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads | OGL v3.0 |
| EPC register | Property type, size, energy rating, tenure | Postcode / address | https://epc.opendatacommunities.org/ (free registration) | OGL v3.0, with restrictions on some address fields |
| ONS Census 2021 bulk tables | Tenure (TS054), age (TS007A), household composition (TS003), occupation (TS063) | LSOA | https://www.nomisweb.co.uk/sources/census_2021_bulk | OGL v3.0 |
| ONS private rental statistics | Rent levels by bedroom count | Local authority / rental market area | Search "Private rental market summary statistics in England" on ons.gov.uk | OGL v3.0 |
| ONS Open Geography Portal | LSOA / MSOA / ward boundaries; postcode lookup (ONSPD or NSPL) | LSOA, ward, postcode | https://geoportal.statistics.gov.uk/ | OGL v3.0 |
| Bristol Open Data | Transport, amenities, council datasets | Varies | https://opendata.bristol.gov.uk/ | Check each dataset |
| Ofsted monthly management information: school inspections outcomes (as at 31 Oct 2026) | 154 Bristol schools (102 primary, 24 secondary, 12 nursery, 11 special, 5 alternative provision) with postcodes and latest OEIF quality of education and overall effectiveness grades (1 = Outstanding, 2 = Good, 3 = Requires Improvement, 4 = Inadequate) | School postcode (matched to coordinates via ONSPD, aggregated to LSOA) |[GOV.UK](https://www.gov.uk/government/statistical-data-sets/monthly-management-information-ofsteds-school-inspections-outcomes)| OGL v3.0 |
