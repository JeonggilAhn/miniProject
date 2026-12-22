"""화면 조각. unsafe_allow_html 은 쓰지 않고 모든 문자열은 escape 한다."""
from __future__ import annotations

import math
import re
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

SEOUL_URL = "https://golmok.seoul.go.kr"
INDUSTRIES = ("한식", "분식", "경양식", "일식", "중국식", "호프·치킨", "카페")
GRADE_LABEL = {"low": "낮음", "mid": "보통", "high": "높음"}
GRADE_COLOR = {"low": "green", "mid": "orange", "high": "red"}
GRADE_ICON = {"low": "🟢", "mid": "🟠", "high": "🔴"}
INDUSTRY_ICON = {"한식": "🍚", "분식": "🍢", "경양식": "🍝", "일식": "🍣", "중국식": "🥟", "호프·치킨": "🍗", "카페": "☕"}
# Aqua Splash 근사 #85CED1 은 면(막대·배경)에만, 선·글자는 흰 배경 대비 4.5:1 이상인 진한 톤.
AQUA = "#85CED1"
CHART_COLOR = "#2A8A91"
LEVEL_LABEL = {"spot": "이 호실 기준", "floor": "같은 층 기준", "building": "건물 단위 기준", "none": "기록 없음"}
TENURE_LABEL = {"lt1y": "1년 미만", "1to3y": "1~3년", "ge3y": "3년 이상"}
OPERATOR_NOTE = "운영자 교체는 양도(권리금 거래)를 뜻하며, 장사가 잘돼서 넘긴 경우와 어려워서 넘긴 경우를 구분하지 못합니다."
MAP_NOTICE = "지도를 움직이거나 클릭하면 보는 위치가 카카오로 전송됩니다."
SEOUL_CENTER = (37.5665, 126.9780)
CARD_HEIGHT = 300
DIVERGENCE_NOTE = ("등급은 자치구·면적·층·가맹까지 반영한 모델 추정이라 같은 조건 실측치와 다를 수 있습니다. "
                   "판단은 왼쪽 실측치를 먼저 보세요.")

TIMING_LABELS = ["0~6개월", "6~12개월", "12~18개월", "18~24개월", "24~30개월", "30~36개월"]


def survival_chart(df: pd.DataFrame) -> alt.LayerChart:
    """Survival share from opening (0년 = 100%), y fixed to 0~100%, values labelled."""
    base = alt.Chart(df).encode(
        x=alt.X("개업 후:N", sort=list(df["개업 후"]), title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("생존 비율:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%", tickCount=5), title=None),
        tooltip=["개업 후", alt.Tooltip("생존 비율:Q", format=".1%")],
    )
    line = base.mark_line(point=alt.OverlayMarkDef(size=60, color=CHART_COLOR), color=CHART_COLOR, strokeWidth=2)
    text = base.mark_text(dy=-12, fontSize=12, color="#333").encode(text=alt.Text("생존 비율:Q", format=".0%"))
    return (line + text).properties(height=260)


def timing_chart(df: pd.DataFrame) -> alt.LayerChart:
    """Closure share per 6-month bin, bins kept in time order, values labelled."""
    base = alt.Chart(df).encode(
        x=alt.X("구간:N", sort=list(df["구간"]), title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("폐업 비율:Q", axis=alt.Axis(format="%", tickCount=4), title=None),
        tooltip=["구간", alt.Tooltip("폐업 비율:Q", format=".1%")],
    )
    bars = base.mark_bar(color=AQUA, stroke=CHART_COLOR, strokeWidth=1, cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=36)
    text = base.mark_text(dy=-8, fontSize=12, color="#333").encode(text=alt.Text("폐업 비율:Q", format=".1%"))
    return (bars + text).properties(height=240)


_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~$&])")


def esc(text) -> str:
    """마크다운·HTML 특수문자 escape."""
    return _MD_SPECIAL.sub(r"\\\1", str(text))


INPUT_ERR = {
    "address_empty": "주소를 입력해 주세요.",
    "address_too_long": "주소는 100자 이하로 입력해 주세요.",
    "floor_out_of_range": "층은 -3~50 사이로 입력해 주세요 (지하 1층은 -1, 0은 쓰지 않습니다).",
    "area_out_of_range": "면적은 5~1,000㎡ 사이로 입력해 주세요.",
    "unknown_industry": "지원하는 업종 7개 중에서 골라 주세요.",
    "bad_franchise": "가맹 여부를 예/아니오로 골라 주세요.",
    "bad_tier": "보기 설정 값이 올바르지 않습니다.",
}
GEO_ERR = {
    "not_found": "주소를 찾지 못했습니다. 도로명(예: 노원로 123) 또는 지번(예: 상계동 123-4)으로 다시 입력해 주세요.",
    "outside_seoul": "서울 밖 주소입니다. 이 서비스는 서울의 음식점·카페만 지원합니다.",
    "timeout": "주소 검색이 지연되고 있습니다. 잠시 뒤 다시 시도해 주세요.",
    "quota": "주소 검색 이용 한도에 도달했습니다. 잠시 뒤 다시 시도해 주세요.",
    "error": "주소 검색 중 문제가 생겼습니다. 잠시 뒤 다시 시도해 주세요.",
    "no_key": "주소 검색 키가 설정되지 않았습니다. 프로젝트 키 파일의 KAKAO_REST_KEY를 확인한 뒤 앱을 다시 시작해 주세요.",
    "invalid_coord": "지도에서 위치를 다시 골라 주세요.",
    "auth": "주소 검색 키 인증에 실패했습니다. KAKAO_REST_KEY 값을 확인해 주세요.",
}
PARTIAL_ERR = {
    "model_load_failed": "위험 등급을 불러오지 못했습니다.",
    "sales_unmapped": "매출 참고를 불러오지 못했습니다.",
    "sales_error": "매출 참고를 불러오지 못했습니다.",
    "cohort_failed": "같은 조건 실측치를 불러오지 못했습니다.",
    "history_failed": "호실 이력을 불러오지 못했습니다.",
}
FEATURE_LABEL = {"industry": "업종", "gu": "자치구", "area": "면적", "floor": "층", "franchise": "가맹 여부"}


SEOUL_BOX = {"south": 37.41, "north": 37.72, "west": 126.76, "east": 127.19}
MAP_HEIGHT = 400
MAP_LEVEL_SEARCHED = 4
MAP_LEVEL_DEFAULT = 8
NO_JS_KEY_MSG = ("카카오맵 JavaScript 키(KAKAO_JS_KEY)를 설정하고 카카오 콘솔 Web 플랫폼에 "
                 "http://localhost:8501, http://127.0.0.1:8501을 등록해 주세요.")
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
        st.session_state["map_marker"] = (float(lat), float(lng))
        st.session_state["map_msg"] = (
            "ok", f"선택한 주소: {esc(res.address)} → 왼쪽 주소 칸에 입력했습니다. "
                  "층·면적·업종을 확인하고 분석을 누르세요.")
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
        (st.success if msg[0] == "ok" else st.warning)(msg[1])


def render_form() -> dict | None:
    """왼쪽 사이드바 입력. 분석 버튼을 누르면 원시 dict, 아니면 None."""
    with st.sidebar:
        st.header("입력")
        with st.form("site_form", border=False):
            address = st.text_input("주소 (도로명 또는 지번)", max_chars=100, placeholder="예: 노원로 123",
                                    key="addr_input")
            st.caption("주소는 카카오로 전송됩니다. 이름·연락처 등 개인정보는 입력하지 마세요.")
            floor = st.number_input("층 (지하 1층은 -1)", min_value=-3, max_value=50, value=1, step=1)
            area = st.number_input("면적(㎡)", min_value=5.0, max_value=1000.0, value=30.0, step=1.0,
                                   help="계약서·건축물대장의 영업장 면적 기준. 같은 호실 판정은 이 값의 ±15%로 합니다.")
            industry = st.pills("업종", INDUSTRIES, selection_mode="single", default=INDUSTRIES[0],
                                format_func=lambda x: f"{INDUSTRY_ICON.get(x, '')} {x}", key="industry_pill")
            franchise = st.segmented_control("가맹점 여부", ("아니오", "예"), selection_mode="single",
                                             default="아니오", key="franchise_btn")
            submitted = st.form_submit_button("분석", type="primary", width="stretch")
    raw = {
        "address": address,
        "floor": int(floor),
        "area": float(area),
        "industry": industry,
        "franchise": None if franchise is None else franchise == "예",
    }
    # 현재 폼 값 (문자열만 보관). 주소와 나머지 조건을 따로 둔다.
    st.session_state["form_addr"] = str(address).strip()
    st.session_state["form_cond"] = f"{raw['floor']}|{raw['area']}|{industry}|{raw['franchise']}"
    if not submitted:
        return None
    return raw


def mark_analyzed() -> None:
    """분석을 시작한 시점의 폼 값을 기억한다 (문자열만)."""
    st.session_state["last_addr"] = st.session_state.get("form_addr", "")
    st.session_state["last_cond"] = st.session_state.get("form_cond", "")


def stale_message(outcome) -> str | None:
    """폼 값이 마지막 분석과 다르면 경고 문구, 같으면 None."""
    if "last_addr" not in st.session_state:
        return None
    prev = getattr(getattr(getattr(outcome, "result", None), "query", None), "address", None)
    prev = st.session_state["last_addr"] if prev is None else prev
    if st.session_state.get("form_addr", "") != st.session_state["last_addr"]:
        return f"주소가 바뀌었습니다. 아래는 이전 주소({esc(prev)})의 결과입니다. 분석을 다시 눌러 주세요."
    if st.session_state.get("form_cond", "") != st.session_state.get("last_cond", ""):
        return f"입력 조건이 바뀌었습니다. 아래는 이전 입력({esc(prev)})의 결과입니다. 분석을 다시 눌러 주세요."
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


def _lines(section, skip=()) -> None:
    for line in section.lines:
        if line not in skip:
            st.markdown(esc(line))


def _failed(msg: str) -> None:
    st.info(msg)


def _card_cohort(result, secs) -> None:
    st.markdown("**같은 조건 2년 내 폐업률**")
    c = result.cohort
    if c is None:
        _failed("같은 조건 실측치를 불러오지 못했습니다.")
        return
    diff = (c.rate_2y - c.overall_rate_2y) * 100
    st.metric("같은 조건 업소 중 2년 안에 폐업한 비율", f"{c.rate_2y * 100:.1f}%",
              delta=f"업종 전체 {c.overall_rate_2y * 100:.1f}% 대비 {diff:+.1f}%p", delta_color="inverse",
              label_visibility="collapsed")
    st.caption(f"{esc(c.industry)} · {esc(c.area_bin)}㎡ · {'지하' if c.underground else '지상'} · "
               f"표본 {c.n:,}곳")
    st.caption("주소와 무관 · 업종·면적·층이 같은 업소 기준")
    if c.small_sample:
        st.caption("참고용(표본 부족)")


def _card_risk(result, secs) -> None:
    st.markdown("**보조 위험 등급**")
    r = result.risk
    if r is None:
        _failed("위험 등급을 불러오지 못했습니다.")
        return
    st.badge(f"등급: {GRADE_LABEL.get(r.grade, '?')}", icon=GRADE_ICON.get(r.grade),
             color=GRADE_COLOR.get(r.grade, "gray"))
    st.caption("모델 추정이며 실측치를 보조합니다.")
    if r.divergence is not None and r.divergence.sentence:
        st.caption(esc(DIVERGENCE_NOTE + " " + r.divergence.sentence))


def _card_history(result, secs) -> None:
    st.markdown("**이 호실의 이력**")
    h = result.history
    if h is None:
        _failed("호실 이력을 불러오지 못했습니다.")
        return
    n_op = getattr(h, "n_operator_changes", None)
    if h.level == "none":
        value = "없음"
    elif n_op is not None:
        value = f"폐업 {h.n_closed}곳 · 교체 {n_op}번"
    else:
        value = f"폐업 {h.n_closed}곳"
    st.metric("폐업한 업소", value, label_visibility="collapsed")
    st.caption(f"판정 수준: {LEVEL_LABEL.get(h.level, '확인 불가')}")
    if h.level != "none" and h.mean_months is not None:
        st.markdown(f"{h.n_closed}번 바뀜, 평균 {h.mean_months:.1f}개월")
    if h.has_open_business:
        st.caption("현재 영업 중인 업소가 있습니다.")
    if h.level != "none":
        st.caption("전체 문장은 아래 '자세히 보기'에서 볼 수 있습니다.")


def _history_detail(result, secs) -> None:
    h = result.history
    if h is None:
        return
    st.markdown("**이 호실의 이력**")
    if "history" in secs:
        _lines(secs["history"], skip=(OPERATOR_NOTE,))
    n_op = getattr(h, "n_operator_changes", None)
    if n_op is not None:
        sure = getattr(h, "n_operator_changes_sure", None)
        sure_txt = f"(확실 {sure}번)" if sure is not None else ""
        st.markdown(f"폐업 {h.n_closed}곳 · 지금 인허가 안 운영자 교체 {n_op}번{sure_txt}")
        tenure = TENURE_LABEL.get(getattr(h, "operator_tenure_bin", None) or "")
        if n_op >= 3 and tenure:
            st.markdown(f"지난 운영자 운영 기간: {tenure}")
        st.caption(OPERATOR_NOTE)

def render_result(outcome) -> None:
    """결과: 핵심 카드 3개, 확인 질문, 접힌 상세, 안내."""
    result, report = outcome.result, outcome.report
    secs = {s.key: s for s in report.sections}

    stale = stale_message(outcome)
    if stale:
        st.warning(stale)

    if result.errors:
        notes = []
        for code in result.errors:
            m = PARTIAL_ERR.get(code, "일부 정보를 불러오지 못했습니다.")
            if m not in notes:
                notes.append(m)
        st.warning(" ".join(notes))

    cols = st.columns(3)
    for col, card in zip(cols, (_card_cohort, _card_risk, _card_history)):
        with col:
            with st.container(border=True, height=CARD_HEIGHT):
                card(result, secs)

    if "questions" in secs:
        st.subheader(esc(secs["questions"].title))
        for line in secs["questions"].lines:
            st.markdown(f"- {esc(line)}")

    c, r, h = result.cohort, result.risk, result.history
    with st.expander("자세히 보기"):
        _history_detail(result, secs)
        if "cohort" in secs:
            _lines(secs["cohort"])
        if c is not None and (c.survival or c.timing):
            st.markdown("**같은 조건 업소의 생존 곡선**")
            if c.survival:
                months = [k for k in (12, 24, 36) if k in c.survival]
                df = pd.DataFrame({"개업 후": ["0년"] + [f"{k // 12}년" for k in months],
                                   "생존 비율": [1.0] + [float(c.survival[k]) for k in months]})
                st.caption("개업 후 해마다 살아남은 업소 비율 (0년 = 100%)")
                st.altair_chart(survival_chart(df), width="stretch")
            if c.timing:
                labels = TIMING_LABELS[: len(c.timing)]
                st.caption("폐업 시기: 개업 후 6개월 구간마다 문을 닫은 업소 비율")
                df = pd.DataFrame({"구간": labels, "폐업 비율": [float(v) for v in c.timing]})
                st.altair_chart(timing_chart(df), width="stretch")
        if r is not None and r.factors:
            st.markdown("**등급 요인**")
            for f in r.factors:
                way = "등급을 높이는 쪽" if f.contribution > 0 else "등급을 낮추는 쪽"
                st.markdown(f"- {esc(FEATURE_LABEL.get(f.feature, f.feature))}: {way}")
        if h is not None and h.entries:
            st.markdown("**역대 업소 목록**")
            for e in h.entries:
                st.markdown(f"- {esc(e.label)} · {esc(e.industry)} · "
                            f"{esc(e.open_ym)} ~ {esc(e.close_ym)} · {e.months:.1f}개월")
        st.markdown("**서울시 상권분석서비스**")
        st.link_button("서울시 상권분석서비스에서 동네 정보 보기", SEOUL_URL)

    if "notice" in secs:
        for line in secs["notice"].lines:
            st.caption(esc(line))
    else:
        st.caption("과거 통계이며 자리의 가치를 평가하지 않습니다.")


SOURCES = (
    "출처: 인허가 - 행정안전부 지방행정인허가(공공데이터포털) 일반음식점·휴게음식점 · "
    "상권 - 서울시 우리마을가게 상권분석서비스(서울 열린데이터광장)",
    "운영자 변경 - 식품의약품안전처 음식점 업소 인허가 변경 정보(공공데이터포털 15145167) · "
    "행정동 경계 - 통계청 SGIS, vuski/admdongkor (CC BY 4.0) · 지도·주소 - 카카오",
)


def render_sources() -> None:
    for line in SOURCES:
        st.caption(line)  # 고정 문구라 escape 하지 않는다

