"""모델 비교 실험(발표 근거, 서비스 모델은 그대로): python -m analysis.model_compare [프로젝트 루트]

서비스 로지스틱 회귀 vs HistGradientBoosting(+개업 월)을 같은 데이터·특성·시간 분할로 비교한다.
하이퍼파라미터는 학습 구간 끝 6개월 검증 조각으로만 고르고 2024 테스트는 건드리지 않는다.
상호·원본 행은 출력하지 않는다. 결과: analysis/prototype/out/model_compare.json, model_compare_calibration.png
"""
import itertools
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import brier_score_loss, roc_auc_score

from .build import INDUSTRY
from .clean import CUTOFF, add_franchise, clean
from .keys import add_keys
from .load import SECTOR, load_raw
from .model import NUM, fit_evaluate, prepare, split

CAT = ["industry", "gu"]
FEATURES = CAT + NUM
VAL_START = "2023-07-01"  # 학습 구간 끝 6개월 = 검증
GRID = {"learning_rate": [0.03, 0.1], "max_leaf_nodes": [8, 31], "l2_regularization": [0.0, 10.0]}
MAX_ITER = 300
OUT_DIR = Path(__file__).with_name("prototype") / "out"  # 다른 spike 산출물(seoul_cross.json)과 같은 위치


# ---------- 지표 도우미 (합성 데이터로 시험 가능) ----------
def bootstrap_aucs(y, preds: dict, n_boot: int = 1000, seed: int = 0) -> dict:
    """같은 재표집 인덱스로 모델별 AUC 배열을 만든다(쌍 비교용). 한 클래스뿐인 재표집은 건너뛴다."""
    y = np.asarray(y)
    rng = np.random.default_rng(seed)
    out = {k: [] for k in preds}
    for _ in range(n_boot):
        b = rng.integers(0, len(y), len(y))
        if y[b].min() == y[b].max():
            continue
        for k, p in preds.items():
            out[k].append(roc_auc_score(y[b], np.asarray(p)[b]))
    return {k: np.array(v) for k, v in out.items()}


def ci(arr, q=(0.025, 0.975)) -> list:
    return [float(v) for v in np.quantile(arr, q)]


def tier_rates(p_train, p_test, y_test) -> dict:
    """학습 예측값 3분위 경계로 테스트를 낮음/보통/높음으로 나눈 실제 폐업률."""
    cuts = np.quantile(p_train, [1 / 3, 2 / 3])
    g = np.digitize(p_test, cuts)
    y = np.asarray(y_test)
    rates = [float(y[g == i].mean()) if (g == i).any() else float("nan") for i in range(3)]
    return {"cuts": [float(c) for c in cuts], "rate": rates, "n": [int((g == i).sum()) for i in range(3)],
            "high_low_ratio": rates[2] / rates[0] if rates[0] else float("nan"),
            "high_vs_mean": rates[2] / float(y.mean())}


def calibration_bins(y, p, n_bins: int = 10) -> list:
    """예측값 분위 구간별 평균 예측 vs 실제 비율."""
    y, p = np.asarray(y), np.asarray(p)
    order = np.argsort(p, kind="stable")
    rows = []
    for idx in np.array_split(order, n_bins):
        rows.append({"n": int(len(idx)), "pred": float(p[idx].mean()), "obs": float(y[idx].mean())})
    return rows


# ---------- 모델 ----------
def encode(d: pd.DataFrame, cats: dict, extra_month: bool = False) -> pd.DataFrame:
    X = pd.DataFrame({c: pd.Categorical(d[c], categories=cats[c]).codes for c in CAT}, index=d.index)
    for c in NUM:
        X[c] = d[c].astype(float)
    if extra_month:
        X["open_month"] = d["open"].dt.month.astype(int)
    return X


def make_hgb(params, n_cat_cols, extra_month, seed=0):
    mask = [True] * n_cat_cols + [False] * (len(NUM) + (1 if extra_month else 0))
    if extra_month:
        mask[-1] = True  # 개업 월은 범주형 (12개)
    return HistGradientBoostingClassifier(categorical_features=mask, max_iter=MAX_ITER, random_state=seed, **params)


def tune(tr, cats, extra_month):
    sub = tr[tr["open"] < VAL_START]
    val = tr[tr["open"] >= VAL_START]
    Xs, Xv = encode(sub, cats, extra_month), encode(val, cats, extra_month)
    best = None
    for lr, leaf, l2 in itertools.product(*GRID.values()):
        params = {"learning_rate": lr, "max_leaf_nodes": leaf, "l2_regularization": l2}
        m = make_hgb(params, len(CAT), extra_month).fit(Xs, sub["y"])
        auc = roc_auc_score(val["y"], m.predict_proba(Xv)[:, 1])
        if best is None or auc > best[0]:
            best = (auc, params)
    return best[1], float(best[0]), len(sub), len(val)


def load_frame(root: Path):
    raw = load_raw(root / "data/raw")
    d = clean(raw, CUTOFF)
    universe = raw[raw["업태구분명"].isin(SECTOR) & raw["open"].notna()].dropna(subset=["좌표정보(X)", "좌표정보(Y)"])
    d["industry"] = d["업종"].map(INDUSTRY)
    d = add_keys(d)
    recent = d["open"] >= "2015-01-01"
    d["franchise"] = 0
    d.loc[recent, "franchise"] = add_franchise(d[recent], universe)
    d["floor"] = d["floor_min"]
    return prepare(d)


def plot_calibration(res: dict, path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    korean = any(f.name == "Malgun Gothic" for f in font_manager.fontManager.ttflist)
    if korean:
        plt.rcParams["font.family"] = "Malgun Gothic"
        plt.rcParams["axes.unicode_minus"] = False
    L = ({"x": "평균 예측 폐업 확률", "y": "실제 2년 내 폐업률", "t": "보정 곡선 (2024 테스트, 예측 10분위)", "d": "완벽한 보정",
          "lr": "로지스틱 회귀(서비스)", "hgb": "HistGradientBoosting"} if korean else
         {"x": "Mean predicted probability", "y": "Observed 2-yr closure rate", "t": "Calibration (2024 test, deciles)",
          "d": "Perfect", "lr": "Logistic (service)", "hgb": "HistGradientBoosting"})
    fig, ax = plt.subplots(figsize=(5.5, 5))
    allv = []
    for key, color, mk in [("logistic", "#1E5F8A", "o"), ("hgb", "#C0365F", "s")]:
        b = res["models"][key]["calibration"]
        x, y = [r["pred"] for r in b], [r["obs"] for r in b]
        allv += x + y
        ax.plot(x, y, marker=mk, color=color, label=L["lr" if key == "logistic" else "hgb"])
    lo, hi = min(allv) - 0.02, max(allv) + 0.02
    ax.plot([lo, hi], [lo, hi], "--", color="gray", label=L["d"])
    ax.set_xlabel(L["x"]); ax.set_ylabel(L["y"]); ax.set_title(L["t"]); ax.legend(); ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return korean


def main(root="."):
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    root = Path(root)
    d = load_frame(root)
    tr, te = split(d, CUTOFF)
    y = te["y"].values
    cats = {c: sorted(tr[c].dropna().unique()) for c in CAT}

    # (a) 서비스 로지스틱 (build.py와 같은 호출)
    r = fit_evaluate(tr, te, n_boot=10, cat=CAT)
    lr = r["model"]
    p = {"logistic": (lr.predict_proba(tr[FEATURES])[:, 1], lr.predict_proba(te[FEATURES])[:, 1])}
    # (b) HGB, (c) HGB + 개업 월
    hp = {}
    for key, month in [("hgb", False), ("hgb_month", True)]:
        params, vauc, nsub, nval = tune(tr, cats, month)
        m = make_hgb(params, len(CAT), month).fit(encode(tr, cats, month), tr["y"])
        p[key] = (m.predict_proba(encode(tr, cats, month))[:, 1], m.predict_proba(encode(te, cats, month))[:, 1])
        hp[key] = {"params": params, "val_auc": vauc, "n_fit": nsub, "n_val": nval, "max_iter": MAX_ITER}
        print(f"[{key}] 선택 {params} 검증 AUC {vauc:.4f} (적합 {nsub:,} / 검증 {nval:,})")

    boot = bootstrap_aucs(y, {k: v[1] for k, v in p.items()}, n_boot=1000, seed=0)
    models = {}
    for k, (ptr, pte) in p.items():
        entry = {"auc": float(roc_auc_score(y, pte)), "auc_ci": ci(boot[k]), "brier": float(brier_score_loss(y, pte)),
                 "tiers": tier_rates(ptr, pte, y), "calibration": calibration_bins(y, pte)}
        if k != "logistic":
            diff = boot[k] - boot["logistic"]
            entry["auc_diff_vs_logistic"] = {"diff": entry["auc"] - models["logistic"]["auc"], "ci": ci(diff),
                                             "p_diff_le_0": float((diff <= 0).mean())}
            entry["hyperparameters"] = hp[k]
        models[k] = entry
    res = {"built_at": datetime.now().astimezone().isoformat(timespec="seconds"),
           "n_train": len(tr), "n_test": len(te), "rate_train": float(tr["y"].mean()), "rate_test": float(y.mean()),
           "n_boot": 1000, "seed": 0, "features": FEATURES, "validation_start": VAL_START,
           "note": "등급 경계는 각 모델의 학습 구간 예측값 3분위(HGB는 학습 표본 내 예측이라 과적합 쪽으로 치우칠 수 있음)",
           "models": models}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "model_compare.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    ko = plot_calibration(res, OUT_DIR / "model_compare_calibration.png")

    print(f"학습 {len(tr):,} / 테스트 {len(te):,} | 폐업률 학습 {res['rate_train']:.1%} 테스트 {res['rate_test']:.1%} | 한글 폰트 {ko}")
    for k, m in models.items():
        t = m["tiers"]
        s = f"[{k}] AUC {m['auc']:.3f} [{m['auc_ci'][0]:.3f}~{m['auc_ci'][1]:.3f}] Brier {m['brier']:.4f} | 등급 {t['rate'][0]:.1%}/{t['rate'][1]:.1%}/{t['rate'][2]:.1%} (n {t['n']}) 높음/낮음 {t['high_low_ratio']:.2f}배"
        if "auc_diff_vs_logistic" in m:
            a = m["auc_diff_vs_logistic"]
            s += f" | ΔAUC {a['diff']:+.4f} [{a['ci'][0]:+.4f}~{a['ci'][1]:+.4f}]"
        print(s)
    print(f"소요 {time.time() - t0:.0f}초")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
