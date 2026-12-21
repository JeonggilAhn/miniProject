"""사전 검증 재현: python -m analysis.reproduce [프로젝트 루트]  (상호는 출력하지 않음)"""
import sys
from pathlib import Path

import pandas as pd

from .clean import CUTOFF, add_franchise, clean
from .dong import assign_dong
from .load import SECTOR, load_raw
from .model import fit_evaluate, prepare, split


def report(tag, r):
    g = r["grade_rate"]
    print(f"[{tag}] 학습 {r['n_train']:,} / 테스트 {r['n_test']:,} | 폐업률 학습 {r['rate_train']:.1%} 테스트 {r['rate_test']:.1%}")
    print(f"  AUC {r['auc']:.3f} [{r['ci'][0]:.3f}~{r['ci'][1]:.3f}] | 등급 낮/보/높 {g[0]:.1%}/{g[1]:.1%}/{g[2]:.1%} "
          f"(n {r['grade_n']}) | 높음/평균 {g[2] / r['rate_test']:.2f}배")


def main(root="."):
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(root)
    raw = load_raw(root / "data/raw")
    print(f"원본 {len(raw):,}건")
    d, stats = clean(raw, CUTOFF, return_stats=True)
    for k, v in stats.items():
        print(f"  {k}: {v:,}")
    universe = raw[raw["업태구분명"].isin(SECTOR) & raw["open"].notna()]
    universe_xy = universe.dropna(subset=["좌표정보(X)", "좌표정보(Y)"])
    # 사전 검증과 같이 좌표 있는 업소만 상호 집계 대상으로 둠 (A) / 좌표 무관 전체 (B)
    d["franchise"] = add_franchise(d, universe_xy)
    d["franchise_all"] = add_franchise(d, universe)
    d["dong"] = assign_dong(d, root / "data/raw/geo/HangJeongDong_ver20261001.geojson")
    print(f"행정동 판정 {d['dong'].notna().mean():.1%}")
    d = prepare(d)
    tr, te = split(d, CUTOFF)
    print(f"가맹 추정 비율 (학습+테스트, 좌표 있는 집계) {pd.concat([tr, te])['franchise'].mean():.1%}")
    report("행정동 판정 업소만", fit_evaluate(tr[tr.dong.notna()], te[te.dong.notna()]))
    report("행정동 필터 없음", fit_evaluate(tr, te))
    d2 = d.assign(franchise=d["franchise_all"])
    tr2, te2 = split(d2, CUTOFF)
    report("필터 없음 + 가맹 집계에 좌표 없는 업소 포함", fit_evaluate(tr2, te2))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
