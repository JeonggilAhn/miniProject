import dataclasses
import re

from app import backend_adapter
from app.sheet import GUEST_LINE, consult_sheet_html
from core.pipeline import QUESTIONS_CAVEAT
from core.types import Report, Section

RAW = {"address": "노원로 1", "floor": 1, "area": 30.0, "industry": "카페", "franchise": False}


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


def test_guest_line():
    assert GUEST_LINE in _html("guest")
    assert GUEST_LINE not in _html("member")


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
    at.text_input(key="addr_input").set_value("노원로 1")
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
    at.text_input(key="addr_input").set_value("노원로 1")
    at.button(key="submit_btn").click().run()
    assert not at.exception
    assert at.session_state["outcome"].result is not None
    assert len(at.get("download_button")) == 0 and not called
