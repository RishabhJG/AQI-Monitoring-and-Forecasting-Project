# KHJ230: AI-Based Air Pollution Monitoring, Prediction & Environmental Remedy
## Part 1: AQI forecasting model for Bhayli, Vadodara

This is an end-to-end machine-learning pipeline that forecasts the daily **Indian AQI (CPCB NAQI)** and **PM2.5** for **Bhayli, Vadodara (22.2905° N, 73.1270° E)** for the **next 15 days**. The forecast is **calibrated to CPCB ground measurements**, and the pipeline also gathers source evidence for the Environmental Remedy Recommendation Module. It uses only official, reproducible data sources.

## Pipeline and folder map
```
Khoj 230 - AQI Monitoring and Predicting/
├── README.md                    <- you are here (overview, results, limitations)
├── Project_Implementational_Guide.md  <- complete, detailed record of the whole implementation (start here)
├── run_pipeline.py              <- runs every phase in order
├── requirements.txt
├── common/                      <- shared code used by all phases
│   ├── config.py                   coordinates, radii, dates, split, paths
│   ├── aqi.py                      CPCB NAQI breakpoints, sub-index, category
│   ├── features.py                 leak-free feature engineering (training + live)
│   ├── ground.py                   CPCB ground data: units, daily averages, AQI
│   ├── metrics.py                  regression + category metrics
│   └── http.py                     download helper with retries
├── my_datasets/                 <- team-provided data pack (read-only)
├── data/raw/ , data/processed/  <- downloaded and cleaned data
├── 01_data_collection/        CAMS, ERA5, IMD gridded, ISRO Bhuvan fires, calendar, CPCB ground (OpenAQ + data.gov.in live)
├── 02_preprocessing/          hourly → daily, CPCB AQI computation, quality report
├── 03_eda/                    20 figures + tables: CAMS, ERA5, IMD, ISRO Bhuvan, CPCB ground
├── 04_feature_engineering/    90 leak-free features, direct multi-horizon set-up
├── 05_modeling/               Stage 1: 6 models compared, LightGBM selected, 30 trained models
├── 06_forecast/               live 15-day forecast (stage 1 + stage 2), outputs/
├── 07_ground_truth_validation/ CPCB data checks, CAMS vs ground comparison
├── 08_calibrated_forecast/    Stage 2: MOS calibration to the CPCB ground AQI
├── 09_drivers_and_hotspots/   driver feature tests + source evidence for the remedy module
├── 10_trend_outlook/          2027–28 monthly trend outlook (pollution, drivers, weather; backtested)
├── 11_ground_survey/          household survey, Vasna–Bhayli, 372 homes (Dec 2026)
├── 12_remedies/               remedies and precautions (remedies.json, used by the dashboard and the assistant)
├── frontend_dashboard_ui/     dashboard + AI assistant (OpenRouter free models, live-data tools)
└── _superseded/               NASA POWER / NASA FIRMS files replaced by IMD / ISRO Bhuvan (not used)
```
Each phase folder has its own **README.md**. Read them in order (01 → 05, 07 → 09, then 06) as the chapters of the report.

## How to run
```bash
pip install -r requirements.txt
python run_pipeline.py                                   # full rebuild (~1 h; the first Bhuvan download takes ~1.5 h more)
python 06_forecast/forecast_next_15_days.py --refresh    # daily forecast only
```

## The system in one picture
```
CAMS pollutants 2022-26 ┐
ERA5 weather 2022-26    ├─► Stage 1: LightGBM × 15 horizons ─► CAMS-scale AQI / PM2.5 ┐
16-day weather forecast ┘   (phase 5)                                                 ├─► Stage 2: MOS (phase 8) ─► 15-day ground-scale
CPCB Bapunagar ground data (live: data.gov.in; archive: OpenAQ) ───────────────────────┘                                  AQI + PM2.5 + interval
```

## Summary of decisions
| Step | Decision |
|---|---|
| **Ground truth** | CPCB **Bapunagar** CAAQMS, the station behind CPCB's official Vadodara bulletin, 9.8 km from Bhayli. Our recomputed AQI matches the official bulletin with **r = 0.94 and MAE 6.8**. |
| **Stage-1 target** | Daily CPCB NAQI computed from CAMS hourly pollutants (2022-08 → 2026-12). This is the only long, gap-free series. |
| **Stage-1 model** | LightGBM, one model per horizon (1–15 days), 90 features. Selected against Persistence, Climatology, Ridge, Random Forest and XGBoost. |
| **Stage-2 calibration** | Compact Ridge MOS: stage-1 forecast + latest ground AQI + its 7-day mean. Uses the **CPCB live feed (data.gov.in)** when available (latency 0 d), otherwise the OpenAQ archive (latency 4 d). Selected for robustness under leave-one-month-out **and** strict forward-in-time testing. |
| **Data sources** | Indian sources wherever they exist and don't cost accuracy: **CPCB** (ground AQI, live feed), **IMD** (weather cross-check), **ISRO Bhuvan** (fires), **GujRERA / Vahan / VMC** (drivers). ECMWF weather (ERA5 + forecasts) and CAMS are kept because India has no open equivalent with forecasts and history. The swap from NASA to IMD/Bhuvan left the deployed models **identical**. |
| **Validation** | Stage 1: train to Jun 2025, validate Jul–Dec 2025, **test on 2026**. Stage 2: month-blocked CV on 10 months of 2026 ground data, plus a re-test with **real archived weather forecasts**. |
| **Features tried and dropped** | Fires, boundary-layer height, construction activity (RERA), vehicle registrations and NDVI. None improved the forecast by more than 2 %. |

## Headline results
### What the delivered forecast achieves (ground AQI, CPCB scale)
| | Uncalibrated (CAMS scale) | **Calibrated (delivered)** |
|---|---|---|
| MAE vs CPCB ground AQI (real weather forecasts, h = 1–7) | 41–43 | **17.1–18.3** (live feed), 17.9–18.8 (archive only) |
| Bias | +28 AQI | ≈ 0 |
| CPCB category correct (all horizons) | 63 % | **74 %** |
| Ground PM2.5 MAE (µg/m³), h = 1 / 7 | 17.0 / 18.2 | **9.5 / 11.0** (live feed) |

Accuracy is nearly flat from day 1 to day 15 (MAE ≈ 18). **Sudden pollution spikes are not predicted.** Details are in `08_calibrated_forecast/README.md`.

### Stage-1 skill on the CAMS scale (held-out test year 2026, mean over 15 days)
| Metric | Persistence | Climatology | **LightGBM** |
|---|---|---|---|
| MAE | 30.6 | 24.2 | **17.2** |
| R² | 0.24 | 0.53 | **0.74** |
| Category accuracy | 73.6 % | 84.1 % | 83.7 % |

With real weather forecasts, the stage-1 error is MAE 15.5 at day 1, 19.2 at day 3 and 21.1 at day 7 (`05_modeling/README.md`).

### Key findings from the team data (phases 7 and 9)
- **CAMS underestimates ground PM10 by about 2.1×** (also seen in 2017–21 NAMP data) and **CO by about 4×**. Its high O₃ makes its AQI about 30 points too high in the dry season. **On the ground, the AQI is set by CO (55 % of days) and PM10/PM2.5**, never O₃.
- **Bhayli is Vadodara's #1 construction hotspot:** 60 of 770 GujRERA projects (your file), and PIN 391410 is #1 in the team list. Active projects are rising again since 2024.
- The **PM10/PM2.5 ratio is about 2.1**, so coarse **dust** dominates. PM10 exceeded the NAAQS on **84 of 288 days** (Feb–May, Oct–Nov).
- **Traffic signature:** CO-dominated AQI, with pollution peaks at **7–9 am and 8–10 pm**. New vehicle registrations are up 16 % since 2017, and the EV share has reached 8.8 %.
- **Regional fires (ISRO Bhuvan, 100 km) peak in March–May.** Bhuvan is a forest-fire product and records almost no fires within 25 km of Bhayli before 2025, so **local** crop and waste burning can't be measured from it (see `09_drivers_and_hotspots`).
- **ERA5 weather agrees with IMD**, India's official gridded data: r = 0.95 (max temperature), 0.97 (min temperature), 0.74 (daily rain).

## ⚠️ Limitations
1. **Ground truth covers ~10 months at one station** (Bapunagar, 9.8 km from Bhayli). The calibrated forecast represents the **Vadodara city AQI as CPCB measures it**, not a Bhayli street-level value. Bhayli's own level needs a local sensor (the IoT part of KHJ230).
2. **Spikes are under-predicted.** The ground AQI is flat (80–120) with short spikes up to 330, and these are not forecast. R² is about 0.2 for ground AQI and about 0.5 for ground PM2.5.
3. **The calibration must be refit as ground data grows.** Seasons seen only once (Feb, Nov–Dec 2026) are the least certain.
4. **The ground O₃ readings look faulty** (about 6 µg/m³). They don't affect the AQI, but shouldn't be cited.
5. **Days 8–15 rely on weather forecasts** that can't be validated beyond 7 days. Treat them as seasonal guidance.

## Next steps
| Item | Status |
|---|---|
| Ground-truth calibration | ✅ Done (phases 7–8) |
| Construction, vehicle and land-cover driver analysis | ✅ Done (phase 9). No forecast gain; used as remedy evidence. |
| **Environmental Remedy Recommendation Module** | ✅ First version: `12_remedies/remedies.json` (from phases 9–11), shown in the dashboard's *Outlook & remedies* tab and used by the AI assistant. |
| 2-year trend outlook | ✅ `10_trend_outlook/`: no tested pollution trend; drivers (urban activity, EVs) rising |
| On-ground survey | ✅ `11_ground_survey/`: 372 households; dust tied to construction distance, symptoms to road distance |
| Monthly retraining of the calibration | Run `08_calibrated_forecast/train_calibration.py` as ground data accumulates |
| Low-cost PM2.5 sensor at Bhayli (IoT) | Future. Would give a hyper-local ground truth; the stage-2 design accepts it directly. |
| Free **data.gov.in API key** (`DATA_GOV_IN_API_KEY`) | Recommended. Regular use of the CPCB live feed; the public demo key is rate-limited. |
| **NCMRWF IMDAA-like (NCUM) weather test** | Pending. Needs your registration at rds.ncmrwf.gov.in; adopt only if it scores no worse than ERA5. |
| Local burning survey near Bhayli | Bhuvan can't measure local crop/waste burning; field data would fill this gap for the remedy module. |
