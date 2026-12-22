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
