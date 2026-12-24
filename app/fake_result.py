"""core 가 만들어지기 전까지 쓰는 가짜 결과 (개발용, 12/23에 삭제).

interfaces.md 3절의 필드를 그대로 따르는 합성 값이다. 상호·실주소 없음.
주소 입력에 포함된 키워드로 시나리오를 고른다.
  (없음) 정상 / "이력없음" 호실 이력 없음 / "부분실패" 모델·매출 실패
  "매출없음" 매출 참고 없음(no_sales) / 비회원·시연 모드는 apply_tier·render_report 가 반영
  "못찾음" 주소 못 찾음 / "서울밖" 서울 밖 / "빌드안함" ArtifactError
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional

INDUSTRIES = ("한식", "분식", "경양식", "일식", "중국식", "호프·치킨", "카페")


class InputError(Exception):
    def __init__(self, code: str, field: str = ""):
        super().__init__(code)
        self.code = code
        self.field = field


class GeocodeError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class ArtifactError(Exception):
    pass


@dataclass(frozen=True)
class SiteQuery:
    address: str
    floor: int
    area: float
    industry: str
    franchise: bool
    tier: str = "guest"


@dataclass(frozen=True)
class Location:
    road_key: str
    jibun_key: str
    gu: str
    dong_code: Optional[str]
    dong_name: Optional[str]
    lat: Optional[float] = None
    lng: Optional[float] = None


def map_js_key():
    """가짜 백엔드는 지도 키가 없다 (안내 문구 경로)."""
    return None


@dataclass(frozen=True)
class AreaRate:
    area_bin: str
    n: int
    rate_2y: Optional[float]
    is_mine: bool


@dataclass(frozen=True)
class IndustryRate:
    industry: str
    n: int
    rate_2y: Optional[float]
    is_mine: bool
    ci_lo: Optional[float] = None
    ci_hi: Optional[float] = None


@dataclass(frozen=True)
class Cohort:
    industry: str
    area_bin: str
    underground: bool
    n: int
    rate_2y: float
    overall_rate_2y: float
    small_sample: bool
    survival: Optional[dict]
    timing: Optional[tuple]
    by_area: Optional[tuple] = None
    by_industry: Optional[tuple] = None


@dataclass(frozen=True)
class Factor:
    feature: str
    contribution: float


@dataclass(frozen=True)
class Divergence:
    cell_grade: str
    user_grade: str
    reason_feature: Optional[str]
    sentence: str


@dataclass(frozen=True)
class Risk:
    grade: str
    factors: Optional[tuple]
    divergence: Optional[Divergence]


@dataclass(frozen=True)
class HistoryEntry:
    label: str
    industry: str
    open_ym: str
    close_ym: str
    months: float


@dataclass(frozen=True)
class SpotHistory:
    level: str
    n_closed: int
    mean_months: Optional[float]
    baseline_months: float
    since_year: Optional[int]
    has_open_business: bool
    entries: Optional[tuple]
    operator_info: str = "none"
    n_operator_changes: Optional[int] = None
    n_operator_changes_sure: Optional[int] = None
    operator_tenure_bin: Optional[str] = None
    open_industry: Optional[str] = None
    operator_scope: Optional[str] = None
    operator_tenures: Optional[tuple] = None
    operator_short_share: Optional[float] = None
    open_businesses: Optional[tuple] = None
    n_open: Optional[int] = None
    building_floors: Optional[tuple] = None
    floor_areas: Optional[tuple] = None
    operator_years: Optional[tuple] = None
    operator_sure: Optional[tuple] = None
    no_floor_closed: Optional[int] = None
    no_floor_closed_before_2010: Optional[int] = None


@dataclass(frozen=True)
class OpenBusiness:
    area: Optional[float]
    industry: str
    n_changes: Optional[int]


@dataclass(frozen=True)
class Question:
    rule: int
    text: str


@dataclass(frozen=True)
class Sales:
    status: str
    dong_name: Optional[str]
    monthly_sales_per_store: Optional[float]
    period: Optional[str]
    n_stores: Optional[int] = None
    seoul_median: Optional[float] = None
    seoul_rank: Optional[int] = None
    seoul_n: Optional[int] = None
    unit: str = "dong"                   # 12/23: "trdar"(상권) | "dong"(행정동)
    area_name: Optional[str] = None              # 상권 이름 (unit == "trdar")
    area_type: Optional[str] = None              # 골목상권 | 발달상권 | 전통시장 | 관광특구
    dong_monthly: Optional[float] = None           # 비교용 같은 동 값 (unit == "trdar"이고 동 값이 있을 때)


@dataclass(frozen=True)
class SiteResult:
    query: SiteQuery
    location: Location
    cohort: Optional[Cohort]
    risk: Optional[Risk]
    history: Optional[SpotHistory]
    questions: Optional[tuple]
    sales: Optional[Sales]
    errors: tuple
    tier: str


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    lines: tuple


@dataclass(frozen=True)
class Report:
    sections: tuple
    downloadable: bool


def validate_input(raw: dict) -> SiteQuery:
    address = "".join(c for c in str(raw.get("address", "")) if c.isprintable()).strip()
    if not address:
        raise InputError("address_empty", "address")
    if len(address) > 100:
        raise InputError("address_too_long", "address")
    floor = raw.get("floor")
    if not isinstance(floor, int) or floor == 0 or not -3 <= floor <= 20:
        raise InputError("floor_out_of_range", "floor")
    area = raw.get("area")
    if not isinstance(area, (int, float)) or not 5 <= area <= 1000:
        raise InputError("area_out_of_range", "area")
    if raw.get("industry") not in INDUSTRIES:
        raise InputError("unknown_industry", "industry")
    if not isinstance(raw.get("franchise"), bool):
        raise InputError("bad_franchise", "franchise")
    return SiteQuery(address, floor, float(area), raw["industry"], raw["franchise"], "guest")


def geocode(address: str) -> Location:
    if "빌드안함" in address:
        raise ArtifactError("fake")
    if "못찾음" in address:
        raise GeocodeError("not_found")
    if "서울밖" in address:
        raise GeocodeError("outside_seoul")
    return Location("노원구|가상로|1-0", "가상동|1-0", "노원구", "11350000", "가상1동", 37.6542, 127.0568)


def geocode_point(lat, lng):
    """가짜 지도 클릭. 서울 범위 밖이면 outside_seoul, 숫자가 아니면 invalid_coord."""
    import math
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        raise InputError("invalid_coord", "lat")
    if not (math.isfinite(lat) and math.isfinite(lng)):
        raise InputError("invalid_coord", "lat")
    if not (37.41 <= lat <= 37.72 and 126.76 <= lng <= 127.19):
        raise GeocodeError("outside_seoul")
    loc = Location("노원구|가상로|1-0", "가상동|1-0", "노원구", "11350000", "가상1동", lat, lng)
    return loc, "서울특별시 노원구 가상로 1"


def _area_bin(a: float) -> str:
    if a < 20:
        return "<20"
    if a < 33:
        return "20~33"
    if a < 50:
        return "33~50"
    if a < 100:
        return "50~100"
    return "100+"


def run(query: SiteQuery, loc: Location) -> SiteResult:
    addr = query.address
    errors: tuple = ()
    cohort = Cohort(
        query.industry, _area_bin(query.area), query.floor < 0,
        n=2039, rate_2y=0.28, overall_rate_2y=0.235, small_sample=False,
        survival={12: 0.84, 24: 0.72, 36: 0.64},
        timing=(0.08, 0.09, 0.08, 0.07, 0.07, 0.06),
    )
    mine = _area_bin(query.area)
    cohort = replace(cohort, by_area=tuple(
        AreaRate(b, n, r, b == mine) for b, n, r in (
            ("<20", 640, 0.31), ("20~33", 2039, 0.28), ("33~50", 900, 0.24),
            ("50~100", 420, 0.165), ("100+", 12, None))))
    def _ind(ind, n, r):
        kw = {}
        if r is not None and n >= 30:
            kw = {"ci_lo": max(r - 0.03, 0.0), "ci_hi": min(r + 0.03, 1.0)}
        return IndustryRate(ind, n, r, ind == query.industry, **kw)
    cohort = replace(cohort, by_industry=tuple(
        _ind(ind, n, r) for ind, n, r in (
            ("한식", 5200, 0.27), ("분식", 1800, 0.31), ("경양식", 640, 0.24), ("일식", 980, 0.22),
            ("중국식", 2, None), ("호프·치킨", 410, 0.26), ("카페", 3100, 0.34))))
    if "표본" in addr:
        cohort = replace(cohort, n=12, small_sample=True, timing=None)
    risk = Risk(
        "high",
        (Factor("franchise", 0.31), Factor("floor", -0.12), Factor("area", 0.08)),
        Divergence("mid", "high", "franchise", "실측치보다 높은 것은 가맹점이 아니라는 조건이 반영됐기 때문입니다."),
    )
    if "이력없음" in addr:
        history = SpotHistory("none", 0, None, 40.0, None, False, None)
    else:
        is_open = "영업중" in addr
        history = SpotHistory(
            "spot", 3, 8.4, 40.0, 2017, is_open,
            (
                HistoryEntry("업소 A", "일식", "2017-03", "2017-09", 5.6),
                HistoryEntry("업소 B", query.industry, "2018-01", "2018-11", 10.3),
                HistoryEntry("업소 C", query.industry, "2019-02", "2019-11", 9.4),
            ),
            open_industry="중국식" if is_open and "업종미상" not in addr else None,
        )
    if history.level != "none":
        if "건물" in addr:
            history = replace(history, level="building",
                              no_floor_closed=9, no_floor_closed_before_2010=7)
        elif "같은층" in addr:
            history = replace(history, level="floor", floor_areas=(40.0, 58.2))
        if "교체" in addr and history.level != "building":
            history = replace(history, operator_info="matched", n_operator_changes=4,
                              n_operator_changes_sure=2, operator_tenure_bin="1to3y",
                              operator_tenures=("ge3y", "lt1y", "1to3y", "lt1y"), operator_short_share=0.18,
                              operator_years=(2005, 2012, 2013, 2015, 2016),
                              operator_sure=(True, False, True, False),
                              operator_scope="floor" if history.level == "floor" else "spot")
        elif "여러가게" in addr and history.level != "building":
            history = replace(history, level="floor", has_open_business=True, n_open=3, open_industry=None,
                              open_businesses=(OpenBusiness(21.0, "분식", None), OpenBusiness(33.0, "한식", 2),
                                               OpenBusiness(58.5, "카페", 0)))
        elif "미연결" in addr and history.level != "building" and history.has_open_business:
            history = replace(history, operator_info="unlinked")
    n_op = history.n_operator_changes or 0
    q1_parts = [f"업소 {history.n_closed}곳이 문을 닫았"]
    if n_op:
        q1_parts.append(f"지금 영업 신고로 운영자가 {n_op}번 바뀌었")
    questions = (
        Question(1, f"이 호실에서 {'고, '.join(q1_parts)}습니다. "
                    "바뀐 이유(임대 조건, 건물 문제 등)를 임대인·중개사에게 확인하세요."),
        Question(2, "직전 업소도 같은 업종이었습니다. 남은 설비와 권리금 조건을 확인하세요."),
        Question(3, "참고: 50~100㎡는 과거 2년 안에 16.5% 폐업 (조건을 바꾸면 위험이 줄어든다는 뜻은 아님)."),
    )
    if history.n_closed == 0:
        questions = questions[2:]
    if "부분실패" in addr:
        risk = None
        errors = ("model_load_failed", "sales_unmapped")
    if "상권없음" in addr:
        errors = ("trdar_unavailable",)
    if "매출없음" in addr:
        sales = Sales("no_sales", None, None, None)
    else:
        sales = Sales("ok", loc.dong_name, 38_600_000.0, "2025Q3~2026Q2", 10, 8_530_000.0, 13, 270)
    if errors and "trdar_unavailable" not in errors:
        sales = None
    return SiteResult(query, loc, cohort, risk, history, questions, sales, errors, "member")


def apply_tier(result: SiteResult, tier: str) -> SiteResult:
    """member 는 그대로, guest 는 3.5 표대로 가린다 (숫자·등급은 그대로)."""
    if tier != "guest":
        return replace(result, tier=tier)
    c, r, h = result.cohort, result.risk, result.history
    if c is not None:
        c = replace(c, survival=None, timing=None, by_area=None, by_industry=None)
    if r is not None:
        r = replace(r, factors=None)
    if h is not None:
        h = replace(h, entries=None, operator_sure=None, n_operator_changes_sure=None, open_businesses=None)
    qs = result.questions[:1] if result.questions else result.questions
    return replace(result, cohort=c, risk=r, history=h, questions=qs, sales=None, tier="guest")


_GRADE = {"low": "낮음", "mid": "보통", "high": "높음"}


def render_report(result: SiteResult, demo_mode: bool = False) -> Report:
    secs = []
    c = result.cohort
    if c is not None:
        a = f"{c.industry}, {c.area_bin}㎡, {'지하로' if c.underground else '지상으로'} 문을 연"
        secs.append(Section("cohort", "같은 조건 업소의 실제 결과", (
            f"{a} {c.n:,}곳 중 {c.rate_2y * 100:.1f}%가 2년 안에 폐업했습니다 (서울 음식점·카페 전체 {c.overall_rate_2y * 100:.1f}%).",
        )))
    r = result.risk
    if r is not None:
        lines = [f"보조 등급: {_GRADE[r.grade]}"]
        if r.divergence:
            lines.append(r.divergence.sentence)
        secs.append(Section("risk", "보조 위험 등급", tuple(lines)))
    if c is not None and c.by_industry and result.tier != "guest":
        bl = []
        for x in c.by_industry:
            lo, hi = getattr(x, "ci_lo", None), getattr(x, "ci_hi", None)
            if x.n < 3:
                s = f"{x.industry} 3곳 미만"
            elif x.rate_2y is None:
                s = f"{x.industry} 표본 부족 ({x.n}곳)"
            elif lo is not None and hi is not None:
                s = f"{x.industry} {x.rate_2y * 100:.1f}% ({x.n:,}곳, 95% 구간 {lo * 100:.0f}~{hi * 100:.0f}%)"
            else:
                s = f"{x.industry} {x.rate_2y * 100:.1f}% ({x.n:,}곳)"
            bl.append(s + (" ← 선택한 업종" if x.is_mine else ""))
        from core.pipeline import BY_INDUSTRY_NOTE  # same note as core, no second copy
        bl.append(BY_INDUSTRY_NOTE)
        secs.append(Section("by_industry", "같은 면적·지상/지하 업소의 업종별 과거 기록", tuple(bl)))
    h = result.history
    if h is not None:
        if h.level == "none":
            lines = ("기록된 음식점·카페 이력이 없습니다.",)
        else:
            lines = (f"{h.since_year}년 이후 폐업 {h.n_closed}곳, 평균 {h.mean_months:.1f}개월 "
                     f"(서울에서 닫은 {result.query.industry} 평균 {h.baseline_months:.1f}개월).",)
            if h.has_open_business:
                lines += ("현재 영업 중인 업소가 있습니다.",)
        secs.append(Section("history", "이 호실의 이력", lines))
    if result.questions:
        from core.pipeline import QUESTIONS_CAVEAT  # same last line as the real report
        secs.append(Section("questions", "계약 전 확인 질문", tuple(q.text for q in result.questions) + (QUESTIONS_CAVEAT,)))
    s = result.sales
    if s is not None:
        if s.status == "ok":
            where = f"{result.location.gu}의 이 동" if demo_mode else f"{s.dong_name}"
            secs.append(Section("sales", "매출 참고", (
                f"{where}의 {result.query.industry} 가게 한 곳의 한 달 평균 매출(추정)은 약 "
                f"{round(s.monthly_sales_per_store / 1e4):,}만 원입니다 ({s.period}).",
                "동네·업종 평균이며 영업 중 점포 기준, 추정이며 수익이 아닙니다.")))
        else:
            secs.append(Section("sales", "매출 참고", ("이 동·업종의 매출 참고 자료가 없습니다 (추정, 수익 아님).",)))
    secs.append(Section("links", "더 보기", ("동네 인구·임대시세는 서울시 상권분석서비스에서 확인하세요.",)))
    secs.append(Section("notice", "안내", ("과거 통계이며 자리의 가치를 평가하지 않습니다.",)))
    return Report(tuple(secs), downloadable=result.tier == "member")


# ---- 문장 입력 (3.8) 가짜 ----
class FreeformError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class FormFill:
    address: Optional[str] = None
    floor: Optional[int] = None
    area: Optional[float] = None
    industry: Optional[str] = None
    franchise: Optional[bool] = None
    notes: tuple = ()


def freeform_available() -> bool:
    import os
    return os.environ.get("SITE_FAKE_GROQ") != "0"


def parse_freeform(text: str) -> FormFill:
    """키워드로 시나리오 선택: '실패' timeout 오류, '빈값' 전부 None, '일부' 주소·업종만, 그 밖엔 전체."""
    if not str(text).strip():
        raise FreeformError("empty")
    if "실패" in text:
        raise FreeformError("timeout")
    if "빈값" in text:
        return FormFill()
    if "일부" in text:
        return FormFill(address="가상로 1", industry="카페",
                        notes=("문장에 없어 비워 둔 칸: 층, 면적, 가맹. 직접 골라 주세요.",))
    return FormFill(address="가상로 79", floor=-1, area=66.1, industry="일식", franchise=False,
                    notes=("20평을 66.1㎡로 바꿨어요.", "반지하는 지하 1층으로 봤어요."))
