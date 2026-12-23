"""Prediction, grade, factor contributions (4.1), cohort-vs-user divergence (4.2)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .types import Divergence, Factor, Risk, SiteQuery

DIVERGENCE_MIN = 0.1
CANDIDATES = ("area", "floor", "franchise", "gu")
FEATURES = ("industry", "gu", "area", "floor", "franchise")
# 12/23: floor is a linear feature; clip to the training range (99%+ of rows) so 20th-floor inputs do not
# extrapolate. spike_floor.py: clip -2~5 leaves AUC unchanged (0.6557 vs 0.6561, diff CI incl. 0).
FLOOR_CLIP = (-2, 5)
FALLBACK = "여러 조건이 조금씩 반영된 결과입니다"


def grade_of(p: float, cuts: dict) -> str:
    return "low" if p < cuts["low_max"] else "mid" if p < cuts["mid_max"] else "high"


def contributions(z, meta: dict) -> dict[str, float]:
    """Feature j contribution = sum_k beta_k * (z_k - train_mean_z_k) over feature_groups[j]."""
    beta, mean = meta["coef"], meta["train_mean_z"]
    return {f: float(sum(beta[k] * (z[k] - mean[k]) for k in _idx(idx)))
            for f, idx in meta["feature_groups"].items()}


def divergence_terms(z, xbar, meta: dict) -> dict[str, float]:
    """d_j = sum_k beta_k * (z_k - xbar_k); candidates only."""
    beta = meta["coef"]
    groups = meta["feature_groups"]
    return {f: float(sum(beta[k] * (z[k] - xbar[k]) for k in _idx(groups[f]))) for f in CANDIDATES}


def _idx(idx) -> list[int]:
    # feature_groups values are explicit column-index lists (as the dummy builder writes them).
    return [int(i) for i in idx]


def _reason_phrase(feature: str, q: SiteQuery, gu: str | None, up: bool = True,
                   area_smaller: bool | None = None) -> str:
    if feature == "area":
        # Divergence compares against the cell average, so say so (the factor list compares against all of Seoul).
        # 12/23: direction from z_area - xbar_area when known; old fallback assumed beta_area < 0.
        smaller = up if area_smaller is None else area_smaller
        return "비슷한 면적 가게 평균보다 " + ("작은 면적" if smaller else "큰 면적")
    if feature == "franchise":
        return "가맹점이라는 조건" if q.franchise else "가맹점이 아니라는 조건"
    return {"area": "면적 조건", "floor": "층 조건", "gu": "자치구 조건"}[feature]


def judge_divergence(user_grade: str, cell_grade: str | None, d: dict[str, float] | None,
                     q: SiteQuery, cell_rate: float, gu: str | None = None,
                     area_smaller: bool | None = None) -> Divergence | None:
    if cell_grade is None or d is None or cell_grade == user_grade:
        return None
    order = {"low": 0, "mid": 1, "high": 2}
    up = order[user_grade] > order[cell_grade]
    pool = {f: v for f, v in d.items() if (v > 0 if up else v < 0)}
    best = max(pool, key=lambda f: abs(pool[f])) if pool else None
    head = f"같은 조건 업소의 실제 폐업률은 {cell_rate * 100:.1f}%입니다. "
    if best is None or abs(pool[best]) < DIVERGENCE_MIN:
        ko = {"low": "낮음", "mid": "보통", "high": "높음"}
        return Divergence(cell_grade, user_grade, None,
                          head + f"같은 조건 가게들의 평균 등급은 {ko[cell_grade]}인데 이 자리는 {ko[user_grade]}입니다. "
                          + FALLBACK + ".")
    ko = {"low": "낮음", "mid": "보통", "high": "높음"}
    return Divergence(cell_grade, user_grade, best,
                      head + f"같은 조건 가게들의 평균 등급은 {ko[cell_grade]}인데 이 자리는 {ko[user_grade]}입니다. "
                      f"차이는 주로 {_reason_phrase(best, q, gu, up, area_smaller)}에서 나옵니다.")


def assess(z, meta: dict, cuts: dict, p: float, cell_grade: str | None, xbar,
           q: SiteQuery, cell_rate: float) -> Risk:
    user_grade = grade_of(p, cuts)
    contrib = contributions(z, meta)
    top = sorted(contrib.items(), key=lambda kv: -abs(kv[1]))[:3]
    factors = tuple(Factor(f, v) for f, v in top)
    div = None
    if cell_grade is not None and xbar is not None:
        area_idx = _idx(meta["feature_groups"].get("area", []))
        area_smaller = (sum(z[k] - xbar[k] for k in area_idx) < 0) if area_idx else None
        div = judge_divergence(user_grade, cell_grade, divergence_terms(z, xbar, meta), q, cell_rate,
                               area_smaller=area_smaller)
    return Risk(user_grade, factors, div)


def featurize(model, q: SiteQuery, gu: str):
    """Return (z vector, probability) from the persisted sklearn pipeline."""
    row = pd.DataFrame([{"industry": q.industry, "gu": gu, "log_area": math.log1p(q.area),
                         "floor": min(max(q.floor, FLOOR_CLIP[0]), FLOOR_CLIP[1]),
                         "franchise": int(q.franchise)}])
    z = np.asarray(model.pipeline.steps[0][1].transform(row))[0]
    p = float(model.pipeline.predict_proba(row)[0, 1])
    return z, p


def predict(model, q: SiteQuery, gu: str, cell_grade: str | None, xbar, cell_rate: float) -> Risk:
    z, p = featurize(model, q, gu)
    return assess(z, model.meta, model.cuts, p, cell_grade, xbar, q, cell_rate)
