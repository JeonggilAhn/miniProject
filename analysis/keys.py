"""주소 키·층 목록 파싱. 도로명주소/지번주소 -> road_key, jibun_key, floors (상호·원주소는 다루지 않음)."""
import re

import pandas as pd

_ROAD = re.compile(r"서울특별시\s+(\S+구)\s+(.+)")
_NUM = re.compile(r"^(\d+)(?:-(\d+))?,?$")
_JIBUN = re.compile(r"서울특별시\s+(\S+구)\s+(\S+)\s+(?:산\s*)?(\d+)(?:-(\d+))?(?:\s|$)")
# 층 표기: [접두] 숫자(구분자 숫자)* 층. 구분자 , . 은 목록, ~ - 는 범위.
_FLOOR = re.compile(r"(?<!\d)(제지하|지하|지상|제지|지|B|b|제)?\s?(\d{1,2}(?:[,.~\-](?:지상|지하)?\d{1,2})*)\s?층")
_MAX_FLOOR = 50
_MAX_SPAN = 6  # 범위 표기 확장 상한(층 수)


def parse_floors(road_addr) -> list:
    """도로명주소에서 표기된 층 목록(정수, 지하 = 음수, 0 제외, 중복 제거 정렬). 없으면 빈 목록."""
    if not isinstance(road_addr, str):
        return []
    out = set()
    for prefix, body in _FLOOR.findall(road_addr):
        sign = -1 if prefix and "지" in prefix and "지상" not in prefix or prefix in ("B", "b") else 1
        parts = re.split(r"([,.~\-])", body)
        nums, seps = [], []
        for i, p in enumerate(parts):
            if i % 2 == 0:
                s = sign
                if p.startswith("지하"):
                    s, p = -1, p[2:]
                elif p.startswith("지상"):
                    s, p = 1, p[2:]
                nums.append(s * int(p))
            else:
                seps.append(p)
        out.add(nums[0])
        for sep, a, b in zip(seps, nums[:-1], nums[1:]):
            if sep in "~-" and a * b > 0 and 0 < abs(b - a) < _MAX_SPAN:
                out.update(range(min(a, b), max(a, b) + 1))
            else:
                out.add(b)
    return sorted(f for f in out if f != 0 and abs(f) <= _MAX_FLOOR)


def road_key(road_addr):
    """`"{시군구}|{도로명}|{본번}-{부번}"` (부번 없으면 0). 파싱 실패 시 None."""
    if not isinstance(road_addr, str):
        return None
    m = _ROAD.match(road_addr.strip())
    if not m:
        return None
    gu, toks = m.group(1), m.group(2).split()
    for i, t in enumerate(toks):
        n = _NUM.match(t)
        if n and i > 0:
            name = "".join(x for x in toks[:i] if x != "지하")
            return f"{gu}|{name}|{int(n.group(1))}-{int(n.group(2) or 0)}"
    return None


def jibun_key(jibun_addr):
    """`"{자치구}|{법정동}|{본번}-{부번}"`. 파싱 실패 시 None."""
    if not isinstance(jibun_addr, str):
        return None
    m = _JIBUN.match(jibun_addr.strip() + " ")
    if not m:
        return None
    return f"{m.group(1)}|{m.group(2)}|{int(m.group(3))}-{int(m.group(4) or 0)}"


def add_keys(d: pd.DataFrame) -> pd.DataFrame:
    """정제된 DataFrame에 road_key, jibun_key, floors(list), floor_min 컬럼 추가."""
    d = d.copy()
    d["road_key"] = d["도로명주소"].map(road_key)
    d["jibun_key"] = d["지번주소"].map(jibun_key)
    d["floors"] = d["도로명주소"].map(parse_floors)
    d["floor_min"] = d["floors"].map(lambda f: float(min(f)) if f else float("nan"))
    return d
