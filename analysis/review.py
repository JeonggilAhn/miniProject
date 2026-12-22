"""호실 판정(기획서 3.2 온라인 규칙)과 판정 검수 표본. 상호는 쓰지 않는다."""
import numpy as np
import pandas as pd

AREA_TOL = 0.15


def judge_room(area: float, open_date, group: pd.DataFrame) -> dict:
    """같은 (도로명 키, 층) 후보 group에서 기준 면적 `area` ±15% 이내의 과거 폐업 업소로 호실을 판정.

    group 컬럼: open, close(NaT 가능), area. open_date 이전에 폐업한 업소만 과거 이력으로 본다.
    반환 {"level": "spot" | "floor" | "none", "n": 과거 폐업 업소 수, "idx": 고른 업소 인덱스}.
    - 고른 업소가 없으면 면적 불일치·결측만 있어도 후보가 있으면 "floor", 후보가 없으면 "none"
    - 고른 폐업 업소끼리 영업 기간이 겹치면 "floor", 아니면 "spot"
    """
    past = group[group["close"].notna() & (group["close"] < pd.Timestamp(open_date))]
    if past.empty:
        return {"level": "none", "n": 0, "idx": []}
    ok = past["area"].notna() & ((past["area"] - area).abs() <= AREA_TOL * area + 1e-9)
    sel = past[ok]
    if sel.empty:
        return {"level": "floor", "n": 0, "idx": []}
    o, c = sel["open"].values, sel["close"].values
    overlap = any(o[i] < c[j] and o[j] < c[i] for i in range(len(sel)) for j in range(i + 1, len(sel)))
    return {"level": "floor" if overlap else "spot", "n": len(sel), "idx": list(sel.index)}


def review_sample(d: pd.DataFrame, n: int = 30, seed: int = 0, max_tries: int = 20000) -> pd.DataFrame:
    """같은 호실(spot) 판정이 난 자리에서 무작위 n건. d: road_key, floors, open, close, area 필요.

    반환 컬럼: spot_id, road_key, floor, result, n_businesses, detail(개폐업 연월·면적만).
    n_businesses = 판정에 쓴 과거 폐업 업소 + 기준 업소.
    """
    rng = np.random.default_rng(seed)
    e = d[d["road_key"].notna() & d["floors"].map(len).gt(0)][["road_key", "floors", "open", "close", "area"]]
    e = e.explode("floors").rename(columns={"floors": "floor"})
    sizes = e.groupby(["road_key", "floor"]).size()
    keys = sizes[sizes >= 2].index.to_numpy()
    order = rng.permutation(len(keys))
    rows = []
    for k in order[:max_tries]:
        rk, fl = keys[k]
        g = e[(e["road_key"] == rk) & (e["floor"] == fl)]
        t = g[g["area"].notna() & (g["area"] > 0)]
        if t.empty:
            continue
        t = t.iloc[rng.integers(len(t))]
        r = judge_room(t["area"], t["open"], g.drop(index=t.name))
        if r["level"] != "spot":
            continue
        sel = g.loc[r["idx"]].sort_values("open")
        detail = "; ".join(f"{o:%Y-%m}~{c:%Y-%m} {a:.0f}㎡" for o, c, a in zip(sel["open"], sel["close"], sel["area"]))
        rows.append({"spot_id": f"R{len(rows) + 1:03d}", "road_key": rk, "floor": int(fl), "result": "spot",
                     "n_businesses": r["n"] + 1,
                     "detail": f"기준 {t['open']:%Y-%m} {t['area']:.0f}㎡ | 과거 {detail}"})
        if len(rows) >= n:
            break
    return pd.DataFrame(rows)
