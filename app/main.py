"""이 자리, 괜찮을까? 화면. 실행: streamlit run app/main.py"""
import os
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import streamlit as st  # noqa: E402

if os.environ.get("SITE_FAKE_BACKEND") != "1":
    try:  # runtime keys only (KAKAO_REST_KEY, GROQ_API_KEY); existing env wins
        from core import load_runtime_keys  # noqa: E402
        load_runtime_keys()
    except ImportError:
        pass

from app import backend_adapter, screens  # noqa: E402

st.set_page_config(page_title="이 자리, 괜찮을까?", layout="wide")
st.title("이 자리, 괜찮을까?")
st.caption("서울 음식점·카페 자리의 같은 조건 폐업률과 호실 이력을 봅니다")
if backend_adapter.USING_FAKE:
    st.info("개발용 가짜 결과입니다. 숫자는 의미가 없습니다.")

screens.render_map_picker()  # 주소 칸보다 먼저 그려야 클릭 결과를 칸에 채울 수 있다
raw = screens.render_form()
if raw is not None:
    with st.spinner("분석 중입니다."):
        # apply_tier 이후 결과만 보관한다 (이전 전체 결과는 두지 않음).
        st.session_state["outcome"] = backend_adapter.analyze(raw, tier="member")
        screens.mark_analyzed()
    before = st.session_state.get("map_center")
    if st.session_state["outcome"].status == "ok":
        screens.remember_location(st.session_state["outcome"])  # 좌표만, 지도 중심·마커용
    if st.session_state.get("map_center") != before:
        st.rerun()  # 지도가 본문 위쪽이라 새 좌표를 반영하려면 한 번 더 그린다

outcome = st.session_state.get("outcome")
if outcome is not None:
    if outcome.status == "ok":
        screens.render_result(outcome)
    else:
        screens.render_failure(outcome)
screens.render_sources()

