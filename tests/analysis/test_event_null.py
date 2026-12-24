import datetime as dt

from analysis.spot_check import event_matches, proxy_events, shift_when, summarize_null


def rec(open_, close, is_open, years="", floors=(1,)):
    return {"open": open_, "close": close, "is_open": is_open, "industry": "한식", "floors": list(floors),
            "area": 30.0, "op_years": years}


BLD = [rec(dt.date(2016, 3, 1), dt.date(2018, 5, 10), False),
       rec(dt.date(2019, 1, 1), None, True, "2019,2021,2023", floors=(2,))]


def test_proxy_collects_all_floors_and_op_changes():
    p = proxy_events(BLD)
    assert (2016, 3) in p["open"] and (2018, 5) in p["close"]
    assert p["op"] == [2021, 2023]


def test_skip_own_record():
    p = proxy_events(BLD, skip=BLD[0])
    assert p["close"] == [] and p["op"] == [2021, 2023]


def test_closure_match_window_and_op_year():
    p = proxy_events(BLD)
    assert event_matches("폐업", "2018-11", p)       # +6개월
    assert not event_matches("폐업", "2018-12", p)   # +7개월
    assert event_matches("폐업", "2021-02", p)       # 교체 연도(2021)가 창에 걸림
    assert not event_matches("폐업", "2020-01", p)


def test_swap_match_by_year():
    p = proxy_events(BLD)
    assert event_matches("교체", "2016", p) and event_matches("교체", "2023", p)
    assert not event_matches("교체", "2017", p)


def test_shift_bounds():
    assert shift_when("교체", "2016", -2) is None        # 2015 이전
    assert shift_when("교체", "2025", 1) == "2026"
    assert shift_when("교체", "2026", 1) is None
    assert shift_when("폐업", "2025-08", 1) is None      # 2026-06 이후
    assert shift_when("폐업", "2025-05", 1) == "2026-05"


def test_summarize_null_counts():
    tr = [{"kind": "교체", "human": True, "true_full": True, "true_excl": False, "shifts": {1: (True, False)}},
          {"kind": "폐업", "human": False, "true_full": True, "true_excl": True, "shifts": {1: (False, False), -1: (True, True)}}]
    r = summarize_null(tr)
    a = r["by_kind"]["전체"]
    assert a["shift_pooled"]["full"]["n"] == 3 and a["shift_pooled"]["full"]["k"] == 2
    assert a["shift"]["2"]["full"]["n"] == 0 if "2" in a["shift"] else True
    assert r["by_kind"]["교체"]["true_excl_own"]["k"] == 0
