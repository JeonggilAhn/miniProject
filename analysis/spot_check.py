"""호실 판정 검수 워크시트(주 30 + 예비 10, 기획서 3.7)와 데모용 카페 후보 선별. 상호는 쓰지 않는다.

실행: python -m analysis.spot_check [--summary | --add-2015]  (워크시트 data/processed/spot_check_30.csv, 카페 후보 요약 출력)
core.history.judge를 그대로 호출해 서비스와 같은 판정을 얻는다(읽기만).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .build import INDUSTRY
from .clean import CUTOFF, clean
from .keys import add_keys
from .load import load_raw

# 대형 시설·아파트 상가·역사 등 서울시 점포이력에 없을 가능성이 높은 주소 표기
EXCLUDE_ADDR = re.compile(r"아파트|APT|apt|역사|[가-힣]역[ ,)]|지하철|백화점|마트|몰[ ,)]|타워|센터|단지|호텔|시장|터미널|"
                          r"상가동|세상|자이|푸르지오|래미안|힐스테이트|캐슬|아이파크|더샵|빌리지|파크|스퀘어|프라자|플라자|컨벤션|전시|병원|대학|학교")
MAX_BUILDING = 30        # 같은 도로명 키 기록 수 상한
MIN_OLD_YEAR = 2018      # 건물에 이 연도 이전 개업 기록이 있어야 함(신축 제외)


def load_frame(root: Path) -> pd.DataFrame:
    """정제본 + spots 컬럼을 같은 행 순서로 붙인 표(주소 원문 포함, 출력 금지)."""
    d = add_keys(clean(load_raw(root / "data/raw"), CUTOFF))
    s = pd.read_parquet(root / "data/processed/spots.parquet")
    assert len(d) == len(s) and (d["road_key"].fillna("") == s["road_key"].fillna("")).all()
    out = s.copy()
    out["도로명주소"] = d["도로명주소"].values
    out["gu"] = d["gu"].values
    return out


def eligible(f: pd.DataFrame) -> pd.DataFrame:
    """영업 중·운영자 연결·단일 층·면적 있음·일반 상가로 보이는 업소."""
    n_b = f.groupby("road_key")["road_key"].transform("size")
    year = pd.to_datetime(f["open_date"]).dt.year
    first = year.groupby(f["road_key"]).transform("min").fillna(9999)
    ok = (f["is_open"] & f["op_info"].eq("matched") & f["area"].gt(0) & f["floors"].map(len).eq(1)
          & f["road_key"].notna() & f["gu"].ne("?") & n_b.le(MAX_BUILDING) & first.lt(MIN_OLD_YEAR)
          & ~f["도로명주소"].fillna("").str.contains(EXCLUDE_ADDR))
    return f[ok]


def run_judge(by_key: dict, row, floor: int, area: float):
    from core.history import judge
    sub = by_key[row["road_key"]]
    return judge(sub, row["road_key"], row["jibun_key"] or "", floor, area, 36.0)


STRATA = ("동시영업", "층·호실다름", "반복폐업")   # 기획서 3.7: 12 / 10 / 8
QUOTA_MAIN = {"동시영업": 12, "층·호실다름": 10, "반복폐업": 8}
QUOTA_RESERVE = {"동시영업": 4, "층·호실다름": 3, "반복폐업": 3}
PRIORITY = ("반복폐업", "층·호실다름", "동시영업")   # 드문 층위부터 채운다
HUMAN_COLS = ["서울시_호실_폐업수", "서울시_층_폐업수", "일치(호실)", "일치(층)", "판정불가", "메모"]
NEW_COLS = ["우리_호실_2015후", "우리_층_2015후"]   # 12/24: 2015년 이후 개업 기준(폐업 + 운영자 교체)
SINCE = pd.Timestamp("2015-01-01").date()
COLS = ["번호", "표본층", "예비", "자치구", "도로명주소", "층", "층그룹", "면적", "우리 판정 단위",
        "우리_호실_폐업수", "우리_층_폐업수", "우리_운영자_교체수"] + NEW_COLS + HUMAN_COLS
GROUPS = ("1층", "지하", "2층 이상")


def floor_group(floor: int) -> str:
    if floor == 1:
        return "1층"
    if floor < 0:
        return "지하"
    return "2층 이상" if floor >= 2 else "기타"


def classify_site(sub: pd.DataFrame, road_key: str, jibun_key: str, floor: int, area: float) -> dict | None:
    """질의 1건(자리)의 우리 판정·층 기준 폐업 수·층위 플래그. 기록 없으면 None. core.history를 읽기만 한다."""
    from core.history import AREA_TOL, _overlap, _rec, judge
    h = judge(sub, road_key, jibun_key or "", floor, area, 36.0)
    if h.level == "none":
        return None
    cands = [r for r in map(_rec, (row for _, row in sub[sub["road_key"] == road_key].iterrows()))
             if floor in r["floors"]]
    if not cands:
        return None
    closed = [r for r in cands if not r["is_open"] and r["close"] and r["open"]]
    spot = [r for r in closed if r["area"] is not None and abs(r["area"] - area) <= area * AREA_TOL + 1e-9]
    n_floor, n_spot = len(closed), len(spot)
    return {"level": h.level, "n_ours": h.n_closed, "n_floor": n_floor, "n_spot": n_spot,
            "n_ops": h.n_operator_changes,
            "flags": {"동시영업": n_floor >= 1 and _overlap(cands),
                      "층·호실다름": n_floor >= 1 and n_floor != n_spot,
                      "반복폐업": n_spot >= 2}}


FLOOR_MIN = {"지하": (5, 1), "2층 이상": (5, 1)}   # 층그룹별 (주 표본 최소, 예비 최소)


def pick_sites(sites, quotas: dict, per_gu: int = 2, floor_min: dict | None = None,
               main_quota: dict | None = None) -> dict:
    """사이트(dict: gu, fg, flags, ...)로 층위별 정원을 채운다. 자치구당 층위별 per_gu곳 상한.

    한 사이트는 한 층위에만 들어간다(PRIORITY 순서, 정원이 남은 첫 층위). 정원을 못 채우면 있는 만큼만.
    floor_min: 층그룹별 (주, 예비) 최소 수. 먼저 채우고(자치구 상한 -> 풀어서 재시도), 사이트에 "_role"
    (main/reserve)을 달아 둔다. 나머지 칸은 일반 순서로 채운다.
    """
    sites = list(sites)
    picked = {s: [] for s in quotas}
    gu_cnt = {s: {} for s in quotas}
    taken: set[int] = set()

    def place(i: int, cap: int, role: str | None) -> bool:
        site = sites[i]
        for s in PRIORITY:
            if s not in quotas or not site["flags"].get(s) or len(picked[s]) >= quotas[s]:
                continue
            if gu_cnt[s].get(site["gu"], 0) >= cap:
                continue
            picked[s].append({**site, "_role": role})
            gu_cnt[s][site["gu"]] = gu_cnt[s].get(site["gu"], 0) + 1
            taken.add(i)
            return True
        return False

    for g, (n_main, n_res) in (floor_min or {}).items():
        need = [("main", n_main), ("reserve", n_res)]
        for role, n in need:
            got = 0
            for cap in (per_gu, 10 ** 6):
                for i, site in enumerate(sites):
                    if got >= n:
                        break
                    if i not in taken and site.get("fg") == g and place(i, cap, role):
                        got += 1
                if got >= n:
                    break
    for i, site in enumerate(sites):
        if all(len(picked[s]) >= quotas[s] for s in quotas):
            break
        if i not in taken:
            place(i, per_gu, None)
    return picked


def split_main_reserve(items: list, n_main: int) -> tuple[list, list]:
    """층그룹 최소로 뽑은 사이트의 역할을 지키며 주/예비로 나눈다."""
    mains = [x for x in items if x.get("_role") == "main"]
    ress = [x for x in items if x.get("_role") == "reserve"]
    rest = [x for x in items if x.get("_role") is None]
    k = max(0, n_main - len(mains))
    return mains + rest[:k], ress + rest[k:]


def iter_sites(f: pd.DataFrame, seed: int):
    cand = eligible(f).sample(frac=1, random_state=seed)
    by_key = {k: g for k, g in f[f["road_key"].isin(cand["road_key"])].groupby("road_key")}
    seen = set()
    for _, r in cand.iterrows():
        if r["road_key"] in seen:
            continue
        seen.add(r["road_key"])
        fl, ar = int(r["floors"][0]), float(r["area"])
        c = classify_site(by_key[r["road_key"]], r["road_key"], r["jibun_key"] or "", fl, ar)
        if c is None or not any(c["flags"].values()):
            continue
        yield {"gu": r["gu"], "fg": floor_group(fl), "addr": r["도로명주소"], "floor": fl, "area": ar, **c}


def build_worksheet(f: pd.DataFrame, seed: int = 20261223) -> pd.DataFrame:
    """주 표본 30(12/10/8) + 예비 10. 구 분산을 위해 상한 2곳 -> 모자라면 상한을 풀어 다시."""
    quotas = {s: QUOTA_MAIN[s] + QUOTA_RESERVE[s] for s in STRATA}
    sites = list(iter_sites(f, seed))
    picked = pick_sites(sites, quotas, per_gu=2, floor_min=FLOOR_MIN)
    if any(len(picked[s]) < quotas[s] for s in STRATA):
        picked = pick_sites(sites, quotas, per_gu=4, floor_min=FLOOR_MIN)
    rows = []
    for s in STRATA:
        mains, ress = split_main_reserve(picked[s], QUOTA_MAIN[s])
        for x, res in [(x, False) for x in mains] + [(x, True) for x in ress]:
            rows.append({"표본층": s, "예비": "Y" if res else "", "자치구": x["gu"],
                         "도로명주소": x["addr"], "층": x["floor"], "층그룹": floor_group(x["floor"]),
                         "면적": x["area"], "우리 판정 단위": x["level"], "우리_호실_폐업수": x["n_ours"],
                         "우리_층_폐업수": x["n_floor"],
                         "우리_운영자_교체수": x["n_ops"] if x["n_ops"] is not None else ""})
    ws = pd.DataFrame(rows)
    ws = pd.concat([ws[ws["예비"] == ""], ws[ws["예비"] == "Y"]], ignore_index=True)
    ws.insert(0, "번호", range(1, len(ws) + 1))
    for c in HUMAN_COLS:
        ws[c] = ""
    return ws[COLS]


def _candidates(spots: pd.DataFrame, road_key: str, jibun_key: str, floor: int, area: float):
    """core.history.judge와 같은 후보 선택. (판정 단위, 호실 기준 기록, 층 기준 기록)."""
    from core.history import AREA_TOL, _overlap, _rec
    for col, key in (("road_key", road_key), ("jibun_key", jibun_key)):
        if not key:
            continue
        sub = spots[spots[col] == key]
        cands = [r for r in map(_rec, (row for _, row in sub.iterrows())) if floor in r["floors"]]
        if cands:
            matched = [r for r in cands if r["area"] is not None and abs(r["area"] - area) <= area * AREA_TOL + 1e-9]
            if matched and not _overlap(matched):
                return "spot", matched, cands
            return "floor", cands, cands
    for col, key in (("road_key", road_key), ("jibun_key", jibun_key)):
        if key and (spots[col] == key).any():
            return "building", [_rec(r) for _, r in spots[spots[col] == key].iterrows()], []
    return "none", [], []


def count_since(group: list[dict], since=SINCE):
    """개업 since 이후 폐업 업소 수 + 영업 중 인허가의 운영자 교체 중 끝난 재임 시작이 since 연도 이상인 수.

    op_years가 없고 op_changes만 있으면 인허가 개업이 since 이후일 때만 교체 수를 더하고, 아니면 None(판단 불가).
    """
    n = sum(1 for r in group if not r["is_open"] and r["close"] and r["open"] and r["open"] >= since)
    for r in group:
        if not r["is_open"] or r["op_info"] != "matched" or not r["op_changes"]:
            continue
        k = r["op_changes"]
        try:
            years = [int(y) for y in (r.get("op_years") or "").split(",") if y]
        except ValueError:
            years = []
        if len(years) == k + 1 and years == sorted(years):
            n += sum(1 for y in years[:k] if y >= since.year)
        elif r["open"] is not None and r["open"] >= since:
            n += k
        else:
            return None
    return n


def compute_2015(path: Path, f: pd.DataFrame) -> tuple[dict, dict]:
    """워크시트 행(번호)별 NEW_COLS 값과 점검 건수. 파일은 읽기만 한다."""
    d = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    by_addr = {a: g for a, g in f.groupby("도로명주소")}
    vals: dict[str, dict] = {c: {} for c in NEW_COLS}
    stat = {"행": len(d), "행 못 찾음": 0, "판정단위 다름": 0, "호실 폐업수 다름": 0, "교체 판단불가(빈칸)": 0}
    for _, r in d.iterrows():
        no = r["번호"]
        floor, area = int(float(r["층"])), float(r["면적"])
        row = None
        for _, x in by_addr.get(r["도로명주소"], pd.DataFrame()).iterrows():
            if floor in [int(v) for v in x["floors"]] and pd.notna(x["area"]) and abs(float(x["area"]) - area) < 0.01:
                row = x
                break
        if row is None:
            stat["행 못 찾음"] += 1
            for c in NEW_COLS:
                vals[c][no] = ""
            continue
        level, spot_g, floor_g = _candidates(f, row["road_key"], row["jibun_key"] or "", floor, area)
        stat["판정단위 다름"] += int(level != r["우리 판정 단위"])
        n_cl = sum(1 for x in spot_g if not x["is_open"] and x["close"] and x["open"])
        stat["호실 폐업수 다름"] += int(str(n_cl) != r["우리_호실_폐업수"])
        for c, g in zip(NEW_COLS, (spot_g, floor_g)):
            v = count_since(g)
            vals[c][no] = "" if v is None else str(v)
            stat["교체 판단불가(빈칸)"] += int(v is None)
    return vals, stat


def add_2015(path: Path, f: pd.DataFrame) -> dict:
    """NEW_COLS를 `우리_운영자_교체수` 바로 뒤에 넣는다(있으면 값만 갱신). 백업 후 임시 파일로 쓰고 교체한다.

    사람이 입력 중일 수 있어 값 계산 뒤 파일을 다시 읽어 번호로 맞춘다. 기존 칸은 그대로 둔다.
    """
    import os
    import shutil
    backup = path.with_name(path.stem + ".backup_1224.csv")
    if not backup.exists():
        shutil.copy2(path, backup)
    vals, stat = compute_2015(path, f)
    cur = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)   # 최신 입력 반영
    orig = cur.copy()
    for c in NEW_COLS:
        v = cur["번호"].map(vals[c]).fillna("")
        if c in cur.columns:
            cur[c] = v
        else:
            cur.insert(list(cur.columns).index("우리_운영자_교체수") + 1 + NEW_COLS.index(c), c, v)
    tmp = path.with_name(path.name + ".tmp")
    cur.to_csv(tmp, index=False, encoding="utf-8-sig")
    os.replace(tmp, path)
    back = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    same = back[list(orig.columns)].equals(orig) if all(c in back.columns for c in orig.columns) else False
    stat["기존 칸 차이"] = 0 if same else int((back[list(orig.columns)].values != orig.values).sum()) \
        if back.shape[0] == orig.shape[0] else -1
    return stat


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (max(0.0, c - h), min(1.0, c + h))


def _mark(v) -> bool | None:
    s = str(v).strip().upper() if pd.notna(v) else ""
    if s in ("O", "Y", "1", "TRUE", "일치"):
        return True
    if s in ("X", "N", "0", "FALSE", "불일치"):
        return False
    return None


def summarize(path: Path, target: int = 30) -> dict:
    """채운 워크시트 집계(주소 없음). 판정불가는 빼고 예비로 채워 최대 target건."""
    d = pd.read_csv(path, encoding="utf-8-sig", dtype=str).fillna("")
    d["_res"] = d["예비"].str.strip().eq("")
    d["_na"] = d["판정불가"].map(_mark).eq(True)
    d["_h"] = d["일치(호실)"].map(_mark)
    d["_f"] = d["일치(층)"].map(_mark)
    # 12/24: 사람은 서울시 숫자만 적어도 된다. O/X가 비어 있으면 2015후 열과 숫자로 비교해 채운다.
    for mark, seoul, ours in (("_h", "서울시_호실_폐업수", "우리_호실_2015후"), ("_f", "서울시_층_폐업수", "우리_층_2015후")):
        if seoul in d and ours in d:
            sv = pd.to_numeric(d[seoul], errors="coerce"); ov = pd.to_numeric(d[ours], errors="coerce")
            auto = (sv == ov).where(sv.notna() & ov.notna())
            d[mark] = d[mark].where(d[mark].notna(), auto.map(lambda v: None if pd.isna(v) else bool(v)))
    d["_done"] = d["_na"] | d["_h"].notna() | d["_f"].notna()
    main = d[d["_res"]]
    n_na_main = int((main["_na"]).sum())
    res = d[~d["_res"] & d["_done"]]
    # 12/24: 서울시 점포이력은 층 단위라 호실을 못 가른 행도 층 일치는 센다(호실·층 각자 채운 행만 분모).
    filled = lambda x: ~x["_na"] & (x["_h"].notna() | x["_f"].notna())
    valid_main = main[filled(main)]
    need = max(0, target - len(valid_main))
    used = res[filled(res)].head(need)
    base = pd.concat([valid_main, used])
    out = {"n_main_rows": len(main), "n_undetermined_main": n_na_main, "n_reserve_used": len(used),
           "n_reserve_undetermined": int(res["_na"].sum()), "n_valid": len(base)}
    for name, col in (("호실", "_h"), ("층", "_f")):
        b = base[base[col].notna()]
        k, n = int(b[col].astype(bool).sum()), len(b)
        out[name] = {"k": k, "n": n, "rate": k / n if n else float("nan"), "ci95": wilson(k, n)}
    for name, key in (("표본층", "표본층"), ("층그룹", "층그룹")):
        tab = {}
        for g, b in base.groupby(key):
            tab[g] = {c: (int(b[c2].dropna().astype(bool).sum()), int(b[c2].notna().sum()))
                      for c, c2 in (("호실", "_h"), ("층", "_f"))}
        out[name] = tab
    return out


def print_summary(path: Path) -> None:
    r = summarize(path)
    print("[기준] 일치(호실·층)는 2015년 이후 개업 기준 열(우리_호실_2015후·우리_층_2015후 = 폐업 + 운영자 교체)과 서울시 값을 비교한 표기. "
          "일치(층)만 채운 행은 층에만 센다.")
    print(f"주 표본 {r['n_main_rows']}행, 판정불가(주) {r['n_undetermined_main']}건, 예비 사용 {r['n_reserve_used']}건, "
          f"집계 대상 {r['n_valid']}건")
    for name in ("호실", "층"):
        x = r[name]
        lo, hi = x["ci95"]
        print(f"일치({name}): {x['k']}/{x['n']} = {x['rate']:.1%}  Wilson 95% [{lo:.1%}, {hi:.1%}]")
    for title in ("표본층", "층그룹"):
        print(f"[{title}별 일치 k/n (호실 | 층)]")
        for g, t in r[title].items():
            print(f"  {g}: {t['호실'][0]}/{t['호실'][1]} | {t['층'][0]}/{t['층'][1]}")


def check_old_empty(path: Path) -> bool:
    """기존 워크시트에 사람이 채운 칸이 없으면 True."""
    if not path.exists():
        return True
    d = pd.read_csv(path, encoding="utf-8-sig", dtype=str).fillna("")
    human = [c for c in d.columns if c in HUMAN_COLS or c in ("서울시_점포수", "서울시_운영자수", "일치여부", "메모")]
    return not d[human].apply(lambda s: s.str.strip().ne("")).any().any()


def cafe_candidates(f: pd.DataFrame, k: int = 5, seed: int = 20261223) -> pd.DataFrame:
    e = eligible(f)
    e = e[e["area"].le(150) & (e["industry"] == "카페") & e["floors"].map(lambda x: list(x) == [1])]
    by_key = {key: g for key, g in f[f["road_key"].isin(e["road_key"])].groupby("road_key")}
    rows, seen = [], set()
    for _, r in e.sample(frac=1, random_state=seed).iterrows():
        if r["road_key"] in seen:
            continue
        h = run_judge(by_key, r, 1, float(r["area"]))
        if h.level != "spot":
            continue
        ch = h.n_operator_changes or 0
        if h.n_closed >= 2 or ch >= 3:
            seen.add(r["road_key"])
            rows.append({"자치구": r["gu"], "도로명주소": r["도로명주소"], "층": 1, "면적": float(r["area"]),
                         "판정 단위": h.level, "폐업 수": h.n_closed, "교체 수": ch})
            if len(rows) >= k:
                break
    return pd.DataFrame(rows)


EVENT_SINCE = pd.Timestamp("2015-01-01")
EVENT_COLS = ["번호", "판정단위", "이벤트", "종류", "시점", "설명", "확인", "메모"]
EVENT_FILE = "data/processed/spot_event_check.csv"


def _road_key_of(addr: str) -> str:
    m = re.search(r"서울특별시 (\S+구) (\S+) (\d+)(?:-(\d+))?", addr)
    if not m:
        return ""
    return f"{m.group(1)}|{m.group(2)}|{m.group(3)}-{m.group(4) or 0}"


def event_list(spots: pd.DataFrame, worksheet_row) -> list[dict]:
    """공개용: _events에서 기록 참조('rec')를 뺀 목록."""
    return [{k: v for k, v in e.items() if k != "rec"} for e in _events(spots, worksheet_row)]


def _events(spots: pd.DataFrame, worksheet_row) -> list[dict]:
    """워크시트 한 행의 판정 단위(`_candidates`)에서 이벤트를 뽑는다. 시점 오름차순.

    이벤트: (a) 폐업 = 개업 2015-01-01 이후인 폐업 기록, 시점 = 폐업 YYYY-MM.
            (b) 교체 = 영업 중 인허가의 운영자 연도 y0..yk에서 y_i로 바뀐 것 중, 끝난 재임의 시작 y_{i-1} >= 2015, 시점 = y_i 연도.
    사람 대조 규칙(코드가 아니라 사람이 적용): 교체 = 서울시 점포이력(어느 층이든 층 없음 포함, 같은 건물, 외식업)에
      같은 연도에 개업 또는 폐업한 기록이 있으면 O. 폐업 = 서울시 폐업이 +-6개월 안이면 O.
      서울시 기록 하나는 이벤트 하나만 확인한다. 같은 기간 겹치는 같은 브랜드 기록은 하나로 센다.
      대형 건물은 호수 체인으로 판단한다. 서울시 점포이력이 없으면 '-'(집계 제외).
    상호는 반환하지 않는다(설명에 업종만).
    """
    r = worksheet_row
    level, unit, _ = _candidates(spots, _road_key_of(str(r["도로명주소"])), "", int(float(r["층"])), float(r["면적"]))
    ev = []
    for x in unit:
        o = pd.Timestamp(x["open"]) if x["open"] else None
        if not x["is_open"] and x["close"] and o is not None and o >= EVENT_SINCE:
            ev.append({"판정단위": level, "종류": "폐업", "시점": pd.Timestamp(x["close"]).strftime("%Y-%m"),
                       "설명": f"{x['industry']} {o:%Y-%m} 개업", "rec": x})
        ys = [int(y) for y in (x.get("op_years") or "").split(",") if y] if x["is_open"] else []
        for prev, y in zip(ys, ys[1:]):
            if prev >= EVENT_SINCE.year:
                od = f"{o:%Y-%m}" if o is not None else "?"
                ev.append({"판정단위": level, "종류": "교체", "시점": str(y),
                           "설명": f"{x['industry']} 인허가 {od}, {prev}~{y} 운영자", "rec": x})
    return sorted(ev, key=lambda e: e["시점"])


def init_event_file(path: Path, spots: pd.DataFrame, worksheet: pd.DataFrame, max_no: int = 30) -> bool:
    """이벤트 대조 파일을 새로 만든다. 이미 있으면 건드리지 않고 False."""
    if path.exists():
        print(f"{path.name} 이미 있음 -> 덮어쓰지 않음")
        return False
    rows = []
    for _, r in worksheet.iterrows():
        if int(r["번호"]) > max_no:
            continue
        for i, e in enumerate(event_list(spots, r), 1):
            rows.append({"번호": r["번호"], "판정단위": e["판정단위"], "이벤트": i, "종류": e["종류"],
                         "시점": e["시점"], "설명": e["설명"], "확인": "", "메모": ""})
    pd.DataFrame(rows, columns=EVENT_COLS).to_csv(path, index=False, encoding="utf-8-sig")
    print(f"{path.name} 생성: {len(rows)}건")
    return True


def summarize_events(path: Path, worksheet, max_no: int = 30) -> dict:
    """이벤트 대조 파일 집계. '-'(서울시 점포이력 없음)는 분모에서 뺀다. worksheet는 경로 또는 DataFrame(층그룹 사용)."""
    d = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    w = worksheet if isinstance(worksheet, pd.DataFrame) else \
        pd.read_csv(worksheet, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    grp = dict(zip(w["번호"].astype(int), w["층그룹"]))
    d["번호"] = d["번호"].astype(int)
    m = d[d["번호"] <= max_no]
    x = m[m["확인"].isin(["O", "X"])].copy()
    x["_o"] = x["확인"].eq("O")
    k, n = int(x["_o"].sum()), len(x)
    row = x.groupby("번호")["_o"].mean()
    rate = lambda g: {"k": int(g["_o"].sum()), "n": len(g), "rows": int(g["번호"].nunique())}
    out = {"k": k, "n": n, "rate": k / n if n else float("nan"), "ci95": wilson(k, n),
           "n_rows": len(row), "row_mean": float(row.mean()) if len(row) else float("nan"),
           "all_match_rows": int((row == 1).sum()), "zero_rows": int((row == 0).sum()),
           "by_kind": {g: rate(b) for g, b in x.groupby("종류")},
           "by_floor": {g: rate(b) for g, b in x.assign(_g=x["번호"].map(grp)).groupby("_g")},
           "excluded_rows": sorted(set(m[m["확인"] == "-"]["번호"])),
           "rows_with_events": int(m["번호"].nunique()),
           "zero_event_rows": sorted(set(range(1, max_no + 1)) - set(m["번호"]))}
    return out


# ---- 우연 일치 기준선(12/24): 서울시 점포이력 대신 우리 데이터의 같은 건물 전체 기록을 대리로 쓴다 ----
NULL_SHIFTS = (-2, -1, 1, 2)
NULL_END = pd.Timestamp("2026-06-30")
NULL_FILE = "data/processed/spot_event_null.json"


def proxy_events(recs: list[dict], skip: dict | None = None) -> dict:
    """같은 건물 기록 전체(모든 층)에서 서울시가 보여 줄 만한 시점을 모은다. skip 기록은 뺀다.

    open/close = (연,월) 목록(인허가 개업·폐업일), op = 연도 목록(영업 중 인허가의 운영자 교체 연도, 서울시에서는 폐업+개업으로 보임).
    """
    key = lambda r: None if r is None else (r["open"], r["close"], r["industry"], tuple(r["floors"]), r["area"])
    sk = key(skip)
    out = {"open": [], "close": [], "op": []}
    for r in recs:
        if sk is not None and key(r) == sk:
            continue
        if r["open"]:
            out["open"].append((r["open"].year, r["open"].month))
        if not r["is_open"] and r["close"]:
            out["close"].append((r["close"].year, r["close"].month))
        if r["is_open"]:
            ys = [int(y) for y in (r.get("op_years") or "").split(",") if y]
            out["op"] += ys[1:]
    return out


def event_matches(kind: str, when: str, pe: dict) -> bool:
    """사람 대조 규칙을 기록 집합에 적용. 폐업: 시점 YYYY-MM 기준 +-6개월 안에 폐업(운영자 교체는 해당 연도가 창에 걸리면).
    교체: 시점 연도에 개업·폐업·운영자 교체가 있으면."""
    if kind == "교체":
        y = int(when)
        return any(a == y for a, _ in pe["open"] + pe["close"]) or y in pe["op"]
    y, m = int(when[:4]), int(when[5:7])
    t = y * 12 + m - 1
    if any(abs(a * 12 + b - 1 - t) <= 6 for a, b in pe["close"]):
        return True
    lo, hi = (t - 6) // 12, (t + 6) // 12
    return any(lo <= a <= hi for a in pe["op"])


def shift_when(kind: str, when: str, s: int) -> str | None:
    """s년 이동한 시점. 2015-01 이전이거나 2026-06 이후면 None."""
    if kind == "교체":
        y = int(when) + s
        return str(y) if EVENT_SINCE.year <= y <= NULL_END.year else None
    y, m = int(when[:4]) + s, int(when[5:7])
    t = pd.Timestamp(year=y, month=m, day=1)
    return f"{y}-{m:02d}" if EVENT_SINCE <= t <= NULL_END else None


def null_trials(path: Path, spots: pd.DataFrame, ws: pd.DataFrame, max_no: int = 30) -> list[dict]:
    """O/X 채워진 이벤트마다 {kind, true, excl, shifted(full), shifted_excl} 결과. 건물 기록은 road_key 전 층."""
    d = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    d["번호"] = d["번호"].astype(int)
    from core.history import _rec
    trials = []
    for _, r in ws[ws["번호"].astype(int) <= max_no].iterrows():
        g = d[d["번호"] == int(r["번호"])]
        evs = _events(spots, r)
        if len(evs) != len(g) or any((e["종류"], e["시점"]) != (k, t) for e, k, t in zip(evs, g["종류"], g["시점"])):
            raise ValueError(f"행 {r['번호']}: 이벤트 파일과 event_list 불일치")
        rk = _road_key_of(str(r["도로명주소"]))
        bld = [_rec(x) for _, x in spots[spots["road_key"] == rk].iterrows()] if rk else []
        full = proxy_events(bld)
        for e, mark in zip(evs, g["확인"]):
            if mark not in ("O", "X"):
                continue
            ex = proxy_events(bld, skip=e["rec"])
            t = {"kind": e["종류"], "human": mark == "O", "n_bld": len(bld),
                 "true_full": event_matches(e["종류"], e["시점"], full),
                 "true_excl": event_matches(e["종류"], e["시점"], ex), "shifts": {}}
            for s in NULL_SHIFTS:
                w = shift_when(e["종류"], e["시점"], s)
                if w is not None:
                    t["shifts"][s] = (event_matches(e["종류"], w, full), event_matches(e["종류"], w, ex))
            trials.append(t)
    return trials


def summarize_null(trials: list[dict]) -> dict:
    def rt(k, n):
        lo, hi = wilson(k, n)
        return {"k": k, "n": n, "rate": k / n if n else float("nan"), "ci95": [lo, hi]}
    out = {"n_events": len(trials), "human": rt(sum(t["human"] for t in trials), len(trials)), "by_kind": {}}
    for kind in (None, "교체", "폐업"):
        ts = [t for t in trials if kind is None or t["kind"] == kind]
        o = {"n_events": len(ts),
             "true_full": rt(sum(t["true_full"] for t in ts), len(ts)),
             "true_excl_own": rt(sum(t["true_excl"] for t in ts), len(ts)),
             "human": rt(sum(t["human"] for t in ts), len(ts)), "shift": {}}
        for s in NULL_SHIFTS:
            u = [t["shifts"][s] for t in ts if s in t["shifts"]]
            o["shift"][str(s)] = {"full": rt(sum(a for a, _ in u), len(u)), "excl_own": rt(sum(b for _, b in u), len(u))}
        u = [v for t in ts for v in t["shifts"].values()]
        o["shift_pooled"] = {"full": rt(sum(a for a, _ in u), len(u)), "excl_own": rt(sum(b for _, b in u), len(u))}
        out["by_kind"]["전체" if kind is None else kind] = o
    return out


def print_null(r: dict) -> None:
    f = lambda t: f"{t['k']}/{t['n']} = {t['rate']:.1%} [{t['ci95'][0]:.1%}, {t['ci95'][1]:.1%}]"
    print(f"우연 일치 기준선 (이벤트 {r['n_events']}건, 사람 대조 {f(r['human'])})")
    for g, o in r["by_kind"].items():
        print(f"[{g}] 이벤트 {o['n_events']}건 | 사람 {f(o['human'])}")
        print(f"  대리 기록 참 시점(자기 기록 포함) {f(o['true_full'])}")
        print(f"  대리 기록 참 시점(자기 기록 제외) {f(o['true_excl_own'])}")
        for s, v in o["shift"].items():
            print(f"  이동 {int(s):+d}년  전체기록 {f(v['full'])} | 자기 제외 {f(v['excl_own'])}")
        p = o["shift_pooled"]
        print(f"  이동 합산 전체기록 {f(p['full'])} | 자기 제외 {f(p['excl_own'])}")


def print_event_summary(path: Path, worksheet: Path) -> None:
    r = summarize_events(path, worksheet)
    lo, hi = r["ci95"]
    print(f"이벤트 일치 {r['k']}/{r['n']} = {r['rate']:.1%}  Wilson 95% [{lo:.1%}, {hi:.1%}]  (확인 행 {r['n_rows']})")
    print(f"행 단위 평균 {r['row_mean']:.1%}, 전부 일치 행 {r['all_match_rows']}/{r['n_rows']}, 0% 행 {r['zero_rows']}")
    for g, t in r["by_kind"].items():
        print(f"  {g}: {t['k']}/{t['n']} = {t['k'] / t['n']:.1%}")
    for g, t in r["by_floor"].items():
        print(f"  {g}: {t['k']}/{t['n']} ({t['rows']}행)")
    print(f"제외(서울시 점포이력 없음 '-') 행 {r['excluded_rows']}, 이벤트 0건 행 {r['zero_event_rows']}")


def verify_events(root: Path, f: pd.DataFrame, ws: pd.DataFrame, path: Path, max_no: int = 30) -> int:
    """event_list 결과가 파일의 종류·시점과 행별로 같은지. 다른 행 수를 돌려준다."""
    d = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    bad = 0
    for _, r in ws[ws["번호"].astype(int) <= max_no].iterrows():
        got = [(e["종류"], e["시점"]) for e in event_list(f, r)]
        g = d[d["번호"] == str(r["번호"])]
        if got != list(zip(g["종류"], g["시점"])):
            bad += 1
    return bad


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(__file__).resolve().parent.parent
    out = root / "data/processed/spot_check_30.csv"
    ev_path = root / EVENT_FILE
    if "--event-null" in sys.argv:
        import json
        f = pd.read_parquet(root / "data/processed/spots.parquet")
        ws = pd.read_csv(out, encoding="utf-8-sig", dtype=str, keep_default_na=False)
        res = summarize_null(null_trials(ev_path, f, ws))
        print_null(res)
        (root / NULL_FILE).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    if "--event-summary" in sys.argv:
        print_event_summary(ev_path, out)
        return
    if "--init-events" in sys.argv or "--events" in sys.argv or "--verify-events" in sys.argv:
        f = pd.read_parquet(root / "data/processed/spots.parquet")
        ws = pd.read_csv(out, encoding="utf-8-sig", dtype=str, keep_default_na=False)
        if "--init-events" in sys.argv:
            init_event_file(ev_path, f, ws)
        elif "--verify-events" in sys.argv:
            bad = verify_events(root, f, ws, ev_path)
            print("ok" if bad == 0 else f"불일치 {bad}행")
        else:
            nos = [a for a in sys.argv[sys.argv.index("--events") + 1:] if not a.startswith("--")]
            for no in nos:
                r = ws[ws["번호"] == no].iloc[0]
                ev = event_list(f, r)
                lv = _candidates(f, _road_key_of(str(r["도로명주소"])), "", int(float(r["층"])), float(r["면적"]))[0]
                addr = f" | {r['도로명주소'].split('(')[0].strip()}" if "--show-address" in sys.argv else ""
                print(f"[{no}] {r['자치구']} | {r['층']}층 | {lv}{addr} | 이벤트 {len(ev)}")
                for i, e in enumerate(ev, 1):
                    print(f"  {i}. {e['종류']} {e['시점']} ({e['설명']})")
        return
    if "--add-2015" in sys.argv:
        f = load_frame(root)
        stat = add_2015(out, f)
        print({k: v for k, v in stat.items()})
        print("ok" if stat["기존 칸 차이"] == 0 else f"기존 칸 차이 {stat['기존 칸 차이']}")
        return
    if "--summary" in sys.argv:
        print_summary(out if len(sys.argv) < 3 or sys.argv[2].startswith("--") else Path(sys.argv[2]))
        return
    f = load_frame(root)
    print(f"검수 후보 풀 {len(eligible(f)):,}건 (전체 {len(f):,})")
    ws = build_worksheet(f)
    if not check_old_empty(out):
        out = root / "data/processed/spot_check_30_v2.csv"
        print("기존 워크시트에 입력값 있음 -> v2로 저장")
    ws.to_csv(out, index=False, encoding="utf-8-sig")
    main_ws = ws[ws["예비"] == ""]
    print(f"워크시트 주 {len(main_ws)} + 예비 {len(ws) - len(main_ws)} -> {out.name}")
    print("주 표본 층위별", main_ws["표본층"].value_counts().to_dict(), "| 예비", ws[ws["예비"] == "Y"]["표본층"].value_counts().to_dict())
    print("층그룹(주)", main_ws["층그룹"].value_counts().to_dict(), "| 자치구 수", ws["자치구"].nunique())
    print("우리 판정 단위(주)", main_ws["우리 판정 단위"].value_counts().to_dict())
    c = cafe_candidates(f)
    print("카페 후보")
    print(c.to_string(index=False))


if __name__ == "__main__":
    main()
