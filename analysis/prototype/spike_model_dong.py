import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely import STRtree, points
from shapely.geometry import shape
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(sys.argv[1])
RAW, SEOUL = ROOT / "data/raw", ROOT / "data/raw/seoul"
CUTOFF = pd.Timestamp("2026-12-16")

# ---------- 1. 인허가 로드·정제 ----------
cols = ["인허가일자", "폐업일자", "영업상태명", "업태구분명", "지번주소", "도로명주소", "소재지면적", "좌표정보(X)", "좌표정보(Y)"]
df = pd.concat([pd.read_csv(RAW / f, encoding="cp949", usecols=cols, low_memory=False)
                for f in ["식품_일반음식점_서울특별시.csv", "식품_휴게음식점_서울특별시.csv"]], ignore_index=True)
OURS = {"한식": "한식", "분식": "분식", "경양식": "경양식", "일식": "일식", "중국식": "중국식",
        "호프/통닭": "호프치킨", "통닭(치킨)": "호프치킨", "커피숍": "카페", "까페": "카페"}
SVC = {"한식": "한식음식점", "분식": "분식전문점", "경양식": "양식음식점", "일식": "일식음식점", "중국식": "중식음식점",
       "호프/통닭": "호프-간이주점", "통닭(치킨)": "치킨전문점", "커피숍": "커피-음료", "까페": "커피-음료"}
df["open"] = pd.to_datetime(df["인허가일자"], errors="coerce")
df["close"] = pd.to_datetime(df["폐업일자"], errors="coerce")
df["closed"] = df["영업상태명"].eq("폐업")
d = df[df["업태구분명"].isin(OURS) & df["open"].notna()].copy()
d["업종"] = d["업태구분명"].map(OURS)
d["svc"] = d["업태구분명"].map(SVC)
d = d[~(d["closed"] & d["close"].isna())]
d["end"] = pd.to_datetime(np.where(d["closed"], d["close"], CUTOFF))
d["days"] = (d["end"] - d["open"]).dt.days
d = d[d["days"] >= 30]
d["addr"] = d["지번주소"].astype(str).str.strip()
d = d[d.groupby("addr")["addr"].transform("size") < 50]
d["area"] = pd.to_numeric(d["소재지면적"], errors="coerce")
d["gu"] = d["지번주소"].astype(str).str.extract(r"서울특별시 (\S+구)")[0].fillna("?")
d["floor_txt"] = d["도로명주소"].astype(str).str.extract(r"(지하\s?\d+층|\d+층)")[0]
d["floor"] = d["floor_txt"].str.extract(r"(\d+)")[0].astype(float) * np.where(d["floor_txt"].str.contains("지하", na=False), -1, 1)
d["spot"] = np.where(d["floor_txt"].notna(),
                     d["도로명주소"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip(), None)

# ---------- 2. 같은 자리 과거 이력 ----------
d = d.sort_values("open").reset_index(drop=True)
prior_n = np.zeros(len(d)); prior_mean = np.full(len(d), np.nan)
for _, idx in d[d["spot"].notna()].groupby("spot").groups.items():
    if len(idx) < 2:
        continue
    g = d.loc[idx]
    o, c, a, dd, cl = g["open"].values, g["close"].values, g["area"].values, g["days"].values, g["closed"].values
    for i, ri in enumerate(idx):
        m = cl & (c < o[i]) & (np.abs(a - a[i]) <= 0.15 * np.nan_to_num(a[i], nan=0) + 1e-9)
        if m.any():
            prior_n[ri] = m.sum(); prior_mean[ri] = dd[m].mean()
d["prior_closures"] = prior_n
d["prior_mean_days"] = prior_mean

# ---------- 3. 좌표 → 행정동 (CRS 후보 비교) ----------
gj = json.load(open(RAW / "geo/HangJeongDong_ver20261001.geojson", encoding="utf-8"))
feats = [f for f in gj["features"] if str(f["properties"]["adm_cd2"]).startswith("11")]
polys = [shape(f["geometry"]) for f in feats]
codes = np.array([str(f["properties"]["adm_cd2"])[:8] for f in feats])
gus = np.array([f["properties"]["sggnm"] for f in feats])
OLD = {"11740525": "11740520", "11740526": "11740520", "11680675": "11680740",
       "11230515": "11230536", "11230533": "11230536"}
tree = STRtree(polys)
xy = d[["좌표정보(X)", "좌표정보(Y)"]].apply(pd.to_numeric, errors="coerce")
has_xy = xy.notna().all(axis=1).values


def assign(epsg):
    tr = Transformer.from_crs(epsg, "EPSG:4326", always_xy=True)
    lon, lat = tr.transform(xy["좌표정보(X)"].values[has_xy], xy["좌표정보(Y)"].values[has_xy])
    pt_idx, poly_idx = tree.query(points(lon, lat), predicate="within")
    out = np.full(has_xy.sum(), -1)
    out[pt_idx] = poly_idx
    return out


best = None
sample = np.random.default_rng(0).choice(has_xy.sum(), 20000, replace=False)
gu_xy = d["gu"].values[has_xy]
for epsg in ("EPSG:2097", "EPSG:5174"):
    res = assign(epsg)
    hit = res[sample] >= 0
    match = (gus[res[sample][hit]] == gu_xy[sample][hit]).mean()
    print(f"{epsg}: 서울 경계 안 {hit.mean():.1%}, 자치구 일치 {match:.2%}")
    if best is None or match > best[1]:
        best = (epsg, match, res)
print(f"→ 사용 좌표계 {best[0]}")
dong = np.full(len(d), None, dtype=object)
r = best[2]
dong[np.where(has_xy)[0][r >= 0]] = codes[r[r >= 0]]
d["dong"] = pd.Series(dong).map(lambda c: OLD.get(c, c) if c else None)
print(f"행정동 판정: {d['dong'].notna().mean():.1%} (좌표 없음 {(~has_xy).mean():.1%})")

# ---------- 4. 동네 특성 (개업 직전 분기) ----------
d["q_prev"] = (d["open"] - pd.offsets.QuarterBegin(startingMonth=1)).dt.to_period("Q")
d["q_prev"] = d["open"].dt.to_period("Q") - 1
d["qcode"] = d["q_prev"].dt.year * 10 + d["q_prev"].dt.quarter


def rd(name, enc, usecols):
    t = pd.read_csv(SEOUL / f"서울시 상권분석서비스({name}-행정동).csv", encoding=enc, usecols=usecols)
    t["행정동_코드"] = t["행정동_코드"].astype(str)
    return t


K = ["기준_년분기_코드", "행정동_코드"]
pop = rd("길단위인구", "cp949", K + ["총_유동인구_수"])
res_ = rd("상주인구", "cp949", K + ["총_상주인구_수"])
work = rd("직장인구", "cp949", K + ["총_직장_인구_수"])
chg = rd("상권변화지표", "cp949", K + ["상권_변화_지표_명", "운영_영업_개월_평균", "폐업_영업_개월_평균"])
store = rd("점포", "utf-8-sig", K + ["서비스_업종_코드_명", "전체_점포_수", "프랜차이즈_점포_수", "개업_율", "폐업_률"])
sales = rd("추정매출", "utf-8-sig", K + ["서비스_업종_코드_명", "당월_매출_금액", "당월_매출_건수"])
dongf = pop.merge(res_, on=K, how="outer").merge(work, on=K, how="outer").merge(chg, on=K, how="outer")
svcf = store.merge(sales, on=K + ["서비스_업종_코드_명"], how="left")
svcf["franchise_ratio"] = svcf["프랜차이즈_점포_수"] / svcf["전체_점포_수"].replace(0, np.nan)
svcf["sales_per_store"] = svcf["당월_매출_금액"] / svcf["전체_점포_수"].replace(0, np.nan)
d = d.merge(dongf, left_on=["qcode", "dong"], right_on=K, how="left").drop(columns=K)
d = d.merge(svcf, left_on=["qcode", "dong", "svc"], right_on=K + ["서비스_업종_코드_명"], how="left").drop(columns=K + ["서비스_업종_코드_명"])

# ---------- 5. 라벨·분할·학습 ----------
d["has_prior"] = (d["prior_closures"] > 0).astype(int)
d["prior_mean_days"] = d["prior_mean_days"].fillna(-1)
d["log_area"] = np.log1p(d["area"])
d["month"] = d["open"].dt.month
for c in ["총_유동인구_수", "총_상주인구_수", "총_직장_인구_수", "당월_매출_금액", "sales_per_store", "전체_점포_수"]:
    d["log_" + c] = np.log1p(d[c])

CAT_BASE = ["업종", "gu"]
NUM_BASE = ["log_area", "month", "floor"]
NUM_SPOT = ["prior_closures", "prior_mean_days", "has_prior"]
CAT_DONG = ["상권_변화_지표_명"]
NUM_DONG = ["log_총_유동인구_수", "log_총_상주인구_수", "log_총_직장_인구_수", "운영_영업_개월_평균", "폐업_영업_개월_평균",
            "log_전체_점포_수", "franchise_ratio", "개업_율", "폐업_률", "log_당월_매출_금액", "log_sales_per_store"]
SETS = {"기본(업종·구·면적·층·월)": (CAT_BASE, NUM_BASE),
        "+같은 자리": (CAT_BASE, NUM_BASE + NUM_SPOT),
        "+상권 지표": (CAT_BASE + CAT_DONG, NUM_BASE + NUM_DONG),
        "+같은 자리 +상권 지표": (CAT_BASE + CAT_DONG, NUM_BASE + NUM_SPOT + NUM_DONG)}


def pipe(cat, num, model):
    ct = ColumnTransformer([
        ("c", make_pipeline(SimpleImputer(strategy="constant", fill_value="없음"),
                            OneHotEncoder(handle_unknown="ignore", sparse_output=False)), cat),
        ("n", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), num)])
    return make_pipeline(ct, model)


for years, last_open, split in [(3, CUTOFF - pd.DateOffset(years=3), "2023-01-01"),
                                (2, CUTOFF - pd.DateOffset(years=2), "2024-01-01")]:
    s = d[(d["open"] >= "2021-04-01") & (d["open"] <= last_open) & d["dong"].notna()].copy()
    s["y"] = (s["closed"] & (s["days"] <= 365 * years)).astype(int)
    tr, te = s[s["open"] < split], s[s["open"] >= split]
    print(f"\n===== {years}년 내 폐업 | 학습 {len(tr):,} (~{split[:4]} 이전) / 테스트 {len(te):,} | 폐업률 {tr.y.mean():.1%} / {te.y.mean():.1%}")
    print(f"  동네 지표 결측: 유동인구 {te['총_유동인구_수'].isna().mean():.1%}, 점포 {te['전체_점포_수'].isna().mean():.1%}, 매출 {te['당월_매출_금액'].isna().mean():.1%}")
    for name, (cat, num) in SETS.items():
        line = f"  {name:<22}"
        for mname, m in [("LR", LogisticRegression(max_iter=3000)), ("GBM", HistGradientBoostingClassifier(random_state=0))]:
            p = pipe(cat, num, m).fit(tr[cat + num], tr.y)
            prob = p.predict_proba(te[cat + num])[:, 1]
            top = te.y.values[np.argsort(-prob)[: len(te) // 10]].mean()
            line += f" | {mname} AUC {roc_auc_score(te.y, prob):.3f}, 상위10% {top:.1%}"
            if mname == "GBM" and name.startswith("+같은 자리 +상권"):
                best_p, best_prob = p, prob
        print(line)
    # 등급(3분위)별 실제 폐업률
    t = te.assign(p=best_prob)
    t["grade"] = pd.qcut(t["p"], 3, labels=["낮음", "보통", "높음"])
    print("  등급별 실제 폐업률(GBM 전체 특성):", t.groupby("grade", observed=True)["y"].agg(["mean", "size"]).round(3).to_dict("index"))
    if years == 3:
        cat, num = SETS["+같은 자리 +상권 지표"]
        sub = te.sample(min(6000, len(te)), random_state=0)
        pi = permutation_importance(best_p, sub[cat + num], sub.y, scoring="roc_auc", n_repeats=3, random_state=0)
        imp = pd.Series(pi.importances_mean, index=cat + num).sort_values(ascending=False).head(8)
        print("  중요 특성 (permutation, AUC 감소량):", {k: round(v, 4) for k, v in imp.items()})

print("\n== 면적 누수 점검 (3년 라벨, 2021Q2~2023 개업)")
s = d[(d["open"] >= "2021-04-01") & (d["open"] <= CUTOFF - pd.DateOffset(years=3)) & d["dong"].notna()].copy()
s["y"] = (s["closed"] & (s["days"] <= 365 * 3)).astype(int)
s["area_bin"] = pd.cut(s["area"], [-0.01, 0, 10, 20, 33, 50, 100, 1e9], labels=["0/결측", "~10", "10~20", "20~33", "33~50", "50~100", "100~"])
s["area_bin"] = s["area_bin"].cat.add_categories("결측").fillna("결측")
print(s.groupby("area_bin", observed=True)["y"].agg(["mean", "size"]).round(3).to_string())
print("면적 결측률: 폐업", s[s.y == 1]["area"].isna().mean().round(3), "/ 생존", s[s.y == 0]["area"].isna().mean().round(3))
print("업종별 면적 중앙값(폐업/생존):", s.groupby(["업종", "y"])["area"].median().unstack().round(1).to_dict("index"))
