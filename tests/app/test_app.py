import dataclasses
import pathlib
import re
from types import SimpleNamespace as N

import pytest
from streamlit.testing.v1 import AppTest

from app import backend_adapter, screens
from app.screens import esc


def _run(address, floor=1, area=30.0, industry="호프·치킨", franchise="아니오", at=None):
    if at is None:
        at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert not at.exception
    at.text_input(key="addr_input").set_value(address)
    if floor >= 4:
        at.pills(key="floor_pill").set_value("4층 이상").run()  # 숫자 칸은 고른 뒤에 나타난다
        at.number_input(key="floor_high").set_value(floor)
    elif floor <= -2:
        at.pills(key="floor_pill").set_value("지하 2층 이하").run()
        at.number_input(key="floor_bdepth").set_value(abs(floor))
    else:
        at.pills(key="floor_pill").set_value(screens.floor_label(floor))
    at.number_input(key="area_input").set_value(area)
    at.pills(key="industry_pill").set_value(industry)
    at.segmented_control(key="franchise_btn").set_value(franchise)
    at.button(key="submit_btn").click().run()
    return at


def _has_button(at, key):
    return any(b.key == key for b in at.button)


def _popover_labels(node):
    out = []
    proto = getattr(node, "proto", None)
    fields = {f.name for f in proto.DESCRIPTOR.fields} if proto is not None else set()
    if "popover" in fields and proto.HasField("popover"):
        out.append(proto.popover.label)
    for child in getattr(node, "children", {}).values():
        out += _popover_labels(child)
    return out


def _text(at):
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption] + _popover_labels(at.main)
    parts += [w.value for w in at.warning] + [i.value for i in at.info] + [e.value for e in at.error]
    return "\n".join(parts)


def _clean(at):
    return _text(at).replace(chr(92), "")


def test_first_screen():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert not at.exception
    t = _text(at)
    assert "카카오로 보내져요" in t and "저장하지 않아요" in t and "같은 조건 폐업률과 호실 이력을 살펴봐요" in t
    assert not _has_button(at, "edit_btn")  # 첫 화면은 입력 카드가 펼쳐져 있다


def test_normal():
    at = _run("가상로 1")
    assert not at.exception
    t = _clean(at)
    assert "2,039곳" in t and "28.0%" in t and "높음" in t
    assert len(at.get("vega_lite_chart")) == 4  # 면적별, 업종별, 가게가 버틴 기간, 폐업 시기 (픽토그램은 아이콘)
    assert "업소 A" not in t and "업소 B" not in t and "과거 통계" in t
    assert "2017년 안" in t and "6개월 영업하고 문을 닫았어요" in t
    assert "평균 8.4개월 영업" in t and "폐업 3곳, 평균 8.4개월" in t
    assert "같은 조건 폐업률과 호실 이력을 살펴봐요" in t
    assert "매출 참고(보조)" in t and "약 3,860만 원" in t  # 회원 기본: 매출 참고 패널


def test_no_history():
    at = _run("가상로 이력없음")
    assert not at.exception
    t = _clean(at)
    assert "기록된 음식점·카페 이력이 없습니다" in t and "이 자리의 음식점·카페 기록을 찾지 못했어요" in t
    assert "2,039" in t
    assert "이 자리를 거쳐 간 가게" not in t


def test_partial_failure():
    at = _run("가상로 부분실패")
    assert not at.exception
    t = _text(at)
    assert "위험 등급을 불러오지 못했습니다" in t
    assert "2,039" in t and "참고 등급" not in t


def test_not_found_and_bad_input():
    at = _run("가상로 못찾음")
    assert not at.exception and "주소를 찾지 못했습니다" in _text(at)
    assert not _has_button(at, "edit_btn")  # 실패하면 입력 카드가 그대로 열려 있다
    at = _run("가상로 서울밖")
    assert "서울 밖" in _text(at)
    at = _run("")
    assert "주소를 입력" in _text(at)
    # 층은 버튼이라 0·범위 밖 값을 넣을 수 없다 (core 검증은 tests/core/test_validate.py)


def test_artifact_error():
    at = _run("가상로 빌드안함")
    assert not at.exception and "analysis.build" in _text(at)


def test_small_sample():
    at = _run("가상로 표본")
    t = _clean(at)
    assert "참고용(기준 가게 부족)" in t and "같은 조건 가게가 너무 적어요" in t and "이 조건이면" not in t


def test_cohort_missing(monkeypatch):
    from app import fake_result
    orig = fake_result.run
    monkeypatch.setattr(fake_result, "run", lambda q, l: (lambda r: r.__class__(
        r.query, r.location, None, r.risk, r.history, r.questions, r.sales, r.errors, r.tier))(orig(q, l)))
    monkeypatch.setitem(backend_adapter._FUNCS, "run", fake_result.run)
    at = _run("가상로 1")
    assert not at.exception and "같은 조건 실제 기록을 불러오지 못했어요" in _text(at)


def test_pills_and_franchise_passed_through():
    at = _run("가상로 1", industry="카페", franchise="예")
    assert at.pills(key="industry_pill").value == "카페" and at.segmented_control(key="franchise_btn").value == "예"
    assert "카페" in _text(at)  # 가짜 결과가 고른 업종을 그대로 되돌려 줌
    o = backend_adapter.analyze({"address": "a", "floor": 1, "area": 30.0, "industry": None, "franchise": True})
    assert o.code == "unknown_industry"
    o = backend_adapter.analyze({"address": "a", "floor": 1, "area": 30.0, "industry": "카페", "franchise": None})
    assert o.code == "bad_franchise"


def test_operator_fields_shown_and_hidden():
    t = _clean(_run("가상로 교체"))
    assert "대표자가 바뀐 기록이 4번(확실 2번) 있어요" in t
    assert "대표자 변경(양도·상속·법인 대표 변경 포함)" in t
    assert "6번 바뀌었어요" not in t
    t = _clean(_run("가상로 교체 영업중"))
    assert "지금은 중국식집이 영업하고 있어요" in t and "이 자리를 거쳐 간 가게" in t
    t = _clean(_run("가상로 1"))
    assert "대표자가 바뀐 기록" not in t and "운영자가 4번" not in t


def test_divergence_note_and_chip():
    t = _clean(_run("가상로 1"))
    assert "등급은 모델 추정이라 실제 기록과 다를 수 있습니다." not in t  # 히어로 캡션은 없앰, 이유는 더 알아보기에
    assert "참고 등급: 높음 · 실제 기록과 다른 이유 보기" in t  # popover 라벨
    assert "등급과 실제 기록이 다른 이유" in t
    assert "판단은 실제 기록을 먼저 보세요" in t and "가맹점이 아니라는 조건" in t  # 이유 후보는 더 알아보기


def test_chip_without_divergence(monkeypatch):
    from dataclasses import replace
    from app import fake_result
    orig = fake_result.run
    monkeypatch.setattr(fake_result, "run", lambda q, l: (lambda r: replace(
        r, risk=replace(r.risk, divergence=None)))(orig(q, l)))
    monkeypatch.setitem(backend_adapter._FUNCS, "run", fake_result.run)
    t = _clean(_run("가상로 1"))
    assert "참고 등급: 높음" in t and "실제 기록과 다른 이유" not in t and "등급은 모델 추정이라 실제 기록과 다를 수 있습니다." not in t


def _map_script():
    from app import screens
    ok = screens.apply_map_click(37.55, 127.0)
    import streamlit as st
    st.write("OK" if ok else "FAIL")
    screens.render_form()


def test_map_click_fills_address():
    at = AppTest.from_function(_map_script, default_timeout=30).run()
    assert not at.exception
    assert at.text_input(key="addr_input").value == "서울특별시 노원구 가상로 1"
    assert at.markdown[0].value == "OK"


def _map_out_script():
    from app import screens
    import streamlit as st
    screens.apply_map_click(35.0, 127.0)
    st.write(st.session_state["map_msg"][1])
    screens.render_form()


def test_map_click_outside_seoul():
    at = AppTest.from_function(_map_out_script, default_timeout=30).run()
    assert "서울 밖" in at.markdown[0].value and at.text_input(key="addr_input").value == ""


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
    assert [t.key for t in at.toggle] == ["demo_mode"]  # 지도 토글은 없고 시연 모드 스위치만


def test_map_toggle_default_off_and_on(fake_map):
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert not at.exception
    assert at.toggle(key="map_on").value is False and fake_map["calls"] == []
    at.toggle(key="map_on").set_value(True).run()
    assert not at.exception and len(fake_map["calls"]) == 1


def test_search_location_passed_to_map(fake_map):
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    at.toggle(key="map_on").set_value(True).run()
    _run("가상로 1", at=at)
    assert not at.exception
    assert at.session_state["map_marker"] == (37.6542, 127.0568)
    at.button(key="edit_btn").click().run()  # 입력 카드를 다시 열면 지도가 새 위치로 그려진다
    sent = fake_map["calls"][-1]
    assert sent["marker"] == [37.6542, 127.0568] and sent["center"] == [37.6542, 127.0568]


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
    assert at.text_input(key="addr_input").value == "서울특별시 노원구 가상로 1"
    assert any("선택한 주소" in s.value and "주소 칸에 입력했습니다" in s.value and "왼쪽" not in s.value
               for s in at.success)
    n = len(fake_map["calls"])
    at.text_input(key="addr_input").set_value("직접 고침")
    at.run()  # 같은 값이 다시 와도 주소 칸을 덮어쓰지 않는다
    assert at.text_input(key="addr_input").value == "직접 고침"
    assert len(fake_map["calls"]) == n + 1
    fake_map["value"] = {"lat": 37.55, "lng": 127.0, "n": 2}  # 새 클릭
    at.run()
    assert at.text_input(key="addr_input").value == "서울특별시 노원구 가상로 1"


def test_click_outside_seoul_ignored(fake_map):
    at = AppTest.from_function(_picker_script, default_timeout=30).run()
    fake_map["value"] = {"lat": 35.0, "lng": 127.0, "n": 1}
    at.run()
    assert not at.exception and at.text_input(key="addr_input").value == ""
    assert any("서울 밖" in w.value for w in at.warning)
    fake_map["value"] = {"lat": "x", "lng": None, "n": 2}
    at.run()
    assert not at.exception and at.text_input(key="addr_input").value == ""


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


def test_no_folium_and_no_sidebar_left():
    root = pathlib.Path(__file__).resolve().parents[2] / "app"
    for p in root.glob("*.py"):
        s = p.read_text(encoding="utf-8")
        assert "folium" not in s and "OpenStreetMap" not in s
        assert "unsafe_allow_html=" not in s
        assert "st.sidebar" not in s and "with st.sidebar" not in s


# ---- 이전 결과 경고·근거 문구·출처 ----
def test_stale_address_warning_and_clear():
    at = _run("가상로 1")
    assert not any("주소가 바뀌었습니다" in w.value for w in at.warning)
    at.session_state["addr_input"] = "서울특별시 노원구 가상로 9"  # 지도 클릭이 칸을 채운 상황
    at.run()
    assert not at.exception
    ws = [w.value for w in at.warning if "주소가 바뀌었습니다" in w.value]
    assert ws and "이전 주소(가상로 1)" in ws[0] and "분석을 다시 눌러 주세요" in ws[0]
    assert "2,039곳" in _clean(at)  # 이전 결과는 그대로
    at.button(key="submit_btn").click().run()  # 다시 분석
    assert not any("바뀌었습니다" in w.value for w in at.warning)
    assert "last_addr" in at.session_state and isinstance(at.session_state["last_addr"], str)


def test_stale_condition_warning():
    at = _run("가상로 1")
    at.session_state["industry_pill"] = "카페"
    at.run()
    assert any("입력 조건이 바뀌었습니다" in w.value for w in at.warning)


def test_basis_and_sources():
    t = _clean(_run("가상로 1"))
    assert "업종·면적 구간·지상/지하가 같은 가게 2,039곳 기준 (주소와 무관)" in t
    for s in ("행정안전부 지방행정인허가", "우리마을가게 상권분석서비스", "15145167", "CC BY 4.0", "카카오"):
        assert s in t
    first = _text(AppTest.from_file("app/main.py", default_timeout=30).run())
    assert "CC BY 4.0" in first


# ---- 요약 카드 ----
def test_friendly_ratio():
    assert screens.friendly_ratio(0.245) == "4곳 중 1곳"
    assert screens.friendly_ratio(0.28) == "10곳 중 3곳"
    assert screens.friendly_ratio(0.04) == "10곳 중 1곳 미만"
    assert screens.friendly_ratio(0.335) == "3곳 중 1곳"
    assert screens.friendly_ratio(0.5) == "2곳 중 1곳"
    assert screens.friendly_ratio(0.1) == "10곳 중 1곳"
    assert screens.friendly_ratio(0.37) == "10곳 중 4곳"


def test_hero_headline_and_numbers():
    t = _clean(_run("가상로 1"))
    assert "비슷한 가게들의 2년 기록" in t
    assert "이 조건이면 10곳 중 3곳이 2년 안에 문을 닫았어요" in t
    assert "같은 조건 2년 내 폐업률" in t and "28.0%" in t
    assert "서울 음식점·카페 전체 평균(23.5%)보다 4.5%포인트 높아요" in t
    assert "카페" in _clean(_run("가상로 1", industry="카페"))


def test_hero_friendly_one_in_n(monkeypatch):
    from dataclasses import replace
    from app import fake_result
    orig = fake_result.run
    monkeypatch.setattr(fake_result, "run", lambda q, l: (lambda r: replace(
        r, cohort=replace(r.cohort, rate_2y=0.245)))(orig(q, l)))
    monkeypatch.setitem(backend_adapter._FUNCS, "run", fake_result.run)
    t = _clean(_run("가상로 1"))
    assert "4곳 중 1곳이 2년 안에" in t and "1.0%포인트 높아요" in t and "24.5%" in t


def test_pictogram_cells():
    def states(rate):
        return screens.pictogram_states(rate)
    assert states(0.245) == ["full"] * 2 + ["part50"] + ["empty"] * 7  # 나머지 0.45 -> 50% 칠함
    assert states(0.29) == ["full"] * 2 + ["part90"] + ["empty"] * 7
    assert states(0.22) == ["full"] * 2 + ["part20"] + ["empty"] * 7
    assert states(0.201) == ["full"] * 2 + ["empty"] * 8  # 반올림 0 -> 빈칸
    assert states(0.298) == ["full"] * 3 + ["empty"] * 7  # 반올림 100 -> 다음 칸 채움
    assert states(0.0) == ["empty"] * 10 and states(1.0) == ["full"] * 10


def test_by_area_shown_and_hidden(monkeypatch):
    t = _text(_run("가상로 1"))
    assert "같은 업종·층의 면적별 과거 기록" in t
    from app import fake_result
    orig = fake_result.run
    monkeypatch.setattr(fake_result, "run", lambda q, l: (lambda r: r.__class__(
        r.query, r.location, __import__("dataclasses").replace(r.cohort, by_area=None),
        r.risk, r.history, r.questions, r.sales, r.errors, r.tier))(orig(q, l)))
    monkeypatch.setitem(backend_adapter._FUNCS, "run", fake_result.run)
    at = _run("가상로 1")
    assert not at.exception and "같은 업종·층의 면적별 과거 기록" not in _text(at)
    assert len(at.get("vega_lite_chart")) == 3  # 업종별, 가게가 버틴 기간, 폐업 시기


def test_by_industry_member_shown():
    at = _run("가상로 1")
    t = _text(at)
    assert not at.exception
    assert "같은 면적·지상/지하 업소의 업종별 과거 기록" in t
    assert screens.BY_INDUSTRY_CAPTION in t
    assert any("면적별·업종별 기록" in e.label for e in at.expander)  # 더 알아보기 제목
    assert len(at.get("vega_lite_chart")) == 4
    # 코어 리포트 섹션 문장이 화면에 한 번 더 나오지 않는다
    assert "선택한 업종" not in t and "표본 부족 (25곳)" not in t


def test_by_industry_chart_order_mine_and_small_sample():
    from app import fake_result
    q = fake_result.validate_input({"address": "가상로 1", "floor": 1, "area": 30.0,
                                    "industry": "일식", "franchise": False})
    rows = fake_result.run(q, fake_result.geocode("가상로 1")).cohort.by_industry
    assert [r.industry for r in rows] == list(screens.INDUSTRIES)
    spec = screens.by_industry_chart(rows).to_dict()
    ds = next(iter(spec["datasets"].values()))
    names = [d["업종"].split(" · ")[0] for d in ds]
    assert names == list(screens.INDUSTRIES)  # 정렬하지 않음
    assert [d["업종"].split(" · ")[0] for d in ds if d["내 업종"]] == ["일식"]
    assert [d["업종"] for d in ds if d["업종"].startswith("중국식")] == ["중국식 · 3곳 미만"]
    assert ds[0]["업종"] == "한식 · 5,200곳" and ds[0]["하한"] is not None
    assert next(d for d in ds if d["업종"].startswith("중국식"))["하한"] is None
    assert spec["layer"][0]["encoding"]["x"]["scale"]["domain"] == [0, 1]


def test_by_industry_guest_hidden_demo_shown():
    at = _run("가상로 1")
    _set_view(at, tier="비회원")
    g = _text(at)
    assert "업종별 과거 기록" not in g and "업종별 비교" in g
    assert len(at.get("vega_lite_chart")) == 0
    at = _set_view(_run("가상로 1"), tier="회원", demo=True)
    assert "같은 면적·지상/지하 업소의 업종별 과거 기록" in _text(at)


def test_download_and_checkboxes():
    at = _run("가상로 1")
    assert len(at.get("download_button")) == 2  # 노트 + 상담용 한 장
    assert [c.label for c in at.checkbox] == list(screens.CHECK_ITEMS)
    at.checkbox[0].check().run()
    assert not at.exception and at.checkbox[0].value is True
    assert "계약 전에 꼭 물어볼 것" in _text(at)


def test_checklist_cleared_on_new_analysis():
    at = _run("가상로 1")
    at.checkbox[0].check().run()
    assert at.checkbox[0].value is True
    at.button(key="edit_btn").click().run()
    at = _run("가상로 2", at=at)
    assert not at.exception
    assert all(c.value is False for c in at.checkbox)


def test_floor_number_box_only_for_high_or_deep_basement():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    keys = lambda: {w.key for w in at.number_input}
    assert "floor_high" not in keys() and "floor_bdepth" not in keys()
    at.pills(key="floor_pill").set_value("4층 이상").run()
    assert at.number_input(key="floor_high").label == "몇 층" and "floor_bdepth" not in keys()
    at.pills(key="floor_pill").set_value("지하 2층 이하").run()
    assert at.number_input(key="floor_bdepth").label == "지하 몇 층" and "floor_high" not in keys()
    assert at.number_input(key="floor_bdepth").max == 3 and at.number_input(key="floor_bdepth").min == 2
    at.pills(key="floor_pill").set_value("2층").run()
    assert "floor_high" not in keys() and "floor_bdepth" not in keys()


def test_unsubmitted_text_survives_floor_click():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    at.text_input(key="addr_input").set_value("가상로 치다만")
    at.number_input(key="area_input").set_value(77.0)
    at.pills(key="floor_pill").set_value("4층 이상").run()
    assert at.text_input(key="addr_input").value == "가상로 치다만"
    assert at.number_input(key="area_input").value == 77.0
    at.number_input(key="floor_high").set_value(7)
    at.pills(key="floor_pill").set_value("지하 2층 이하").run()
    assert at.text_input(key="addr_input").value == "가상로 치다만"
    assert at.number_input(key="area_input").value == 77.0


def test_basement_depth_flows_to_query():
    at = _run("가상로 1", floor=-3)
    assert at.session_state["outcome"].result.query.floor == -3


def test_note_markdown():
    o = backend_adapter.analyze({"address": "가상로 1", "floor": 1, "area": 30.0, "industry": "카페", "franchise": False})
    md = screens.note_markdown(o.report)
    assert "계약 전 확인 질문" in md and "업소 A" not in md


def test_factor_line():
    t = _text(_run("가상로 1"))
    assert "등급을 올림: 가맹 아님·면적" in t
    r = N(factors=(N(feature="floor", contribution=-0.1),))
    assert screens.factor_summary(r, True) == "등급을 낮춤: 층"


# ---- 이 자리 이야기 ----
def test_story_title_variants():
    base = dict(level="spot", n_closed=0, has_open_business=False, operator_years=None, n_operator_changes=None)
    six = (1997, 2003, 2004, 2006, 2011, 2019)
    assert screens.story_title(N(**{**base, "operator_years": six})) == "이 자리는 지금 영업 신고로 운영자 6명이 거쳐 갔어요"
    assert screens.story_title(N(**{**base, "n_operator_changes": 5})) == "이 자리는 지금 영업 신고로 운영자가 5번 바뀌었어요"
    assert screens.story_title(N(**{**base, "level": "floor", "n_closed": 2})) == "같은 층은 가게 2곳이 문을 닫았어요"
    assert screens.story_title(N(**{**base, "level": "building", "has_open_business": True})) \
        == "같은 건물은 지금 가게가 영업 중이에요"
    assert screens.story_title(N(**{**base, "level": "none"})) == "이 자리의 음식점·카페 기록을 찾지 못했어요"
    assert "6번 바뀌었어요" not in screens.story_title(N(**{**base, "operator_years": six}))  # 운영자 6명 = 교체 5번


def test_story_title_in_screen():
    t = _clean(_run("가상로 교체"))
    assert "지금 영업 신고로 운영자 5명이 거쳐 갔어요" in t  # 교체 4번 = 운영자 5명
    t = _clean(_run("가상로 1"))
    assert "이 자리는 가게 3곳이 문을 닫았어요" in t
    t = _clean(_run("가상로 같은층"))
    assert "같은 층은 가게 3곳이 문을 닫았어요" in t and "같은 층 기준 (호실 확정 아님)" in t


def test_story_body_and_josa():
    assert screens._josa_i_ga("카페") == "가" and screens._josa_i_ga("한식집") == "이"
    h = N(level="spot", n_closed=0, mean_months=None, has_open_business=True, open_industry="카페",
          n_operator_changes=None, operator_info="none", operator_scope=None)
    assert screens.story_body(h) == ["폐업 기록은 없어요.", "지금은 카페가 영업하고 있어요."]
    h2 = N(**{**h.__dict__, "open_industry": "한식", "n_operator_changes": 3, "n_operator_changes_sure": 1})
    assert screens.story_body(h2)[0] == "대표자가 바뀐 기록이 3번(확실 1번) 있어요."
    assert "지금은 한식집이 영업하고 있어요." in screens.story_body(h2)
    h3 = N(**{**h.__dict__, "operator_info": "unlinked", "open_industry": None})
    assert screens.story_body(h3)[0].startswith("운영자 교체 정보 없음")


def test_open_variants_in_screen():
    t = _clean(_run("가상로 영업중 업종미상 교체"))
    assert "지금도 영업 중인 가게가 있어요" in t and "지금은 중국식집" not in t
    t = _clean(_run("가상로 영업중"))
    assert "지금은 중국식집이 영업하고 있어요" in t and "대표자가 바뀐 기록" not in t
    body = [part for l in t.splitlines() for part in l.split(" · ") if part.startswith("지금은")]
    assert body and not re.search(r"\d{4}|개월", body[0])  # 개업 시점·기간은 쓰지 않는다


def test_floor_open_unlinked_and_building_open():
    t = _clean(_run("가상로 같은층 영업중 교체"))
    assert "같은 층은 가게 3곳이 문을 닫았고, 지금 영업 신고로 운영자 5명이 거쳐 갔어요" in t and "대표자가 바뀐 기록이 4번(확실 2번) 있어요" in t
    t = _clean(_run("가상로 영업중 미연결"))
    assert "운영자 교체 정보 없음(식약처 변경 기록 없음)" in t and "지금은 중국식집이 영업하고 있어요" in t
    t = _clean(_run("가상로 건물 영업중"))
    assert "이 건물에 영업 중인 가게가 있어요" in t and "지금은 중국식집" not in t
    assert "같은 건물은 가게 3곳이 문을 닫았어요" in t


def test_questions_card_and_checklist():
    t = _clean(_run("가상로 1"))
    assert "계약 전에 꼭 물어볼 것 **3가지**" in t
    assert "중개사나 임대인에게 그대로 물어보세요" in t


def test_question1_matches_core_template():
    t = _clean(_run("가상로 교체"))
    assert "업소 3곳이 문을 닫았고, 지금 영업 신고로 운영자가 4번 바뀌었습니다" in t
    assert "바뀐 이유(임대 조건, 건물 문제 등)" in t


# ---- 타임라인 ----
def test_timeline_titles_by_level():
    assert "이 자리를 거쳐 간 가게" in _clean(_run("가상로 1"))
    assert "같은 층을 거쳐 간 가게 (호실 확정 아님)" in _clean(_run("가상로 같은층"))
    assert "같은 건물을 거쳐 간 가게 (층·호실 확정 아님)" in _clean(_run("가상로 건물"))


def test_timeline_rows_and_subtitle():
    t = _clean(_run("가상로 교체 영업중"))
    assert "지난 운영자 4명 중 2명이 1년 안에 넘겼어요 · 서울 중국식 평균 18%" in t
    assert "비슷해요" not in t
    assert "3년 넘게 운영하다 넘겼어요" in t and "1년도 안 되어 넘겼어요" in t and "1~3년 운영하다 넘겼어요" in t
    assert "같은 영업 신고 · 넘김(추정)" in t and "일식 · 폐업" in t
    assert "지금 중국식집이 영업하고 있어요" in t
    assert "2005~2012" in t and "2015~2016" in t and "2016~지금" in t  # 지금 운영자는 시작 연도까지만
    assert screens.SHORT_CAVEAT.replace(chr(92), "") in t
    assert screens.OP_INDUSTRY_NOTE in t and "실제보다 많게 나올 수 있습니다" in t


def test_timeline_without_operators_has_no_caveat():
    t = _clean(_run("가상로 1"))
    assert screens.SHORT_CAVEAT not in t and "지난 운영자" not in t


def test_building_without_scope_caption():
    t = _clean(_run("가상로 건물 영업중"))
    assert "층·호실을 확정하지 못해 운영자 이력은 표시하지 않아요" in t


def test_history_rows_show_current_operator_start_year():
    h = N(entries=(), operator_years=(1997, 2003, 2004, 2019),
          operator_tenures=("ge3y", "lt1y", "ge3y"), operator_sure=(True, False, True),
          open_industry="일식", has_open_business=True, level="building", operator_scope="building")
    rows = screens.history_rows(h)
    assert [(r["start"], r["end"]) for r in rows] == [("1997", "2003"), ("2003", "2004"), ("2004", "2019"), ("2019", "지금")]
    assert [r["industry"] for r in rows] == ["같은 영업 신고"] * 3 + ["일식"]
    assert [screens.year_text(r) for r in rows] == ["1997~2003", "2003~2004", "2004~2019", "2019~지금"]
    assert [r["sentence"] for r in rows] == ["3년 넘게 운영하다 넘겼어요", "1년도 안 되어 넘겼어요",
                                            "3년 넘게 운영하다 넘겼어요", "지금 일식집이 영업하고 있어요"]
    assert [r["badge"] for r in rows] == ["같은 영업 신고", "같은 영업 신고 · 넘김(추정)", "같은 영업 신고", "영업 중"]
    assert [r["short"] for r in rows] == [False, True, False, False]


def test_history_rows_closed_and_unknown_tenure():
    e = N(open_ym="2017-03", close_ym="2017-09", industry="일식", months=5.6)
    h = N(entries=(e,), operator_years=(2001, 2003, 2010), operator_tenures=(None,), operator_sure=(True, True),
          open_industry="카페", has_open_business=True, level="spot", operator_scope="spot")
    rows = screens.history_rows(h)
    closed = [r for r in rows if r["kind"] == "closed"][0]
    assert closed["sentence"] == "6개월 영업하고 문을 닫았어요" and closed["badge"] == "일식 · 폐업" and closed["short"]
    op = [r for r in rows if r["kind"] == "operator"]
    assert op[0]["sentence"] == "운영하다 넘겼어요"
    assert rows[-1]["sentence"] == "지금 카페가 영업하고 있어요"


# ---- 입력 카드 접기 ----
def test_input_collapses_after_success_and_reopens():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert not _has_button(at, "edit_btn")
    _run("가상로 1", at=at)
    assert not at.exception
    assert _has_button(at, "edit_btn") and at.session_state["edit_open"] is False
    assert "노원구 가상로 · 1층 · 30㎡ · 호프·치킨 · 가맹 아님" in _clean(at)  # 한 줄 요약
    assert at.text_input(key="addr_input").value == "가상로 1"  # 숨겨도 위젯 값은 남는다
    at.button(key="edit_btn").click().run()
    assert not at.exception and at.session_state["edit_open"] is True
    assert not _has_button(at, "edit_btn")  # 카드가 펼쳐지면 요약 줄은 사라진다
    assert at.text_input(key="addr_input").value == "가상로 1"
    _run("가상로 1", floor=2, at=at)  # 다시 살펴보면 접힌다
    assert at.session_state["edit_open"] is False and _has_button(at, "edit_btn")


def test_input_stays_open_after_failure():
    at = _run("가상로 못찾음")
    assert not _has_button(at, "edit_btn") and at.session_state["outcome"].status == "geocode_error"
    at = _run("가상로 1", at=at)  # 실패 뒤 성공하면 접힌다
    assert _has_button(at, "edit_btn")
    at.button(key="edit_btn").click().run()
    _run("가상로 못찾음", at=at)  # 성공 뒤 조건을 바꿨다가 실패해도 화면이 멈추지 않고 카드가 열려 있다
    assert not at.exception and not _has_button(at, "edit_btn")


# ---- 판정 단위·면적 안내 ----
def test_area_mismatch_notice_and_button():
    at = _run("가상로 같은층")
    md = [m.value for m in at.markdown]
    assert any("입력한 30㎡와 이 층 기록 면적이 달라요" in m for m in md)
    assert at.button(key="reanalyze_0").label == "40㎡"
    assert any("계약서·건축물대장 면적으로 확인해 주세요" in c.value for c in at.caption)
    assert at.button(key="reanalyze_1").label == "58.2㎡"
    at.button(key="reanalyze_1").click().run()
    assert not at.exception
    assert at.number_input(key="area_input").value == 58.2
    assert at.session_state["outcome"].result.query.area == 58.2
    assert not any("이 층 기록 면적이 달라요" in m.value for m in at.markdown)  # 이제 ±15% 안
    assert _has_button(at, "edit_btn")  # 다시 분석 뒤에도 접힌 상태


def test_area_notice_hidden_when_close_or_not_floor():
    gone = lambda at: not any("이 층 기록 면적이 달라요" in m.value for m in at.markdown)
    assert gone(_run("가상로 같은층", area=41.0)) and gone(_run("가상로 1"))


def test_auto_area_resets_on_new_address():
    at = _run("가상로 같은층")
    at.button(key="reanalyze_1").click().run()
    assert at.number_input(key="area_input").value == 58.2
    at.text_input(key="addr_input").set_value("가상로 1")
    at.button(key="submit_btn").click().run()
    assert not at.exception
    assert at.number_input(key="area_input").value == 30.0
    assert at.session_state["outcome"].result.query.area == 30.0
    assert any("기본값 30㎡로 분석했어요" in c.value for c in at.caption)


def test_typed_area_kept_on_new_address():
    at = _run("가상로 같은층")
    at.button(key="reanalyze_1").click().run()
    at.text_input(key="addr_input").set_value("가상로 1")
    at.number_input(key="area_input").set_value(45.0)
    at.button(key="submit_btn").click().run()
    assert at.session_state["outcome"].result.query.area == 45.0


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


def test_css_key_selectors_and_no_web_fonts():
    from app import style
    css = style.CSS
    assert ".st-key-inputcard_hidden { display: none" in css  # 접힌 입력 카드는 그려 두고 숨김
    assert "max-width: 880px" in css and "#F6F9FC" in css and "#1E5F8A" in css
    assert "Pretendard" not in css and "fonts.googleapis" not in css and "@import" not in css
    assert "border-radius: 16px" in css
    assert "tlrow_" in css and "::before" in css  # 세로선·점
    for dead in ("st-key-banner", "opc_", "tlarrow_", "gradebig_", "qnum_"):
        assert dead not in css
    src = (pathlib.Path(__file__).resolve().parents[2] / "app" / "screens.py").read_text(encoding="utf-8")
    assert 'key="inputcard_hidden" if collapsed else "inputcard"' in src


def test_fact_tiles():
    from types import SimpleNamespace as N
    E = lambda m: N(months=m)
    h = N(level="spot", operator_years=(1997, 2003, 2004, 2006, 2011, 2019), n_operator_changes=5,
          operator_tenures=("ge3y", "lt1y", "1to3y", "ge3y", "ge3y"), operator_short_share=0.27,
          entries=(), n_closed=0, mean_months=None)
    t = screens.fact_tiles(h)
    assert t[0][:3] == ("6명", "지금 영업 신고의 운영자", "1997년부터")
    assert t[1] == ("1명", "1년 안에 넘긴 운영자", "지난 5명 중 · 서울 평균 27%", True)
    assert t[2][:2] == ("0곳", "문 닫은 가게")
    h2 = N(level="floor", operator_years=None, n_operator_changes=None, operator_tenures=None,
           entries=(E(6), E(30), E(9)), n_closed=3, mean_months=15.0)
    t2 = screens.fact_tiles(h2)
    assert t2[0][0] == "-" and t2[1][:3] == ("2곳", "1년 안에 닫은 가게", "폐업 3곳 중")
    assert t2[2] == ("3곳", "같은 층에서 문 닫은 가게", "평균 15.0개월 영업", False)


# ---- 보기 전환(시연)·시연 모드·매출 패널 ----
def _set_view(at, tier=None, demo=None):
    if tier is not None:
        at.segmented_control(key="view_tier").set_value(tier)
    if demo is not None:
        at.toggle(key="demo_mode").set_value(demo)
    at.run()
    assert not at.exception
    return at


def test_settings_defaults_and_labels():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert at.segmented_control(key="view_tier").value == "회원"
    assert at.segmented_control(key="view_tier").label == "보기 전환(시연)"
    assert at.toggle(key="demo_mode").value is False
    t = _clean(at)
    assert "로그인" not in t and "회원 전용" not in t


def test_guest_hides_details_and_shows_lock_card():
    at = _run("가상로 교체 영업중")
    member = _clean(at)
    _set_view(at, tier="비회원")
    g = _clean(at)
    assert at.session_state["outcome"].result.tier == "guest"
    assert "이 자리를 거쳐 간 가게" not in g and "더 알아보기" not in g and "매출 참고(보조)" not in g
    assert "회원이면 볼 수 있어요" in g
    for item in screens.LOCK_ITEMS:
        assert item in g
    assert len(at.get("vega_lite_chart")) == 0 and len(at.get("download_button")) == 0
    assert "1가지" not in g and "계약 전에 꼭 물어볼 것" in g
    assert "전체 질문은 회원 보기에서 볼 수 있어요" in g
    assert "대표자가 바뀐 기록이 4번 있어요" in g and "확실" not in g
    assert "계약 전에 꼭 물어볼 것 **3가지**" in member
    assert "로그인" not in g and "회원 전용" not in g
    # 숫자·등급은 회원과 같다
    for s in ("2,039곳", "28.0%", "참고 등급: 높음", "이 조건이면 10곳 중 3곳이 2년 안에"):
        assert s in member and s in g
    _set_view(at, tier="회원")  # 다시 회원
    m2 = _clean(at)
    assert "이 자리를 거쳐 간 가게" in m2 and "회원이면 볼 수 있어요" not in m2 and "매출 참고(보조)" in m2


def test_guest_tile_placeholder_when_entries_hidden():
    at = _set_view(_run("가상로 1"), tier="비회원")
    g = _clean(at)
    assert "회원 보기" in g and "1년 안에 닫은 가게" in g
    t = screens.fact_tiles(N(level="spot", operator_years=None, n_operator_changes=None, operator_tenures=None,
                             entries=None, n_closed=3, mean_months=8.4))
    assert t[1] == ("-", "1년 안에 닫은 가게", "회원 보기", False)


def test_toggle_reanalyzes_with_last_input_only(monkeypatch):
    calls = []
    orig = backend_adapter.analyze

    def spy(raw, tier="member", demo_mode=False):
        calls.append((raw["address"], tier, demo_mode))
        return orig(raw, tier=tier, demo_mode=demo_mode)

    monkeypatch.setattr(backend_adapter, "analyze", spy)
    at = _run("가상로 1")
    assert calls == [("가상로 1", "member", False)]
    _set_view(at, tier="비회원")
    _set_view(at, demo=True)
    assert calls[1:] == [("가상로 1", "guest", False), ("가상로 1", "guest", True)]
    _set_view(at)  # 값이 같으면 다시 분석하지 않는다
    assert len(calls) == 3
    # 보관하는 것은 apply_tier 이후 결과 하나와 마지막 입력뿐
    from app.fake_result import SiteResult
    assert at.session_state["outcome"].result.tier == "guest"
    assert at.session_state["last_raw"]["address"] == "가상로 1"
    assert not any(isinstance(v, SiteResult) for v in at.session_state.filtered_state.values())


def test_toggle_failure_drops_old_outcome(monkeypatch):
    at = _run("가상로 1")
    assert at.session_state["outcome"].result is not None
    orig = backend_adapter.analyze

    def failing(raw, tier="member", demo_mode=False):
        o = orig(raw, tier=tier, demo_mode=demo_mode)
        return dataclasses.replace(o, status="error", result=None, report=None)

    monkeypatch.setattr(backend_adapter, "analyze", failing)
    _set_view(at, demo=True)
    assert not at.exception
    assert "outcome" not in at.session_state
    assert any("분석을 다시 눌러" in w.value for w in at.warning)


def test_toggle_before_analysis_does_not_crash():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    _set_view(at, tier="비회원", demo=True)
    assert "outcome" not in at.session_state
    at = _run("가상로 1", at=at)  # 설정이 이미 비회원·시연이면 그대로 분석
    assert at.session_state["outcome"].result.tier == "guest"


def test_demo_mode_summary_has_no_lot_number():
    at = _run("서울특별시 노원구 가상로 123-4 가상1동")
    _set_view(at, demo=True)
    t = _clean(at)
    assert "노원구 가상로 · 1층 · 30㎡ · 호프·치킨 · 가맹 아님" in t
    assert "123-4" not in t and "가상1동" not in t
    at.session_state["addr_input"] = "다른 주소 9-9"
    at.run()
    w = [x.value for x in at.warning if "주소가 바뀌었습니다" in x.value]
    assert w and "이전 주소의 결과" in w[0] and "123-4" not in w[0]


def test_demo_mode_sales_sentence_uses_gu():
    at = _set_view(_run("가상로 1"), demo=True)
    t = _clean(at)
    assert "이 동 · 호프·치킨 · 가게 한 곳 한 달 평균" in t and "가상1동" not in t
    t2 = _clean(_set_view(at, demo=False))
    assert "가상1동 · 호프·치킨 · 가게 한 곳 한 달 평균" in t2


def test_sales_panel_ok_and_none():
    t = _clean(_run("가상로 1"))
    assert "매출 참고(보조)" in t and "동네·업종 평균 · 영업 중 점포 기준 · 수익 아님" in t
    assert "약 3,860만 원" in t and "가게 한 곳 한 달 평균 · 10곳 기준 · 2025년 3분기~2026년 2분기" in t and t.count("3,860만") == 1
    assert "추정이며 수익이 아닙니다" in t
    t = _clean(_run("가상로 매출없음"))
    assert "매출 참고(보조)" in t and "매출 참고 자료가 없습니다" in t and "만 원" not in t
    # 부분 실패(sales None)는 기존 안내만
    t = _clean(_run("가상로 부분실패"))
    assert "매출 참고(보조)" not in t and "매출 참고를 불러오지 못했습니다" in t


def test_sales_big_number_rounding():
    assert screens.sales_big(N(status="ok", monthly_sales_per_store=38_600_000.0)) == "한 달 약 3,860만 원"
    assert screens.sales_big(N(status="ok", monthly_sales_per_store=12_345_000.0)) == "한 달 약 1,235만 원"
    assert screens.sales_big(N(status="no_sales", monthly_sales_per_store=None)) is None
    assert screens.sales_big(N(status="ok", monthly_sales_per_store=None)) is None


def test_sales_card_css_and_margin_rule():
    from app import style
    for k in ("sales_card", "lock_card", "sales_big", "lock_head"):
        assert f"st-key-{k}" in style.CSS
    assert ".st-key-sales_big [data-testid=\"stMarkdownContainer\"]" in style.CSS


def test_year_text_demo_uses_order():
    rows = [{"kind": "operator", "start": "1997", "end": "2003"}, {"kind": "now", "start": "2019", "end": "지금"}]
    assert [screens.year_text(r, True, i + 1) for i, r in enumerate(rows)] == ["1번째", "지금"]
    assert screens.year_text(rows[1]) == "2019~지금"


def test_demo_hides_years_in_title_and_tiles():
    h = N(entries=(), n_closed=0, operator_years=(1997, 2003, 2019), operator_tenures=("ge3y", "lt1y"),
          operator_sure=(True, True), n_operator_changes=2, open_industry="일식", has_open_business=True,
          level="spot", mean_months=None, operator_short_share=0.27)
    assert "년" not in screens.fact_tiles(h, demo=True)[0][2]
    assert "1997" not in screens.story_title(h, demo=True)


def test_floor_from_choice_and_label():
    f = screens.floor_from_choice
    assert f("1층", 4) == 1 and f("지하 1층", 4) == -1 and f("지하 2층 이하", 3) == -3 and f("지하 2층 이하", None) == -2 and f("지하 2층 이하", 9) == -3
    assert f("4층 이상", 7) == 7 and f("4층 이상", 99) == 20 and f(None, 4) == 1
    assert screens.floor_label(-1) == "지하 1층" and screens.floor_label(3) == "3층"


def test_floor_mismatch_only_for_building():
    q = N(floor=5)
    b = N(level="building", building_floors=(-1, 1, 2))
    assert screens.floor_mismatch(N(history=b, query=q)) == (-1, 1, 2)
    assert screens.floor_mismatch(N(history=b, query=N(floor=1))) == ()
    assert screens.floor_mismatch(N(history=N(level="spot", building_floors=None), query=q)) == ()


def test_open_list_when_several_open_businesses():
    t = _clean(_run("가상로 여러가게"))
    assert "같은 층 영업 중 가게 3곳" in t and "계약서 면적으로 확인" in t
    assert "21㎡ 분식 · 교체 정보 없음" in t and "33㎡ 한식 · 운영자 교체 2번" in t and "58.5㎡ 카페 · 운영자 교체 없음" in t
    g = _clean(_set_view(_run("가상로 여러가게"), tier="비회원"))
    assert "33㎡ 한식" not in g  # 비회원은 목록 없음


def test_year_text_same_year():
    from app.screens import year_text
    assert year_text({"kind": "op", "start": "2011", "end": "2011"}) == "2011년 안"
    assert year_text({"kind": "op", "start": "2011", "end": "2015"}) == "2011~2015"


def test_map_pick_demo_message_has_no_address(fake_map):
    at = AppTest.from_function(_picker_script, default_timeout=30)
    at.session_state["demo_mode"] = True
    at.run()
    fake_map["value"] = {"lat": 37.55, "lng": 127.0, "n": 1}
    at.run()
    assert not at.exception
    msgs = [s.value for s in at.success]
    assert msgs and all("가상로" not in m and "선택한 주소" not in m for m in msgs)
    assert any("선택한 위치의 주소를 주소 칸에 입력했어요" in m for m in msgs)


def test_operator_count_caption_member_and_guest():
    note = screens.OPERATOR_COUNT_NOTE
    member = _run("가상로 교체")
    assert note in _clean(member)
    assert note in _clean(_set_view(member, tier="비회원"))
    assert note not in _clean(_run("가상로 1"))  # 운영자 수가 없으면 안 보인다


def test_operator_count_caption_in_open_list():
    t = _clean(_run("가상로 여러가게"))
    assert screens.OPERATOR_COUNT_NOTE in t and "양도(권리금 거래)" not in t
    assert "대표자 변경(양도·상속·법인 대표 변경 포함)" in t


def test_question_caveat_fixed():
    for at in (_run("가상로 1"), _set_view(_run("가상로 1"), tier="비회원")):
        assert screens.QUESTION_CAVEAT in _text(at)
    assert "개인 사정은 묻지 않아요" in screens.QUESTION_CAVEAT


def test_trdar_unavailable_soft_info():
    at = _run("가상로 상권없음")
    assert not at.exception
    assert any("동네 평균으로 보여 드려요" in i.value for i in at.info)
    assert not any("동네 평균으로 보여 드려요" in w.value for w in at.warning)
    assert "같은 조건" in _text(at)  # 결과 화면은 그대로


def test_timing_labels_match_cohort_edges():
    assert screens.TIMING_LABELS[0] == "1~6개월" and len(screens.TIMING_LABELS) == 6


def test_area_mismatch_float_boundary():
    h = N(level="floor", floor_areas=(115.0,))
    assert screens.area_mismatch(N(history=h, query=N(area=100.0))) == ()


def test_guest_open_list_tile_says_member_view():
    h_guest = N(level="floor", operator_years=None, n_operator_changes=None, operator_tenures=None,
                n_open=3, open_businesses=None, entries=None, n_closed=1, mean_months=10.0)
    assert screens.fact_tiles(h_guest)[0] == ("3곳", "지금 영업 중인 가게", "회원 보기", False)
    h_member = N(level="floor", operator_years=None, n_operator_changes=None, operator_tenures=None,
                 n_open=3, open_businesses=(N(area=33.0, industry="한식", n_changes=1),),
                 entries=(), n_closed=1, mean_months=10.0)
    assert screens.fact_tiles(h_member)[0] == ("3곳", "지금 영업 중인 가게", "가게별 교체는 아래", False)


def test_map_msg_hides_address_when_demo_toggled_later(fake_map):
    at = AppTest.from_function(_picker_script, default_timeout=30).run()
    fake_map["value"] = {"lat": 37.55, "lng": 127.0, "n": 1}
    at.run()
    assert any("가상로" in s.value for s in at.success)
    at.session_state["demo_mode"] = True
    at.run()
    msgs = [s.value for s in at.success]
    assert msgs and all("가상로" not in m for m in msgs) and screens.MAP_OK_DEMO in msgs


def test_narrow_width_css_rule():
    from app import style
    assert "@media (max-width: 640px)" in style.CSS and "flex-wrap: wrap !important" in style.CSS


def test_no_floor_note_unit():
    h = N(no_floor_closed=9, no_floor_closed_before_2010=7)
    t = screens.no_floor_note(h)
    assert "층 정보가 없는 폐업 기록 9곳(그중 2010년 이전 개업 7곳)은" in t
    assert "<" not in t
    assert "(그중" not in screens.no_floor_note(N(no_floor_closed=9, no_floor_closed_before_2010=None))
    assert "(그중" not in screens.no_floor_note(N(no_floor_closed=9, no_floor_closed_before_2010=0))
    assert screens.no_floor_note(N(no_floor_closed=None)) == ""
    assert screens.no_floor_note(N(no_floor_closed=0)) == ""
    assert screens.no_floor_note(N()) == ""


def test_no_floor_note_screen():
    t = _clean(_run("가상로 건물"))
    assert "층 정보가 없는 폐업 기록 9곳(그중 2010년 이전 개업 7곳)은 호실·층 수에 넣지 않았어요" in t
    assert "층 정보가 없는 폐업 기록" not in _clean(_run("가상로 1"))


def test_demo_mode_hides_map_and_freeform(fake_map):
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    at.toggle(key="map_on").set_value(True).run()
    assert len(fake_map["calls"]) == 1
    assert any(e.label == "문장으로 입력하기 (선택)" for e in at.expander)
    n = len(fake_map["calls"])
    _set_view(at, demo=True)
    assert len(fake_map["calls"]) == n  # 지도 다시 그리지 않음
    assert not any(t.key == "map_on" for t in at.toggle)
    assert at.session_state["map_on"] is False and "map_marker" not in at.session_state
    assert not any(e.label == "문장으로 입력하기 (선택)" for e in at.expander)
    assert any(t.key == "addr_input" for t in at.text_input)  # 주소 입력은 유지
    _set_view(at, demo=False)  # 끄면 지도는 닫힌 채 토글이 돌아온다
    assert at.toggle(key="map_on").value is False


def test_demo_mode_open_list_count_only():
    at = _run("가상로 여러가게")
    d = _clean(_set_view(at, demo=True))
    assert "같은 층에 영업 중인 가게가 3곳 있어요." in d
    assert "33㎡ 한식" not in d and "운영자 교체 2번" not in d and "58.5㎡" not in d


def test_no_env_var_names_in_user_text():
    import inspect
    texts = list(screens.GEO_ERR.values()) + [screens.NO_JS_KEY_MSG, screens.FF_NOTICE]
    assert not any("KAKAO_" in s or "GROQ_" in s or "_KEY" in s for s in texts)
    assert screens.GEO_ERR["no_key"] == "주소 검색 키 설정을 확인해 주세요."
    assert "KAKAO_" not in inspect.getsource(screens) and "GROQ_" not in inspect.getsource(screens)


def test_question_caveat_not_rendered_as_card():
    from core.pipeline import HISTORY_CAVEAT, QUESTIONS_CAVEAT
    at = _run("가상로 여러가게")
    t = _clean(at)
    assert QUESTIONS_CAVEAT not in t and HISTORY_CAVEAT not in t
    assert screens.QUESTION_CAVEAT in t


def test_industry_chart_small_n_says_3_below():
    rows = [N(industry="카페", n=2, rate_2y=None, is_mine=True, ci_lo=None, ci_hi=None),
            N(industry="한식", n=10, rate_2y=None, is_mine=False, ci_lo=None, ci_hi=None)]
    spec = screens.by_industry_chart(rows).to_dict()
    labels = [r["라벨"] for ds in spec["datasets"].values() for r in ds]
    assert any(x.startswith("3곳 미만") for x in labels) and any(x.startswith("표본 부족") for x in labels)
