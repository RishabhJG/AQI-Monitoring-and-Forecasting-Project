"""Phase 4b: export the daily data in the format time-series models expect.

The supervised matrices from build_features.py suit tree models (one row per
origin, one model per horizon). Statistical models (SARIMAX / dynamic harmonic
regression) and global or deep models (N-BEATSx, N-HiTS, TiDE, TFT; darts /
Nixtla) instead want a continuous daily series plus covariates, each tagged by
WHEN it is known. This script writes that, with no lags or windows applied:
the model library builds its own windows from the roles in the schema.

Column roles (the leakage contract, also in ts_schema.json):
  target           value to forecast (CAMS scale, gap-free since 2022-08-05)
  past_covariate   observed only up to the forecast origin t; use lagged values only
  future_covariate known for target days t+1..t+15. Calendar terms are exact.
                   Weather is ERA5 observed in training, supplied by the NWP
                   forecast at inference (as in 06_forecast)
  calibration_target  CPCB Bapunagar ground value: ~10 months with gaps, too short
                   for a standalone 15-day model; for stage-2 calibration only
  optional_past_covariate  fires (ISRO Bhuvan): coverage changes over the years,
                   no gain in the ablation; off by default

Splits reuse common/config.py so results compare with 05_modeling.

Run:     python 04_feature_engineering/build_timeseries_dataset.py
Outputs: 04_feature_engineering/output/timeseries/
           ts_dataset.csv  one row per day (wide; statsmodels, darts)
           ts_long.csv     unique_id, ds, y + covariates (Nixtla neuralforecast / statsforecast)
           ts_schema.json  role of every column, split dates, train-only mean/std
"""
import sys, json
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import config as C
from common.features import FUTURE_WEATHER, festival_flags
from common.ground import load_daily as load_ground_daily

OUT = C.FE_DIR / "output" / "timeseries"; OUT.mkdir(parents=True, exist_ok=True)
FOURIER_K = 3  # annual harmonics; ~2.9 annual cycles in training are too few for seasonal ARIMA with s = 365

TARGETS = ["aqi", "pm2_5"]
PAST_POLLUTANTS = ["pm10", "no2", "so2", "o3_8h", "co_8h", "dust", "aerosol_optical_depth"]
PAST_WEATHER = ["temp_max", "temp_min", "wind_max", "gust_max"]  # observed only; not in the NWP feature set
FIRES = ["fires_25km", "fires_100km"]
EXCLUDED = {
    "si_pm10, si_pm2_5, si_no2, si_so2, si_o3, si_co": "deterministic transforms of the pollutants; si_o3 equals the AQI on 97 % of days",
    "aqi_category, prominent_pollutant": "derived from the same-day target",
    "wind_dir": "circular angle; wind_u / wind_v carry the same information",
}

df = pd.read_csv(C.PROCESSED / "daily_bhayli.csv", parse_dates=["date"], index_col="date")
idx = pd.date_range(df.index.min(), df.index.max(), freq="D", name="date")
assert df.index.equals(idx), "daily_bhayli.csv must be gap-free"

out = pd.DataFrame(index=idx)
out[TARGETS] = df[TARGETS]
out["log_pm2_5"] = np.log(df["pm2_5"])  # optional: PM2.5 skew 1.21 -> -0.34 in log space

# past covariates
out[PAST_POLLUTANTS + PAST_WEATHER] = df[PAST_POLLUTANTS + PAST_WEATHER]

# future covariates: weather (ERA5 now, NWP at inference) and calendar
out[FUTURE_WEATHER] = df[FUTURE_WEATHER]
doy = idx.dayofyear.values
cal_cols = []
for k in range(1, FOURIER_K + 1):
    out[f"doy_sin{k}"] = np.sin(2 * np.pi * k * doy / 365.25)
    out[f"doy_cos{k}"] = np.cos(2 * np.pi * k * doy / 365.25)
    cal_cols += [f"doy_sin{k}", f"doy_cos{k}"]
out["dow"] = idx.dayofweek
out["weekend"] = (idx.dayofweek >= 5).astype(int)
out["month"] = idx.month
fest = festival_flags(idx)
out[list(fest.columns)] = fest.values
cal_cols += ["dow", "weekend", "month"] + list(fest.columns)

# optional past covariate (NaN = Bhuvan had no data that day)
out[FIRES] = df[FIRES]

# calibration target: CPCB Bapunagar ground (NaN where missing; not interpolated)
g = load_ground_daily()
out["aqi_ground"] = g["aqi"].reindex(idx)
out["pm2_5_ground"] = g["pm2_5"].reindex(idx)

out["split"] = np.where(idx <= C.TRAIN_END, "train", np.where(idx <= C.VALID_END, "valid", "test"))

roles = {
    "target": TARGETS + ["log_pm2_5"],
    "past_covariate": PAST_POLLUTANTS + PAST_WEATHER,
    "future_covariate_weather": FUTURE_WEATHER,
    "future_covariate_calendar": cal_cols,
    "optional_past_covariate": FIRES,
    "calibration_target": ["aqi_ground", "pm2_5_ground"],
    "meta": ["split"],
}
assigned = [c for cols in roles.values() for c in cols]
assert sorted(assigned) == sorted(out.columns) and len(assigned) == len(set(assigned)), "every column needs exactly one role"
model_cols = roles["target"] + roles["past_covariate"] + roles["future_covariate_weather"] + roles["future_covariate_calendar"]
assert not out[model_cols].isna().any().any(), "targets and default covariates must be complete"

train = out[out.split == "train"]
numeric = [c for c in assigned if c != "split"]
schema = {
    "site": C.SITE_NAME, "frequency": "D", "horizon_days": C.HORIZON_DAYS,
    "start": str(idx.min().date()), "end": str(idx.max().date()), "rows": len(out),
    "split_rule": f"train <= {C.TRAIN_END} < valid <= {C.VALID_END} < test (by target date, as in 05_modeling)",
    "split_rows": out.split.value_counts().reindex(["train", "valid", "test"]).to_dict(),
    "roles": roles,
    "notes": {
        "target_scale": "CAMS-derived CPCB NAQI. On 97 % of days it equals the O3 sub-index; ground AQI is set by CO/PM. Stage 2 (08_calibrated_forecast) maps forecasts to the ground scale.",
        "future_weather": "ERA5 observed values here (perfect prognosis). At inference these come from the 16-day NWP forecast; real-forecast skill is lower (see 05_modeling/results/realistic_weather_eval.csv).",
        "past_covariate": "Value for day t is known only at the end of day t. Never feed a past covariate for a target day.",
        "scaling": "Fit any scaler on the train split only; train_stats below are provided for that.",
        "calibration_target": f"{int(out.aqi_ground.notna().sum())} valid ground days from {g.aqi.first_valid_index().date()}; gaps left as NaN.",
    },
    "excluded_columns": EXCLUDED,
    "train_stats": {c: {"mean": round(float(train[c].mean()), 4), "std": round(float(train[c].std()), 4)}
                    for c in numeric if train[c].notna().any()},
}
(OUT / "ts_schema.json").write_text(json.dumps(schema, indent=2), encoding="utf-8")
out.to_csv(OUT / "ts_dataset.csv", float_format="%.4f")

# long format: one series per target (Nixtla: unique_id, ds, y + exogenous columns)
cov = roles["past_covariate"] + roles["future_covariate_weather"] + roles["future_covariate_calendar"] + ["split"]
long = pd.concat([out[cov].assign(unique_id=t, y=out[t]) for t in TARGETS])
long = long.rename_axis("ds").reset_index()[["unique_id", "ds", "y"] + cov]
long.to_csv(OUT / "ts_long.csv", index=False, float_format="%.4f")

print(f"rows {len(out)} ({schema['start']} -> {schema['end']}), splits {schema['split_rows']}")
print({k: len(v) for k, v in roles.items()})
print(f"ground days: {int(out.aqi_ground.notna().sum())}; long rows: {len(long)}")
