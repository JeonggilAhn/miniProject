"""Shared dataclasses and exceptions (docs/interfaces.md section 3)."""
from __future__ import annotations

from dataclasses import dataclass

INDUSTRIES = ("한식", "분식", "경양식", "일식", "중국식", "호프·치킨", "카페")
AREA_BINS = ("<20", "20~33", "33~50", "50~100", "100+")
GRADES = ("low", "mid", "high")
TIERS = ("guest", "member")

Industry = str
AreaBin = str
Grade = str
Tier = str


class InputError(ValueError):
    def __init__(self, code: str, field: str):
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
    industry: Industry
    franchise: bool
    tier: Tier = "guest"


@dataclass(frozen=True)
class Location:
    road_key: str
    jibun_key: str
    gu: str
    dong_code: str | None
    dong_name: str | None
    lat: float | None = None
    lng: float | None = None


@dataclass(frozen=True)
class AreaRate:
    area_bin: AreaBin
    n: int
    rate_2y: float | None
    is_mine: bool


@dataclass(frozen=True)
class IndustryRate:
    industry: Industry
    n: int
    rate_2y: float | None
    is_mine: bool
    ci_lo: float | None = None  # Wilson 95%, fraction 0..1 (set when rate_2y is not None)
    ci_hi: float | None = None


@dataclass(frozen=True)
class Cohort:
    industry: Industry
    area_bin: AreaBin
    underground: bool
    n: int
    rate_2y: float
    overall_rate_2y: float
    small_sample: bool
    survival: dict[int, float] | None
    timing: tuple[float, ...] | None
    by_area: tuple[AreaRate, ...] | None = None
    by_industry: tuple[IndustryRate, ...] | None = None


@dataclass(frozen=True)
class Factor:
    feature: str
    contribution: float


@dataclass(frozen=True)
class Divergence:
    cell_grade: Grade
    user_grade: Grade
    reason_feature: str | None
    sentence: str


@dataclass(frozen=True)
class Risk:
    grade: Grade
    factors: tuple[Factor, ...] | None
    divergence: Divergence | None


@dataclass(frozen=True)
class HistoryEntry:
    label: str
    industry: Industry
    open_ym: str
    close_ym: str
    months: float


@dataclass(frozen=True)
class SpotHistory:
    level: str
    n_closed: int
    mean_months: float | None
    baseline_months: float
    since_year: int | None
    has_open_business: bool
    entries: tuple[HistoryEntry, ...] | None
    # 기획서 3.2 판정 5. 월일·상호·인허가번호는 어떤 필드에도 넣지 않는다. 운영자 연도는 operator_years(12/23 결정).
    operator_info: str = "none"              # "matched" | "unlinked" | "none" | "ambiguous" | "hidden"
    n_operator_changes: int | None = None
    n_operator_changes_sure: int | None = None
    operator_tenure_bin: str | None = None   # n_operator_changes >= 3일 때만
    open_industry: str | None = None         # 12/22: spot 또는 floor 판정에서 영업 중 인허가가 1건일 때 그 업종만(개업 시점·기간은 넣지 않음)
    operator_scope: str | None = None        # 12/22: 운영자 필드가 가리키는 범위 "spot" | "floor" | "building"(건물의 유일한 기록일 때만) | None
    operator_tenures: tuple[str, ...] | None = None  # 12/22: 지난 운영자별 운영 기간 구간("lt1y"|"1to3y"|"ge3y"), 순서대로, 지금 운영자 제외. 날짜 없음
    operator_years: tuple[int, ...] | None = None  # 12/22: 인허가 연도 + 교체 연도(연도만). 운영자 k = years[k-1]~years[k], 마지막은 지금 운영자 시작 연도
    operator_sure: tuple[bool, ...] | None = None  # 12/22: 교체마다 확실 여부, 순서대로
    operator_short_share: float | None = None  # 12/22: 서울 같은 업종 지난 운영자 중 1년 안에 넘긴 비율
    open_businesses: tuple["OpenBusiness", ...] | None = None  # 12/23: spot/floor에 영업 중 2곳 이상일 때 가게별(면적 순, 최대 5)
    n_open: int | None = None                # 12/23: 그때 영업 중 가게 수(5곳 넘으면 목록보다 큼)
    building_floors: tuple[int, ...] | None = None  # 12/23: building 판정일 때 이 건물에 기록된 층(작은 순, 최대 8개). 층 다시 고르기 안내용
    no_floor_closed: int | None = None       # 12/24(3.10): 같은 건물 폐업 기록 중 층 정보 없는 수. spot·floor·building에서만, 0이면 None
    no_floor_closed_before_2010: int | None = None  # 12/24(3.10): 그중 2010년 이전 개업 수, 0이면 None
    floor_areas: tuple[float, ...] | None = None  # 12/22: floor 판정일 때 같은 층 기록 면적(소수 1자리, 작은 순, 최대 5개)


@dataclass(frozen=True)
class OpenBusiness:
    """12/23: 같은 호실·층에 영업 중 인허가가 2곳 이상일 때 가게별 한 줄. 상호·연도·인허가번호 없음."""
    area: float | None                 # 기록 면적(㎡)
    industry: str
    n_changes: int | None              # 지금 영업 신고로 운영자 교체 수. None = 교체 정보 없음(미연결·애매)


@dataclass(frozen=True)
class Question:
    rule: int
    text: str


@dataclass(frozen=True)
class Sales:
    status: str
    dong_name: str | None
    monthly_sales_per_store: float | None
    period: str | None
    # 12/23: context for the panel (computed in core from sales_dong.parquet, no new data)
    n_stores: int | None = None          # fewest stores in any quarter of the period (min_stores)
    seoul_median: float | None = None    # median of this industry over Seoul dongs shown (min_stores >= 3)
    seoul_rank: int | None = None        # 1 = highest among those dongs
    seoul_n: int | None = None           # number of those dongs
    unit: str = "dong"                   # 12/23: "trdar"(상권) | "dong"(행정동)
    area_name: str | None = None              # 상권 이름 (unit == "trdar")
    area_type: str | None = None              # 골목상권 | 발달상권 | 전통시장 | 관광특구
    dong_monthly: float | None = None           # 비교용 같은 동 값 (unit == "trdar"이고 동 값이 있을 때)


@dataclass(frozen=True)
class SiteResult:
    query: SiteQuery
    location: Location
    cohort: Cohort | None
    risk: Risk | None
    history: SpotHistory | None
    questions: tuple[Question, ...] | None
    sales: Sales | None
    errors: tuple[str, ...]
    tier: Tier


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    lines: tuple[str, ...]


@dataclass(frozen=True)
class Report:
    sections: tuple[Section, ...]
    downloadable: bool
