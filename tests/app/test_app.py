import re

from streamlit.testing.v1 import AppTest

from app import backend_adapter
from app.screens import esc


def _run(address, floor=1, area=30.0, industry="호프·치킨", franchise="아니오"):
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert not at.exception
    sb = at.sidebar
    sb.text_input[0].set_value(address)
    sb.number_input[0].set_value(floor)
    sb.number_input[1].set_value(area)
    sb.pills[0].set_value(industry)
    sb.segmented_control[0].set_value(franchise)
    sb.button[0].click().run()
    return at


def _text(at):
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption]
    parts += [m.value for m in at.sidebar.caption] + [m.label + " " + str(m.value) for m in at.metric]
    parts += [w.value for w in at.warning] + [i.value for i in at.info] + [e.value for e in at.error]
    return "\n".join(parts)


def test_first_screen():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert not at.exception
    assert "카카오로 전송" in _text(at)


def test_normal():
    at = _run("노원로 1")
    assert not at.exception
    t = _text(at)
    assert "표본 2,039곳" in t and "28.0%" in t and "등급: 높음" in t
    assert len(at.get("vega_lite_chart")) == 2
    assert len(at.metric) == 2 and "3곳" in t
    assert "업소 A" in t and "과거 통계" in t
    assert "폐업 3곳" in t and "3번 바뀜, 평균 8.4개월" in t
    assert "같은 조건 폐업률과 호실 이력을 봅니다" in t
    assert not at.subheader or all("생존" not in x.value for x in at.subheader)
    assert "매출" not in t


def test_no_history():
    at = _run("노원로 이력없음")
    assert not at.exception
    assert "기록된 음식점·카페 이력이 없습니다" in _text(at)
    assert "2,039" in _text(at)
    assert at.metric[1].value == "없음"


def test_partial_failure():
    at = _run("노원로 부분실패")
    assert not at.exception
    t = _text(at)
    assert "위험 등급을 불러오지 못했습니다" in t
    assert "2,039" in t


def test_not_found_and_bad_input():
    at = _run("노원로 못찾음")
    assert not at.exception and "주소를 찾지 못했습니다" in _text(at)
    at = _run("노원로 서울밖")
    assert "서울 밖" in _text(at)
    at = _run("")
    assert "주소를 입력" in _text(at)
    at = _run("노원로 1", floor=0)
    assert "층은" in _text(at)


def test_artifact_error():
    at = _run("노원로 빌드안함")
    assert not at.exception and "analysis.build" in _text(at)


def test_small_sample():
    at = _run("노원로 표본")
    assert "참고용(표본 부족)" in _text(at)


def test_pills_and_franchise_passed_through():
    at = _run("노원로 1", industry="카페", franchise="예")
    assert at.sidebar.pills[0].value == "카페" and at.sidebar.segmented_control[0].value == "예"
    assert "카페" in _text(at)  # 가짜 결과가 고른 업종을 그대로 되돌려 줌
    o = backend_adapter.analyze({"address": "a", "floor": 1, "area": 30.0, "industry": None, "franchise": True})
    assert o.code == "unknown_industry"
    o = backend_adapter.analyze({"address": "a", "floor": 1, "area": 30.0, "industry": "카페", "franchise": None})
    assert o.code == "bad_franchise"


def test_operator_fields_shown_and_hidden():
    t = _text(_run("노원로 교체"))
    assert "폐업 3곳 · 교체 4번" in t
    assert "운영자 교체 4번(확실 2번)" in t and "양도(권리금 거래)" in t
    assert "지난 운영자 운영 기간: 1~3년" in t
    t = _text(_run("노원로 1"))
    assert "운영자 교체" not in t


def test_divergence_note_and_inverse_delta():
    at = _run("노원로 1")
    t = _text(at)
    assert "판단은 왼쪽 실측치를 먼저 보세요" in t and "가맹점이 아니라는 조건" in t
    assert at.metric[0].delta.endswith("%p") and at.metric[0].proto.color == 0


def _map_script():
    from app import screens
    ok = screens.apply_map_click(37.55, 127.0)
    import streamlit as st
    st.write("OK" if ok else "FAIL")
    screens.render_form()


def test_map_click_fills_address():
    at = AppTest.from_function(_map_script, default_timeout=30).run()
    assert not at.exception
    assert at.sidebar.text_input[0].value == "서울특별시 노원구 가상로 1"
    assert at.markdown[0].value == "OK"


def _map_out_script():
    from app import screens
    import streamlit as st
    screens.apply_map_click(35.0, 127.0)
    st.write(st.session_state["map_msg"][1])
    screens.render_form()


def test_map_click_outside_seoul():
    at = AppTest.from_function(_map_out_script, default_timeout=30).run()
    assert "서울 밖" in at.markdown[0].value and at.sidebar.text_input[0].value == ""


def test_pick_point_adapter():
    r = backend_adapter.pick_point(37.55, 127.0)
    assert r.status == "ok" and r.address
    assert backend_adapter.pick_point(35.0, 127.0).code == "outside_seoul"
    r = backend_adapter.pick_point("x", None)
    assert r.status == "input_error" and r.code == "invalid_coord"
    assert backend_adapter.MAP_AVAILABLE


def test_adapter_never_raises():
    o = backend_adapter.analyze({"address": "x" * 500})
    assert o.status == "input_error"
    assert backend_adapter.analyze({}).status == "input_error"


def test_escape():
    assert "<" not in re.sub(r"\<", "", esc("<script>*a*</script>"))


# ---- 카카오맵 ----
import pathlib

import pytest

from app import screens

INDEX_HTML = pathlib.Path(__file__).resolve().parents[2] / "app" / "kakao_map" / "index.html"


def _picker_script():
    from app import screens as s
    import streamlit as st
    s.render_map_picker()
    s.render_form()
    st.write(f"addr={st.session_state.get('addr_input', '')}")


@pytest.fixture
def fake_map(monkeypatch):
    """키 있음 + 컴포넌트 호출을 기록하고 settable 값을 돌려주는 가짜."""
    state = {"calls": [], "value": None}
    monkeypatch.setitem(backend_adapter._FUNCS, "map_js_key", lambda: "TESTKEY")

    def fake(**kw):
        state["calls"].append(kw)
        return state["value"]

    monkeypatch.setattr(screens, "_map_component", fake)
    return state


def test_no_js_key_shows_guide():
    at = AppTest.from_function(_picker_script, default_timeout=30).run()
    assert not at.exception
    t = "\n".join(i.value for i in at.info)
    assert "KAKAO_JS_KEY" in t and "http://localhost:8501" in t and "http://127.0.0.1:8501" in t


def test_first_screen_without_key_has_notice():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert not at.exception and "KAKAO_JS_KEY" in "\n".join(i.value for i in at.info)


def test_search_location_passed_to_map(fake_map):
    at = _run("노원로 1")
    assert not at.exception
    sent = fake_map["calls"][-1]
    assert sent["marker"] == [37.6542, 127.0568] and sent["center"] == [37.6542, 127.0568]
    assert at.session_state["map_marker"] == (37.6542, 127.0568)


def test_map_args_only_numbers_and_key():
    a = screens.map_args("K", (37.6, 127.0), (37.61, 127.01))
    assert set(a) == {"js_key", "center", "level", "marker", "bounds", "height"}
    assert all(isinstance(x, float) for x in a["center"] + a["marker"])
    assert 380 <= a["height"] <= 420
    b = screens.map_args("K", None, (35.0, 127.0))  # 서울 밖 좌표는 버림
    assert b["marker"] is None and b["center"] == list(screens.SEOUL_CENTER)


def test_in_seoul():
    assert screens.in_seoul(37.55, 127.0)
    for bad in [(35.0, 127.0), (37.55, 128.0), ("a", 127.0), (None, None), (True, 127.0), (float("nan"), 127.0)]:
        assert not screens.in_seoul(*bad)


def test_click_value_fills_address_once(fake_map):
    at = AppTest.from_function(_picker_script, default_timeout=30).run()
    fake_map["value"] = {"lat": 37.55, "lng": 127.0, "n": 1}
    at.run()
    assert not at.exception
    assert at.sidebar.text_input[0].value == "서울특별시 노원구 가상로 1"
    assert any("선택한 주소" in s.value and "왼쪽 주소 칸에 입력했습니다" in s.value for s in at.success)
    n = len(fake_map["calls"])
    at.sidebar.text_input[0].set_value("직접 고침")
    at.run()  # 같은 값이 다시 와도 주소 칸을 덮어쓰지 않는다
    assert at.sidebar.text_input[0].value == "직접 고침"
    assert len(fake_map["calls"]) == n + 1
    fake_map["value"] = {"lat": 37.55, "lng": 127.0, "n": 2}  # 새 클릭
    at.run()
    assert at.sidebar.text_input[0].value == "서울특별시 노원구 가상로 1"


def test_click_outside_seoul_ignored(fake_map):
    at = AppTest.from_function(_picker_script, default_timeout=30).run()
    fake_map["value"] = {"lat": 35.0, "lng": 127.0, "n": 1}
    at.run()
    assert not at.exception and at.sidebar.text_input[0].value == ""
    assert any("서울 밖" in w.value for w in at.warning)
    fake_map["value"] = {"lat": "x", "lng": None, "n": 2}
    at.run()
    assert not at.exception and at.sidebar.text_input[0].value == ""


def test_component_failure_does_not_stop(monkeypatch):
    monkeypatch.setitem(backend_adapter._FUNCS, "map_js_key", lambda: "K")

    def boom(**kw):
        raise RuntimeError("x")

    monkeypatch.setattr(screens, "_map_component", boom)
    at = AppTest.from_function(_picker_script, default_timeout=30).run()
    assert not at.exception and any("지도를 표시하지 못했습니다" in i.value for i in at.info)


def test_index_html_static_checks():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert "innerHTML" not in html and "outerHTML" not in html and "document.write" not in html
    assert not re.search(r"appkey=[0-9a-fA-F]{16,}", html)
    assert not re.search(r"['\"][0-9a-f]{32}['\"]", html)
    for token in ("streamlit:componentReady", "streamlit:render", "streamlit:setComponentValue",
                  "streamlit:setFrameHeight", "autoload=false", "setMaxLevel", "args.js_key"):
        assert token in html


def test_no_folium_left():
    root = pathlib.Path(__file__).resolve().parents[2] / "app"
    for p in root.glob("*.py"):
        s = p.read_text(encoding="utf-8")
        assert "folium" not in s and "OpenStreetMap" not in s
        assert "unsafe_allow_html=" not in s


# ---- 이전 결과 경고·카드 문구·출처 ----
def test_stale_address_warning_and_clear():
    at = _run("노원로 1")
    assert not any("주소가 바뀌었습니다" in w.value for w in at.warning)
    at.session_state["addr_input"] = "서울특별시 노원구 가상로 9"  # 지도 클릭이 칸을 채운 상황
    at.run()
    assert not at.exception
    ws = [w.value for w in at.warning if "주소가 바뀌었습니다" in w.value]
    assert ws and "이전 주소(노원로 1)" in ws[0] and "분석을 다시 눌러 주세요" in ws[0]
    assert "표본 2,039곳" in _text(at)  # 이전 결과 카드는 그대로
    at.sidebar.button[0].click().run()  # 다시 분석
    assert not any("바뀌었습니다" in w.value for w in at.warning)
    assert "last_addr" in at.session_state and isinstance(at.session_state["last_addr"], str)


def test_stale_condition_warning():
    at = _run("노원로 1")
    at.session_state["industry_pill"] = "카페"
    at.run()
    assert any("입력 조건이 바뀌었습니다" in w.value for w in at.warning)


def test_card_basis_and_sources():
    t = _text(_run("노원로 1"))
    assert "주소와 무관 · 업종·면적·층이 같은 업소 기준" in t
    assert "표본 2,039곳" in t
    for s in ("행정안전부 지방행정인허가", "우리마을가게 상권분석서비스", "15145167", "CC BY 4.0", "카카오"):
        assert s in t
    first = _text(AppTest.from_file("app/main.py", default_timeout=30).run())
    assert "CC BY 4.0" in first
