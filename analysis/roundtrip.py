"""주소 왕복 검증: 인허가 주소 -> 카카오 geocode -> road_key/jibun_key를 인허가 쪽 키와 비교 (기획서 성공 기준 90%).

실행: python -m analysis.roundtrip [--n 200] [--seed 20261223]
결과 CSV(`data/processed/roundtrip_200.csv`)에는 주소 원문이 들어간다(커밋 금지, 화면 출력 안 함). 상호는 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

from .clean import CUTOFF, clean
from .keys import add_keys
from .load import load_raw


def _split(key):
    """'구|이름|본-부' -> (구, 이름, 본, 부). 실패 시 None."""
    if not isinstance(key, str) or key.count("|") != 2:
        return None
    gu, name, num = key.split("|")
    main, _, sub = num.partition("-")
    return gu, name, main, sub


def compare_keys(ours: str | None, theirs: str | None) -> str:
    """키 하나 비교 결과: match | no_ours | no_theirs | gu | name | main_no | sub_no."""
    if not ours:
        return "no_ours"
    if not theirs:
        return "no_theirs"
    if ours == theirs:
        return "match"
    a, b = _split(ours), _split(theirs)
    if a is None or b is None:
        return "name"
    if a[0] != b[0]:
        return "gu"
    if a[1] != b[1]:
        return "name"
    if a[2] != b[2]:
        return "main_no"
    return "sub_no"


def summarize(rows: list[dict]) -> dict:
    """행(road_result, jibun_result, error) -> 일치율·유형 건수."""
    n = len(rows)
    ok = [r for r in rows if not r.get("error")]
    road = sum(r["road_result"] == "match" for r in ok)
    jib = sum(r["jibun_result"] == "match" for r in ok)
    either = sum(r["road_result"] == "match" or r["jibun_result"] == "match" for r in ok)
    return {
        "n": n, "n_ok": len(ok),
        "road_match": road, "jibun_match": jib, "either_match": either,
        "road_rate": road / n if n else 0.0, "jibun_rate": jib / n if n else 0.0,
        "either_rate": either / n if n else 0.0,
        "errors": dict(Counter(r["error"] for r in rows if r.get("error"))),
        "road_types": dict(Counter(r["road_result"] for r in ok)),
        "jibun_types": dict(Counter(r["jibun_result"] for r in ok)),
    }


def sample_addresses(d: pd.DataFrame, n: int, seed: int) -> pd.DataFrame:
    """도로명 키가 있는 업소에서 자치구 층화(비례) 무작위 n건."""
    d = d[d["road_key"].notna() & d["도로명주소"].notna()]
    d = d[d["gu"] != "?"]
    frac = n / len(d)
    parts = [g.sample(n=max(1, round(len(g) * frac)), random_state=seed) for _, g in d.groupby("gu")]
    s = pd.concat(parts)
    if len(s) > n:
        s = s.sample(n=n, random_state=seed)
    elif len(s) < n:
        s = pd.concat([s, d.drop(s.index).sample(n=n - len(s), random_state=seed)])
    return s.sample(frac=1, random_state=seed)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261223)
    ap.add_argument("--sleep", type=float, default=0.12)
    args = ap.parse_args(argv)

    from core import geocode as geocode_fn
    from core.keyfile import load_runtime_keys
    from core.types import GeocodeError
    load_runtime_keys()

    root = Path(__file__).resolve().parent.parent
    d = add_keys(clean(load_raw(root / "data/raw"), CUTOFF))
    s = sample_addresses(d, args.n, args.seed)
    print(f"표본 {len(s)}건 (도로명 키 있는 정제본 {int(d['road_key'].notna().sum()):,}건에서 자치구 층화)")

    rows = []
    for _, r in s.iterrows():
        rec = {"gu": r["gu"], "도로명주소": r["도로명주소"], "our_road_key": r["road_key"],
               "our_jibun_key": r["jibun_key"], "kakao_road_key": "", "kakao_jibun_key": "",
               "road_result": "", "jibun_result": "", "error": ""}
        try:
            loc = geocode_fn(str(r["도로명주소"]))
            rec["kakao_road_key"], rec["kakao_jibun_key"] = loc.road_key, loc.jibun_key
            rec["road_result"] = compare_keys(r["road_key"], loc.road_key)
            rec["jibun_result"] = compare_keys(r["jibun_key"], loc.jibun_key)
        except GeocodeError as e:
            rec["error"] = str(e)
            if str(e) in ("no_key", "auth"):
                print(f"중단: {e} (키 확인 필요)")
                return 1
        rows.append(rec)
        time.sleep(args.sleep)

    out = root / "data/processed/roundtrip_200.csv"
    pd.DataFrame(rows).to_csv(out, index=False, encoding="utf-8-sig")
    sm = summarize(rows)
    print(f"성공 응답 {sm['n_ok']}/{sm['n']}, 실패 코드 {sm['errors']}")
    print(f"도로명 일치 {sm['road_match']}/{sm['n']} = {sm['road_rate']:.1%}")
    print(f"지번 일치 {sm['jibun_match']}/{sm['n']} = {sm['jibun_rate']:.1%}")
    print(f"둘 중 하나 {sm['either_match']}/{sm['n']} = {sm['either_rate']:.1%}")
    print(f"도로명 유형 {sm['road_types']}")
    print(f"지번 유형 {sm['jibun_types']}")
    print(f"90% 기준: {'통과' if sm['either_rate'] >= 0.9 else '미달'} (도로명 단독 {'통과' if sm['road_rate'] >= 0.9 else '미달'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
