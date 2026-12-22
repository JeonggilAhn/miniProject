"""같은 조건 칸(업종 x 면적 구간 x 지상/지하) 표: 실측 폐업률, Kaplan-Meier, 폐업 시기, 칸 평균 특성, 업종별 평균 영업 기간."""
import numpy as np
import pandas as pd

INDUSTRIES = ["한식", "분식", "경양식", "일식", "중국식", "호프·치킨", "카페"]
AREA_BINS = ["<20", "20~33", "33~50", "50~100", "100+"]
AREA_EDGES = [0, 20, 33, 50, 100, np.inf]  # 아래 경계 포함: 33.0 -> "33~50"
MONTH = 30.44
EDGES = (1, 6, 12, 18, 24, 30, 36)
COHORT_START, COHORT_END = pd.Timestamp("2015-01-01"), pd.Timestamp("2024-12-16")
MIN_N_GRADE = 30


def area_bin(area: pd.Series) -> pd.Series:
    """면적(㎡) -> AreaBin. 0 이하·결측은 NaN."""
    a = pd.to_numeric(area, errors="coerce").where(lambda x: x > 0)
    return pd.cut(a, AREA_EDGES, labels=AREA_BINS, right=False).astype(object)


def km_curve(months: np.ndarray, closed: np.ndarray):
    """KM 생존 곡선(중도절단 포함). 반환: (사건 시점 배열, 각 시점 직후 생존 확률 배열)."""
    t = np.asarray(months, float)
    e = np.asarray(closed, bool)
    times = np.unique(t[e])
    ts = np.sort(t)
    at_risk = len(t) - np.searchsorted(ts, times, side="left")  # t >= u
    ds = np.sort(t[e])
    deaths = np.searchsorted(ds, times, side="right") - np.searchsorted(ds, times, side="left")
    return times, np.cumprod(1 - deaths / at_risk)


def surv_at(times: np.ndarray, surv: np.ndarray, x: float) -> float:
    i = np.searchsorted(times, x, side="right") - 1
    return float(surv[i]) if i >= 0 else 1.0


def cell_stats(months: np.ndarray, closed: np.ndarray, days: np.ndarray) -> dict:
    """한 칸의 rate_2y, km_12/24/36, timing(6구간, 0~1), at_risk_36."""
    times, surv = km_curve(months, closed)
    S = lambda x: surv_at(times, surv, x)
    return {"rate_2y": float((closed & (days <= 730)).mean()),
            "km_12": S(12), "km_24": S(24), "km_36": S(36),
            "timing": [S(a) - S(b) for a, b in zip(EDGES[:-1], EDGES[1:])],
            "at_risk_36": int((months >= 36).sum())}


def cohort_members(d: pd.DataFrame) -> pd.DataFrame:
    """칸에 들어가는 업소: 2015-01-01~2024-12-16 개업, 층 정보 있음, 면적 > 0. 컬럼 area_bin, underground 추가."""
    m = d[(d["open"] >= COHORT_START) & (d["open"] <= COHORT_END) & d["floor_min"].notna()].copy()
    m["area_bin"] = area_bin(m["area"])
    m = m[m["area_bin"].notna()]
    m["underground"] = m["floor_min"] < 0
    return m


def build_cohort_table(members: pd.DataFrame, model, feature_cols, cuts) -> pd.DataFrame:
    """members: cohort_members 결과(+ industry, gu, log_area, floor, franchise, days, closed). 70칸 전부 행으로 만듦."""
    ct = model[:-1]
    lr = model[-1]
    rows = []
    g = members.groupby(["industry", "area_bin", "underground"], observed=True)
    for ind in INDUSTRIES:
        for ab in AREA_BINS:
            for ug in (False, True):
                try:
                    c = g.get_group((ind, ab, ug))
                except KeyError:
                    c = members.iloc[0:0]
                row = {"industry": ind, "area_bin": ab, "underground": ug, "n": len(c)}
                if len(c):
                    row.update(cell_stats(c["days"].values / MONTH, c["closed"].values.astype(bool), c["days"].values))
                    xbar = ct.transform(c[feature_cols]).mean(axis=0)
                    p = float(lr.predict_proba(xbar.reshape(1, -1))[0, 1])
                    row["xbar_z"] = [float(v) for v in xbar]
                    row["cell_grade"] = grade_of(p, cuts) if len(c) >= MIN_N_GRADE else None
                else:
                    row.update({"rate_2y": np.nan, "km_12": np.nan, "km_24": np.nan, "km_36": np.nan,
                                "timing": [np.nan] * 6, "at_risk_36": 0, "xbar_z": [np.nan] * lr.coef_.shape[1],
                                "cell_grade": None})
                rows.append(row)
    return pd.DataFrame(rows)


def grade_of(p: float, cuts: dict) -> str:
    return "low" if p < cuts["low_max"] else "mid" if p < cuts["mid_max"] else "high"


def closed_mean_months(d: pd.DataFrame) -> dict:
    """2015~2024-12-16 개업 후 폐업한 업소의 업종별 평균 영업 개월(30.44일). d는 industry·open·closed·days 필요."""
    c = d[(d["open"] >= COHORT_START) & (d["open"] <= COHORT_END) & d["closed"]]
    r = c.groupby("industry")["days"].mean() / MONTH
    return {k: round(float(r[k]), 1) for k in INDUSTRIES}


def overall_rate_2y(d: pd.DataFrame) -> float:
    c = d[(d["open"] >= COHORT_START) & (d["open"] <= COHORT_END)]
    return float((c["closed"] & (c["days"] <= 730)).mean())
