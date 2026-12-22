"""화면 조각. unsafe_allow_html 은 쓰지 않고 모든 문자열은 escape 한다."""
from __future__ import annotations

import re

import altair as alt
import pandas as pd
import streamlit as st

SEOUL_URL = "https://golmok.seoul.go.kr"
INDUSTRIES = ("한식", "분식", "경양식", "일식", "중국식", "호프·치킨", "카페")
GRADE_LABEL = {"low": "낮음", "mid": "보통", "high": "높음"}
GRADE_COLOR = {"low": "green", "mid": "orange", "high": "red"}
CHART_COLOR = "#4C78A8"

TIMING_LABELS = ["0~6개월", "6~12개월", "12~18개월", "18~24개월", "24~30개월", "30~36개월"]


def survival_chart(df: pd.DataFrame) -> alt.Chart:
    """Survival share from opening (0년 = 100%), y fixed to 0~100%."""
    return alt.Chart(df).mark_line(point=True, color=CHART_COLOR, strokeWidth=2).encode(
        x=alt.X("개업 후:N", sort=list(df["개업 후"]), title="개업 후"),
        y=alt.Y("생존 비율:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%"), title="살아남은 업소 비율"),
        tooltip=["개업 후", alt.Tooltip("생존 비율:Q", format=".1%")],
    )


def timing_chart(df: pd.DataFrame) -> alt.Chart:
    """Closure share per 6-month bin, bins kept in time order."""
    return alt.Chart(df).mark_bar(color=CHART_COLOR, cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        x=alt.X("구간:N", sort=list(df["구간"]), title="개업 후"),
        y=alt.Y("폐업 비율:Q", axis=alt.Axis(format="%"), title="폐업 비율"),
        tooltip=["구간", alt.Tooltip("폐업 비율:Q", format=".1%")],
    )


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


def render_form() -> dict | None:
    """입력 폼. 확인을 누르면 원시 dict, 아니면 None."""
    with st.form("site_form"):
        address = st.text_input("주소 (도로명 또는 지번)", max_chars=100, placeholder="예: 노원로 123")
        st.caption("주소는 카카오로 전송됩니다. 이름·연락처 등 개인정보는 입력하지 마세요.")
        c1, c2 = st.columns(2)
        floor = c1.number_input("층 (지하 1층은 -1)", min_value=-3, max_value=50, value=1, step=1)
        area = c2.number_input("면적(㎡)", min_value=5.0, max_value=1000.0, value=30.0, step=1.0,
                               help="계약서·건축물대장의 영업장 면적 기준. 같은 호실 판정은 이 값의 ±15%로 합니다.")
        c3, c4 = st.columns(2)
        industry = c3.selectbox("업종", INDUSTRIES)
        franchise = c4.radio("가맹점 여부", ("아니오", "예"), horizontal=True)
        submitted = st.form_submit_button("확인")
    if not submitted:
        return None
    return {
        "address": address,
        "floor": int(floor),
        "area": float(area),
        "industry": industry,
        "franchise": franchise == "예",
    }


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


def _lines(section) -> None:
    for line in section.lines:
        st.markdown(esc(line))


def _failed(msg: str) -> None:
    st.info(msg)


def render_result(outcome) -> None:
    """결과 화면. 순서: 실측치, 등급, 곡선, 호실 이력, 확인 질문, 링크·안내."""
    result, report = outcome.result, outcome.report
    secs = {s.key: s for s in report.sections}

    if result.errors:
        notes = []
        for code in result.errors:
            m = PARTIAL_ERR.get(code, "일부 정보를 불러오지 못했습니다.")
            if m not in notes:
                notes.append(m)
        st.warning(" ".join(notes))

    c = result.cohort
    st.subheader(esc(secs["cohort"].title) if "cohort" in secs else "같은 조건 업소의 실제 결과")
    if c is None:
        _failed("같은 조건 실측치를 불러오지 못했습니다.")
    else:
        if "cohort" in secs:
            _lines(secs["cohort"])
        if c.small_sample:
            st.caption("참고용(표본 부족)")

    r = result.risk
    st.subheader(esc(secs["risk"].title) if "risk" in secs else "보조 위험 등급")
    if r is None:
        _failed("위험 등급을 불러오지 못했습니다.")
    else:
        st.badge(f"등급: {GRADE_LABEL.get(r.grade, '?')}", color=GRADE_COLOR.get(r.grade, "gray"))
        if "risk" in secs:
            _lines(secs["risk"])
        if r.factors:
            for f in r.factors:
                way = "등급을 높이는 쪽" if f.contribution > 0 else "등급을 낮추는 쪽"
                st.markdown(f"- {esc(FEATURE_LABEL.get(f.feature, f.feature))}: {way}")

    if c is not None and (c.survival or c.timing):
        st.subheader("같은 조건 업소의 생존 곡선")
        if c.survival:
            months = [k for k in (12, 24, 36) if k in c.survival]
            df = pd.DataFrame({"개업 후": ["0년"] + [f"{k // 12}년" for k in months],
                               "생존 비율": [1.0] + [float(c.survival[k]) for k in months]})
            st.altair_chart(survival_chart(df), use_container_width=True)
        if c.timing:
            labels = TIMING_LABELS[: len(c.timing)]
            st.caption("폐업 시기 분포 (개업 후 6개월 구간별 폐업 비율)")
            df = pd.DataFrame({"구간": labels, "폐업 비율": [float(v) for v in c.timing]})
            st.altair_chart(timing_chart(df), use_container_width=True)

    h = result.history
    st.subheader(esc(secs["history"].title) if "history" in secs else "이 호실의 이력")
    if h is None:
        _failed("호실 이력을 불러오지 못했습니다.")
    else:
        if "history" in secs:
            _lines(secs["history"])
        if h.entries:
            for e in h.entries:
                st.markdown(f"- {esc(e.label)} · {esc(e.industry)} · "
                            f"{esc(e.open_ym)} ~ {esc(e.close_ym)} · {e.months:.1f}개월")
        elif h.has_open_business and "history" not in secs:
            st.markdown("현재 영업 중인 업소가 있습니다.")

    if "questions" in secs:
        st.subheader(esc(secs["questions"].title))
        for line in secs["questions"].lines:
            st.markdown(f"- {esc(line)}")

    st.divider()
    st.link_button("서울시 상권분석서비스에서 동네 정보 보기", SEOUL_URL)
    if "notice" in secs:
        for line in secs["notice"].lines:
            st.caption(esc(line))
    else:
        st.caption("과거 통계이며 자리의 가치를 평가하지 않습니다.")
