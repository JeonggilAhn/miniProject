import pytest

from core.history import judge
from core.questions import build_questions
from core.types import SpotHistory

from .conftest import D, spots_df

RK, JK = "노원구|상계로|12-0", "노원구|상계동|100-1"
BASE = 40.0


def j(rows, area=30.0, floor=1, rk=RK, jk=JK):
    return judge(spots_df(rows), rk, jk, floor, area, BASE)


def test_spot_three_closed_plus_open():
    h = j([([1], 30.0, "일식", D(2017, 3, 1), D(2017, 9, 1)),
           ([1], 31.0, "호프·치킨", D(2018, 1, 1), D(2018, 11, 1)),
           ([1], 29.0, "호프·치킨", D(2019, 2, 1), D(2019, 11, 15)),
           ([1], 30.0, "카페", D(2020, 5, 1), None)])
    assert h.level == "spot" and h.n_closed == 3 and h.has_open_business and h.since_year == 2017
    # hand: 184/30.44=6.04, 304/30.44=9.99, 287/30.44=9.43 -> mean 8.5
    assert [e.months for e in h.entries] == [6.0, 10.0, 9.4]
    assert h.mean_months == 8.5
    assert [e.label for e in h.entries] == ["업소 A", "업소 B", "업소 C"]
    assert all(e.industry != "카페" for e in h.entries)  # open one is not listed


def test_area_tolerance_boundaries():
    # 15% of 30 -> 25.5..34.5
    rows = [([1], 34.5, "한식", D(2016, 1, 1), D(2017, 1, 1)), ([1], 34.6, "한식", D(2018, 1, 1), D(2019, 1, 1)),
            ([1], 25.5, "한식", D(2020, 1, 1), D(2021, 1, 1))]
    h = j(rows)
    assert h.level == "spot" and h.n_closed == 2
    # IEEE 754: 100 * 1.15 == 114.99999999999999, 50 * 1.15 == 57.49999999999999
    assert j([([1], 115.0, "한식", D(2020, 1, 1), D(2021, 1, 1))], area=100.0).level == "spot"
    assert j([([1], 57.5, "한식", D(2020, 1, 1), D(2021, 1, 1))], area=50.0).level == "spot"


def test_overlap_lowers_to_floor():
    h = j([([1], 30.0, "한식", D(2016, 1, 1), D(2019, 1, 1)), ([1], 31.0, "분식", D(2018, 6, 1), D(2020, 6, 1))])
    assert h.level == "floor" and h.n_closed == 2


def test_touching_periods_not_overlap():
    h = j([([1], 30.0, "한식", D(2016, 1, 1), D(2018, 1, 1)), ([1], 31.0, "분식", D(2018, 1, 1), D(2020, 6, 1))])
    assert h.level == "spot"


def test_missing_area_floor_level():
    h = j([([1], None, "카페", D(2021, 1, 1), D(2022, 3, 1))])
    assert h.level == "floor" and h.n_closed == 1


def test_multifloor_matches_and_other_floor_is_building():
    rows = [([1, 2], 30.0, "한식", D(2016, 1, 1), D(2017, 1, 1))]
    assert j(rows, floor=2).level == "spot"
    assert j(rows, floor=3).level == "building"


def test_open_only():
    h = j([([1], 30.0, "카페", D(2020, 1, 1), None)])
    assert h.level == "spot" and h.n_closed == 0 and h.has_open_business and h.entries == ()


def test_jibun_fallback_and_none():
    rows = [([1], 30.0, "한식", D(2016, 1, 1), D(2017, 1, 1))]
    assert j(rows, rk="노원구|없는로|1-0").level == "spot"
    assert j(rows, rk="x|y|1-0", jk="z|1-0").level == "none"
    assert j(rows, rk="", jk="").level == "none"


def test_mean_uses_2015_2024_only():
    h = j([([1], 30.0, "한식", D(2010, 1, 1), D(2012, 1, 1)), ([1], 30.0, "한식", D(2016, 1, 1), D(2017, 1, 1))])
    assert h.n_closed == 2 and h.mean_months == round(366 / 30.44, 1)


def H(level="spot", n=0, mean=None, openb=False, entries=(), base=40.0):
    return SpotHistory(level, n, mean, base, None, openb, tuple(entries))


def E(ind):
    from core.types import HistoryEntry
    return HistoryEntry("업소 A", ind, "2017-01", "2017-02", 1.0)


def rules(h, ind="카페"):
    return [q.rule for q in build_questions(h, ind)]


def test_rule1():
    assert rules(H(n=2)) == [1]
    assert rules(H(n=1)) == [8]


def test_rule2():
    assert rules(H(n=1, mean=10.0)) == [2]
    assert rules(H(n=1, mean=40.0)) == [8]
    t = build_questions(H(n=1, mean=10.0), "카페")[0].text
    assert "(10.0개월)" in t and "(40.0개월)" in t


def test_rule3():
    assert rules(H(n=1, entries=[E("카페")])) == [3]
    assert rules(H(n=1, entries=[E("한식")])) == [8]


def test_rule4():
    assert rules(H(openb=True)) == [4]


def test_rule5_6():
    assert rules(H(level="floor", n=2)) == [7, 5]
    assert rules(H(level="floor", n=1)) == [8, 5]
    assert rules(H(level="building", n=3)) == [7, 5]
    assert rules(H(level="building", n=0)) == [5]
    assert rules(H(level="none")) == [6]


def test_max_four_in_order():
    qs = build_questions(H(n=3, mean=5.0, openb=True, entries=[E("카페")]), "카페")
    assert [q.rule for q in qs] == [1, 2, 3, 4]


def test_default_question():
    for level, unit in (("spot", "이 호실"), ("floor", "같은 층"), ("building", "같은 건물")):
        qs = [q for q in build_questions(H(level=level, n=1), "카페") if q.rule == 8]
        assert len(qs) == 1
        assert qs[0].text.startswith(f"{unit}에서 업소 1곳이 문을 닫았습니다.")
        assert "임대인·중개사에게 확인하세요." in qs[0].text


def test_default_question_not_added():
    assert 8 not in rules(H(n=2))
    assert 8 not in rules(H(n=1, mean=10.0))
    assert 8 not in rules(H(n=1, openb=True))
    assert 8 not in rules(H(level="floor", n=2))
    for level in ("spot", "floor", "building", "none"):
        assert 8 not in rules(H(level=level, n=0))
    assert rules(H(level="none", n=1)) == [6]


def test_open_overlapping_closed_lowers_to_floor():
    h = j([([1], 30.0, "한식", D(2016, 1, 1), D(2019, 1, 1)), ([1], 31.0, "분식", D(2018, 6, 1), None)])
    assert h.level == "floor"


def test_two_open_lower_to_floor_and_list():
    h = j([([1], 30.0, "한식", D(2016, 1, 1), None), ([1], 31.0, "분식", D(2018, 6, 1), None)])
    assert h.level == "floor" and h.n_open == 2 and len(h.open_businesses) == 2


def test_latest_close_is_previous_business():
    # A 2016~2022 (opens first, closes last), B 2018~2019 -> A is the previous business
    h = j([([1], 30.0, "카페", D(2016, 1, 1), D(2022, 1, 1)), ([1], 30.0, "한식", D(2022, 2, 1), D(2022, 12, 1))])
    assert h.level == "spot"
    h2 = SpotHistory("spot", 2, 5.0, 40.0, 2016, False, (
        __import__("core.types", fromlist=["x"]).HistoryEntry("업소 A", "카페", "2016-01", "2022-01", 72.0),
        __import__("core.types", fromlist=["x"]).HistoryEntry("업소 B", "한식", "2018-01", "2019-01", 12.0)))
    assert any(q.rule == 3 for q in build_questions(h2, "카페"))
    assert not any(q.rule == 3 for q in build_questions(h2, "한식"))


def test_question7_scope_words():
    h = SpotHistory("floor", 2, 5.0, 40.0, 2016, False, ())
    q7 = [q for q in build_questions(h, "카페") if q.rule == 7]
    assert q7 and "임대 조건, 건물 문제 등" in q7[0].text


# ---- 3.10 no-floor closed records ----

def _nf_df():
    from .conftest import spots_df
    df = spots_df([([1], 30.0, "한식", D(2016, 1, 1), D(2017, 1, 1)),   # floor 1 closed (has floor)
                   ([], 20.0, "한식", D(1995, 1, 1), D(1998, 1, 1)),    # no floor, <2010
                   ([], 20.0, "분식", D(2012, 1, 1), D(2014, 1, 1)),    # no floor, >=2010
                   ([], 20.0, "카페", D(2020, 1, 1), None),             # open, no floor: not counted
                   ([], 20.0, "카페", D(2001, 1, 1), D(2003, 1, 1))])   # no road_key, jibun match
    df.loc[4, "road_key"] = ""
    df.loc[0:3, "jibun_key"] = "다른|동|1-0"
    df.loc[4, "jibun_key"] = JK
    return df


def test_no_floor_counts_building_and_jibun_fallback():
    h = judge(_nf_df(), RK, JK, 1, 30.0, BASE)
    assert h.level == "spot"
    assert h.no_floor_closed == 3 and h.no_floor_closed_before_2010 == 2


def test_no_floor_none_when_zero_and_when_level_none():
    h = j([([1], 30.0, "한식", D(2016, 1, 1), D(2017, 1, 1))])
    assert h.no_floor_closed is None and h.no_floor_closed_before_2010 is None
    h = j([([], 20.0, "한식", D(2012, 1, 1), D(2014, 1, 1))])
    assert h.no_floor_closed == 1 and h.no_floor_closed_before_2010 is None  # before_2010 0 -> None
    h = j([([], 20.0, "한식", D(1990, 1, 1), D(2014, 1, 1))], rk="x|y|1-0", jk="z|1-0")
    assert h.level == "none" and h.no_floor_closed is None
