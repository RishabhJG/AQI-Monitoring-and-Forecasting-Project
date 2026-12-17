/* KHJ230 Bhayli Air dashboard: reads the backend through /api (read-only). */
"use strict";

const $ = (s, r = document) => r.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, d = 0) => (v === null || v === undefined || Number.isNaN(v) ? "–" : Number(v).toFixed(d));
const cache = {};

async function api(path) {
  const r = await fetch(path, { cache: "no-store" });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.error || `Request failed (${r.status})`);
  return body;
}

/* ---------------------------------------------------------- CPCB categories */
const CATS = {
  "Good": { fill: "var(--c-good)", ink: "#fff" },
  "Satisfactory": { fill: "var(--c-sat)", ink: "var(--g7)" },
  "Moderate": { fill: "var(--c-mod)", ink: "var(--g7)" },
  "Poor": { fill: "var(--c-poor)", ink: "var(--g7)" },
  "Very Poor": { fill: "var(--c-vpoor)", ink: "#fff" },
  "Severe": { fill: "var(--c-severe)", ink: "#fff" },
};
const catOf = (aqi) => aqi == null ? null : aqi <= 50 ? "Good" : aqi <= 100 ? "Satisfactory" : aqi <= 200 ? "Moderate" : aqi <= 300 ? "Poor" : aqi <= 400 ? "Very Poor" : "Severe";
const chip = (cat) => cat ? `<span class="chip" style="--fill:${CATS[cat].fill};--ink:${CATS[cat].ink}">${esc(cat)}</span>` : `<span class="chip">No data</span>`;
const POL_NAMES = { pm2_5: "PM2.5", pm10: "PM10", co: "CO", no2: "NO₂", so2: "SO₂", o3: "O₃", OZONE: "O₃", "PM2.5": "PM2.5", PM10: "PM10", CO: "CO", NO2: "NO₂", SO2: "SO₂", NH3: "NH₃" };
const SLASH = `<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M2 16 16 2"/></svg>`;
const ARROW_L = `<svg width="18" height="14" viewBox="0 0 18 14" aria-hidden="true"><path d="M17 7H2M8 1 2 7l6 6"/></svg>`;
const ARROW_R = `<svg width="18" height="14" viewBox="0 0 18 14" aria-hidden="true"><path d="M1 7h15M10 1l6 6-6 6"/></svg>`;
const todayISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
/* "15-12-2026 08:00:00" (CPCB feed) or ISO -> "15 Dec 2026, 08:00" */
function stamp(v) {
  if (!v) return "–";
  const m = String(v).match(/^(\d{2})-(\d{2})-(\d{4})[ T](\d{2}):(\d{2})/);
  const d = m ? new Date(+m[3], +m[2] - 1, +m[1], +m[4], +m[5]) : new Date(String(v).replace(" ", "T"));
  if (Number.isNaN(d.getTime())) return String(v);
  return `${d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}, ${d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}`;
}
const stampShort = (v) => stamp(v).replace(/ \d{4},/, ",");
const isoToText = (t) => String(t || "").replace(/(\d{4})-(\d{2})-(\d{2})/g, (m) => dayLong(m));
const latestLine = (L) => !L ? "–" : L.source === "live" ? `logged ${stamp(L.logged_at)} (24-h window)` : `station archive, ${dayLong(L.date)}`;

/* ---------------------------------------------------------- grid-built numeral */
/* 5x7 cell glyphs: "#" full cell, "." empty, r/n/L/J = 45-degree chamfer cells
   (r cuts the top-left corner, n top-right, L bottom-left, J bottom-right). */
const GLYPHS = {
  "0": ["r###n", "#...#", "#...#", "#...#", "#...#", "#...#", "L###J"],
  "1": [".r#..", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
  "2": ["r###n", "....#", "....#", "r###J", "#....", "#....", "#####"],
  "3": ["####n", "....#", "....#", ".####", "....#", "....#", "####J"],
  "4": ["#...#", "#...#", "#...#", "L####", "....#", "....#", "....#"],
  "5": ["#####", "#....", "#....", "####n", "....#", "....#", "####J"],
  "6": ["r###n", "#....", "#....", "####n", "#...#", "#...#", "L###J"],
  "7": ["#####", "...rJ", "..rJ.", ".rJ..", ".#...", ".#...", ".#..."],
  "8": ["r###n", "#...#", "#...#", "#####", "#...#", "#...#", "L###J"],
  "9": ["r###n", "#...#", "#...#", "L####", "....#", "....#", "####J"],
  "-": [".....", ".....", ".....", "#####", ".....", ".....", "....."],
};
function buildNumeral(el, value, label) {
  const text = value == null ? "--" : String(Math.round(value));
  el.setAttribute("role", "img");
  el.setAttribute("aria-label", label || `AQI ${text}`);
  // keep existing digit elements so cells can animate between values
  while (el.children.length > text.length) el.lastElementChild.remove();
  while (el.children.length < text.length) {
    const d = document.createElement("div");
    d.className = "digit";
    for (let i = 0; i < 35; i++) d.appendChild(document.createElement("i"));
    el.appendChild(d);
  }
  [...text].forEach((ch, k) => {
    const rows = GLYPHS[ch] || GLYPHS["-"];
    const cells = el.children[k].children;
    for (let r = 0; r < 7; r++) for (let c = 0; c < 5; c++) {
      const cell = cells[r * 5 + c];
      cell.style.setProperty("--d", `${(r * 5 + c) * 9 + k * 40}ms`);
      const ch = rows[r][c];
      cell.classList.toggle("on", ch !== ".");
      if ("rnLJ".includes(ch)) cell.dataset.s = ch; else delete cell.dataset.s;
    }
  });
}

/* ---------------------------------------------------------- tiny SVG chart kit */
const svgEl = (w, h, inner, label) => `<div class="scroll-x"><svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}">${inner}</svg></div>`;
function axisY(x0, x1, y, max, ticks, fmtT = (t) => t) {
  return ticks.map((t) => { const yy = y(t); return `<g class="grid"><line x1="${x0}" x2="${x1}" y1="${yy}" y2="${yy}"/></g><text x="${x0 - 8}" y="${yy + 4}" text-anchor="end">${fmtT(t)}</text>`; }).join("");
}
function lineChart({ w = 640, h = 260, labels, series, yMax, yTicks, label, unit = "", xEvery = 1, refLines = [] }) {
  const m = { l: 44, r: 12, t: 12, b: 28 };
  const x = (i) => m.l + (labels.length === 1 ? 0 : (i * (w - m.l - m.r)) / (labels.length - 1));
  const y = (v) => h - m.b - (v / yMax) * (h - m.t - m.b);
  let s = axisY(m.l, w - m.r, y, yMax, yTicks, (t) => `${t}${unit}`);
  refLines.forEach((r) => { s += `<line x1="${m.l}" x2="${w - m.r}" y1="${y(r.v)}" y2="${y(r.v)}" stroke="${r.color || "var(--g7)"}" stroke-dasharray="5 4"/><text x="${w - m.r}" y="${y(r.v) - 5}" text-anchor="end">${esc(r.label)}</text>`; });
  s += `<line class="base" x1="${m.l}" x2="${w - m.r}" y1="${h - m.b}" y2="${h - m.b}" stroke="var(--g7)" stroke-width="1.5"/>`;
  labels.forEach((l, i) => { if (l !== "" && (i % xEvery === 0 || i === labels.length - 1)) s += `<text x="${x(i)}" y="${h - 8}" text-anchor="middle">${esc(l)}</text>`; });
  series.forEach((sr) => {
    const pts = sr.values.map((v, i) => (v == null ? null : [x(i), y(v)]));
    let d = "", pen = false;
    pts.forEach((p) => { if (!p) { pen = false; return; } d += `${pen ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`; pen = true; });
    s += `<path d="${d}" fill="none" stroke="${sr.color}" stroke-width="${sr.width || 2.5}" ${sr.dash ? `stroke-dasharray="${sr.dash}"` : ""}/>`;
    if (sr.dots) pts.forEach((p) => { if (p) s += `<rect x="${p[0] - 3}" y="${p[1] - 3}" width="6" height="6" fill="${sr.color}"/>`; });
  });
  return svgEl(w, h, s, label);
}
function barChart({ w = 640, h = 260, labels, stacks, yMax, yTicks, label, unit = "", highlight = -1, refLine, xEvery = 1, valueLabels = false }) {
  const m = { l: 52, r: 12, t: 16, b: 30 };
  const bw = (w - m.l - m.r) / labels.length;
  const y = (v) => h - m.b - (v / yMax) * (h - m.t - m.b);
  let s = axisY(m.l, w - m.r, y, yMax, yTicks, (t) => `${t >= 1000 ? `${t / 1000}k` : t}${unit}`);
  labels.forEach((l, i) => {
    let acc = 0;
    stacks.forEach((st) => {
      const v = st.values[i] || 0; if (!v) return;
      const y0 = y(acc), y1 = y(acc + v); acc += v;
      const fill = typeof st.color === "function" ? st.color(i, v) : st.color;
      s += `<rect x="${m.l + i * bw + bw * 0.18}" y="${y1}" width="${bw * 0.64}" height="${Math.max(0, y0 - y1)}" fill="${fill}" stroke="var(--g7)" stroke-width="${i === highlight ? 2.5 : 1}"/>`;
    });
    if (valueLabels) s += `<text x="${m.l + i * bw + bw / 2}" y="${y(acc) - 6}" text-anchor="middle" style="fill:var(--g7);font-weight:600">${fmt(acc)}</text>`;
    if (i % xEvery === 0) s += `<text x="${m.l + i * bw + bw / 2}" y="${h - 9}" text-anchor="middle" ${i === highlight ? 'style="fill:var(--blue-ink);font-weight:700"' : ""}>${esc(l)}</text>`;
  });
  if (refLine) s += `<line x1="${m.l}" x2="${w - m.r}" y1="${y(refLine.v)}" y2="${y(refLine.v)}" stroke="var(--blue)" stroke-width="2" stroke-dasharray="6 4"/><text x="${w - m.r}" y="${y(refLine.v) - 6}" text-anchor="end" style="fill:var(--blue-ink)">${esc(refLine.label)}</text>`;
  s += `<line x1="${m.l}" x2="${w - m.r}" y1="${h - m.b}" y2="${h - m.b}" stroke="var(--g7)" stroke-width="1.5"/>`;
  return svgEl(w, h, s, label);
}
const legend = (items) => `<div class="legend">${items.map(([c, t, box]) => `<span><i class="${box ? "box" : ""}" style="--k:${c};${box ? `background:${c}` : ""}"></i>${esc(t)}</span>`).join("")}</div>`;
const sheet = (title, note, body, id = "") => `<section class="sheet" ${id ? `id="${id}"` : ""}><div class="sheet-head"><h2>${title}</h2>${note ? `<span class="note">${note}</span>` : ""}</div><div class="sheet-body">${body}</div></section>`;
const errorBox = (e) => `<div class="sheet"><div class="error"><b>Couldn't read the backend output</b>${esc(e.message)}<div class="small muted" style="margin-top:8px">Run the pipeline (python run_pipeline.py) and reload.</div></div></div>`;
const dayName = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { weekday: "short" });
const dayLong = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
const dd = (iso) => new Date(`${iso}T00:00:00`).getDate();

/* ======================================================== FORECAST */
const F = { sel: 0, days: [] };

function renderForecast(data) {
  F.days = data.days;
  const days = data.days, v1 = days.slice(0, 7), v2 = days.slice(7);
  const rng = (a) => `${fmt(Math.min(...a.map((d) => d.aqi_forecast)))}–${fmt(Math.max(...a.map((d) => d.aqi_forecast)))}`;
  const cats = (a) => [...new Set(a.map((d) => d.aqi_category))].join(" / ");
  const last = data.latest || data.history[data.history.length - 1];
  const today = todayISO();
  F.today = today;
  const yMax = 300, pct = (v) => Math.min(100, (v / yMax) * 100);
  const lines = [50, 100, 200, 300];

  const cells = days.map((d, i) => {
    const c = CATS[d.aqi_category] || CATS.Moderate;
    return `<button class="day ${i >= 7 ? "guide" : ""} ${i === 7 ? "seam" : ""} ${d.date < today ? "past" : ""}" type="button" data-i="${i}" aria-pressed="false"
      aria-label="${dayLong(d.date)}: AQI ${fmt(d.aqi_forecast)}, ${d.aqi_category}, range ${fmt(d.aqi_low80)} to ${fmt(d.aqi_high80)}">
      <span class="whisker" style="bottom:${pct(d.aqi_low80)}%;height:${pct(d.aqi_high80) - pct(d.aqi_low80)}%"></span>
      <span class="bar" style="position:absolute;left:18%;right:18%;bottom:0;margin:0;height:${pct(d.aqi_forecast)}%;--fill:${c.fill}"></span>
      <span class="val" style="bottom:calc(${pct(d.aqi_high80)}% + 6px)">${fmt(d.aqi_forecast)}</span></button>`;
  }).join("");

  $("#view-forecast").innerHTML = `
  <div class="hero">
    <div class="hero-day">
      <div><h1 id="forecast-title"></h1><p class="sub" id="f-sub"></p></div>
      <div class="numeral" id="f-num"></div>
      <div class="cat-plane"><div class="swatch" id="f-swatch"></div>
        <div class="facts" id="f-facts"></div></div>
      <div class="day-step">
        <button class="btn" type="button" id="f-prev" aria-label="Previous day">${ARROW_L} Prev</button>
        <button class="btn" type="button" id="f-next" aria-label="Next day">Next ${ARROW_R}</button>
        <span class="small muted">or use the arrow keys</span>
      </div>
    </div>
    <div class="cells-wrap">
      <div class="cells-top"><h2>15 days · one scale, 0–300</h2><span class="small muted">Bar = calibrated AQI · whisker = 80 % range</span></div>
      <div class="cells" id="f-cells">
        <div class="scale">${lines.map((t) => `<span style="top:${100 - pct(t)}%">${t}</span>`).join("")}<span style="top:100%">0</span></div>
        ${lines.map((t) => `<div class="band-line ${t === 100 || t === 200 ? "major" : ""}" style="top:${100 - pct(t)}%"></div>`).join("")}
        ${cells}
      </div>
      <div class="day-labels"><span></span>${days.map((d) => `<span class="${d.date < today ? "past" : ""} ${d.date === today ? "today" : ""}"${d.date === today ? ' title="Today"' : ""}><b>${dd(d.date)}</b>${d.date === today ? `<span class="wk-full">Today</span><span class="wk-short">${dayName(d.date)}</span>` : dayName(d.date)}</span>`).join("")}</div>
      <div class="halves"><span></span><div><b>Validated</b> · days 1–7 · tested with real weather forecasts</div><div><b>Seasonal guidance</b> · days 8–15 · hatched</div></div>
    </div>
  </div>
  <div class="readouts">
    <div class="readout"><span class="v">${rng(v1)}</span><span class="t">Days 1–7 · ${esc(cats(v1))}</span><span class="d">${dayLong(v1[0].date)} – ${dayLong(v1[6].date)}</span></div>
    <div class="readout"><span class="v">${rng(v2)}</span><span class="t">Days 8–15 · ${esc(cats(v2))}</span><span class="d">${dayLong(v2[0].date)} – ${dayLong(v2[v2.length - 1].date)}</span></div>
    <div class="readout"><span class="v">${fmt(last?.aqi)}</span><span class="t">Latest CPCB reading · ${esc(last?.category || last?.aqi_category || "")}</span><span class="d">Bapunagar · ${esc(latestLine(data.latest))}</span></div>
  </div>
  ${sheet("Observed and forecast AQI", "CPCB Bapunagar, last 45 days → next 15 days", `<div id="f-timeline"></div>`)}
  ${sheet("Day by day", esc(isoToText(data.calibration || "")), `<div class="table-wrap" id="f-table"></div>`)}
  <div class="split">${sheet("How reliable is it?", "Error against CPCB ground AQI, 2026", `<div id="f-skill"></div>`)}
  ${sheet("How the forecast is made", "Two stages", `<div class="prose small" id="f-how"></div>`)}</div>`;

  // timeline: observed history + forecast band
  // x is proportional to calendar time: one day = one equal step, gaps in the record stay visible
  const hist = data.history, DAY = 86400000, t = (iso) => new Date(`${iso}T00:00:00`).getTime();
  const t0 = t(hist[0].date), t1 = t(days[days.length - 1].date), w = 1200, h = 300, m = { l: 44, r: 16, t: 14, b: 30 };
  const xd = (iso) => m.l + ((t(iso) - t0) / (t1 - t0)) * (w - m.l - m.r), y = (v) => h - m.b - (Math.min(v, yMax) / yMax) * (h - m.t - m.b);
  let s = axisY(m.l, w - m.r, y, yMax, [0, 50, 100, 200, 300]);
  const lastObs = hist[hist.length - 1], xNow = xd(lastObs.date);
  const band = days.map((d) => `${xd(d.date)},${y(d.aqi_high80)}`).join(" ") + " " + days.slice().reverse().map((d) => `${xd(d.date)},${y(d.aqi_low80)}`).join(" ");
  s += `<polygon points="${band}" fill="var(--blue-wash)" stroke="none"/>`;
  s += `<line x1="${xNow}" x2="${xNow}" y1="${m.t}" y2="${h - m.b}" stroke="var(--g7)" stroke-width="1.5"/><text x="${xNow - 6}" y="${m.t + 10}" text-anchor="end" style="fill:var(--g7)">observed</text><text x="${xNow + 6}" y="${m.t + 10}" style="fill:var(--blue-ink)">forecast</text>`;
  const seamX = (xd(days[6].date) + xd(days[7].date)) / 2;
  s += `<line x1="${seamX}" x2="${seamX}" y1="${m.t + 18}" y2="${h - m.b}" stroke="var(--g7)" stroke-dasharray="4 4"/>`;
  let d1 = "", prev = null;
  hist.forEach((p) => { const gap = prev && t(p.date) - t(prev) > DAY; d1 += `${!prev || gap ? "M" : "L"}${xd(p.date).toFixed(1)},${y(p.aqi).toFixed(1)}`; prev = p.date; });
  s += `<path d="${d1}" fill="none" stroke="var(--g7)" stroke-width="2"/>`;
  hist.forEach((p) => { s += `<rect x="${xd(p.date) - 3}" y="${y(p.aqi) - 3}" width="6" height="6" fill="${p.source === "live" ? "var(--blue)" : "var(--g7)"}"/>`; });
  let d2 = ""; days.forEach((d, i) => { d2 += `${i ? "L" : "M"}${xd(d.date).toFixed(1)},${y(d.aqi_forecast).toFixed(1)}`; });
  s += `<path d="${d2}" fill="none" stroke="var(--blue)" stroke-width="3"/>`;
  for (let tt = t0; tt <= t1; tt += 5 * DAY) { const dt = new Date(tt); s += `<text x="${m.l + ((tt - t0) / (t1 - t0)) * (w - m.l - m.r)}" y="${h - 9}" text-anchor="middle">${dt.getDate()} ${dt.toLocaleDateString("en-GB", { month: "short" })}</text>`; }
  s += `<line x1="${m.l}" x2="${w - m.r}" y1="${h - m.b}" y2="${h - m.b}" stroke="var(--g7)" stroke-width="1.5"/>`;
  $("#f-timeline").innerHTML = svgEl(w, h, s, "Observed CPCB AQI for the last 45 days followed by the 15-day calibrated forecast with its 80 percent range") +
    legend([["var(--g7)", "CPCB ground AQI (station archive)"], ["var(--blue)", "CPCB live feed", true], ["var(--blue)", "Calibrated forecast"], ["var(--blue-wash)", "80 % range", true]]);

  // table
  $("#f-table").innerHTML = `<table><thead><tr><th>Date</th><th class="num hide-sm">Day</th><th class="num">AQI</th><th class="num hide-sm">80 % range</th><th>Category</th><th class="num hide-sm">PM2.5 µg/m³</th><th class="num hide-sm">Temp °C</th><th class="num hide-sm">RH %</th><th class="num hide-sm">Wind m/s</th><th class="num hide-sm">Rain mm</th><th class="hide-sm">Confidence</th></tr></thead><tbody>
    ${days.map((d, i) => `<tr data-i="${i}" class="${i >= 7 ? "guide" : ""} ${i === 7 ? "seam" : ""}"><td>${dayLong(d.date)}${d.date < today ? " (past)" : ""}</td><td class="num hide-sm">${d.horizon_days}</td><td class="num"><b>${fmt(d.aqi_forecast)}</b></td><td class="num hide-sm">${fmt(d.aqi_low80)}–${fmt(d.aqi_high80)}</td><td>${chip(d.aqi_category)}</td><td class="num hide-sm">${fmt(d.pm2_5_forecast)}</td><td class="num hide-sm">${fmt(d.wx_temp_mean, 1)}</td><td class="num hide-sm">${fmt(d.wx_rh_mean)}</td><td class="num hide-sm">${fmt(d.wx_wind_mean, 1)}</td><td class="num hide-sm">${fmt(d.wx_precip_sum, 1)}</td><td class="hide-sm">${i < 7 ? "Validated" : "Seasonal guidance"}</td></tr>`).join("")}</tbody></table>`;

  // skill
  const live = data.skill.find((s) => s.model === "latency_0d") || data.skill[0];
  if (live) {
    const rows = live.by_h;
    $("#f-skill").innerHTML = barChart({ w: 620, h: 240, labels: rows.map((r) => `Day ${r.h}`), yMax: 50, yTicks: [0, 10, 20, 30, 40, 50],
      stacks: [{ values: rows.map((r) => r.MOS_MAE_real_NWP), color: "var(--blue)" }], valueLabels: true, label: "Average error of the calibrated forecast by day ahead" }) +
      `<p class="small muted" style="margin-top:10px">Average error (AQI points) of the calibrated forecast, tested on 2026 with the weather forecasts that were actually issued. Without calibration the error was ${fmt(Math.min(...rows.map((r) => r.raw_stage1_MAE_real_NWP)))}–${fmt(Math.max(...rows.map((r) => r.raw_stage1_MAE_real_NWP)))}. The CPCB category is right on about ${fmt(100 * rows.reduce((a, r) => a + r.MOS_cat_acc_real_NWP, 0) / rows.length)} % of days. Sudden spikes are not predicted.</p>`;
  }
  $("#f-how").innerHTML = `<p><b>Stage 1 · forecaster.</b> Fifteen LightGBM models, one per day ahead, learn how weather, season and recent pollution move AQI from 4.4 years of CAMS atmospheric data and ERA5 weather. For the forecast they use the 16-day ECMWF/GFS weather forecast.</p>
    <p><b>Stage 2 · calibration to CPCB.</b> The stage-1 output is corrected to the AQI that CPCB actually measures at Bapunagar (9.8 km from Bhayli), using the latest ground readings. Live data from data.gov.in is used when available; otherwise the station archive.</p>
    <p class="muted">Current run: ${esc(isoToText(data.calibration || "–"))}. Forecast file written ${esc(stamp(data.generated_at))}.</p>`;

  const sel = (i) => selectDay(Math.max(0, Math.min(days.length - 1, i)));
  $("#f-cells").addEventListener("click", (e) => { const b = e.target.closest(".day"); if (b) sel(+b.dataset.i); });
  $("#f-table").addEventListener("click", (e) => { const r = e.target.closest("tr[data-i]"); if (r) sel(+r.dataset.i); });
  $("#f-prev").onclick = () => sel(F.sel - 1);
  $("#f-next").onclick = () => sel(F.sel + 1);
  // open on tomorrow (the next day ahead); if the run is older, the first day not yet past
  const tomorrow = new Date(Date.now() + 86400000);
  const tISO = `${tomorrow.getFullYear()}-${String(tomorrow.getMonth() + 1).padStart(2, "0")}-${String(tomorrow.getDate()).padStart(2, "0")}`;
  let start = days.findIndex((d) => d.date === tISO);
  if (start < 0) start = Math.max(0, days.findIndex((d) => d.date >= today));
  selectDay(start);
  const tl = $("#f-timeline .scroll-x"); if (tl) tl.scrollLeft = tl.scrollWidth;
}

function selectDay(i) {
  F.sel = i;
  const d = F.days[i];
  const c = CATS[d.aqi_category] || CATS.Moderate;
  $("#forecast-title").textContent = dayLong(d.date);
  const tmr = new Date(new Date(`${F.today}T00:00:00`).getTime() + 86400000);
  const tmrISO = `${tmr.getFullYear()}-${String(tmr.getMonth() + 1).padStart(2, "0")}-${String(tmr.getDate()).padStart(2, "0")}`;
  const rel = d.date === F.today ? "Today · " : d.date === tmrISO ? "Tomorrow · " : d.date < F.today ? "Past day · " : "";
  $("#f-sub").textContent = `${rel}Day ${d.horizon_days} of 15 · ${i < 7 ? "validated forecast" : "seasonal guidance"}`;
  buildNumeral($("#f-num"), d.aqi_forecast, `Forecast AQI ${fmt(d.aqi_forecast)}, ${d.aqi_category}`);
  const sw = $("#f-swatch");
  sw.textContent = d.aqi_category; sw.style.background = c.fill; sw.style.color = c.ink;
  $("#f-facts").innerHTML = `<span><b>80 % range</b> ${fmt(d.aqi_low80)}–${fmt(d.aqi_high80)}</span>
    <span><b>PM2.5</b> ${fmt(d.pm2_5_forecast)} µg/m³ · ${esc(d.pm2_5_category)}</span>
    <span class="muted">${fmt(d.wx_temp_mean, 1)} °C · RH ${fmt(d.wx_rh_mean)} % · wind ${fmt(d.wx_wind_mean, 1)} m/s · rain ${fmt(d.wx_precip_sum, 1)} mm</span>`;
  document.querySelectorAll("#f-cells .day").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.i === i)));
  document.querySelectorAll("#f-table tr[data-i]").forEach((r) => r.classList.toggle("sel", +r.dataset.i === i));
  $("#f-prev").disabled = i === 0; $("#f-next").disabled = i === F.days.length - 1;
}

/* ======================================================== LIVE */
async function loadLive(refresh = false) {
  const btn = $("#l-refresh");
  if (btn) { btn.disabled = true; btn.textContent = "Contacting data.gov.in…"; }
  try { renderLive(await api(`/api/live${refresh ? "?refresh=1" : ""}`)); }
  catch (e) { $("#view-live").innerHTML = errorBox(e); }
}

function renderLive(data) {
  const S = Object.fromEntries(data.sources.map((s) => [s.id, s]));
  const st = S.cpcb_datagov || {}, arch = S.cpcb_openaq_archive || {};
  const rd = st.reading;
  const stateLbl = { live: "Live", fallback: "Last logged", archive: "Archive", unavailable: "Unavailable", not_configured: "Not configured" };
  const stateCls = { live: "live", fallback: "fallback", archive: "archive", unavailable: "off", not_configured: "off" };
  const pols = (rd?.pollutants || []).filter((p) => p.subindex_avg != null).sort((a, b) => b.subindex_avg - a.subindex_avg);

  let notice = "";
  if (st.status === "live") notice = `<div class="notice"><span>Fetched from data.gov.in at <b>${esc(stamp(st.fetched_at))}</b> using the ${rd.key_type === "own" ? "team's API key" : "public demo key"}. Values are 24-hour CPCB sub-indices.</span></div>`;
  else if (st.status === "fallback") notice = `<div class="notice warn"><span><b>The data.gov.in feed didn't answer.</b> Showing the last reading the backend logged (${esc(stamp(rd?.last_update))}). Check the connection and fetch again.</span></div>`;
  else notice = `<div class="notice warn"><span><b>No live reading available.</b> The feed is unreachable and no reading has been logged yet. Run <code>python 06_forecast/forecast_next_15_days.py --refresh</code> once online.</span></div>`;

  const ad = arch.days || [];
  const map = (() => {
    const box = { la0: 22.25, la1: 22.36, lo0: 73.06, lo1: 73.26 }, W = 560, H = 330;
    const X = (lo) => ((lo - box.lo0) / (box.lo1 - box.lo0)) * W, Y = (la) => H - ((la - box.la0) / (box.la1 - box.la0)) * H;
    let s = `<rect width="${W}" height="${H}" fill="var(--g0)"/>`;
    for (let lo = 73.06; lo <= 73.261; lo += 0.02) s += `<line x1="${X(lo)}" x2="${X(lo)}" y1="0" y2="${H}" stroke="var(--g2)"/>`;
    for (let la = 22.25; la <= 22.361; la += 0.01) s += `<line x1="0" x2="${W}" y1="${Y(la)}" y2="${Y(la)}" stroke="var(--g2)"/>`;
    const b = [X(73.127), Y(22.2905)], p = [X(73.216285), Y(22.320153)];
    s += `<line x1="${b[0]}" y1="${b[1]}" x2="${p[0]}" y2="${p[1]}" stroke="var(--blue)" stroke-width="2.5"/>`;
    s += `<text x="${(b[0] + p[0]) / 2}" y="${(b[1] + p[1]) / 2 - 10}" text-anchor="middle" style="fill:var(--blue-ink);font-weight:600">9.8 km</text>`;
    s += `<rect x="${b[0] - 7}" y="${b[1] - 7}" width="14" height="14" fill="var(--g7)"/><text x="${b[0]}" y="${b[1] + 26}" text-anchor="middle" style="font-weight:600">Bhayli · forecast point</text>`;
    s += `<rect x="${p[0] - 7}" y="${p[1] - 7}" width="14" height="14" fill="var(--blue)"/><text x="${p[0]}" y="${p[1] - 16}" text-anchor="middle" style="font-weight:600">CPCB Bapunagar</text>`;
    s += `<text x="8" y="${H - 8}">Grid 0.02° × 0.01° · north up</text>`;
    return `<svg class="map" viewBox="0 0 ${W} ${H}" role="img" aria-label="Map: Bhayli forecast point and the CPCB Bapunagar station, 9.8 km apart">${s}</svg>`;
  })();

  $("#view-live").innerHTML = `
  <div class="page-head"><div><h1 id="live-title">Live stations</h1><p>Real-time readings straight from the source. The forecast's calibration uses this station.</p></div>
    <button class="btn primary" type="button" id="l-refresh">Fetch latest reading ${SLASH}</button></div>
  <section class="sheet station">
    <div class="station-main">
      <div><h2 style="font-size:22px">${esc(st.station || "CPCB Bapunagar")}</h2><p class="small muted">${esc(st.provider || "")}</p></div>
      <div style="display:flex;gap:10px;align-items:center"><span class="state ${stateCls[st.status] || "off"}">${stateLbl[st.status] || "Unknown"}</span><span class="small muted">Updated ${esc(stamp(rd?.last_update))}</span></div>
      <div class="numeral" id="l-num"></div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">${chip(rd?.category)}<span class="small">Led by <b>${esc(POL_NAMES[rd?.prominent] || rd?.prominent || "–")}</b></span></div>
      ${notice}
    </div>
    <div class="sheet-body">
      <div class="cells-top"><h2 style="font-size:18px;text-transform:uppercase;letter-spacing:.06em;color:var(--g7)">Pollutant sub-indices</h2><span class="small muted">0–500 CPCB scale · AQI = the highest</span></div>
      ${pols.length ? pols.map((p, i) => `<div class="pol ${i === 0 ? "top" : ""}"><span class="name">${esc(POL_NAMES[p.pollutant] || p.pollutant)}</span>
        <span class="trackwrap"><span class="track" style="position:absolute;inset:0"></span><span class="fill" style="position:absolute;left:0;top:3px;height:10px;width:${Math.min(100, p.subindex_avg / 5)}%"></span></span>
        <span class="n">${fmt(p.subindex_avg)}</span></div>`).join("") : `<p class="muted">No pollutant readings.</p>`}
      <p class="small muted" style="margin-top:12px">Range over the last 24 hours shown by CPCB: ${pols.map((p) => `${esc(POL_NAMES[p.pollutant] || p.pollutant)} ${fmt(p.subindex_min)}–${fmt(p.subindex_max)}`).join(" · ")}</p>
    </div>
  </section>
  <div class="split">
    ${sheet("Last 30 days at Bapunagar", `Station archive · up to ${arch.last_date ? dayLong(arch.last_date) : "–"}`, ad.length ? barChart({ w: 640, h: 260, labels: ad.map((d) => dd(d.date)), yMax: 350, yTicks: [0, 50, 100, 200, 300], xEvery: 3,
        stacks: [{ values: ad.map((d) => d.aqi), color: (i) => (CATS[ad[i].aqi_category] || CATS.Moderate).fill }], label: "Daily CPCB AQI at Bapunagar for the last 30 archived days" }) +
        `<p class="small muted" style="margin-top:8px">Daily AQI recomputed from CPCB hourly data (OpenAQ public archive, about 4 days behind real time). Colour = CPCB category.</p>
        <div class="table-wrap" style="margin-top:16px"><table><thead><tr><th>Date</th><th class="num">AQI</th><th>Category</th><th class="hide-sm">Led by</th><th class="num hide-sm">PM2.5</th><th class="num hide-sm">PM10</th></tr></thead><tbody>
        ${ad.slice(-10).reverse().map((d) => `<tr><td>${dayLong(d.date)}</td><td class="num"><b>${fmt(d.aqi)}</b></td><td>${chip(d.aqi_category)}</td><td class="hide-sm">${esc(POL_NAMES[d.prominent_pollutant] || d.prominent_pollutant || "–")}</td><td class="num hide-sm">${fmt(d.pm2_5)}</td><td class="num hide-sm">${fmt(d.pm10)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="muted">No archived days yet.</p>`)}
    ${sheet("Where the readings come from", "Bhayli is 9.8 km from the station", map + `<div class="sources-list" style="margin-top:16px">${data.sources.map((s) => `<div class="src"><div><h3>${esc(s.name)}</h3><p>${esc(s.provider)}${s.station ? ` · ${esc(s.station)}` : ""}</p>
      ${s.status === "not_configured" ? `<p>Ready for the team's API: add its URL and field names to <code>config/sources.json</code> and set <code>enabled</code> to true.</p>` : ""}
      ${s.note ? `<p>${esc(s.note)}</p>` : ""}${s.error && s.status !== "live" ? `<p>Feed status: ${esc(s.error)}</p>` : ""}</div>
      <span class="state ${stateCls[s.status] || "off"}">${stateLbl[s.status] || esc(s.status)}</span></div>`).join("")}</div>`)}
  </div>`;
  buildNumeral($("#l-num"), rd?.aqi, `Current AQI ${fmt(rd?.aqi)}`);
  $("#l-refresh").onclick = () => loadLive(true);
}

/* ======================================================== DRIVERS */
function renderDrivers(D) {
  const ev = D.evidence, gs = ev.ground_signature, rr = ev.rera_user_file, gr = ev.gujrera_team_file, vh = ev.vehicles, ri = ev.roads_industry, lc = ev.land_cover, bn = ev.burning;
  const area = D.rera_by_area, act = D.rera_active.filter((r, i) => i % 3 === 0);
  const ms = D.monthly_signature.filter((r) => r.date !== 1);
  const veh = D.vehicles, share = D.fuel_share;
  const fires = D.fires;
  const remedies = [
    ["Construction dust", "Strong", `Bhayli is #${rr.bhayli_rank_by_area} by projects (${rr.bhayli_projects}); PM10/PM2.5 ≈ ${gs.median_pm10_to_pm25_ratio}; PM10 above 100 µg/m³ on ${gs.days_pm10_above_naaqs_100} of ${gs.days_with_pm10} days`, "Feb–May, Oct–Nov", "Dust barriers and covering, water sprinkling, wheel-wash, enforce construction dust rules"],
    ["Road dust & traffic", "Strong", `CO leads the AQI on ${gs.prominent_pollutant_days.co} days; peaks at 7–9 am and ${gs.pm10_peak_hours.slice().sort()[0]}–${gs.pm10_peak_hours.slice().sort().pop()} h; registrations ${vh.annualised_total_2017.toLocaleString("en-IN")} → ${vh.annualised_total_2025.toLocaleString("en-IN")}/yr`, "Rush hours, winter", "Mechanical sweeping, paved shoulders, signal timing, public transport, faster EV uptake"],
    ["Winter stagnation", "Strong", `PM2.5 above 60 µg/m³ on ${gs.days_pm25_above_naaqs_60} days, Oct–Apr`, "Oct–Apr nights", "Forecast-triggered measures, e.g. pause dusty works on forecast Poor days"],
    ["Open & waste burning", "Medium", `Regional fires peak in Mar–May (100 km); local burning can't be measured from Bhuvan`, "Mar–May", "Waste-collection coverage, burning enforcement; field data needed"],
    ["Industry", "Moderate", `${ri.industrial_polygons_within_10km} industrial sites within 10 km; ground SO₂ is low`, "Year round", "Not a primary local driver on current evidence"],
    ["Green cover", "Context", `City trees ${lc.tree_share_2017_pct ?? lc["tree_share_2017_%"]} → ${lc["tree_share_2026_%"]} %; built-up ${lc["built_share_2017_%"]} → ${lc["built_share_2026_%"]} %`, "–", "Green buffers along major roads and around construction sites"],
  ];
  $("#view-drivers").innerHTML = `
  <div class="page-head"><div><h1 id="drivers-title">Drivers &amp; hotspots</h1><p>What pollutes Bhayli's air, for the Environmental Remedy module. These factors were also tested as forecast inputs; none improved accuracy, so they guide remedies rather than the forecast.</p></div></div>
  ${sheet("Sources and candidate remedies", "Evidence from CPCB, GujRERA, Vahan, OpenStreetMap, ISRO Bhuvan, Earth Engine", `<div class="table-wrap"><table class="stack"><thead><tr><th>Source</th><th>Evidence</th><th>What the data shows</th><th>When</th><th>Candidate remedies</th></tr></thead><tbody>
    ${remedies.map((r) => `<tr><td><b>${r[0]}</b></td><td data-k="Evidence">${r[1]}</td><td data-k="Data">${esc(r[2])}</td><td data-k="When">${r[3]}</td><td data-k="Remedies">${r[4]}</td></tr>`).join("")}</tbody></table></div>`)}
  <div class="split">
    ${sheet("Construction: projects by area", `Team GujRERA file · ${rr.projects} projects`, barChart({ w: 640, h: 280, labels: area.map((a) => a.Area), yMax: 60, yTicks: [0, 20, 40, 60],
      stacks: [{ values: area.map((a) => a.count), color: (i) => (area[i].Area === "Bhayli" ? "var(--blue)" : "var(--g3)") }], highlight: area.findIndex((a) => a.Area === "Bhayli"), valueLabels: true, label: "GujRERA projects by area, Bhayli highlighted" }) +
      `<p class="small muted" style="margin-top:8px">Bhayli leads with ${rr.bhayli_projects} projects (${rr["bhayli_share_%"]} % of the city). In the 2017–2026 list, PIN ${"391410"} is #${gr.pin_391410_rank} with ${gr.pin_391410_projects} projects.</p>`)}
    ${sheet("Active construction in Bhayli", "Projects under construction each month", lineChart({ w: 640, h: 280, labels: act.map((r) => (r.month.slice(5) === "01" ? r.month.slice(0, 4) : "")), yMax: 140, yTicks: [0, 35, 70, 105, 140], xEvery: 1,
      series: [{ values: act.map((r) => r.active_bhayli_391410), color: "var(--blue)", dots: true }], label: "Active GujRERA projects in Bhayli by month" }) +
      `<p class="small muted" style="margin-top:8px">${gr.active_bhayli_2017_01} active in Jan 2017, ${gr.active_bhayli_2026_12} in Dec 2026: rising again since 2024 while the city total falls. Bhayli holds ${gr["bhayli_share_of_city_active_2026_%"]} % of the city's active projects.</p>`)}
  </div>
  <div class="split">
    ${sheet("When pollution peaks in a day", "CPCB Bapunagar, 2026 hourly means", lineChart({ w: 640, h: 260, labels: D.diurnal.map((r) => r.hour), yMax: 140, yTicks: [0, 35, 70, 105, 140], xEvery: 3,
      series: [{ values: D.diurnal.map((r) => r.pm10), color: "var(--g7)" }, { values: D.diurnal.map((r) => r.pm2_5), color: "var(--blue)" }, { values: D.diurnal.map((r) => r.no2 * 4), color: "var(--g4)", dash: "6 4" }], label: "Average PM10, PM2.5 and NO2 by hour of day" }) +
      legend([["var(--g7)", "PM10 µg/m³"], ["var(--blue)", "PM2.5 µg/m³"], ["var(--g4)", "NO₂ × 4 (shape only)"]]) + `<p class="small muted" style="margin-top:8px">Morning (7–9 am) and late-evening (8–10 pm) peaks: traffic plus the shallow night-time mixing layer.</p>`)}
    ${sheet("Dust signature by month", "PM10 ÷ PM2.5 · above 2 = coarse dust dominates", barChart({ w: 640, h: 260, labels: ms.map((r) => ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][r.date]), yMax: 3, yTicks: [0, 1, 2, 3],
      stacks: [{ values: ms.map((r) => r.pm_ratio), color: (i, v) => (v > 2 ? "var(--g7)" : "var(--g3)") }], refLine: { v: 2, label: "2.0 · dust-led above" }, label: "PM10 to PM2.5 ratio by month" }) +
      `<p class="small muted" style="margin-top:8px">Median ratio ${gs.median_pm10_to_pm25_ratio}; dust-led from April to September (construction, roads, soil). January has only 2 days and is left out.</p>`)}
  </div>
  <div class="split">
    ${sheet("Traffic: new vehicles per year", "Vadodara RTO GJ6 · 2026 annualised from Jan–Sep", barChart({ w: 640, h: 270, labels: veh.map((r) => r.date), yMax: 160000, yTicks: [0, 40000, 80000, 120000, 160000],
      stacks: ["Petrol", "Diesel", "CNG", "Electric", "Hybrid"].map((k, j) => ({ values: veh.map((r) => r[k]), color: ["var(--g2)", "var(--g6)", "var(--g4)", "var(--blue)", "var(--g3)"][j] })), label: "New vehicle registrations by fuel and year" }) +
      legend([["var(--g2)", "Petrol", true], ["var(--g6)", "Diesel", true], ["var(--g4)", "CNG", true], ["var(--blue)", "Electric", true], ["var(--g3)", "Hybrid", true]]) +
      `<p class="small muted" style="margin-top:8px">EV share of new vehicles: ${vh["ev_share_2019_%"]} % (2019) → ${vh["ev_share_2022_%"]} % (2022) → ${vh["ev_share_2026_%"]} % (2026). Diesel ${vh["diesel_share_2017_%"]} % → ${vh["diesel_share_2026_%"]} %.</p>`)}
    ${sheet("Land use, Vadodara", "Dynamic World shares, %", lineChart({ w: 640, h: 270, labels: D.landcover.map((r) => r.year), yMax: 60, yTicks: [0, 15, 30, 45, 60], unit: "",
      series: [{ values: D.landcover.map((r) => r.dw_built_share), color: "var(--blue)", dots: true }, { values: D.landcover.map((r) => r.dw_crops_share), color: "var(--g4)", dash: "6 4" }, { values: D.landcover.map((r) => r.dw_trees_share), color: "var(--g7)" }], label: "Built-up, cropland and tree shares by year" }) +
      legend([["var(--blue)", "Built-up"], ["var(--g4)", "Cropland"], ["var(--g7)", "Trees"]]) + `<p class="small muted" style="margin-top:8px">Built-up ${lc["built_share_2017_%"]} → ${lc["built_share_2026_%"]} %, cropland ${lc["crop_share_2017_%"]} → ${lc["crop_share_2026_%"]} %. Night lights ${lc.nightlight_2017} → ${lc.nightlight_2025} (+60 %).</p>`)}
  </div>
  <div class="split three">
    ${sheet("Fires within 100 km", "ISRO Bhuvan · JPSS-1 VIIRS 375 m", barChart({ w: 420, h: 240, labels: fires.map((r) => String(r.date).slice(2)), yMax: 1600, yTicks: [0, 400, 800, 1200, 1600],
      stacks: [{ values: fires.map((r) => r.fires_within_100km), color: (i) => (fires[i].date >= 2025 ? "var(--g3)" : "var(--g5)") }], label: "Fire detections within 100 km of Bhayli per year" }) +
      `<p class="small muted" style="margin-top:8px">Within 25 km: ${fires.map((r) => r.fires_within_25km).join(", ")} (2019→2026). Bhuvan is a forest-fire product, so local crop and waste burning can't be measured; the lighter 2025–26 bars include non-forest fires the product added.</p>`)}
    ${sheet("Roads & industry near Bhayli", "OpenStreetMap", `<table><tbody>
      <tr><td>Road density within 3 km</td><td class="num"><b>${ri.road_density.within_3km.all_road_km_per_km2}</b> km/km²</td></tr>
      <tr><td>City average</td><td class="num">${ri.road_density.city_box_average.all_road_km_per_km2} km/km²</td></tr>
      <tr><td>Major roads within 3 km</td><td class="num">${ri.road_density.within_3km.major_road_km_per_km2} km/km²</td></tr>
      <tr><td>Industrial sites within 5 / 10 km</td><td class="num">${ri.industrial_polygons_within_5km} / <b>${ri.industrial_polygons_within_10km}</b></td></tr>
      <tr><td>Nearest industrial site</td><td class="num">${ri.nearest_industrial_km} km</td></tr></tbody></table>
      <p class="small muted" style="margin-top:10px">Named sites nearby: ${ri.nearest_named_industrial.map((n) => `${esc(n[0])} (${n[1]} km)`).join(", ")}.</p>`)}
    ${sheet("VMC civic works", "Awarded tenders by financial year", barChart({ w: 420, h: 240, labels: D.tenders.map((r) => r.financial_year), yMax: 150, yTicks: [0, 50, 100, 150],
      stacks: ["water", "drainage", "road", "building", "other"].map((k, j) => ({ values: D.tenders.map((r) => r[k]), color: ["var(--g4)", "var(--g6)", "var(--blue)", "var(--g3)", "var(--g2)"][j] })), label: "VMC awarded tenders by year and category" }) +
      legend([["var(--g4)", "Water", true], ["var(--g6)", "Drainage", true], ["var(--blue)", "Road", true], ["var(--g3)", "Building", true], ["var(--g2)", "Other", true]]) +
      `<p class="small muted" style="margin-top:8px">${ev.tenders.total} tenders; only ${ev.tenders.by_category.road} are road works. No award dates or values are published.</p>`)}
  </div>`;
}

/* ======================================================== DATA & EDA */
function renderData(D) {
  const kf = D.key_findings, gv = D.ground_validation;
  const tags = ["All", "CAMS", "ERA5", "IMD", "ISRO Bhuvan", "CPCB"];
  const s1 = D.stage1_test.filter((r) => r.target === "aqi" && (r.features === "AR+calendar+weather" || ["Persistence", "Climatology"].includes(r.model)));
  const s1u = [...new Map(s1.map((r) => [r.model, r])).values()].sort((a, b) => a.MAE - b.MAE);
  $("#view-data").innerHTML = `
  <div class="page-head"><div><h1 id="data-title">Data sources &amp; EDA</h1><p>Every dataset behind the forecast, why it was chosen, what was rejected, and what the exploratory analysis showed.</p></div></div>
  ${sheet("Datasets used", `${D.datasets.length} sources · Indian official sources wherever one exists`, `
    <div class="filters" role="group" aria-label="Filter datasets">${["All", "Indian official", "International"].map((t, i) => `<button class="filter" type="button" data-ds="${t}" aria-pressed="${i === 0}">${t}</button>`).join("")}</div>
    <div class="ds-head label"><span>Dataset</span><span>Provider</span><span>Role</span><span>Coverage</span><span></span></div>
    <div id="ds-list">${D.datasets.map((d) => `<details class="ds" data-origin="${esc(d.origin)}"><summary><span><b>${esc(d.name)}</b><br><span class="origin ${d.origin === "Indian official" ? "in" : ""}">${esc(d.origin)}</span></span><span class="small">${esc(d.provider)}</span><span class="small">${esc(d.role)}</span><span class="small muted">${esc(d.coverage)}${d.period ? `<br>${esc(d.period[0])} → ${esc(d.period[1])}` : ""}</span><span class="plus" aria-hidden="true"></span></summary>
      <div class="ds-body"><div><div class="label">Why it's legitimate</div><p>${esc(d.legitimacy)}</p></div><div><div class="label">Why this one</div><p>${esc(d.why)}</p></div><div><div class="label">Known limits</div><p>${esc(d.issue)}</p></div></div></details>`).join("")}</div>`)}
  ${sheet("Tested, replaced or rejected", "Every alternative that was tried or considered", `<div class="table-wrap"><table><thead><tr><th>Dataset or option</th><th>Outcome</th><th>Reason</th></tr></thead><tbody>
    ${D.rejected.map((r) => `<tr><td><b>${esc(r.name)}</b></td><td>${esc(r.status)}</td><td>${esc(r.reason)}</td></tr>`).join("")}</tbody></table></div>`)}
  <div class="split">
    ${sheet("Stage-1 accuracy, 2026 test year", "AQI, average over 15 days, observed weather", `<div class="table-wrap"><table><thead><tr><th>Model</th><th class="num">MAE</th><th class="num">R²</th><th class="num">Category correct</th></tr></thead><tbody>
      ${s1u.map((r) => `<tr class="${r.model === "LightGBM" ? "sel" : ""}"><td><b>${esc(r.model)}</b>${r.model === "LightGBM" ? " · selected" : ""}</td><td class="num">${fmt(r.MAE, 1)}</td><td class="num">${fmt(r.R2, 2)}</td><td class="num">${fmt(100 * r.cat_accuracy, 1)} %</td></tr>`).join("")}</tbody></table></div>
      <p class="small muted" style="margin-top:10px">MAE in AQI points; lower is better. Persistence = "tomorrow equals today"; climatology = the usual value for that time of year.</p>`)}
    ${sheet("Is the ground data trustworthy?", "CPCB Bapunagar vs the official bulletin", gv.computed_vs_bulletin ? `<div class="table-wrap"><table><tbody>
      <tr><td>Days compared</td><td class="num">${gv.computed_vs_bulletin.n_days}</td></tr>
      <tr><td>Correlation with CPCB bulletin</td><td class="num"><b>${gv.computed_vs_bulletin.pearson_r}</b></td></tr>
      <tr><td>Average difference</td><td class="num">${gv.computed_vs_bulletin.MAE} AQI</td></tr>
      <tr><td>Same category</td><td class="num">${gv.computed_vs_bulletin["same_category_%"]} %</td></tr>
      <tr><td>Ground PM10 vs CAMS</td><td class="num">${gv.cams_vs_ground["PM10 ug/m3"].ground_mean} vs ${gv.cams_vs_ground["PM10 ug/m3"].cams_mean} µg/m³</td></tr>
      <tr><td>Ground AQI vs CAMS (2026 mean)</td><td class="num">${gv.cams_vs_ground.AQI.ground_mean} vs ${gv.cams_vs_ground.AQI.cams_mean}</td></tr></tbody></table></div>
      <p class="small muted" style="margin-top:10px">CAMS gets the timing right but misses dust and local traffic, so the forecast is calibrated to this station.</p>` : `<p class="muted">Validation results not found.</p>`)}
  </div>
  ${sheet("Exploratory analysis", `${D.figures.length} charts · click to enlarge`, `
    <div class="filters" role="group" aria-label="Filter charts by dataset">${tags.map((t, i) => `<button class="filter" type="button" data-tag="${t}" aria-pressed="${i === 0}">${t}</button>`).join("")}</div>
    <div class="gallery" id="gallery">${D.figures.map((f, i) => `<figure class="fig" data-ds="${esc(f.dataset)}" style="margin:0">
      <button type="button" data-fig="${i}" aria-label="Enlarge: ${esc(f.title)}">${f.exists ? `<img src="${f.url}" alt="${esc(f.title)}" loading="lazy">` : `<div class="loading">Figure not generated yet</div>`}</button>
      <figcaption class="cap"><span class="tag">${esc(f.dataset)}</span><h3>${esc(f.title)}</h3><p>${esc(f.spread)}</p><p class="dec">→ ${esc(f.decision)}</p></figcaption></figure>`).join("")}</div>`)}
  <p class="small muted" style="margin-top:12px">${kf.climatology_corr_leave_one_year_out ? `Persistence beats a fair climatology (r ${kf.climatology_corr_leave_one_year_out}) only up to ${kf.persistence_beats_climatology_up_to_h} days ahead; beyond that the forecast relies on weather and season.` : ""}</p>`;

  const wire = (sel, attr, apply) => $(sel).addEventListener("click", (e) => {
    const b = e.target.closest(`[${attr}]`); if (!b) return;
    b.parentElement.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    apply(b.getAttribute(attr));
  });
  wire("#view-data .filters[aria-label='Filter datasets']", "data-ds", (t) => document.querySelectorAll("#ds-list details").forEach((d) => (d.hidden = t !== "All" && d.dataset.origin !== t)));
  wire("#view-data .filters[aria-label='Filter charts by dataset']", "data-tag", (t) => document.querySelectorAll("#gallery .fig").forEach((f) => (f.hidden = t !== "All" && !f.dataset.ds.includes(t))));
  $("#gallery").addEventListener("click", (e) => {
    const b = e.target.closest("[data-fig]"); if (!b) return;
    const f = D.figures[+b.dataset.fig]; if (!f.exists) return;
    const img = document.createElement("img"); img.src = f.url; img.alt = f.title;
    $("#zoom-media").replaceChildren(img); $("#zoom-title").textContent = f.title; $("#zoom-cap").textContent = `${f.dataset} · ${f.spread}`;
    $("#zoom").showModal();
  });
}

/* ======================================================== shared bits for the new views */
/* horizontal % bars: items [{answer, pct, n}] */
function hbars(items, { color = "var(--blue)", max = 100, highlight = [], note = (x) => `${fmt(x.pct)} %` } = {}) {
  return `<div class="hbars">${items.map((x) => `<div class="hb ${highlight.includes(x.answer ?? x.group) ? "hi" : ""}">
    <span class="hb-l">${esc(x.answer ?? x.group)}</span>
    <span class="hb-t"><span class="hb-f" style="width:${Math.min(100, (100 * x.pct) / max)}%;background:${color}"></span></span>
    <span class="hb-v">${note(x)}</span></div>`).join("")}</div>`;
}
/* one 100 % stacked bar with a legend: parts [{answer, pct}], colours aligned */
function stack100(label, parts, colors) {
  return `<div class="s100"><span class="s100-l">${esc(label)}</span><span class="s100-bar">${parts.map((p, i) => p.pct > 0 ? `<span style="width:${p.pct}%;background:${colors[i]}" title="${esc(p.answer)} ${fmt(p.pct)} %">${p.pct >= 7 ? `${fmt(p.pct)}%` : ""}</span>` : "").join("")}</span></div>`;
}
const stackLegend = (parts, colors) => legend(parts.map((p, i) => [colors[i], p.answer, true]));
const pval = (ct) => `<span class="pv ${ct.significant ? "sig" : ""}">${ct.significant ? "Significant" : "Not significant"} · p = ${ct.p_value}</span>`;
const conclusion = (text) => `<p class="concl"><b>→</b> ${text}</p>`;
const findPct = (arr, ans) => (arr.find((x) => x.answer === ans) || {}).pct;

/* ======================================================== ON GROUND SURVEY */
function renderSurvey(S) {
  const pc = S.perception, ct = S.crosstabs, fr = S.frequency;
  const RATE = ["Very good", "Good", "Average", "Bad", "Very bad", "Not sure"];
  const RATE_C = ["var(--c-good)", "var(--c-sat)", "var(--c-mod)", "var(--c-poor)", "var(--c-vpoor)", "var(--g2)"];
  const FREQ_C = ["var(--g7)", "var(--g5)", "var(--g3)", "var(--g2)", "var(--g0)"];
  const order = (arr, keys) => keys.map((k) => arr.find((x) => x.answer === k) || { answer: k, pct: 0 });
  const dist = (rows) => rows.map((r) => ({ ...r, group: `${r.group} (n=${r.n})` }));
  const aqiAw = S.awareness.aqi, pmAw = S.awareness.pm25;
  const symptomsShown = S.health.filter((h) => !["None of these", "Prefer not to answer"].includes(h.answer));

  $("#view-survey").innerHTML = `
  <div class="page-head"><div><h1 id="survey-title">On ground survey</h1>
    <p>What ${S.survey.responses} households in Vasna–Bhayli told our ${S.survey.surveyors} surveyors on 8–9 Dec 2026, set against what the instruments measure.</p></div></div>
  <div class="readouts four">
    <div class="readout"><span class="v">${fmt(pc.good_before_pct)}→${fmt(pc.good_now_pct)}%</span><span class="t">Rate the air good</span><span class="d">a few years ago → now</span></div>
    <div class="readout"><span class="v">${fmt(findPct(fr.freq_dust, "Daily"))}%</span><span class="t">See dust every day</span><span class="d">another ${fmt(findPct(fr.freq_dust, "Often"))} % often</span></div>
    <div class="readout"><span class="v">${fmt(S.respiratory_pct)}%</span><span class="t">Cough, wheeze or throat trouble</span><span class="d">in the household</span></div>
    <div class="readout"><span class="v">${fmt(findPct(aqiAw, "Check it regularly"))}%</span><span class="t">Check the AQI regularly</span><span class="d">${fmt(findPct(aqiAw, "Never heard of it"))} % never heard of it</span></div>
  </div>
  ${sheet("Then vs now", `How residents rate their locality's air · ${pc.n_rated_both} rated both`, `
    ${stack100("A few years ago", order(S.perception.before, RATE), RATE_C)}
    ${stack100("Now", order(S.perception.now, RATE), RATE_C)}
    ${stackLegend(order(S.perception.now, RATE), RATE_C)}
    ${conclusion(`<b>${fmt(pc.worse_pct)} %</b> rate the air worse than a few years ago, ${fmt(pc.same_pct)} % the same, ${fmt(pc.better_pct)} % better. "Bad" or "very bad" went from ${fmt(pc.bad_before_pct)} % to <b>${fmt(pc.bad_now_pct)} %</b>.`)}
    <p class="small muted" style="margin-top:6px">City-scale satellite and model records show no clear pollution trend since 2022 (see Outlook). The worsening people feel is most likely local: dust and traffic right next to homes.</p>`)}
  <div class="split">
    ${sheet("What residents blame", "Major sources, select all that apply", hbars(S.sources, { highlight: ["Vehicle emissions", "Construction dust", "Road dust"] }) +
      conclusion("Residents and instruments agree: <b>traffic</b> (CO sets the CPCB AQI on 55 % of days) and <b>dust</b> (PM10 is about 2.1 × PM2.5, Bhayli is the city's #1 construction hotspot)."))}
    ${sheet("Is traffic growing?", "Vehicle traffic and smoke vs 2–3 years ago", hbars(S.traffic_change, { color: "var(--g6)" }) +
      conclusion(`<b>${fmt(findPct(S.traffic_change, "Much more") + findPct(S.traffic_change, "Slightly more"))} %</b> see more traffic. New-vehicle registrations in Vadodara stay at their highest level.`))}
  </div>
  <div class="split">
    ${sheet("Living next to construction", "Households seeing dust every day, by distance to the nearest site", hbars(dist(ct.daily_dust_by_construction_distance.rows), { color: "var(--c-poor)" }) +
      `<div style="margin-top:8px">${pval(ct.daily_dust_by_construction_distance)}</div>` +
      conclusion(`Within 100 m of a site, <b>${fmt(ct.daily_dust_by_construction_distance.rows[0].pct)} %</b> see dust daily, against ${fmt(ct.daily_dust_by_construction_distance.rows[ct.daily_dust_by_construction_distance.rows.length - 1].pct)} % with no site nearby.`))}
    ${sheet("How fast dust comes back", "After cleaning window sills or parked vehicles", hbars(S.dust_settles, { color: "var(--g6)" }) +
      `<div style="margin-top:14px" class="label">Same day, by distance to construction</div>` + hbars(dist(ct.same_day_dust_by_construction_distance.rows), { color: "var(--c-poor)" }) +
      `<div style="margin-top:8px">${pval(ct.same_day_dust_by_construction_distance)}</div>`)}
  </div>
  <div class="split">
    ${sheet("Health effects", "Problems faced in the family, select all that apply", hbars(symptomsShown, { color: "var(--c-vpoor)" }) +
      `<p class="small muted" style="margin-top:8px">${fmt(findPct(S.health, "None of these"))} % reported none; ${fmt(findPct(S.health, "Prefer not to answer"))} % preferred not to answer.</p>`)}
    ${sheet("Near a main road", "Any respiratory symptom, by distance to the main road", hbars(dist(ct.symptoms_by_road_distance.rows), { color: "var(--c-vpoor)" }) +
      `<div style="margin-top:8px">${pval(ct.symptoms_by_road_distance)}</div>` +
      conclusion("Homes within 500 m of a main road report breathing symptoms more often. The far groups are small, so read them as a direction, not an exact rate."))}
  </div>
  <div class="split">
    ${sheet("When it's worst", "Time of day residents notice more dust or pollution", hbars(S.time_of_day, { highlight: ["Evening"] }) +
      conclusion("The evening peak matches the CPCB station: PM10 and NO₂ peak at 8–10 pm, when traffic is heavy and the air near the ground is still."))}
    ${sheet("Festivals", "When pollution rises, select all that apply", hbars(S.festivals, { highlight: ["Diwali"] }) +
      conclusion(`<b>${fmt(findPct(S.festivals, "Diwali"))} %</b> name Diwali. CPCB measured ground PM2.5 at about twice the normal level at Diwali 2026.`))}
  </div>
  <div class="split">
    ${sheet("Do people know the numbers?", "Awareness of AQI and PM2.5", `
      ${stack100("AQI", aqiAw, ["var(--blue)", "var(--g4)", "var(--g3)", "var(--g2)"])}${stackLegend(aqiAw, ["var(--blue)", "var(--g4)", "var(--g3)", "var(--g2)"])}
      <div style="height:14px"></div>
      ${stack100("PM2.5", pmAw, ["var(--blue)", "var(--g3)", "var(--g2)"])}${stackLegend(pmAw, ["var(--blue)", "var(--g3)", "var(--g2)"])}
      ${conclusion(`Only <b>${fmt(findPct(aqiAw, "Check it regularly"))} %</b> check the AQI regularly and ${fmt(findPct(pmAw, "No"))} % have never heard of PM2.5. A daily, simple forecast message would reach most homes for the first time.`)}`)}
    ${sheet("How people protect themselves", "Measures taken, select all that apply", hbars(S.measures, { color: "var(--g6)", highlight: ["No specific measures"] }) +
      conclusion(`<b>${fmt(findPct(S.measures, "No specific measures"))} %</b> take no step at all, and only ${fmt(findPct(S.measures, "Air purifier"))} % use a purifier.`))}
  </div>
  <div class="split">
    ${sheet("What residents want done", "The one action that would help the area most", hbars(S.best_action, { highlight: ["Covering construction sites", "Planting more trees"] }) +
      conclusion("Covering construction sites and planting trees tie for first place, then road cleaning. All three target dust, the problem residents see every day."))}
    ${sheet("How it affects daily life", "Share answering 'a lot' or 'moderately'", hbars([
      { answer: "Keeping windows and doors closed", pct: findPct(S.effects.eff_windows, "A lot") + findPct(S.effects.eff_windows, "Moderately") },
      { answer: "Avoiding outdoor activities", pct: findPct(S.effects.eff_outdoor, "A lot") + findPct(S.effects.eff_outdoor, "Moderately") },
      { answer: "Comfort at home", pct: findPct(S.effects.eff_comfort, "A lot") + findPct(S.effects.eff_comfort, "Moderately") },
    ], { color: "var(--g6)" }) + `<div style="margin-top:14px" class="label">Greenery near home</div>` + hbars(S.greenery, { color: "var(--c-good)" }))}
  </div>
  ${sheet("Conclusions", "Simple takeaways for the remedy module", `<div class="prose">
    <p><b>1. Dust is the everyday problem.</b> Half the homes see it daily, and it's strongly tied to living near a construction site. Site covering, sprinkling and road cleaning are what residents ask for, and what the data supports.</p>
    <p><b>2. Traffic is the other half.</b> Most residents see more traffic, homes near main roads report more symptoms, and the CPCB station is CO-led with rush-hour peaks.</p>
    <p><b>3. People feel a big decline that city-wide data doesn't show.</b> The local, close-to-home sources above are the likely reason. A low-cost sensor in Bhayli would settle it.</p>
    <p><b>4. Awareness is the cheapest win.</b> Few people check the AQI and a third take no precautions. Simple daily guidance (see Outlook &amp; remedies) can change that.</p></div>`)}
  ${sheet("Who answered", `${S.survey.responses} households · ${esc(S.survey.note)}`, `<div class="split three flat">
    <div><div class="label">Area (from the written locality)</div>${hbars(S.survey.zones.map((z) => ({ ...z })), { color: "var(--g4)", max: Math.max(...S.survey.zones.map((z) => z.pct)), note: (x) => x.n })}</div>
    <div><div class="label">Age group</div>${hbars(S.respondents.age, { color: "var(--g4)", max: 50 })}</div>
    <div><div class="label">Distance to a construction site</div>${hbars(S.proximity.dist_construction, { color: "var(--g4)", max: 50 })}</div></div>`)}`;
}

/* ======================================================== OUTLOOK & REMEDIES */
function rangeBars({ w = 1200, h = 300, rows, yMax = 250, label }) {
  // rows: [{label, v, lo, hi, cat, hatch}] -> bar per month with a low-high whisker
  const m = { l: 44, r: 12, t: 14, b: 34 }, bw = (w - m.l - m.r) / rows.length;
  const y = (v) => h - m.b - (Math.min(v, yMax) / yMax) * (h - m.t - m.b);
  let s = axisY(m.l, w - m.r, y, yMax, [0, 50, 100, 150, 200, 250]);
  s += `<defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="rgba(17,20,24,.28)" stroke-width="1.5"/></pattern></defs>`;
  rows.forEach((r, i) => {
    const x0 = m.l + i * bw;
    if (r.v == null) { s += `<text x="${x0 + bw / 2}" y="${y(10)}" text-anchor="middle" style="fill:var(--g4)">n/a</text>`; }
    else {
      const fill = (CATS[r.cat] || CATS.Moderate).fill;
      s += `<rect x="${x0 + bw * 0.2}" y="${y(r.v)}" width="${bw * 0.6}" height="${y(0) - y(r.v)}" fill="${fill}" stroke="var(--g7)" stroke-width="1"/>`;
      if (r.hatch) s += `<rect x="${x0 + bw * 0.2}" y="${y(r.v)}" width="${bw * 0.6}" height="${y(0) - y(r.v)}" fill="url(#hatch)"/>`;
      if (r.lo != null) s += `<line x1="${x0 + bw / 2}" x2="${x0 + bw / 2}" y1="${y(r.hi)}" y2="${y(r.lo)}" stroke="var(--g7)" stroke-width="1.5"/><line x1="${x0 + bw / 2 - 5}" x2="${x0 + bw / 2 + 5}" y1="${y(r.hi)}" y2="${y(r.hi)}" stroke="var(--g7)" stroke-width="1.5"/><line x1="${x0 + bw / 2 - 5}" x2="${x0 + bw / 2 + 5}" y1="${y(r.lo)}" y2="${y(r.lo)}" stroke="var(--g7)" stroke-width="1.5"/>`;
    }
    s += `<text x="${x0 + bw / 2}" y="${h - 18}" text-anchor="middle">${esc(r.label)}</text>`;
    if (r.year) s += `<text x="${x0 + bw / 2}" y="${h - 3}" text-anchor="middle" style="fill:var(--g7);font-weight:600">${r.year}</text>`;
    if (r.seam) s += `<line x1="${x0}" x2="${x0}" y1="${m.t}" y2="${h - m.b}" stroke="var(--g7)" stroke-width="2"/>`;
  });
  s += `<line x1="${m.l}" x2="${w - m.r}" y1="${h - m.b}" y2="${h - m.b}" stroke="var(--g7)" stroke-width="1.5"/>`;
  return svgEl(w, h, s, label);
}

function trendMini(O, key, { digits = 0, yMax } = {}) {
  const sr = O.series[key], r = O.summary.find((x) => x.series === key);
  const hist = sr.history, proj = sr.projection;
  const labels = [...hist.map((p) => p.month), ...proj.map((p) => p.month)];
  const n = hist.length;
  const all = [...hist.map((p) => p.value), ...proj.map((p) => p.high80)];
  const top = yMax || Math.ceil((Math.max(...all) * 1.1) / 10 ** Math.floor(Math.log10(Math.max(...all)))) * 10 ** Math.floor(Math.log10(Math.max(...all)));
  const ticks = [0, top / 4, top / 2, (3 * top) / 4, top];
  const chart = lineChart({ w: 560, h: 220, labels: labels.map((l) => (l.endsWith("-01") ? l.slice(0, 4) : "")), yMax: top, yTicks: ticks.map((t) => +t.toFixed(digits + (top < 2 ? 2 : 0))), xEvery: 1,
    series: [{ values: [...hist.map((p) => p.value), ...proj.map(() => null)], color: "var(--g7)", width: 1.5 },
      { values: [...hist.map(() => null), ...proj.map((p) => p.mean)], color: "var(--blue)", width: 2.5 },
      { values: [...hist.map(() => null), ...proj.map((p) => p.high80)], color: "var(--blue)", width: 1, dash: "3 3" },
      { values: [...hist.map(() => null), ...proj.map((p) => p.low80)], color: "var(--blue)", width: 1, dash: "3 3" }],
    label: `${r.label}: monthly history and 2027–28 projection` });
  const verdictCls = r.projection === "trend" ? "sig" : "";
  return `<div class="mini"><div class="mini-h"><h3>${esc(r.label)}</h3><span class="pv ${verdictCls}">${esc(r.direction)}</span></div>${chart}
    <p class="small muted">${esc(r.start)} → ${esc(r.end)} · long-term ${r.slope_pct_per_year > 0 ? "+" : ""}${fmt(r.slope_pct_per_year, 1)} %/yr (p = ${r.p_value}) · 2026 avg ${fmt(r.mean_2026, digits)} → 2028 ${fmt(r.mean_2028, digits)} ${esc(r.unit)}</p></div>`;
}

function renderOutlook({ outlook: O, remedies: R }) {
  const g = O.ground_outlook;
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const rows = g.map((r, i) => ({ label: MON[+r.month.slice(5) - 1], year: r.month.endsWith("-01") || i === 0 ? r.month.slice(0, 4) : "", v: r.aqi_expected, lo: r.aqi_low, hi: r.aqi_high, cat: r.category_expected, seam: i === 12 }));
  const worst = g.slice(0, 12).filter((r) => r.aqi_expected).sort((a, b) => b.aqi_expected - a.aqi_expected);
  const verdict = (r) => r.projection === "trend" ? (r.slope_per_year > 0 ? "Rising" : "Falling") : (r.p_value < 0.05 ? "Not held" : "Flat");
  const groups = { pollution: "Pollution", regional: "Regional reference", driver: "Driver", weather: "Weather" };

  $("#view-outlook").innerHTML = `
  <div class="page-head"><div><h1 id="outlook-title">Outlook &amp; remedies</h1><p>Where Vadodara's air is heading in 2027–28, and what residents, builders and the city can do about it.</p></div>
    <button class="btn primary" type="button" data-ask>Ask the assistant ${SLASH}</button></div>
  ${sheet("In short", "", `<div class="prose">${R.headline.map((t) => `<p>${esc(t)}</p>`).join("")}</div>`)}
  ${sheet("2027–28 month by month at the CPCB station", "Expected monthly AQI · bar = 2026 level · whisker = normal year-to-year range", rangeBars({ rows, label: "Expected monthly CPCB AQI for 2027 and 2028 with year-to-year range" }) +
    `<p class="small muted" style="margin-top:8px">No pollution series showed a trend that held up in testing, so the best estimate is the 2026 pattern measured at CPCB Bapunagar. The whiskers show how much each month varied between 2022 and 2026. January has no 2026 baseline. Worst months: ${worst.slice(0, 3).map((r) => `${MON[+r.month.slice(5) - 1]} (~${fmt(r.aqi_expected)})`).join(", ")}; cleanest: ${worst.slice(-2).reverse().map((r) => `${MON[+r.month.slice(5) - 1]} (~${fmt(r.aqi_expected)})`).join(", ")}.</p>`)}
  ${sheet("Trend signals, 2017–2026", "A trend is projected only if it's significant AND beats 'repeat last year' in a 2025–26 test", `<div class="table-wrap"><table><thead><tr><th>Series</th><th class="hide-sm">Type</th><th class="hide-sm">Data</th><th class="num">Long-term %/yr</th><th class="num hide-sm">p</th><th>Verdict</th><th class="num hide-sm">2026</th><th class="num hide-sm">2028</th></tr></thead><tbody>
    ${O.summary.map((r) => `<tr><td><b>${esc(r.label)}</b></td><td class="hide-sm">${groups[r.group]}</td><td class="hide-sm">${esc(r.start)} → ${esc(r.end)}</td><td class="num">${r.slope_pct_per_year > 0 ? "+" : ""}${fmt(r.slope_pct_per_year, 1)}</td><td class="num hide-sm">${r.p_value}</td><td><span class="pv ${r.projection === "trend" ? "sig" : ""}">${verdict(r)}</span></td><td class="num hide-sm">${fmt(r.mean_2026, r.mean_2026 < 2 ? 2 : 0)}</td><td class="num hide-sm">${fmt(r.mean_2028, r.mean_2028 < 2 ? 2 : 0)}</td></tr>`).join("")}</tbody></table></div>
    <p class="small muted" style="margin-top:8px"><b>Rising/Falling</b> = trend projected. <b>Not held</b> = a long-term slope exists but didn't hold in the 2025–26 test (cycles, recent levelling), so the latest year is repeated. <b>Flat</b> = no significant slope. ${esc(O.method)}</p>`)}
  <div class="split">${sheet("Aerosol and traffic", "Monthly history (black) and 2027–28 projection (blue, dashed = 80 % range)", trendMini(O, "merra2_aod", { digits: 2, yMax: 1.4 }) + trendMini(O, "veh_regs"))}
    ${sheet("Construction and urban activity", "Same layout", trendMini(O, "rera_bhayli", { yMax: 140 }) + trendMini(O, "nightlight", { digits: 1 }))}</div>
  ${sheet("Precautions by AQI level", "What to do on each kind of day · CPCB categories", `<div class="prec">${R.precautions_by_category.map((p) => `<div class="prec-row">${chip(p.category)}<span class="small muted">${esc(p.range)}</span><p>${esc(p.advice)}</p></div>`).join("")}</div>`)}
  ${sheet("Precautions for households", "Practical steps, with the evidence behind each", `<div class="cards">${R.household_precautions.map((p, i) => `<article class="card"><span class="card-n">${String(i + 1).padStart(2, "0")}</span><h3>${esc(p.title)}</h3><p>${esc(p.text)}</p><p class="small muted ev">${esc(p.evidence)}</p></article>`).join("")}</div>`)}
  ${sheet("Remedies by source", "Click a source for the evidence and the actions", R.remedies_by_source.map((r, i) => `<details class="rem" ${i < 2 ? "open" : ""}><summary><span class="rem-s">${esc(r.source)}</span><span class="pv ${r.priority === "High" ? "sig" : ""}">${esc(r.priority)}</span><span class="plus" aria-hidden="true"></span></summary>
    <div class="rem-b"><div><div class="label">Evidence</div><p>${esc(r.evidence)}</p></div><div><div class="label">Actions</div><ul>${r.actions.map((a) => `<li>${esc(a)}</li>`).join("")}</ul></div></div></details>`).join(""))}
  <div class="split">${sheet("Who does what", "", `<div class="table-wrap"><table class="stack"><tbody>${R.who_does_what.map((w) => `<tr><td><b>${esc(w.who)}</b></td><td data-k="Role">${esc(w.what)}</td></tr>`).join("")}</tbody></table></div>`)}
    ${sheet("Through the year", "", `<div class="prose"><p>${esc(R.seasonal_calendar_note)}</p><p class="small muted" style="margin-top:10px">${esc(R.basis)}</p>
      <p style="margin-top:14px"><button class="btn" type="button" data-ask>Ask a question about this ${SLASH}</button></p></div>`)}</div>`;
}

/* ======================================================== CHAT (full page) */
const CHAT = { messages: [], busy: false, ctrl: null, models: null };
const SUGGEST = ["What is the AQI right now, and is it OK to go for a walk?", "Is it safe for children to play outside this week?", "Which months of 2027 will have the worst air?", "What can our housing society do about construction dust?", "Which mask should I use, and when?", "Why do residents feel the air got worse?", "Diwali precautions for someone with asthma"];

/* small, safe markdown for chat answers: everything is escaped first, then
   bold / italics / code, headings, bullet and numbered lists, tables, quotes, dividers */
function md(text) {
  const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|[\s(])\*(?!\s)(.+?)\*(?=[\s).,;:!?]|$)/g, "$1<i>$2</i>").replace(/`([^`]+)`/g, "<code>$1</code>");
  const cells = (row) => row.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  const isSep = (row) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(row);
  const lines = text.split(/\r?\n/), out = [];
  let list = null;
  const close = () => { if (list) { out.push(`</${list}>`); list = null; } };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    // table: header row, separator row, then body rows starting with "|"
    if (line.trim().startsWith("|") && i + 1 < lines.length && isSep(lines[i + 1])) {
      close();
      const head = cells(line), body = [];
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith("|")) body.push(cells(lines[i++]));
      i--;
      out.push(`<div class="table-wrap"><table><thead><tr>${head.map((h) => `<th>${inline(h)}</th>`).join("")}</tr></thead><tbody>${body.map((r) => `<tr>${r.map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
      continue;
    }
    const ul = line.match(/^\s*[-*•]\s+(.*)/), ol = line.match(/^\s*\d+[.)]\s+(.*)/), hd = line.match(/^\s*#{1,4}\s+(.*)/), bq = line.match(/^\s*>\s?(.*)/);
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) { close(); out.push("<hr>"); }
    else if (ul || ol) { const t = ul ? "ul" : "ol"; if (list !== t) { close(); out.push(`<${t}>`); list = t; } out.push(`<li>${inline((ul || ol)[1])}</li>`); }
    else if (hd) { close(); out.push(`<h4>${inline(hd[1])}</h4>`); }
    else if (bq) { close(); out.push(`<blockquote>${inline(bq[1])}</blockquote>`); }
    else if (line.trim() === "") { close(); }
    else { close(); out.push(`<p>${inline(line)}</p>`); }
  }
  close();
  return out.join("");
}

function chatRender() {
  const log = $("#chat-log");
  if (!CHAT.messages.length) {
    log.innerHTML = `<div class="chat-empty"><h3>Ask about Bhayli's air</h3><p class="muted">Answers use this project's forecast, 2027–28 outlook, survey and remedies, and can check live CPCB readings, the weather forecast and the CAMS air-quality forecast.</p>
      <div class="chips">${SUGGEST.map((q) => `<button class="filter" type="button" data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div></div>`;
    return;
  }
  log.innerHTML = CHAT.messages.map((m) => `<div class="msg ${m.role}${m.error ? " err" : ""}"><div class="who label">${m.role === "user" ? "You" : "Assistant"}${m.model ? ` · <span class="mdl">${esc(m.model.replace(":free", ""))}</span>` : ""}</div>
    ${m.tools?.length ? `<div class="tools">${m.tools.map((t) => `<span class="tool-chip">✓ ${esc(t)}</span>`).join("")}</div>` : ""}
    <div class="body">${m.role === "user" ? `<p>${esc(m.content)}</p>` : m.content ? md(m.content) : `<p class="muted typing">${m.tools?.length ? "Reading live data" : m.thinking ? "The model is reasoning" : "Waiting for a free model"} · <span data-elapsed>${Math.round((Date.now() - (m.t0 || Date.now())) / 1000)}</span> s</p>`}</div></div>`).join("");
  log.scrollTop = log.scrollHeight;
}

async function chatModels() {
  if (CHAT.models) return;
  try {
    const d = await api("/api/chat/models");
    CHAT.models = d.models;
    $("#chat-model").innerHTML = `<option value="">Auto (best free)</option>` + d.models.map((m) => `<option value="${esc(m.id)}">${esc(m.name)}</option>`).join("");
    if (!d.configured) CHAT.notice = "The assistant isn't configured: add OPENROUTER_API_KEY to the project's .env and restart the dashboard.";
  } catch { CHAT.models = null; }
}

function setBusy(b) {
  CHAT.busy = b;
  $("#chat-send").textContent = b ? "Stop" : "Send";
  $("#chat-input").disabled = false;
}

async function chatSend(text) {
  text = (text || "").trim();
  if (!text || CHAT.busy) return;
  CHAT.messages.push({ role: "user", content: text });
  const reply = { role: "assistant", content: "", t0: Date.now() };
  CHAT.messages.push(reply);
  $("#chat-input").value = ""; autoGrow();
  chatRender(); setBusy(true);
  const tick = setInterval(() => { const el = document.querySelector("#chat-log [data-elapsed]"); if (el) el.textContent = Math.round((Date.now() - reply.t0) / 1000); }, 1000);
  CHAT.ctrl = new AbortController();
  try {
    const history = CHAT.messages.filter((m) => m !== reply && !m.error).map(({ role, content }) => ({ role, content }));
    const r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ messages: history, model: $("#chat-model").value || null }), signal: CHAT.ctrl.signal });
    if (!r.ok || !r.body) throw new Error((await r.json().catch(() => ({}))).error || `Request failed (${r.status})`);
    const reader = r.body.getReader(), dec = new TextDecoder();
    let buf = "", pending = false;
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n")) >= 0) {
        const line = buf.slice(0, i); buf = buf.slice(i + 1);
        if (!line.trim()) continue;
        const ev = JSON.parse(line);
        if (ev.t === "delta") reply.content += ev.v;
        else if (ev.t === "model") reply.model = ev.v;
        else if (ev.t === "thinking") reply.thinking = true;
        else if (ev.t === "tool") (reply.tools ||= []).push(ev.v);
        else if (ev.t === "error") { reply.content = ev.v; reply.error = true; }
      }
      if (!pending) { pending = true; requestAnimationFrame(() => { pending = false; chatRender(); }); }
    }
    if (!reply.content) { reply.content = "No answer came back. Try again or pick another model."; reply.error = true; }
  } catch (e) {
    if (e.name === "AbortError") { reply.content = (reply.content || "") + "\n\n*(stopped)*"; }
    else { reply.content = e.message || "Something went wrong."; reply.error = true; }
  } finally {
    clearInterval(tick); setBusy(false); chatRender(); $("#chat-input").focus();
  }
}

function autoGrow() { const t = $("#chat-input"); t.style.height = "auto"; t.style.height = `${Math.min(200, t.scrollHeight)}px`; }

async function chatOpen(prefill) {
  const dlg = $("#chat");
  if (!dlg.open) dlg.showModal();
  chatRender();
  await chatModels();
  if (CHAT.notice && !CHAT.messages.length) $("#chat-log").insertAdjacentHTML("afterbegin", `<div class="notice warn" style="margin-bottom:16px"><span>${esc(CHAT.notice)}</span></div>`);
  if (prefill) { $("#chat-input").value = prefill; autoGrow(); }
  $("#chat-input").focus();
}

$("#ask-open").onclick = () => chatOpen();
document.addEventListener("click", (e) => { if (e.target.closest("[data-ask]")) chatOpen(); });
$("#chat-close").onclick = () => $("#chat").close();
$("#chat-new").onclick = () => { if (CHAT.busy) CHAT.ctrl?.abort(); CHAT.messages = []; chatRender(); $("#chat-input").focus(); };
$("#chat-log").addEventListener("click", (e) => { const b = e.target.closest("[data-q]"); if (b) chatSend(b.dataset.q); });
$("#chat-form").addEventListener("submit", (e) => { e.preventDefault(); if (CHAT.busy) CHAT.ctrl?.abort(); else chatSend($("#chat-input").value); });
$("#chat-input").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!CHAT.busy) chatSend(e.target.value); } });
$("#chat-input").addEventListener("input", autoGrow);

/* ======================================================== shell */
const LOADERS = {
  forecast: async () => renderForecast(await api("/api/forecast")),
  live: () => loadLive(false),
  drivers: async () => renderDrivers(await api("/api/drivers")),
  data: async () => renderData(await api("/api/data")),
  survey: async () => renderSurvey(await api("/api/survey")),
  outlook: async () => renderOutlook(await api("/api/outlook")),
};
async function show(view) {
  if (!LOADERS[view]) view = "forecast";
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("on", v.id === `view-${view}`));
  document.querySelectorAll(".tabs a").forEach((a) => (a.dataset.view === view ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  if (!cache[view]) {
    cache[view] = true;
    try { await LOADERS[view](); } catch (e) { cache[view] = false; $(`#view-${view}`).innerHTML = errorBox(e); }
  }
  window.scrollTo({ top: 0 });
}

async function status() {
  try {
    const f = await api("/api/forecast");
    const L = f.latest;
    $("#status").innerHTML = `<span>Forecast from <b>${dayLong(f.issued_from)}</b></span><span><span class="dot ${L?.source === "live" ? "" : "warn"}"></span>CPCB <b>${fmt(L?.aqi)}</b> · ${esc(L?.source === "live" ? stampShort(L.logged_at) : L ? dayLong(L.date) : "–")}</span>`;
  } catch { $("#status").innerHTML = `<span><span class="dot warn"></span>Backend outputs unavailable</span>`; }
}

document.addEventListener("keydown", (e) => {
  if (!$("#view-forecast").classList.contains("on") || !F.days.length || e.target.closest("input, textarea, select")) return;
  if (e.key === "ArrowRight") { e.preventDefault(); selectDay(Math.min(F.days.length - 1, F.sel + 1)); }
  if (e.key === "ArrowLeft") { e.preventDefault(); selectDay(Math.max(0, F.sel - 1)); }
});
$("#zoom-close").onclick = () => $("#zoom").close();
$("#zoom").addEventListener("click", (e) => { if (e.target.id === "zoom") $("#zoom").close(); });
/* phone menu: the tabs open as a list under the top bar */
const menuBtn = $("#menu-btn");
const setMenu = (open) => {
  document.body.classList.toggle("menu-open", open);
  menuBtn.setAttribute("aria-expanded", String(open));
  menuBtn.setAttribute("aria-label", open ? "Close menu" : "Open menu");
};
menuBtn.onclick = () => setMenu(menuBtn.getAttribute("aria-expanded") !== "true");
$("#tabs").addEventListener("click", (e) => { if (e.target.closest("a")) setMenu(false); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && document.body.classList.contains("menu-open")) { setMenu(false); menuBtn.focus(); } });
window.addEventListener("hashchange", () => { setMenu(false); show(location.hash.slice(1)); });
show(location.hash.slice(1) || "forecast");
status();
