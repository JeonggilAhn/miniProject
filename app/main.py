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

from app import backend_adapter, screens, style  # noqa: E402

st.set_page_config(page_title="이 자리, 괜찮을까?", layout="wide")
style.inject()
if backend_adapter.USING_FAKE:
    st.info("개발용 가짜 결과입니다. 숫자는 의미가 없습니다.")

screens.render_header()

outcome = st.session_state.get("outcome")
collapsed = (outcome is not None and outcome.status == "ok"
             and not st.session_state.get("edit_open", False))
if collapsed:
    screens.render_summary_bar(outcome)
raw = screens.render_input_card(collapsed)  # 숨겨도 그려 두어 위젯 값이 남는다
if raw is not None:
    with st.spinner("살펴보는 중이에요."):
        # apply_tier 이후 결과만 보관한다 (이전 전체 결과는 두지 않음).
        st.session_state["outcome"] = backend_adapter.analyze(raw, tier="member")
        screens.mark_analyzed()
    if st.session_state["outcome"].status == "ok":
        screens.remember_location(st.session_state["outcome"])  # 좌표만, 지도 중심·마커용
        st.session_state["edit_open"] = False
        st.rerun()  # 입력 카드를 접고 요약 줄을 보여 준다

outcome = st.session_state.get("outcome")
if outcome is not None:
    if outcome.status == "ok":
        screens.render_result(outcome)
    else:
        screens.render_failure(outcome)
screens.render_sources()
