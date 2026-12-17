"""Phase 5c: SARIMAX and N-HiTS on the time-series export, scored like LightGBM.

Input: 04_feature_engineering/output/timeseries/ (ts_dataset.csv + ts_schema.json).

Protocol (same as train_evaluate.py):
  1. Tune on validation: fit on train (<= TRAIN_END), forecast every origin whose
     target day falls in the validation period, pick the lowest mean MAE (h = 1..15).
  2. Refit the chosen setting on train + valid (<= VALID_END).
  3. Test on 2026: one 15-day path per origin, scored per horizon on target days in 2026.
     * Oracle : target-day weather = observed ERA5 (same as test_summary.csv)
     * NWP    : weather for t+k from the archived forecast issued k days earlier
                (leads 1-7, 05_modeling/realistic_weather_evaluation.py); scored for h <= 7.
                Steps 8-15 of the path get day-of-year climatology (not scored).

Models
  SARIMAX : ARMA errors + exogenous annual Fourier terms + target-day weather
            (dynamic harmonic regression). Parameters fixed after fitting; each
            origin re-filters the series up to t and forecasts 15 steps.
  N-HiTS  : neuralforecast NHITS, h = 15. Past covariates = pollutants and observed
            weather (history only), future covariates = weather + calendar.
            Final model = mean of 3 seeds.

Run:     python 05_modeling/train_timeseries_models.py
Outputs: 05_modeling/results/ts_models/{tuning,test_metrics_by_horizon,test_summary,comparison_with_lightgbm}.csv,
         test_predictions.csv; 05_modeling/models_ts/
"""
import sys, json, logging, warnings, importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import joblib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import config as C
from common.metrics import metrics

warnings.filterwarnings("ignore")
logging.getLogger("pytorch_lightning").setLevel(logging.ERROR)
logging.getLogger("lightning.pytorch").setLevel(logging.ERROR)
from statsmodels.tsa.statespace.sarimax import SARIMAX
from neuralforecast import NeuralForecast
from neuralforecast.models import NHITS

TS = C.FE_DIR / "output" / "timeseries"
RES = C.MODEL_DIR / "results" / "ts_models"; RES.mkdir(parents=True, exist_ok=True)
MOD = C.MODEL_DIR / "models_ts"; MOD.mkdir(exist_ok=True)
H, MAX_LEAD = C.HORIZON_DAYS, 7
TARGETS = ["aqi", "pm2_5"]

df = pd.read_csv(TS / "ts_dataset.csv", parse_dates=["date"], index_col="date").asfreq("D")
schema = json.loads((TS / "ts_schema.json").read_text(encoding="utf-8"))
R = schema["roles"]
WX, CAL, HIST = R["future_covariate_weather"], R["future_covariate_calendar"], R["past_covariate"]
FUT = WX + CAL
TRAIN_END, VALID_END = pd.Timestamp(C.TRAIN_END), pd.Timestamp(C.VALID_END)
LAST = df.index.max()

# ---------------------------------------------------------------- weather scenarios for the test
spec = importlib.util.spec_from_file_location("bdd", C.ROOT / "02_preprocessing" / "build_daily_dataset.py")
bdd = importlib.util.module_from_spec(spec); spec.loader.exec_module(bdd)
hist_wx = df.loc[:VALID_END, WX]
clim_tbl = hist_wx.groupby(hist_wx.index.dayofyear).mean().rolling(15, center=True, min_periods=1).mean()
NWP = {k: bdd.daily_weather(pd.read_csv(C.RAW / "weather_forecast_archive" / f"forecast_issued_{k}d_before.csv",
                                        parse_dates=["time"]).set_index("time"))[WX] for k in range(1, MAX_LEAD + 1)}


def future_frame(origin, scenario):
    """Covariates for target days origin+1..origin+15 under a weather scenario."""
    days = pd.date_range(origin + pd.Timedelta(days=1), periods=H)
    f = pd.DataFrame(index=days)
    f[CAL] = calendar(days)
    if scenario == "oracle":
        f[WX] = df[WX].reindex(days).values
        beyond = days > LAST  # after the last observed day: not scored, climatology keeps N-HiTS inputs complete
        f.loc[beyond, WX] = clim_tbl.loc[days[beyond].dayofyear].values
    else:
        f[WX] = np.nan
        for k, d in enumerate(days, 1):
            src = NWP[k] if k <= MAX_LEAD else None
            f.loc[d, WX] = src.loc[d].values if src is not None and d in src.index else clim_tbl.loc[d.dayofyear].values
    return f


def calendar(days):
    """Calendar covariates are exact; reuse the dataset rows, compute beyond its end."""
    from common.features import festival_flags
    doy = days.dayofyear.values
    c = pd.DataFrame(index=days)
    for k in range(1, 4):
        c[f"doy_sin{k}"] = np.sin(2 * np.pi * k * doy / 365.25)
        c[f"doy_cos{k}"] = np.cos(2 * np.pi * k * doy / 365.25)
    c["dow"], c["weekend"], c["month"] = days.dayofweek, (days.dayofweek >= 5).astype(int), days.month
    fest = festival_flags(days)
    c[list(fest.columns)] = fest.values
    return c[CAL].values


def origins(first_target, last_target):
    """Origins with at least one target day in [first_target, last_target]."""
    return pd.date_range(first_target - pd.Timedelta(days=H), min(last_target, LAST) - pd.Timedelta(days=1))


def score(paths, target, first_target, last_target, max_h=H):
    """paths: DataFrame origin, h, target_date, pred -> metrics per horizon on target days in range."""
    p = paths[(paths.target_date >= first_target) & (paths.target_date <= last_target) & (paths.h <= max_h)]
    p = p.assign(y=df[target].reindex(p.target_date).values)
    return pd.DataFrame([{"h": h, **metrics(g.y, g.pred, target)} for h, g in p.groupby("h")])


# ---------------------------------------------------------------- SARIMAX
def sarimax_exog(frame, K):
    cols = WX + [f"doy_{f}{k}" for k in range(1, K + 1) for f in ("sin", "cos")]
    st = schema["train_stats"]
    return ((frame[cols] - pd.Series({c: st[c]["mean"] for c in cols})) / pd.Series({c: st[c]["std"] for c in cols})).astype(float)


def sarimax_fit(target, order, K, end):
    X = sarimax_exog(df, K)
    return SARIMAX(df[target].loc[:end], X.loc[:end], order=order, trend="c").fit(disp=0, maxiter=300)


def sarimax_paths(res, target, K, origin_list, scenario):
    X = sarimax_exog(df, K)
    rows = []
    for t in origin_list:
        r = res.apply(df[target].loc[:t], X.loc[:t])
        fut = future_frame(t, scenario)
        steps = min(H, (LAST - t).days)
        f = r.forecast(steps, exog=sarimax_exog(fut, K).iloc[:steps])
        rows += [{"origin": t, "h": h, "target_date": t + pd.Timedelta(days=h), "pred": float(v)} for h, v in enumerate(f, 1)]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- N-HiTS
def nn_scale(frame, cols):
    """Standardise with train-split stats. Per-window scaling (scaler_type) is not used:
    flags that are 0 across a window and slow Fourier terms get near-zero ranges and blow up."""
    st = schema["train_stats"]
    return ((frame[cols] - pd.Series({c: st[c]["mean"] for c in cols})) / pd.Series({c: st[c]["std"] for c in cols})).astype(float)


NHITS_SIZE = {"default": {}, "small": {"mlp_units": [[64, 64]] * 3, "dropout_prob_theta": 0.2}}


def nhits_train(target, input_size, max_steps, size, end, seed):
    model = NHITS(h=H, input_size=input_size, max_steps=max_steps, futr_exog_list=FUT, hist_exog_list=HIST, **NHITS_SIZE[size],
                  scaler_type="identity", random_seed=seed, enable_progress_bar=False, logger=False,
                  enable_model_summary=False, accelerator="cpu")
    nf = NeuralForecast(models=[model], freq="D")
    train = nn_scale(df.loc[:end], [target] + HIST + FUT).rename(columns={target: "y"}).rename_axis("ds").reset_index()
    nf.fit(train.assign(unique_id=target))
    return nf


def nhits_paths(nf, target, input_size, origin_list, scenario):
    """All origins in one predict call: each origin is its own series (history up to t)."""
    hist, fut = [], []
    for t in origin_list:
        uid = str(t.date())
        h_ = nn_scale(df.loc[:t].iloc[-input_size:], [target] + HIST + FUT).rename(columns={target: "y"})
        hist.append(h_.rename_axis("ds").reset_index().assign(unique_id=uid))
        fut.append(nn_scale(future_frame(t, scenario), FUT).rename_axis("ds").reset_index().assign(unique_id=uid))
    p = nf.predict(df=pd.concat(hist), futr_df=pd.concat(fut)).reset_index()
    st = schema["train_stats"][target]
    p["NHITS"] = p["NHITS"] * st["std"] + st["mean"]
    p["origin"] = pd.to_datetime(p.unique_id)
    p["h"] = (p.ds - p.origin).dt.days
    return p.rename(columns={"ds": "target_date", "NHITS": "pred"})[["origin", "h", "target_date", "pred"]]


# ---------------------------------------------------------------- 1. tuning on validation
val_first, val_last = TRAIN_END + pd.Timedelta(days=1), VALID_END
val_origins = origins(val_first, val_last)
SARIMAX_GRID = [(o, K) for o in [(1, 0, 0), (1, 0, 1), (2, 0, 1), (2, 0, 2)] for K in (2, 3)]
NHITS_GRID = [(30, 300, "default"), (30, 300, "small"), (60, 300, "small"), (30, 1000, "small")]
tune, best = [], {}
for target in TARGETS:
    for order, K in SARIMAX_GRID:
        res = sarimax_fit(target, order, K, TRAIN_END)
        m = score(sarimax_paths(res, target, K, val_origins, "oracle"), target, val_first, val_last)
        tune.append({"target": target, "model": "SARIMAX", "setting": f"order={order}, K={K}", "val_MAE": m.MAE.mean(),
                     "_p": (order, K)})
        print(tune[-1]["target"], tune[-1]["setting"], round(tune[-1]["val_MAE"], 2), flush=True)
    for inp, steps, size in NHITS_GRID:
        nf = nhits_train(target, inp, steps, size, TRAIN_END, seed=1)
        m = score(nhits_paths(nf, target, inp, val_origins, "oracle"), target, val_first, val_last)
        tune.append({"target": target, "model": "N-HiTS", "setting": f"input_size={inp}, max_steps={steps}, size={size}",
                     "val_MAE": m.MAE.mean(), "_p": (inp, steps, size)})
        print(tune[-1]["target"], tune[-1]["setting"], round(tune[-1]["val_MAE"], 2), flush=True)
tune = pd.DataFrame(tune)
for (target, model), g in tune.groupby(["target", "model"]):
    best[(target, model)] = g.loc[g.val_MAE.idxmin(), "_p"]
tune.drop(columns="_p").round(3).to_csv(RES / "tuning.csv", index=False)

# ---------------------------------------------------------------- 2-3. refit on train+valid, test 2026
test_first = VALID_END + pd.Timedelta(days=1)
test_origins = origins(test_first, LAST)
nwp_origins = pd.date_range(VALID_END, LAST - pd.Timedelta(days=1))  # every NWP step falls in 2026
by_h, preds = [], []
for target in TARGETS:
    order, K = best[(target, "SARIMAX")]
    res = sarimax_fit(target, order, K, VALID_END)
    joblib.dump({"result": res, "order": order, "fourier_K": K, "trained_until": C.VALID_END}, MOD / f"sarimax_{target}.joblib")
    inp, steps, size = best[(target, "N-HiTS")]
    nfs = [nhits_train(target, inp, steps, size, VALID_END, seed) for seed in (1, 2, 3)]
    for i, nf in enumerate(nfs, 1):
        nf.save(str(MOD / f"nhits_{target}_seed{i}"), overwrite=True)
    for scenario, orgs, max_h in [("oracle", test_origins, H), ("nwp", nwp_origins, MAX_LEAD)]:
        runs = {"SARIMAX": sarimax_paths(res, target, K, orgs, scenario)}
        seeds = [nhits_paths(nf, target, inp, orgs, scenario) for nf in nfs]
        for i, s in enumerate(seeds, 1):
            runs[f"N-HiTS seed {i}"] = s
        runs["N-HiTS"] = seeds[0].assign(pred=np.mean([s.pred.values for s in seeds], axis=0))
        for name, p in runs.items():
            m = score(p, target, test_first, LAST, max_h)
            by_h.append(m.assign(target=target, model=name, weather=scenario))
            if not name.startswith("N-HiTS seed"):
                preds.append(p.assign(target=target, model=name, weather=scenario))
        print(target, scenario, "done", flush=True)

by_h = pd.concat(by_h)
cols = ["target", "model", "weather", "h"]
by_h = by_h[cols + [c for c in by_h.columns if c not in cols]]
by_h.round(4).to_csv(RES / "test_metrics_by_horizon.csv", index=False)
summ = by_h.groupby(["target", "model", "weather"]).mean(numeric_only=True).drop(columns="h").reset_index()
summ.round(3).to_csv(RES / "test_summary.csv", index=False)
pd.concat(preds).to_csv(RES / "test_predictions.csv", index=False, float_format="%.3f")

# ---------------------------------------------------------------- comparison with LightGBM (same test days)
lgb = pd.read_csv(C.MODEL_DIR / "results" / "test_metrics_by_horizon.csv")
lgb = lgb[(lgb.features == "AR+calendar+weather") & lgb.model.isin(["LightGBM", "Climatology", "Persistence"])]
real = pd.read_csv(C.MODEL_DIR / "results" / "realistic_weather_eval.csv")
real = real[real.weather_input == "NWP forecast"].assign(model="LightGBM")
rows = []
for target in TARGETS:
    for mdl in ["LightGBM", "Climatology", "Persistence"]:
        g = lgb[(lgb.target == target) & (lgb.model == mdl)]
        rows.append({"target": target, "model": mdl, "MAE_oracle_h1-15": g.MAE.mean(), "R2_oracle_h1-15": g.R2.mean(),
                     "cat_acc_oracle_h1-15": g.cat_accuracy.mean(),
                     "MAE_nwp_h1-7": real[(real.target == target)].MAE.mean() if mdl == "LightGBM" else np.nan})
    for mdl in ["SARIMAX", "N-HiTS"]:
        o = by_h[(by_h.target == target) & (by_h.model == mdl) & (by_h.weather == "oracle")]
        n = by_h[(by_h.target == target) & (by_h.model == mdl) & (by_h.weather == "nwp")]
        rows.append({"target": target, "model": mdl, "MAE_oracle_h1-15": o.MAE.mean(), "R2_oracle_h1-15": o.R2.mean(),
                     "cat_acc_oracle_h1-15": o.cat_accuracy.mean(), "MAE_nwp_h1-7": n.MAE.mean()})
cmp_ = pd.DataFrame(rows).round(3)
cmp_.to_csv(RES / "comparison_with_lightgbm.csv", index=False)
print(tune.drop(columns="_p").round(2).to_string(index=False))
print(cmp_.to_string(index=False))
seed_rows = summ[summ.model.str.startswith("N-HiTS")]
print(seed_rows[["target", "model", "weather", "MAE"]].to_string(index=False))
