"""Phase 10: 2-year monthly trend outlook (2027-2028) for Vadodara / Bhayli.

Not an AQI forecast. For each long monthly series (pollution and its drivers) we fit

    y(month) = level + month-of-year effect + slope * years        (OLS, HAC errors)

and project 24 months ahead with an 80 % prediction interval.

Trend rule (tested, not assumed): the slope is kept only if it is significant
(p < 0.05) AND it beats the no-trend baseline in a backtest (fit to Dec 2024,
predict Jan 2025 -> last month). The no-trend baseline is the standard seasonal
naive forecast: the latest 12 months repeated, with an 80 % band from past
year-over-year changes. A series without a tested trend is projected that way ("flat").

Ground-scale outlook: if no pollution series shows a tested trend, 2027-28 is
expected to repeat the 2026 seasonal pattern measured by CPCB at Bapunagar,
with a year-to-year band per calendar month taken from CAMS PM2.5 2022-26.

Run:     python 10_trend_outlook/build_trend_outlook.py
Outputs: 10_trend_outlook/outputs/trend_outlook.json (dashboard), trend_summary.csv,
         monthly_projection.csv, ground_outlook.csv, figures/trend_outlook.png
"""
import sys, json, warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import config as C
from common.ground import load_daily as ground_daily
from common.aqi import aqi_category

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"; OUT.mkdir(exist_ok=True)
FIG = HERE / "figures"; FIG.mkdir(exist_ok=True)
START, END = pd.Timestamp("2027-01-01"), pd.Timestamp("2028-12-01")
BACKTEST_SPLIT = pd.Timestamp("2024-12-31")
COVID = (pd.Timestamp("2020-03-01"), pd.Timestamp("2020-06-30"))  # lockdown months excluded from fits

team = pd.read_csv(C.TEAM_PACK / "vadodara_daily_2017_2026.csv", parse_dates=["date"], index_col="date")
cams = pd.read_csv(C.PROCESSED / "daily_bhayli.csv", parse_dates=["date"], index_col="date")
_act = pd.read_csv(C.DRIVERS_DIR / "tables" / "active_rera_projects_monthly.csv", index_col=0, parse_dates=True)
bhayli_rera = _act["active_bhayli_391410"]

# name: (daily series, monthly aggregation, group, label, unit, min days per month)
SERIES = {
    "cams_aqi":      (cams.aqi, "mean", "pollution", "CAMS AQI (model scale, ozone-led)", "AQI", 10),
    "cams_pm2_5":    (cams.pm2_5, "mean", "pollution", "CAMS PM2.5 (model scale)", "µg/m³", 10),
    "merra2_aod":    (team.merra2_aod_550, "mean", "pollution", "Aerosol optical depth (MERRA-2)", "AOD", 10),
    "s5p_no2":       (team.s5p_no2_umol_m2, "mean", "pollution", "NO₂ column, traffic/combustion (Sentinel-5P)", "µmol/m²", 10),
    "ahmedabad_aqi": (team.ahmedabad_bulletin_aqi, "mean", "regional", "Ahmedabad CPCB bulletin AQI (regional reference)", "AQI", 10),
    "veh_regs":      (team.veh_new_regs_total_month, "first", "driver", "New vehicle registrations, Vadodara RTO", "per month", 1),
    "veh_ev":        (team.veh_new_regs_ev_month, "first", "driver", "New electric vehicles, Vadodara RTO", "per month", 1),
    "rera_active":   (team.rera_active_projects, "mean", "driver", "Active GujRERA construction projects, Vadodara", "projects", 10),
    "rera_bhayli":   (bhayli_rera, "mean", "driver", "Active GujRERA projects in Bhayli (PIN 391410)", "projects", 1),
    "built_share":   (team.dw_built_share * 100, "mean", "driver", "Built-up land share, Vadodara box", "%", 10),
    "tree_share":    (team.dw_trees_share * 100, "mean", "driver", "Tree cover share, Vadodara box", "%", 10),
    "nightlight":    (team.viirs_nightlight_month, "first", "driver", "Night-time lights (VIIRS), urban activity", "nW/cm²/sr", 1),
    "temp":          (team.temp_mean_c, "mean", "weather", "Mean temperature (ERA5)", "°C", 20),
    "rain":          (team.rain_mm, "sum", "weather", "Rainfall (ERA5)", "mm/month", 25),
    "wind":          (team.wind_mean_kmh, "mean", "weather", "Mean wind speed (ERA5)", "km/h", 20),
}


def monthly(s, how, min_days):
    s = s.dropna()
    g = s.resample("MS")
    m = getattr(g, how)()
    return m[g.count() >= min_days].dropna()


def design(idx, t0):
    X = pd.DataFrame({f"m{k}": (idx.month == k).astype(float) for k in range(2, 13)}, index=idx)
    X.insert(0, "const", 1.0)
    X["t"] = (idx - t0).days / 365.25
    return X


def fit(m, t0):
    fit_idx = m.index[(m.index < COVID[0]) | (m.index > COVID[1])]
    return sm.OLS(m.loc[fit_idx].values, design(fit_idx, t0)).fit(cov_type="HAC", cov_kwds={"maxlags": 6})


def predict(res, idx, t0, alpha=0.2):
    p = res.get_prediction(design(idx, t0)).summary_frame(alpha=alpha)
    return p["mean"].values, p["obs_ci_lower"].values, p["obs_ci_upper"].values


def seasonal_naive(m, idx):
    """No-trend baseline: each future month repeats the same month of the latest 12 months
    (mean of the last 3 years for a month missing there). 80 % band from past year-over-year changes."""
    last = m[m.index > m.index[-1] - pd.DateOffset(months=12)]
    recent = m[m.index > m.index[-1] - pd.DateOffset(months=36)]
    by_last, by_recent = last.groupby(last.index.month).mean(), recent.groupby(recent.index.month).mean()
    mean = np.array([by_last.get(d.month, by_recent.get(d.month, m.mean())) for d in idx], dtype=float)
    yoy = (m - m.shift(12, freq="MS")).dropna()
    yoy = yoy[(yoy.index < COVID[0]) | (yoy.index > COVID[1] + pd.DateOffset(months=12))]
    q10, q90 = (yoy.quantile([0.1, 0.9]).values if len(yoy) >= 12 else (0.0, 0.0))
    return mean, mean + q10, mean + q90


rows, proj, hist = [], [], {}
future = pd.date_range(START, END, freq="MS")
for name, (s, how, group, label, unit, mind) in SERIES.items():
    m = monthly(s, how, mind)
    t0 = m.index[0]
    full = fit(m, t0)
    slope, p = full.params["t"], full.pvalues["t"]
    # backtest: does the slope help when predicting 2025-26 from data up to 2024?
    tr, te = m[m.index <= BACKTEST_SPLIT], m[m.index > BACKTEST_SPLIT]
    bt = {}
    if len(tr) >= 24 and len(te) >= 6:
        bt["trend"] = float(np.mean(np.abs(te.values - predict(fit(tr, t0), te.index, t0)[0])))
        bt["flat"] = float(np.mean(np.abs(te.values - seasonal_naive(tr, te.index)[0])))
    use_trend = bool(p < 0.05 and (not bt or bt["trend"] < bt["flat"]))
    mean, lo, hi = predict(full, future, t0) if use_trend else seasonal_naive(m, future)
    base_2026 = m[m.index.year == 2026]
    rows.append({
        "series": name, "group": group, "label": label, "unit": unit,
        "start": str(m.index[0].date())[:7], "end": str(m.index[-1].date())[:7], "months": len(m),
        "slope_per_year": round(float(slope), 4), "slope_pct_per_year": round(float(100 * slope / m.mean()), 2),
        "p_value": round(float(p), 4), "backtest_mae_trend": round(bt.get("trend", np.nan), 4),
        "backtest_mae_flat": round(bt.get("flat", np.nan), 4), "projection": "trend" if use_trend else "flat (latest year repeated)",
        "mean_2026": round(float(base_2026.mean()), 3) if len(base_2026) else None,
        "mean_2027": round(float(mean[:12].mean()), 3), "mean_2028": round(float(mean[12:].mean()), 3),
        "direction": (("rising" if slope > 0 else "falling") if use_trend else
                      f"long-term {'rise' if slope > 0 else 'fall'}, not projected (failed 2025-26 test)" if p < 0.05 else "no clear trend"),
    })
    for d, a, b, c in zip(future, mean, lo, hi):
        proj.append({"series": name, "month": str(d.date())[:7], "mean": a, "low80": b, "high80": c})
    hist[name] = m

summary = pd.DataFrame(rows)
proj = pd.DataFrame(proj)
summary.to_csv(OUT / "trend_summary.csv", index=False)
proj.round(4).to_csv(OUT / "monthly_projection.csv", index=False)

# ------------------------------------------------------------- ground-scale outlook (CPCB Bapunagar)
# No pollution series passed the trend test, so the expected pattern for 2027-28 is the
# 2026 seasonal pattern measured at Bapunagar. Year-to-year variation per calendar month is
# taken from CAMS PM2.5 2022-26 (coefficient of variation of that month across years).
g = ground_daily()
cnt = g.aqi.resample("MS").count()
gm = g.aqi.resample("MS").mean()[cnt >= 10]
gpm = g.pm2_5.resample("MS").mean()[g.pm2_5.resample("MS").count() >= 10]
cp = hist["cams_pm2_5"]
cv = cp.groupby(cp.index.month).agg(lambda v: v.std() / v.mean())
ground_rows = []
for y in (2027, 2028):
    for mm in range(1, 13):
        b = gm.get(pd.Timestamp(f"2026-{mm:02d}-01"), np.nan)
        bp = gpm.get(pd.Timestamp(f"2026-{mm:02d}-01"), np.nan)
        k = float(cv.get(mm, np.nan))
        ground_rows.append({"month": f"{y}-{mm:02d}", "ground_aqi_2026": b, "aqi_expected": b, "aqi_low": b * (1 - k), "aqi_high": b * (1 + k),
                            "ground_pm2_5_2026": bp, "pm2_5_low": bp * (1 - k), "pm2_5_high": bp * (1 + k),
                            "year_to_year_variation_pct": 100 * k,
                            "note": "" if np.isfinite(b) else f"no 2026 ground baseline ({int(cnt.get(pd.Timestamp(f'2026-{mm:02d}-01'), 0))} days measured)"})
gout = pd.DataFrame(ground_rows)
gout["category_expected"] = aqi_category(gout.aqi_expected).values
gout["category_high"] = aqi_category(gout.aqi_high).values
gout.round(1).to_csv(OUT / "ground_outlook.csv", index=False)

# ------------------------------------------------------------- dashboard JSON
def jclean(v):
    return None if v is None or (isinstance(v, float) and not np.isfinite(v)) else v

payload = {
    "generated": pd.Timestamp.today().strftime("%Y-%m-%d"),
    "horizon": [str(START.date())[:7], str(END.date())[:7]],
    "method": "Monthly OLS: level + month-of-year + linear slope (HAC errors). The slope is used only if p < 0.05 and it beats the seasonal-naive baseline (latest 12 months repeated) in a 2025-26 backtest; otherwise the latest year is repeated. 80 % ranges.",
    "summary": [{k: jclean(v) for k, v in r.items()} for r in summary.to_dict("records")],
    "series": {name: {
        "history": [{"month": str(d.date())[:7], "value": round(float(v), 4)} for d, v in hist[name].items()],
        "projection": [{k: (round(float(v), 4) if k != "month" else v) for k, v in r.items() if k != "series"}
                       for r in proj[proj.series == name].to_dict("records")],
    } for name in SERIES},
    "ground_outlook": [{k: jclean(round(v, 1) if isinstance(v, float) else v) for k, v in r.items()} for r in gout.to_dict("records")],
}
(OUT / "trend_outlook.json").write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")

# ------------------------------------------------------------- figure
show = ["cams_pm2_5", "merra2_aod", "veh_regs", "rera_bhayli", "built_share", "ahmedabad_aqi"]
fig, axes = plt.subplots(3, 2, figsize=(14, 11))
for ax, name in zip(axes.flat, show):
    h, p = hist[name], proj[proj.series == name]
    pdates = pd.to_datetime(p.month)
    ax.plot(h.index, h.values, color="#111418", lw=1.2, label="observed (monthly)")
    ax.fill_between(pdates, p.low80, p.high80, color="#0057ff", alpha=.15, label="80 % range")
    ax.plot(pdates, p["mean"], color="#0057ff", lw=2, label="projection 2027-28")
    r = summary.set_index("series").loc[name]
    ax.set_title(f"{SERIES[name][3]}\n{r.direction}: {r.slope_pct_per_year:+.1f} %/yr (p={r.p_value:.3f}), projected {r.projection}", fontsize=9)
    ax.set_ylabel(SERIES[name][4])
axes.flat[0].legend(fontsize=8)
fig.tight_layout(); fig.savefig(FIG / "trend_outlook.png", dpi=120); plt.close(fig)

print(summary[["series", "months", "slope_pct_per_year", "p_value", "backtest_mae_trend", "backtest_mae_flat", "projection", "mean_2026", "mean_2027", "mean_2028"]].to_string(index=False))
print(gout[["month", "aqi_expected", "aqi_low", "aqi_high", "category_expected", "category_high", "note"]].round(0).head(12).to_string(index=False))
