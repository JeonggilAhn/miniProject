import dataclasses
import re

from app import backend_adapter
from app.sheet import consult_sheet_html
from core.pipeline import QUESTIONS_CAVEAT
from core.types import Report, Section

RAW = {"address": "가상로 1", "floor": 1, "area": 30.0, "industry": "카페", "franchise": False}


def _o(tier="member", demo=False):
    return backend_adapter.analyze(RAW, tier=tier, demo_mode=demo)


def _html(tier="member", demo=False):
    o = _o(tier, demo)
    return consult_sheet_html(o.result, o.report, demo)


def test_escape_injected_sentence():
    o = _o()
    secs = tuple(Section(s.key, s.title, tuple(s.lines) + ("<script>alert(1)</script>",))
                 if s.key in ("history", "questions") else s for s in o.report.sections)
    h = consult_sheet_html(o.result, Report(secs, True), False)
    assert "<script>" not in h and "&lt;script&gt;" in h


def test_no_external_url_or_script():
    h = _html()
    assert not re.search(r"https?://|<script|<img|<link|src=|@import|url\(", h)
    assert "@page { size: A4; margin: 14mm }" in h


def test_caveat_not_numbered_and_count():
    o = _o()
    h = consult_sheet_html(o.result, o.report, False)
    n_q = len([x for s in o.report.sections if s.key == "questions" for x in s.lines if x != QUESTIONS_CAVEAT])
    assert h.count('class="box"') == n_q and n_q >= 1
    assert QUESTIONS_CAVEAT in h
    assert f"<b>{n_q + 1}.</b>" not in h
    assert h.count('class="line"') == 2 * n_q


def test_no_guest_line_in_sheet():
    assert "회원 보기에서 전체 질문" not in _html("guest")


def test_guest_gets_no_sheet_button():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    at.segmented_control(key="view_tier").set_value("비회원").run()
    at.text_input(key="addr_input").set_value("가상로 1")
    at.button(key="submit_btn").click().run()
    assert not at.exception
    assert at.session_state["outcome"].result.tier == "guest"
    assert not any("dl_sheet" in d.proto.id for d in at.get("download_button"))


def test_demo_hides_street_number_and_years():
    h = _html(demo=True)
    assert "1-0" not in h
    assert "가상로" in h
    assert not re.search(r"\d{4}~", h)


def test_no_date_other_than_generated():
    h = _html()
    assert len(re.findall(r"\d{4}-\d{2}-\d{2}", h)) == 1


def test_sheet_never_raises_without_sections():
    o = _o()
    r = dataclasses.replace(o.result, cohort=None, risk=None, history=None)
    h = consult_sheet_html(r, Report((), True), False)
    assert "<html" in h


def test_download_buttons():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    at.text_input(key="addr_input").set_value("가상로 1")
    at.number_input(key="area_input").set_value(30.0)
    at.button(key="submit_btn").click().run()
    assert not at.exception
    keys = {d.proto.id for d in at.get("download_button")}
    assert len(at.get("download_button")) == 2
    assert any("dl_sheet" in k for k in keys)


def test_download_hidden_when_not_downloadable(monkeypatch):
    from app import screens
    called = []
    monkeypatch.setattr(screens, "_sheet_data", lambda *a: called.append(1) or "")
    from streamlit.testing.v1 import AppTest
    orig = backend_adapter.analyze

    def no_dl(*a, **k):
        o = orig(*a, **k)
        return dataclasses.replace(o, report=dataclasses.replace(o.report, downloadable=False))
    monkeypatch.setattr(backend_adapter, "analyze", no_dl)
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    at.text_input(key="addr_input").set_value("가상로 1")
    at.button(key="submit_btn").click().run()
    assert not at.exception
    assert at.session_state["outcome"].result is not None
    assert len(at.get("download_button")) == 0 and not called


def _with_questions(n):
    o = _o()
    secs = tuple(Section(s.key, s.title, tuple(f"질문 {i}" for i in range(n)) + (QUESTIONS_CAVEAT,))
                 if s.key == "questions" else s for s in o.report.sections)
    return o, Report(secs, True)


def test_compact_when_many_questions():
    o, rep = _with_questions(7)
    h = consult_sheet_html(o.result, rep, False)
    assert h.count('class="line"') == 7 and h.count('class="memo"') == 3
    o, rep = _with_questions(5)
    h = consult_sheet_html(o.result, rep, False)
    assert h.count('class="line"') == 10 and h.count('class="memo"') == 6


def test_logo_svg_inline_is_safe():
    from app.sheet import _logo_svg
    svg = _logo_svg()
    assert svg and "<script" not in svg.lower()
    assert not re.search(r"\son\w+\s*=", svg, re.I)


def test_labels_and_notes():
    from app.sheet import NOT_EVAL, OPERATOR_NOTE, SOURCE
    o = _o()
    h = consult_sheet_html(o.result, o.report, False)
    assert NOT_EVAL in h and "모델 추정값" in h and "예측이 아닙니다" not in h
    assert "참고 등급 (모델 추정)" in h
    n_op = getattr(o.result.history, "n_operator_changes", None)
    assert (OPERATOR_NOTE in h) == (n_op is not None)


def test_cohort_tile_missing_and_small():
    import math
    o = _o()
    c = dataclasses.replace(o.result.cohort, rate_2y=math.nan)
    h = consult_sheet_html(dataclasses.replace(o.result, cohort=c), o.report, False)
    assert "같은 조건 기록 부족" in h
    c = dataclasses.replace(o.result.cohort, rate_2y=0.3, small_sample=True)
    h = consult_sheet_html(dataclasses.replace(o.result, cohort=c), o.report, False)
    assert "30곳 미만, 참고용" in h


def test_history_tile_label_by_level():
    o = _o()
    for lv, lab in (("spot", "이 호실 기록"), ("floor", "같은 층 기록"), ("building", "같은 건물 기록")):
        hist = dataclasses.replace(o.result.history, level=lv)
        h = consult_sheet_html(dataclasses.replace(o.result, history=hist), o.report, False)
        assert lab in h


def test_divergence_label():
    from app.sheet import _tiles
    o = _o()
    r = dataclasses.replace(o.result.risk, divergence=object())
    assert "참고 등급 (모델 추정) · 실측과 다름" in _tiles(dataclasses.replace(o.result, risk=r))
    r = dataclasses.replace(o.result.risk, divergence=None)
    assert "실측과 다름" not in _tiles(dataclasses.replace(o.result, risk=r))


def test_sheet_failure_fallback_logs_type_only(monkeypatch, caplog):
    import app.sheet as sheet
    from app import screens
    def boom(*a, **k):
        raise ValueError("가상로 1 secret")
    monkeypatch.setattr(sheet, "consult_sheet_html", boom)
    with caplog.at_level("WARNING"):
        out = screens._sheet_data(None, None)
    assert 'lang="ko"' in out and "노트 내려받기" in out
    assert "ValueError" in caplog.text and "가상로" not in caplog.text and "secret" not in caplog.text
