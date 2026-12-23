import struct
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from analysis import trdar as T

REAL = Path("data/raw/seoul/area_shp/trdar_area.shp")


def _write_shp(path, polys):
    """polys: [[ring ndarray, ...]] -> 최소 Polygon shp."""
    recs = b""
    for i, rings in enumerate(polys, 1):
        pts = np.vstack(rings)
        parts = np.cumsum([0] + [len(r) for r in rings[:-1]])
        bbox = (pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max())
        body = struct.pack("<i4dii", 5, *bbox, len(rings), len(pts))
        body += struct.pack(f"<{len(parts)}i", *parts) + pts.astype("<f8").tobytes()
        recs += struct.pack(">ii", i, len(body) // 2) + body
    head = struct.pack(">i", 9994) + b"\0" * 20 + struct.pack(">i", (100 + len(recs)) // 2) + struct.pack("<ii", 1000, 5) + b"\0" * 64
    Path(path).write_bytes(head + recs)


def test_read_shp_multi_ring(tmp_path):
    outer = np.array([[0, 0], [0, 10], [10, 10], [10, 0], [0, 0]], float)  # 시계 = 외곽
    hole = np.array([[3, 3], [7, 3], [7, 7], [3, 7], [3, 3]], float)  # 반시계 = 구멍
    other = np.array([[20, 0], [20, 5], [25, 5], [25, 0], [20, 0]], float)
    p = tmp_path / "a.shp"
    _write_shp(p, [[outer, hole], [other]])
    shapes = T.read_shp(p)
    assert [len(s) for s in shapes] == [2, 1]
    g = T.rings_to_polygon(shapes[0])
    assert g.area == pytest.approx(100 - 16)


def test_unify_store_columns_all_systems():
    en = pd.DataFrame([{c: 1 for c in T.EN_COLS}])
    en["stor_co"], en["similr_induty_stor_co"], en["frc_stor_co"] = 3, 5, 2
    out = T.unify_store_columns(en)
    assert list(out.columns) == T.STORE_COLS
    assert out.loc[0, "일반_점포_수"] == 3 and out.loc[0, "전체_점포_수"] == 5 and out.loc[0, "프랜차이즈_점포_수"] == 2
    old = out.rename(columns={"일반_점포_수": "점포_수", "전체_점포_수": "유사_업종_점포_수"})
    again = T.unify_store_columns(old)
    assert again.loc[0, "일반_점포_수"] == 3 and again.loc[0, "전체_점포_수"] == 5
    assert list(T.unify_store_columns(out).columns) == T.STORE_COLS  # 이미 새 체계


def test_combine_latest_wins_and_counts_diff():
    key = ["k"]
    a = pd.DataFrame({"k": [1, 2, 3], "v": [10, 20, 30]})
    b = pd.DataFrame({"k": [3, 4], "v": [31, 40]})
    c = pd.DataFrame({"k": [2, 3], "v": [20, 31]})
    out, n_ov, n_diff = T.combine([a, b, c], key)
    assert out.set_index("k")["v"].to_dict() == {1: 10, 2: 20, 3: 31, 4: 40}
    assert (n_ov, n_diff) == (2, 1)  # 겹친 키 2,3 중 3만 값이 다름


def test_assign_points_smaller_area_wins():
    from shapely.geometry import box
    areas = pd.DataFrame({"area_m2": [10000.0, 100.0], "geometry": [box(0, 0, 100, 100), box(40, 40, 60, 60)]})
    idx = T.assign_points([50, 10, 500], [50, 10, 500], areas)
    assert list(idx) == [1, 0, -1]


def test_sales_trdar_rules():
    q = T.QUARTERS
    def rows(code, comp, n, sales):
        return [{"기준_년분기_코드": x, "상권_코드": code, "서비스_업종_코드_명": comp, "전체_점포_수": n, "당월_매출_금액": sales} for x in q]
    both = pd.DataFrame(rows("1", "일식음식점", 10, 3e9) + rows("2", "일식음식점", 2, 3e9) + rows("3", "일식음식점", 10, 1e6))
    areas = pd.DataFrame({"trdar_cd": ["1", "2", "3", "9"], "trdar_name": list("abcd")})
    out = T.build_sales_trdar(both, both.rename(columns={}), areas)
    j = out[out.industry == "일식"].set_index("trdar_cd")
    assert j.loc["1", "monthly_sales_per_store"] == pytest.approx(3e9 / 10 / 3)
    assert pd.isna(j.loc["2", "monthly_sales_per_store"]) and j.loc["2", "min_stores"] == 2  # 3곳 미만
    assert pd.isna(j.loc["3", "monthly_sales_per_store"])  # 100만 원 하한
    assert "9" not in j.index  # 점포 표에 없는 상권은 저장 안 함


@pytest.mark.skipif(not REAL.exists(), reason="상권 shp 없음")
def test_real_areas_centroid_inside():
    areas = T.load_areas(".")
    assert len(areas) == 1650
    hit, tot, _ = T.validate_areas(areas, ".")
    assert hit == tot == 1650
