"""화면 조각. unsafe_allow_html 은 쓰지 않고 모든 문자열은 escape 한다."""
from __future__ import annotations

import logging
import math
import re
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from core.pipeline import HISTORY_CAVEAT, QUESTIONS_CAVEAT, sure_note  # 화면·리포트 공통 규칙(단일 구현)

SEOUL_URL = "https://golmok.seoul.go.kr"
INDUSTRIES = ("한식", "분식", "경양식", "일식", "중국식", "호프·치킨", "카페")
GRADE_LABEL = {"low": "낮음", "mid": "보통", "high": "높음"}
INDUSTRY_ICON = {"한식": "🍚", "분식": "🍢", "경양식": "🍝", "일식": "🍣", "중국식": "🥟", "호프·치킨": "🍗", "카페": "☕"}
# 12/23: 하늘색 #8DCDF2 은 면(막대·배경)에만, 선·글자는 흰 배경 대비 4.5:1 이상인 진한 파랑.
SKY = "#8DCDF2"
CHART_COLOR = "#3A7FA8"
PRIMARY = "#1E5F8A"
LEVEL_LABEL = {"spot": "이 호실 기준", "floor": "같은 층 기준 (호실 확정 아님)",
               "building": "같은 건물 기준 (층·호실 확정 아님)", "none": "기록 없음"}
AREA_TOL = 0.15
AREA_DEFAULT = 30.0
# 12/23: 층은 버튼으로. 데이터상 1층 69%, 지하 1층 13.5%, 2층 11.3%, 3층 2.0%, 4층 이상 2.6%.
# '지하 2층 이하'는 -2로 묶고, '4층 이상'은 별도 숫자 칸(4~FLOOR_HIGH_MAX)에서 층을 받는다.
FLOOR_CHOICES = ("지하 2층 이하", "지하 1층", "1층", "2층", "3층", "4층 이상")
FLOOR_VALUE = {"지하 2층 이하": -2, "지하 1층": -1, "1층": 1, "2층": 2, "3층": 3}
FLOOR_HIGH_MAX = 20
FLOOR_BASEMENT_MAX = 3  # core.validate.check_floor 가 받는 가장 깊은 지하(-3)
UNLINKED_NOTE = "운영자 교체 정보 없음(식약처 변경 기록 없음)"
OPERATOR_NOTE = ("운영자 교체는 영업 신고의 대표자 변경(양도·상속·법인 대표 변경 포함)이며, 장사가 잘돼서 넘긴 경우와 "
                 "어려워서 넘긴 경우를 구분하지 못합니다. 실제보다 많게 나올 수 있습니다.")
OPERATOR_COUNT_NOTE = "운영자 수는 법인 대표 변경까지 세어 실제보다 많을 수 있어요."
QUESTION_CAVEAT = "앞 가게 운영자의 매출·빚·건강 같은 개인 사정은 묻지 않아요. 상대가 답하지 않을 수 있어요."
MAP_OK_DEMO = "선택한 위치의 주소를 주소 칸에 입력했어요. 층·면적·업종을 확인하고 살펴보기를 누르세요."
SOFT_ERR = {"trdar_unavailable": "상권 매출 표를 불러오지 못해 동네 평균으로 보여 드려요."}
MAP_NOTICE = "지도를 움직이거나 클릭하면 보는 위치가 카카오로 전송됩니다."
SEOUL_CENTER = (37.5665, 126.9780)
DIVERGENCE_CHIP = " · 실제 기록과 다른 이유 보기"  # 12/23: 칩이 버튼처럼 보여 실제로 누르면 이유가 열리게(popover)
DIVERGENCE_NOTE = ("등급은 자치구·면적·층·가맹까지 반영한 모델 추정이라 같은 조건 실제 기록과 다를 수 있습니다. "
                   "판단은 실제 기록을 먼저 보세요.")

TIMING_LABELS = ["1~6개월", "6~12개월", "12~18개월", "18~24개월", "24~30개월", "30~36개월"]


def survival_chart(df: pd.DataFrame) -> alt.LayerChart:
    """Survival share from opening (0년 = 100%), y fixed to 0~100%, values labelled."""
    base = alt.Chart(df).encode(
        x=alt.X("개업 후:N", sort=list(df["개업 후"]), title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("생존 비율:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%", tickCount=5), title=None),
        tooltip=["개업 후", alt.Tooltip("생존 비율:Q", format=".1%")],
    )
    line = base.mark_line(point=alt.OverlayMarkDef(size=60, color=CHART_COLOR), color=CHART_COLOR, strokeWidth=2)
    text = base.mark_text(dy=-12, fontSize=12, color="#1B2433").encode(text=alt.Text("생존 비율:Q", format=".0%"))
    return (line + text).properties(height=260)


def timing_chart(df: pd.DataFrame) -> alt.LayerChart:
    """Closure share per 6-month bin, bins kept in time order, values labelled."""
    base = alt.Chart(df).encode(
        x=alt.X("시기:N", sort=list(df["시기"]), title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("폐업 비율:Q", axis=alt.Axis(format="%", tickCount=4), title=None),
        tooltip=["시기", alt.Tooltip("폐업 비율:Q", format=".1%")],
    )
    bars = base.mark_bar(color=SKY, stroke=CHART_COLOR, strokeWidth=1, cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=36)
    text = base.mark_text(dy=-8, fontSize=12, color="#1B2433").encode(text=alt.Text("폐업 비율:Q", format=".1%"))
    return (bars + text).properties(height=240)


_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~$&])")


def esc(text) -> str:
    """마크다운·HTML 특수문자 escape."""
    return _MD_SPECIAL.sub(r"\\\1", str(text))


INPUT_ERR = {
    "address_empty": "주소를 입력해 주세요.",
    "address_too_long": "주소는 100자 이하로 입력해 주세요.",
    "floor_out_of_range": "층은 지하 3층부터 20층까지 고를 수 있어요.",
    "area_out_of_range": "면적은 5~1,000㎡ 사이로 입력해 주세요.",
    "unknown_industry": "지원하는 업종 7개 중에서 골라 주세요.",
    "bad_franchise": "가맹 여부를 예/아니오로 골라 주세요.",
    "bad_tier": "보기 설정 값이 올바르지 않습니다.",
}
GEO_ERR = {
    "not_found": "주소를 찾지 못했습니다. 도로명(예: 가상로 12) 또는 지번(예: 상계동 123-4)으로 다시 입력해 주세요.",
    "outside_seoul": "서울 밖 주소입니다. 이 서비스는 서울의 음식점·카페만 지원합니다.",
    "timeout": "주소 검색이 지연되고 있습니다. 잠시 뒤 다시 시도해 주세요.",
    "quota": "주소 검색 이용 한도에 도달했습니다. 잠시 뒤 다시 시도해 주세요.",
    "error": "주소 검색 중 문제가 생겼습니다. 잠시 뒤 다시 시도해 주세요.",
    "no_key": "주소 검색 키 설정을 확인해 주세요.",
    "invalid_coord": "지도에서 위치를 다시 골라 주세요.",
    "auth": "주소 검색 키 설정을 확인해 주세요.",
}
PARTIAL_ERR = {
    "model_load_failed": "위험 등급을 불러오지 못했습니다.",
    "risk_failed": "위험 등급을 불러오지 못했습니다.",
    "cohort_missing": "같은 조건 실제 기록이 없습니다.",
    "sales_unmapped": "매출 참고를 불러오지 못했습니다.",
    "sales_error": "매출 참고를 불러오지 못했습니다.",
    "sales_load_failed": "매출 참고를 불러오지 못했습니다.",
    "cohort_failed": "같은 조건 실제 기록을 불러오지 못했습니다.",
    "history_failed": "호실 이력을 불러오지 못했습니다.",
}
FEATURE_LABEL = {"industry": "업종", "gu": "자치구", "area": "면적", "floor": "층", "franchise": "가맹 여부"}


SEOUL_BOX = {"south": 37.41, "north": 37.72, "west": 126.76, "east": 127.19}
MAP_HEIGHT = 300
MAP_LEVEL_SEARCHED = 4
MAP_LEVEL_DEFAULT = 8
NO_JS_KEY_MSG = "지도를 사용할 수 없습니다. 주소를 직접 입력해 분석할 수 있습니다."
_MAP_COMPONENT = None


def in_seoul(lat, lng) -> bool:
    """서울 경계 박스 안의 유한한 숫자 좌표인가 (bool·문자열·None 은 거부)."""
    for v in (lat, lng):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            return False
    b = SEOUL_BOX
    return b["south"] <= lat <= b["north"] and b["west"] <= lng <= b["east"]


def _pair(p):
    """(lat, lng) 숫자 쌍이면 list[float], 아니면 None."""
    try:
        la, ln = p
    except (TypeError, ValueError):
        return None
    if in_seoul(la, ln):
        return [float(la), float(ln)]
    return None


def map_args(js_key, center, marker) -> dict:
    """컴포넌트에 넘기는 값. 숫자·키만 (주소 문자열·상호 없음)."""
    c = _pair(center) if center else None
    m = _pair(marker) if marker else None
    return {
        "js_key": js_key,
        "center": c or list(SEOUL_CENTER),
        "level": MAP_LEVEL_SEARCHED if (c or m) else MAP_LEVEL_DEFAULT,
        "marker": m,
        "bounds": dict(SEOUL_BOX),
        "height": MAP_HEIGHT,
    }


def _map_component(**kwargs):
    """커스텀 컴포넌트 호출 (테스트에서 이 함수를 바꿔 끼운다)."""
    global _MAP_COMPONENT
    if _MAP_COMPONENT is None:
        import streamlit.components.v1 as components
        _MAP_COMPONENT = components.declare_component(
            "kakao_map", path=str(Path(__file__).resolve().parent / "kakao_map"))
    return _MAP_COMPONENT(**kwargs, key="kakao_map", default=None)


def remember_location(outcome) -> None:
    """분석 성공 뒤 지도 중심·마커용 좌표만 UI 상태에 둔다 (전체 결과·주소 문자열은 두지 않음)."""
    loc = getattr(getattr(outcome, "result", None), "location", None)
    pt = _pair((getattr(loc, "lat", None), getattr(loc, "lng", None)))
    if pt:
        st.session_state["map_center"] = tuple(pt)
        st.session_state["map_marker"] = tuple(pt)


def apply_map_click(lat: float, lng: float) -> bool:
    """지도 클릭 -> 주소 칸 채우기. 분석은 하지 않는다. 주소 칸 위젯보다 먼저 불러야 한다."""
    from app import backend_adapter
    res = backend_adapter.pick_point(lat, lng)
    if res.status == "ok":
        st.session_state["addr_input"] = res.address
        st.session_state["form_gen"] = st.session_state.get("form_gen", 0) + 1
        st.session_state["map_marker"] = (float(lat), float(lng))
        st.session_state["map_msg"] = (
            "ok", MAP_OK_DEMO if _demo() else
            f"선택한 주소: {esc(res.address)} → 주소 칸에 입력했습니다. 층·면적·업종을 확인하고 분석을 누르세요.")
        return True
    st.session_state["map_msg"] = ("warn", GEO_ERR.get(res.code, GEO_ERR["error"]))
    return False


def handle_map_value(value) -> bool:
    """컴포넌트가 돌려준 클릭 값 처리. 주소 칸을 채웠으면 True.

    같은 값(lat, lng, n)은 한 번만 처리하고, 서울 밖·숫자 아닌 값은 무시한다.
    """
    if not isinstance(value, dict):
        return False
    lat, lng = value.get("lat"), value.get("lng")
    sig = (lat, lng, value.get("n"))
    if sig == st.session_state.get("map_last"):
        return False
    st.session_state["map_last"] = sig
    if not in_seoul(lat, lng):
        st.session_state["map_msg"] = ("warn", GEO_ERR["outside_seoul"])
        return False
    return apply_map_click(float(lat), float(lng))


def render_map_picker() -> None:
    """본문 위쪽 카카오맵. 클릭 좌표 -> 주소 칸. 키가 없거나 준비 안 됐으면 안내만."""
    from app import backend_adapter
    if not backend_adapter.MAP_AVAILABLE:
        st.info("지도 위치 선택은 준비 중입니다. 주소를 직접 입력해 주세요.")
        return
    key = backend_adapter.get_map_js_key()
    if not key:
        st.info(NO_JS_KEY_MSG)
        return
    st.caption(MAP_NOTICE)
    args = map_args(key, st.session_state.get("map_center"), st.session_state.get("map_marker"))
    try:
        value = _map_component(**args)
    except Exception:
        st.info("지도를 표시하지 못했습니다. 주소를 직접 입력해 주세요.")
        return
    if handle_map_value(value):
        st.rerun()
    msg = st.session_state.get("map_msg")
    if msg:
        text = MAP_OK_DEMO if (msg[0] == "ok" and _demo()) else msg[1]
        (st.success if msg[0] == "ok" else st.warning)(text)


def render_input_card(collapsed: bool) -> dict | None:
    """입력 카드. 분석 성공 뒤에는 숨기지만 그려 두어 위젯 값이 남게 한다.

    지도는 주소 칸보다 먼저 그려야 클릭 결과를 칸에 채울 수 있다. 숨긴 동안에는 지도를 부르지 않는다.
    """
    with st.container(key="inputcard_hidden" if collapsed else "inputcard"):
        if _demo():  # 시연 모드: 지도·문장 입력 숨김, 열려 있던 지도는 닫고 마커도 지움
            st.session_state["map_on"] = False
            for k in ("map_center", "map_marker", "map_msg", "map_last"):
                st.session_state.pop(k, None)
            return render_form()
        if not collapsed:
            render_freeform()
        if _map_usable():
            if st.toggle("지도에서 위치 고르기", key="map_on") and not collapsed:
                render_map_picker()
        elif not collapsed:
            render_map_picker()  # 지도를 쓸 수 없다는 안내 문구만 나온다
        return render_form()


FF_NOTICE = ("입력한 문장(주소 포함)은 Groq(미국 회사 서버)로 보내져 폼 채우기에만 쓰여요. "
             "이 앱은 저장하지 않고, 이 앱이 쓰는 Groq 계정은 보관하지 않도록(Zero Data Retention) 설정했어요. "
             "이름·전화번호는 쓰지 마세요.")
FF_FAIL = "지금은 문장 입력을 쓸 수 없어요. 아래에 직접 입력해 주세요."
FF_EMPTY = "문장에서 채울 값을 찾지 못했어요. 아래에 직접 입력해 주세요."
FF_CODE_MSG = {"empty": "문장을 입력해 주세요.", "too_long": "문장은 200자 이하로 입력해 주세요."}
FF_DONE = "채운 값을 확인하고 살펴보기를 눌러 주세요."


def _floor_widget_values(f: int) -> tuple[str, int | None]:
    """층 정수 -> (층 버튼 라벨, 숫자 칸 값). 숫자 칸은 4층 이상(층)·지하 2층 이하(깊이), 나머지는 None."""
    if f <= -2:
        return "지하 2층 이하", min(abs(int(f)), FLOOR_BASEMENT_MAX)
    if f >= 4:
        return "4층 이상", min(int(f), FLOOR_HIGH_MAX)
    return floor_label(f), None


def fill_form_from_text() -> None:
    """'폼 채우기' 처리. 폼 위젯 session_state 만 바꾼다 (위젯이 그려지기 전이라 가능). 문장은 남기지 않는다."""
    from app import backend_adapter
    res = backend_adapter.fill_from_text(st.session_state.get("ff_text", ""))
    if res.status != "ok" or res.fill is None:
        msg = FF_CODE_MSG.get(res.code, FF_FAIL)
        st.session_state["ff_msg"] = ("warn", [msg])
        return
    f = res.fill
    if all(getattr(f, k, None) is None for k in ("address", "floor", "area", "industry", "franchise")):
        st.session_state["ff_msg"] = ("warn", [FF_EMPTY])
        return
    # 12/23 결정: 문장에 없는 칸은 비운다 (앞 문장의 주소가 남아 엉뚱한 곳을 분석하지 않게)
    st.session_state["addr_input"] = "" if f.address is None else str(f.address)
    st.session_state["form_gen"] = st.session_state.get("form_gen", 0) + 1
    if f.floor is None:
        st.session_state["floor_pill"] = None
    else:
        _set_floor_state(int(f.floor))
    st.session_state.pop("area_pending", None)
    st.session_state.pop("area_auto", None)
    st.session_state["area_input"] = None if f.area is None else min(max(float(f.area), 5.0), 1000.0)
    st.session_state["industry_pill"] = f.industry if f.industry in INDUSTRIES else None
    st.session_state["franchise_btn"] = None if f.franchise is None else ("예" if f.franchise else "아니오")
    st.session_state["ff_msg"] = ("ok", [str(n) for n in (f.notes or ())])


def render_freeform() -> None:
    """입력 카드 맨 위 '문장으로 입력하기'. 쓸 수 없으면 그리지 않는다."""
    from app import backend_adapter
    if not backend_adapter.freeform_available():
        return
    with st.expander("문장으로 입력하기 (선택)", expanded=False):
        with st.form("ff_form", border=False):
            st.text_area("문장", max_chars=200, key="ff_text", label_visibility="collapsed", height=80,
                         placeholder="예: 가상로 12 1층 20평 일식집, 개인 가게")
            st.caption(FF_NOTICE)
            filled = st.form_submit_button("폼 채우기", key="ff_btn")
        if filled:  # 아래 폼 위젯은 아직 안 그려졌으므로 같은 실행에서 값을 넣을 수 있다
            with st.spinner("문장을 읽는 중이에요…"):
                fill_form_from_text()
        msg = st.session_state.get("ff_msg")
        if msg:
            kind, lines = msg
            for line in lines:
                st.caption(esc(line)) if kind == "ok" else st.warning(line)
            if kind == "ok":
                st.caption(FF_DONE)


def _map_usable() -> bool:
    from app import backend_adapter
    return bool(backend_adapter.MAP_AVAILABLE and backend_adapter.get_map_js_key())


LOGO_PATH = Path(__file__).resolve().parent / "assets" / "logo.svg"  # 12/23 SpotCheck Seoul
TIER_LABELS = {"회원": "member", "비회원": "guest"}


def render_header() -> tuple[str, bool]:
    """머리말 + 오른쪽 설정 버튼. (tier, demo_mode)를 돌려준다. 계정·저장 없음."""
    with st.container(key="header"):
        left, right = st.columns([6, 1.2], vertical_alignment="center")
        with left:
            with st.container(key="brand"):
                st.image(str(LOGO_PATH), width=220)
            st.markdown("#### 이 가게 자리, 괜찮을까?")
            st.caption("서울 음식점·카페 자리의 같은 조건 폐업률과 호실 이력을 살펴봐요")
        with right:
            with st.popover("설정", icon=":material/tune:", width="stretch", key="settings_pop"):
                st.segmented_control("보기 전환(시연)", tuple(TIER_LABELS), selection_mode="single",
                                     default="회원", key="view_tier")
                st.toggle("시연 모드", key="demo_mode", value=False,
                          help="주소를 자치구·층까지만 보여 줘요.")
    return current_view()


def current_view() -> tuple[str, bool]:
    """설정 위젯의 현재 값 -> (tier, demo_mode). 선택을 해제했으면 회원으로 본다."""
    tier = TIER_LABELS.get(st.session_state.get("view_tier"), "member")
    return tier, bool(st.session_state.get("demo_mode", False))


def edit_conditions() -> None:
    st.session_state["edit_open"] = True


def render_summary_bar(outcome) -> None:
    """분석 성공 뒤 한 줄 요약과 '조건 바꾸기'."""
    with st.container(key="summarybar"):
        text, btn = st.columns([6, 1.3], vertical_alignment="center")
        with text:
            st.markdown(":material/location_on: " + esc(_input_summary(outcome.result, _demo())))
        with btn:
            st.button("조건 바꾸기", key="edit_btn", on_click=edit_conditions, width="stretch")


def render_form() -> dict | None:
    """주소·층·면적·가맹·업종 폼. 살펴보기 버튼을 누르면 원시 dict, 아니면 None."""
    # 기본값은 session_state로만 둔다 (default=와 같이 쓰면 콜백이 값을 바꿀 때 Streamlit 경고)
    for k, v in (("floor_pill", "1층"), ("franchise_btn", "아니오"), ("industry_pill", INDUSTRIES[0])):
        st.session_state.setdefault(k, v)
    # 12/24: st.form을 쓰지 않는다. 층 버튼을 눌러야 숫자 칸이 나타나는데, 폼 안의 위젯은 눌러도 다시 실행되지
    # 않기 때문이다. 폼 밖의 일반 위젯은 값이 바뀔 때(칸을 벗어나거나 Enter) session_state에 반영되므로
    # 층 버튼을 누르는 순간 주소 칸 입력이 먼저 확정돼 사라지지 않는다. 채우기·지도 선택은 session_state 키를
    # 위젯을 그리기 전에 바꾸므로 그대로 동작한다.
    with st.container(key="siteform"):
        address = st.text_input("주소 (도로명 또는 지번)", max_chars=100, placeholder="예: 가상로 12",
                                key="addr_input")
        c_fp, c_fh = st.columns([3.5, 1.5], vertical_alignment="bottom")
        with c_fp:
            floor_pick = st.pills("층", FLOOR_CHOICES, selection_mode="single", key="floor_pill")
        floor_num = None
        with c_fh:  # 숫자 칸은 '4층 이상'·'지하 2층 이하'를 골랐을 때만
            if floor_pick == "4층 이상":
                floor_num = st.number_input("몇 층", min_value=4, max_value=FLOOR_HIGH_MAX, step=1,
                                            key="floor_high")
            elif floor_pick == "지하 2층 이하":
                floor_num = st.number_input("지하 몇 층", min_value=2, max_value=FLOOR_BASEMENT_MAX, step=1,
                                            key="floor_bdepth")
        floor = None if floor_pick is None else floor_from_choice(floor_pick, floor_num)
        c_area, c_fr = st.columns([1, 1.4])
        if "area_pending" in st.session_state:  # 위젯을 그리기 전에만 값을 바꿀 수 있다
            st.session_state["area_input"] = st.session_state.pop("area_pending")
        # 면적 기본값도 session_state로만 둔다 (value=None 은 위젯 기본값을 두지 않는다는 뜻이라 경고가 안 난다).
        st.session_state.setdefault("area_input", AREA_DEFAULT)
        with c_area:
            area = st.number_input("면적(㎡)", min_value=5.0, max_value=1000.0, step=1.0, key="area_input", value=None,
                                   help="계약서·건축물대장의 영업장 면적 기준. 같은 호실 판정은 이 값의 ±15%로 합니다.")
        with c_fr:
            franchise = st.segmented_control("가맹점 여부", ("아니오", "예"), selection_mode="single",
                                             key="franchise_btn")
        industry = st.pills("업종", INDUSTRIES, selection_mode="single",
                            format_func=lambda x: f"{INDUSTRY_ICON.get(x, '')} {x}", key="industry_pill")
        st.caption("주소는 검색을 위해 카카오로 보내져요. 이 앱은 저장하지 않아요. 이름·연락처는 적지 마세요.")
        submitted = st.button("살펴보기", type="primary", width="stretch", key="submit_btn")
    if st.session_state.get("area_reset_note"):
        st.caption(f"새 주소라 앞 주소에서 가져온 면적 대신 기본값 {AREA_DEFAULT:g}㎡로 분석했어요. "
                   "계약서 면적으로 바꿔 다시 살펴보세요.")
    # 현재 폼 값 (문자열만 보관). 주소와 나머지 조건을 따로 둔다.
    st.session_state["form_addr"] = str(address).strip()
    st.session_state["form_cond"] = f"{floor}|{area}|{industry}|{None if franchise is None else franchise == '예'}"
    again = st.session_state.pop("reanalyze", False)  # 면적 안내 버튼이 켠 값
    if not submitted and not again:
        return None
    missing = [name for name, v in (("층", floor), ("면적", area), ("업종", industry), ("가맹", franchise))
               if v is None]
    if missing:  # 빈 칸이 있으면 분석하지 않는다 (3.8)
        st.warning(f"비어 있는 칸: {', '.join(missing)}. 골라 주세요.")
        return None
    raw = {
        "address": address,
        "floor": int(floor),
        "area": float(area),
        "industry": industry,
        "franchise": franchise == "예",
    }
    st.session_state["area_reset_note"] = False
    if submitted and stale_auto_area(raw["address"], raw["area"]):
        # 앞 주소의 기록 면적이 새 주소에 그대로 쓰이지 않게 기본값으로 되돌리고 다시 실행한다.
        st.session_state.pop("area_auto", None)
        st.session_state["area_pending"] = AREA_DEFAULT
        st.session_state["area_reset_note"] = True
        st.session_state["reanalyze"] = True
        st.rerun()
    return raw


def stale_auto_area(address: str, area: float) -> bool:
    """'○㎡로 다시 분석'으로 채운 면적이 그대로인 채 주소만 바뀌었으면 True."""
    auto = st.session_state.get("area_auto")
    return bool(auto) and str(address).strip() != auto[0] and abs(float(area) - auto[1]) < 1e-9


def floor_from_choice(pick: str | None, num: int | float | None) -> int:
    """버튼 선택 -> 층 정수. '4층 이상'은 숫자 칸 값(4~20), '지하 2층 이하'는 -(숫자 칸 값, 2~3), 없으면 -2.

    선택 해제(None)는 호출 전에 빈 칸 경고로 걸러지므로, 여기서 1층으로 돌려주는 것은 안전망일 뿐이다."""
    if pick == "4층 이상":
        return int(min(max(int(num or 4), 4), FLOOR_HIGH_MAX))
    if pick == "지하 2층 이하":
        return -int(min(max(int(num or 2), 2), FLOOR_BASEMENT_MAX))
    return FLOOR_VALUE.get(pick, 1)


def _set_floor_state(f: int) -> None:
    """층 정수 -> 층 버튼·숫자 칸 session_state (위젯을 그리기 전·콜백에서만)."""
    label, num = _floor_widget_values(int(f))
    st.session_state["floor_pill"] = label
    if num is not None:
        st.session_state["floor_bdepth" if label == "지하 2층 이하" else "floor_high"] = num


def floor_label(f: int) -> str:
    return f"지하 {abs(int(f))}층" if int(f) < 0 else f"{int(f)}층"


def set_floor_and_reanalyze(floor: int) -> None:
    """층 버튼을 바꾸고 다음 실행에서 분석을 다시 한다 (버튼 콜백)."""
    _set_floor_state(int(floor))
    st.session_state["reanalyze"] = True


def floor_mismatch(result) -> tuple[int, ...]:
    """building 판정이고 이 건물에 기록된 층이 있는데 입력 층이 없으면 그 층들(최대 5개), 아니면 빈 튜플."""
    h = result.history
    if h is None or getattr(h, "level", None) != "building":
        return ()
    floors = getattr(h, "building_floors", None) or ()
    if not floors or int(result.query.floor) in floors:
        return ()
    return tuple(int(f) for f in floors if -3 <= int(f) <= FLOOR_HIGH_MAX)[:5]


def render_floor_notice(result) -> None:
    floors = floor_mismatch(result)
    if not floors:
        return
    shown = " · ".join(floor_label(f) for f in floors)
    st.info(f"이 건물에 기록된 층: {shown}. 입력한 층의 기록이 없어 건물 단위로 보여 드려요. "
            "층이 다르면 골라 다시 분석해 보세요.")
    cols = st.columns(len(floors))
    for i, (col, f) in enumerate(zip(cols, floors)):
        with col:
            st.button(f"{floor_label(f)}로 다시 분석", key=f"refloor_{i}", on_click=set_floor_and_reanalyze,
                      args=(f,))


def set_area_and_reanalyze(area: float) -> None:
    """면적 칸을 바꾸고 다음 실행에서 분석을 다시 한다 (버튼 콜백)."""
    st.session_state["area_input"] = min(max(float(area), 5.0), 1000.0)
    st.session_state["area_auto"] = (st.session_state.get("form_addr", ""), st.session_state["area_input"])
    st.session_state["reanalyze"] = True


def area_mismatch(result) -> tuple[float, ...]:
    """floor 판정이고 기록 면적이 있는데 사용자 면적 ±15% 안에 없으면 그 면적들(최대 3개), 아니면 빈 튜플."""
    h = result.history
    if h is None or getattr(h, "level", None) != "floor":
        return ()
    areas = getattr(h, "floor_areas", None)
    if not areas:
        return ()
    mine = float(result.query.area)
    if any(abs(float(a) - mine) <= mine * AREA_TOL + 1e-9 for a in areas):
        return ()
    return tuple(float(a) for a in areas)[:3]


def render_area_notice(result) -> None:
    areas = area_mismatch(result)
    if not areas:
        return
    mine = float(result.query.area)
    with st.container(key="areanotice"):
        st.markdown(f"**입력한 {esc(f'{mine:g}')}㎡와 이 층 기록 면적이 달라요.** 기록 면적으로 다시 볼까요?")
        cols = st.columns([1] * len(areas) + [4 - len(areas)], vertical_alignment="center")
        for i, a in enumerate(areas):
            with cols[i]:
                st.button(f"{a:g}㎡", key=f"reanalyze_{i}", on_click=set_area_and_reanalyze,
                          args=(a,), width="stretch", help="이 면적으로 다시 분석")
        st.caption("같은 호실인지는 계약서·건축물대장 면적으로 확인해 주세요.")


def mark_analyzed() -> None:
    """분석을 시작한 시점의 폼 값을 기억한다 (문자열만)."""
    st.session_state["last_addr"] = st.session_state.get("form_addr", "")
    st.session_state["last_cond"] = st.session_state.get("form_cond", "")
    for k in [k for k in st.session_state if isinstance(k, str) and k.startswith("chk_")]:
        del st.session_state[k]  # 새 분석이면 앞 결과의 확인 체크를 비운다


def _demo() -> bool:
    return bool(st.session_state.get("demo_mode", False))


def _guest(result) -> bool:
    return getattr(result, "tier", "member") == "guest"


def stale_message(outcome) -> str | None:
    """폼 값이 마지막 분석과 다르면 경고 문구, 같으면 None."""
    if "last_addr" not in st.session_state:
        return None
    prev = getattr(getattr(getattr(outcome, "result", None), "query", None), "address", None)
    prev = st.session_state["last_addr"] if prev is None else prev
    if st.session_state.get("form_addr", "") != st.session_state["last_addr"]:
        who = "이전 주소" if _demo() else f"이전 주소({esc(prev)})"
        return f"주소가 바뀌었습니다. 아래는 {who}의 결과입니다. 분석을 다시 눌러 주세요."
    if st.session_state.get("form_cond", "") != st.session_state.get("last_cond", ""):
        who = "이전 입력" if _demo() else f"이전 입력({esc(prev)})"
        return f"입력 조건이 바뀌었습니다. 아래는 {who}의 결과입니다. 분석을 다시 눌러 주세요."
    return None


def render_failure(outcome) -> None:
    s = outcome.status
    if s == "input_error":
        st.warning(INPUT_ERR.get(outcome.code, "입력값을 확인해 주세요."))
    elif s == "geocode_error":
        st.warning(GEO_ERR.get(outcome.code, GEO_ERR["error"]))
    elif s == "artifact_error":
        st.error("분석에 필요한 데이터 파일이 없거나 올바르지 않습니다. "
                 "`python -m analysis.build`를 실행한 뒤 앱을 다시 시작해 주세요.")
    else:
        st.error("분석 중 문제가 생겼습니다. 잠시 뒤 다시 시도해 주세요.")


def _industry_noun(industry: str) -> str:
    return "카페" if industry == "카페" else f"{industry}집"


def _josa_i_ga(word: str) -> str:
    """받침이 있으면 '이', 없으면 '가'."""
    ch = word[-1:] if word else ""
    if "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 == 0:
        return "가"
    return "이"


def _round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


def friendly_ratio(rate: float) -> str:
    """'4곳 중 1곳'(1/n 에 가까울 때) 또는 '10곳 중 k곳'(0이면 '10곳 중 1곳 미만')."""
    best = None
    for n in range(2, 11):
        d = abs(rate - 1 / n)
        if d <= 0.015 and (best is None or d < best[0]):
            best = (d, n)
    if best:
        return f"{best[1]}곳 중 1곳"
    k = _round_half_up(rate * 10)
    return "10곳 중 1곳 미만" if k <= 0 else f"10곳 중 {k}곳"


def hero_headline(c) -> str:
    return f"이 조건이면 {friendly_ratio(c.rate_2y)}이 2년 안에 문을 닫았어요"


def pictogram_states(rate: float) -> list[str]:
    """10칸 상태. 채운 칸 = floor(rate x 10), 다음 칸은 나머지를 10% 단위로 반올림한 진하기의 'partNN'.
    (12/23: 24.5% -> 2칸 + 세 번째 칸 50% 진하기. 반올림이 0이면 빈칸)"""
    full = min(10, int(math.floor(rate * 10 + 1e-9)))
    step = int(math.floor((rate * 10 - full) * 10 + 0.5)) * 10 if full < 10 else 0
    if step >= 100:
        full, step = min(10, full + 1), 0
    return ["full" if i < full else (f"part{step}" if (i == full and step) else "empty") for i in range(10)]


def render_pictogram(rate: float) -> None:
    """가게 아이콘 10개 (차트 아님). 색은 CSS가 칸 상태(key)로 정한다."""
    with st.container(key="picto", horizontal=True, gap="small"):
        for i, state in enumerate(pictogram_states(rate)):
            with st.container(key=f"pc_{state}_{i}", width="content"):
                st.markdown(":material/storefront:")


def _input_summary(result, demo: bool = False) -> str:
    """'자치구 도로명 · 층 · 면적 · 업종 · 가맹'. 번지·행정동은 쓰지 않는다 (demo 여부와 같음, 시연 때 더 줄이지 않는다)."""
    q, loc = result.query, result.location
    parts = []
    gu = getattr(loc, "gu", None)
    road = None
    try:
        segs = str(getattr(loc, "road_key", "")).split("|")
        road = segs[1] if len(segs) > 1 and segs[1] else None
    except Exception:
        road = None
    place = " ".join(x for x in (gu, road) if x)
    if place:
        parts.append(place)
    parts.append(f"지하 {abs(q.floor)}층" if q.floor < 0 else f"{q.floor}층")
    parts.append(f"{q.area:g}㎡")
    parts.append(q.industry)
    parts.append("가맹" if q.franchise else "가맹 아님")
    return " · ".join(parts)


def _where(c) -> str:
    return f"{c.industry} · {c.area_bin}㎡ · {'지하' if c.underground else '지상'}"


def render_hero(result) -> None:
    c, r = result.cohort, result.risk
    chip_tail = "" if _guest(result) else DIVERGENCE_CHIP
    with st.container(key="hero"):
        with st.container(key="hero_eyebrow"):
            st.markdown("비슷한 가게들의 2년 기록")
        if c is None:
            with st.container(key="hero_head"):
                st.markdown("같은 조건 실제 기록을 불러오지 못했어요")
        elif c.small_sample:
            with st.container(key="hero_head"):
                st.markdown("같은 조건 가게가 너무 적어요")
            with st.container(key="hero_basis"):
                st.markdown(f"{esc(_where(c))}, 기준 가게가 {c.n:,}곳뿐이라 비율을 믿기 어려워요")
            st.caption("참고용(기준 가게 부족)")
        else:
            diff = (c.rate_2y - c.overall_rate_2y) * 100
            left, right = st.columns([3.3, 1.5], vertical_alignment="center")
            with left:
                with st.container(key="hero_head"):
                    st.markdown(hero_headline(c))
            with right:
                with st.container(key="hero_pct"):
                    st.markdown(f"{c.rate_2y * 100:.1f}%")
                with st.container(key="hero_pctlabel"):
                    st.markdown("같은 조건 2년 내 폐업률")
            render_pictogram(c.rate_2y)
            with st.container(key="hero_basis"):
                st.markdown(f"서울 음식점·카페 전체 평균({c.overall_rate_2y * 100:.1f}%)보다 "
                            f"{abs(diff):.1f}%포인트 {'높아요' if diff >= 0 else '낮아요'} · "
                            f"업종·면적 구간·지상/지하가 같은 가게 {c.n:,}곳 기준 (주소와 무관)")
        if r is not None:
            diverged = r.divergence is not None and bool(r.divergence.sentence)
            grade = f"참고 등급: {GRADE_LABEL.get(r.grade, '?')}"
            if diverged and chip_tail:
                with st.popover(grade + chip_tail, key="chip_pop"):
                    st.markdown("**등급과 실제 기록이 다른 이유**")
                    st.markdown(esc(DIVERGENCE_NOTE + " " + r.divergence.sentence))
            else:
                with st.container(key="chip_div" if diverged else "chip_ok"):
                    st.markdown(grade + (" · 실제 기록과 다름" if diverged else ""))


def factor_summary(risk, franchise: bool) -> str | None:
    """요인 한 줄: '등급을 올림: 면적·가맹 아님' / '낮춤: 층'. 없으면 None."""
    if not risk.factors:
        return None

    def name(f):
        if f.feature == "franchise":
            return "가맹" if franchise else "가맹 아님"
        return FEATURE_LABEL.get(f.feature, f.feature)

    up = [name(f) for f in risk.factors if f.contribution > 0]
    down = [name(f) for f in risk.factors if f.contribution < 0]
    out = []
    if up:
        out.append("등급을 올림: " + "·".join(up))
    if down:
        out.append("등급을 낮춤: " + "·".join(down))
    return " / ".join(out) or None


# ---- 이 자리 이야기 ----
TOPIC = {"spot": "이 자리는", "floor": "같은 층은", "building": "같은 건물은"}
CLOSED_PREFIX = {"spot": "", "floor": "같은 층에서 ", "building": "같은 건물에서 "}


def story_title(h, demo: bool = False) -> str:
    """폐업(판정 단위)과 지금 인허가 운영자(호실 인허가)는 범위가 달라 합산하지 않는다 (12/23 CTO 검토)."""
    if h is None:
        return "호실 이력을 불러오지 못했어요"
    if h.level == "none":
        return "이 자리의 음식점·카페 기록을 찾지 못했어요"
    topic = TOPIC.get(h.level, "이 자리는")
    years = getattr(h, "operator_years", None)
    n_op = getattr(h, "n_operator_changes", None)
    if years:
        ops = f"지금 영업 신고로 운영자 {len(years)}명이 거쳐 갔어요"
        if h.n_closed:
            return f"{topic} 가게 {h.n_closed}곳이 문을 닫았고, {ops}"
        return f"{topic} {ops}"
    if n_op:
        return f"{topic} 지금 영업 신고로 운영자가 {n_op}번 바뀌었어요"
    if h.n_closed:
        return f"{topic} 가게 {h.n_closed}곳이 문을 닫았어요"
    if h.has_open_business:
        return f"{topic} 지금 가게가 영업 중이에요"
    return f"{topic} 뚜렷한 기록이 아직 없어요"


def story_body(h) -> list[str]:
    """이야기 카드 본문 줄 (이미 사용자에게 보일 문장, 표시할 때 escape)."""
    if h is None or h.level == "none":
        return []
    lines = []
    n_op = getattr(h, "n_operator_changes", None)
    if n_op is not None:
        sure = getattr(h, "n_operator_changes_sure", None)
        lines.append(f"대표자가 바뀐 기록이 {int(n_op)}번" + sure_note(int(n_op), sure) + " 있어요.")
    elif getattr(h, "operator_info", None) == "unlinked":
        lines.append(UNLINKED_NOTE + ".")
    if h.n_closed:
        mean = getattr(h, "mean_months", None)
        lines.append(f"문을 닫은 가게는 {h.n_closed}곳" + (f", 평균 {mean:.1f}개월 영업했어요." if mean is not None else "이에요."))
    else:
        lines.append("폐업 기록은 없어요.")
    scope = getattr(h, "operator_scope", None)
    if h.has_open_business:
        if h.level == "building" and scope != "building":
            lines.append("이 건물에 영업 중인 가게가 있어요.")
        else:
            ind = getattr(h, "open_industry", None)
            if ind:
                noun = _industry_noun(ind)
                lines.append(f"지금은 {noun}{_josa_i_ga(noun)} 영업하고 있어요.")
            else:
                lines.append("지금도 영업 중인 가게가 있어요.")
    return lines


def fact_tiles(h, demo: bool = False) -> list[tuple[str, str, str, bool]]:
    """숫자 타일 3칸: (큰 값, 라벨, 보조 줄, 주의(보라) 강조 여부). 날짜는 연도까지만, 시연 모드는 연도 없음."""
    years = getattr(h, "operator_years", None)
    n_op = getattr(h, "n_operator_changes", None)
    n_open = getattr(h, "n_open", None)
    if n_open:
        sub = "가게별 교체는 아래" if getattr(h, "open_businesses", None) else "회원 보기"
        t1 = (f"{n_open}곳", "지금 영업 중인 가게", sub, False)
    elif years:
        t1 = (f"{len(years)}명", "지금 영업 신고의 운영자", "지금 영업 신고 기준" if demo else f"{years[0]}년부터", False)
    elif n_op is not None:
        t1 = (f"{int(n_op)}번", "운영자 교체", "지금 영업 신고 기준", False)
    else:
        t1 = ("-", "운영자 교체", "정보 없음", False)
    tenures = getattr(h, "operator_tenures", None)
    if tenures:
        k = sum(1 for b in tenures if b == "lt1y")
        share = getattr(h, "operator_short_share", None)
        sub = f"지난 {len(tenures)}명 중" + (f" · 서울 평균 {share * 100:.0f}%" if share is not None else "")
        t2 = (f"{k}명", "1년 안에 넘긴 운영자", sub, k > 0)
    else:
        entries = getattr(h, "entries", None)
        if entries is None:  # 비회원: 폐업 목록이 가려져 센 값이 없다
            t2 = ("-", "1년 안에 닫은 가게", "회원 보기", False)
        else:
            k = sum(1 for e in entries if e.months < 12)
            t2 = (f"{k}곳", "1년 안에 닫은 가게", f"폐업 {len(entries)}곳 중" if entries else "폐업 기록 없음", k > 0)
    mean = getattr(h, "mean_months", None)
    t3 = (f"{h.n_closed}곳", f"{CLOSED_PREFIX.get(h.level, '')}문 닫은 가게".strip(),
          f"평균 {mean:.1f}개월 영업" if (h.n_closed and mean is not None) else "", False)
    return [t1, t2, t3]


def _shows_operator_count(h) -> bool:
    """운영자 수·교체 수가 타일/문장에 보이는가."""
    return bool(getattr(h, "n_open", None) or getattr(h, "operator_years", None)
                or getattr(h, "n_operator_changes", None) is not None)


def no_floor_note(h) -> str:
    """12/24: 층 정보 없는 폐업 기록은 호실·층 수에서 뺐다는 안내. 없으면 빈 문자열."""
    n = getattr(h, "no_floor_closed", None)
    if not n:
        return ""
    m = getattr(h, "no_floor_closed_before_2010", None)
    paren = f"(그중 2010년 이전 개업 {m}곳)" if m else ""
    return (f"이 건물에 층 정보가 없는 폐업 기록 {n}곳{paren}은 호실·층 수에 넣지 않았어요. "
            "오래된 인허가는 주소에 층이 없는 경우가 많아요.")


def render_facts(result) -> None:
    """이 자리 이야기: 제목 한 줄 + 숫자 타일 3칸 + 판정 단위·영업 중 한 줄."""
    h = result.history
    with st.container(key="facts"):
        with st.container(key="st_label_a"):
            st.markdown("이 자리 이야기")
        with st.container(key="st_title_a"):
            st.markdown(esc(story_title(h, _demo())))
        if h is None:
            st.info("호실 이력을 불러오지 못했어요.")
            return
        if h.level == "none":
            return
        cols = st.columns(3)
        for i, (col, (val, label, sub, warn)) in enumerate(zip(cols, fact_tiles(h, _demo())), 1):
            with col:
                with st.container(key=f"tile_{i}" + ("_warn" if warn else "")):
                    with st.container(key=f"tileval_{i}"):
                        st.markdown(esc(val))
                    with st.container(key=f"tilelbl_{i}"):
                        st.markdown(esc(label))
                    if sub:
                        with st.container(key=f"tilesub_{i}"):
                            st.markdown(esc(sub))
        if not open_list_rows(h) and _shows_operator_count(h):
            st.caption(OPERATOR_COUNT_NOTE)
        note = no_floor_note(h)
        if note:
            st.caption(note)
        body =[line.rstrip(".") for line in story_body(h)
                if not line.startswith(("문을 닫은", "폐업 기록"))]
        st.caption(" · ".join([LEVEL_LABEL.get(h.level, "확인 불가")] + [esc(x) for x in body]))
        render_open_list(h)


def open_list_rows(h) -> list[str]:
    """12/23: 영업 중 2곳 이상일 때 '33㎡ 한식 · 운영자 교체 2번'. 상호·연도 없음."""
    rows = []
    for b in getattr(h, "open_businesses", None) or ():
        area = f"{b.area:g}㎡" if b.area is not None else "면적 기록 없음"
        cnt = ("교체 정보 없음" if b.n_changes is None
               else f"운영자 교체 {b.n_changes}번" if b.n_changes else "운영자 교체 없음")
        rows.append(f"{area} {b.industry} · {cnt}")
    return rows


def render_open_list(h) -> None:
    rows = open_list_rows(h)
    if not rows:
        return
    if _demo():  # 시연 모드: 가게별 면적·업종·교체 수를 숨기고 개수만
        with st.container(key="openlist"):
            st.markdown(f"같은 층에 영업 중인 가게가 {h.n_open or len(rows)}곳 있어요.")
        return
    where = "같은 층" if h.level == "floor" else "이 호실 기록"
    more = (h.n_open or 0) - len(rows)
    with st.container(key="openlist"):
        st.markdown(f"**{where} 영업 중 가게 {h.n_open}곳** · 어느 가게 자리인지는 계약서 면적으로 확인하세요")
        st.markdown("\n".join(f"- {esc(r)}" for r in rows) + (f"\n- 외 {more}곳" if more > 0 else ""))
        if any(getattr(b, "n_changes", None) for b in h.open_businesses):
            st.caption(OPERATOR_NOTE)
        if any(getattr(b, "n_changes", None) is not None for b in h.open_businesses):
            st.caption(OPERATOR_COUNT_NOTE)


def _history_detail(result, secs) -> None:
    h = result.history
    if h is None:
        return
    st.markdown(f"**이력 상세 · {LEVEL_LABEL.get(h.level, '확인 불가')}**")
    if "history" in secs:
        _lines(secs["history"], skip=(OPERATOR_NOTE, HISTORY_CAVEAT))
    if getattr(h, "operator_years", None):
        st.caption(OP_INDUSTRY_NOTE)
    if getattr(h, "n_operator_changes", None):
        st.caption(OPERATOR_NOTE)


def _lines(section, skip=()) -> None:
    for line in section.lines:
        if line not in skip and not line.startswith("운영자 교체는"):
            st.markdown(esc(line))


def note_markdown(report) -> str:
    """내려받기용 노트. render_report 결과 문장만 (상호·원문 입력 없음)."""
    out = ["# 이 가게 자리, 괜찮을까? 노트", ""]
    for s in report.sections:
        out.append(f"## {s.title}")
        out.extend(f"- {line}" for line in s.lines)
        out.append("")
    return "\n".join(out)


CHECK_ITEMS = ("권리금 금액·포함 항목", "시설 인수 목록", "비우는 날짜")
CHECK_TRIGGER = "권리금"


def _sheet_data(result, report) -> str:
    from app.sheet import consult_sheet_html
    try:
        return consult_sheet_html(result, report, _demo())
    except Exception as e:
        logging.getLogger(__name__).warning("sheet_failed %s", type(e).__name__)  # 유형만, 메시지·주소 없음
        return ('<!DOCTYPE html><html lang="ko"><meta charset="utf-8">'
                "<p>상담용 한 장을 만들지 못했습니다. 화면의 '노트 내려받기'를 써 주세요.</p></html>")


def render_questions(result, report, secs, guest: bool = False) -> None:
    sec = secs.get("questions")
    if sec is None:
        return
    # core appends QUESTIONS_CAVEAT as the last line; the screen shows its own caption instead
    lines = [x for x in sec.lines if x != QUESTIONS_CAVEAT]
    with st.container(key="check_head"):
        st.markdown("계약 전에 꼭 물어볼 것" if guest
                    else f"계약 전에 꼭 물어볼 것 **{len(lines)}가지**")
    st.caption("중개사나 임대인에게 그대로 물어보세요."
               + (" 전체 질문은 회원 보기에서 볼 수 있어요." if guest else ""))
    st.caption(QUESTION_CAVEAT)
    shown = False
    for i, line in enumerate(lines, 1):
        with st.container(key=f"qcard_{i}"):
            icon, body = st.columns([1, 14], vertical_alignment="top")
            with icon:
                with st.container(key=f"qicon_{i}"):
                    st.markdown(":material/forum:")
            with body:
                st.markdown(esc(line))
                if not shown and CHECK_TRIGGER in line:
                    shown = True
                    for j, item in enumerate(CHECK_ITEMS):
                        st.checkbox(item, key=f"chk_{j}")
    if getattr(report, "downloadable", True):
        b1, b2, _ = st.columns([1.3, 1.8, 2], gap="small")
        with b1:
            st.download_button("노트 내려받기", icon=":material/description:", data=note_markdown(report), file_name="site_note.md",
                               mime="text/markdown", key="dl_note", width="stretch")
        with b2:
            st.download_button("상담용 한 장 내려받기", data=_sheet_data(result, report),
                               file_name="site_sheet.html", mime="text/html", key="dl_sheet",
                               icon=":material/print:", width="stretch")


# same ticks on the side-by-side area/industry charts at any width
PCT_TICKS = [0, 0.25, 0.5, 0.75, 1]


def by_area_chart(rows) -> alt.LayerChart:
    data = pd.DataFrame({
        "면적": [f"{r.area_bin}㎡" for r in rows],
        "폐업률": [float(r.rate_2y) if r.rate_2y is not None else 0.0 for r in rows],
        "내 구간": [bool(r.is_mine) for r in rows],
        "라벨": [(f"{r.rate_2y * 100:.1f}%" if r.rate_2y is not None else "가게 부족")
                 + (" · 내 조건" if r.is_mine else "") for r in rows],
    })
    base = alt.Chart(data).encode(
        y=alt.Y("면적:N", sort=list(data["면적"]), title=None, axis=alt.Axis(labelAngle=0)),
        x=alt.X("폐업률:Q", axis=alt.Axis(format="%", values=PCT_TICKS), title=None,
                scale=alt.Scale(domain=[0, 1])),  # same 0-100% axis as the industry chart beside it
        tooltip=["면적", "라벨"],
    )
    bars = base.mark_bar(cornerRadiusEnd=4, size=18).encode(
        color=alt.condition(alt.datum["내 구간"], alt.value(PRIMARY), alt.value("#BFE2F7")),
        opacity=alt.condition(alt.datum["내 구간"], alt.value(1.0), alt.value(0.95)),
    )
    text = base.mark_text(align="left", dx=4, fontSize=12, color="#1B2433").encode(text="라벨:N")
    return (bars + text).properties(height=230)


BY_INDUSTRY_CAPTION = ("다른 업종을 골랐을 때의 예측이 아니에요. 막대 끝 선은 95% 구간이에요. "
                       "구간이 겹치면 차이가 있다고 보기 어려워요.")


def _industry_n_label(n) -> str:
    if n is None or n < 3:
        return "3곳 미만"
    if n < 30:
        return f"표본 부족 ({n}곳)"
    return f"{n:,}곳"


def by_industry_chart(rows) -> alt.LayerChart:
    """업종 순서는 입력 그대로(정렬 안 함). 표본 부족 업종은 막대 없이 문구만. 95% 구간은 있을 때만."""
    lo = [getattr(r, "ci_lo", None) for r in rows]
    hi = [getattr(r, "ci_hi", None) for r in rows]
    names = [f"{r.industry} · {_industry_n_label(r.n)}" for r in rows]
    data = pd.DataFrame({
        "업종": names,
        "폐업률": [float(r.rate_2y) if r.rate_2y is not None else 0.0 for r in rows],
        "하한": [float(v) if v is not None and r.rate_2y is not None else None for v, r in zip(lo, rows)],
        "상한": [float(v) if v is not None and r.rate_2y is not None else None for v, r in zip(hi, rows)],
        "내 업종": [bool(r.is_mine) for r in rows],
        "라벨": [(f"{r.rate_2y * 100:.1f}%" if r.rate_2y is not None
                  else ("3곳 미만" if (r.n is None or r.n < 3) else "표본 부족"))
                 + (" · 내 업종" if r.is_mine else "") for r in rows],
    })
    # label sits right of the interval line so the whisker never covers the number
    data["글자위치"] = [max(r, h) if h is not None and h == h else r for r, h in zip(data["폐업률"], data["상한"])]
    base = alt.Chart(data).encode(
        y=alt.Y("업종:N", sort=names, title=None, axis=alt.Axis(labelAngle=0, labelLimit=200)),
        x=alt.X("폐업률:Q", axis=alt.Axis(format="%", values=PCT_TICKS), title=None,
                scale=alt.Scale(domain=[0, 1])),
        tooltip=["업종", "라벨"],
    )
    bars = base.mark_bar(cornerRadiusEnd=4, size=14).encode(
        color=alt.condition(alt.datum["내 업종"], alt.value(PRIMARY), alt.value("#BFE2F7")),
    )
    layers = bars
    ci_df = data.dropna(subset=["하한", "상한"])
    if len(ci_df):
        ci_base = alt.Chart(ci_df).encode(
            y=alt.Y("업종:N", sort=names, title=None),
            x=alt.X("하한:Q", scale=alt.Scale(domain=[0, 1])), x2="상한:Q")
        layers = layers + ci_base.mark_rule(color="#1B2433", strokeWidth=1.5)
        for col in ("하한", "상한"):
            layers = layers + alt.Chart(ci_df).mark_tick(color="#1B2433", thickness=1.5, size=8).encode(
                y=alt.Y("업종:N", sort=names, title=None),
                x=alt.X(f"{col}:Q", scale=alt.Scale(domain=[0, 1])))
    text = base.mark_text(align="left", dx=6, fontSize=12, color="#1B2433").encode(
        x=alt.X("글자위치:Q", scale=alt.Scale(domain=[0, 1])), text="라벨:N")
    return (layers + text).properties(height=250)


def _survival_block(c) -> None:
    if not c.survival:
        st.info("그래프를 그릴 만큼 같은 조건 가게가 많지 않아요.")
        return
    months = [k for k in (12, 24, 36) if k in c.survival]
    df = pd.DataFrame({"개업 후": ["0년"] + [f"{k // 12}년" for k in months],
                       "생존 비율": [1.0] + [float(c.survival[k]) for k in months]})
    st.caption("개업 후 해마다 살아남은 업소 비율 (0년 = 100%)")
    st.altair_chart(survival_chart(df), width="stretch")


def render_charts(result) -> None:
    c = result.cohort
    if c is None:
        return
    rows = getattr(c, "by_area", None)
    ind_rows = None if _guest(result) else getattr(c, "by_industry", None)
    if rows or ind_rows:
        left, right = st.columns(2)
        with left:
            if rows:
                with st.container(key="panel_area"):
                    st.markdown("**같은 업종·층의 면적별 과거 기록**")
                    st.caption("같은 업종·지상/지하 업소의 2년 내 폐업률이에요. 조건을 바꾸면 위험이 줄어든다는 뜻은 아니에요.")
                    st.altair_chart(by_area_chart(rows), width="stretch")
            else:
                with st.container(key="panel_surv"):
                    st.markdown("**같은 조건 가게가 버틴 기간**")
                    _survival_block(c)
        with right:
            if ind_rows:
                with st.container(key="panel_industry"):
                    st.markdown("**같은 면적·지상/지하 업소의 업종별 과거 기록**")
                    st.caption(BY_INDUSTRY_CAPTION)
                    st.altair_chart(by_industry_chart(ind_rows), width="stretch")
            else:
                with st.container(key="panel_surv"):
                    st.markdown("**같은 조건 가게가 버틴 기간**")
                    _survival_block(c)
        if rows and ind_rows:
            with st.container(key="panel_surv"):
                st.markdown("**같은 조건 가게가 버틴 기간**")
                _survival_block(c)
    else:
        with st.container(key="panel_surv"):
            st.markdown("**같은 조건 가게가 버틴 기간**")
            _survival_block(c)


# ---- 거쳐 간 가게 타임라인 ----
OP_CHIP = {"lt1y": "1년 미만", "1to3y": "1~3년", "ge3y": "3년 이상", "now": "지금"}
OP_SENTENCE = {"ge3y": "3년 넘게 운영하다 넘겼어요", "1to3y": "1~3년 운영하다 넘겼어요",
               "lt1y": "1년도 안 되어 넘겼어요"}
OP_SENTENCE_UNKNOWN = "운영하다 넘겼어요"
OP_SAME_LICENCE = "같은 영업 신고"
OP_INDUSTRY_NOTE = "업종은 지금 영업 신고 기준입니다. 지난 운영자의 업종은 기록이 없어 알 수 없습니다."
SHORT_CAVEAT = ("짧은 기간 안에 넘긴 건 창업이 어려웠을 가능성이 있지만, 이 자료로 확정할 수는 없어요. "
                "상호는 표시하지 않아요.")
TIMELINE_TITLE = {
    "spot": "이 자리를 거쳐 간 가게",
    "floor": "같은 층을 거쳐 간 가게 (호실 확정 아님)",
    "building": "같은 건물을 거쳐 간 가게 (층·호실 확정 아님)",
}


def op_chain_summary(h) -> str | None:
    """'지난 운영자 5명 중 2명이 1년 안에 넘겼어요 · 서울 일식 평균 18%'. 구간이 없으면 None."""
    t = getattr(h, "operator_tenures", None)
    if not t:
        return None
    k = sum(1 for b in t if b == "lt1y")
    s = (f"지난 운영자 {len(t)}명 중 {k}명이 1년 안에 넘겼어요" if k
         else f"지난 운영자 {len(t)}명 중 1년 안에 넘긴 사람은 없어요")
    share, ind = getattr(h, "operator_short_share", None), getattr(h, "open_industry", None)
    if share is not None and ind:
        s += f" · 서울 {esc(ind)} 평균 {share * 100:.0f}%"
    return s


def now_sentence(industry: str | None) -> str:
    if not industry:
        return "지금 영업 중이에요"
    noun = _industry_noun(industry)
    return f"지금 {noun}{_josa_i_ga(noun)} 영업하고 있어요"


def history_rows(h) -> list[dict]:
    """타임라인 행: 폐업 업소 + 지금 인허가 안 운영자들 + 지금. 시작 순서. 상호·월일은 없다.

    kind: closed(폐업) | operator(넘김) | now(지금 운영자).
    지금 운영자 시작 연도는 연도까지만 보인다(12/23 사용자 결정, 12/28 보안 검토 대상). 월일·영업 기간은 없다.
    """
    rows = []
    for e in (getattr(h, "entries", None) or ()):
        rows.append({"kind": "closed", "start": str(e.open_ym)[:4], "end": str(e.close_ym)[:4],
                     "industry": e.industry, "sentence": f"{e.months:.0f}개월 영업하고 문을 닫았어요",
                     "badge": f"{e.industry} · 폐업", "short": e.months < 12})
    years = getattr(h, "operator_years", None)
    tenures = getattr(h, "operator_tenures", None) or ()
    sure = getattr(h, "operator_sure", None) or ()
    ind = getattr(h, "open_industry", None) or ""
    if years:
        for k in range(len(years) - 1):
            b = tenures[k] if k < len(tenures) else None
            is_sure = k < len(sure) and sure[k]
            end = str(years[k + 1])
            rows.append({"kind": "operator", "start": str(years[k]), "end": end, "industry": OP_SAME_LICENCE,
                         "sentence": OP_SENTENCE.get(b, OP_SENTENCE_UNKNOWN),
                         "badge": OP_SAME_LICENCE if is_sure else f"{OP_SAME_LICENCE} · 넘김(추정)",
                         "short": b == "lt1y"})
        rows.append({"kind": "now", "start": str(years[-1]), "end": "지금", "industry": ind or "업종 미상",
                     "sentence": now_sentence(ind), "badge": "영업 중", "short": False})
    elif getattr(h, "has_open_business", False) and (getattr(h, "level", None) != "building"
                                                     or getattr(h, "operator_scope", None) == "building"):
        rows.append({"kind": "now", "start": "", "end": "지금", "industry": ind,
                     "sentence": now_sentence(ind), "badge": "영업 중", "short": False})
    rows.sort(key=lambda r: (r["kind"] == "now", r["start"] or "9999"))
    return rows


def year_text(r: dict, demo: bool = False, order: int = 0) -> str:
    """'1997~2003', '2019~지금', '지금'. demo: 연도 대신 순서('1번째', '지금') — 청중이 가게를 특정하지 못하게."""
    if demo:
        return "지금" if r["kind"] == "now" else f"{order}번째"
    if not r["start"]:
        return r["end"]
    if r["start"] == r["end"]:  # 같은 해 안에 시작·끝 ('2011~2011'로 보이지 않게)
        return f"{r['start']}년 안"
    return f"{r['start']}~{r['end']}"


TIMELINE_DISCLAIMER = "지금 운영자를 평가하는 정보가 아니에요. 공공데이터를 연결한 결과라 실제와 다를 수 있어요."


def render_timeline(result, demo: bool = False) -> None:
    h = result.history
    if h is None or h.level == "none":
        return
    rows = history_rows(h)
    building_note = (h.level == "building" and getattr(h, "operator_scope", None) != "building"
                     and h.has_open_business)
    if not rows and not building_note:
        return
    with st.container(key="story"):
        with st.container(key="story_head"):
            st.markdown(TIMELINE_TITLE.get(h.level, "거쳐 간 가게"))
        summary = op_chain_summary(h)
        if summary:
            with st.container(key="story_sub"):
                st.markdown(summary)
        with st.container(key="story_rows"):
            for i, r in enumerate(rows):
                tone = "now" if r["kind"] == "now" else ("short" if r["short"] else r["kind"])
                with st.container(key=f"tlrow_{tone}_{i}"):
                    c1, c2, c3 = st.columns([1.2, 3.6, 2.2], vertical_alignment="center")
                    with c1:
                        with st.container(key=f"tly_{i}"):
                            st.markdown(esc(year_text(r, demo, i + 1)))
                    with c2:
                        with st.container(key=f"tls_{i}"):
                            st.markdown(esc(r["sentence"]))
                    with c3:
                        with st.container(key=f"tlb_{i}"):
                            st.markdown(esc(r["badge"]))
        if summary:
            st.caption(SHORT_CAVEAT)
        if rows:
            st.caption(TIMELINE_DISCLAIMER)
        if getattr(h, "n_operator_changes", None):
            st.caption("업종·운영자 교체를 읽는 법은 아래 '더 알아보기'에 있어요.")
        if building_note:
            st.caption("이 건물에 영업 중인 업소가 있지만 층·호실을 확정하지 못해 운영자 이력은 표시하지 않아요.")



_PERIOD = re.compile(r"(\d{4})Q([1-4])")


def period_ko(period: str | None) -> str:
    """'2025Q3~2026Q2' -> '2025년 3분기~2026년 2분기'."""
    return _PERIOD.sub(lambda m: f"{m.group(1)}년 {m.group(2)}분기", period or "")


SALES_TAG = "·업종 평균 · 영업 중 점포 기준 · 수익 아님"  # 앞에 "상권" 또는 "동네"
LOCK_TITLE = "회원이면 볼 수 있어요"
LOCK_ITEMS = ("거쳐 간 가게 타임라인", "계약 전 질문 전체", "면적별 실제 기록·가게가 버틴 기간", "업종별 비교", "매출 참고")


def sales_area_label(sales, demo: bool = False) -> str:
    """'북촌(안국역) 상권' | '이 상권'(시연) | '가회동' | '이 동'(시연)."""
    if getattr(sales, "unit", "dong") == "trdar":
        return "이 상권" if demo else f"{getattr(sales, 'area_name', None) or '이'} 상권"
    return "이 동" if demo else (getattr(sales, "dong_name", None) or "이 동")


def sales_big(sales) -> str | None:
    """'한 달 약 3,860만 원'. 값이 없으면 None."""
    v = getattr(sales, "monthly_sales_per_store", None)
    if getattr(sales, "status", None) != "ok" or not isinstance(v, (int, float)) or isinstance(v, bool)             or not math.isfinite(v):
        return None
    return f"한 달 약 {_round_half_up(v / 1e4):,}만 원"


def render_sales(result, secs) -> None:
    """매출 참고(회원만). 큰 숫자는 상태 ok일 때만, 아니면 report 문장만."""
    sales = result.sales
    sec = secs.get("sales")
    if sales is None and sec is None:
        return  # 부분 실패는 위쪽 경고가 맡는다
    with st.container(key="sales_card"):
        with st.container(key="sales_head"):
            st.markdown("매출 참고(보조)")
        with st.container(key="sales_tag"):
            st.markdown(("상권" if getattr(sales, "unit", "dong") == "trdar" else "동네") + SALES_TAG)
        big = sales_big(sales) if sales is not None else None
        if big:
            with st.container(key="sales_big"):
                st.markdown(esc(big))
            period = period_ko(getattr(sales, "period", None))
            n = getattr(sales, "n_stores", None)
            with st.container(key="sales_sub"):
                st.markdown(esc(f"{sales_area_label(sales, _demo())} · {result.query.industry} · 가게 한 곳 한 달 평균"
                                + (f" · {n}곳 기준" if n else "") + (f" · {period}" if period else "")))
        if sec is not None:
            # 큰 숫자가 있으면 같은 금액을 말하는 첫 문장은 화면에서 뺀다 (리포트·노트에는 남음)
            for line in (sec.lines[1:] if big else sec.lines):
                st.caption(esc(line))
        elif not big:
            st.caption("이 동네·업종의 매출 참고 값이 없어요.")


def render_lock() -> None:
    """비회원에게 가려진 항목 이름만 알려 주는 카드 하나."""
    with st.container(key="lock_card"):
        with st.container(key="lock_head"):
            st.markdown(f":material/lock: {LOCK_TITLE}")
        with st.container(key="lock_items"):
            st.markdown(" · ".join(LOCK_ITEMS))


def render_more(result, secs) -> None:
    """접힌 '더 알아보기': 차트·실측 문장·이력 상세·등급 근거·서울시 링크."""
    c, r = result.cohort, result.risk
    with st.expander("더 알아보기 · 면적별·업종별 기록 · 가게가 버틴 기간 · 데이터 기준"):
        render_charts(result)
        if c is not None and c.timing:
            labels = TIMING_LABELS[: len(c.timing)]
            st.caption("폐업 시기: 개업 후 6개월마다 문을 닫은 가게 비율")
            df = pd.DataFrame({"시기": labels, "폐업 비율": [float(v) for v in c.timing]})
            st.altair_chart(timing_chart(df), width="stretch")
        if "cohort" in secs:
            _lines(secs["cohort"])
        _history_detail(result, secs)
        if r is not None and r.divergence is not None and r.divergence.sentence:
            st.markdown("**등급과 실제 기록이 다른 이유**")
            st.markdown(esc(DIVERGENCE_NOTE + " " + r.divergence.sentence))
        if r is not None:
            st.markdown(f"**참고 등급 · {esc(GRADE_LABEL.get(r.grade, '?'))}**")
            line = factor_summary(r, bool(getattr(result.query, "franchise", False)))
            if line:
                st.caption(esc(line))
            st.caption("모델 추정이며 실제 기록을 보조해요.")
            if r.factors:
                st.markdown("**등급에 영향을 준 조건**")
                for f in r.factors:
                    way = "등급을 높이는 쪽" if f.contribution > 0 else "등급을 낮추는 쪽"
                    st.markdown(f"- {esc(FEATURE_LABEL.get(f.feature, f.feature))}: {way}")
        st.link_button("서울시 상권분석서비스에서 동네 정보 보기", SEOUL_URL)


def render_result(outcome) -> None:
    """결과: 요약 카드, 이야기 카드 2개, 타임라인, 확인 질문, 더 알아보기, 안내."""
    result, report = outcome.result, outcome.report
    secs = {s.key: s for s in report.sections}

    stale = stale_message(outcome)
    if stale:
        st.warning(stale)

    if result.errors:
        notes = []
        for code in result.errors:
            if _guest(result) and code.startswith("sales_"):
                continue  # 비회원은 매출 패널 자체가 가려져 있다
            if code in SOFT_ERR:  # 막지 않는 안내: 경고가 아니라 info
                if not _guest(result):
                    st.info(SOFT_ERR[code])
                continue
            m = PARTIAL_ERR.get(code, "일부 정보를 불러오지 못했습니다.")
            if m not in notes:
                notes.append(m)
        if notes:
            st.warning(" ".join(notes))

    render_hero(result)
    render_facts(result)
    render_area_notice(result)
    render_floor_notice(result)
    render_questions(result, report, secs, _guest(result))
    if _guest(result):
        render_lock()
    else:
        render_timeline(result, _demo())
        render_sales(result, secs)
        render_more(result, secs)

    with st.container(key="footer"):
        if "notice" in secs:
            for line in secs["notice"].lines:
                st.caption(esc(line))
        else:
            st.caption("과거 통계이며 자리의 가치를 평가하지 않아요.")


SOURCES = (
    "출처: 인허가 - 행정안전부 지방행정인허가(공공데이터포털) 일반음식점·휴게음식점 · "
    "상권 - 서울시 우리마을가게 상권분석서비스(서울 열린데이터광장)",
    "운영자 변경 - 식품의약품안전처 음식점 업소 인허가 변경 정보(공공데이터포털 15145167) · "
    "행정동 경계 - 통계청 SGIS, vuski/admdongkor (CC BY 4.0) · 지도·주소 - 카카오",
)


def render_sources() -> None:
    with st.container(key="footer_src"):
        for line in SOURCES:
            st.caption(line)  # 고정 문구라 escape 하지 않는다
