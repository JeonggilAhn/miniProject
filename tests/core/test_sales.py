

def test_lookup_area_prefers_trdar_and_falls_back_to_dong():
    import pandas as pd
    from core import sales as S
    p = "2025Q3~2026Q2"
    dong = pd.DataFrame([{"dong_code": "11110650", "dong_name": "가회동", "industry": "일식",
                          "monthly_sales_per_store": 30_000_000.0, "min_stores": 10, "period": p}])
    tmap = pd.DataFrame([{"road_key": "a", "trdar_cd": "1", "trdar_name": "북촌", "trdar_type": "발달상권"},
                         {"road_key": "b", "trdar_cd": "2", "trdar_name": "작은곳", "trdar_type": "골목상권"}])
    tsales = pd.DataFrame([{"trdar_cd": "1", "trdar_name": "북촌", "industry": "일식",
                            "monthly_sales_per_store": 25_000_000.0, "min_stores": 12, "period": p},
                           {"trdar_cd": "2", "trdar_name": "작은곳", "industry": "일식",
                            "monthly_sales_per_store": None, "min_stores": 1, "period": p}])
    s = S.lookup_area(dong, tsales, tmap, "a", "11110650", "가회동", "일식")
    assert (s.unit, s.area_name, s.n_stores, s.dong_monthly) == ("trdar", "북촌", 12, 30_000_000.0)
    assert s.monthly_sales_per_store == 25_000_000.0 and s.seoul_rank == 1
    for key in ("b", "zzz", None):  # 3곳 미만 / 상권 밖 / 키 없음 -> 동 값
        d = S.lookup_area(dong, tsales, tmap, key, "11110650", "가회동", "일식")
        assert d.unit == "dong" and d.monthly_sales_per_store == 30_000_000.0
    assert S.lookup_area(dong, None, None, "a", "11110650", "가회동", "일식").unit == "dong"


def test_trdar_sales_lines_have_seoul_note():
    from core.pipeline import SALES_SEOUL_NOTE
    assert "카드 매출이 잡힌 가게 수" in SALES_SEOUL_NOTE and "2배 넘게" in SALES_SEOUL_NOTE


def test_trdar_needs_five_stores():
    import pandas as pd
    from core import sales as S
    p = "2025Q3~2026Q2"
    dong = pd.DataFrame([{"dong_code": "1", "dong_name": "가동", "industry": "일식",
                          "monthly_sales_per_store": 3e7, "min_stores": 10, "period": p}])
    tmap = pd.DataFrame([{"road_key": "a", "trdar_cd": "1", "trdar_name": "예시", "trdar_type": "발달상권"}])
    for n, unit in ((4, "dong"), (5, "trdar")):
        ts = pd.DataFrame([{"trdar_cd": "1", "trdar_name": "예시", "industry": "일식",
                            "monthly_sales_per_store": 2e7, "min_stores": n, "period": p}])
        assert S.lookup_area(dong, ts, tmap, "a", "1", "가동", "일식").unit == unit


def test_trdar_peers_exclude_under_five_stores():
    import pandas as pd
    from core import sales as S
    p = "2025Q3~2026Q2"
    dong = pd.DataFrame([{"dong_code": "1", "dong_name": "가동", "industry": "일식",
                          "monthly_sales_per_store": 3e7, "min_stores": 10, "period": p}])
    tmap = pd.DataFrame([{"road_key": "a", "trdar_cd": "1", "trdar_name": "예시", "trdar_type": "발달상권"}])
    ts = pd.DataFrame([
        {"trdar_cd": "1", "trdar_name": "예시", "industry": "일식",
         "monthly_sales_per_store": 2e7, "min_stores": 5, "period": p},
        {"trdar_cd": "2", "trdar_name": "비공개", "industry": "일식",
         "monthly_sales_per_store": 9e7, "min_stores": 4, "period": p},
    ])
    s = S.lookup_area(dong, ts, tmap, "a", "1", "가동", "일식")
    assert s.seoul_n == 1 and s.seoul_rank == 1 and s.seoul_median == 2e7
