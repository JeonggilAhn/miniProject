import pandas as pd
import pytest

from analysis.clean import CUTOFF, add_franchise, clean, label_2y, parse_floor


def row(name, open_, close=None, addr="서울특별시 강남구 역삼동 1-1", road="서울특별시 강남구 테헤란로 1, 2층 201호", kind="한식", area=30):
    return {"사업장명": name, "업태구분명": kind, "open": pd.Timestamp(open_),
            "close": pd.Timestamp(close) if close else pd.NaT, "closed": close is not None,
            "지번주소": addr, "도로명주소": road, "소재지면적": area}


def test_short_lived_removed():
    df = pd.DataFrame([row("a", "2022-01-01", "2022-01-20"), row("b", "2022-01-01", "2022-03-01")])
    d = clean(df)
    assert list(d["사업장명"]) == ["b"]


def test_open_shop_censored_at_cutoff():
    d = clean(pd.DataFrame([row("a", "2026-06-16")]))
    assert d.loc[0, "end"] == CUTOFF and d.loc[0, "days"] == 183


def test_large_facility_removed():
    rows = [row(f"x{i}", "2022-01-01", "2023-01-01", addr="서울특별시 강남구 대치동 1") for i in range(50)]
    rows += [row(f"y{i}", "2022-01-01", "2023-01-01", addr="서울특별시 강남구 대치동 2") for i in range(49)]
    d = clean(pd.DataFrame(rows))
    assert len(d) == 49 and (d["addr"] == "서울특별시 강남구 대치동 2").all()


def test_non_target_sector_and_missing_close_removed():
    df = pd.DataFrame([row("a", "2022-01-01", kind="뷔페식"), row("b", "2022-01-01", "2023-01-01")])
    df.loc[1, "close"] = pd.NaT  # 폐업인데 폐업일 없음
    assert len(clean(df)) == 0


def test_floor_parse():
    s = pd.Series(["서울 강남구 로 1, 2층 201호", "서울 강남구 로 2, 지하1층", "서울 강남구 로 3", "서울 강남구 로 4 지하 2층"])
    f = parse_floor(s)
    assert f.iloc[0] == 2 and f.iloc[1] == -1 and pd.isna(f.iloc[2]) and f.iloc[3] == -2


def test_gu_and_area_parse():
    d = clean(pd.DataFrame([row("a", "2022-01-01", "2023-01-01", area="abc")]))
    assert d.loc[0, "gu"] == "강남구" and pd.isna(d.loc[0, "area"])


def test_label_2y_boundary():
    df = pd.DataFrame([row("a", "2022-01-01", "2023-12-31"),   # 729일 -> 1
                       row("b", "2022-01-01", "2024-01-02"),   # 731일 -> 0
                       row("c", "2022-01-01")])                # 영업 중 -> 0
    d = clean(df)
    assert dict(zip(d["사업장명"], label_2y(d))) == {"a": 1, "b": 0, "c": 0}


def test_franchise_counts_only_prior_openings():
    uni = pd.DataFrame([row(f"맛나치킨 {i}호점", f"2020-0{i}-01") for i in range(1, 7)])  # 6곳
    target = pd.DataFrame([row("맛나치킨 신규", "2020-06-15"), row("맛나치킨 신규", "2020-06-01"),
                           row("단독식당", "2021-01-01")])
    f = add_franchise(target, uni)
    # 2020-06-15 이전 5곳(1~5월 + 6/01 포함 -> 6곳), 2020-06-01 이전은 1~5월 5곳 (6/01 자신은 제외)
    assert list(f) == [1, 1, 0]
    uni2 = uni.iloc[:5]
    assert add_franchise(target.iloc[[1]], uni2).iloc[0] == 1
    assert add_franchise(target.iloc[[1]], uni.iloc[:4]).iloc[0] == 0
