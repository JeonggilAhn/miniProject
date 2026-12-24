from streamlit.testing.v1 import AppTest

from app import backend_adapter, screens
from app.fake_result import FormFill, FreeformError

from tests.app.test_app import _clean, _run, _text


def _fill(text, at=None):
    if at is None:
        at = AppTest.from_file("app/main.py", default_timeout=30).run()
    at.text_area(key="ff_text").set_value(text).run()
    at.button(key="ff_btn").click().run()
    assert not at.exception
    return at


def _ff_text(at):
    out = [c.value for c in at.caption] + [w.value for w in at.warning]
    return "\n".join(out).replace(chr(92), "")


def test_expander_shown_when_available():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert any(e.label == "문장으로 입력하기 (선택)" for e in at.expander)
    assert "Groq(미국 회사 서버)" in _ff_text(at)


def test_expander_hidden_when_unavailable(monkeypatch):
    monkeypatch.setenv("SITE_FAKE_GROQ", "0")
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert not at.exception
    assert not any(e.label == "문장으로 입력하기 (선택)" for e in at.expander)


def test_expander_hidden_when_collapsed():
    at = _run("가상로 1")
    assert not any(e.label == "문장으로 입력하기 (선택)" for e in at.expander)


def test_full_fill_sets_widgets_and_notes():
    at = _fill("가상로 79 1층 20평")
    assert at.text_input(key="addr_input").value == "가상로 79"
    assert at.pills(key="floor_pill").value == "지하 1층"
    assert at.number_input(key="area_input").value == 66.1
    assert at.pills(key="industry_pill").value == "일식"
    assert at.segmented_control(key="franchise_btn").value == "아니오"
    t = _ff_text(at)
    assert "20평을 66.1㎡로 바꿨어요." in t and "채운 값을 확인하고 살펴보기를 눌러 주세요." in t


def test_partial_fill_clears_other_widgets_and_blocks_analysis():
    at = _fill("일부")
    assert at.text_input(key="addr_input").value == "가상로 1"
    assert at.pills(key="industry_pill").value == "카페"
    assert at.pills(key="floor_pill").value is None
    assert at.number_input(key="area_input").value is None
    assert at.segmented_control(key="franchise_btn").value is None
    at.button(key="submit_btn").click().run()
    assert not at.exception
    assert "비어 있는 칸: 층, 면적, 가맹. 골라 주세요." in _ff_text(at)
    assert not any(b.key == "edit_btn" for b in at.button)  # 분석하지 않음


def test_fill_failure_message():
    at = _fill("실패")
    assert "지금은 문장 입력을 쓸 수 없어요. 아래에 직접 입력해 주세요." in _ff_text(at)


def test_all_none_message():
    at = _fill("빈값")
    assert "문장에서 채울 값을 찾지 못했어요. 아래에 직접 입력해 주세요." in _ff_text(at)


def test_empty_text_message():
    at = _fill("   ")
    assert "문장을 입력해 주세요." in _ff_text(at)


def test_filled_form_then_submit_analyzes():
    at = _fill("전체")
    at.button(key="submit_btn").click().run()
    assert not at.exception
    assert any(b.key == "edit_btn" for b in at.button)


def test_empty_floor_warns_without_analysis():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    at.text_input(key="addr_input").set_value("가상로 1")
    at.session_state["floor_pill"] = None
    at.button(key="submit_btn").click().run()
    assert not at.exception
    assert "비어 있는 칸: 층. 골라 주세요." in _ff_text(at)
    assert not any(b.key == "edit_btn" for b in at.button)


def test_adapter_fill_never_raises(monkeypatch):
    def boom(_):
        raise ValueError("secret text")
    monkeypatch.setitem(backend_adapter._FUNCS, "parse_freeform", boom)
    r = backend_adapter.fill_from_text("x")
    assert (r.status, r.code) == ("error", "error")
    assert "secret" not in repr(r)

    def typed(_):
        raise FreeformError("quota")
    monkeypatch.setitem(backend_adapter._FUNCS, "parse_freeform", typed)
    assert backend_adapter.fill_from_text("x").code == "quota"
    monkeypatch.delitem(backend_adapter._FUNCS, "parse_freeform")
    assert backend_adapter.fill_from_text("x").code == "error"
    assert backend_adapter.freeform_available() is False


def test_floor_widget_values():
    assert screens._floor_widget_values(-3) == ("지하 2층 이하", 3)
    assert screens._floor_widget_values(-1) == ("지하 1층", None)
    assert screens._floor_widget_values(2) == ("2층", None)
    assert screens._floor_widget_values(7) == ("4층 이상", 7)
    assert screens._floor_widget_values(40) == ("4층 이상", 20)
    assert FormFill().notes == ()


def test_groq_notice_and_placeholder_fictional():
    assert "보관하지 않도록" in screens.FF_NOTICE and "저장하지 않고" in screens.FF_NOTICE and "주소 포함" in screens.FF_NOTICE and "이 앱이 쓰는 Groq 계정" in screens.FF_NOTICE
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert "보관하지 않도록" in _ff_text(at) or "보관하지 않도록" in _text(at)
    assert [t.placeholder for t in at.text_area if t.key == "ff_text"] == ["예: 가상로 12 1층 20평 일식집, 개인 가게"]
