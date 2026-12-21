"""정제: 대상 업종, 30일 미만 제거, 대형 시설(지번당 50건 이상) 제거, 면적·층·자치구 파싱, 가맹 추정."""
import re

import numpy as np
import pandas as pd

from .load import SECTOR

CUTOFF = pd.Timestamp("2026-12-16")  # 데이터 기준일 (영업 중 업소의 관측 종료일)
MIN_DAYS = 30
BUILDING_LIMIT = 50  # 같은 지번 건수가 이 값 이상이면 전시장 등 대형 시설로 보고 제외

_STOP = {"주식회사", "(주)", "유한회사", "농업회사법인", "이자카야", "cafe", "coffee", "카페", "커피",
         "the", "포장마차", "레스토랑", "치킨", "호프"}


def parse_floor(road_addr: pd.Series) -> pd.Series:
    """도로명주소에서 층 파싱. 지상 n층 = n, 지하 n층 = -n, 없으면 NaN."""
    txt = road_addr.astype(str).str.extract(r"(지하\s?\d+층|\d+층)")[0]
    num = txt.str.extract(r"(\d+)")[0].astype(float)
    return num * np.where(txt.str.contains("지하", na=False), -1, 1)


def brand_key(name) -> str:
    """상호에서 괄호 제거 후 첫 토큰(소문자). 3자 미만·일반어는 빈 문자열."""
    s = re.sub(r"[\(\[].*?[\)\]]", " ", str(name)).strip()
    tok = s.split()[0].lower() if s.split() else ""
    return tok if len(tok) >= 3 and tok not in _STOP else ""


def add_franchise(df: pd.DataFrame, universe: pd.DataFrame, min_prior: int = 5) -> pd.Series:
    """가맹 추정: 같은 상호 키가 개업일 이전에 universe(서울 전체 대상 업종)에 min_prior곳 이상.

    개업일 이전만 세므로 누수 없음. 반환은 df 인덱스 기준 0/1 Series.
    """
    ub = universe["사업장명"].map(brand_key)
    opens = universe.assign(brand=ub)[ub != ""].groupby("brand")["open"].apply(lambda x: np.sort(x.values))
    brands = df["사업장명"].map(brand_key)
    prior = [np.searchsorted(opens[b], o) if b and b in opens.index else 0
             for b, o in zip(brands, df["open"].values)]
    return pd.Series(((np.array(prior) >= min_prior) & (brands.values != "")).astype(int), index=df.index)


def clean(df: pd.DataFrame, cutoff: pd.Timestamp = CUTOFF, return_stats: bool = False):
    """정제된 대상 업종 DataFrame 반환 (상호 컬럼은 유지하되 로그·출력 금지).

    추가 컬럼: 업종, end, days, area, gu, floor, addr. 규칙 적용 순서와 건수는 stats로 반환.
    """
    stats = {}
    d = df[df["업태구분명"].isin(SECTOR) & df["open"].notna()].copy()
    stats["대상 업종·개업일 있음"] = len(d)
    d["업종"] = d["업태구분명"].map(SECTOR)
    bad = d["closed"] & d["close"].isna()
    stats["폐업인데 폐업일 없음 제거"] = int(bad.sum())
    d = d[~bad]
    d["end"] = d["close"].where(d["closed"], cutoff)
    d["days"] = (d["end"] - d["open"]).dt.days
    short = d["days"] < MIN_DAYS
    stats["30일 미만 제거"] = int(short.sum())
    d = d[~short]
    d["addr"] = d["지번주소"].astype(str).str.strip()
    big = d.groupby("addr")["addr"].transform("size") >= BUILDING_LIMIT
    stats["지번당 50건 이상 제거"] = int(big.sum())
    d = d[~big]
    d["area"] = pd.to_numeric(d["소재지면적"], errors="coerce")
    d["gu"] = d["지번주소"].astype(str).str.extract(r"서울특별시 (\S+구)")[0].fillna("?")
    d["floor"] = parse_floor(d["도로명주소"])
    stats["정제 후"] = len(d)
    d = d.sort_values("open", kind="stable").reset_index(drop=True)
    return (d, stats) if return_stats else d


def label_2y(d: pd.DataFrame) -> pd.Series:
    """개업 후 2년(730일) 이내 폐업이면 1."""
    return (d["closed"] & (d["days"] <= 730)).astype(int)
