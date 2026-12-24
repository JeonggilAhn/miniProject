"""등급별 실측 폐업률·"높음/평균" 배수의 부트스트랩 95% CI. 서비스 산출물(closure_model.joblib, grade_cuts.json)을 그대로 쓴다.
실행: python -m analysis.measure.tier_ci [프로젝트 루트]   (원본 CSV 로드 포함 약 1~2분)
결과: data/processed/tier_ci.json (집계값만, 상호·주소 없음)"""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import roc_auc_score

from analysis.clean import CUTOFF
from analysis.model import split
from analysis.model_compare import FEATURES, load_frame

N_BOOT, SEED = 2000, 0


def tier_stats(y, g):
    """y: 0/1 폐업, g: 0/1/2 등급. 등급별 폐업률(비면 nan), 높음/평균, 높음/낮음."""
    rates = [y[g == i].mean() if (g == i).any() else np.nan for i in range(3)]
    return rates, rates[2] / y.mean(), rates[2] / rates[0]


def bootstrap(y, g, n_boot=N_BOOT, seed=SEED):
    rng = np.random.default_rng(seed)
    n = len(y)
    r, hm, hl = [], [], []
    for _ in range(n_boot):
        b = rng.integers(0, n, n)
        rates, a, c = tier_stats(y[b], g[b])
        r.append(rates); hm.append(a); hl.append(c)
    q = lambda a: [float(v) for v in np.nanquantile(np.asarray(a), [0.025, 0.975], axis=0)]
    return np.array(r), np.array(hm), np.array(hl), q


def main(root="."):
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(root)
    out = root / "data/processed"
    d = load_frame(root)
    tr, te = split(d, CUTOFF)
    model = joblib.load(out / "closure_model.joblib")
    cuts = json.loads((out / "grade_cuts.json").read_text(encoding="utf-8"))
    p = model.predict_proba(te[FEATURES])[:, 1]
    g = np.digitize(p, [cuts["low_max"], cuts["mid_max"]])
    y = te["y"].values
    rates, hm, hl = tier_stats(y, g)
    rr, bhm, bhl, q = bootstrap(y, g)
    names = ["low", "mid", "high"]
    res = {"n_test": int(len(y)), "mean_rate": float(y.mean()), "auc": float(roc_auc_score(y, p)),
           "n_boot": N_BOOT, "seed": SEED, "tiers": {}}
    for i, nm in enumerate(names):
        res["tiers"][nm] = {"n": int((g == i).sum()), "rate": float(rates[i]),
                            "ci95": [float(v) for v in np.quantile(rr[:, i], [0.025, 0.975])]}
    res["high_vs_mean"] = {"ratio": float(hm), "ci95": [float(v) for v in np.quantile(bhm, [0.025, 0.975])]}
    res["high_vs_low"] = {"ratio": float(hl), "ci95": [float(v) for v in np.quantile(bhl, [0.025, 0.975])]}
    res["note"] = "2024 테스트 표본 재표집(등급 경계·모델 고정). 학습 불확실성은 포함하지 않음"
    (out / "tier_ci.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"테스트 n={res['n_test']:,} 평균 {res['mean_rate']:.1%} AUC {res['auc']:.3f}")
    for nm in names:
        t = res["tiers"][nm]
        print(f"  {nm}: n={t['n']:,} {t['rate']:.1%} [{t['ci95'][0]:.1%}~{t['ci95'][1]:.1%}]")
    for k in ("high_vs_mean", "high_vs_low"):
        v = res[k]
        print(f"  {k}: {v['ratio']:.2f}배 [{v['ci95'][0]:.2f}~{v['ci95'][1]:.2f}]")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
