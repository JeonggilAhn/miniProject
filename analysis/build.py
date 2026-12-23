"""오프라인 산출물 전체 빌드: python -m analysis.build [프로젝트 루트]

data/processed/에 docs/interfaces.md 2절 파일을 모두 만든다. 상호는 출력·저장하지 않는다.
"""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import sklearn

from .clean import CUTOFF, add_franchise, clean
from .cohort import (INDUSTRIES, build_cohort_table, closed_mean_months, cohort_members, overall_rate_2y)
from .keys import add_keys
from .load import SECTOR, load_raw
from .op_link import add_operator_columns, short_share
from .model import NUM, TRAIN_START, fit_evaluate, prepare, split
from .review import review_sample
from .sales import build_sales, load_current_dongs

SCHEMA_VERSION = 1
CAT_SVC = ["industry", "gu"]
FEATURES = CAT_SVC + NUM
TRAIN_END = "2023-12-31"
INDUSTRY = {"한식": "한식", "분식": "분식", "경양식": "경양식", "일식": "일식", "중국식": "중국식",
            "호프치킨": "호프·치킨", "카페": "카페"}


def make_spots(d: pd.DataFrame) -> pd.DataFrame:
    """정제·키 부여를 마친 DataFrame -> spots.parquet 스키마(2.1). 상호·원주소 컬럼은 만들지 않는다."""
    s = pd.DataFrame({
        "road_key": d["road_key"], "jibun_key": d["jibun_key"], "floors": d["floors"],
        "area": d["area"].astype(float), "industry": d["industry"],
        "open_date": d["open"].dt.date,
        "close_date": d["close"].where(d["closed"]).dt.date,
        "is_open": ~d["closed"]})
    return s.reset_index(drop=True)


def prepare_model_frame(d: pd.DataFrame) -> pd.DataFrame:
    """모델 입력 컬럼(industry, gu, log_area, floor(다층이면 가장 낮은 층), franchise)과 라벨 y."""
    d = d.copy()
    d["floor"] = d["floor_min"]
    return prepare(d)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


CORE_ARTIFACTS = ["spots.parquet", "cohort_table.parquet", "closure_model.joblib", "model_meta.json",
                  "grade_cuts.json", "baseline.json", "sales_dong.parquet"]
OPTIONAL_ARTIFACTS = ["trdar_map.parquet", "sales_trdar.parquet"]  # python -m analysis.trdar build 산출물(있을 때만)


def write_manifest(out: Path, built_at: str | None = None, require_core: bool = True) -> dict:
    """out 안의 산출물을 모두 다시 해시해 manifest.json을 쓴다. 기존 manifest의 built_at은 built_at 미지정 시 유지.
    선택 산출물(상권)은 파일이 있으면 항상 포함. 반환: files 딕셔너리."""
    out = Path(out)
    mpath = out / "manifest.json"
    old = {}
    if mpath.exists():
        try:
            old = json.loads(mpath.read_text(encoding="utf-8"))
        except ValueError:
            old = {}
    files = {}
    for name in CORE_ARTIFACTS + OPTIONAL_ARTIFACTS:
        p = out / name
        if not p.exists() and (name in OPTIONAL_ARTIFACTS or not require_core):
            continue
        info = {"sha256": sha256_file(p)}
        if name.endswith(".parquet"):
            info["rows"] = int(pq.ParquetFile(p).metadata.num_rows)
        files[name] = info
    manifest = {"schema_version": old.get("schema_version", SCHEMA_VERSION),
                "built_at": built_at or old.get("built_at", ""), "files": files}
    if built_at is not None or "schema_version" not in old:
        manifest["schema_version"] = SCHEMA_VERSION
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return files


def feature_groups(names) -> dict:
    """원래 특성별 변환 후 열 인덱스 목록."""
    pre = {"industry": "c__industry_", "gu": "c__gu_", "area": "n__log_area", "floor": "n__floor",
           "franchise": "n__franchise"}
    return {k: [i for i, n in enumerate(names) if n.startswith(v)] for k, v in pre.items()}


def main(root="."):
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(root)
    out = root / "data/processed"
    out.mkdir(parents=True, exist_ok=True)
    built_at = datetime.now().astimezone().isoformat(timespec="seconds")

    # 1. 로드·정제(2015년 이전 포함)
    raw = load_raw(root / "data/raw")
    print(f"원본 {len(raw):,}건")
    d, stats = clean(raw, CUTOFF, return_stats=True)
    for k, v in stats.items():
        print(f"  {k}: {v:,}")
    d["industry"] = d["업종"].map(INDUSTRY)
    d = add_keys(d)
    print(f"road_key 있음 {d['road_key'].notna().mean():.1%}, jibun_key 있음 {d['jibun_key'].notna().mean():.1%}, "
          f"층 정보 있음 {d['floor_min'].notna().mean():.1%}, 다층 {(d['floors'].map(len) > 1).mean():.2%} (정제 후 {len(d):,}건)")

    # 2. spots
    spots = make_spots(d)
    spots, op = add_operator_columns(spots, d, raw, root / "data/raw")
    if op["mfds"]:
        vc = spots["op_info"].value_counts().to_dict()
        print(f"  운영자 교체 연결: 영업 중 spots op_info {vc}, 교체 합계 {int(spots['op_changes'].fillna(0).sum()):,}")
    else:
        print("  식약처 변경 이력 파일 없음: op_* 기본값(none)")
    spots.to_parquet(out / "spots.parquet", index=False)
    print(f"spots.parquet {len(spots):,}행, 컬럼 {list(spots.columns)}")

    # 3. 가맹 추정(2015년 이후 개업만 필요: 학습·칸 모두 2015 이후)
    universe = raw[raw["업태구분명"].isin(SECTOR) & raw["open"].notna()].dropna(subset=["좌표정보(X)", "좌표정보(Y)"])
    recent = d["open"] >= "2015-01-01"
    d["franchise"] = 0
    d.loc[recent, "franchise"] = add_franchise(d[recent], universe)
    d = prepare_model_frame(d)

    # 4. 모델(학습 구간, 행정동 필터 없음, 재학습 없음)
    tr, te = split(d, CUTOFF)
    r = fit_evaluate(tr, te, cat=CAT_SVC)
    g = r["grade_rate"]
    print(f"[모델] 학습 {r['n_train']:,} / 테스트 {r['n_test']:,} | 폐업률 학습 {r['rate_train']:.1%} 테스트 {r['rate_test']:.1%}")
    print(f"  테스트 AUC {r['auc']:.3f} [{r['ci'][0]:.3f}~{r['ci'][1]:.3f}] | 등급 낮/보/높 폐업률 "
          f"{g[0]:.1%}/{g[1]:.1%}/{g[2]:.1%} (n {r['grade_n']}) | 높음/평균 {g[2] / r['rate_test']:.2f}배")
    model = r["model"]
    cuts = {"low_max": float(r["cuts"][0]), "mid_max": float(r["cuts"][1])}
    names = [str(n) for n in model[0].get_feature_names_out()]
    lr = model[-1]
    train_mean_z = model[0].transform(tr[FEATURES]).mean(axis=0)
    joblib.dump(model, out / "closure_model.joblib")
    (out / "grade_cuts.json").write_text(json.dumps(cuts, ensure_ascii=False, indent=1), encoding="utf-8")
    meta = {"sha256": sha256_file(out / "closure_model.joblib"), "sklearn_version": sklearn.__version__,
            "train_period": [TRAIN_START, TRAIN_END], "feature_names_out": names,
            "feature_groups": feature_groups(names), "coef": [float(v) for v in lr.coef_[0]],
            "intercept": float(lr.intercept_[0]), "train_mean_z": [float(v) for v in train_mean_z]}
    (out / "model_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  특성 {len(names)}열, 그룹 { {k: len(v) for k, v in meta['feature_groups'].items()} }, 경계 {cuts}")

    # 5. 같은 조건 칸
    members = cohort_members(d)
    cohort = build_cohort_table(members, model, FEATURES, cuts)
    cohort.to_parquet(out / "cohort_table.parquet", index=False)
    print(f"cohort_table.parquet {len(cohort)}칸, 칸 업소 {int(cohort['n'].sum()):,} (정제 후 2015~2024 개업 중 층·면적 있음), "
          f"n<30 {int((cohort['n'] < 30).sum())}칸, at_risk_36<100 {int((cohort['at_risk_36'] < 100).sum())}칸, "
          f"cell_grade {cohort['cell_grade'].value_counts(dropna=False).to_dict()}")

    # 6. baseline
    base = {"overall_rate_2y": round(overall_rate_2y(d), 4), "closed_mean_months": closed_mean_months(d)}
    if op["mfds"]:
        base["op_short_share"] = short_share(spots)  # 업종별 지난 운영자 중 1년 안에 넘긴 비율
        print(f"  1년 안에 넘긴 운영자 비율 {base['op_short_share']}")
    (out / "baseline.json").write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding="utf-8")
    n_in = int(((d["open"] >= "2015-01-01") & (d["open"] <= "2024-12-16")).sum())
    print(f"baseline.json overall_rate_2y {base['overall_rate_2y']:.1%} (n {n_in:,}), 폐업 평균 개월 {base['closed_mean_months']}")

    # 7. 매출 참고 표
    seoul = root / "data/raw/seoul"
    sales_raw = pd.read_csv(seoul / "서울시 상권분석서비스(추정매출-행정동).csv", encoding="utf-8-sig",
                            usecols=["기준_년분기_코드", "행정동_코드", "서비스_업종_코드_명", "당월_매출_금액"])
    stores_raw = pd.read_csv(seoul / "서울시 상권분석서비스(점포-행정동).csv", encoding="utf-8-sig",
                             usecols=["기준_년분기_코드", "행정동_코드", "서비스_업종_코드_명", "전체_점포_수"])
    dongs = load_current_dongs(root / "data/raw/geo/HangJeongDong_ver20261001.geojson")
    sales, failed = build_sales(sales_raw, stores_raw, dongs, built_at)
    sales.to_parquet(out / "sales_dong.parquet", index=False)
    known = set(stores_raw["행정동_코드"].astype(str))
    diff = sorted(c for c in dongs if c not in known)
    print(f"sales_dong.parquet {len(sales):,}행 (현행 행정동 {len(dongs)} x 업종 {len(INDUSTRIES)}), 코드가 상권과 다른 현행 동 {diff}, "
          f"매핑 실패 {len(failed)}건 {failed}")
    ok = sales["monthly_sales_per_store"].notna()
    print(f"  매출 있음 {int(ok.sum()):,} / null {int((~ok).sum()):,} (min_stores<3, 분기 누락, 월 100만 원 미만)")
    print(sales[ok].groupby("industry")["monthly_sales_per_store"].median().div(1e4).round(0).to_dict(), "(동 중앙값, 만원)")

    # 8. 판정 검수 표본
    rs = review_sample(d)
    rs[["spot_id", "road_key", "floor", "result", "n_businesses", "detail"]].to_csv(
        out / "review_sample.csv", index=False, encoding="utf-8-sig")
    print(f"review_sample.csv {len(rs)}건 (판정 spot, 업소 수 분포 {rs['n_businesses'].value_counts().sort_index().to_dict()})")

    # 9. manifest(마지막)
    files = write_manifest(out, built_at=built_at)
    print("manifest.json", {k: v.get("rows") for k, v in files.items()})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
