"""상권 단위 매출 참고: 원본 합치기, 상권 경계(shp) 읽기, 도로명 키 -> 상권 연결, sales_trdar.parquet.

python -m analysis.trdar merge   # 연도별 상권 원본 합치기(검증 후 연도 파일 삭제는 --delete)
python -m analysis.trdar build   # trdar_map.parquet + sales_trdar.parquet
"""
import json
import struct
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .sales import MIN_MONTHLY_SALES, MIN_STORES, MONTHS_PER_QUARTER, PERIOD, QUARTERS, SVC

SEOUL = "data/raw/seoul"
KEY_COLS = ["기준_년분기_코드", "상권_코드", "서비스_업종_코드"]
# 영어 컬럼(점포-상권 2025년 파일) -> 2025년 한글 체계. 옛 한글: 점포_수 -> 일반, 유사_업종_점포_수 -> 전체
EN_COLS = {"stdr_yyqu_cd": "기준_년분기_코드", "trdar_se_cd": "상권_구분_코드", "trdar_se_cd_nm": "상권_구분_코드_명",
           "trdar_cd": "상권_코드", "trdar_cd_nm": "상권_코드_명", "svc_induty_cd": "서비스_업종_코드",
           "svc_induty_cd_nm": "서비스_업종_코드_명", "stor_co": "일반_점포_수", "similr_induty_stor_co": "전체_점포_수",
           "opbiz_rt": "개업_율", "opbiz_stor_co": "개업_점포_수", "clsbiz_rt": "폐업_률", "clsbiz_stor_co": "폐업_점포_수",
           "frc_stor_co": "프랜차이즈_점포_수"}
KO_OLD = {"점포_수": "일반_점포_수", "유사_업종_점포_수": "전체_점포_수"}
STORE_COLS = ["기준_년분기_코드", "상권_구분_코드", "상권_구분_코드_명", "상권_코드", "상권_코드_명", "서비스_업종_코드",
              "서비스_업종_코드_명", "전체_점포_수", "일반_점포_수", "프랜차이즈_점포_수", "개업_율", "개업_점포_수",
              "폐업_률", "폐업_점포_수"]
SALES_NAME = "서울시 상권분석서비스(추정매출-상권)"
STORE_NAME = "서울시 상권분석서비스(점포-상권)"
# 연도별 파일(오래된 것부터). 마지막 접미사 없는 파일이 가장 최신이라 우선.
YEAR_FILES = {
    "sales": ["서울시_상권분석서비스(추정매출-상권)_2021년.csv", "서울시_상권분석서비스(추정매출-상권)_2022년.csv",
              "서울시_상권분석서비스(추정매출-상권)_2023년.csv", "서울시 상권분석서비스(추정매출-상권)_2024년.csv",
              "서울시 상권분석서비스(추정매출-상권)_2025년.csv"],
    "store": ["서울시_상권분석서비스(점포-상권)_2021년.csv", "서울시_상권분석서비스(점포-상권)_2022년.csv",
              "서울시_상권분석서비스(점포-상권)_2023년.csv", "서울시 상권분석서비스(점포-상권)_2024년.csv",
              "서울시 상권분석서비스(점포-상권)_2025년.csv"]}
MAIN = {"sales": SALES_NAME + ".csv", "store": STORE_NAME + ".csv"}


def unify_store_columns(df: pd.DataFrame) -> pd.DataFrame:
    """점포-상권 컬럼을 2025년 체계로 통일(영어·옛 한글). 이미 새 체계면 그대로."""
    df = df.rename(columns=EN_COLS)
    df = df.rename(columns={k: v for k, v in KO_OLD.items() if v not in df.columns})
    return df[STORE_COLS]


def combine(frames: list, key: list):
    """오래된 순 frames를 합쳐 key 중복 제거(최신 우선). 반환 (합친 df, 겹친 키 수, 겹친 키 중 값이 다른 행 수)."""
    all_ = pd.concat([f.assign(_src=i) for i, f in enumerate(frames)], ignore_index=True)
    val_cols = [c for c in all_.columns if c not in key + ["_src"]]
    dup = all_[all_.duplicated(key, keep=False)]
    n_overlap = n_diff = 0
    if len(dup):
        g = dup.drop_duplicates(key + val_cols).groupby(key).size()  # 값까지 같은 행을 합친 뒤 키별 개수
        n_overlap = int(dup.drop_duplicates(key).shape[0])
        n_diff = int((g > 1).sum())
    out = all_.sort_values("_src").drop_duplicates(key, keep="last").drop(columns="_src")
    return out.reset_index(drop=True), n_overlap, n_diff


def _read(path, kind):
    enc = "utf-8-sig" if Path(path).read_bytes()[:3] == bytes([0xEF, 0xBB, 0xBF]) else "cp949"
    df = pd.read_csv(path, encoding=enc)
    return unify_store_columns(df) if kind == "store" else df


def merge_kind(kind: str, root=".", delete=False):
    seoul = Path(root) / SEOUL
    frames = [_read(seoul / n, kind) for n in YEAR_FILES[kind] if (seoul / n).exists()]
    main = seoul / MAIN[kind]
    frames.append(_read(main, kind))
    key = KEY_COLS
    merged, n_ov, n_diff = combine(frames, key)
    merged = merged.sort_values(key).reset_index(drop=True)
    if kind == "store":
        merged["_chk"] = merged["전체_점포_수"] == merged["일반_점포_수"] + merged["프랜차이즈_점포_수"]
        print(f"  전체 = 일반 + 프랜차이즈 성립 {merged['_chk'].mean():.2%} ({len(merged):,}행)")
        by = merged.groupby(merged["기준_년분기_코드"] // 10)["_chk"].mean().round(4).to_dict()
        print(f"  연도별 성립 비율 {by}")
        merged = merged.drop(columns="_chk")
    tmp = main.with_suffix(".tmp")
    merged.to_csv(tmp, index=False, encoding="utf-8-sig")
    tmp.replace(main)
    # 다시 읽어 검증
    back = pd.read_csv(main, encoding="utf-8-sig")
    q = sorted(back["기준_년분기_코드"].unique())
    dups = int(back.duplicated(key).sum())
    print(f"[{kind}] 합친 파일 {len(back):,}행, 분기 {q[0]}~{q[-1]} ({len(q)}개), 키 중복 {dups}, "
          f"겹친 키 {n_ov:,}개 중 값이 다른 것 {n_diff:,}개")
    ok = dups == 0 and len(back) == len(merged) and len(q) == 22
    if delete:
        if not ok:
            raise SystemExit("검증 실패: 연도 파일을 지우지 않음")
        for n in YEAR_FILES[kind]:
            p = seoul / n
            if p.exists():
                p.unlink()
                print(f"  삭제 {n}")
    return back


# ---- shp / dbf 리더 ----
def read_shp(path):
    """Polygon shp -> [rings 리스트]. 레코드마다 [(N,2) ndarray, ...] (링 순서 그대로, 외곽·구멍은 방향으로 구분)."""
    b = Path(path).read_bytes()
    stype = struct.unpack("<i", b[32:36])[0]
    if stype not in (5, 15, 25):
        raise ValueError(f"Polygon shp가 아님(shape type {stype})")
    pos, out = 100, []
    while pos + 8 <= len(b):
        clen = struct.unpack(">i", b[pos + 4:pos + 8])[0] * 2
        rec = b[pos + 8:pos + 8 + clen]
        pos += 8 + clen
        t = struct.unpack("<i", rec[:4])[0]
        if t == 0:
            out.append([])
            continue
        n_parts, n_pts = struct.unpack("<ii", rec[36:44])
        parts = list(struct.unpack(f"<{n_parts}i", rec[44:44 + 4 * n_parts])) + [n_pts]
        off = 44 + 4 * n_parts
        pts = np.frombuffer(rec, dtype="<f8", count=2 * n_pts, offset=off).reshape(n_pts, 2)
        out.append([pts[parts[i]:parts[i + 1]] for i in range(n_parts)])
    return out


def read_dbf(path, encoding="utf-8"):
    """dBase III/IV -> DataFrame (문자열 필드는 strip, 숫자 필드는 float)."""
    b = Path(path).read_bytes()
    n, hlen, rlen = struct.unpack("<IHH", b[4:12])
    fields, p = [], 32
    while b[p] != 0x0D:
        name = b[p:p + 11].split(b"\0")[0].decode("ascii")
        fields.append((name, chr(b[p + 11]), b[p + 16]))
        p += 32
    rows = []
    for i in range(n):
        rec = b[hlen + i * rlen:hlen + (i + 1) * rlen]
        if rec[:1] == b"*":
            continue
        q, row = 1, []
        for name, ft, ln in fields:
            raw = rec[q:q + ln].decode(encoding, errors="replace").strip()
            q += ln
            if ft in "NF":
                row.append(float(raw) if raw else np.nan)
            else:
                row.append(raw)
        rows.append(row)
    return pd.DataFrame(rows, columns=[f[0] for f in fields])


def rings_to_polygon(rings):
    """링 목록 -> shapely Polygon/MultiPolygon. 시계 방향 링 = 외곽, 반시계 = 구멍(shp 규칙). 구멍은 포함하는 외곽에서 뺀다."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    outers, holes = [], []
    for r in rings:
        if len(r) < 4:
            continue
        area2 = float(np.sum(r[:-1, 0] * r[1:, 1] - r[1:, 0] * r[:-1, 1]))
        (outers if area2 < 0 else holes).append(Polygon(r))
    if not outers:  # 방향이 뒤집힌 파일 대비
        outers, holes = holes, []
    geom = unary_union([p.buffer(0) for p in outers])
    for h in holes:
        geom = geom.difference(h.buffer(0))
    return geom


def load_areas(root="."):
    """상권 경계 DataFrame[trdar_cd(str), trdar_name, trdar_type, area_m2, geometry(EPSG:5181)]."""
    base = Path(root) / SEOUL / "area_shp"
    meta = read_dbf(base / "trdar_area.dbf", "utf-8")
    shapes = read_shp(base / "trdar_area.shp")
    assert len(meta) == len(shapes), (len(meta), len(shapes))
    df = pd.DataFrame({"trdar_cd": meta["TRDAR_CD"].astype(str), "trdar_name": meta["TRDAR_CD_N"],
                       "trdar_type": meta["TRDAR_SE_1"], "area_m2": meta["RELM_AR"]})
    df["geometry"] = [rings_to_polygon(s) for s in shapes]
    return df


def validate_areas(areas: pd.DataFrame, root="."):
    """영역-상권 CSV 중심 좌표가 자기 다각형 안에 드는 비율(EPSG:5181 가정 검증)."""
    from shapely.geometry import Point
    c = pd.read_csv(Path(root) / SEOUL / "서울시 상권분석서비스(영역-상권).csv", encoding="cp949")
    c["상권_코드"] = c["상권_코드"].astype(str)
    g = areas.set_index("trdar_cd")["geometry"]
    hit = tot = 0
    for r in c.itertuples():
        if r.상권_코드 in g.index:
            tot += 1
            hit += bool(g[r.상권_코드].buffer(1).contains(Point(r.엑스좌표_값, r.와이좌표_값)))
    return hit, tot, len(c)


MIN_CENTROID_SHARE = 0.95


def check_centroid_share(hit: int, tot: int, minimum: float = MIN_CENTROID_SHARE) -> float:
    """좌표계 점검: 중심점이 자기 다각형 안인 비율이 minimum 미만이면 SystemExit(비 0)."""
    share = hit / tot if tot else 0.0
    if share < minimum:
        raise SystemExit(f"좌표계 점검 실패: 영역 중심점이 자기 상권 다각형 안인 비율 {share:.1%} ({hit}/{tot}) < {minimum:.0%}. "
                         "좌표계(EPSG:5181 가정)나 경계 파일을 확인하세요. 산출물을 쓰지 않았습니다.")
    return share


def assign_points(x, y, areas: pd.DataFrame) -> np.ndarray:
    """점(5181 x, y) -> 상권 위치 인덱스(areas 행 번호), 밖이면 -1. 여러 상권에 걸치면 면적이 작은 쪽."""
    from shapely import STRtree, points
    order = np.argsort(areas["area_m2"].to_numpy(), kind="stable")  # 작은 면적 먼저
    geoms = areas["geometry"].to_numpy()
    tree = STRtree(geoms)
    pts = points(np.asarray(x, float), np.asarray(y, float))
    pi, gi = tree.query(pts, predicate="intersects")
    best = np.full(len(pts), -1)
    rank = np.empty(len(areas), int)
    rank[order] = np.arange(len(areas))
    best_rank = np.full(len(pts), 10 ** 9)
    for p, g in zip(pi, gi):
        if rank[g] < best_rank[p]:
            best_rank[p], best[p] = rank[g], g
    return best


def build_trdar_map(root="."):
    """도로명 키 -> 상권 연결표. 키마다 좌표 중앙값 하나(5174 -> 5181)."""
    from pyproj import Transformer
    from .clean import clean
    from .keys import add_keys
    from .load import load_raw
    raw = load_raw(Path(root) / "data/raw")
    d = clean(raw)
    d = add_keys(d)
    d = d[d["road_key"].notna()].dropna(subset=["좌표정보(X)", "좌표정보(Y)"])
    d = d[(d["좌표정보(X)"] > 0) & (d["좌표정보(Y)"] > 0)]
    g = d.groupby("road_key")[["좌표정보(X)", "좌표정보(Y)"]].median()
    all_keys = d["road_key"].nunique()
    tr = Transformer.from_crs("EPSG:5174", "EPSG:5181", always_xy=True)
    x, y = tr.transform(g["좌표정보(X)"].to_numpy(), g["좌표정보(Y)"].to_numpy())
    areas = load_areas(root)
    idx = assign_points(x, y, areas)
    m = idx >= 0
    out = pd.DataFrame({"road_key": g.index[m], "trdar_cd": areas["trdar_cd"].to_numpy()[idx[m]],
                        "trdar_name": areas["trdar_name"].to_numpy()[idx[m]],
                        "trdar_type": areas["trdar_type"].to_numpy()[idx[m]]}).reset_index(drop=True)
    return out, all_keys


def build_sales_trdar(sales: pd.DataFrame, stores: pd.DataFrame, areas: pd.DataFrame):
    """sales_dong과 같은 규칙(업종 매핑, 4분기 평균, 하한, 최소 3곳 null). areas: trdar_cd, trdar_name.
    반환 DataFrame[trdar_cd, trdar_name, industry, monthly_sales_per_store, min_stores, period]."""
    s = sales[sales["기준_년분기_코드"].isin(QUARTERS)].copy()
    t = stores[stores["기준_년분기_코드"].isin(QUARTERS)].copy()
    for df in (s, t):
        df["상권_코드"] = df["상권_코드"].astype(str)
    key = ["상권_코드", "서비스_업종_코드_명", "기준_년분기_코드"]
    s_idx = s.drop_duplicates(key).set_index(key)["당월_매출_금액"].to_dict()
    t_idx = t.drop_duplicates(key).set_index(key)["전체_점포_수"].to_dict()
    known = set(t["상권_코드"])
    rows = []
    for code, name in zip(areas["trdar_cd"], areas["trdar_name"]):
        if code not in known:
            continue
        for ind, comps in SVC.items():
            sum_s = sum_n = 0.0
            per_min, complete = [], True
            for comp in comps:
                ns = [t_idx.get((code, comp, q)) for q in QUARTERS]
                ss = [s_idx.get((code, comp, q)) for q in QUARTERS]
                if any(v is None or pd.isna(v) for v in ns):
                    per_min.append(0)
                    complete = False
                    continue
                per_min.append(int(min(ns)))
                sum_n += float(sum(ns))
                if any(v is None or pd.isna(v) for v in ss):
                    complete = False
                else:
                    sum_s += float(sum(ss))
            min_n = min(per_min)
            ok = complete and min_n >= MIN_STORES and sum_n > 0
            val = sum_s / sum_n / MONTHS_PER_QUARTER if ok else None
            if val is not None and val < MIN_MONTHLY_SALES:
                val = None
            rows.append({"trdar_cd": code, "trdar_name": name, "industry": ind, "monthly_sales_per_store": val,
                         "min_stores": int(min_n), "period": PERIOD})
    out = pd.DataFrame(rows)
    out["monthly_sales_per_store"] = out["monthly_sales_per_store"].astype(float)
    return out


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    root = "."
    if argv[0] == "merge":
        for kind in ("sales", "store"):
            merge_kind(kind, root, delete="--delete" in argv)
    elif argv[0] == "build":
        from .build import write_manifest
        out = Path(root) / "data/processed"
        areas = load_areas(root)
        hit, tot, n = validate_areas(areas, root)
        print(f"경계 {len(areas)}개, 영역 CSV 중심점이 자기 다각형 안 {hit}/{tot} ({hit / max(tot, 1):.1%}), CSV {n}행")
        check_centroid_share(hit, tot)
        cmap, n_keys = build_trdar_map(root)
        cmap.to_parquet(out / "trdar_map.parquet", index=False)
        print(f"trdar_map.parquet {len(cmap):,}행 / road_key {n_keys:,}개 = 상권 안 {len(cmap) / n_keys:.1%}")
        seoul = Path(root) / SEOUL
        sales = pd.read_csv(seoul / (SALES_NAME + ".csv"), encoding="utf-8-sig")
        stores = pd.read_csv(seoul / (STORE_NAME + ".csv"), encoding="utf-8-sig")
        st = build_sales_trdar(sales, stores, areas)
        st["built_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        st.to_parquet(out / "sales_trdar.parquet", index=False)
        ok = st["monthly_sales_per_store"].notna()
        print(f"sales_trdar.parquet {len(st):,}행, 값 있음 {int(ok.sum()):,} ({ok.mean():.1%})")
        write_manifest(out, require_core=False)


if __name__ == "__main__":
    main(sys.argv[1:] or ["build"])
