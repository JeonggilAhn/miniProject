"""Operator-change fields (기획서 3.2 판정 5)."""
from dataclasses import replace

import pandas as pd
import pytest

from core import history, render_report
from core.history import judge
from core.pipeline import OPERATOR_NONE, OPERATOR_NOTE
from core.questions import build_questions
from core.types import Location, SiteQuery, SiteResult, SpotHistory

from .conftest import D, spots_df

RK, JK = "노원구|상계로|12-0", "노원구|상계동|100-1"
CLOSED = ([1], 30.0, "일식", D(2017, 3, 1), D(2017, 9, 1))
OPEN = ([1], 30.0, "카페", D(2020, 5, 1), None)


def df(rows, op):
    d = spots_df(rows)
    for c, dt in (("op_info", object), ("op_changes", "Int64"), ("op_changes_sure", "Int64"),
                  ("op_tenure_bin", object)):
        d[c] = pd.Series([None] * len(d), dtype=dt)
    for i, (info, n, sure, tb) in op.items():
        d.loc[i, ["op_info", "op_tenure_bin"]] = [info, tb]
        d["op_changes"] = d["op_changes"].astype("Int64")
        d.loc[i, "op_changes"] = n
        d.loc[i, "op_changes_sure"] = sure
    return d


def jd(d, floor=1, area=30.0):
    return judge(d, RK, JK, floor, area, 40.0)


def test_spot_open_fills_fields():
    h = jd(df([CLOSED, OPEN], {1: ("matched", 4, 2, "1to3y")}))
    assert (h.level, h.operator_info) == ("spot", "matched")
    assert (h.n_operator_changes, h.n_operator_changes_sure, h.operator_tenure_bin) == (4, 2, "1to3y")
    assert type(h.n_operator_changes) is int and type(h.n_operator_changes_sure) is int


def test_one_change_no_tenure_even_if_stored():
    h = jd(df([CLOSED, OPEN], {1: ("matched", 1, 1, "lt1y")}))
    assert h.n_operator_changes == 1 and h.operator_tenure_bin is None


def test_three_changes_tenure():
    h = jd(df([CLOSED, OPEN], {1: ("matched", 3, 0, "ge3y")}))
    assert h.operator_tenure_bin == "ge3y" and h.n_operator_changes_sure == 0


def test_bad_tenure_value_dropped():
    h = jd(df([CLOSED, OPEN], {1: ("matched", 3, 0, "weird")}))
    assert h.operator_tenure_bin is None


def test_na_to_none():
    h = jd(df([CLOSED, OPEN], {1: ("matched", pd.NA, pd.NA, None)}))
    assert h.operator_info == "none" and h.n_operator_changes is None
    h = jd(df([CLOSED, OPEN], {1: ("matched", 2, pd.NA, None)}))
    assert h.n_operator_changes == 2 and h.n_operator_changes_sure is None


def test_ambiguous_and_none():
    h = jd(df([CLOSED, OPEN], {1: ("ambiguous", pd.NA, pd.NA, None)}))
    assert h.operator_info == "ambiguous" and h.n_operator_changes is None
    assert jd(df([CLOSED, OPEN], {})).operator_info == "none"


def test_no_open_business_none():
    h = jd(df([CLOSED], {}))
    assert h.operator_info == "none" and h.n_operator_changes is None


def test_two_open_licenses_not_filled():
    h = jd(df([CLOSED, OPEN, OPEN], {1: ("matched", 4, 2, "1to3y"), 2: ("matched", 2, 1, None)}))
    assert h.operator_info == "none" and h.n_operator_changes is None


def test_floor_and_building_none():
    d = df([([1], 30.0, "한식", D(2016, 1, 1), D(2019, 1, 1)), ([1], 31.0, "분식", D(2018, 6, 1), D(2020, 6, 1)),
            ([1], 30.0, "카페", D(2021, 1, 1), None)], {2: ("matched", 4, 2, "1to3y")})
    h = jd(d)  # 12/22: floor now carries the single open license's operator fields
    assert h.level == "floor" and h.operator_scope == "floor" and h.n_operator_changes == 4
    h = jd(df([CLOSED, OPEN], {1: ("matched", 4, 2, "1to3y")}), floor=3)
    assert h.level == "building" and h.operator_info == "none" and h.n_operator_changes is None
    assert h.operator_scope is None and h.open_industry is None and h.floor_areas is None


def test_old_artifact_without_columns():
    h = jd(spots_df([CLOSED, OPEN]))
    assert h.operator_info == "none" and h.n_operator_changes is None


def test_switch_off(monkeypatch):
    monkeypatch.setattr(history, "SHOW_OPERATOR_CHANGES", False)
    h = jd(df([CLOSED, OPEN], {1: ("matched", 4, 2, "1to3y")}))
    assert h.operator_info == "hidden"
    assert h.n_operator_changes is None and h.n_operator_changes_sure is None and h.operator_tenure_bin is None
    assert OPERATOR_NONE in _text(h)


# ---- report / questions -----------------------------------------------------

def _text(h):
    q = SiteQuery("x", 1, 30.0, "카페", False, "member")
    loc = Location(RK, JK, "노원구", "11350600", "상계1동")
    r = SiteResult(q, loc, None, None, h, (), None, (), "member")
    rep = render_report(r)
    return "\n".join(l for s in rep.sections for l in s.lines)


def H(**kw):
    base = dict(level="spot", n_closed=2, mean_months=10.0, baseline_months=40.0, since_year=2017,
                has_open_business=True, entries=(), operator_info="matched", n_operator_changes=4,
                n_operator_changes_sure=2, operator_tenure_bin="1to3y")
    base.update(kw)
    return SpotHistory(**base)


def test_report_sentence_and_note():
    t = _text(H())
    assert "이 호실에서 업소 2곳이 문을 닫았고, 지금 영업 신고로 운영자가 4번(확실 2번) 바뀌었습니다." in t
    assert "1~3년" in t and OPERATOR_NOTE in t


def test_report_zero_parts_omitted():
    t = _text(H(n_closed=0, n_operator_changes=2, n_operator_changes_sure=0, operator_tenure_bin=None))
    assert "지금 영업 신고로 운영자가 2번(모두 추정) 바뀌었습니다." in t and "(확실" not in t and "업소 0곳" not in t
    assert OPERATOR_NOTE in t
    t = _text(H(n_operator_changes=0, n_operator_changes_sure=0, operator_tenure_bin=None))
    assert "바뀐 기록은 없습니다" in t and OPERATOR_NOTE not in t


def test_report_none_line_and_non_spot():
    assert OPERATOR_NONE in _text(H(operator_info="none", n_operator_changes=None))
    t = _text(H(level="floor", operator_info="none", n_operator_changes=None))
    assert "운영자" not in t


def test_report_no_dates_names_permits():
    t = _text(H())
    import re
    assert not re.search(r"\d{4}-\d{2}|\d{4}년\s*\d|인허가번호|상호", t.replace("2017년 이후", ""))


def test_question1_template():
    q = build_questions(H(n_closed=2), "한식")[0]
    assert q.rule == 1 and q.text.startswith(
        "이 호실에서 업소 2곳이 문을 닫았고, 지금 영업 신고로 운영자가 4번 바뀌었습니다. 바뀐 이유")
    q = build_questions(H(n_closed=0, n_operator_changes=2, has_open_business=False), "한식")[0]
    assert q.rule == 1 and "문을 닫았" not in q.text and "운영자가 2번 바뀌었습니다." in q.text
    q = build_questions(H(n_closed=2, n_operator_changes=None, has_open_business=False, operator_info="none"), "한식")[0]
    assert q.text.startswith("이 호실에서 업소 2곳이 문을 닫았습니다. 바뀐 이유")
    assert not [x for x in build_questions(H(n_closed=1, n_operator_changes=0, has_open_business=False,
                                             mean_months=None), "한식") if x.rule == 1]


def test_open_industry_only_for_single_open_spot():
    import pandas as pd
    from datetime import date
    from core import history
    rows = pd.DataFrame([
        {"road_key": "노원구|상계로|12-0", "jibun_key": "노원구|상계동|100-1", "floors": [1], "area": 30.0,
         "industry": "일식", "open_date": date(2017, 3, 1), "close_date": date(2018, 3, 1), "is_open": False},
        {"road_key": "노원구|상계로|12-0", "jibun_key": "노원구|상계동|100-1", "floors": [1], "area": 30.0,
         "industry": "카페", "open_date": date(2019, 3, 1), "close_date": None, "is_open": True},
    ])
    h = history.judge(rows, "노원구|상계로|12-0", "노원구|상계동|100-1", 1, 30.0, 36.0)
    assert h.level == "spot" and h.open_industry == "카페"


# ---- 12/22 floor judgement supplement ---------------------------------------

def test_floor_when_area_mismatch_not_building():
    # spot-miss case: floor 1 candidates exist but none near 30 sqm -> floor, not building
    d = df([([1], 58.18, "중국식", D(2015, 1, 1), None), ([1], 40.0, "한식", D(2000, 1, 1), D(2010, 1, 1)),
            ([2], 30.0, "한식", D(1988, 6, 1), D(2023, 4, 1))],
           {0: ("matched", 3, 2, "1to3y")})
    h = jd(d, area=30.0)
    assert h.level == "floor" and h.n_closed == 1
    assert h.floor_areas == (40.0, 58.2)
    assert h.operator_scope == "floor" and h.operator_info == "matched"
    assert (h.n_operator_changes, h.n_operator_changes_sure, h.operator_tenure_bin) == (3, 2, "1to3y")
    assert h.open_industry == "중국식"


def test_floor_open_unlinked_and_floor_areas_limits():
    # 한강대로 case: single open license, no MFDS link
    d = df([([1], 72.3, "한식", D(2018, 1, 1), None)], {0: ("none", pd.NA, pd.NA, None)})
    h = jd(d, area=30.0)
    assert h.level == "floor" and h.operator_info == "unlinked" and h.operator_scope == "floor"
    assert h.open_industry == "한식" and h.n_operator_changes is None and h.floor_areas == (72.3,)
    rows = [([1], 100.0 + i, "한식", D(2000 + i, 1, 1), D(2001 + i, 1, 1)) for i in range(7)]
    rows.append(([1], None, "한식", D(2010, 1, 1), D(2011, 1, 1)))
    rows.append(([1], 100.04, "한식", D(2012, 1, 1), D(2013, 1, 1)))
    h = jd(df(rows, {}), area=30.0)
    assert h.floor_areas == (100.0, 101.0, 102.0, 103.0, 104.0)


def test_spot_unlinked_and_scope():
    h = jd(df([CLOSED, OPEN], {1: ("none", pd.NA, pd.NA, None)}))
    assert h.level == "spot" and h.operator_info == "unlinked" and h.operator_scope == "spot"
    assert h.open_industry == "카페" and h.floor_areas is None
    h = jd(df([CLOSED, OPEN], {1: ("matched", 2, 1, None)}))
    assert h.operator_scope == "spot"


def test_floor_two_open_not_filled():
    d = df([([1], 58.0, "중국식", D(2015, 1, 1), None), ([1], 40.0, "한식", D(2018, 1, 1), None)],
           {0: ("matched", 3, 2, None), 1: ("matched", 1, 1, None)})
    h = jd(d, area=30.0)
    assert h.level == "floor" and h.has_open_business
    assert h.operator_info == "none" and h.operator_scope is None and h.open_industry is None
    assert h.floor_areas == (40.0, 58.0)


def test_floor_switch_off(monkeypatch):
    monkeypatch.setattr(history, "SHOW_OPERATOR_CHANGES", False)
    h = jd(df([([1], 58.0, "중국식", D(2015, 1, 1), None)], {0: ("matched", 3, 2, None)}), area=30.0)
    assert h.operator_info == "hidden" and h.n_operator_changes is None


def test_report_floor_sentences():
    t = _text(H(level="floor", n_closed=3, operator_scope="floor", floor_areas=(58.2,)))
    assert "같은 층 이력: 폐업 기록 3곳" in t and "호실을 확정하지 못했습니다." in t
    assert "같은 층 영업 중 업소는 지금 영업 신고로 운영자가 4번(확실 2번) 바뀌었습니다." in t
    assert OPERATOR_NOTE in t
    assert ("같은 층 기록 면적: 58.2㎡. 면적이 다르면 같은 호실로 보지 않습니다. "
            "계약서 면적을 확인하세요.") in t
    # an area within +-15% of the user's 30 sqm -> no area line
    assert "같은 층 기록 면적" not in _text(H(level="floor", operator_scope="floor", floor_areas=(58.2, 31.0)))
    t = _text(H(level="floor", operator_info="unlinked", n_operator_changes=None, operator_scope="floor",
                floor_areas=None))
    assert "운영자 교체 정보 없음(식약처 변경 기록 없음)" in t
    t = _text(H(level="spot", operator_info="unlinked", n_operator_changes=None, operator_scope="spot"))
    assert "운영자 교체 정보 없음(식약처 변경 기록 없음)" in t
    t = _text(H(level="building", operator_scope=None, operator_info="none", n_operator_changes=None))
    assert "운영자" not in t and "같은 층 기록 면적" not in t


def test_floor_question1_not_asked():
    qs = build_questions(H(level="floor", n_closed=3, operator_scope="floor"), "한식")
    assert not [q for q in qs if q.rule == 1] and [q for q in qs if q.rule == 5]


def test_building_sole_open_license_fills_fields():
    # sole-license case: the building's only record is one open license without floor info
    h = jd(df([([], 81.2, "일식", D(1997, 9, 23), None)], {0: ("matched", 5, 4, "ge3y")}))
    assert h.level == "building" and h.operator_scope == "building"
    assert h.n_operator_changes == 5 and h.n_operator_changes_sure == 4 and h.open_industry == "일식"
    t = _text(H(level="building", n_closed=0, operator_scope="building", n_operator_changes=5,
                n_operator_changes_sure=4))
    assert "유일한 음식점 영업 신고(층 기록 없음)는 지금 신고로 운영자가 5번(확실 4번)" in t


def test_building_with_other_records_not_filled():
    h = jd(df([([], 81.2, "일식", D(1997, 9, 23), None), ([], 40.0, "한식", D(2016, 1, 1), D(2018, 1, 1))],
              {0: ("matched", 5, 4, "ge3y")}))
    assert h.level == "building" and h.operator_scope is None and h.n_operator_changes is None
