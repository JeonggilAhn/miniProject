"""고정 CSS. 데이터·입력값을 넣지 않는 리터럴 상수 하나만 st.html 로 한 번 넣는다."""
import streamlit as st

CSS = """<style>
.stApp, .stApp button, .stApp input { font-family: 'Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans KR', sans-serif; }
.stApp { background: #F6F9FC; color: #1B2433; }
.stApp p, .stApp label { font-size: 16px; }
[data-testid="stMainBlockContainer"] { max-width: 880px; margin: 0 auto; padding-top: 4.5rem; padding-bottom: 3rem; }
[data-testid="stHeader"] { background: transparent; }
.stApp [data-testid="stBaseButton-primary"], .stApp [data-testid="stFormSubmitButton"] button[kind="primary"] {
  background: #8DCDF2; border-color: #8DCDF2; color: #1B2433; font-weight: 700; border-radius: 12px; }
.stApp [data-testid="stBaseButton-primary"]:hover, .stApp [data-testid="stFormSubmitButton"] button[kind="primary"]:hover {
  background: #6BBBEA; border-color: #6BBBEA; color: #1B2433; }
.stApp [data-testid="stBaseButton-primary"] p { color: #1B2433; }
.stApp [data-testid="stBaseButton-secondary"] { border-radius: 10px; border-color: #DCE6EF; }
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p { color: #4A5563; }

.st-key-header p { margin: 0; }
.st-key-header h4 { color: #1E5F8A; margin: 0; padding: 0; }
.st-key-header [data-testid="stPopover"] button { padding: 2px 10px; min-height: 32px; font-size: 13px; border-radius: 10px; border-color: #DCE6EF; }
.st-key-lock_card { border-style: dashed; background: #FBFDFF; }
.st-key-lock_head p { font-size: 18px; font-weight: 700; color: #1E5F8A; margin: 0; }
.st-key-lock_items p { font-size: 14px; color: #4A5563; margin: 4px 0 0; }
.st-key-sales_head p { font-size: 20px; font-weight: 700; margin: 0; }
.st-key-sales_tag p { font-size: 12px; font-weight: 700; color: #6D4AC9; margin: 2px 0 0; }
.st-key-sales_big p { font-size: 38px; font-weight: 800; color: #1E5F8A; line-height: 1.2; margin: 8px 0 0; }
.st-key-sales_sub p { font-size: 13px; color: #4A5563; margin: 0; }

.st-key-hero, .st-key-facts, .st-key-story, [class*="st-key-qcard_"],
.st-key-summarybar, .st-key-inputcard, [class*="st-key-panel"], .st-key-sales_card, .st-key-lock_card {
  background: #FFFFFF; border: 1px solid #DCE6EF; border-radius: 16px; padding: 22px 24px; box-shadow: none; }
.st-key-summarybar { padding: 10px 16px; background: #8DCDF2; border-color: #8DCDF2; }
.st-key-summarybar p, .st-key-summarybar span { color: #1B2433; }
.st-key-hero { background: #EAF5FC; border: 0; border-left: 6px solid #8DCDF2; }
.st-key-summarybar p { margin: 0; font-weight: 600; }
.st-key-inputcard_hidden { display: none !important; }
[class*="st-key-panel"] { padding: 14px 16px; }
.st-key-areanotice { background: #F4F0FC; border: 1px solid #D9CFF5; border-left: 5px solid #6D4AC9; border-radius: 12px; padding: 14px 18px; }
.st-key-areanotice p { margin: 0; }

.st-key-hero_eyebrow p { font-size: 13px; font-weight: 700; color: #1E5F8A; margin: 0; letter-spacing: .02em; }
.st-key-hero_head p { font-size: 28px; word-break: keep-all; font-weight: 800; line-height: 1.35; margin: 4px 0 0; }
.st-key-hero_pct p { font-size: 52px; white-space: nowrap; font-weight: 800; color: #1E5F8A; text-align: right; line-height: 1; margin: 0; }
.st-key-hero_pctlabel p { font-size: 12px; color: #4A5563; text-align: right; margin: 0; }
.st-key-hero_basis p { font-size: 14px; color: #4A5563; margin: 0; }
[class*="st-key-chip_"] { width: fit-content; border-radius: 999px; padding: 2px 12px; background: #EAF5FC; }
[class*="st-key-chip_"] p { font-size: 13px; font-weight: 700; color: #1E5F8A; margin: 0; }
.st-key-chip_div { background: #F1ECFD; }
.st-key-chip_div p { color: #6D4AC9; }
.st-key-chip_pop { width: fit-content; }
.st-key-chip_pop button { background: #F1ECFD; border: 1px solid #D9CCF7; border-radius: 999px; padding: 2px 12px; min-height: 0; }
.st-key-chip_pop button p { font-size: 13px; font-weight: 700; color: #6D4AC9; }

[class*="st-key-st_title"] p { font-size: 20px; font-weight: 700; line-height: 1.4; margin: 0; }
[class*="st-key-st_title"] { margin-bottom: 4px; }
[class*="st-key-st_label"] p { font-size: 12px; font-weight: 700; color: #1E5F8A; margin: 0; }
.st-key-picto { margin: 14px 0 10px; flex-wrap: nowrap !important; gap: 8px !important; }
[class*="st-key-pc_"] { flex: 0 0 44px !important; width: 44px !important; height: 44px !important; min-height: 44px !important; min-width: 44px !important; border-radius: 10px;
  display: flex !important; align-items: center !important; justify-content: center !important; padding: 0 !important; }
[class*="st-key-pc_"] p { margin: 0 !important; line-height: 1; }
[class*="st-key-pc_"] p span[role="img"] { font-size: 26px !important; }
[class*="st-key-pc_"] [data-testid="stMarkdownContainer"] { margin: 0; }
[class*="st-key-pc_full"] { background: #1E5F8A; } [class*="st-key-pc_full"] p { color: #FFFFFF; }
[class*="st-key-pc_part"] p { color: #1B2433; }
/* 12/23: partial cell tinted by remainder (10% steps): light -> dark, same hue as full */
.st-key-pc_part10_0, .st-key-pc_part10_1, .st-key-pc_part10_2, .st-key-pc_part10_3, .st-key-pc_part10_4, .st-key-pc_part10_5, .st-key-pc_part10_6, .st-key-pc_part10_7, .st-key-pc_part10_8, .st-key-pc_part10_9 { background: #D9E4ED; }
.st-key-pc_part10_0 p, .st-key-pc_part10_1 p, .st-key-pc_part10_2 p, .st-key-pc_part10_3 p, .st-key-pc_part10_4 p, .st-key-pc_part10_5 p, .st-key-pc_part10_6 p, .st-key-pc_part10_7 p, .st-key-pc_part10_8 p, .st-key-pc_part10_9 p { color: #1E5F8A; }
.st-key-pc_part20_0, .st-key-pc_part20_1, .st-key-pc_part20_2, .st-key-pc_part20_3, .st-key-pc_part20_4, .st-key-pc_part20_5, .st-key-pc_part20_6, .st-key-pc_part20_7, .st-key-pc_part20_8, .st-key-pc_part20_9 { background: #C4D5E2; }
.st-key-pc_part20_0 p, .st-key-pc_part20_1 p, .st-key-pc_part20_2 p, .st-key-pc_part20_3 p, .st-key-pc_part20_4 p, .st-key-pc_part20_5 p, .st-key-pc_part20_6 p, .st-key-pc_part20_7 p, .st-key-pc_part20_8 p, .st-key-pc_part20_9 p { color: #1E5F8A; }
.st-key-pc_part30_0, .st-key-pc_part30_1, .st-key-pc_part30_2, .st-key-pc_part30_3, .st-key-pc_part30_4, .st-key-pc_part30_5, .st-key-pc_part30_6, .st-key-pc_part30_7, .st-key-pc_part30_8, .st-key-pc_part30_9 { background: #B0C7D7; }
.st-key-pc_part30_0 p, .st-key-pc_part30_1 p, .st-key-pc_part30_2 p, .st-key-pc_part30_3 p, .st-key-pc_part30_4 p, .st-key-pc_part30_5 p, .st-key-pc_part30_6 p, .st-key-pc_part30_7 p, .st-key-pc_part30_8 p, .st-key-pc_part30_9 p { color: #1E5F8A; }
.st-key-pc_part40_0, .st-key-pc_part40_1, .st-key-pc_part40_2, .st-key-pc_part40_3, .st-key-pc_part40_4, .st-key-pc_part40_5, .st-key-pc_part40_6, .st-key-pc_part40_7, .st-key-pc_part40_8, .st-key-pc_part40_9 { background: #9BB8CC; }
.st-key-pc_part40_0 p, .st-key-pc_part40_1 p, .st-key-pc_part40_2 p, .st-key-pc_part40_3 p, .st-key-pc_part40_4 p, .st-key-pc_part40_5 p, .st-key-pc_part40_6 p, .st-key-pc_part40_7 p, .st-key-pc_part40_8 p, .st-key-pc_part40_9 p { color: #1E5F8A; }
.st-key-pc_part50_0, .st-key-pc_part50_1, .st-key-pc_part50_2, .st-key-pc_part50_3, .st-key-pc_part50_4, .st-key-pc_part50_5, .st-key-pc_part50_6, .st-key-pc_part50_7, .st-key-pc_part50_8, .st-key-pc_part50_9 { background: #86A9C1; }
.st-key-pc_part50_0 p, .st-key-pc_part50_1 p, .st-key-pc_part50_2 p, .st-key-pc_part50_3 p, .st-key-pc_part50_4 p, .st-key-pc_part50_5 p, .st-key-pc_part50_6 p, .st-key-pc_part50_7 p, .st-key-pc_part50_8 p, .st-key-pc_part50_9 p { color: #1E5F8A; }
.st-key-pc_part60_0, .st-key-pc_part60_1, .st-key-pc_part60_2, .st-key-pc_part60_3, .st-key-pc_part60_4, .st-key-pc_part60_5, .st-key-pc_part60_6, .st-key-pc_part60_7, .st-key-pc_part60_8, .st-key-pc_part60_9 { background: #719AB6; }
.st-key-pc_part60_0 p, .st-key-pc_part60_1 p, .st-key-pc_part60_2 p, .st-key-pc_part60_3 p, .st-key-pc_part60_4 p, .st-key-pc_part60_5 p, .st-key-pc_part60_6 p, .st-key-pc_part60_7 p, .st-key-pc_part60_8 p, .st-key-pc_part60_9 p { color: #FFFFFF; }
.st-key-pc_part70_0, .st-key-pc_part70_1, .st-key-pc_part70_2, .st-key-pc_part70_3, .st-key-pc_part70_4, .st-key-pc_part70_5, .st-key-pc_part70_6, .st-key-pc_part70_7, .st-key-pc_part70_8, .st-key-pc_part70_9 { background: #5C8BAB; }
.st-key-pc_part70_0 p, .st-key-pc_part70_1 p, .st-key-pc_part70_2 p, .st-key-pc_part70_3 p, .st-key-pc_part70_4 p, .st-key-pc_part70_5 p, .st-key-pc_part70_6 p, .st-key-pc_part70_7 p, .st-key-pc_part70_8 p, .st-key-pc_part70_9 p { color: #FFFFFF; }
.st-key-pc_part80_0, .st-key-pc_part80_1, .st-key-pc_part80_2, .st-key-pc_part80_3, .st-key-pc_part80_4, .st-key-pc_part80_5, .st-key-pc_part80_6, .st-key-pc_part80_7, .st-key-pc_part80_8, .st-key-pc_part80_9 { background: #487DA0; }
.st-key-pc_part80_0 p, .st-key-pc_part80_1 p, .st-key-pc_part80_2 p, .st-key-pc_part80_3 p, .st-key-pc_part80_4 p, .st-key-pc_part80_5 p, .st-key-pc_part80_6 p, .st-key-pc_part80_7 p, .st-key-pc_part80_8 p, .st-key-pc_part80_9 p { color: #FFFFFF; }
.st-key-pc_part90_0, .st-key-pc_part90_1, .st-key-pc_part90_2, .st-key-pc_part90_3, .st-key-pc_part90_4, .st-key-pc_part90_5, .st-key-pc_part90_6, .st-key-pc_part90_7, .st-key-pc_part90_8, .st-key-pc_part90_9 { background: #336E95; }
.st-key-pc_part90_0 p, .st-key-pc_part90_1 p, .st-key-pc_part90_2 p, .st-key-pc_part90_3 p, .st-key-pc_part90_4 p, .st-key-pc_part90_5 p, .st-key-pc_part90_6 p, .st-key-pc_part90_7 p, .st-key-pc_part90_8 p, .st-key-pc_part90_9 p { color: #FFFFFF; }
[class*="st-key-pc_empty"] { background: #EEF3F8; } [class*="st-key-pc_empty"] p { color: #93A3B3; }
[class*="st-key-tile_"] { background: #EAF5FC; border-radius: 14px; padding: 16px 14px !important; text-align: center; height: 100%; }
[class*="st-key-tile_"][class*="_warn"] { background: #F1ECFD; }
[class*="st-key-tileval_"] p { font-size: 34px; font-weight: 800; color: #1E5F8A; line-height: 1.1; margin: 0; text-align: center; }
[class*="st-key-tile_"][class*="_warn"] [class*="st-key-tileval_"] p { color: #6D4AC9; }
[class*="st-key-tilelbl_"] p { font-size: 14px; font-weight: 700; margin: 4px 0 0; text-align: center; }
[class*="st-key-tilesub_"] p { font-size: 12px; color: #4A5563; margin: 2px 0 0; text-align: center; }

.st-key-story_head p { font-size: 22px; font-weight: 700; margin: 0; }
.st-key-story_sub p { font-size: 14px; color: #4A5563; margin: 0; }
.st-key-story_rows { gap: 4px !important; margin: 10px 0 0 8px; padding-left: 18px; border-left: 2px solid #DCE6EF; }
div[class*="st-key-tlrow_"] { position: relative; padding: 8px 12px !important; border-radius: 12px; }
div[class*="st-key-tlrow_"]::before { content: ""; position: absolute; left: -26px; top: 50%; margin-top: -7px;
  width: 14px; height: 14px; border-radius: 50%; background: #93A3B3; border: 2px solid #FFFFFF; box-sizing: border-box; }
div[class*="st-key-tlrow_operator"]::before { background: #1E5F8A; }
div[class*="st-key-tlrow_short"] { background: #F1ECFD; }
div[class*="st-key-tlrow_short"]::before { background: #6D4AC9; }
div[class*="st-key-tlrow_now"] { background: #EAF5FC; }
div[class*="st-key-tlrow_now"]::before { background: #1E5F8A; }
[class*="st-key-tly_"] p { font-size: 14px; font-weight: 700; color: #4A5563; margin: 0; }
[class*="st-key-tls_"] p { font-size: 16px; margin: 0; }
[class*="st-key-tlb_"] p { font-size: 13px; color: #4A5563; text-align: right; margin: 0; }
div[class*="st-key-tlrow_short"] [class*="st-key-tlb_"] p { color: #6D4AC9; font-weight: 700; }
div[class*="st-key-tlrow_now"] [class*="st-key-tlb_"] p { color: #1E5F8A; font-weight: 700; }

.st-key-check_head p { font-size: 20px; font-weight: 700; margin: 0; }
[class*="st-key-qicon_"] { width: 36px !important; height: 36px !important; min-width: 36px !important; border-radius: 50%;
  background: #FDECF1; display: flex; align-items: center; justify-content: center; flex: none; padding: 0; overflow: hidden; }
[class*="st-key-qicon_"] p { color: #C0365F; margin: 0; line-height: 1; }
/* 12/23: 3rd accent (rose) = user's to-do (contract questions) only. blue = info, violet = caution */
[class*="st-key-qcard_"] { border-left: 4px solid #E89AB0 !important; }
.st-key-check_head strong { color: #C0365F; }
[class*="st-key-qcard_"] [data-testid="stCheckbox"] label:has(input:checked) > span:first-child {
  background-color: #C0365F !important; border-color: #C0365F !important; }
[class*="st-key-qcard_"] [data-testid="stColumn"]:first-child { flex: 0 0 48px !important; width: 48px !important; min-width: 48px !important; }
[class*="st-key-qcard_"] [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: 12px !important; }
[class*="st-key-qcard_"] [data-testid="stColumn"]:last-child { flex: 1 1 auto !important; min-width: 0 !important; width: auto !important; }

.st-key-footer, .st-key-footer_src { text-align: center; }
.st-key-footer p, .st-key-footer_src p { font-size: 12px; color: #4A5563; text-align: center; }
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
@media (max-width: 640px) {
  .st-key-picto { flex-wrap: wrap !important; gap: 6px !important; }
  [class*="st-key-pc_"] { flex: 0 0 36px !important; width: 36px !important; height: 36px !important; min-width: 36px !important; min-height: 36px !important; }
  [class*="st-key-pc_"] p span[role="img"] { font-size: 22px !important; }
  .st-key-hero_pct p { font-size: 36px; text-align: left; }
  .st-key-hero_pctlabel p { text-align: left; }
  /* narrow screens: scale the whole page one step down so long sentences wrap less (keeps relative sizes) */
  [data-testid="stMainBlockContainer"] { zoom: 0.9; }
  /* undo the narrow zoom on the map iframe (1/0.9) so click coordinates inside it stay true */
  [data-testid="stMainBlockContainer"] [data-testid="stCustomComponentV1"],
  [data-testid="stMainBlockContainer"] iframe[title*="kakao_map"] { zoom: 1.1111; }
}
</style>"""


def inject() -> None:
    st.html(CSS)
