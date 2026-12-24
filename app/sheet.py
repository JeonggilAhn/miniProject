"""중개사 상담용 한 장 (interfaces 3.13). 리포트 문장과 result 숫자만 쓰는 A4 인쇄용 HTML.

외부 폰트·스크립트·이미지 없음. 상호·월일·대표자명·입력 원문 없음.
"""
from __future__ import annotations

import datetime as _dt
import html
import math
import re
from pathlib import Path

from core.pipeline import QUESTIONS_CAVEAT

TITLE = "이 가게 자리, 괜찮을까?"
DISCLAIMER = "공공데이터 기반 참고 자료이며 계약 판단을 대신하지 않습니다."
NOT_EVAL = "지금 영업 중인 운영자를 평가하는 자료가 아닙니다."
OPERATOR_NOTE = "운영자 교체 수는 법인 대표 변경까지 세어 실제보다 많을 수 있습니다."
LEVEL_LABEL = {"spot": "이 호실 기록", "floor": "같은 층 기록", "building": "같은 건물 기록"}
COMPACT_OVER = 5  # 질문이 이 수를 넘으면 답 줄·메모 줄을 줄여 한 장에 가깝게
SOURCE = ("출처: 식품 인허가 공공데이터(일반·휴게음식점), 서울시 상권분석서비스. "
          "폐업률·이력은 공공데이터 과거 기록이고, 참고 등급은 같은 자료로 만든 모델 추정값입니다. "
          "어느 쪽도 이 자리의 미래를 보장하지 않습니다.")
GRADE_LABEL = {"low": "낮음", "mid": "보통", "high": "높음"}

SHEET_CSS = """
@page { size: A4; margin: 14mm }
* { box-sizing: border-box }
body { font-family: "Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif;
  color: #000; background: #fff; font-size: 10.5pt; line-height: 1.45; margin: 0 auto; max-width: 182mm }
html, body { -webkit-print-color-adjust: exact; print-color-adjust: exact }
.head { display: flex; align-items: center; gap: 3mm; border-bottom: 0.8mm solid #1E5F8A; padding-bottom: 2mm }
.head svg { width: 11mm; height: 11mm; flex: none }
.head .date { margin-left: auto; font-size: 9pt; color: #333 }
h1 { font-size: 16pt; margin: 0; color: #1E5F8A }
h2 { font-size: 11.5pt; margin: 4mm 0 1.5mm; border-bottom: 1px solid #bbb; padding-bottom: 0.8mm; color: #1E5F8A }
.meta { font-size: 9pt; color: #333; margin-top: 1.5mm }
.cond { border: 1px solid #bbb; padding: 2mm 3mm; margin-top: 3mm; font-weight: 600 }
.tiles { display: flex; gap: 3mm; margin-top: 3mm }
.tile { flex: 1; border: 1px solid #bbb; padding: 2mm 3mm; break-inside: avoid }
.tile b { display: block; font-size: 14pt; color: #1E5F8A }
.tile.warn b { color: #6D4AC9 }
.tile span { font-size: 9pt; color: #333 }
ol.q { list-style: none; margin: 0; padding: 0 }
ol.q li { margin: 0 0 2.5mm; break-inside: avoid }
.num { display: inline-block; min-width: 5mm; height: 5mm; line-height: 5mm; border-radius: 50%; background: #C0365F; color: #fff; text-align: center; font-size: 8.5pt; font-weight: 700; margin-right: 1.5mm }
.box { display: inline-block; width: 4mm; height: 4mm; border: 1px solid #000; margin-right: 2mm; vertical-align: -0.5mm }
.line { border-bottom: 1px solid #bbb; height: 6mm }
.memo { border-bottom: 1px solid #ccc; height: 7mm }
.cav { font-size: 9pt; color: #333; margin: 1mm 0 0 }
p { margin: 0 0 1mm }
.src { margin-top: 4mm; font-size: 8.5pt; color: #333; border-top: 1px solid #bbb; padding-top: 1.5mm }
@media print { body { max-width: none } .line { height: 5.5mm } }
"""


MEMO_LINES = 6
MEMO_LINES_COMPACT = 3
_LOGO_PATH = Path(__file__).resolve().parent / "assets" / "logo_icon.svg"


def _logo_svg() -> str:
    """Local logo inlined (no external request); xmlns dropped since HTML parses inline svg."""
    try:
        svg = _LOGO_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""
    return re.sub(r'\s+xmlns="[^"]*"', "", svg)

def _e(x) -> str:
    return html.escape(str(x), quote=True)


def _sec_lines(report, key: str) -> tuple:
    for s in getattr(report, "sections", ()):
        if s.key == key:
            return tuple(s.lines)
    return ()


def _summary(result, demo: bool) -> str:
    from app.screens import _input_summary  # 같은 요약(번지·행정동 없음), 순환 import 피하려고 지연
    return _input_summary(result, demo)


def _tile(value: str, label: str, warn: bool = False) -> str:
    cls = "tile warn" if warn else "tile"
    return f'<div class="{cls}"><b>{_e(value)}</b><span>{_e(label)}</span></div>'


def _tiles(result) -> str:
    c, r, h = result.cohort, result.risk, result.history
    rate = getattr(c, "rate_2y", None) if c is not None else None
    if c is not None and rate is not None and math.isfinite(rate):
        label = f"같은 조건 2년 내 폐업률 ({c.n:,}곳)"
        if getattr(c, "small_sample", False):
            label += " · 30곳 미만, 참고용"
        t1 = _tile(f"{rate * 100:.1f}%", label)
    else:
        t1 = _tile("-", "같은 조건 기록 부족")
    if r is not None:
        label = "참고 등급 (모델 추정)"
        if getattr(r, "divergence", None):
            label += " · 실측과 다름"
        t2 = _tile(GRADE_LABEL.get(r.grade, "-"), label, warn=r.grade == "high")
    else:
        t2 = _tile("-", "참고 등급 (자료 없음)")
    n_op = None
    if h is not None and getattr(h, "level", "none") != "none":
        sub = f"폐업 {h.n_closed}곳"
        n_op = getattr(h, "n_operator_changes", None)
        if n_op is not None:
            sub += f" · 교체 {n_op}번"
        t3 = _tile(sub, LEVEL_LABEL.get(h.level, "이 자리 기록"))
    else:
        t3 = _tile("기록 없음", "이 자리 기록")
    note = f'<p class="cav">{_e(OPERATOR_NOTE)}</p>' if n_op is not None else ""
    return f'<div class="tiles">{t1}{t2}{t3}</div>{note}'


def _question_lines(report) -> list:
    return [x for x in _sec_lines(report, "questions") if x != QUESTIONS_CAVEAT]


def _questions(report) -> str:
    lines = _question_lines(report)
    if not lines:
        return ""
    line_html = '<div class="line"></div>'
    n_lines = 1 if len(lines) > COMPACT_OVER else 2
    items = "".join(
        f'<li><span class="box"></span><span class="num">{i}</span>{_e(x)}'
        f'{line_html * n_lines}</li>'
        for i, x in enumerate(lines, 1))
    return f'<h2>계약 전 확인 질문</h2><ol class="q">{items}</ol><p class="cav">{_e(QUESTIONS_CAVEAT)}</p>'


def consult_sheet_html(result, report, demo: bool) -> str:
    today = _dt.date.today().isoformat()
    n_memo = MEMO_LINES_COMPACT if len(_question_lines(report)) > COMPACT_OVER else MEMO_LINES
    hist = _sec_lines(report, "history")
    hist_html = "".join(f"<p>{_e(x)}</p>" for x in hist)
    body = [
        f'<div class="head">{_logo_svg()}<h1>{_e(TITLE)}</h1><span class="date">만든 날짜 {_e(today)}</span></div>',
        f'<div class="meta">{_e(DISCLAIMER)}<br>{_e(NOT_EVAL)}</div>',
        f'<div class="cond">{_e(_summary(result, demo))}</div>',
        _tiles(result),
        _questions(report),
    ]
    if hist_html:
        body.append(f"<h2>호실 이력 요약</h2>{hist_html}")
    # free space for notes taken during the consultation (paper use)
    body.append("<h2>상담 메모</h2>" + '<div class="memo"></div>' * n_memo)
    body.append(f'<div class="src">{_e(SOURCE)}</div>')
    return ('<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">'
            f"<title>{_e(TITLE)} 상담용 한 장</title><style>{SHEET_CSS}</style></head>"
            f"<body>{''.join(body)}</body></html>")

