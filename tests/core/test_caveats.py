"""12/24 보안 검토: 시연 모드 영업 중 목록 숨김(H2), 고정 안내 문장(M2)."""
from core import cli
from core.pipeline import (HISTORY_CAVEAT, OPEN_COUNT_DEMO, OPERATOR_NOTE, QUESTIONS_CAVEAT, apply_tier,
                           render_report)
from core.types import Location, OpenBusiness, Question, SiteQuery, SiteResult, SpotHistory

RK, JK = "노원구|상계로|12-0", "노원구|상계동|100-1"


def _hist(**kw):
    base = dict(level="floor", n_closed=1, mean_months=10.0, baseline_months=40.0, since_year=2017,
                has_open_business=True, entries=(), operator_info="matched", n_operator_changes=2,
                n_operator_changes_sure=1, operator_tenure_bin=None, n_open=3,
                open_businesses=(OpenBusiness(33.0, "카페", 2), OpenBusiness(45.0, "한식", 0)),
                operator_scope="floor")
    base.update(kw)
    return SpotHistory(**base)


def _result(h, questions=(), tier="member"):
    q = SiteQuery("x", 1, 30.0, "카페", False, tier)
    loc = Location(RK, JK, "노원구", "11350600", "상계1동")
    return SiteResult(q, loc, None, None, h, questions, None, (), tier)


def _text(r, demo=False):
    return "\n".join(l for s in render_report(r, demo_mode=demo).sections for l in s.lines)


def test_demo_open_list_only_count():
    t = _text(_result(_hist()), demo=True)
    assert OPEN_COUNT_DEMO.format(n=3) in t
    assert "33㎡" not in t and "45㎡" not in t and "운영자 교체 2번" not in t


def test_normal_open_list_kept():
    t = _text(_result(_hist()))
    assert "33㎡ 카페: 운영자 교체 2번" in t and HISTORY_CAVEAT in t and OPERATOR_NOTE in t


def test_history_caveat_after_operator_lines_only():
    h = _hist(level="spot", open_businesses=None, n_open=None)
    t = _text(_result(h))
    assert HISTORY_CAVEAT in t
    g = _text(apply_tier(_result(h), "guest"))
    assert HISTORY_CAVEAT not in g  # guest: operator info hidden


def test_questions_caveat_member_and_guest():
    qs = (Question(1, "질문 하나"), Question(2, "질문 둘"))
    full = render_report(_result(_hist(), qs))
    sec = next(s for s in full.sections if s.key == "questions")
    assert sec.lines[-1] == QUESTIONS_CAVEAT and len(sec.lines) == 3
    g = render_report(apply_tier(_result(_hist(), qs), "guest"))
    sec = next(s for s in g.sections if s.key == "questions")
    assert sec.lines[-1] == QUESTIONS_CAVEAT and len(sec.lines) == 2


def test_cli_history_dict_demo_and_notice():
    h = _hist()
    d = cli._history_dict(h, demo=True)
    assert d["open_businesses"] is None and d["n_open"] == 3
    assert HISTORY_CAVEAT in d["notice"] and OPERATOR_NOTE in d["notice"]
    d = cli._history_dict(h)
    assert d["open_businesses"] and d["open_businesses"][0]["area"] == 33.0
    d = cli._history_dict(_hist(n_operator_changes=0))
    assert d["notice"] == HISTORY_CAVEAT
