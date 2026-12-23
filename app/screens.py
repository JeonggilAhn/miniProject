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
PRIMARY = "#1F6F75"
LEVEL_LABEL = {"spot": "이 호실 기준", "floor": "같은 층 기준 (호실 확정 아님)",
               "building": "같은 건물 기준 (층·호실 확정 아님)", "none": "기록 없음"}
HISTORY_TITLE = {
    "spot": "이 호실을 거쳐 간 업소",
    "floor": "같은 층을 거쳐 간 업소 (호실 확정 아님)",
    "building": "같은 건물을 거쳐 간 업소 (층·호실 확정 아님)",
    "none": "기록 없음",
}
CLOSED_PREFIX = {"spot": "", "floor": "같은 층 ", "building": "건물 "}
AREA_TOL = 0.15
AREA_DEFAULT = 30.0
UNLINKED_NOTE = "운영자 교체 정보 없음(식약처 변경 기록 없음)"
TENURE_LABEL = {"lt1y": "1년 미만", "1to3y": "1~3년", "ge3y": "3년 이상"}
OPERATOR_NOTE = "운영자 교체는 양도(권리금 거래)를 뜻하며, 장사가 잘돼서 넘긴 경우와 어려워서 넘긴 경우를 구분하지 못합니다. 법인 대표이사 변경까지 세어 실제보다 많게 나올 수 있습니다."
MAP_NOTICE = "지도를 움직이거나 클릭하면 보는 위치가 카카오로 전송됩니다."
SEOUL_CENTER = (37.5665, 126.9780)
CARD_HEIGHT = 330
DIVERGENCE_SHORT = "등급은 모델 추정이라 실측치와 다를 수 있습니다. 실측치를 먼저 보세요."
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
    text = base.mark_text(dy=-12, fontSize=12, color="#1B2A2C").encode(text=alt.Text("생존 비율:Q", format=".0%"))
    return (line + text).properties(height=260)


def timing_chart(df: pd.DataFrame) -> alt.LayerChart:
    """Closure share per 6-month bin, bins kept in time order, values labelled."""
    base = alt.Chart(df).encode(
        x=alt.X("구간:N", sort=list(df["구간"]), title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("폐업 비율:Q", axis=alt.Axis(format="%", tickCount=4), title=None),
        tooltip=["구간", alt.Tooltip("폐업 비율:Q", format=".1%")],
    )
    bars = base.mark_bar(color=AQUA, stroke=CHART_COLOR, strokeWidth=1, cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=36)
    text = base.mark_text(dy=-8, fontSize=12, color="#1B2A2C").encode(text=alt.Text("폐업 비율:Q", format=".1%"))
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
    "sales_load_failed": "매출 참고를 불러오지 못했습니다.",
    "cohort_failed": "같은 조건 실측치를 불러오지 못했습니다.",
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
        st.markdown("### 이 자리, 괜찮을까?")
        st.caption("서울 음식점·카페 자리의 같은 조건 폐업률과 호실 이력을 봅니다")
        st.header("입력")
        with st.form("site_form", border=False):
            address = st.text_input("주소 (도로명 또는 지번)", max_chars=100, placeholder="예: 노원로 123",
                                    key="addr_input")
            st.caption("주소는 카카오로 전송됩니다. 이름·연락처 등 개인정보는 입력하지 마세요.")
            floor = st.number_input("층 (지하 1층은 -1)", min_value=-3, max_value=50, value=1, step=1)
            if "area_pending" in st.session_state:  # 위젯을 그리기 전에만 값을 바꿀 수 있다
                st.session_state["area_input"] = st.session_state.pop("area_pending")
            st.session_state.setdefault("area_input", AREA_DEFAULT)
            area = st.number_input("면적(㎡)", min_value=5.0, max_value=1000.0, step=1.0, key="area_input",
                                   help="계약서·건축물대장의 영업장 면적 기준. 같은 호실 판정은 이 값의 ±15%로 합니다.")
            industry = st.pills("업종", INDUSTRIES, selection_mode="single", default=INDUSTRIES[0],
                                format_func=lambda x: f"{INDUSTRY_ICON.get(x, '')} {x}", key="industry_pill")
            franchise = st.segmented_control("가맹점 여부", ("아니오", "예"), selection_mode="single",
                                             default="아니오", key="franchise_btn")
            submitted = st.form_submit_button("분석", type="primary", width="stretch")
        if st.session_state.get("area_reset_note"):
            st.caption(f"새 주소라 앞 주소에서 가져온 면적 대신 기본값 {AREA_DEFAULT:g}㎡로 분석했습니다. "
                       "계약서 면적으로 바꿔 다시 분석하세요.")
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
    again = st.session_state.pop("reanalyze", False)  # 면적 안내 버튼이 켠 값
    if not submitted and not again:
        return None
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
    if any(abs(float(a) - mine) <= mine * AREA_TOL for a in areas):
        return ()
    return tuple(float(a) for a in areas)[:3]


def render_area_notice(result) -> None:
    areas = area_mismatch(result)
    if not areas:
        return
    shown = " · ".join(f"{a:.1f}㎡" for a in areas)
    st.info(f"같은 층 기록 면적: {shown}. 면적이 다르면 같은 호실로 보지 않습니다. "
            "계약서·건축물대장 면적으로 다시 분석해 보세요.")
    cols = st.columns(len(areas))
    for i, (col, a) in enumerate(zip(cols, areas)):
        with col:
            st.button(f"{a:.1f}㎡로 다시 분석", key=f"reanalyze_{i}", on_click=set_area_and_reanalyze, args=(a,))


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


def _industry_noun(industry: str) -> str:
    return "카페" if industry == "카페" else f"{industry}집"


def _round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


def banner_sentence(c) -> str:
    """배너 큰 문장. 10곳 중 k곳 (0이면 1곳 미만)."""
    k = _round_half_up(c.rate_2y * 10)
    head = f"같은 조건으로 문을 연 {_industry_noun(c.industry)} 10곳 중 "
    return head + ("1곳 미만이" if k <= 0 else f"{k}곳이") + " 2년 안에 문을 닫았습니다"


def _input_summary(result) -> str:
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



def divergence_banner(result) -> str | None:
    """실측치와 보조 등급이 엇갈릴 때 배너에 붙는 한 줄. 아니면 None."""
    r, c = result.risk, result.cohort
    if r is None or c is None or r.divergence is None or not r.divergence.sentence:
        return None
    return (f"보조 위험 등급은 '{GRADE_LABEL.get(r.grade, '?')}'으로 이 실측치({c.rate_2y * 100:.1f}%)와 다릅니다. "
            "판단은 실측치를 먼저 보세요.")


def render_banner(result) -> None:
    with st.container(key="banner"):
        c = result.cohort
        with st.container():
            with st.container(key="banner_small"):
                st.markdown(esc(_input_summary(result)))
            if c is None:
                with st.container(key="banner_big"):
                    st.markdown("같은 조건 실측치를 불러오지 못했습니다")
            elif c.small_sample:
                with st.container(key="banner_big"):
                    st.markdown("같은 조건 표본이 부족합니다")
                with st.container(key="banner_sub"):
                    st.markdown(f"{esc(c.industry)} · {esc(c.area_bin)}㎡ · {'지하' if c.underground else '지상'}, "
                                f"표본 {c.n:,}곳뿐이라 비율을 믿기 어렵습니다")
            else:
                diff = (c.rate_2y - c.overall_rate_2y) * 100
                with st.container(key="banner_big"):
                    st.markdown(esc(banner_sentence(c)))
                with st.container(key="banner_sub"):
                    st.markdown(f"{esc(c.industry)} · {esc(c.area_bin)}㎡ · {'지하' if c.underground else '지상'}, "
                                f"표본 {c.n:,}곳 · 서울 {esc(c.industry)} 전체 {c.overall_rate_2y * 100:.1f}%보다 "
                                f"{abs(diff):.1f}%p {'높음' if diff >= 0 else '낮음'}")
                note = divergence_banner(result)
                if note:
                    with st.container(key="banner_note"):
                        st.markdown(esc(note))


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
    st.caption(f"표본 {c.n:,}곳 · 주소와 무관, 업종·면적·층이 같은 업소 기준")
    if c.small_sample:
        st.caption("참고용(표본 부족)")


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


def _card_risk(result, secs) -> None:
    st.markdown("**보조 위험 등급**")
    r = result.risk
    if r is None:
        _failed("위험 등급을 불러오지 못했습니다.")
        return
    grades = ("low", "mid", "high")
    diverged = r.divergence is not None and bool(r.divergence.sentence)
    with st.container(key=f"gradebig_{r.grade}" + ("_div" if diverged else "")):
        st.markdown(GRADE_LABEL.get(r.grade, "?") + (" · 실측과 다름" if diverged else ""))
    bars = st.columns(3, gap="small")
    for col, g in zip(bars, grades):
        with col:
            st.container(key=f"bar_{'on' if r.grade == g else 'off'}_{g}", height=8)
    labels = st.columns(3, gap="small")
    for col, g in zip(labels, grades):
        with col:
            with st.container(key=f"lbl_{'on' if r.grade == g else 'off'}_{g}"):
                st.markdown(GRADE_LABEL[g])
    line = factor_summary(r, bool(getattr(result.query, "franchise", False)))
    if line:
        st.caption(esc(line))
    if r.divergence is not None and r.divergence.sentence:
        st.caption(DIVERGENCE_SHORT)
    else:
        st.caption("모델 추정이며 실측치를 보조합니다.")


def _card_history(result, secs) -> None:
    h = result.history
    if h is None:
        st.markdown("**이 호실의 이력**")
        _failed("호실 이력을 불러오지 못했습니다.")
        return
    st.markdown(f"**{HISTORY_TITLE.get(h.level, '이 호실의 이력')}**")
    n_op = getattr(h, "n_operator_changes", None)
    closed = (f"{CLOSED_PREFIX.get(h.level, '')}폐업 {h.n_closed}곳" if h.n_closed
              else f"{CLOSED_PREFIX.get(h.level, '')}폐업 기록 없음")
    if h.level == "none":
        value = "없음"
    elif n_op is not None:
        value = f"{closed} · 교체 {n_op}번"
    else:
        value = closed
    st.metric("폐업한 업소", value, label_visibility="collapsed")
    st.caption(f"판정 수준: {LEVEL_LABEL.get(h.level, '확인 불가')}")
    if h.level != "none" and h.mean_months is not None:
        st.markdown(f"{h.n_closed}번 바뀜, 평균 {h.mean_months:.1f}개월")
    if h.has_open_business:
        st.caption({"building": "이 건물에 영업 중인 업소가 있습니다.",
                    "floor": "같은 층에 영업 중인 업소가 있습니다."}.get(
            h.level, "현재 영업 중인 업소가 있습니다."))
    if h.level != "none":
        st.caption("전체 문장은 아래 '자세히 보기'에서 볼 수 있습니다.")


def _history_detail(result, secs) -> None:
    h = result.history
    if h is None:
        return
    st.markdown(f"**이력 상세 · {LEVEL_LABEL.get(h.level, '확인 불가')}**")
    if "history" in secs:
        _lines(secs["history"], skip=(OPERATOR_NOTE,))
    if getattr(h, "n_operator_changes", None):
        st.caption(OPERATOR_NOTE)


def _lines(section, skip=()) -> None:
    for line in section.lines:
        if line not in skip:
            st.markdown(esc(line))


def note_markdown(report) -> str:
    """내려받기용 노트. render_report 결과 문장만 (상호·원문 입력 없음)."""
    out = ["# 이 자리, 괜찮을까? 노트", ""]
    for s in report.sections:
        out.append(f"## {s.title}")
        out.extend(f"- {line}" for line in s.lines)
        out.append("")
    return "\n".join(out)


CHECK_ITEMS = ("권리금 금액·포함 항목", "시설 인수 목록", "비우는 날짜")


def render_questions(report, secs) -> None:
    sec = secs.get("questions")
    if sec is None:
        return
    head, btn = st.columns([4, 1], vertical_alignment="center")
    with head:
        st.subheader(esc(sec.title))
    with btn:
        st.download_button("노트 내려받기", data=note_markdown(report), file_name="site_note.md",
                           mime="text/markdown", key="dl_note")
    for i, line in enumerate(sec.lines, 1):
        with st.container(key=f"qrow_{i}"):
            num, body = st.columns([1, 14], vertical_alignment="top")
            with num:
                with st.container(key=f"qnum_{i}"):
                    st.markdown(str(i))
            with body:
                st.markdown(esc(line))
                if i == 1:
                    for j, item in enumerate(CHECK_ITEMS):
                        st.checkbox(item, key=f"chk_{j}")


def by_area_chart(rows) -> alt.LayerChart:
    data = pd.DataFrame({
        "구간": [f"{r.area_bin}㎡" for r in rows],
        "폐업률": [float(r.rate_2y) if r.rate_2y is not None else 0.0 for r in rows],
        "내 구간": [bool(r.is_mine) for r in rows],
        "라벨": [(f"{r.rate_2y * 100:.1f}%" if r.rate_2y is not None else "표본 부족")
                 + (" · 내 조건" if r.is_mine else "") for r in rows],
    })
    base = alt.Chart(data).encode(
        y=alt.Y("구간:N", sort=list(data["구간"]), title=None, axis=alt.Axis(labelAngle=0)),
        x=alt.X("폐업률:Q", axis=alt.Axis(format="%", tickCount=4), title=None),
        tooltip=["구간", "라벨"],
    )
    bars = base.mark_bar(cornerRadiusEnd=4, size=18).encode(
        color=alt.condition(alt.datum["내 구간"], alt.value(PRIMARY), alt.value("#B8DFE1")),
        opacity=alt.condition(alt.datum["내 구간"], alt.value(1.0), alt.value(0.95)),
    )
    text = base.mark_text(align="left", dx=4, fontSize=12, color="#1B2A2C").encode(text="라벨:N")
    return (bars + text).properties(height=230)


def _survival_block(c) -> None:
    if not c.survival:
        st.info("생존 곡선을 그릴 수 있는 표본이 부족합니다.")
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
    if rows:
        left, right = st.columns(2)
        with left:
            with st.container(key="panel_area"):
                st.markdown("**면적이 다르면? (과거 실측)**")
                st.caption("같은 업종·지상/지하 업소의 2년 내 폐업률. 조건을 바꾸면 위험이 줄어든다는 뜻은 아닙니다.")
                st.altair_chart(by_area_chart(rows), width="stretch")
        with right:
            with st.container(key="panel_surv"):
                st.markdown("**같은 조건 업소의 생존 곡선**")
                _survival_block(c)
    else:
        with st.container(key="panel_surv"):
            st.markdown("**같은 조건 업소의 생존 곡선**")
            _survival_block(c)


OP_CHIP = {"lt1y": "1년 미만", "1to3y": "1~3년", "ge3y": "3년 이상", "now": "지금"}
OP_CHAIN_COLS = 7


def op_chain_summary(h) -> str | None:
    """'지난 운영자 5명 중 2명이 1년 안에 넘김 · 서울 일식 평균 18%'. 구간이 없으면 None."""
    t = getattr(h, "operator_tenures", None)
    if not t:
        return None
    k = sum(1 for b in t if b == "lt1y")
    s = f"지난 운영자 {len(t)}명 중 {k}명이 1년 안에 넘김"
    share, ind = getattr(h, "operator_short_share", None), getattr(h, "open_industry", None)
    if share is not None and ind:
        s += f" · 서울 {esc(ind)} 평균 {share * 100:.0f}%"
    return s


def render_operator_chain(h) -> None:
    """지난 운영자별 운영 기간 구간을 순서대로 칩으로. 날짜·지금 운영자 기간은 보이지 않는다."""
    t = getattr(h, "operator_tenures", None)
    if not t:
        return
    with st.container(key="opchain"):
        st.markdown("**운영자가 이어진 순서** (지금 인허가 안, 운영 기간 구간)")
        chips = list(t) + ["now"]
        for start in range(0, len(chips), OP_CHAIN_COLS):
            cols = st.columns(OP_CHAIN_COLS, gap="small")
            for j, (col, b) in enumerate(zip(cols, chips[start:start + OP_CHAIN_COLS])):
                with col:
                    with st.container(key=f"opc_{b}_{start + j}"):
                        st.markdown(OP_CHIP[b])
        summary = op_chain_summary(h)
        if summary:
            with st.container(key="opsum"):
                st.markdown(summary)
        st.caption("1년 안에 넘긴 양도는 창업 실패일 가능성이 있지만, 이 자료로 확정할 수는 없습니다.")


def open_now_text(h) -> str:
    """'지금 영업 중 · 중국식 · 운영자 교체 5번(확실 4번)'. 업종·교체가 없으면 그 부분만 생략. 개업 시점·기간은 쓰지 않는다."""
    scope = getattr(h, "operator_scope", None) or ("floor" if getattr(h, "level", None) == "floor" else None)
    if getattr(h, "level", None) == "building" and scope != "building":
        return "이 건물에 영업 중인 업소가 있습니다"
    parts = [{"floor": "같은 층 영업 중", "building": "같은 건물 영업 중"}.get(scope, "지금 영업 중")]
    ind = getattr(h, "open_industry", None)
    if ind:
        parts.append(esc(ind))
    n_op = getattr(h, "n_operator_changes", None)
    if n_op is not None:
        sure = getattr(h, "n_operator_changes_sure", None)
        parts.append(f"운영자 교체 {int(n_op)}번" + (f"(확실 {int(sure)}번)" if sure is not None else ""))
    elif getattr(h, "operator_info", None) == "unlinked":
        parts.append(UNLINKED_NOTE)
    return " · ".join(parts)


OP_SAME_LICENCE = "같은 인허가"
OP_INDUSTRY_NOTE = "업종은 지금 인허가 기준입니다. 지난 운영자의 업종은 기록이 없어 알 수 없습니다."


def history_rows(h) -> list[dict]:
    """타임라인 행: 폐업 업소 + 지금 인허가 안 운영자들 + 지금. 시작 순서. 상호·월일은 없다.

    kind: closed(폐업) | operator(넘김) | now(지금 운영자).
    지금 운영자 시작 연도는 숨긴다(12/22 보안 결정): 지금 행은 연도 없이, 바로 앞 운영자는 끝 연도 없이.
    """
    rows = []
    for e in (getattr(h, "entries", None) or ()):
        rows.append({"kind": "closed", "start": str(e.open_ym)[:4], "end": str(e.close_ym)[:4],
                     "industry": e.industry, "badge": f"{e.months:.0f}개월 · 폐업", "short": e.months < 12})
    years = getattr(h, "operator_years", None)
    tenures = getattr(h, "operator_tenures", None) or ()
    sure = getattr(h, "operator_sure", None) or ()
    ind = getattr(h, "open_industry", None) or "업종 미상"
    if years:
        for k in range(len(years) - 1):
            b = tenures[k] if k < len(tenures) else None
            kind_txt = "넘김" if (k < len(sure) and sure[k]) else "넘김(추정)"
            end = str(years[k + 1]) if k + 1 < len(years) - 1 else ""
            rows.append({"kind": "operator", "start": str(years[k]), "end": end, "industry": OP_SAME_LICENCE,
                         "badge": f"{OP_CHIP.get(b, '기간 미상')} · {kind_txt}", "short": b == "lt1y"})
        rows.append({"kind": "now", "start": "", "end": "지금", "industry": ind,
                     "badge": "지금 영업 중", "short": False})
    elif getattr(h, "has_open_business", False) and (getattr(h, "level", None) != "building"
                                                     or getattr(h, "operator_scope", None) == "building"):
        rows.append({"kind": "now", "start": "", "end": "지금", "industry": getattr(h, "open_industry", None) or "",
                     "badge": "지금 영업 중", "short": False})
    rows.sort(key=lambda r: (r["start"] or "9999", r["kind"] == "now"))
    return rows


def render_timeline(result) -> None:
    h = result.history
    if h is None or h.level == "none":
        return
    rows = history_rows(h)
    if not rows:
        return
    with st.container(key="timeline"):
        st.markdown("**이 자리를 거쳐 간 가게**")
        st.caption(f"{LEVEL_LABEL.get(h.level, '')} · 연도·업종·운영 기간만 표시합니다 (상호 비공개)")
        if h.has_open_business:
            with st.container(key="tlnow"):
                st.markdown(open_now_text(h))
        for i, r in enumerate(rows):
            tone = "now" if r["kind"] == "now" else ("short" if r["short"] else r["kind"])
            with st.container(key=f"tlrow_{tone}_{i}"):
                c1, c2, c3 = st.columns([1.3, 1.4, 2.0], vertical_alignment="center")
                with c1:
                    st.markdown(f"**{(r['start'] + ' ~ ' + r['end']).strip()}**" if r["start"] else f"**{r['end']}**")
                with c2:
                    st.markdown(esc(r["industry"]))
                with c3:
                    st.markdown(esc(r["badge"]))
        summary = op_chain_summary(h)
        if summary:
            with st.container(key="opsum"):
                st.markdown(summary)
            st.caption("1년 안에 넘긴 양도는 창업 실패일 가능성이 있지만, 이 자료로 확정할 수는 없습니다.")
        if getattr(h, "operator_years", None):
            st.caption(OP_INDUSTRY_NOTE)
        if getattr(h, "n_operator_changes", None):
            st.caption(OPERATOR_NOTE)
        if h.level == "building" and getattr(h, "operator_scope", None) != "building" and h.has_open_business:
            st.caption("이 건물에 영업 중인 업소가 있지만 층·호실을 확정하지 못해 운영자 이력은 표시하지 않습니다.")


def render_result(outcome) -> None:
    """결과: 배너, 핵심 카드 3개, 확인 질문, 차트, 타임라인, 접힌 상세, 안내."""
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

    render_banner(result)

    cols = st.columns(3)
    for n, (col, card) in enumerate(zip(cols, (_card_cohort, _card_risk, _card_history)), 1):
        with col:
            with st.container(key=f"card{n}", height=CARD_HEIGHT):
                card(result, secs)

    render_area_notice(result)
    render_questions(report, secs)
    render_charts(result)
    render_timeline(result)

    c, r = result.cohort, result.risk
    with st.expander("자세히 보기"):
        _history_detail(result, secs)
        if "cohort" in secs:
            _lines(secs["cohort"])
        if c is not None and c.timing:
            labels = TIMING_LABELS[: len(c.timing)]
            st.caption("폐업 시기: 개업 후 6개월 구간마다 문을 닫은 업소 비율")
            df = pd.DataFrame({"구간": labels, "폐업 비율": [float(v) for v in c.timing]})
            st.altair_chart(timing_chart(df), width="stretch")
        if r is not None and r.divergence is not None and r.divergence.sentence:
            st.markdown("**등급과 실측치가 다른 이유**")
            st.markdown(esc(DIVERGENCE_NOTE + " " + r.divergence.sentence))
        if r is not None and r.factors:
            st.markdown("**등급 요인**")
            for f in r.factors:
                way = "등급을 높이는 쪽" if f.contribution > 0 else "등급을 낮추는 쪽"
                st.markdown(f"- {esc(FEATURE_LABEL.get(f.feature, f.feature))}: {way}")

    if "notice" in secs:
        for line in secs["notice"].lines:
            st.caption(esc(line))
    else:
        st.caption("과거 통계이며 자리의 가치를 평가하지 않습니다.")
    st.link_button("서울시 상권분석서비스에서 동네 정보 보기", SEOUL_URL)


SOURCES = (
    "출처: 인허가 - 행정안전부 지방행정인허가(공공데이터포털) 일반음식점·휴게음식점 · "
    "상권 - 서울시 우리마을가게 상권분석서비스(서울 열린데이터광장)",
    "운영자 변경 - 식품의약품안전처 음식점 업소 인허가 변경 정보(공공데이터포털 15145167) · "
    "행정동 경계 - 통계청 SGIS, vuski/admdongkor (CC BY 4.0) · 지도·주소 - 카카오",
)


def render_sources() -> None:
    for line in SOURCES:
        st.caption(line)  # 고정 문구라 escape 하지 않는다

