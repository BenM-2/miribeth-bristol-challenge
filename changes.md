
# TODO: Miribeth cohort targeting (age + salary)

Repo: miribeth-bristol-challenge-main/submission/flaskapp
Goal: identify the renters most likely to rent a Miribeth property (age 25-39, salary band) and where they live and want to live.

About Miribeth 
Miribeth's mission is to give every UK renter the opportunity to own their home. Millions of UK renters 
pay rent for years and still can't raise enough for a deposit. 
Miribeth is a FinTech/PropTech start-up based at Future Space, UWE Bristol. It buys properties, lets 
them to tenants at market rent, and enables each tenant to build a portable Deposit Fund. Every full 
year of the tenancy, the fund grows by 2% (1/50th) of the home's value when the tenancy began. This 
equates to £6,000 every year on the average house in the UK priced at £300,000. The fund is allocated 
to the tenant when they leave and released when they buy a home of their own. Miribeth pays for the 
fund by refinancing its portfolio as values rise. 
Miribeth is currently ramping up to the Bristol pilot of 125 homes. Before buying, Miribeth has to 
answer two questions: which parts of Bristol to buy in first, and which renters to reach out to first. Your 
answers feed directly into that decision. 

WHEN UPDATING CSV IF DATA CAN BE FOUND IN data-sources.md WRITE A SCRIPT TO ACCESS THEM INSTEAD OF MOVING THE DATA

## 1. Data (update Bristol_Focused_Data.csv)
- [ ] Age: Census 2021 5-year bands, sum 25-29 + 30-34 + 35-39 -> `age_25_39_pct`. Prefer tenure-by-age (renters only) -> `renter_age_25_39_pct`.
- [ ] Salary proxy: Census TS063 occupation mix x ONS ASHE median pay by occupation -> `expected_salary_gbp` per LSOA.
      Alternative: ONS MSOA small-area income via an LSOA->MSOA lookup.
      Stopgap if neither is available: use `prof_managers_pct`.
- [ ] Derived: `share_in_salary_band`, then
      `target_cohort_hh = est_non_student_renter_hh * age_25_39_pct/100 * share_in_salary_band`.
- [ ] Keep data area-level only (no individuals).

## 2. Scoring (scoring.py)
- [ ] Add `target_band` normaliser (1.0 inside [low, high], linear falloff outside). Register with `@register_normaliser`.

## 3. Model (metrics.py)
- [ ] Replace the `age` metric (`age_25_44_pct`) with the 25-39 / renter-age column; raise weight to about 8.
- [ ] Add `salary` metric: `target_band`, params {low: 30000, high: 60000, falloff: 15000}, weight about 6. Tune the band.
- [ ] Add `cohort` metric on `target_cohort_hh` (higher is better, weight about 8).
- [ ] Fix double-counting: lower the weight of, or set `in_composite=False` on, one of yield/price (rho about -0.94). Do the same for any of age / young_singles_pct / salary proxy that overlap.
- [ ] Keep `no_students` filter on.

## 4. "Where they want to live" (outreach.py, dataset.py)
- [ ] Add per-segment weight presets: Singles/Sharers (city centre, transport), Couples (price, growth), Families (schools).
- [ ] Use existing columns: `dist_city_centre_km`, `dist_temple_meads_km`, `dist_filton_uwe_km`, green space, growth.
- [ ] Update `recommend()` so tier + channel + angle reflect the cohort.

## 5. Housekeeping
- [ ] Update validate_frame/tests so new columns and normaliser params pass.
- [ ] Check static/js/scoring.js still matches the Python weighted mean (normalisers run server-side only).
- [ ] Update FEATURES.md, docs/modelling_notes.rst (cohort definition, proxy caveats, salary band assumption) and the README run steps.
- [ ] Note licences (OGL v3) for any new datasets.

## 6. Demographic search for miribeth
- [ ] Add a section to create a "demographic" it should be json based and have a salary range, school closness req, age range, IS_family
- [ ] Search defaults can be found by selecting a given demographic
- [ ] demographics can be added to a session via a popup to select features of the json

## 7. AI campain generation
intro:
have a desrecte page that does a demographic video generated using a model from openrouter. 
- [ ] Based on a Specified demographic be able to generate a promotional video about ~30 seconds
- [ ] Add links to share onto different social medias and have it recommed what social media based on target demographic
Getting the message right: 
• Miribeth tenants rent their home; they do not own it. Never say or imply that tenants own, or 
are buying, the home they live in. 
• The Deposit Fund is what they take away: a deposit to buy a home of their own, later. 
• Use "tenant" for Miribeth's customers and "renter" for the wider market. 
• No invented testimonials, figures or customer quotes. If a number appears, it should come from 
Part 1 or from this brief. 
• Note which AI tools and prompts you used for each asset.

## Notes
- No network in the sandbox: if the data can't be downloaded, build the pipeline against placeholder columns and list the manual downloads.
- CHALLENGE.md and docs/ are missing from the zip: confirm the cohort definition against the brief.