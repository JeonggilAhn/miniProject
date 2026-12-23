"""고정 CSS. 데이터·입력값을 넣지 않는 리터럴 상수 하나만 st.html 로 한 번 넣는다."""
import streamlit as st

CSS = """<style>
.stApp, .stApp button, .stApp input { font-family: 'Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans KR', sans-serif; }
.stApp { background: #FAF8F5; color: #1B2222; }
.stApp p, .stApp label { font-size: 16px; }
[data-testid="stMainBlockContainer"] { max-width: 880px; margin: 0 auto; padding-top: 4.5rem; padding-bottom: 3rem; }
[data-testid="stHeader"] { background: transparent; }
.stApp [data-testid="stBaseButton-primary"], .stApp [data-testid="stFormSubmitButton"] button[kind="primary"] {
  background: #005454; border-color: #005454; color: #FFFFFF; border-radius: 12px; }
.stApp [data-testid="stBaseButton-secondary"] { border-radius: 10px; border-color: #E4E0D8; }
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p { color: #4A5252; }

.st-key-header p { margin: 0; }
.st-key-header h4 { color: #005454; margin: 0; padding: 0; }
.st-key-header [data-testid="stPopover"] button { padding: 2px 10px; min-height: 32px; font-size: 13px; border-radius: 10px; border-color: #E4E0D8; }
.st-key-lock_card { border-style: dashed; background: #FDFCFA; }
.st-key-lock_head p { font-size: 18px; font-weight: 700; color: #005454; margin: 0; }
.st-key-lock_items p { font-size: 14px; color: #4A5252; margin: 4px 0 0; }
.st-key-sales_head p { font-size: 20px; font-weight: 700; margin: 0; }
.st-key-sales_tag p { font-size: 12px; font-weight: 700; color: #B85600; margin: 2px 0 0; }
.st-key-sales_big p { font-size: 38px; font-weight: 800; color: #005454; line-height: 1.2; margin: 8px 0 0; }
.st-key-sales_sub p { font-size: 13px; color: #4A5252; margin: 0; }

.st-key-hero, .st-key-facts, .st-key-story, [class*="st-key-qcard_"],
.st-key-summarybar, .st-key-inputcard, [class*="st-key-panel"], .st-key-sales_card, .st-key-lock_card {
  background: #FFFFFF; border: 1px solid #E4E0D8; border-radius: 16px; padding: 22px 24px; box-shadow: none; }
.st-key-summarybar { padding: 10px 16px; }
.st-key-summarybar p { margin: 0; font-weight: 600; }
.st-key-inputcard_hidden { display: none !important; }
[class*="st-key-panel"] { padding: 14px 16px; }

.st-key-hero_eyebrow p { font-size: 13px; font-weight: 700; color: #005454; margin: 0; letter-spacing: .02em; }
.st-key-hero_head p { font-size: 28px; word-break: keep-all; font-weight: 800; line-height: 1.35; margin: 4px 0 0; }
.st-key-hero_pct p { font-size: 52px; white-space: nowrap; font-weight: 800; color: #005454; text-align: right; line-height: 1; margin: 0; }
.st-key-hero_pctlabel p { font-size: 12px; color: #4A5252; text-align: right; margin: 0; }
.st-key-hero_basis p { font-size: 14px; color: #4A5252; margin: 0; }
[class*="st-key-chip_"] { width: fit-content; border-radius: 999px; padding: 2px 12px; background: #E0F2F1; }
[class*="st-key-chip_"] p { font-size: 13px; font-weight: 700; color: #005454; margin: 0; }
.st-key-chip_div { background: #FFF3E6; }
.st-key-chip_div p { color: #B85600; }

[class*="st-key-st_title"] p { font-size: 20px; font-weight: 700; line-height: 1.4; margin: 0; }
[class*="st-key-st_title"] { margin-bottom: 4px; }
[class*="st-key-st_label"] p { font-size: 12px; font-weight: 700; color: #005454; margin: 0; }
.st-key-picto { margin: 14px 0 10px; flex-wrap: nowrap !important; gap: 8px !important; }
[class*="st-key-pc_"] { flex: 0 0 44px !important; width: 44px !important; height: 44px !important; min-height: 44px !important; min-width: 44px !important; border-radius: 10px;
  display: flex !important; align-items: center !important; justify-content: center !important; padding: 0 !important; }
[class*="st-key-pc_"] p { margin: 0 !important; line-height: 1; }
[class*="st-key-pc_"] p span[role="img"] { font-size: 26px !important; }
[class*="st-key-pc_"] [data-testid="stMarkdownContainer"] { margin: 0; }
[class*="st-key-pc_full"] { background: #005454; } [class*="st-key-pc_full"] p { color: #FFFFFF; }
[class*="st-key-pc_part"] { background: #9CC7C4; } [class*="st-key-pc_part"] p { color: #FFFFFF; }
[class*="st-key-pc_empty"] { background: #EFECE6; } [class*="st-key-pc_empty"] p { color: #B9B3A6; }
[class*="st-key-tile_"] { background: #F7F5F1; border-radius: 14px; padding: 16px 14px !important; text-align: center; height: 100%; }
[class*="st-key-tile_"][class*="_warn"] { background: #FFF3E6; }
[class*="st-key-tileval_"] p { font-size: 34px; font-weight: 800; color: #005454; line-height: 1.1; margin: 0; text-align: center; }
[class*="st-key-tile_"][class*="_warn"] [class*="st-key-tileval_"] p { color: #B85600; }
[class*="st-key-tilelbl_"] p { font-size: 14px; font-weight: 700; margin: 4px 0 0; text-align: center; }
[class*="st-key-tilesub_"] p { font-size: 12px; color: #4A5252; margin: 2px 0 0; text-align: center; }

.st-key-story_head p { font-size: 22px; font-weight: 700; margin: 0; }
.st-key-story_sub p { font-size: 14px; color: #4A5252; margin: 0; }
.st-key-story_rows { gap: 4px !important; margin: 10px 0 0 8px; padding-left: 18px; border-left: 2px solid #E4E0D8; }
div[class*="st-key-tlrow_"] { position: relative; padding: 8px 12px !important; border-radius: 12px; }
div[class*="st-key-tlrow_"]::before { content: ""; position: absolute; left: -26px; top: 50%; margin-top: -7px;
  width: 14px; height: 14px; border-radius: 50%; background: #B9B3A6; border: 2px solid #FFFFFF; box-sizing: border-box; }
div[class*="st-key-tlrow_operator"]::before { background: #005454; }
div[class*="st-key-tlrow_short"] { background: #FFF3E6; }
div[class*="st-key-tlrow_short"]::before { background: #B85600; }
div[class*="st-key-tlrow_now"] { background: #E0F2F1; }
div[class*="st-key-tlrow_now"]::before { background: #005454; }
[class*="st-key-tly_"] p { font-size: 14px; font-weight: 700; color: #4A5252; margin: 0; }
[class*="st-key-tls_"] p { font-size: 16px; margin: 0; }
[class*="st-key-tlb_"] p { font-size: 13px; color: #4A5252; text-align: right; margin: 0; }
div[class*="st-key-tlrow_short"] [class*="st-key-tlb_"] p { color: #B85600; font-weight: 700; }
div[class*="st-key-tlrow_now"] [class*="st-key-tlb_"] p { color: #005454; font-weight: 700; }

.st-key-check_head p { font-size: 20px; font-weight: 700; margin: 0; }
[class*="st-key-qicon_"] { width: 36px !important; height: 36px !important; min-width: 36px !important; border-radius: 50%;
  background: #E0F2F1; display: flex; align-items: center; justify-content: center; flex: none; padding: 0; overflow: hidden; }
[class*="st-key-qicon_"] p { color: #005454; margin: 0; line-height: 1; }
[class*="st-key-qcard_"] [data-testid="stColumn"]:first-child { flex: 0 0 48px !important; width: 48px !important; min-width: 48px !important; }
[class*="st-key-qcard_"] [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: 12px !important; }
[class*="st-key-qcard_"] [data-testid="stColumn"]:last-child { flex: 1 1 auto !important; min-width: 0 !important; width: auto !important; }

.st-key-footer, .st-key-footer_src { text-align: center; }
.st-key-footer p, .st-key-footer_src p { font-size: 12px; color: #4A5252; text-align: center; }
/* Streamlit 기본 stMarkdownContainer margin-bottom:-16px 은 p margin 을 0 으로 둔 곳에서 상자를 16px 줄여 정렬을 깨뜨린다 */
[class*="st-key-tly_"] [data-testid="stMarkdownContainer"], [class*="st-key-tls_"] [data-testid="stMarkdownContainer"],
[class*="st-key-tlb_"] [data-testid="stMarkdownContainer"], [class*="st-key-pc_"] [data-testid="stMarkdownContainer"],
[class*="st-key-qicon_"] [data-testid="stMarkdownContainer"], [class*="st-key-tileval_"] [data-testid="stMarkdownContainer"],
[class*="st-key-tilelbl_"] [data-testid="stMarkdownContainer"], [class*="st-key-tilesub_"] [data-testid="stMarkdownContainer"],
[class*="st-key-hero_"] [data-testid="stMarkdownContainer"], [class*="st-key-chip_"] [data-testid="stMarkdownContainer"],
[class*="st-key-st_"] [data-testid="stMarkdownContainer"], .st-key-story_head [data-testid="stMarkdownContainer"],
.st-key-story_sub [data-testid="stMarkdownContainer"], .st-key-check_head [data-testid="stMarkdownContainer"],
.st-key-summarybar [data-testid="stMarkdownContainer"], .st-key-lock_head [data-testid="stMarkdownContainer"],
.st-key-lock_items [data-testid="stMarkdownContainer"], .st-key-sales_head [data-testid="stMarkdownContainer"],
.st-key-sales_tag [data-testid="stMarkdownContainer"], .st-key-sales_big [data-testid="stMarkdownContainer"],
.st-key-sales_sub [data-testid="stMarkdownContainer"] { margin-bottom: 0 !important; }
/* 아이콘 칸: 안쪽 상자까지 가운데로 */
[class*="st-key-pc_"] > *, [class*="st-key-qicon_"] > * { width: auto !important; flex: 0 0 auto !important; }
[class*="st-key-pc_"] p, [class*="st-key-qicon_"] p { display: flex; align-items: center; justify-content: center; }
[class*="st-key-pc_"] span[role="img"], [class*="st-key-qicon_"] span[role="img"] { display: block; line-height: 1; }
[class*="st-key-qicon_"] { display: flex !important; align-items: center !important; justify-content: center !important; padding: 0 !important; }
[class*="st-key-qicon_"] span[role="img"] { font-size: 20px !important; }
</style>"""


def inject() -> None:
    st.html(CSS)
