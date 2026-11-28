# Hackathon features (from Hackathon.md)

Run: `uv run python -m flaskapp` (or `flask --app flaskapp run`) from `submission/`. Set `GOOGLE_MAPS_API_KEY` for the map.
Use the **Renter / Miribeth** switch in the top bar.

| Brief item | Where | How |
| --- | --- | --- |
| Time to avg deposit (Miribeth) | `dataset.add_derived`, metric `deposit` | Years to save 10% of the median price at £600/month. Both inputs are sliders in the Miribeth view. Ranking is price-driven by construction. |
| School proximity (both) | metric `schools` + "Nearest school" column | Good/Outstanding schools within 1.5 km and distance to the nearest school. |
| Age range 25-40 (Miribeth) | metric `age` | The data only has the 25-44 census band, the closest available. |
| Price stability (Miribeth) | `dataset.add_derived`, metric `stability` | 0-100: small 3-year movement and a narrow p25-p75 spread score higher. |
| Transport proximity (both) | metric `commute` | Distance to Bristol Temple Meads (the only transport column in the data). |
| Recommended outreach (Miribeth) | `outreach.py` | Tier (Launch first / Second wave / Monitor / Excluded) plus channel and message angle by segment. Student-heavy areas are excluded; owner-majority areas are capped at Monitor. |
| Sort by price / rent (renters) | Buy/Rent tabs, sort box, column headers | Rent tab swaps the price column for estimated monthly rent. |
| Sort by area / postcode (renters) | sort box, column headers, district filter | |
| Proximity to a user-chosen place (renters) | search bar, "Use my location", map click | Haversine over the ~270 area rows in the browser (instant). Does not touch the full Price Paid data, which is slow. District/area names work offline; full postcodes use postcodes.io. |
| Design | `templates/`, `static/css/heatmap.css`, `static/img/` | Rightmove/Zoopla-style hero search with Buy/Rent tabs, University Living-style stat strip, Miribeth logo and palette. |

Notes: the CV screenshot in Hackathon.zip is unrelated and was not used. Without a Maps key the map is replaced by a notice; everything else works.
