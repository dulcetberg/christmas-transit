# Who Can Get to Work on Christmas?

On December 25, CTA, Pace and Metra run a Sunday schedule. This project measures what that does to the jobs people in the six Chicagoland counties (Cook, DuPage, Kane, Lake, McHenry and Will) can reach by transit, comparing Christmas Day (Friday, December 25, 2026) with an ordinary Friday a week earlier, with a focus on the health care and restaurant and hotel workers who still have to show up.

Write-up: https://bergstromgis.com/work/christmas-transit.html

| Finding | |
|---|---|
| Routes running, regular Friday / Sunday / Christmas: CTA | 132 / 95 / 96 |
| Pace | 134 / 50 / 36 |
| Metra | 11 / 8 / 8 |
| Pace routes running by 6am, Friday / Christmas | 98 / 15 |
| Change in jobs within 45 min by transit, 7am shift: all workers / health care workers | −28% / −32% |
| Same, 11pm shift | −8% / −9% |
| Health care jobs within reach, 7am shift: Chicago / suburbs | −28% / −67% |
| Same with up to 60 min | −23% / −67% |
| Health care workers living where Christmas-morning access falls by more than half | about 196,000 of 559,000 |
| Households with no car, jobs within reach at 7am: Chicago / suburbs | −21% / −64% |

## Data

- **Transit schedules:** CTA, Pace and Metra GTFS feeds, downloaded December 13, 2026. Their calendars include the Christmas holiday service.
- **Jobs and workers:** U.S. Census Bureau LEHD Origin-Destination Employment Statistics (LODES 8), Illinois, 2023: jobs by workplace (WAC) and workers by home (RAC), all jobs plus NAICS 62 (health care and social assistance) and 72 (accommodation and food services).
- **Households without a car:** American Community Survey 2020-2024 5-year estimates, `B25044`.
- **Block populations, places, block groups:** 2020 Census (TIGERweb) and 2024 cartographic boundary files.
- **Streets:** OpenStreetMap.

The downloads and travel-time tables aren't in this repo because of their size. The notebook expects the street extract, schedules and Census files at the paths set at the top (they come from earlier projects), and downloads the LODES files itself.

## How it works

1. `notebooks/01-christmas-transit.ipynb` counts service by day from the schedules, builds trip starts (each block group's population-weighted block) and job locations (each block group's job-weighted block), then routes with r5py by transit and walking: 2 days × 2 shifts (leaving 6:00-6:30am and 10:00-10:30pm) within 45 minutes, plus the 7am shift within 60 minutes. Travel time is the median over the half hour of departures. Access is the number of jobs within reach, averaged over the workers in that industry by where they live. Routing takes 45 minutes to an hour.
2. `make_figures.py` draws the dark figures for the write-up from the saved results.

`.tools/` holds the script that generates the notebook, and `site/` holds the scripts that build the page on bergstromgis.com.

## Caveats

Not every worker rides transit; these numbers describe the trip for those who do. Published schedules only: hospital shuttles and unscheduled holiday service aren't included. LODES places some jobs at an employer's central address. Commutes outside the six counties aren't counted.

Map and analysis by Brian Bergstrom.
