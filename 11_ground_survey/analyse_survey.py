"""Phase 11: on-ground household survey, Vasna-Bhayli (8-9 Dec 2026).

Input:  my_datasets/air_pollution_survey_vasna_bhayli_2026-12.csv (Google Form export, team data)
Output: 11_ground_survey/outputs/survey_summary.json (dashboard), tables/*.csv

Privacy: the surveyor (student) name column and the free-text locality are not
exported. Localities are grouped only by place names written in the answer;
answers naming only a landmark are grouped as "Landmark only".
Cross-tab associations are tested with a chi-square test (p < 0.05 = significant).
"""
import sys, json, re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import config as C

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"; OUT.mkdir(exist_ok=True)
TAB = HERE / "tables"; TAB.mkdir(exist_ok=True)
SRC = C.TEAM / "air_pollution_survey_vasna_bhayli_2026-12.csv"

raw = pd.read_csv(SRC)
cols = list(raw.columns)
Q = {  # short keys for the form questions (column order of the export)
    "time": 0, "surveyor": 1, "locality": 2, "age": 3, "household": 4, "floor": 5, "years_here": 6,
    "two_wheelers": 7, "four_wheelers": 8, "dist_road": 9, "dist_construction": 10, "dist_industry": 11,
    "rating_before": 12, "rating_now": 13, "freq_dust": 14, "freq_smoke": 15, "freq_burning": 16,
    "sources": 17, "time_of_day": 18, "festivals": 19, "traffic_change": 20, "pm25_aware": 21,
    "eff_comfort": 22, "eff_outdoor": 23, "eff_windows": 24, "dust_settles": 25, "health": 26,
    "aqi_aware": 27, "measures": 28, "greenery": 29, "best_action": 30,
}
d = pd.DataFrame({k: raw.iloc[:, i] for k, i in Q.items()})
d = d.apply(lambda s: s.str.strip() if s.dtype == object else s)
N = len(d)
BHAYLI = r"bh?a?[iy]+a?l[iy]|bhyli|bhyali|bhaiyli"


def zone(text):
    t = str(text).lower()
    has_b, has_v = re.search(BHAYLI, t), "vasna" in t
    if has_v and has_b: return "Vasna–Bhayli"
    if has_v: return "Vasna"
    if re.search(r"sun ?pharma|sunfarma|atl?adara|ataladara", t): return "Sun Pharma Rd / Atladara"
    if "tandalja" in t: return "Tandalja"
    if "vasant vihar" in t: return "Vasant Vihar"
    if has_b: return "Bhayli"
    if re.search(r"gotri|sevasi", t): return "Gotri / Sevasi"
    return "Landmark only"


d["zone"] = d.locality.map(zone)


def counts(col, order=None, multi=False):
    s = d[col].dropna()
    if multi:
        s = s.str.split(";").explode().str.strip()
        s = s[s != ""]
    v = s.value_counts()
    if order:
        v = v.reindex(order).fillna(0).astype(int)
    elif multi:
        v = v[v >= 5]  # drop one-off free-text extras ("Other" answers)
    return [{"answer": k, "n": int(n), "pct": round(100 * n / N, 1)} for k, n in v.items()]


def crosstab(row, col, col_order, positive):
    """% of each row group answering one of `positive` in col, plus chi-square on the full table."""
    ct = pd.crosstab(d[row], d[col])
    ct = ct[[c for c in col_order if c in ct.columns]]
    chi2, p, *_ = chi2_contingency(ct)
    share = (ct[[c for c in positive if c in ct.columns]].sum(axis=1) / ct.sum(axis=1) * 100).round(1)
    return {"rows": [{"group": g, "n": int(ct.loc[g].sum()), "pct": float(share[g])} for g in ct.index],
            "p_value": round(float(p), 4), "significant": bool(p < 0.05)}


def multi_flag(col, answers):
    return d[col].fillna("").str.split(";").apply(lambda xs: any(x.strip() in answers for x in xs))


RATING = ["Very good", "Good", "Average", "Bad", "Very bad", "Not sure"]
FREQ = ["Daily", "Often", "Sometimes", "Rarely", "Never"]
DIST = ["Within 100 m", "100-500 m", "More than 500 m", "None nearby"]
EFFECT = ["A lot", "Moderately", "A little", "Not at all"]
RESP = ["Coughing or sneezing", "Breathing difficulty or wheezing", "Throat irritation"]
d["respiratory"] = multi_flag("health", RESP).map({True: "Yes", False: "No"})
d["now_bad"] = d.rating_now.isin(["Bad", "Very bad"]).map({True: "Yes", False: "No"})

pct = lambda m: round(100 * float(m.mean()), 1)
before_good, now_good = pct(d.rating_before.isin(["Good", "Very good"])), pct(d.rating_now.isin(["Good", "Very good"]))
before_bad, now_bad = pct(d.rating_before.isin(["Bad", "Very bad"])), pct(d.rating_now.isin(["Bad", "Very bad"]))
rank = {r: i for i, r in enumerate(["Very good", "Good", "Average", "Bad", "Very bad"])}
known = d.rating_before.isin(rank) & d.rating_now.isin(rank)
change = (d.rating_now[known].map(rank) - d.rating_before[known].map(rank))

summary = {
    "survey": {"title": "Air Pollution Survey: Residential Areas, Vasna-Bhayli (KHJ230)", "responses": N,
               "surveyors": int(d.surveyor.nunique()), "dates": ["2026-12-08", "2026-12-09"],
               "zones": counts("zone"), "note": "Surveyor names and free-text localities are not shown."},
    "respondents": {k: counts(k, order) for k, order in [
        ("age", ["Under 18", "18-30", "31-45", "46-60", "Above 60"]), ("household", ["1-2", "3-4", "5-6", "7 or more"]),
        ("floor", ["Ground floor", "1st to 4th floor", "5th floor and above"]),
        ("years_here", ["Less than 1 year", "1-5 years", "5-10 years", "More than 10 years"]),
        ("two_wheelers", ["0", "1", "2", "3 or more"]), ("four_wheelers", ["0", "1", "2", "3 or more"])]},
    "proximity": {k: counts(k, DIST) for k in ("dist_road", "dist_construction", "dist_industry")},
    "perception": {"before": counts("rating_before", RATING), "now": counts("rating_now", RATING),
                   "good_before_pct": before_good, "good_now_pct": now_good, "bad_before_pct": before_bad, "bad_now_pct": now_bad,
                   "worse_pct": round(100 * float((change > 0).mean()), 1), "same_pct": round(100 * float((change == 0).mean()), 1),
                   "better_pct": round(100 * float((change < 0).mean()), 1), "n_rated_both": int(known.sum())},
    "frequency": {k: counts(k, FREQ) for k in ("freq_dust", "freq_smoke", "freq_burning")},
    "sources": counts("sources", multi=True),
    "time_of_day": counts("time_of_day", ["Morning", "Afternoon", "Evening", "Night", "No specific time"]),
    "festivals": counts("festivals", multi=True),
    "traffic_change": counts("traffic_change", ["Much more", "Slightly more", "About the same", "Less", "Not sure"]),
    "effects": {k: counts(k, EFFECT) for k in ("eff_comfort", "eff_outdoor", "eff_windows")},
    "dust_settles": counts("dust_settles", ["Same day", "2-3 days", "About a week", "Rarely"]),
    "health": counts("health", multi=True),
    "respiratory_pct": pct(d.respiratory == "Yes"),
    "awareness": {"pm25": counts("pm25_aware", ["Yes, and I know what it means", "Heard of it, not sure what it means", "No"]),
                  "aqi": counts("aqi_aware", ["Check it regularly", "Check it sometimes", "Heard of it, but don't check it", "Never heard of it"])},
    "measures": counts("measures", multi=True),
    "greenery": counts("greenery", ["Many trees / lots of greenery", "A few trees", "No trees or greenery"]),
    "best_action": counts("best_action"),
    "crosstabs": {
        "symptoms_by_construction_distance": crosstab("dist_construction", "respiratory", ["Yes", "No"], ["Yes"]),
        "symptoms_by_road_distance": crosstab("dist_road", "respiratory", ["Yes", "No"], ["Yes"]),
        "rates_now_bad_by_construction_distance": crosstab("dist_construction", "now_bad", ["Yes", "No"], ["Yes"]),
        "daily_dust_by_construction_distance": crosstab("dist_construction", "freq_dust", FREQ, ["Daily"]),
        "same_day_dust_by_construction_distance": crosstab("dist_construction", "dust_settles", ["Same day", "2-3 days", "About a week", "Rarely"], ["Same day"]),
        "rates_now_bad_by_greenery": crosstab("greenery", "now_bad", ["Yes", "No"], ["Yes"]),
        "symptoms_by_floor": crosstab("floor", "respiratory", ["Yes", "No"], ["Yes"]),
    },
}
for k, ct in summary["crosstabs"].items():  # keep the natural order of distance groups
    order = DIST if "distance" in k else None
    if order:
        ct["rows"] = sorted(ct["rows"], key=lambda r: order.index(r["group"]) if r["group"] in order else 99)

(OUT / "survey_summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
d.drop(columns=["surveyor", "locality", "time"]).to_csv(TAB / "responses_anonymised.csv", index=False)
for k, ct in summary["crosstabs"].items():
    pd.DataFrame(ct["rows"]).assign(p_value=ct["p_value"]).to_csv(TAB / f"{k}.csv", index=False)

print(f"{N} responses, {summary['survey']['surveyors']} surveyors")
print("zones:", {z['answer']: z['n'] for z in summary['survey']['zones']})
print(f"good before/now {before_good}/{now_good} %, bad before/now {before_bad}/{now_bad} %, worse {summary['perception']['worse_pct']} %")
print("respiratory symptoms:", summary["respiratory_pct"], "%")
for k, ct in summary["crosstabs"].items():
    print(k, "p =", ct["p_value"], [(r["group"], r["n"], r["pct"]) for r in ct["rows"]])
