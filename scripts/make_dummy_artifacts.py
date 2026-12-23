"""Write synthetic artifacts matching docs/interfaces.md section 2 into data/processed/dummy/.

Values are meaningless; they exist so backend/frontend can develop before real artifacts.
"""
import hashlib
import json
from datetime import date, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "processed" / "dummy"
INDUSTRIES = ["한식", "분식", "경양식", "일식", "중국식", "호프·치킨", "카페"]
AREA_BINS = ["<20", "20~33", "33~50", "50~100", "100+"]
GUS = ["노원구", "마포구", "강남구"]
rng = np.random.default_rng(0)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_model():
    n = 600
    X = pd.DataFrame({
        "industry": rng.choice(INDUSTRIES, n), "gu": rng.choice(GUS, n),
        "log_area": np.log1p(rng.uniform(10, 150, n)), "floor": rng.choice([-1, 1, 2], n),
        "franchise": rng.integers(0, 2, n)})
    logit = -1.0 - 0.6 * (X.log_area - X.log_area.mean()) - 0.5 * X.franchise
    y = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)
    ct = ColumnTransformer([
        ("c", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["industry", "gu"]),
        ("n", StandardScaler(), ["log_area", "floor", "franchise"])])
    model = make_pipeline(ct, LogisticRegression(max_iter=1000)).fit(X, y)
    Z = model[0].transform(X)
    p = model.predict_proba(X)[:, 1]
    names = list(model[0].get_feature_names_out())
    groups = {
        "industry": [i for i, s in enumerate(names) if s.startswith("c__industry_")],
        "gu": [i for i, s in enumerate(names) if s.startswith("c__gu_")],
        "area": [names.index("n__log_area")], "floor": [names.index("n__floor")],
        "franchise": [names.index("n__franchise")]}
    cuts = {"low_max": float(np.quantile(p, 1 / 3)), "mid_max": float(np.quantile(p, 2 / 3))}
    return model, X, Z, names, groups, cuts


def grade(p, cuts):
    return "low" if p < cuts["low_max"] else "mid" if p < cuts["mid_max"] else "high"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    model, X, Z, names, groups, cuts = build_model()
    joblib.dump(model, OUT / "closure_model.joblib")
    lr = model[-1]
    meta = {"sha256": sha256(OUT / "closure_model.joblib"), "sklearn_version": sklearn.__version__,
            "train_period": ["2021-04-01", "2023-12-31"], "feature_names_out": names,
            "feature_groups": groups, "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]),
            "train_mean_z": Z.mean(axis=0).tolist(), "dummy": True}
    (OUT / "model_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "grade_cuts.json").write_text(json.dumps(cuts), encoding="utf-8")

    rows = []
    for ind in INDUSTRIES:
        for ab in AREA_BINS:
            for ug in (False, True):
                n = int(rng.integers(10, 3000)) if (ind, ab) != ("카페", "100+") else 12
                xbar = Z.mean(axis=0) + rng.normal(0, 1.0, Z.shape[1])
                p = 1 / (1 + np.exp(-(lr.intercept_[0] + xbar @ lr.coef_[0])))
                k = sorted(rng.uniform(0.5, 0.95, 3), reverse=True)
                rows.append({"industry": ind, "area_bin": ab, "underground": ug, "n": n,
                             "rate_2y": float(rng.uniform(0.1, 0.45)), "km_12": k[0], "km_24": k[1], "km_36": k[2],
                             "timing": rng.uniform(0.02, 0.09, 6).tolist(), "at_risk_36": int(n * 0.5),
                             "xbar_z": xbar.tolist(), "cell_grade": grade(p, cuts) if n >= 30 else None})
    pd.DataFrame(rows).to_parquet(OUT / "cohort_table.parquet", index=False)

    spots = pd.DataFrame([
        # 같은 호실(1층 ~30㎡)에서 순차 폐업 3곳 + 현재 영업 1곳
        ("노원구|상계로|12-0", "노원구|상계동|100-1", [1], 30.0, "일식", date(2017, 3, 1), date(2017, 9, 1), False),
        ("노원구|상계로|12-0", "노원구|상계동|100-1", [1], 31.0, "호프·치킨", date(2018, 1, 1), date(2018, 11, 1), False),
        ("노원구|상계로|12-0", "노원구|상계동|100-1", [1], 29.0, "호프·치킨", date(2019, 2, 1), date(2019, 11, 15), False),
        ("노원구|상계로|12-0", "노원구|상계동|100-1", [1], 30.0, "카페", date(2020, 5, 1), None, True),
        # 같은 층, 기간 겹침
        ("마포구|월드컵로|5-2", "마포구|망원동|20-3", [2], 45.0, "한식", date(2016, 1, 1), date(2019, 1, 1), False),
        ("마포구|월드컵로|5-2", "마포구|망원동|20-3", [2], 44.0, "분식", date(2018, 6, 1), date(2020, 6, 1), False),
        # 면적 결측, 다층
        ("마포구|월드컵로|5-2", "마포구|망원동|20-3", [1, 2], None, "카페", date(2021, 1, 1), date(2022, 3, 1), False),
        ("강남구|테헤란로|200-0", "강남구|역삼동|800-0", [-1], 80.0, "중국식", date(2015, 4, 1), date(2016, 2, 1), False),
        ("강남구|테헤란로|200-0", "강남구|역삼동|800-0", [-1], 82.0, "경양식", date(2016, 6, 1), date(2021, 6, 1), False),
        ("강남구|테헤란로|200-0", "강남구|역삼동|800-0", [3], 120.0, "한식", date(2022, 1, 1), None, True),
    ], columns=["road_key", "jibun_key", "floors", "area", "industry", "open_date", "close_date", "is_open"])
    # op_* (12/22): open licences get operator-change fields; closed ones are "none".
    spots["op_info"] = "none"
    spots["op_changes"] = pd.array([None] * len(spots), dtype="Int64")
    spots["op_changes_sure"] = pd.array([None] * len(spots), dtype="Int64")
    spots["op_tenure_bin"] = None
    spots.loc[3, ["op_info", "op_changes", "op_changes_sure", "op_tenure_bin"]] = ["matched", 4, 3, "1to3y"]
    spots.loc[9, ["op_info", "op_changes", "op_changes_sure"]] = ["matched", 1, 0]
    spots.to_parquet(OUT / "spots.parquet", index=False)

    baseline = {"overall_rate_2y": 0.235, "closed_mean_months": {
        "한식": 35.9, "분식": 35.7, "경양식": 38.0, "일식": 38.7, "중국식": 36.2, "호프·치킨": 40.0, "카페": 37.7}}
    (OUT / "baseline.json").write_text(json.dumps(baseline, ensure_ascii=False, indent=1), encoding="utf-8")

    built = datetime.now().isoformat(timespec="seconds")
    sales = [{"dong_code": dc, "dong_name": dn, "industry": ind,
              "monthly_sales_per_store": None if (dc == "11350600" and ind == "중국식") else float(rng.integers(1, 9)) * 1e7,
              "min_stores": 2 if (dc == "11350600" and ind == "중국식") else int(rng.integers(3, 40)),
              "period": "2025Q3~2026Q2", "built_at": built}
             for dc, dn in [("11350600", "상계1동"), ("11440690", "망원1동")] for ind in INDUSTRIES]
    pd.DataFrame(sales).to_parquet(OUT / "sales_dong.parquet", index=False)

    # 12/23 CTO M2: 상권 표도 더미로 만들어 load_artifacts -> lookup_area 경로가 CI에서 돈다.
    # 상계로 12 = 상권 안(5곳 이상, 상권 값), 월드컵로 5-2 = 상권 안이지만 4곳(동 값으로 대체), 테헤란로 200 = 상권 밖.
    pd.DataFrame([
        {"road_key": "노원구|상계로|12-0", "trdar_cd": "3110001", "trdar_name": "가상역", "trdar_type": "발달상권"},
        {"road_key": "마포구|월드컵로|5-2", "trdar_cd": "3110002", "trdar_name": "예시골목", "trdar_type": "골목상권"},
    ]).to_parquet(OUT / "trdar_map.parquet", index=False)
    pd.DataFrame([
        {"trdar_cd": cd, "trdar_name": nm, "industry": ind,
         "monthly_sales_per_store": float(v) * 1e7, "min_stores": n, "period": "2025Q3~2026Q2", "built_at": built}
        for cd, nm, n, v in [("3110001", "가상역", 12, 3), ("3110002", "예시골목", 4, 5)] for ind in INDUSTRIES
    ]).to_parquet(OUT / "sales_trdar.parquet", index=False)

    files = ["spots.parquet", "cohort_table.parquet", "closure_model.joblib", "model_meta.json",
             "grade_cuts.json", "baseline.json", "sales_dong.parquet", "trdar_map.parquet", "sales_trdar.parquet"]
    manifest = {"schema_version": 1, "built_at": built, "dummy": True,
                "files": {f: {"sha256": sha256(OUT / f)} for f in files}}
    for f in ["spots.parquet", "cohort_table.parquet", "sales_dong.parquet", "trdar_map.parquet", "sales_trdar.parquet"]:
        manifest["files"][f]["rows"] = len(pd.read_parquet(OUT / f))
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"dummy artifacts written: {OUT}")


if __name__ == "__main__":
    main()
