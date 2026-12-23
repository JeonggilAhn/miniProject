import numpy as np
import pandas as pd

from analysis.build import CAT_SVC, FEATURES, feature_groups, make_spots
from analysis.cohort import (INDUSTRIES, area_bin, build_cohort_table, cell_stats, cohort_members, km_curve,
                             surv_at)
from analysis.keys import add_keys, jibun_key, parse_floors, road_key
from analysis.model import make_pipeline_model
from analysis.review import judge_room
from analysis.sales import MIN_MONTHLY_SALES, PERIOD, QUARTERS, build_sales

SALES_COLS = ["기준_년분기_코드", "행정동_코드", "서비스_업종_코드_명", "당월_매출_금액"]
STORE_COLS = ["기준_년분기_코드", "행정동_코드", "서비스_업종_코드_명", "전체_점포_수"]


def test_area_bin_boundaries():
    s = area_bin(pd.Series([19.99, 20.0, 32.99, 33.0, 49.99, 50.0, 99.99, 100.0, 0.0, np.nan]))
    assert list(s[:8]) == ["<20", "20~33", "20~33", "33~50", "33~50", "50~100", "50~100", "100+"]
    assert s[8:].isna().all()


def _sales_fixture(store_counts, sales_amount=3_000_000, svc="한식음식점", code=11110515):
    """store_counts: 4분기 점포 수 목록. 분기 매출은 점포당 sales_amount x 점포 수."""
    s = pd.DataFrame([[q, code, svc, sales_amount * n] for q, n in zip(QUARTERS, store_counts)], columns=SALES_COLS)
    t = pd.DataFrame([[q, code, svc, n] for q, n in zip(QUARTERS, store_counts)], columns=STORE_COLS)
    return s, t


def test_sales_min_three_stores_each_quarter():
    dongs = {"11110515": "청운효자동"}
    s, t = _sales_fixture([5, 5, 5, 3])
    out, failed = build_sales(s, t, dongs)
    r = out[out.industry == "한식"].iloc[0]
    assert failed == [] and r.min_stores == 3 and r.period == PERIOD
    assert abs(r.monthly_sales_per_store - 1_000_000) < 1e-6  # 분기 합 / 점포 / 3개월
    s, t = _sales_fixture([5, 5, 5, 2])
    r = build_sales(s, t, dongs)[0].query("industry == '한식'").iloc[0]
    assert r.min_stores == 2 and pd.isna(r.monthly_sales_per_store)


def test_sales_monthly_floor_one_million():
    dongs = {"11110515": "청운효자동"}
    # 분기 합 / 점포 / 3개월: 2,970,000 -> 월 99만 원(null), 3,000,000 -> 월 100만 원(유지)
    r = build_sales(*_sales_fixture([5] * 4, 2_970_000), dongs)[0].query("industry == '한식'").iloc[0]
    assert r.min_stores == 5 and pd.isna(r.monthly_sales_per_store)
    r = build_sales(*_sales_fixture([5] * 4, 3_000_000), dongs)[0].query("industry == '한식'").iloc[0]
    assert abs(r.monthly_sales_per_store - MIN_MONTHLY_SALES) < 1e-6
    r = build_sales(*_sales_fixture([2] * 4, 9_000_000), dongs)[0].query("industry == '한식'").iloc[0]
    assert pd.isna(r.monthly_sales_per_store)  # min_stores < 3 규칙 유지


def test_sales_missing_quarter_is_null():
    s, t = _sales_fixture([5, 5, 5, 5])
    s = s.iloc[:3]
    r = build_sales(s, t, {"11110515": "x"})[0].query("industry == '한식'").iloc[0]
    assert pd.isna(r.monthly_sales_per_store)


def test_sales_hof_chicken_pooled_and_each_component_checked():
    dongs = {"11110515": "x"}
    s1, t1 = _sales_fixture([10] * 4, 4_000_000, "호프-간이주점")
    s2, t2 = _sales_fixture([4] * 4, 5_000_000, "치킨전문점")
    r = build_sales(pd.concat([s1, s2]), pd.concat([t1, t2]), dongs)[0].query("industry == '호프·치킨'").iloc[0]
    # Σ매출 / Σ점포 / 3개월. 점포당 단순 평균이 아니라 점포 수 가중
    assert abs(r.monthly_sales_per_store - (4e6 * 10 + 5e6 * 4) / 14 / 3) < 1e-6
    assert r.min_stores == 4
    # 구성 칸 하나가 3곳 미만이면 합쳐도 null
    s2, t2 = _sales_fixture([2] * 4, 5_000_000, "치킨전문점")
    r = build_sales(pd.concat([s1, s2]), pd.concat([t1, t2]), dongs)[0].query("industry == '호프·치킨'").iloc[0]
    assert r.min_stores == 2 and pd.isna(r.monthly_sales_per_store)


def test_sales_old_code_mapping_and_failure():
    s, t = _sales_fixture([5] * 4, code=11740520)
    out, failed = build_sales(s, t, {"11740525": "상일제1동", "11740526": "상일제2동", "11999999": "없는동"})
    assert failed == ["11999999"]
    ok = out[(out.industry == "한식") & out.dong_code.isin(["11740525", "11740526"])]
    assert len(ok) == 2 and ok.monthly_sales_per_store.notna().all()
    assert out[out.dong_code == "11999999"].monthly_sales_per_store.isna().all()
    assert len(out) == 3 * 7 and set(out.columns) == {"dong_code", "dong_name", "industry", "monthly_sales_per_store",
                                                      "min_stores", "period", "built_at"}


def _frame(n, area=30.0):
    return pd.DataFrame({
        "사업장명": [f"가게{i}" for i in range(n)], "업종": ["한식"] * n, "industry": ["한식"] * n,
        "open": pd.Timestamp("2022-01-01") + pd.to_timedelta(np.arange(n), "D"),
        "close": pd.Timestamp("2023-01-01"), "closed": True,
        "지번주소": ["서울특별시 강남구 역삼동 1-1"] * n,
        "도로명주소": ["서울특별시 강남구 테헤란로 1, 2층 201호 (역삼동)"] * n,
        "area": area, "gu": "강남구", "days": 365})


def test_spots_has_no_name_or_raw_address_columns():
    sp = make_spots(add_keys(_frame(3)))
    assert list(sp.columns) == ["road_key", "jibun_key", "floors", "area", "industry", "open_date", "close_date", "is_open"]
    assert not any("사업장" in c or "주소" in c for c in sp.columns)
    assert sp.loc[0, "road_key"] == "강남구|테헤란로|1-0" and sp.loc[0, "jibun_key"] == "강남구|역삼동|1-1"
    assert sp.loc[0, "floors"] == [2] and not sp.loc[0, "is_open"]


def test_key_parsing():
    assert road_key("서울특별시 노원구 상계로 12, 1층 (상계동)") == "노원구|상계로|12-0"
    assert road_key("서울특별시 구로구 고척로40길 13-3, 1층 101호 (고척동)") == "구로구|고척로40길|13-3"
    assert road_key(np.nan) is None
    assert jibun_key("서울특별시 종로구 종로2가 8-4 ") == "종로구|종로2가|8-4"
    assert parse_floors("서울특별시 종로구 삼일대로15길 16 (관철동,1,2층)") == [1, 2]
    assert parse_floors("서울특별시 종로구 종로 51, 지하2층 B211-1호") == [-2]
    assert parse_floors("서울특별시 중구 x로 3, B1층") == [-1] and parse_floors("서울특별시 중구 x로 3") == []


def test_km_censoring_and_cell_stats():
    # 10곳: 4곳이 7개월째 폐업, 나머지 6곳은 60개월 영업 중(중도절단)
    m = np.array([7.0] * 4 + [60.0] * 6)
    c = np.array([True] * 4 + [False] * 6)
    t, s = km_curve(m, c)
    assert abs(surv_at(t, s, 12) - 0.6) < 1e-9
    st = cell_stats(m, c, (m * 30.44).astype(int))
    assert abs(st["rate_2y"] - 0.4) < 1e-9 and st["at_risk_36"] == 6
    assert abs(st["timing"][1] - 0.4) < 1e-9 and abs(sum(st["timing"]) - 0.4) < 1e-9  # [6,12)에 몰림


def test_cohort_table_70_cells_and_small_cell_grade():
    rows = []
    rng = np.random.default_rng(0)
    for i in range(400):
        rows.append({"industry": "한식", "gu": "강남구", "log_area": np.log1p(33.0), "floor": 1.0,
                     "franchise": i % 2, "days": int(rng.integers(40, 2000)), "closed": bool(i % 3 == 0),
                     "open": pd.Timestamp("2018-01-01"), "area": 33.0, "floor_min": 1.0})
    for i in range(10):  # 지하 20~33 칸: 10곳 뿐
        rows.append({"industry": "카페", "gu": "마포구", "log_area": np.log1p(25.0), "floor": -1.0,
                     "franchise": 0, "days": 300 + 50 * i, "closed": bool(i % 2), "open": pd.Timestamp("2019-01-01"),
                     "area": 25.0, "floor_min": -1.0})
    d = pd.DataFrame(rows)
    d["y"] = (d["closed"] & (d["days"] <= 730)).astype(int)
    model = make_pipeline_model(CAT_SVC).fit(d[FEATURES], d["y"])
    m = cohort_members(d)
    # 33.0㎡ 한식 지상은 "33~50" 칸에 들어간다
    assert (m[m.industry == "한식"].area_bin == "33~50").all()
    t = build_cohort_table(m, model, FEATURES, {"low_max": 0.2, "mid_max": 0.3})
    assert len(t) == 70 and set(t.industry) == set(INDUSTRIES)
    big = t[(t.industry == "한식") & (t.area_bin == "33~50") & ~t.underground].iloc[0]
    assert big.n == 400 and big.cell_grade in ("low", "mid", "high")
    assert len(big.xbar_z) == len(model[0].get_feature_names_out()) and len(big.timing) == 6
    small = t[(t.industry == "카페") & (t.area_bin == "20~33") & t.underground].iloc[0]
    assert small.n == 10 and small.cell_grade is None
    assert t[(t.industry == "일식")].n.eq(0).all()


def test_feature_groups_cover_all_columns():
    names = ["c__industry_한식", "c__industry_카페", "c__gu_강남구", "c__gu_?", "n__log_area", "n__floor", "n__franchise"]
    g = feature_groups(names)
    assert g == {"industry": [0, 1], "gu": [2, 3], "area": [4], "floor": [5], "franchise": [6]}


def test_judge_room_rules():
    g = pd.DataFrame({"open": pd.to_datetime(["2015-01-01", "2017-06-01"]),
                      "close": pd.to_datetime(["2017-01-01", "2019-01-01"]), "area": [30.0, 33.0]})
    assert judge_room(31.0, "2020-01-01", g)["level"] == "spot"
    assert judge_room(60.0, "2020-01-01", g)["level"] == "floor"        # 면적 불일치
    g2 = g.assign(open=pd.to_datetime(["2015-01-01", "2016-06-01"]))      # 영업 기간 겹침
    assert judge_room(31.0, "2020-01-01", g2)["level"] == "floor"
    assert judge_room(31.0, "2014-01-01", g)["level"] == "none"
