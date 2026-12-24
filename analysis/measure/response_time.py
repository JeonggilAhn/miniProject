"""3.7 response time: 10 real open-business addresses, live Kakao geocode + run/apply_tier/render_report. Needs Kakao key (user runs). Usage: PYTHONPATH=. python analysis/measure/response_time.py"""
import time, statistics, random
import pandas as pd
from core.keyfile import load_runtime_keys
from core.validate import validate_input
from core.geocode import geocode_live
from core.pipeline import run, apply_tier, render_report
from core.artifacts import get_artifacts
load_runtime_keys()
t0 = time.perf_counter(); get_artifacts(); print(f"artifact load (startup, once): {time.perf_counter()-t0:.2f}s")
s = pd.read_parquet("data/processed/spots.parquet", columns=["road_key", "floors", "area", "industry", "is_open"])
s = s[s.is_open & s.road_key.notna() & s.area.notna()].sample(10, random_state=1224)
geo, rep = [], []
for _, r in s.iterrows():
    gu, road, no = r.road_key.split("|"); main, sub = no.split("-")
    addr = f"{gu} {road} {main}" + (f"-{sub}" if sub != "0" else "")
    fl = int(r.floors[0]) if r.floors is not None and len(r.floors) else 1
    q = validate_input({"address": addr, "floor": fl, "area": float(round(r.area, 1)), "industry": r.industry, "franchise": False, "tier": "member"})
    t = time.perf_counter()
    try:
        loc = geocode_live(q.address)
    except Exception as e:
        print("geocode fail", type(e).__name__, getattr(e, "code", "")); continue
    geo.append(time.perf_counter() - t)
    t = time.perf_counter(); render_report(apply_tier(run(q, loc), "member")); rep.append(time.perf_counter() - t)
f = lambda x: f"n={len(x)} mean {statistics.mean(x):.2f}s max {max(x):.2f}s"
print("geocode (Kakao):", f(geo)); print("report (run+tier+render):", f(rep))
