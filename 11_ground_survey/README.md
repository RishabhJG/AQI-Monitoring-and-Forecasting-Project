# 11 · On-ground household survey, Vasna–Bhayli

**Source:** the team's Google Form survey, run 8–9 Dec 2026: 372 household responses, collected by 54 student surveyors. The raw file is `my_datasets/air_pollution_survey_vasna_bhayli_2026-12.csv`.

**Run:** `python 11_ground_survey/analyse_survey.py`. Outputs:
- `outputs/survey_summary.json` (feeds the dashboard's "On ground survey" tab);
- `tables/responses_anonymised.csv`;
- the cross-tab CSVs in `tables/`.

**Privacy:** surveyor names and the free-text locality are dropped. Localities are grouped only by place names written in the answer. The groups are Bhayli 156, Vasna 64, Vasna–Bhayli 57, Sun Pharma Rd / Atladara 27, Vasant Vihar 11, Tandalja 6, Gotri / Sevasi 6. A further 45 answers name only a landmark.

## Findings
| Topic | Result |
|---|---|
| Air quality "a few years ago" vs "now" | Good/very good: **62 % → 14 %**. Bad/very bad: **3.5 % → 42 %**. 77 % rate it worse now. |
| Dust near home | Daily for **50 %**, often for 33 % |
| Dust re-settles after cleaning | Same day 40 %, within 2–3 days 39 % |
| Perceived sources (multi-select) | Vehicles 73 %, construction dust 68 %, road dust 56 %, firecrackers 27 %, garbage burning 21 %, industry 15 % |
| Worst time of day | Evening 36 %, afternoon 23 %, morning 15 % |
| Festivals | Diwali 84 %; Holi, Uttarayan and New Year about 20 % each |
| Traffic vs 2–3 years ago | More for **73 %** (32 % "much more") |
| Health (multi-select) | Coughing/sneezing 44 %, eye irritation 36 %, breathing difficulty 25 %; any respiratory symptom 57 % |
| Awareness | 63 % have never heard of PM2.5; 39 % have never heard of AQI; only 4 % check AQI regularly |
| Own protection | Windows closed 48 %, masks 38 %, **nothing 32 %**, air purifier 10 % |
| Most helpful action | Cover construction sites 34 %, plant trees 34 %, road cleaning/spraying 27 %, stop garbage burning 5 % |

## Associations (chi-square test)
| Association | Result | p |
|---|---|---|
| Daily dust vs distance to a construction site | 66 % within 100 m → 38 % with no site nearby | **0.006** |
| Same-day dust re-settling vs construction distance | 39–46 % within 500 m → 24 % with no site nearby | **0.0004** |
| Respiratory symptoms vs distance to a main road | 56–64 % within 500 m → 25–40 % farther away | **0.006** |
| Respiratory symptoms vs construction distance | 61–63 % within 500 m → 40 % with no site nearby | 0.050 (borderline) |
| "Air is bad now" vs construction distance | higher farther away (52 % at > 500 m vs 37 % within 100 m) | 0.023, an unexpected direction |
| "Air is bad now" vs greenery | 57 % with no greenery vs 40 % with some | 0.10 (not significant) |

The "far" groups are small: 12 households have no main road nearby and 45 have no construction nearby. Read those percentages with care.

## How it agrees with the measured data
- **Construction dust:** residents name it as the #2 source, and dust is strongly tied to distance from sites. This matches the measurements: a PM10/PM2.5 ratio of about 2.1 (coarse dust), and Bhayli as Vadodara's #1 GujRERA hotspot (phase 9).
- **Vehicles:** the #1 perceived source, and 73 % see more traffic. CPCB data agrees: CO leads the AQI on 55 % of days, and vehicle registrations are rising (phases 9 and 10).
- **Evening peak:** the most-reported time matches the 8–10 pm PM10 and NO₂ peak at CPCB Bapunagar.
- **Diwali:** the most-named festival. CPCB measured ground PM2.5 about 95 % above normal at Diwali 2026 (phase 3).
- **Perception vs measurement:** residents perceive a large decline. The satellite and model records show no clear pollution trend since 2022, only a weak aerosol rise of about 1.6 %/yr since 2017 (phase 10). The perceived worsening is likely driven by local, nearby dust and traffic that the city-scale data can't resolve. It is not proof that city-wide levels rose sharply.
