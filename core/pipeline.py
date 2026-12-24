"""run -> apply_tier -> render_report (template sentences only, no LLM)."""
from __future__ import annotations

import logging
import math
import re
from dataclasses import replace

from . import cohort as cohort_mod
from . import history as history_mod
from . import risk as risk_mod
from . import sales as sales_mod
from .artifacts import get_artifacts
from .questions import build_questions
from .types import (Location, Report, Sales, Section, SiteQuery, SiteResult, SpotHistory)

log = logging.getLogger("core.pipeline")

GOLMOK_URL = "https://golmok.seoul.go.kr"
GRADE_KO = {"low": "낮음", "mid": "보통", "high": "높음"}


def run(query: SiteQuery, loc: Location) -> SiteResult:
    """Partial failures leave the field None and add a code to errors. ArtifactError only for core data."""
    art = get_artifacts()
    errors: list[str] = list(art.errors)
    cohort = risk = hist = questions = None

    row = None
    try:
        row = cohort_mod.find_cell(art.cohort_table, query.industry, query.area, query.floor)
        if row is None:
            errors.append("cohort_missing")
        else:
            cohort = cohort_mod.build_cohort(row, art.baseline["overall_rate_2y"])
            try:
                cohort = replace(cohort, by_area=cohort_mod.build_by_area(
                    art.cohort_table, query.industry, query.area, query.floor))
            except Exception as exc:
                log.warning("by_area failed: %s", type(exc).__name__)
            try:
                cohort = replace(cohort, by_industry=cohort_mod.build_by_industry(
                    art.cohort_table, query.industry, query.area, query.floor))
            except Exception as exc:
                log.warning("by_industry failed: %s", type(exc).__name__)
    except Exception as exc:
        log.warning("cohort failed: %s", type(exc).__name__)
        errors.append("cohort_failed")

    if art.model is not None and row is not None:
        try:
            xbar = None if row["cell_grade"] is None else list(row["xbar_z"])
            cg = row["cell_grade"] if isinstance(row["cell_grade"], str) else None
            risk = risk_mod.predict(art.model, query, loc.gu, cg, xbar, float(row["rate_2y"]))
        except Exception as exc:
            log.warning("risk failed: %s", type(exc).__name__)
            errors.append("risk_failed")
    elif art.model is not None:
        errors.append("risk_failed")

    try:
        base = float(art.baseline["closed_mean_months"][query.industry])
        hist = history_mod.judge(art.spots, loc.road_key, loc.jibun_key, query.floor, query.area, base)
        if hist.operator_tenures:
            share = (art.baseline.get("op_short_share") or {}).get(hist.open_industry or query.industry) or {}
            if share.get("share") is not None:
                hist = replace(hist, operator_short_share=float(share["share"]))
        questions = build_questions(hist, query.industry)
    except Exception as exc:
        log.warning("history failed: %s", type(exc).__name__)
        errors.append("history_failed")

    try:
        sales = sales_mod.lookup_area(art.sales, art.sales_trdar, art.trdar_map, loc.road_key,
                                      loc.dong_code, loc.dong_name, query.industry)
        if sales.status == "unmapped":
            errors.append("sales_unmapped")
    except Exception as exc:
        log.warning("sales failed: %s", type(exc).__name__)
        sales = Sales("error", loc.dong_name, None, None)
        errors.append("sales_error")
    return SiteResult(query, loc, cohort, risk, hist, questions, sales, tuple(errors), "member")


def apply_tier(result: SiteResult, tier: str) -> SiteResult:
    """Pure: hides fields for guest, never changes numbers or grades."""
    if tier == "member":
        return replace(result, tier="member")
    if tier != "guest":
        raise ValueError("bad_tier")
    cohort = replace(result.cohort, survival=None, timing=None, by_area=None,
                     by_industry=None) if result.cohort else None
    risk = replace(result.risk, factors=None) if result.risk else None
    hist = replace(result.history, entries=None, operator_sure=None, n_operator_changes_sure=None,
                   open_businesses=None) if result.history else None
    questions = result.questions[:1] if result.questions is not None else None
    return replace(result, cohort=cohort, risk=risk, history=hist, questions=questions,
                   sales=None, tier="guest")


# ---- report ----------------------------------------------------------------

def _display_address(q: SiteQuery, loc: Location, demo: bool) -> str:
    parts = loc.road_key.split("|") if loc.road_key else []
    if len(parts) == 3:
        no, sub = parts[2].split("-")[0], parts[2].split("-")[-1]
        road = parts[1] if demo else f"{parts[1]} {no}" + (f"-{sub}" if sub != "0" else "")
        base = f"{loc.gu} {road}"
    else:
        base = loc.gu
    if not demo and loc.dong_name:
        base += f" ({loc.dong_name})"
    floor = f"지하 {-q.floor}층" if q.floor < 0 else f"{q.floor}층"
    return f"{base}, {floor}"


def _history_line(h: SpotHistory, industry: str, demo: bool = False) -> str:
    base = f"서울에서 닫은 {industry} 평균 {h.baseline_months:.1f}개월"
    # Mean and Seoul baseline only when there is a closed business (2015+) to compare.
    mean = f", 평균 {h.mean_months:.1f}개월 ({base})" if h.mean_months is not None else ""
    if h.level == "spot":
        if h.n_closed == 0:
            return "이 호실에 폐업 기록은 없습니다."
        since = "" if demo or not h.since_year else f"{h.since_year}년 이후 "
        return f"이 호실에서 {since}폐업 {h.n_closed}곳{mean}."
    if h.level == "floor":
        return f"같은 층 이력: 폐업 기록 {h.n_closed}곳{mean}. 호실을 확정하지 못했습니다."
    if h.level == "building":
        return f"같은 건물 이력: 폐업 기록 {h.n_closed}곳{mean} (건물 단위, 층·호실 확정 아님)."
    return "기록된 음식점·카페 이력이 없습니다."


def no_floor_sentence(h: SpotHistory) -> str | None:
    """3.10 고정 문구. 건수만, 연도·상호 없음."""
    if not h.no_floor_closed:
        return None
    m = h.no_floor_closed_before_2010 or 0
    return (f"이 건물에 층 정보가 없는 폐업 기록 {h.no_floor_closed}곳(그중 2010년 이전 개업 {m}곳)은 "
            "호실·층 수에 넣지 않았습니다.")


OPERATOR_NOTE = ("운영자 교체는 영업 신고의 대표자 변경(양도·상속·법인 대표 변경 포함)이며, "
                 "장사가 잘돼서 넘긴 경우와 어려워서 넘긴 경우를 구분하지 못합니다. "
                 "법인 대표 변경까지 세어 실제보다 많게 나올 수 있습니다.")
OPERATOR_NONE = "운영자 교체 정보 없음(영업 중인 신고만 반영)"
# 12/24 보안 검토 M2·H2: 고정 안내 문장(리포트·CLI 공통)
HISTORY_CAVEAT = "지금 운영자를 평가하는 정보가 아닙니다. 공공데이터를 연결한 결과라 실제와 다를 수 있습니다."
QUESTIONS_CAVEAT = "앞 가게 운영자의 매출·빚·건강 같은 개인 사정은 묻지 않습니다. 상대가 답하지 않을 수 있습니다."
BY_INDUSTRY_NOTE = ("업종별 과거 2년 내 폐업률이며, 다른 업종을 골랐을 때의 예측이 아닙니다. "
                    "구간이 겹치는 업종끼리는 차이가 있다고 보기 어렵습니다.")
OPEN_COUNT_DEMO ="같은 층에 영업 중인 업소가 {n}곳 있습니다."
_TENURE_KO = {"lt1y": "1년 미만", "1to3y": "1~3년", "ge3y": "3년 이상"}


OPERATOR_UNLINKED = "운영자 교체 정보 없음(식약처 변경 기록 없음)"


def _floor_area_lines(h: SpotHistory, area: float) -> tuple[str, ...]:
    if h.level != "floor" or not h.floor_areas:
        return ()
    tol = history_mod.AREA_TOL
    if any(abs(a - area) <= area * tol + 1e-9 for a in h.floor_areas):
        return ()
    areas = ", ".join(f"{a:g}㎡" for a in h.floor_areas)
    return (f"같은 층 기록 면적: {areas}. 면적이 다르면 같은 호실로 보지 않습니다. 계약서 면적을 확인하세요.",)


def _open_list_lines(h: SpotHistory, demo: bool = False) -> tuple[str, ...]:
    """12/23: 영업 중 2곳 이상이면 가게별 '면적 업종: 교체 n번'. 상호·연도 없음.
    demo=True(12/24 보안 H2): 가게별 면적·업종·교체 수를 빼고 곳 수만."""
    if not h.open_businesses:
        return ()
    if demo:
        n = h.n_open if h.n_open else len(h.open_businesses)
        return (OPEN_COUNT_DEMO.format(n=n),)
    where = "같은 층" if h.level == "floor" else "이 호실 기록"
    items = []
    for b in h.open_businesses:
        area = f"{b.area:g}㎡ " if b.area is not None else "면적 기록 없음 "
        cnt = "교체 정보 없음" if b.n_changes is None else (f"운영자 교체 {b.n_changes}번" if b.n_changes else "운영자 교체 없음")
        items.append(f"{area}{b.industry}: {cnt}")
    more = f" 외 {h.n_open - len(h.open_businesses)}곳" if h.n_open and h.n_open > len(h.open_businesses) else ""
    line = (f"{where}에 영업 중 가게가 {h.n_open}곳이라 어느 가게 자리인지는 계약서 면적으로 확인하세요. "
            + " / ".join(items) + more + ".")
    return (line, OPERATOR_NOTE) if any(b.n_changes for b in h.open_businesses) else (line,)


def _operator_lines(h: SpotHistory) -> tuple[str, ...]:
    """Spot/floor scope (building only for its sole license). Counts and tenure bin only, never dates/names/permit numbers."""
    if h.level not in ("spot", "floor", "building"):
        return ()
    floor = h.level == "floor"
    building = h.level == "building"
    if (floor and h.operator_scope != "floor") or (building and h.operator_scope != "building"):
        return ()
    n = h.n_operator_changes
    if h.operator_info == "unlinked":
        return (OPERATOR_UNLINKED,)
    if h.operator_info != "matched" or n is None:
        return (OPERATOR_NONE,)
    sure = h.n_operator_changes_sure
    sure_txt = sure_note(n, sure)
    if building:
        if n == 0:
            line = "이 건물의 유일한 음식점 영업 신고는 지금 신고로 운영자가 바뀐 기록은 없습니다."
        else:
            line = (f"이 건물의 유일한 음식점 영업 신고(층 기록 없음)는 지금 신고로 운영자가 {n}번{sure_txt} "
                    "바뀌었습니다.")
    elif floor:
        if n == 0:
            line = "같은 층 영업 중 업소는 지금 영업 신고로 운영자가 바뀐 기록은 없습니다."
        else:
            line = f"같은 층 영업 중 업소는 지금 영업 신고로 운영자가 {n}번{sure_txt} 바뀌었습니다."
    elif n == 0:
        line = "지금 영업 신고로 운영자가 바뀐 기록은 없습니다."
    elif h.n_closed:
        line = f"이 호실에서 업소 {h.n_closed}곳이 문을 닫았고, 지금 영업 신고로 운영자가 {n}번{sure_txt} 바뀌었습니다."
    else:
        line = f"지금 영업 신고로 운영자가 {n}번{sure_txt} 바뀌었습니다."
    if h.operator_tenures:
        line += " " + short_tenure_sentence(h)
    elif n >= 3 and h.operator_tenure_bin in _TENURE_KO:
        line += f" 지난 운영자의 운영 기간은 대체로 {_TENURE_KO[h.operator_tenure_bin]}입니다."
    return (line, OPERATOR_NOTE) if n else (line,)


def sure_note(n: int | None, sure: int | None) -> str:
    """교체 수 옆 괄호. 화면과 리포트가 같이 쓴다(12/24 표기 통일)."""
    if not n or sure is None:
        return ""
    return f"(확실 {sure}번)" if sure else "(모두 추정)"


def short_tenure_sentence(h: SpotHistory) -> str:
    """'지난 운영자 5명 중 2명이 1년 안에 넘겼습니다 (서울 일식 평균 18%).' 날짜는 쓰지 않는다."""
    t = h.operator_tenures or ()
    k = sum(1 for b in t if b == "lt1y")
    s = (f"지난 운영자 {len(t)}명 중 {k}명이 1년 안에 넘겼습니다" if k
         else f"지난 운영자 {len(t)}명 중 1년 안에 넘긴 사람은 없습니다")
    if h.operator_short_share is not None and h.open_industry:
        s += f" (서울 {h.open_industry} 평균 {h.operator_short_share * 100:.0f}%)"
    return s + "."


_PERIOD = re.compile(r"(\d{4})Q([1-4])")


def period_ko(period: str | None) -> str:
    """'2025Q3~2026Q2' -> '2025년 3분기~2026년 2분기'."""
    return _PERIOD.sub(lambda m: f"{m.group(1)}년 {m.group(2)}분기", period or "")


# 12/23: 북촌(안국역) 일식은 매출 합이 서울시 화면과 같고 나누는 가게 수만 달랐다(서울시 5, 공개 점포 수 12).
SALES_SEOUL_NOTE = ("서울시 상권분석서비스 화면은 카드 매출이 잡힌 가게 수로 나눠, "
                    "같은 상권이 이 값보다 2배 넘게 크게 나올 수 있습니다.")


def _man(v: float) -> str:
    return f"{int(math.floor(v / 1e4 + 0.5)):,}"


def seoul_compare(s, industry: str) -> str | None:
    """'서울 일식 동네 중간값은 약 853만 원이고, 이 동은 상위 5%입니다.' (상권 값이면 '상권 중간값', '이 상권')."""
    if s.seoul_median is None or not s.seoul_rank or not s.seoul_n:
        return None
    med = f"{int(math.floor(s.seoul_median / 1e4 + 0.5)):,}"
    top = s.seoul_rank / s.seoul_n * 100
    bottom = (s.seoul_n - s.seoul_rank + 1) / s.seoul_n * 100
    where = f"상위 {max(1, round(top))}%" if top <= 50 else f"하위 {max(1, round(bottom))}%"
    if getattr(s, "unit", "dong") == "trdar":
        return f"서울 {industry} 상권 중간값은 약 {med}만 원이고, 이 상권은 {where}입니다."
    return f"서울 {industry} 동네 중간값은 약 {med}만 원이고, 이 동은 {where}입니다."


def _sales_lines(s, q: SiteQuery, loc: Location, demo: bool) -> tuple[str, ...]:
    dong = f"{loc.gu}의 이 동" if demo else (s.dong_name or "이 동")
    trdar = getattr(s, "unit", "dong") == "trdar"
    if trdar:
        name = (f"{loc.gu}의 이 상권" if demo else f"{s.area_name} 상권") + (f"({s.area_type})" if s.area_type else "")
    else:
        name = dong
    if s.status == "ok":
        man = _man(s.monthly_sales_per_store)  # same half-up as app sales_big
        basis = f", {s.n_stores}곳 기준" if s.n_stores else ""
        lines = [f"{name} {q.industry} 가게 한 곳의 한 달 평균 매출(추정)은 약 {man}만 원입니다 "
                 f"({period_ko(s.period)}{basis})."]
        if trdar and getattr(s, "dong_monthly", None):
            lines.append(f"{dong} 전체 평균은 약 {_man(s.dong_monthly)}만 원입니다.")
        cmp = seoul_compare(s, q.industry)
        if cmp:
            lines.append(cmp)
        if s.n_stores is not None and s.n_stores < sales_mod.FEW_STORES:
            unit_word = "상권" if trdar else "동"
            lines.append(f"이 {unit_word}의 {q.industry} 가게가 {s.n_stores}곳뿐이라 평균이 크게 흔들릴 수 있습니다.")
        if trdar:
            lines.append(SALES_SEOUL_NOTE)
        return tuple(lines) + (("상권·업종" if trdar else "동네·업종") + " 평균이며 내 조건의 값이 아닙니다. 영업 중인 점포 기준이라 폐업한 점포는 "
                "빠져 있어 새로 연 가게가 기대할 매출보다 높을 수 있습니다. 임대료·인건비·재료비를 "
                "빼기 전 추정 금액이며 수익이 아닙니다. 카드 매출로 추정한 값입니다.",)
    if s.status in ("no_sales", "too_few"):
        return ("추정 매출 없음",)
    return ("매출 참고를 불러오지 못했습니다",)


def render_report(result: SiteResult, demo_mode: bool = False) -> Report:
    q, loc = result.query, result.location
    secs: list[Section] = []
    c = result.cohort
    head = f"입력 조건: {_display_address(q, loc, demo_mode)}, {q.industry}, {q.area:g}㎡, " \
           f"{'가맹점' if q.franchise else '가맹점 아님'}."
    if c is not None:
        floor_ko = "지하" if c.underground else "지상"
        if c.n == 0 or not math.isfinite(c.rate_2y):
            lines = [head,
                     f"{c.industry}, {c.area_bin}㎡, {floor_ko}{'로' if c.underground else '으로'} 문을 연 "
                     "업소 기록이 없습니다.",
                     "참고용(기준 가게 부족): 같은 조건 가게가 30곳 미만입니다."]
        else:
            lines = [head,
                     f"{c.industry}, {c.area_bin}㎡, {floor_ko}{'로' if c.underground else '으로'} 문을 연 {c.n:,}곳 중 "
                     f"{c.rate_2y * 100:.1f}%가 2년 안에 폐업했습니다 (서울 음식점·카페 전체 "
                     f"{c.overall_rate_2y * 100:.1f}%)."]
            if c.small_sample:
                lines.append("참고용(기준 가게 부족): 같은 조건 가게가 30곳 미만입니다.")
    else:
        lines = [head, "같은 조건 업소 집계를 불러오지 못했습니다."]
    secs.append(Section("cohort", "같은 조건 업소의 실제 결과", tuple(lines)))

    if result.risk is not None:
        rl = [f"보조 지표인 위험 등급은 {GRADE_KO[result.risk.grade]}입니다 (과거 통계 기반)."]
        if result.risk.divergence:
            rl.append(result.risk.divergence.sentence)
    else:
        rl = ["위험 등급을 불러오지 못했습니다."]
    secs.append(Section("risk", "위험 등급(보조)", tuple(rl)))

    if c is not None and c.by_industry and result.tier != "guest":
        bl = []
        for x in c.by_industry:
            if x.rate_2y is not None:
                ci = (f", 95% 구간 {x.ci_lo * 100:.0f}~{x.ci_hi * 100:.0f}%"
                      if x.ci_lo is not None and x.ci_hi is not None else "")
                s = f"{x.industry} {x.rate_2y * 100:.1f}% ({x.n:,}곳{ci})"
            elif x.n >= 3:
                s = f"{x.industry} 표본 부족 ({x.n}곳)"
            else:
                s = f"{x.industry} 3곳 미만"
            bl.append(s + (" ← 선택한 업종" if x.is_mine else ""))
        bl.append(BY_INDUSTRY_NOTE)
        secs.append(Section("by_industry", "같은 면적·지상/지하 업소의 업종별 과거 기록", tuple(bl)))

    if result.history is not None:
        h = result.history
        hl = [_history_line(h, q.industry, demo_mode)]
        if h.has_open_business:
            hl[0] += {"floor": " 같은 층에 영업 중인 업소가 있습니다.",
                      "building": " 같은 건물에 영업 중인 업소가 있습니다."}.get(
                h.level, " 현재 영업 중인 업소가 있습니다.")
        if result.tier != "guest":
            open_lines = _open_list_lines(h, demo_mode)
            op_lines = () if open_lines and demo_mode else (open_lines or _operator_lines(h))
            hl.extend(open_lines or op_lines)
            if op_lines:
                hl.append(HISTORY_CAVEAT)
            hl.extend(_floor_area_lines(h, q.area))
        nf = no_floor_sentence(h)
        if nf:
            hl.append(nf)
    else:
        hl = ["호실 이력을 불러오지 못했습니다."]
    secs.append(Section("history", "호실 이력 요약", tuple(hl)))

    if result.questions:
        secs.append(Section("questions", "계약 전 확인 질문", tuple(x.text for x in result.questions) + (QUESTIONS_CAVEAT,)))
    if result.sales is not None:
        secs.append(Section("sales", "매출 참고(보조)", _sales_lines(result.sales, q, loc, demo_mode)))
    secs.append(Section("links", "동네 정보", (
        f"동네 인구·임대시세·상권 변화는 서울시 상권분석서비스({GOLMOK_URL})에서 확인하세요.",)))
    secs.append(Section("notice", "안내", (
        "과거 통계에 근거한 위험 신호이며 인과가 아닙니다. 임대료·운영 역량은 반영되지 않았고, "
        "이 서비스는 자리의 가치를 평가하지 않습니다.",)))
    return Report(tuple(secs), result.tier == "member")
