# Phase 5: Model training, selection and evaluation

**Goal:** choose and train the best model to forecast daily AQI (and PM2.5) at Bhayli **1 to 15 days ahead**, then measure its accuracy honestly on data it has never seen.

| Script | Purpose |
|---|---|
| `train_evaluate.py` | Tuning, comparison of 6 models × 2 feature sets × 15 horizons × 2 targets, fire ablation, final held-out test, saving the models |
| `realistic_weather_evaluation.py` | Re-scores the saved models using **real archived weather forecasts** instead of observed weather |
| `results/` | All metric tables (CSV/JSON) and test predictions |
| `figures/` | Metric-vs-horizon plots, forecast-vs-actual plots, confusion matrices, feature importance |
| `models/<target>/h<1..15>.joblib` | The 30 deployed models (15 horizons × 2 targets), each with its feature list and prediction-interval offsets |
| `results_run_log.txt` | Console log of the last training run |

## 1. Evaluation design
**Chronological split** (no shuffling, split on the target date):

| Set | Period | Days | Used for |
|---|---|---|---|
| Train | 2022-10 → 2025-06-30 | ~1,000 | fitting |
| Validation | 2025-07-01 → 2025-12-31 | 184 | tuning, model selection, fire ablation |
| **Test** | **2026-01-01 → 2026-12-13** | **~330–347** | **final, one-time evaluation** after refitting on train + validation |

The first 60 days are dropped as warm-up for the rolling features. The test set covers **a full seasonal cycle** (winter, pre-monsoon, monsoon, post-monsoon), so the scores are not flattered by an easy season.

**Metrics**
- **Regression:** MAE, RMSE, R², MAPE, bias.
- **Classification:** the forecast and actual AQI are each mapped to a CPCB category. Reported: accuracy, macro and weighted precision/recall/F1, and "within ±1 category" accuracy. For PM2.5, the CPCB PM2.5 sub-index category is used.

## 2. Models compared
| Model | Type | Why it was included |
|---|---|---|
| Persistence | baseline | "tomorrow = today". Every model must beat this. |
| Climatology | baseline | Mean AQI for the same ±15 days of the year in the training data. Hard to beat at long horizons. |
| Ridge regression | linear | Interpretable reference; tests whether the problem is mostly linear |
| Random Forest | bagged trees | Robust, non-linear, little tuning needed |
| XGBoost | gradient boosting | Strong on tabular data |
| **LightGBM** | gradient boosting | Strong on tabular data, fast, handles missing values natively |

**LightGBM tuning** used a 24-point grid (`results/lightgbm_tuning.csv`), scored on validation MAE at h = 1, 7 and 15.
- **AQI:** num_leaves 31, learning_rate 0.01, 1,200 trees, min_child_samples 30.
- **PM2.5:** num_leaves 15, learning_rate 0.01, 1,200 trees, min_child_samples 10.

**Selection rule:** the lowest mean validation MAE over the 15 horizons. **LightGBM was selected** for both targets with the weather feature set. XGBoost was a very close second (within 0.5 AQI points).

## 3. Results on the held-out test set (2026), averaged over h = 1–15
### AQI target
| Model | Feature set | MAE | RMSE | R² | MAPE % | Category accuracy | Macro precision | Weighted precision | Within ±1 category |
|---|---|---|---|---|---|---|---|---|---|
| Persistence | – | 30.6 | 43.1 | 0.24 | 22.1 | 73.6 % | 0.35 | 0.74 | 98.6 % |
| Climatology | – | 24.2 | 34.2 | 0.53 | 17.0 | 84.1 % | 0.34 | 0.77 | 99.4 % |
| Random Forest | AR + calendar (no weather) | 23.6 | 33.7 | 0.54 | 16.9 | 83.7 % | 0.36 | 0.78 | 99.4 % |
| Ridge | AR + calendar + weather | 19.5 | 27.9 | 0.68 | 14.4 | 81.1 % | 0.45 | 0.80 | 99.4 % |
| Random Forest | AR + calendar + weather | 17.8 | 26.7 | 0.71 | 12.8 | 84.0 % | 0.43 | 0.81 | 99.4 % |
| XGBoost | AR + calendar + weather | 17.2 | 25.5 | 0.74 | 12.4 | 83.5 % | 0.41 | 0.81 | 99.4 % |
| **LightGBM (selected)** | **AR + calendar + weather** | **17.2** | **25.6** | **0.74** | **12.2** | **83.7 %** | **0.41** | **0.81** | **99.4 %** |

### PM2.5 target (µg/m³)
| Model | MAE | RMSE | R² | Category accuracy |
|---|---|---|---|---|
| Persistence | 11.7 | 16.8 | 0.05 | 70.0 % |
| Climatology | 9.1 | 13.3 | 0.42 | 75.5 % |
| **LightGBM + weather (selected)** | **8.1** | **11.9** | **0.53** | **75.6 %** |

### By horizon: LightGBM with weather, test 2026
| h (days) | 1 | 2 | 3 | 5 | 7 | 10 | 15 |
|---|---|---|---|---|---|---|---|
| AQI MAE | 14.9 | 17.2 | 17.6 | 17.2 | 17.4 | 17.1 | 17.8 |
| AQI R² | 0.79 | 0.74 | 0.73 | 0.73 | 0.73 | 0.74 | 0.71 |
| AQI category accuracy | 85.3 % | 85.3 % | 83.6 % | 83.0 % | 83.3 % | 83.6 % | 82.7 % |
| PM2.5 MAE | 5.9 | 7.8 | 8.3 | 8.6 | 8.3 | 8.3 | 8.1 |

Full tables: `results/test_metrics_by_horizon.csv` and `results/test_summary.csv`.

## 4. ⚠️ Realistic accuracy: what happens with a real weather forecast
The scores above use **observed** weather for the target day, so they are an upper bound. `realistic_weather_evaluation.py` re-scores the same models with weather forecasts **actually issued h days earlier** (Open-Meteo Previous-Runs archive, which covers leads up to 7 days). It also runs a pessimistic variant with **climatological weather**, which assumes the forecast has no weather skill at all.

| h | Observed weather (upper bound) | **Real NWP forecast** | Climatological weather (lower bound) | Climatology baseline | Persistence |
|---|---|---|---|---|---|
| 1 | 14.9 | **15.5** (R² 0.78) | 18.4 | 24.3 | 18.6 |
| 2 | 17.2 | **18.1** (R² 0.72) | 22.2 | 24.2 | – |
| 3 | 17.6 | **19.2** (R² 0.69) | 23.0 | 24.2 | 28.4 |
| 5 | 17.2 | **19.7** (R² 0.68) | 23.0 | 24.1 | – |
| 7 | 17.4 | **21.1** (R² 0.64) | 23.7 | 24.1 | 32.6 |
| 8–15 | 17.1–17.8 | *(no archive)* | 23.1–23.9 | 24.1 | 31.7–33.9 |

*(All values are AQI MAE on the 2026 test set.)*

**How to read this**
- **Days 1–7:** the model clearly beats both baselines with real forecasts. Its error is **15.5 to 21 AQI points** and R² is **0.64 to 0.78**. This is the **validated** part of the forecast.
- **Days 8–15:** real accuracy will lie between the lower bound (~23.5) and the upper bound (~17.5). Weather-forecast skill decays steadily: real-forecast error for temperature, humidity and wind roughly doubles from day 1 to day 7 (see `results/nwp_weather_forecast_skill.csv`). So days 8–15 should be expected to sit near the lower bound, only slightly better than climatology. Treat them as **seasonal guidance**. This is a limit of predicting the atmosphere, not of the model. No method can forecast daily weather skilfully beyond about 10 days.
- **PM2.5 with real forecasts:** MAE is 6.1 at day 1, 8.2 at day 2 and about 9.1 at days 4–7. That is close to the climatology baseline (9.1), so **PM2.5 has useful skill to about 3 days**.

## 5. Fire (waste-burning) ablation, with ISRO Bhuvan fire counts
Bhuvan also covers 2026, so the test is now run on **both** the validation set (2025) and the test set (2026). LightGBM with weather features, MAE averaged over h = 1–15:

| Target | Set | Without fires | With fires (Bhuvan) |
|---|---|---|---|
| AQI | validation 2025 | 13.04 | 13.01 |
| AQI | test 2026 | **17.18** | 17.47 |
| PM2.5 | validation 2025 | 9.23 | 9.26 |
| PM2.5 | test 2026 | 8.11 | 8.09 |

**Fire features add no measurable skill**; on the 2026 AQI test they are slightly worse. This matches the earlier result with NASA FIRMS data.
- **Likely reasons:** CAMS already includes satellite fire emissions (GFAS) in its pollutant fields, so the information is already in the pollutant lags. Most nearby fires are also small burns that Bhuvan's forest-fire product doesn't record consistently (see `03_eda`).
- **Fires are excluded from the deployed model.** They remain part of the evidence for the **remedy module** (phase 9).

**The source swap does not change accuracy.** After replacing NASA POWER with IMD and NASA FIRMS with ISRO Bhuvan (14–15 Dec 2026), the whole pipeline was rerun. The deployed models are **identical**: every validation and test metric is unchanged, and individual predictions differ by less than 10⁻¹³. Neither source is a model input.

## 6. Feature importance (LightGBM, `figures/aqi_feature_importance.png`)
- **Most important:** target-day wind speed and wind direction components (u/v), today's AQI and its recent change, target-day temperature range (stability), and today's O₃.
- At **h = 1**, recent AQI history (`y_lag0`, `y_mean3`, `y_diff1`) ranks high.
- At **h = 15**, history drops out. Target-day weather and season dominate.

## 7. Notes on the category metrics
- **Accuracy is about 84 %**, but **climatology also scores about 84 %**. Most days fall in the "Moderate" band (101–200), so accuracy alone is a weak test. The better measures are MAE/R², macro precision and recall, and the confusion matrices (`figures/aqi_confusion_matrices.png`).
- **Macro precision is about 0.41.** The rare classes (Good: 20 days, Very Poor: 2 days in 4 years) are almost never predicted. Regression models pull extremes toward the mean, so peaks such as the 300+ AQI days in February and March 2026 are under-forecast. "Within ±1 category" accuracy is 99.4 %.
- **Prediction intervals:** each horizon's 80 % interval comes from the 10th–90th percentiles of validation residuals (an empirical, conformal-style interval).

## 8. Time-series models: SARIMAX and N-HiTS (`train_timeseries_models.py`)
**Input:** the time-series export from `04_feature_engineering/output/timeseries/`. **Protocol:** the same as LightGBM.
1. Tune on validation, with models fit on train only.
2. Refit on train + valid.
3. Test on 2026: one 15-day path per origin, scored on 2026 target days.

There are two weather inputs:
- **Observed:** ERA5, the same as `test_summary.csv`.
- **NWP:** the archived real forecasts, leads 1–7.

| Model | Setup | Chosen on validation |
|---|---|---|
| SARIMAX | ARMA errors + annual Fourier terms + 11 target-day weather variables, inputs standardized with train stats | AQI: order (2,0,2), K = 2; PM2.5: order (2,0,1), K = 3 |
| N-HiTS (neuralforecast 3.4.1) | h = 15; past covariates = pollutants + observed weather; future covariates = weather + calendar; global train-stat scaling; mean of 3 seeds | AQI: input 30, 1000 steps, small (64-unit MLP, dropout 0.2); PM2.5: input 30, 300 steps, small |

The full grid is in `results/ts_models/tuning.csv`.

**Test 2026, MAE** (`results/ts_models/comparison_with_lightgbm.csv`):
| Target | Model | Observed weather, mean h = 1–15 | R² | Category acc. | NWP weather, mean h = 1–7 |
|---|---|---|---|---|---|
| AQI | **LightGBM** | **17.18** | 0.735 | 83.7 % | **19.03** |
| AQI | SARIMAX | 18.91 | 0.695 | 83.4 % | 19.60 |
| AQI | N-HiTS | 23.34 | 0.559 | 79.2 % | 23.14 |
| AQI | Climatology | 24.15 | 0.525 | 84.2 % | – |
| PM2.5 | LightGBM | 8.11 | 0.527 | 75.6 % | 8.50 |
| PM2.5 | **SARIMAX** | 8.12 | **0.560** | **77.3 %** | **7.99** |
| PM2.5 | N-HiTS | 9.94 | 0.217 | 71.8 % | 9.91 |
| PM2.5 | Climatology | 9.10 | 0.415 | 75.5 % | – |

**Reading:**
- **AQI:** LightGBM is still the best. SARIMAX is close at day 1 (15.1 vs 14.9) and falls behind at longer leads (h = 15: 19.7 vs 17.8).
- **PM2.5:** SARIMAX ties LightGBM with observed weather and beats it with real forecasts (7.99 vs 8.50 over h = 1–7). It's a candidate stage-1 PM2.5 model.
- **N-HiTS:** worse than both on both targets. For PM2.5 it's worse than climatology. Its seeds spread 23.7–24.4 (AQI). Its score barely changes between observed and NWP weather, so it makes little use of the weather inputs. One series of about 1,250 days is little data for a neural model.

**Scaling bug found and fixed:** neuralforecast's per-window `scaler_type="robust"` divided festival flags (0 across a whole window) and slow Fourier terms by near-zero ranges. Validation MAE was 33.5. Replacing it with global train-stat standardization gave 20.7.

**Needs:** `neuralforecast` (PyTorch, CPU build) for N-HiTS. Runtime is about 25 min on CPU, mostly SARIMAX re-filtering at every origin. The script isn't part of `run_pipeline.py`. Models are saved in `models_ts/`, and the log in `ts_models_run_log.txt`.
