"""Query tools over the project's own data, for the assistant (read-only).

* query_survey      - counts / percentages / cross-tabs over the 372 anonymised survey responses
* query_timeseries  - daily, monthly or yearly values from CPCB ground data (2026) or CAMS + ERA5 (2022-26)
* get_table         - one of the project's result tables (drivers, models, outlook), by name

Every answer carries its source and sample size so the model can state them.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SURVEY = ROOT / "11_ground_survey" / "tables" / "responses_anonymised.csv"
CAMS = ROOT / "data" / "processed" / "daily_bhayli.csv"
MAX_ROWS = 60

SURVEY_COLS = {
    "zone": "area (grouped from the written locality)", "age": "age group", "household": "household size", "floor": "floor",
    "years_here": "years living here", "two_wheelers": "two-wheelers owned", "four_wheelers": "four-wheelers owned",
    "dist_road": "distance to main road", "dist_construction": "distance to construction site", "dist_industry": "distance to industrial area",
    "rating_before": "air rating a few years ago", "rating_now": "air rating now", "freq_dust": "how often dust is noticed",
    "freq_smoke": "how often smoke is noticed", "freq_burning": "how often garbage burning is noticed",
    "sources": "perceived pollution sources (multi-select)", "time_of_day": "worst time of day", "festivals": "festivals that raise pollution (multi-select)",
    "traffic_change": "traffic vs 2-3 years ago", "pm25_aware": "heard of PM2.5", "aqi_aware": "familiarity with AQI",
    "eff_comfort": "effect on comfort at home", "eff_outdoor": "effect on outdoor activities", "eff_windows": "effect on keeping windows closed",
    "dust_settles": "how soon dust re-settles", "health": "health problems (multi-select)", "measures": "protective measures (multi-select)",
    "greenery": "greenery near home", "best_action": "most helpful action", "respiratory": "any respiratory symptom (derived yes/no)",
    "now_bad": "rates air bad/very bad now (derived yes/no)",
}
MULTI = {"sources", "festivals", "health", "measures"}

GROUND_VARS = ["aqi", "pm2_5", "pm10", "no2", "so2", "co_8h", "o3_8h", "temperature", "relativehumidity", "wind_speed"]
CAMS_VARS = ["aqi", "pm2_5", "pm10", "no2", "so2", "co_8h", "o3_8h", "dust", "aerosol_optical_depth"]
WEATHER_VARS = ["temp_mean", "temp_max", "temp_min", "rh_mean", "precip_sum", "wind_mean", "wind_max", "pressure_mean", "cloud_mean", "radiation_sum"]

TABLES = {  # name: (path, description)
    "vehicle_registrations_by_fuel": ("09_drivers_and_hotspots/tables/vehicle_registrations_by_fuel_annualised.csv", "New vehicles per year by fuel, Vadodara RTO GJ6 (2026 annualised)"),
    "vehicle_fuel_share": ("09_drivers_and_hotspots/tables/vehicle_fuel_share_pct.csv", "Share of new vehicles by fuel, % per year"),
    "rera_projects_by_area": ("09_drivers_and_hotspots/tables/rera_projects_by_area_user_file.csv", "GujRERA projects by area (team file, 770 projects)"),
    "rera_active_monthly": ("09_drivers_and_hotspots/tables/active_rera_projects_monthly.csv", "Active GujRERA projects per month, city and Bhayli PIN 391410, 2017-2026"),
    "land_cover_yearly": ("09_drivers_and_hotspots/tables/dynamic_world_shares_pct.csv", "Land-cover shares (built, trees, crops, ...) per year, Vadodara box"),
    "ndvi_nightlights_yearly": ("09_drivers_and_hotspots/tables/ndvi_nightlights_yearly.csv", "Dry-season greenness (NDVI) and night lights per year"),
    "fires_by_year": ("09_drivers_and_hotspots/tables/fires_near_bhayli_by_year.csv", "ISRO Bhuvan fire detections within 10/25/100 km of Bhayli per year"),
    "vmc_tenders": ("09_drivers_and_hotspots/tables/vmc_tenders_by_year_category.csv", "VMC awarded tenders by financial year and category"),
    "industrial_sites": ("09_drivers_and_hotspots/tables/industrial_areas_by_distance.csv", "Industrial sites (OpenStreetMap) by distance from Bhayli, km"),
    "ground_diurnal_profile": ("09_drivers_and_hotspots/tables/ground_diurnal_profile.csv", "CPCB Bapunagar 2026 average by hour of day (PM10, PM2.5, CO, NO2)"),
    "ground_monthly_signature": ("09_drivers_and_hotspots/tables/ground_monthly_signature.csv", "CPCB Bapunagar 2026 monthly means and PM10/PM2.5 ratio"),
    "driver_feature_tests": ("09_drivers_and_hotspots/tables/driver_feature_tests_summary.csv", "Did construction/vehicles/NDVI/fires improve the forecast? (MAE with and without)"),
    "stage1_model_results": ("05_modeling/results/test_summary.csv", "Stage-1 forecast models on the 2026 test (CAMS scale): MAE, R2, category accuracy"),
    "timeseries_model_results": ("05_modeling/results/ts_models/comparison_with_lightgbm.csv", "SARIMAX and N-HiTS vs LightGBM on the 2026 test"),
    "calibrated_forecast_accuracy": ("08_calibrated_forecast/results/latency_0d/aqi_realistic_nwp_eval.csv", "Delivered (CPCB-calibrated) forecast error by days ahead, real weather forecasts"),
    "trend_summary": ("10_trend_outlook/outputs/trend_summary.csv", "Long-term trends 2017-2026 per series and whether they're projected"),
    "outlook_2027_2028": ("10_trend_outlook/outputs/ground_outlook.csv", "Expected monthly CPCB AQI for 2027-28 with year-to-year range"),
    "cams_monthly_means": ("03_eda/tables/monthly_means.csv", "CAMS 2022-26 average by calendar month"),
    "cams_annual_means": ("03_eda/tables/annual_means.csv", "CAMS average by year"),
}

TOOLS = [
    {"type": "function", "function": {"name": "query_survey",
        "description": "Query the household survey (Vasna-Bhayli, 8-9 Dec 2026, 372 homes, anonymised). Returns counts and % for one question, "
                       "optionally split by another question (cross-tab with chi-square p-value) and/or filtered to one answer of a third question. "
                       "Multi-select questions count each ticked option. Questions: " + "; ".join(f"{k} = {v}" for k, v in SURVEY_COLS.items()),
        "parameters": {"type": "object", "properties": {
            "question": {"type": "string", "enum": list(SURVEY_COLS)},
            "group_by": {"type": "string", "enum": list(SURVEY_COLS), "description": "Optional: split results by this question"},
            "filter_question": {"type": "string", "enum": list(SURVEY_COLS), "description": "Optional: keep only respondents whose answer to this question..."},
            "filter_answer": {"type": "string", "description": "...equals (or, for multi-select, includes) this answer"}},
            "required": ["question"]}}},
    {"type": "function", "function": {"name": "query_timeseries",
        "description": "Historical daily data aggregated by day, month or year. dataset 'cpcb_ground' = measured CPCB Bapunagar station, Jan-Dec 2026, "
                       f"variables {GROUND_VARS}. dataset 'cams_model' = CAMS model at Bhayli 2022-08 to 2026-12 (model scale; AQI is ozone-led), variables {CAMS_VARS}. "
                       f"dataset 'weather' = ERA5 at Bhayli 2022-08 to 2026-12, variables {WEATHER_VARS}. Units: ug/m3, CO mg/m3, temperature C, rain mm, wind m/s.",
        "parameters": {"type": "object", "properties": {
            "dataset": {"type": "string", "enum": ["cpcb_ground", "cams_model", "weather"]},
            "variable": {"type": "string"},
            "start": {"type": "string", "description": "YYYY-MM-DD (optional)"},
            "end": {"type": "string", "description": "YYYY-MM-DD (optional)"},
            "freq": {"type": "string", "enum": ["day", "month", "year"], "description": "Default month"},
            "stat": {"type": "string", "enum": ["mean", "max", "min", "sum"], "description": "Default mean"}},
            "required": ["dataset", "variable"]}}},
    {"type": "function", "function": {"name": "get_table",
        "description": "Get one of the project's result tables. Names: " + "; ".join(f"{k} = {v[1]}" for k, v in TABLES.items()),
        "parameters": {"type": "object", "properties": {"name": {"type": "string", "enum": list(TABLES)}}, "required": ["name"]}}},
]
LABELS = {"query_survey": "Survey data", "query_timeseries": "Historical data", "get_table": "Project tables"}


def _chi2_p(ct: pd.DataFrame) -> float | None:
    try:
        from scipy.stats import chi2_contingency
        return round(float(chi2_contingency(ct)[1]), 4)
    except Exception:
        return None


def query_survey(question, group_by=None, filter_question=None, filter_answer=None):
    if question not in SURVEY_COLS or (group_by and group_by not in SURVEY_COLS) or (filter_question and filter_question not in SURVEY_COLS):
        return {"error": f"Unknown question. Use one of {list(SURVEY_COLS)}"}
    d = pd.read_csv(SURVEY)
    note = []
    if filter_question and filter_answer:
        col = d[filter_question].fillna("").astype(str)
        if filter_question in MULTI:
            mask = col.str.split(";").apply(lambda xs: any(x.strip().lower() == filter_answer.strip().lower() for x in xs))
        else:
            mask = col.str.strip().str.lower() == filter_answer.strip().lower()
        if not mask.any():
            return {"error": f"No respondent answered '{filter_answer}' to {filter_question}.",
                    "valid_answers": sorted(set(col.str.split(";").explode().str.strip()) - {""})[:30]}
        d = d[mask]
        note.append(f"filtered to {filter_question} = {filter_answer}")
    n = len(d)

    def expand(frame, c):
        s = frame[[c] + ([group_by] if group_by else [])].copy()
        if c in MULTI:
            s[c] = s[c].fillna("").str.split(";")
            s = s.explode(c).reset_index(drop=True)
            s[c] = s[c].str.strip()
            s = s[s[c] != ""]
        return s

    s = expand(d, question)
    out = {"source": "Household survey, Vasna-Bhayli, 8-9 Dec 2026 (anonymised)", "question": SURVEY_COLS[question],
           "respondents": n, "notes": note + (["multi-select: % of respondents ticking each option"] if question in MULTI else [])}
    if not group_by:
        v = s[question].value_counts()
        out["answers"] = [{"answer": k, "n": int(c), "pct": round(100 * c / n, 1)} for k, c in v.items() if c >= 1][:MAX_ROWS]
        return out
    if group_by in MULTI:  # respondent-level membership for a multi-select grouping
        rows = []
        for g in d[group_by].fillna("").str.split(";").explode().str.strip().value_counts().index:
            if not g:
                continue
            sub = d[d[group_by].fillna("").str.split(";").apply(lambda xs: g in [x.strip() for x in xs])]
            v = expand(sub, question)[question].value_counts()
            rows.append({"group": g, "n": len(sub), "answers": {k: round(100 * c / len(sub), 1) for k, c in v.items()}})
        out["by_group"] = rows
        out["notes"].append("group_by is multi-select: groups overlap; no significance test")
        return out
    sizes = d[group_by].value_counts()
    ct = pd.crosstab(s[group_by], s[question])
    out["by_group"] = [{"group": g, "n": int(sizes.get(g, 0)), "answers": {k: round(100 * c / max(1, sizes.get(g, 0)), 1) for k, c in ct.loc[g].items() if c}}
                       for g in ct.index]
    if question not in MULTI:
        p = _chi2_p(ct)
        out["chi_square_p"] = p
        out["notes"].append("p < 0.05 = association unlikely to be chance; small groups (n < 30) are unreliable")
    return out


def _ground():
    import app  # the dashboard's archive + live-feed merge (lazy import: app imports this module)
    g = app.ground_daily()
    full = pd.read_csv(ROOT / "data" / "processed" / "ground_bapunagar_daily.csv", parse_dates=["date"]).set_index("date")
    extra = [c for c in GROUND_VARS if c not in g.columns and c in full.columns]
    return g.join(full[extra], how="left")


def query_timeseries(dataset, variable, start=None, end=None, freq="month", stat="mean"):
    allowed = {"cpcb_ground": GROUND_VARS, "cams_model": CAMS_VARS, "weather": WEATHER_VARS}.get(dataset)
    if allowed is None or variable not in allowed:
        return {"error": f"Unknown dataset/variable. Use {dataset} with one of {allowed}" if allowed else "Unknown dataset"}
    if dataset == "cpcb_ground":
        s, src = _ground()[variable], "CPCB Bapunagar CAAQMS, measured (archive + live feed)"
    else:
        s = pd.read_csv(CAMS, parse_dates=["date"], index_col="date")[variable]
        src = "CAMS atmospheric model at Bhayli (model scale)" if dataset == "cams_model" else "ERA5 reanalysis weather at Bhayli"
    s = pd.to_numeric(s, errors="coerce").dropna()
    try:
        if start: s = s[s.index >= pd.Timestamp(start)]
        if end: s = s[s.index <= pd.Timestamp(end)]
    except (ValueError, TypeError):
        return {"error": "start/end must be YYYY-MM-DD"}
    if s.empty:
        return {"error": "No data in that range.", "available": [str(_ground().index.min().date()) if dataset == "cpcb_ground" else "2022-08-05", "latest"]}
    stat = stat if stat in ("mean", "max", "min", "sum") else "mean"
    if freq in ("month", "year"):
        g = s.resample("MS" if freq == "month" else "YS")
        agg, cnt = getattr(g, stat)(), g.count()
        rows = [{"period": d.strftime("%Y-%m" if freq == "month" else "%Y"), stat: round(float(v), 2), "days": int(cnt[d])} for d, v in agg.items() if cnt[d] > 0]
    else:
        rows = [{"date": d.strftime("%Y-%m-%d"), variable: round(float(v), 2)} for d, v in s.items()]
    trimmed = len(rows) > MAX_ROWS
    return {"source": src, "variable": variable, "freq": freq, "stat": stat, "period": [str(s.index.min().date()), str(s.index.max().date())],
            "overall": {"mean": round(float(s.mean()), 2), "max": round(float(s.max()), 2), "max_date": str(s.idxmax().date()), "min": round(float(s.min()), 2), "days": int(len(s))},
            "rows": rows[-MAX_ROWS:], "note": f"showing the last {MAX_ROWS} of {len(rows)} rows; narrow the dates or use a coarser freq" if trimmed else ""}


def get_table(name):
    if name not in TABLES:
        return {"error": f"Unknown table. Use one of {list(TABLES)}"}
    path, desc = TABLES[name]
    t = pd.read_csv(ROOT / path)
    t = t.rename(columns={"Unnamed: 0": "month"})
    if name == "rera_active_monthly":  # 120 months: keep January and the latest month of each year
        t["month"] = pd.to_datetime(t["month"]).dt.strftime("%Y-%m")
        t = t[t["month"].str.endswith("-01") | (t.index == len(t) - 1)]
    t = t.replace({np.nan: None})
    return {"source": desc, "file": path, "rows": t.head(MAX_ROWS).round(3).to_dict("records"), "total_rows": int(len(t))}


def run(name, args):
    if name == "query_survey":
        return query_survey(args.get("question"), args.get("group_by"), args.get("filter_question"), args.get("filter_answer"))
    if name == "query_timeseries":
        return query_timeseries(args.get("dataset"), args.get("variable"), args.get("start"), args.get("end"), args.get("freq", "month"), args.get("stat", "mean"))
    if name == "get_table":
        return get_table(args.get("name"))
    return None
