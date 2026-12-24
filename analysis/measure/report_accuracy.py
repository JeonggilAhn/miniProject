"""3.7 report accuracy: 10 random real addresses, cohort numbers and grade recomputed independently from raw tables vs report. Usage: PYTHONPATH=. python analysis/measure/report_accuracy.py"""
import re, joblib, json, math, numpy as np, pandas as pd
from core.keyfile import load_runtime_keys
from core.validate import validate_input
from core.geocode import geocode_live
from core.pipeline import run, apply_tier, render_report
load_runtime_keys()
tab = pd.read_parquet("data/processed/cohort_table.parquet")
cuts = json.load(open("data/processed/grade_cuts.json", encoding="utf-8"))
model = joblib.load("data/processed/closure_model.joblib")
pipe = model if hasattr(model, "predict_proba") else model.pipeline
s = pd.read_parquet("data/processed/spots.parquet", columns=["road_key", "floors", "area", "industry", "is_open"])
s = s[s.is_open & s.road_key.notna() & s.area.notna()].sample(10, random_state=7)
def abin(a):
    return "<20" if a < 20 else "20~33" if a < 33 else "33~50" if a < 50 else "50~100" if a < 100 else "100+"
ok_c = ok_g = n = 0
for i, (_, r) in enumerate(s.iterrows()):
    gu, road, no = r.road_key.split("|"); m, sub = no.split("-")
    addr = f"{gu} {road} {m}" + (f"-{sub}" if sub != "0" else "")
    fl = int(r.floors[0]) if r.floors is not None and len(r.floors) else 1
    fr = bool(i % 3 == 0)
    q = validate_input({"address": addr, "floor": fl, "area": float(round(r.area, 1)), "industry": r.industry, "franchise": fr, "tier": "member"})
    loc = geocode_live(q.address); res = run(q, loc)
    text = "\n".join(l for sec in render_report(apply_tier(res, "member")).sections for l in sec.lines)
    # independent cohort lookup
    row = tab[(tab.industry == q.industry) & (tab.area_bin.astype(str).str.replace("㎡", "") == abin(q.area)) & (tab.underground == (q.floor < 0))]
    mm = re.search(r"문을 연 ([\d,]+)곳 중 ([\d.]+)%", text)
    c_ok = bool(len(row) == 1 and mm and int(mm.group(1).replace(",", "")) == int(row.n.iloc[0]) and abs(float(mm.group(2)) - row.rate_2y.iloc[0] * 100) < 0.051)
    # independent grade
    X = pd.DataFrame([{"industry": q.industry, "gu": loc.gu if hasattr(loc, "gu") else gu, "log_area": math.log1p(q.area), "floor": min(max(q.floor, -2), 5), "franchise": int(q.franchise)}])
    p = float(pipe.predict_proba(X)[0, 1]); g = "낮음" if p <= cuts["low_max"] else "보통" if p <= cuts["mid_max"] else "높음"
    gm = re.search(r"위험 등급은 (낮음|보통|높음)", text)
    g_ok = bool(gm and gm.group(1) == g)
    n += 1; ok_c += c_ok; ok_g += g_ok
    if not (c_ok and g_ok): print("mismatch", i, c_ok, g_ok, row.area_bin.tolist()[:1], gm and gm.group(1), g)
print(f"cohort numbers match {ok_c}/{n}, grade match {ok_g}/{n}")
