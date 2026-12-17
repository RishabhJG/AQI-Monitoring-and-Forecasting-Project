# Phase 4: Feature Engineering

**Goal:** turn the daily table into supervised learning examples for forecasting **1 to 15 days ahead**, **without leaking future information**.

- **Feature logic:** `common/features.py`. It is shared by training (phase 5) and live forecasting (phase 6), so both always compute identical features.
- **Script:** `build_features.py`
- **Outputs (`output/`):** `feature_catalog.csv`, example matrices `features_aqi_h{1,7,15}.csv`, and `feature_target_correlation.csv`

## 1. Forecasting set-up: the direct multi-horizon strategy
A forecast is issued at the **end of day t** (the "origin"), using everything observed up to and including t. It predicts the AQI on day **t + h** for h = 1, 2, …, 15.

There are two common ways to forecast several days ahead:
- **Recursive:** one model predicts day 1, then that prediction is fed back to predict day 2, and so on. Errors compound with every step.
- **Direct (used here):** a **separate model for each horizon h**. There is no error compounding, and each model learns what actually matters at its own lead time. Persistence dominates at h = 1; season and weather dominate at h = 15.

This gives 15 models per target, and 2 targets: `aqi` and `pm2_5`.

## 2. Feature groups (90 in the deployed models, plus 4 fire features tested only in the ablation)
| Group | Count | Known when? | Examples |
|---|---|---|---|
| **A. Target history** | 21 | at t | `y_lag0…6, y_lag13/20/27`, rolling means of 3/7/14/30/60 days, `y_std7/30`, `y_ewm7`, `y_diff1/7`, `y_lastyear_mean15` (same season last year) |
| **A. Other pollutants** | 16 | at t | `pm10_lag0`, `o3_8h_mean7`, `no2_lag0`, `dust_mean7`, `aerosol_optical_depth_lag0`, … (lag 0 and 7-day mean of each) |
| **A. Recent weather** | 29 | at t | lag 0 and 7-day mean of 14 weather variables, plus 30-day rainfall (soil moisture and dust suppression) |
| **B. Target-day calendar** | 12 | always | `t_doy_sin/cos` (annual cycle), `t_doy2_sin/cos` (semi-annual), `t_month`, `t_dow`, `t_weekend`, festival flags for day t+h |
| **C. Target-day weather** | 11 | **from the weather forecast** | `t_wx_temp_mean, t_wx_temp_range, t_wx_rh_mean, t_wx_precip_sum, t_wx_wind_mean, t_wx_wind_u/v, t_wx_pressure_mean, …` |
| **D. Fires** (ISRO Bhuvan) | 4 | at t | `fires_25km_lag0`, `fires_25km_sum7`, `fires_100km_lag0`, `fires_100km_sum7`. **Ablation only, not in the deployed models.** |

### Why group C is legitimate
This approach is called *perfect prognosis*, and it is standard in operational air-quality forecasting. In training, group C uses the **observed** (ERA5) weather of the target day. In deployment it is filled from a **numerical weather forecast** (Open-Meteo / ECMWF-GFS, which goes 16 days ahead). Phase 5 measures how much accuracy is lost when real forecasts are used instead of observations.

### Leakage guards
- All lags and rolling windows use `shift(k ≥ 0)` from the origin day. They never look past t.
- `y_lastyear_mean15` uses days t−372 to t−358, so it is fully in the past.
- The climatology baseline and the climatological-weather fallback are computed **only from training-period data**.
- Train, validation and test are split on the **target date**, so no test-day value is ever a training label.

## 3. What correlates with future AQI (Spearman, from `feature_target_correlation.csv`)
| Feature | h = 1 | h = 15 | Reading |
|---|---|---|---|
| `y_lag0` (today's AQI) | 0.87 | 0.55 | persistence fades with lead time |
| `y_ewm7` | 0.82 | 0.58 | recent level |
| `t_wx_temp_range` | 0.69 | 0.69 | stability on the target day, independent of lead time |
| `t_wx_rh_mean` | −0.68 | −0.67 | moisture and monsoon |
| `t_wx_precip_sum` | −0.65 | −0.65 | washout |
| `t_wx_wind_mean` | −0.61 | −0.61 | ventilation |
| `y_lastyear_mean15` | 0.69 | 0.61 | seasonal analogue |

As the horizon grows, information about the past (group A) loses value. Information about the target day itself (groups B and C) keeps its value, and the models learn this automatically.

## 4. Choices not made, and why
- **No scaling for the tree models.** Trees are scale-invariant. Ridge gets a `StandardScaler` inside its pipeline.
- **No target transform.** AQI is close to symmetric (skewness 0.34). PM2.5 is right-skewed (1.21), but tree models handle this without a log transform, and a log would bias the back-transformed mean.
- **No static features** (population, geology, industrial inventory). They are constant for a single site, so they carry zero information in a single-site time series. See `01_data_collection/README.md`.

## 5. Time-series export for statistical and deep models (`build_timeseries_dataset.py`)
The matrices above suit tree models (one row per origin, one model per horizon). Time-series libraries (statsmodels SARIMAX, darts, Nixtla `statsforecast` / `neuralforecast`) want something else: a continuous daily series, with covariates tagged by **when they are known**. `build_timeseries_dataset.py` writes that to `output/timeseries/`. It applies no lags or windows, because the library builds its own.

| File | Format | For |
|---|---|---|
| `ts_dataset.csv` | one row per day: targets, covariates, ground values, `split` | statsmodels, darts |
| `ts_long.csv` | `unique_id` (`aqi`, `pm2_5`), `ds`, `y` + covariates | Nixtla |
| `ts_schema.json` | role of every column, split counts, train-only mean/std, excluded columns and why | everyone; this is the leakage contract |

**Column roles:**
| Role | Columns | Rule |
|---|---|---|
| target | `aqi`, `pm2_5` (CAMS scale), `log_pm2_5` (optional) | gap-free, 1,593 days |
| past covariate | `pm10, no2, so2, o3_8h, co_8h, dust, aerosol_optical_depth, temp_max, temp_min, wind_max, gust_max` | the value for day t is known only at the end of day t; feed lagged values only |
| future covariate (weather) | the 11 `FUTURE_WEATHER` variables | ERA5 observed in training; from the 16-day NWP forecast at inference |
| future covariate (calendar) | annual Fourier terms (K = 3), `dow`, `weekend`, `month`, festival flags | exact |
| optional past covariate | `fires_25km`, `fires_100km` | 32 NaN days; Bhuvan's coverage changes across years; no gain in the ablation |
| calibration target | `aqi_ground`, `pm2_5_ground` (CPCB Bapunagar) | NaN where missing; for stage 2 only, too short for a standalone 15-day model |

**Split:** train ≤ 2025-06-30 (1,061 days), valid ≤ 2025-12-31 (184), test 2026 (348). These are the `common/config.py` dates, so the results compare directly with `05_modeling`.

**Properties measured on the series (these drive the format):**
- **AQI:** stationary in level (ADF p < 0.001, KPSS p = 0.10), so no differencing. Skew 0.34; a log makes it −0.55, so no transform.
- **PM2.5:** skew 1.21 → −0.34 in log space; `log_pm2_5` is provided for models that assume Gaussian errors.
- **Seasonality:**
  - Annual seasonality is strong: STL (period 365) seasonal strength 0.64, ACF at lag 365 0.44, monthly mean AQI 72 (Aug) to 177 (Mar).
  - Weekly seasonality is negligible: day-of-week means span 129.6–134.6.
  - Training holds only about 2.9 annual cycles. That's too few for seasonal ARIMA with s = 365, so the annual cycle is given as Fourier terms.
- **What the CAMS "AQI" actually is:** it equals the O3 sub-index on 97.4 % of days (r = 0.985). The ground AQI is set by CO and PM, and correlates only r = 0.59 with the CAMS AQI over the 288 overlapping days (PM2.5: r = 0.77). A model trained on `aqi` learns CAMS ozone dynamics; stage 2 maps it to the ground scale.
