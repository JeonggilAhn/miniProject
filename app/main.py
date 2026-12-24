"""이 가게 자리, 괜찮을까? 화면. 실행: streamlit run app/main.py"""
import os
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import streamlit as st  # noqa: E402

if os.environ.get("SITE_FAKE_BACKEND") != "1":
    try:  # runtime keys only (Kakao, Groq); existing env wins
        from core import load_runtime_keys  # noqa: E402
        load_runtime_keys()
    except ImportError:
        pass

_ASSETS = Path(__file__).resolve().parent / "assets"
st.set_page_config(page_title="이 가게 자리, 괜찮을까?", page_icon=str(_ASSETS / "logo_icon.png"), layout="wide")
try:
    from app import backend_adapter  # noqa: E402
except ImportError:
    st.error("분석 모듈(core)을 불러오지 못했어요. 프로젝트 폴더에서 base 환경(Python 3.12+)으로 "
             "`streamlit run app/main.py`를 실행해 주세요.")
    st.stop()
from app import screens, style  # noqa: E402

style.inject()
if backend_adapter.USING_FAKE:
    st.info("개발용 가짜 결과입니다. 숫자는 의미가 없습니다.")

tier, demo = screens.render_header()

# 보기 전환·시연 모드가 바뀌면 마지막 입력(raw)만으로 다시 분석한다. 전체 결과는 보관하지 않는다.
if st.session_state.get("applied_view") not in (None, (tier, demo)):
    last_raw = st.session_state.get("last_raw")
    prev = st.session_state.get("outcome")
    if last_raw is not None and prev is not None and prev.status == "ok":
        with st.spinner("보기를 바꾸는 중이에요."):
            new = backend_adapter.analyze(last_raw, tier=tier, demo_mode=demo)
        if new.status == "ok":
            st.session_state["outcome"] = new
        else:
            # 다른 보기(시연 설정)로 만든 이전 결과를 남기지 않는다: 지우고 다시 분석하게 한다
            st.session_state.pop("outcome", None)
            st.warning("보기를 바꾸지 못했어요. 이전 결과는 지웠으니 분석을 다시 눌러 주세요.")
st.session_state["applied_view"] = (tier, demo)

outcome = st.session_state.get("outcome")
collapsed = (outcome is not None and outcome.status == "ok"
             and not st.session_state.get("edit_open", False))
if collapsed:
    screens.render_summary_bar(outcome)
raw = screens.render_input_card(collapsed)  # 숨겨도 그려 두어 위젯 값이 남는다
if raw is not None:
    with st.spinner("살펴보는 중이에요."):
        # apply_tier 이후 결과만 보관한다 (이전 전체 결과는 두지 않음). 마지막 입력 raw만 따로 둔다.
        st.session_state["last_raw"] = raw
        st.session_state["outcome"] = backend_adapter.analyze(raw, tier=tier, demo_mode=demo)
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
