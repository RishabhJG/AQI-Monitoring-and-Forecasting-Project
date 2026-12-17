"""KHJ230 dashboard API.

Serves the static dashboard (../web) and a read-only JSON API over the
backend pipeline's output files. Nothing outside frontend_dashboard_ui/ is
ever written: backend files are opened for reading only, and live API data
is held in memory. /api/chat relays questions to OpenRouter (free models only,
key from OPENROUTER_API_KEY in the project's .env; see assistant.py).

Run from the project root or anywhere:
    python frontend_dashboard_ui/run_dashboard.py
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

UI = Path(__file__).resolve().parents[1]
ROOT = UI.parent                      # the KHJ230 project (backend)
sys.path.insert(0, str(UI / "server"))
import catalog  # noqa: E402
import assistant  # noqa: E402

WEB = UI / "web"
SOURCES_FILE = UI / "config" / "sources.json"
DEMO_KEY = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"  # public demo key from data.gov.in docs
# data.gov.in stalls requests that carry the default python-requests User-Agent; identify the client like the backend does
HEADERS = {"User-Agent": "aqi-research-pipeline/1.0 (KHJ230 dashboard)"}

P = {
    "forecast": ROOT / "06_forecast" / "outputs" / "latest_forecast.csv",
    "forecast_png": ROOT / "06_forecast" / "outputs",
    "cams_daily": ROOT / "data" / "processed" / "daily_bhayli.csv",
    "ground_daily": ROOT / "data" / "processed" / "ground_bapunagar_daily.csv",
    "live_log": ROOT / "data" / "raw" / "ground_cpcb_live" / "vadodara_snapshots.csv",
    "stage1_real": ROOT / "05_modeling" / "results" / "realistic_weather_eval.csv",
    "stage1_test": ROOT / "05_modeling" / "results" / "test_summary.csv",
    "calib": ROOT / "08_calibrated_forecast" / "results",
    "drivers": ROOT / "09_drivers_and_hotspots" / "tables",
    "eda_tables": ROOT / "03_eda" / "tables",
    "ground_val": ROOT / "07_ground_truth_validation" / "tables",
    "outlook": ROOT / "10_trend_outlook" / "outputs" / "trend_outlook.json",
    "survey": ROOT / "11_ground_survey" / "outputs" / "survey_summary.json",
    "remedies": ROOT / "12_remedies" / "remedies.json",
}


def load_env_file(path: Path):
    """Read KEY=VALUE lines from the project's .env (no override of real environment variables)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env_file(ROOT / ".env")
FIG_DIRS = {
    "eda": ROOT / "03_eda" / "figures",
    "validation": ROOT / "07_ground_truth_validation" / "figures",
    "drivers": ROOT / "09_drivers_and_hotspots" / "figures",
}

# CPCB breakpoints (sub-index -> concentration inverse for PM2.5), mirrors common/aqi.py
PM25_BP = [(0, 30, 0, 50), (30, 60, 50, 100), (60, 90, 100, 200), (90, 120, 200, 300), (120, 250, 300, 400), (250, 380, 400, 500)]
CATS = [(50, "Good"), (100, "Satisfactory"), (200, "Moderate"), (300, "Poor"), (400, "Very Poor"), (10 ** 9, "Severe")]

app = FastAPI(title="KHJ230 AQI dashboard", docs_url="/api/docs", redoc_url=None)


@app.middleware("http")
async def revalidate_static(request: Request, call_next):
    """Make browsers re-check the page, CSS and JS on every load (cheap 304 if unchanged),
    so a deploy is never shown as new HTML with a stale cached stylesheet."""
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.endswith((".html", ".css", ".js")):
        response.headers["Cache-Control"] = "no-cache"
    return response


# ------------------------------------------------------------------ helpers
def clean(v):
    if v is None:
        return None
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if hasattr(v, "item"):
        v = v.item()
        return clean(v)
    return v


def records(df: pd.DataFrame) -> list[dict]:
    return [{k: clean(v) for k, v in r.items()} for r in df.to_dict("records")]


def mtime(path: Path) -> str | None:
    return datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="minutes") if path.exists() else None


def need(path: Path):
    if not path.exists():
        raise HTTPException(503, f"Backend output not found: {path.relative_to(ROOT)}. Run the pipeline first.")


def category(aqi):
    if aqi is None:
        return None
    for lim, name in CATS:
        if aqi <= lim:
            return name


def pm25_from_si(si):
    for c_lo, c_hi, i_lo, i_hi in PM25_BP:
        if i_lo <= si <= i_hi:
            return c_lo + (si - i_lo) * (c_hi - c_lo) / (i_hi - i_lo)
    return None


def load_sources() -> list[dict]:
    return json.loads(SOURCES_FILE.read_text(encoding="utf-8"))["sources"]


def ground_daily() -> pd.DataFrame:
    """Archive daily AQI + logged live snapshots (latest per window-midpoint day), like common/ground.combined_daily."""
    need(P["ground_daily"])
    g = pd.read_csv(P["ground_daily"], parse_dates=["date"]).set_index("date")
    g = g[["aqi", "pm2_5", "pm10", "co_8h", "prominent_pollutant", "aqi_category"]].copy()
    g["source"] = "archive"
    if P["live_log"].exists():
        s = pd.read_csv(P["live_log"])
        s["last_update"] = pd.to_datetime(s.last_update, format="%d-%m-%Y %H:%M:%S", errors="coerce")
        s["subindex_avg"] = pd.to_numeric(s.subindex_avg, errors="coerce")
        w = s.pivot_table(index="last_update", columns="pollutant_id", values="subindex_avg", aggfunc="last")
        used = [c for c in ("PM10", "PM2.5", "NO2", "SO2", "CO", "OZONE", "NH3") if c in w]
        if used:
            live = pd.DataFrame(index=w.index)
            live["aqi"] = w[used].max(axis=1)
            live["prominent_pollutant"] = w[used].idxmax(axis=1).str.lower().str.replace(".", "_", regex=False)
            live["pm2_5"] = w["PM2.5"].map(lambda v: pm25_from_si(v) if pd.notna(v) else None) if "PM2.5" in w else None
            live["date"] = (live.index - pd.Timedelta(hours=12)).normalize()
            live = live.sort_index().groupby("date").last()
            live = live[~live.index.isin(g.dropna(subset=["aqi"]).index)]
            live["aqi_category"] = live.aqi.map(category)
            live["source"] = "live"
            g = pd.concat([g, live[["aqi", "pm2_5", "prominent_pollutant", "aqi_category", "source"]]])
    return g.sort_index()


# ------------------------------------------------------------------ API
@app.get("/api/overview")
def overview():
    files = {k: mtime(v) for k, v in P.items() if isinstance(v, Path) and v.suffix}
    return {
        "project": "KHJ230 · AI-Based Air Pollution Monitoring, Prediction & Environmental Remedy",
        "site": {"name": "Bhayli, Vadodara, Gujarat", "lat": 22.2905, "lon": 73.1270, "pin": "391410"},
        "station": {"name": "CPCB Bapunagar CAAQMS", "lat": 22.320153, "lon": 73.216285, "distance_km": 9.8},
        "files": files,
        "read_only": True,
    }


@app.get("/api/forecast")
def forecast():
    need(P["forecast"])
    f = pd.read_csv(P["forecast"])
    rows = records(f)
    g = ground_daily()
    hist = g.dropna(subset=["aqi"]).tail(45).reset_index()
    hist["date"] = hist["date"].dt.strftime("%Y-%m-%d")
    calib = rows[0]["calibration"] if rows else None
    # forecast skill essentials (deployed live-feed calibration, real weather forecasts)
    skill = []
    for lat in ("latency_0d", "latency_4d"):
        fp = P["calib"] / lat / "aqi_realistic_nwp_eval.csv"
        if fp.exists():
            d = pd.read_csv(fp)
            skill.append({"model": lat, "by_h": records(d[["h", "MOS_MAE_real_NWP", "MOS_cat_acc_real_NWP", "raw_stage1_MAE_real_NWP"]])})
    lastrow = hist.iloc[-1] if len(hist) else None
    latest = None
    if lastrow is not None:
        latest = {"aqi": clean(lastrow.aqi), "category": lastrow.aqi_category, "source": lastrow.source, "date": lastrow.date}
        if lastrow.source == "live":
            logged = latest_logged()
            latest["logged_at"] = logged["last_update"] if logged else None
    return {
        "latest": latest,
        "issued_from": str(pd.to_datetime(f.date.iloc[0]).date() - pd.Timedelta(days=1)) if len(f) else None,
        "generated_at": mtime(P["forecast"]),
        "calibration": calib,
        "days": rows,
        "history": records(hist[["date", "aqi", "pm2_5", "aqi_category", "prominent_pollutant", "source"]]),
        "skill": skill,
    }


_live_cache: dict = {}


def friendly_error(e: Exception) -> str:
    """Plain-language error without URLs (request URLs carry the API key)."""
    if isinstance(e, requests.Timeout):
        return "The source did not answer in time (timeout)."
    if isinstance(e, requests.ConnectionError):
        return "Could not connect to the source (no network or the server is down)."
    if isinstance(e, requests.HTTPError):
        code = e.response.status_code if e.response is not None else "?"
        return f"The source refused the request (HTTP {code}); check the API key."
    return str(e).split("http")[0].strip()[:160] or "Unexpected error reading the source."


def fetch_datagov(src: dict) -> dict:
    key = os.environ.get(src.get("api_key_env", ""), "") or DEMO_KEY
    r = requests.get(src["url"], params={"api-key": key, "format": "json", "limit": 100,
                                         "filters[city]": src.get("city_filter", "")}, headers=HEADERS, timeout=12)
    r.raise_for_status()
    recs = [x for x in r.json().get("records", []) if src.get("station_match", "") in x.get("station", "")]
    if not recs:
        raise RuntimeError("Feed returned no records for this station")
    pols = []
    for x in recs:
        try:
            avg = float(x.get("avg_value"))
        except (TypeError, ValueError):
            avg = None
        pols.append({"pollutant": x.get("pollutant_id"), "subindex_avg": avg,
                     "subindex_min": clean(pd.to_numeric(x.get("min_value"), errors="coerce")),
                     "subindex_max": clean(pd.to_numeric(x.get("max_value"), errors="coerce"))})
    valid = [p for p in pols if p["subindex_avg"] is not None]
    top = max(valid, key=lambda p: p["subindex_avg"]) if valid else None
    has_pm = any(p["pollutant"] in ("PM10", "PM2.5") for p in valid)
    aqi = top["subindex_avg"] if (top and len(valid) >= 3 and has_pm) else None
    return {"station": recs[0].get("station"), "last_update": recs[0].get("last_update"),
            "pollutants": pols, "aqi": aqi, "category": category(aqi),
            "prominent": top["pollutant"] if top else None, "key_type": "own" if os.environ.get(src.get("api_key_env", "")) else "demo"}


def latest_logged() -> dict | None:
    if not P["live_log"].exists():
        return None
    s = pd.read_csv(P["live_log"])
    if s.empty:
        return None
    last = s[s.last_update == s.last_update.iloc[-1]]
    pols = [{"pollutant": r.pollutant_id, "subindex_avg": clean(pd.to_numeric(r.subindex_avg, errors="coerce")),
             "subindex_min": clean(pd.to_numeric(r.subindex_min, errors="coerce")),
             "subindex_max": clean(pd.to_numeric(r.subindex_max, errors="coerce"))} for r in last.itertuples()]
    valid = [p for p in pols if p["subindex_avg"] is not None]
    top = max(valid, key=lambda p: p["subindex_avg"]) if valid else None
    aqi = top["subindex_avg"] if top else None
    return {"station": last.station.iloc[0], "last_update": last.last_update.iloc[0], "pollutants": pols,
            "aqi": aqi, "category": category(aqi), "prominent": top["pollutant"] if top else None,
            "snapshots_logged": int(s.last_update.nunique())}


@app.get("/api/live")
def live(refresh: bool = False):
    out = []
    for src in load_sources():
        item = {k: src.get(k) for k in ("id", "name", "provider", "station", "type", "enabled", "lat", "lon", "note")}
        if not src.get("enabled"):
            item["status"] = "not_configured"
        elif src["type"] == "datagov_aqi":
            cached = _live_cache.get(src["id"])
            if refresh or not cached or time.time() - cached["t"] > 600:
                try:
                    _live_cache[src["id"]] = {"t": time.time(), "data": fetch_datagov(src), "error": None}
                except Exception as e:  # offline / throttled: fall back to the backend's logged snapshot
                    _live_cache[src["id"]] = {"t": time.time(), "data": None, "error": friendly_error(e)}
            c = _live_cache[src["id"]]
            if c["data"]:
                item.update(status="live", fetched_at=datetime.fromtimestamp(c["t"]).isoformat(timespec="seconds"), reading=c["data"])
            else:
                logged = latest_logged()
                item.update(status="fallback" if logged else "unavailable", error=c["error"], reading=logged)
        elif src["type"] == "backend_archive":
            g = ground_daily()
            arch = g[g.source == "archive"].dropna(subset=["aqi"])
            last30 = arch.tail(30).reset_index()
            last30["date"] = last30["date"].dt.strftime("%Y-%m-%d")
            item.update(status="archive", last_date=last30.date.iloc[-1] if len(last30) else None,
                        days=records(last30[["date", "aqi", "pm2_5", "pm10", "co_8h", "prominent_pollutant", "aqi_category"]]))
        elif src["type"] == "generic_json":
            try:
                key = os.environ.get(src.get("api_key_env", ""), "")
                r = requests.get(src["url"], headers={**HEADERS, **({"Authorization": f"Bearer {key}"} if key else {})}, timeout=12)
                r.raise_for_status()
                data, fm = r.json(), src.get("field_map", {})
                rows = data if isinstance(data, list) else data.get("records", data.get("data", [data]))
                item.update(status="live", readings=[{k: row.get(v) for k, v in fm.items()} for row in rows[:20]])
            except Exception as e:
                item.update(status="unavailable", error=friendly_error(e))
        out.append(item)
    return {"sources": out, "checked_at": datetime.now().isoformat(timespec="seconds")}


@app.get("/api/drivers")
def drivers():
    d = P["drivers"]
    need(d / "evidence.json")
    ev = json.loads((d / "evidence.json").read_text(encoding="utf-8"))

    def tab(name, **kw):
        fp = d / name
        return records(pd.read_csv(fp, **kw)) if fp.exists() else []

    act = pd.read_csv(d / "active_rera_projects_monthly.csv", index_col=0)
    act.index = pd.to_datetime(act.index).strftime("%Y-%m")
    act = act.reset_index().rename(columns={"index": "month"})
    return {
        "evidence": ev,
        "rera_by_area": tab("rera_projects_by_area_user_file.csv")[:12],
        "rera_active": records(act),
        "vehicles": tab("vehicle_registrations_by_fuel_annualised.csv"),
        "fuel_share": tab("vehicle_fuel_share_pct.csv"),
        "diurnal": tab("ground_diurnal_profile.csv"),
        "monthly_signature": tab("ground_monthly_signature.csv"),
        "landcover": tab("dynamic_world_shares_pct.csv"),
        "ndvi_lights": tab("ndvi_nightlights_yearly.csv"),
        "fires": tab("fires_near_bhayli_by_year.csv"),
        "industry": tab("industrial_areas_by_distance.csv")[:10],
        "tenders": tab("vmc_tenders_by_year_category.csv"),
        "driver_tests": tab("driver_feature_tests_summary.csv"),
    }


@app.get("/api/data")
def data():
    kf = P["eda_tables"] / "key_findings.json"
    key_findings = json.loads(kf.read_text(encoding="utf-8")) if kf.exists() else {}
    cvg = P["ground_val"] / "key_findings.json"
    ground_findings = json.loads(cvg.read_text(encoding="utf-8")) if cvg.exists() else {}
    datasets = []
    for ds in catalog.DATASETS:
        item = dict(ds)
        if ds.get("meta") and (ROOT / ds["meta"]).exists():
            m = json.loads((ROOT / ds["meta"]).read_text(encoding="utf-8"))
            item["period"] = m.get("period")
            item["downloaded_on"] = m.get("downloaded_on")
        datasets.append(item)
    figs = []
    for group, fn, ds, title, spread, decision in catalog.FIGURES:
        figs.append({"group": group, "file": fn, "dataset": ds, "title": title, "spread": spread, "decision": decision,
                     "url": f"/figures/{group}/{fn}", "exists": (FIG_DIRS[group] / fn).exists()})
    stats = P["eda_tables"] / "summary_statistics.csv"
    test = P["stage1_test"]
    return {
        "datasets": datasets,
        "rejected": [{"name": a, "status": b, "reason": c} for a, b, c in catalog.REJECTED],
        "figures": figs,
        "key_findings": key_findings,
        "ground_validation": ground_findings,
        "summary_statistics": records(pd.read_csv(stats).rename(columns={"Unnamed: 0": "variable"})) if stats.exists() else [],
        "stage1_test": records(pd.read_csv(test)) if test.exists() else [],
    }


@app.get("/api/survey")
def survey():
    need(P["survey"])
    return json.loads(P["survey"].read_text(encoding="utf-8"))


@app.get("/api/outlook")
def outlook():
    need(P["outlook"])
    need(P["remedies"])
    return {"outlook": json.loads(P["outlook"].read_text(encoding="utf-8")),
            "remedies": json.loads(P["remedies"].read_text(encoding="utf-8"))}


@app.get("/api/chat/models")
def chat_models():
    try:
        models = assistant.free_models()
    except requests.RequestException as e:
        return {"configured": bool(assistant.api_key()), "models": [], "error": friendly_error(e)}
    return {"configured": bool(assistant.api_key()), "models": models}


class ChatLimiter:
    """In-memory sliding-window limits for /api/chat: every question spends the project's
    OpenRouter quota, so cap each visitor (by IP) and the whole site.
    Behind Caddy, uvicorn takes the client IP from X-Forwarded-For (it trusts 127.0.0.1 only)."""
    PER_IP = [(60, 6), (86400, 60)]   # (window seconds, max questions): 6 a minute, 60 a day
    SITE_PER_DAY = 600

    def __init__(self):
        self.hits: dict[str, list[float]] = {}
        self.site: list[float] = []

    def check(self, ip: str) -> str | None:
        now = time.time()
        self.site = [t for t in self.site if now - t < 86400]
        mine = [t for t in self.hits.get(ip, []) if now - t < 86400]
        if len(self.site) >= self.SITE_PER_DAY:
            return "The assistant has reached today's limit for the whole site. Please try again tomorrow."
        for window, cap in self.PER_IP:
            if sum(now - t < window for t in mine) >= cap:
                return ("Too many questions in a minute. Wait a moment and ask again." if window == 60
                        else "You've reached today's question limit. Please try again tomorrow.")
        mine.append(now); self.site.append(now)
        self.hits[ip] = mine
        if len(self.hits) > 5000:  # drop idle visitors so memory stays bounded
            self.hits = {k: v for k, v in self.hits.items() if v and now - v[-1] < 86400}
        return None


chat_limiter = ChatLimiter()


@app.post("/api/chat")
async def chat(request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Body must be JSON.")
    refused = chat_limiter.check(request.client.host if request.client else "unknown")
    if refused:
        return JSONResponse({"error": refused}, status_code=429, headers={"Retry-After": "60"})
    return StreamingResponse(assistant.stream_chat(P, body.get("messages"), body.get("model"), AGENT_LIVE), media_type="application/x-ndjson")


def agent_cpcb_live() -> dict:
    """Live CPCB reading for the assistant: data.gov.in feed, else the last logged snapshot (labelled)."""
    src = next((s for s in load_sources() if s.get("type") == "datagov_aqi" and s.get("enabled")), None)
    if src:
        try:
            return {"status": "live from data.gov.in", **fetch_datagov(src)}
        except Exception as e:
            logged = latest_logged()
            return {"status": f"live feed unavailable ({friendly_error(e)}); last logged reading", **(logged or {})}
    return {"status": "no live source configured", **(latest_logged() or {})}


def agent_cpcb_days(days: int) -> dict:
    g = ground_daily().dropna(subset=["aqi"]).tail(days).reset_index()
    g["date"] = g["date"].dt.strftime("%Y-%m-%d")
    return {"source": "CPCB Bapunagar daily AQI (station archive; 'live' rows from the real-time feed)",
            "days": records(g[["date", "aqi", "pm2_5", "prominent_pollutant", "aqi_category", "source"]].round(1))}


AGENT_LIVE = {"cpcb_live": agent_cpcb_live, "cpcb_days": agent_cpcb_days}


@app.get("/figures/{group}/{name}")
def figure(group: str, name: str):
    base = FIG_DIRS.get(group)
    if not base or "/" in name or "\\" in name or not name.endswith(".png"):
        raise HTTPException(404)
    fp = (base / name).resolve()
    if base.resolve() not in fp.parents or not fp.exists():
        raise HTTPException(404)
    return FileResponse(fp, media_type="image/png")


@app.exception_handler(HTTPException)
async def http_error(_, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
