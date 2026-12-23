"""층 인코딩 비교(산출물 안 바꿈): A 선형 / B 학습 범위 clip 선형 / C 범주형. 실행: python -m analysis.prototype.spike_floor"""
import sys

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from analysis.build import INDUSTRY, prepare_model_frame
from analysis.clean import CUTOFF, add_franchise, clean
from analysis.keys import add_keys
from analysis.load import SECTOR, load_raw
from analysis.model import split

N_BOOT, CLIP = 1000, (-2, 5)


def build_frame(root="."):
    raw = load_raw(f"{root}/data/raw")
    d = clean(raw, CUTOFF)
    d["industry"] = d["업종"].map(INDUSTRY)
    d = add_keys(d)
    uni = raw[raw["업태구분명"].isin(SECTOR) & raw["open"].notna()].dropna(subset=["좌표정보(X)", "좌표정보(Y)"])
    rec = d["open"] >= "2015-01-01"
    d["franchise"] = 0
    d.loc[rec, "franchise"] = add_franchise(d[rec], uni)
    return prepare_model_frame(d)


def floor_cat(f):
    return pd.Series(np.where(f.isna(), "없음", np.where(f < 0, "지하", np.where(f == 1, "1층",
                     np.where(f == 2, "2층", "3층+")))), index=f.index)


def make(variant):
    cat = ["industry", "gu"] + (["fcat"] if variant == "C" else [])
    num = ["log_area", "franchise"] + ([] if variant == "C" else ["fl"])
    ct = ColumnTransformer([
        ("c", make_pipeline(SimpleImputer(strategy="constant", fill_value="없음"),
                            OneHotEncoder(handle_unknown="ignore", sparse_output=False)), cat),
        ("n", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), num)])
    return make_pipeline(ct, LogisticRegression(max_iter=3000)), cat + num


def run(tr, te):
    out = {}
    for v in "ABC":
        tr, te = tr.copy(), te.copy()
        for x in (tr, te):
            x["fl"] = x["floor"].clip(*CLIP) if v == "B" else x["floor"]
            x["fcat"] = floor_cat(x["floor"])
        m, X = make(v)
        m.fit(tr[X], tr["y"])
        pt, pr = m.predict_proba(te[X])[:, 1], m.predict_proba(tr[X])[:, 1]
        cuts = np.quantile(pr, [1 / 3, 2 / 3])
        g = np.digitize(pt, cuts)
        out[v] = (pt, [te["y"].values[g == i].mean() for i in range(3)], [int((g == i).sum()) for i in range(3)])
    return out, te["y"].values


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    d = build_frame()
    tr, te = split(d, CUTOFF)
    f = tr["floor"]
    print(f"학습 {len(tr):,} / 테스트 {len(te):,}, 층 있음 학습 {f.notna().mean():.1%} 테스트 {te['floor'].notna().mean():.1%}")
    print("학습 층 분포(층 있는 행, n=%d): min %s max %s" % (f.notna().sum(), f.min(), f.max()))
    print(f.value_counts().sort_index().to_dict())
    print("분위수(1,5,50,95,99%):", f.quantile([.01, .05, .5, .95, .99]).to_dict())
    print("테스트 층 범위:", te["floor"].min(), te["floor"].max(), "| 학습 범위 밖 테스트 행(층 있음):",
          int(((te["floor"] < f.min()) | (te["floor"] > f.max())).sum()))
    res, y = run(tr, te)
    rng = np.random.default_rng(0)
    B = [rng.integers(0, len(y), len(y)) for _ in range(N_BOOT)]
    auc = {v: np.array([roc_auc_score(y[b], res[v][0][b]) for b in B]) for v in res}
    for v in res:
        a0 = roc_auc_score(y, res[v][0])
        print(f"{v}: AUC {a0:.4f} [{np.quantile(auc[v], .025):.4f}~{np.quantile(auc[v], .975):.4f}] "
              f"등급 낮/보/높 {[round(x, 3) for x in res[v][1]]} n {res[v][2]}")
    for v in "BC":
        dd = auc[v] - auc["A"]
        d0 = roc_auc_score(y, res[v][0]) - roc_auc_score(y, res["A"][0])
        print(f"{v}-A: {d0:+.4f} [{np.quantile(dd, .025):+.4f}~{np.quantile(dd, .975):+.4f}]")


if __name__ == "__main__":
    main()
