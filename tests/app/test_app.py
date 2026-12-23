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
    assert "표본 2,039곳" in t and "28.0%" in t and "등급: 높음" not in t and "높음" in t
    assert len(at.get("vega_lite_chart")) == 3  # 면적별, 생존 곡선, 폐업 시기
    assert len(at.metric) == 2 and "3곳" in t
    assert "업소 A" not in t and "업소 B" not in t and "과거 통계" in t
    assert "2017 ~ 2017" in t.replace(chr(92), "") and "6개월 · 폐업" in t
    assert "폐업 3곳" in t and "3번 바뀜, 평균 8.4개월" in t
    assert "같은 조건 폐업률과 호실 이력을 봅니다" in t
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
    assert "양도(권리금 거래)" in t  # 상세는 안내만 (교체 수 줄은 리포트 문장과 겹쳐 제거)
    t = _text(_run("노원로 교체 영업중"))
    assert "운영자 교체 4번" in t and "이 자리를 거쳐 간 가게" in t
    t = _text(_run("노원로 1"))
    assert "운영자 교체" not in t


def test_divergence_note_and_inverse_delta():
    at = _run("노원로 1")
    t = _text(at)
    assert screens.DIVERGENCE_SHORT in t  # 카드는 짧은 문장
    assert "판단은 왼쪽 실측치를 먼저 보세요" in t and "가맹점이 아니라는 조건" in t  # 이유 후보는 자세히 보기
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
    assert "주소를 직접 입력" in t and "KAKAO_JS_KEY" not in t and "8501" not in t


def test_first_screen_without_key_has_notice():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert not at.exception and "주소를 직접 입력" in "\n".join(i.value for i in at.info)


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
    assert 280 <= a["height"] <= 320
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
    assert "주소와 무관, 업종·면적·층이 같은 업소 기준" in t
    assert "표본 2,039곳" in t
    for s in ("행정안전부 지방행정인허가", "우리마을가게 상권분석서비스", "15145167", "CC BY 4.0", "카카오"):
        assert s in t
    first = _text(AppTest.from_file("app/main.py", default_timeout=30).run())
    assert "CC BY 4.0" in first


# ---- 시안 D ----
def _all_text(at):
    return _text(at) + "\n" + "\n".join(s.value for s in at.subheader)


def test_banner_sentence():
    t = _text(_run("노원로 1"))
    assert "같은 조건으로 문을 연 호프·치킨집 10곳 중 3곳이 2년 안에 문을 닫았습니다" in t
    assert "서울 호프·치킨 전체 23.5%보다 4.5%p 높음" in t
    assert "노원구 가상로 · 1층 · 30㎡ · 호프·치킨 · 가맹 아님" in t.replace("\\", "")
    assert "카페 10곳 중" in _text(_run("노원로 1", industry="카페"))


def test_banner_small_sample():
    t = _text(_run("노원로 표본"))
    assert "같은 조건 표본이 부족합니다" in t and "10곳 중" not in t


def test_banner_sentence_zero_and_rounding():
    from types import SimpleNamespace as N
    assert "10곳 중 1곳 미만이" in screens.banner_sentence(N(industry="한식", rate_2y=0.04))
    assert "10곳 중 3곳이" in screens.banner_sentence(N(industry="한식", rate_2y=0.25))


def test_by_area_shown_and_hidden(monkeypatch):
    t = _all_text(_run("노원로 1"))
    assert "면적이 다르면? (과거 실측)" in t
    from app import fake_result
    orig = fake_result.run
    monkeypatch.setattr(fake_result, "run", lambda q, l: (lambda r: r.__class__(
        r.query, r.location, __import__("dataclasses").replace(r.cohort, by_area=None),
        r.risk, r.history, r.questions, r.sales, r.errors, r.tier))(orig(q, l)))
    monkeypatch.setitem(backend_adapter._FUNCS, "run", fake_result.run)
    at = _run("노원로 1")
    assert not at.exception and "면적이 다르면?" not in _all_text(at)
    assert len(at.get("vega_lite_chart")) == 2


def test_download_and_checkboxes():
    from streamlit.testing.v1 import AppTest as _A  # noqa: F401
    at = _run("노원로 1")
    assert len(at.get("download_button")) == 1
    assert [c.label for c in at.checkbox] == list(screens.CHECK_ITEMS)
    at.checkbox[0].check().run()
    assert not at.exception and at.checkbox[0].value is True
    t = _all_text(at)
    assert "계약 전 확인 질문" in t


def test_note_markdown():
    o = backend_adapter.analyze({"address": "노원로 1", "floor": 1, "area": 30.0, "industry": "카페", "franchise": False})
    md = screens.note_markdown(o.report)
    assert "계약 전 확인 질문" in md and "업소 A" not in md


def test_grade_segments_and_factor_line():
    at = _run("노원로 1")
    t = _text(at)
    assert "등급을 올림: 가맹 아님·면적" in t
    from types import SimpleNamespace as N
    r = N(factors=(N(feature="floor", contribution=-0.1),))
    assert screens.factor_summary(r, True) == "등급을 낮춤: 층"


def test_timeline_open_business():
    t = _text(_run("노원로 영업중 교체"))
    assert "지금 영업 중 · 중국식 · 운영자 교체 4번(확실 2번)" in t.replace(chr(92), "")
    assert "양도(권리금 거래)" in t


def test_open_card_variants():
    t = _text(_run("노원로 영업중 업종미상 교체")).replace(chr(92), "")
    assert "지금 영업 중 · 운영자 교체 4번(확실 2번)" in t and "중국식" not in t
    t = _text(_run("노원로 영업중")).replace(chr(92), "")
    assert "지금 영업 중 · 중국식" in t and "운영자 교체" not in t
    # 개업 시점·영업 기간은 쓰지 않는다
    h = [l for l in t.splitlines() if l.startswith("지금 영업 중")]
    assert h and not re.search(r"\d{4}|개월|년", h[0])
    from types import SimpleNamespace as N
    assert screens.open_now_text(N(open_industry=None, n_operator_changes=None)) == "지금 영업 중"


def test_grade_card_no_badge_and_label_row():
    at = _run("노원로 1")
    assert len(at.get("badge")) == 0
    t = _text(at)
    assert t.count("보통") == 1 and "낮음" in t and "높음" in t  # 라벨 줄 3개 + 큰 글자(높음)
    import inspect
    src = inspect.getsource(screens._card_risk)
    assert "badge" not in src and "bar_" in src and "lbl_" in src and "gradebig_" in src


def test_arrow_is_large():
    from app import style
    assert "tlarrow_" in style.CSS and "#2A8A91" in style.CSS
    m = re.search(r'st-key-tlarrow_"\] p \{[^}]*font-size: (\d+)px', style.CSS)
    assert m and int(m.group(1)) >= 20


def test_question_number_circle_css():
    from app import style
    css = style.CSS
    m = re.search(r'\[class\*="st-key-qnum_"\] \{([^}]*)\}', css)
    assert m
    body = m.group(1)
    for token in ("width: 32px", "height: 32px", "min-width: 32px", "border-radius: 50%", "display: flex",
                  "align-items: center", "justify-content: center", "flex: none"):
        assert token in body
    assert "stColumn" in css and "44px" in css  # 번호 칸 너비 고정
    # 선택자는 원 요소(st-key-qnum_)에만, 컨테이너(qrow_)에는 원 스타일이 안 걸림
    assert 'st-key-qrow_"] {' not in css.replace("st-key-qrow_\"], ", "")


def test_question1_matches_core_template():
    t = _text(_run("노원로 교체"))
    assert "업소 3곳이 문을 닫았고, 지금 인허가로 운영자가 4번 바뀌었습니다" in t.replace(chr(92), "")
    assert "바뀐 이유(임대 조건, 건물 문제 등)" in t.replace(chr(92), "")


# ---- CSS 정적 검사 ----
def test_css_constant_is_literal_and_single_st_html():
    import ast
    root = pathlib.Path(__file__).resolve().parents[2] / "app"
    calls = []
    for p in root.glob("*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "html"
                    and isinstance(n.func.value, ast.Name) and n.func.value.id == "st"):
                calls.append((p.name, n))
    assert len(calls) == 1 and calls[0][0] == "style.py"
    arg = calls[0][1].args
    assert len(arg) == 1 and isinstance(arg[0], ast.Name) and arg[0].id == "CSS" and not calls[0][1].keywords
    tree = ast.parse((root / "style.py").read_text(encoding="utf-8"))
    assigns = [n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "CSS"]
    assert len(assigns) == 1 and isinstance(assigns[0].value, ast.Constant) and isinstance(assigns[0].value.value, str)
    assert not any(isinstance(n, ast.JoinedStr) for n in ast.walk(tree))  # f-string 금지
    from app import style
    assert style.CSS.startswith("<style>") and style.CSS.endswith("</style>")


# ---- 판정 단위별 표시 ----
def _clean(at):
    return _text(at).replace(chr(92), "")


def test_level_titles():
    t = _clean(_run("노원로 1"))
    assert t.count("이 호실을 거쳐 간 업소") == 1 and "이 자리를 거쳐 간 가게" in t  # 카드 ③만, 타임라인은 다른 제목
    t = _clean(_run("노원로 같은층"))
    assert t.count("같은 층을 거쳐 간 업소 (호실 확정 아님)") == 1 and "같은 층 폐업 3곳" in t
    t = _clean(_run("노원로 건물"))
    assert t.count("같은 건물을 거쳐 간 업소 (층·호실 확정 아님)") == 1 and "건물 폐업 3곳" in t
    assert "기록 없음" in _clean(_run("노원로 이력없음"))


def test_floor_open_card_and_unlinked_and_building_open():
    t = _clean(_run("노원로 같은층 영업중 교체"))
    assert "같은 층 영업 중 · 중국식 · 운영자 교체 4번(확실 2번)" in t
    t = _clean(_run("노원로 영업중 교체"))
    assert "지금 영업 중 · 중국식 · 운영자 교체 4번(확실 2번)" in t
    t = _clean(_run("노원로 영업중 미연결"))
    assert "지금 영업 중 · 중국식 · 운영자 교체 정보 없음(식약처 변경 기록 없음)" in t
    t = _clean(_run("노원로 건물 영업중"))
    assert "이 건물에 영업 중인 업소가 있습니다" in t and "지금 영업 중" not in t


def test_area_mismatch_notice_and_button():
    at = _run("노원로 같은층")
    assert any("같은 층 기록 면적: 40.0㎡ · 58.2㎡." in i.value for i in at.info)
    assert any("면적이 다르면 같은 호실로 보지 않습니다" in i.value for i in at.info)
    assert at.button(key="reanalyze_1").label == "58.2㎡로 다시 분석"
    at.button(key="reanalyze_1").click().run()
    assert not at.exception
    assert at.sidebar.number_input[1].value == 58.2
    assert at.session_state["outcome"].result.query.area == 58.2
    assert not any("같은 층 기록 면적" in i.value for i in at.info)  # 이제 ±15% 안


def test_area_notice_hidden_when_close_or_not_floor():
    assert not any("같은 층 기록 면적" in i.value for i in _run("노원로 같은층", area=41.0).info)
    assert not any("같은 층 기록 면적" in i.value for i in _run("노원로 1").info)


def test_divergence_banner():
    from types import SimpleNamespace as N
    div = N(sentence="이유")
    r = N(result=None)
    res = N(risk=N(grade="high", divergence=div), cohort=N(rate_2y=0.172))
    t = screens.divergence_banner(res)
    assert "'높음'으로" in t and "17.2%" in t and "실측치를 먼저" in t
    assert screens.divergence_banner(N(risk=N(grade="high", divergence=None), cohort=N(rate_2y=0.2))) is None


def test_auto_area_resets_on_new_address():
    at = _run("노원로 같은층")
    at.button(key="reanalyze_1").click().run()
    assert at.sidebar.number_input[1].value == 58.2
    at.sidebar.text_input[0].set_value("노원로 1")
    at.sidebar.button[0].click().run()
    assert not at.exception
    assert at.sidebar.number_input[1].value == 30.0
    assert at.session_state["outcome"].result.query.area == 30.0
    assert any("기본값 30㎡로 분석했습니다" in c.value for c in at.sidebar.caption)


def test_typed_area_kept_on_new_address():
    at = _run("노원로 같은층")
    at.button(key="reanalyze_1").click().run()
    at.sidebar.text_input[0].set_value("노원로 1")
    at.sidebar.number_input[1].set_value(45.0)
    at.sidebar.button[0].click().run()
    assert at.session_state["outcome"].result.query.area == 45.0


def test_operator_chain_chips_and_summary():
    at = _run("노원로 교체 영업중")
    assert not at.exception
    t = _clean(at)
    assert "이 자리를 거쳐 간 가게" in t and "지난 운영자 4명 중 2명이 1년 안에 넘김 · 서울 중국식 평균 18%" in t
    assert "창업 실패일 가능성" in t
    assert t.count("지금 인허가 안 운영자 교체") == 0  # 상세 중복 줄 제거


def test_history_rows_hide_current_operator_start_year():
    from types import SimpleNamespace
    from app import screens
    h = SimpleNamespace(entries=(), operator_years=(1997, 2003, 2004, 2019),
                        operator_tenures=("ge3y", "lt1y", "ge3y"), operator_sure=(True, False, True),
                        open_industry="일식", has_open_business=True, level="building", operator_scope="building")
    rows = screens.history_rows(h)
    assert [(r["start"], r["end"]) for r in rows] == [("1997", "2003"), ("2003", "2004"), ("2004", ""), ("", "지금")]
    assert all("2019" not in (r["start"] + r["end"]) for r in rows)
    assert [r["industry"] for r in rows] == ["같은 인허가"] * 3 + ["일식"]
