"""Air-quality assistant: OpenRouter chat restricted to FREE models.

* The API key (OPENROUTER_API_KEY) stays on the server; the browser never sees it.
* Only models whose id ends in ":free" and whose listed prompt and completion
  prices are 0 are ever sent to OpenRouter.
* The system prompt carries the project's own numbers (forecast, 2027-28
  outlook, household survey, remedies), so answers are grounded in them.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pandas as pd
import requests

import data_tools

API = "https://openrouter.ai/api/v1"
# Preferred free chat models, best first; anything else free is used after these.
# Order from a 16 Dec 2026 benchmark (tool call + answer): Super ~12 s, Lightning ~14 s, Ultra ~44 s;
# Gemma and GLM were rate-limited upstream (HTTP 429) and are kept as later fallbacks.
PREFERRED = ["nvidia/nemotron-3.5-super-vl:free", "nvidia/nemotron-3.5-lightning:free", "nvidia/nemotron-3-ultra-550b-a55b:free",
             "google/gemma-4-31b-it:free", "z-ai/glm-5.3:free", "google/gemma-4-26b-a4b-it:free"]
SKIP_WORDS = ("toolcall", "omni", "1.7b")  # tool-routing, audio/video, tiny models: poor chat quality
MAX_MESSAGES, MAX_CHARS = 24, 4000
_models: dict = {"t": 0, "list": []}


def api_key() -> str:
    return os.environ.get("OPENROUTER_API_KEY", "")


def free_models() -> list[dict]:
    """Free chat models currently listed by OpenRouter (cached 1 h)."""
    if time.time() - _models["t"] < 3600 and _models["list"]:
        return _models["list"]
    r = requests.get(f"{API}/models", timeout=15)
    r.raise_for_status()
    out = []
    for m in r.json().get("data", []):
        p = m.get("pricing") or {}
        if not m["id"].endswith(":free") or str(p.get("prompt")) not in ("0", "0.0") or str(p.get("completion")) not in ("0", "0.0"):
            continue
        if any(w in m["id"] for w in SKIP_WORDS) or m["id"].startswith("~"):
            continue
        if "text" not in ((m.get("architecture") or {}).get("output_modalities") or ["text"]):
            continue
        out.append({"id": m["id"], "name": m.get("name", m["id"]), "context": m.get("context_length")})
    rank = {mid: i for i, mid in enumerate(PREFERRED)}
    out.sort(key=lambda m: (rank.get(m["id"], 99), -(m["context"] or 0)))
    _models.update(t=time.time(), list=out)
    return out


def model_chain(requested: str | None) -> list[str]:
    ids = [m["id"] for m in free_models()]
    if not ids:
        raise RuntimeError("OpenRouter lists no free models right now.")
    chain = ([requested] if requested in ids else []) + [i for i in ids if i != requested]
    return chain[:3]  # primary + 2 fallbacks, all free


# ------------------------------------------------------------------ project context
def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def build_context(P: dict) -> str:
    parts = ["You are the air-quality assistant of the KHJ230 project for Bhayli and Vasna, Vadodara (Gujarat, India).",
             "KEEP ANSWERS SHORT: lead with the direct answer in one sentence, then at most 3-4 short bullets; about 80 words in total. "
             "No preamble, no repeating the question, no long background. Don't list the full 15-day forecast or big tables unless the user asks "
             "for them; a table of at most 7 rows is fine when asked. Offer more detail in one short closing line only if it's useful. "
             "Answer in plain, simple language. Use the project facts below; "
             "when a question needs data that isn't here, say so instead of guessing. Health guidance is general information, "
             "not medical advice: for symptoms, tell people to see a doctor. If the user writes in Gujarati or Hindi, reply in that language.",
             f"Today is {time.strftime('%A %d %B %Y')} (India time). When listing forecast days, start from today and skip past dates.",
             "AQI means the Indian National AQI (CPCB): Good 0-50, Satisfactory 51-100, Moderate 101-200, Poor 201-300, Very Poor 301-400, Severe 401-500."]
    if P["forecast"].exists():
        f = pd.read_csv(P["forecast"])
        rows = "; ".join(f"{r.date}: AQI {r.aqi_forecast:.0f} ({r.aqi_category}), PM2.5 {r.pm2_5_forecast:.0f}" for r in f.itertuples())
        parts.append(f"15-DAY FORECAST (calibrated to CPCB Bapunagar station, 9.8 km from Bhayli; days 1-7 validated, 8-15 seasonal guidance; "
                     f"typical error about 18 AQI points; sudden spikes are not predicted): {rows}.")
    o = _read(P["outlook"])
    if o:
        lines = [f"{r['label']}: {r['direction']} (long-term slope {r['slope_pct_per_year']:+.1f} %/yr, p={r['p_value']})" for r in o["summary"]]
        g = "; ".join(f"{r['month'][5:]}: {r['aqi_expected']:.0f} ({r['category_expected']})" for r in o["ground_outlook"][:12] if r.get("aqi_expected"))
        parts.append("2027-2028 TREND OUTLOOK (monthly, tested trends only): " + "; ".join(lines) +
                     f". Expected monthly CPCB AQI pattern for 2027 and 2028 (repeat of 2026, no tested trend in pollution): {g}. January has no 2026 baseline.")
    s = _read(P["survey"])
    if s:
        def pcts(items, n=6, key="answer"):
            return ", ".join("%s %s%%" % (x[key], x["pct"]) for x in items[:n])
        pc, ct = s["perception"], s["crosstabs"]
        dust, resp = ct["daily_dust_by_construction_distance"], ct["symptoms_by_road_distance"]
        parts.append(
            f"HOUSEHOLD SURVEY (Vasna-Bhayli, 8-9 Dec 2026, {s['survey']['responses']} homes): air rated good/very good a few years ago "
            f"{pc['good_before_pct']}% vs now {pc['good_now_pct']}%; bad/very bad {pc['bad_before_pct']}% -> {pc['bad_now_pct']}%. "
            f"Dust daily: {s['frequency']['freq_dust'][0]['pct']}%. Sources named: {pcts(s['sources'])}. Worst time: {pcts(s['time_of_day'])}. "
            f"Festivals: {pcts(s['festivals'])}. Traffic vs 2-3 years ago: {pcts(s['traffic_change'])}. Health: {pcts(s['health'], 8)}; "
            f"any respiratory symptom {s['respiratory_pct']}%. PM2.5 awareness: {pcts(s['awareness']['pm25'])}. AQI awareness: {pcts(s['awareness']['aqi'])}. "
            f"Measures taken: {pcts(s['measures'])}. Most useful action: {pcts(s['best_action'])}. "
            f"Daily dust by distance to construction: {pcts(dust['rows'], 4, 'group')} (p={dust['p_value']}). "
            f"Respiratory symptoms by distance to main road: {pcts(resp['rows'], 4, 'group')} (p={resp['p_value']}).")
    ev = _read(P["drivers"] / "evidence.json")
    if ev:
        gs = ev["ground_signature"]
        parts.append(f"MEASURED SOURCES (CPCB Bapunagar 2026 and records): CO sets the AQI on {gs['prominent_pollutant_days'].get('co')} of {gs['days_with_pm10']} days, PM10 on {gs['prominent_pollutant_days'].get('pm10')}, PM2.5 on {gs['prominent_pollutant_days'].get('pm2_5')}; "
                     f"PM10/PM2.5 ratio {gs['median_pm10_to_pm25_ratio']} (coarse dust dominates); PM10 above the 100 ug/m3 standard on {gs['days_pm10_above_naaqs_100']} days; "
                     f"pollution peaks 7-9 am and 8-10 pm. Bhayli is Vadodara's #1 construction hotspot ({ev['rera_user_file']['bhayli_projects']} of {ev['rera_user_file']['projects']} GujRERA projects). "
                     f"EV share of new vehicles {ev['vehicles']['ev_share_2026_%']}% in 2026. Built-up land {ev['land_cover']['built_share_2017_%']}% (2017) -> {ev['land_cover']['built_share_2026_%']}% (2026). Diwali 2026 roughly doubled ground PM2.5.")
    r = _read(P["remedies"])
    if r:
        parts.append("RECOMMENDED REMEDIES AND PRECAUTIONS (project's own list; base advice on these): " + json.dumps(
            {k: r[k] for k in ("precautions_by_category", "household_precautions", "remedies_by_source", "who_does_what", "seasonal_calendar_note")}, ensure_ascii=False))
    return "\n\n".join(parts)


def clean_messages(messages) -> list[dict]:
    if not isinstance(messages, list) or not messages:
        raise ValueError("No message to send.")
    out = []
    for m in messages[-MAX_MESSAGES:]:
        role, content = (m or {}).get("role"), (m or {}).get("content")
        if role not in ("user", "assistant") or not isinstance(content, str) or not content.strip():
            raise ValueError("Messages must be user/assistant text.")
        out.append({"role": role, "content": content[:MAX_CHARS]})
    if out[-1]["role"] != "user":
        raise ValueError("The last message must come from the user.")
    return out


# ------------------------------------------------------------------ live-data tools (agent)
LAT, LON, TZ = 22.2905, 73.1270, "Asia/Kolkata"
TOOLS = [
    {"type": "function", "function": {"name": "get_live_cpcb_reading",
        "description": "Latest CPCB real-time reading at Bapunagar, Vadodara (the official station 9.8 km from Bhayli): AQI and pollutant sub-indices (24-hour averages). Use for 'now', 'today', 'current' air quality questions.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "get_recent_cpcb_days",
        "description": "Daily CPCB AQI, PM2.5 and leading pollutant at Bapunagar for the last N days (station archive plus live log).",
        "parameters": {"type": "object", "properties": {"days": {"type": "integer", "description": "Number of days, 1-60", "minimum": 1, "maximum": 60}}}}},
    {"type": "function", "function": {"name": "get_weather",
        "description": "Current weather and the daily forecast for Bhayli (Open-Meteo, ECMWF/GFS): temperature, humidity, rain, wind. Wind, rain and humidity strongly affect pollution.",
        "parameters": {"type": "object", "properties": {"days": {"type": "integer", "description": "Forecast days, 1-14", "minimum": 1, "maximum": 14}}}}},
    {"type": "function", "function": {"name": "get_cams_air_quality_forecast",
        "description": "CAMS atmospheric-model air-quality forecast for Bhayli, hourly averaged to days (PM2.5, PM10, NO2, ozone, dust). Model scale: it under-reads ground PM10 about 2x, so use it for ups and downs, not exact levels.",
        "parameters": {"type": "object", "properties": {"days": {"type": "integer", "description": "Forecast days, 1-5", "minimum": 1, "maximum": 5}}}}},
]
TOOLS += data_tools.TOOLS  # project data: survey, historical series, result tables
TOOL_LABELS = {"get_live_cpcb_reading": "CPCB live reading", "get_recent_cpcb_days": "CPCB recent days",
               "get_weather": "Weather forecast", "get_cams_air_quality_forecast": "CAMS air-quality forecast", **data_tools.LABELS}


def _clip(v, lo, hi, default):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def tool_weather(days=7):
    js = requests.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": LAT, "longitude": LON, "timezone": TZ, "forecast_days": _clip(days, 1, 14, 7), "wind_speed_unit": "ms",
        "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_direction_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max,relative_humidity_2m_mean"}, timeout=15).json()
    d = js.get("daily", {})
    return {"source": "Open-Meteo (ECMWF/GFS), Bhayli", "units": {"current": js.get("current_units"), "daily": js.get("daily_units")},
            "current": js.get("current"),
            "daily": [dict(zip(d.keys(), vals)) for vals in zip(*d.values())] if d else []}


def tool_cams(days=4):
    js = requests.get("https://air-quality-api.open-meteo.com/v1/air-quality", params={
        "latitude": LAT, "longitude": LON, "timezone": TZ, "forecast_days": _clip(days, 1, 5, 4), "domains": "cams_global",
        "hourly": "pm2_5,pm10,nitrogen_dioxide,ozone,dust"}, timeout=15).json()
    h = pd.DataFrame(js.get("hourly", {}))
    if h.empty:
        return {"error": "No CAMS data returned."}
    h["date"] = pd.to_datetime(h.pop("time")).dt.strftime("%Y-%m-%d")
    daily = h.groupby("date").mean(numeric_only=True).round(1).reset_index()
    return {"source": "CAMS global forecast via Open-Meteo (model scale, ug/m3; under-reads ground PM10 ~2x)", "daily_means": daily.to_dict("records")}


def run_tool(name, args, live):
    try:
        if name == "get_live_cpcb_reading":
            return live["cpcb_live"]()
        if name == "get_recent_cpcb_days":
            return live["cpcb_days"](_clip(args.get("days"), 1, 60, 14))
        if name == "get_weather":
            return tool_weather(args.get("days", 7))
        if name == "get_cams_air_quality_forecast":
            return tool_cams(args.get("days", 4))
        if name in data_tools.LABELS:
            return data_tools.run(name, args)
        return {"error": f"Unknown tool {name}"}
    except requests.RequestException:
        return {"error": "The data source could not be reached (network)."}
    except Exception as e:  # report, don't crash the chat
        return {"error": f"Tool failed: {type(e).__name__}"}


AGENT_NOTE = ("You can call tools for LIVE data: the CPCB live reading, recent CPCB days, the weather forecast and the CAMS air-quality forecast. "
              "Call them when the user asks about now, today, this week or current conditions, or when live data would change the answer. "
              "You can also query the PROJECT'S OWN DATA: query_survey (the 372-home household survey: any question, split by another, or filtered), "
              "query_timeseries (CPCB ground 2026, CAMS model and ERA5 weather 2022-26, by day/month/year) and get_table (vehicles, construction, "
              "land cover, fires, tenders, industry, hourly/monthly profiles, model accuracy, trends, 2027-28 outlook). Use them for any specific "
              "number the summary above doesn't contain; never invent numbers. Mention the sample size (n) for survey splits and say when a group is small "
              "or a difference is not significant. "
              "Always say which source and time the numbers come from. Don't call tools for general questions the project facts already answer.")
MAX_ROUNDS = 4


def stream_chat(P: dict, messages, requested_model: str | None, live: dict):
    """Agent loop with streaming. Yields NDJSON lines:
    {"t": "model"|"thinking"|"tool"|"delta"|"error"|"done", "v": ...}."""
    def line(t, v=None):
        return json.dumps({"t": t, "v": v}, ensure_ascii=False) + "\n"
    if not api_key():
        yield line("error", "The assistant isn't configured: set OPENROUTER_API_KEY in the project's .env and restart the dashboard.")
        return
    try:
        msgs = clean_messages(messages)
        chain = model_chain(requested_model)
    except (ValueError, RuntimeError) as e:
        yield line("error", str(e)); return
    except requests.RequestException:
        yield line("error", "Couldn't reach OpenRouter to list the free models. Check the internet connection."); return
    convo = [{"role": "system", "content": build_context(P) + "\n\n" + AGENT_NOTE}] + msgs
    headers = {"Authorization": f"Bearer {api_key()}", "Content-Type": "application/json",
               "HTTP-Referer": os.environ.get("SITE_URL", "http://127.0.0.1:8230"), "X-Title": "KHJ230 Bhayli Air dashboard"}
    sent_model = sent_thinking = False
    for rnd in range(MAX_ROUNDS):
        body = {"models": chain, "messages": convo, "stream": True, "temperature": 0.3, "max_tokens": 1500,
                "reasoning": {"effort": "low"},  # free models are reasoning models; low effort answers sooner
                "tools": TOOLS, "tool_choice": "auto" if rnd < MAX_ROUNDS - 1 else "none"}
        calls, content = {}, ""
        try:
            with requests.post(f"{API}/chat/completions", json=body, headers=headers, stream=True, timeout=(10, 120)) as r:
                if r.status_code != 200:
                    msg = {401: "OpenRouter rejected the API key.", 402: "OpenRouter refused the request (credits/plan).",
                           429: "The free models are rate-limited right now. Wait a minute and try again."}.get(r.status_code, f"OpenRouter returned an error (HTTP {r.status_code}).")
                    yield line("error", msg); return
                for raw in r.iter_lines():  # bytes: the SSE response carries no charset, so decode UTF-8 explicitly
                    raw = raw.decode("utf-8", errors="replace") if raw else ""
                    if not raw.startswith("data:"):
                        continue
                    data = raw[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if chunk.get("error"):
                        yield line("error", "The free models are rate-limited right now. Wait a minute and try again." if chunk["error"].get("code") == 429
                                   else "The model stopped with an error. Try again or pick another model.")
                        return
                    if not sent_model and chunk.get("model"):
                        yield line("model", chunk["model"]); sent_model = True
                    for ch in chunk.get("choices", []):
                        delta = ch.get("delta") or {}
                        if not sent_thinking and delta.get("reasoning"):
                            yield line("thinking"); sent_thinking = True
                        for tc in delta.get("tool_calls") or []:  # streamed in fragments, keyed by index
                            c = calls.setdefault(tc.get("index", 0), {"id": "", "name": "", "args": ""})
                            c["id"] = tc.get("id") or c["id"]
                            fn = tc.get("function") or {}
                            c["name"] += fn.get("name") or ""
                            c["args"] += fn.get("arguments") or ""
                        if delta.get("content"):
                            content += delta["content"]
                            yield line("delta", delta["content"])
        except requests.Timeout:
            yield line("error", "OpenRouter didn't answer in time. Try again."); return
        except requests.RequestException:
            yield line("error", "Couldn't connect to OpenRouter. Check the internet connection."); return
        if not calls:
            break
        # run the requested tools, then let the model continue with their results
        ordered = [calls[k] for k in sorted(calls)]
        convo.append({"role": "assistant", "content": content or None, "tool_calls": [
            {"id": c["id"] or f"call_{rnd}_{i}", "type": "function", "function": {"name": c["name"], "arguments": c["args"] or "{}"}}
            for i, c in enumerate(ordered)]})
        for i, c in enumerate(ordered):
            try:
                args = json.loads(c["args"] or "{}")
            except json.JSONDecodeError:
                args = {}
            yield line("tool", TOOL_LABELS.get(c["name"], c["name"]))
            result = run_tool(c["name"], args if isinstance(args, dict) else {}, live)
            convo.append({"role": "tool", "tool_call_id": c["id"] or f"call_{rnd}_{i}", "name": c["name"],
                          "content": json.dumps(result, ensure_ascii=False, default=str)[:8000]})
    yield line("done")
