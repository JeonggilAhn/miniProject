"""고정 CSS. 데이터·입력값을 넣지 않는 리터럴 상수 하나만 st.html 로 한 번 넣는다."""
import streamlit as st

CSS = """<style>
.stApp, .stApp button, .stApp input { font-family: 'Pretendard', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif; }
.stApp { background: #F4F8F8; color: #1B2A2C; }
[data-testid="stSidebar"] { background: #E3F3F4; }
.st-key-banner { background: #1F6F75; border-radius: 20px; padding: 24px 28px; }
.st-key-banner p, .st-key-banner span, .st-key-banner div { color: #FFFFFF; }
.st-key-banner_small p { font-size: 14px; opacity: .85; margin: 0; }
.st-key-banner_big p { font-size: 30px; font-weight: 700; line-height: 1.35; margin: 6px 0; }
.st-key-banner_sub p { font-size: 14px; opacity: .9; margin: 0; }
div[class*="st-key-opc_"] { border-radius: 8px; padding: 8px 4px !important; min-height: 36px;
  display: flex !important; align-items: center !important; justify-content: center !important; gap: 0 !important; }
div[class*="st-key-opc_"] > div { width: 100%; }
div[class*="st-key-opc_"] p { font-size: 13px; font-weight: 600; margin: 0 !important; line-height: 1.2;
  text-align: center; width: 100%; }
[class*="st-key-opc_lt1y"] { background: #F6D5CF; } [class*="st-key-opc_lt1y"] p { color: #8A2A1B; }
[class*="st-key-opc_1to3y"] { background: #FBE7C6; } [class*="st-key-opc_1to3y"] p { color: #7A4B00; }
[class*="st-key-opc_ge3y"] { background: #CFE8E9; } [class*="st-key-opc_ge3y"] p { color: #1F6F75; }
[class*="st-key-opc_now"] { border: 1.5px dashed #1F6F75; } [class*="st-key-opc_now"] p { color: #1F6F75; }
div[class*="st-key-tlrow_"] { border-radius: 10px; padding: 10px 14px !important; margin-bottom: 6px;
  border-left: 4px solid #C9D9DA; background: #FFFFFF; }
div[class*="st-key-tlrow_"] p { margin: 0 !important; font-size: 14px; }
div[class*="st-key-tlrow_closed"] { border-left-color: #8A9A9C; }
div[class*="st-key-tlrow_operator"] { border-left-color: #2A8A91; }
div[class*="st-key-tlrow_short"] { border-left-color: #C0392B; background: #FDF1EF; }
div[class*="st-key-tlrow_now"] { border-left-color: #1F6F75; background: #E8F3F4; }
.st-key-opsum p { font-size: 15px; font-weight: 700; margin: 6px 0 0; }
.st-key-banner_note { margin-top: 10px; padding-top: 10px; border-top: 1px solid rgba(255,255,255,.35); }
.st-key-banner_note p { font-size: 14px; font-weight: 600; margin: 0; }
[class*="st-key-card"], [class*="st-key-qrow_"], [class*="st-key-panel"], .st-key-timeline {
  background: #FFFFFF; border: 0; border-radius: 16px; padding: 16px 18px;
  box-shadow: 0 1px 2px rgba(16,42,44,.06), 0 4px 16px rgba(16,42,44,.05);
}
[class*="st-key-qrow_"] [data-testid="stColumn"]:first-child { flex: 0 0 44px !important; width: 44px !important; min-width: 44px !important; }
[class*="st-key-qnum_"] { width: 32px !important; height: 32px !important; min-width: 32px !important; border-radius: 50%; background: #1F6F75; display: flex; align-items: center; justify-content: center; flex: none; padding: 0; margin-top: -2px; overflow: hidden; }
[class*="st-key-qnum_"] [data-testid="stMarkdownContainer"] { margin: 0; padding: 0; }
[class*="st-key-qnum_"] p { color: #FFFFFF; font-weight: 700; text-align: center; line-height: 1; font-size: 15px; margin: 0; padding: 0; }
[class*="st-key-gradebig_"] p { font-size: 22px; font-weight: 700; line-height: 1.2; margin: 0; }
.st-key-gradebig_low p { color: #1E7A57; }
.st-key-gradebig_mid p { color: #A86400; }
.st-key-gradebig_high p { color: #B42318; }
[class*="st-key-gradebig_"][class*="_div"] p { color: #5B6B6D; font-size: 18px; }
[class*="st-key-bar_"] { height: 8px !important; min-height: 8px; border-radius: 4px; background: #D9E4E5; padding: 0; overflow: hidden; }
.st-key-bar_on_low { background: #3BA17A; }
.st-key-bar_on_mid { background: #E0A030; }
.st-key-bar_on_high { background: #B42318; }
[class*="st-key-lbl_"] p { text-align: center; font-size: 12px; margin: 0; color: #6B7B7D; }
.st-key-lbl_on_low p { color: #1E7A57; font-weight: 700; }
.st-key-lbl_on_mid p { color: #A86400; font-weight: 700; }
.st-key-lbl_on_high p { color: #B42318; font-weight: 700; }
[class*="st-key-tl_"] { background: #E3F3F4; border-radius: 12px; padding: 10px 14px; }
[class*="st-key-tlarrow_"] p { text-align: center; font-size: 22px; line-height: 1; margin: 0; color: #2A8A91; font-weight: 700; }
.st-key-tlnow { background: #1F6F75; border-radius: 12px; padding: 10px 14px; }
.st-key-tlnow p { color: #FFFFFF; }
</style>"""


def inject() -> None:
    st.html(CSS)
