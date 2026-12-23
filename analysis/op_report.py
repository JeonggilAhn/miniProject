"""운영자 교체 연결 수치 보고 + 수동 대조 30건 표: python -m analysis.op_report

상호는 출력하지 않는다. 대조표(link_check_30.csv)는 data/raw/mfds_changes/에만 저장한다(커밋 안 됨).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import op_link as O
from .clean import CUTOFF
from .load import SECTOR, load_raw

SEED = 20261222


def kind_check(m: pd.DataFrame) -> dict:
    """저장본에는 변경 전·후 내용이 없어 유형 자체는 재분류 못 함. 무작위 100행 분포 + 간접 의심 패턴 건수."""
    m = m.drop_duplicates()
    s = m.sample(100, random_state=SEED)
    star = m["bssh_nm"].str.contains(r"\*", regex=True)
    rep = m[(m["reason"] == "변경민원") & (m["kind"] == "rep")]
    per = rep.drop_duplicates(["prmt_no", "chng_dt"]).groupby("prmt_no").size()
    day = m[m["reason"] == "변경민원"].groupby(["prmt_no", "chng_dt"])["kind"].agg(set)
    both = day[day.map(lambda k: "rep" in k and bool(k & {"address", "area", "other"}))]
    return {"sample_kind": s["kind"].value_counts().to_dict(),
            "sample_reason_변경민원": int((s["reason"] == "변경민원").sum()),
            "상호에 * 포함 인허가 행(rep 오분류 후보)": int((star & (m["kind"] == "rep")).sum()),
            "그 인허가 수": int(m[star & (m["kind"] == "rep")]["prmt_no"].nunique()),
            "한 인허가 교체 10회 이상": int((per >= 10).sum()),
            "같은 날 rep+주소/면적/기타 동시": int(len(both))}


def main(root="."):
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(root)
    raw_dir = root / "data/raw"
    raw = load_raw(raw_dir)
    raw["industry"] = raw["업태구분명"].map(SECTOR)
    m = pd.read_parquet(raw_dir / O.MFDS_FILE)
    mm = m.drop_duplicates()
    rep = O.replacements(mm)
    ours, theirs = O.our_licences(raw), O.mfds_licences(mm)
    linked = O.summarize(O.link(ours, theirs), rep)
    n_open = len(ours)
    vc = linked["op_info"].value_counts()
    print(f"영업 중 인허가(대상 업종·개업일·자치구·상호 있음) {n_open:,} / 식약처 일반·휴게 인허가 {len(theirs):,}")
    mt = linked[linked["op_info"] == "matched"]
    amb = int(vc.get("ambiguous", 0))
    print(f"연결 matched {len(mt):,} ({len(mt) / n_open:.1%}) / ambiguous {amb:,} ({amb / n_open:.1%}) / none {int(vc.get('none', 0)):,}")
    cand = len(mt) + amb
    print(f"후보가 있는 우리 인허가 중 1:1 비율 {len(mt) / cand:.1%} (n {cand:,}) | 식약처 쪽 1:1 연결 {len(mt) / len(theirs):.1%} (n {len(theirs):,})")
    key = ["nname", "gu", "sec", "year"]
    kt = theirs.groupby(key).size().rename("nt")
    ko = ours.groupby(key).size().rename("no")
    both = pd.concat([kt, ko], axis=1).dropna()
    bad = both[(both["nt"] > 1) | (both["no"] > 1)]
    print(f"버린 다대일·일대다: 키 {len(bad):,}개 (우리 {int(bad['no'].sum()):,}건, 식약처 {int(bad['nt'].sum()):,}건 버림); "
          f"우리 쪽 중복(no>1) 키 {int((bad['no'] > 1).sum()):,}, 식약처 쪽 중복(nt>1) 키 {int((bad['nt'] > 1).sum()):,}")
    ch = mt["op_changes"].astype(int)
    dist = pd.cut(ch, [-1, 0, 1, 2, 10**6], labels=["0", "1", "2", "3+"]).value_counts().reindex(["0", "1", "2", "3+"])
    print(f"교체 수 분포(matched n {len(mt):,}): " + ", ".join(f"{k} {v:,}({v / len(mt):.1%})" for k, v in dist.items()))
    tot, sure = len(rep), int(rep["sure"].sum())
    mrep = rep[rep["prmt_no"].isin(mt["prmt_no"])]
    print(f"교체 건(연결분 {len(mrep):,}): 확실 {int(mrep['sure'].sum()):,} ({mrep['sure'].mean():.1%}) / 추정(rep만) {int((~mrep['sure']).sum()):,} ({(~mrep['sure']).mean():.1%}); 식약처 전체 교체 {tot:,} 중 확실 {sure / tot:.1%}")
    print(f"tenure(교체 3+ 연결분): {mt['op_tenure_bin'].value_counts().to_dict()}")
    # 지위승계 사유 참고(규칙상 세지 않음)
    succ = mm[mm["reason"].str.startswith("변경민원(지위승계")]
    sd = succ[["prmt_no", "chng_dt"]].drop_duplicates()
    rd = rep[["prmt_no", "chng_dt"]]
    ov = sd.merge(rd, on=["prmt_no", "chng_dt"]).shape[0]
    print(f"[참고] 사유가 '변경민원(지위승계…)'인 날짜 {len(sd):,}건, 그중 규칙 교체일과 겹침 {ov:,}건 -> 규칙에서 빠지는 건 {len(sd) - ov:,}건 (인허가 {sd[~sd.set_index(['prmt_no','chng_dt']).index.isin(rd.set_index(['prmt_no','chng_dt']).index)]['prmt_no'].nunique():,}곳)")
    print("kind 점검:", kind_check(mm))

    # 2년 내 확실 교체 하한 (업종별)
    lim = ours.merge(raw[["관리번호", "industry"]], on="관리번호")
    lim = lim.merge(linked[["관리번호", "op_info", "prmt_no"]], on="관리번호")
    lim = lim[lim["open"] <= CUTOFF - pd.Timedelta(days=730)]
    r2 = rep.merge(lim[["prmt_no", "open"]].dropna(), on="prmt_no")
    r2 = r2[(r2["dt"] > r2["open"]) & (r2["dt"] <= r2["open"] + pd.Timedelta(days=730))]
    sure_p = set(r2[r2["sure"]]["prmt_no"])
    any_p = set(r2["prmt_no"])
    lim["sure2"] = lim["prmt_no"].isin(sure_p)
    lim["any2"] = lim["prmt_no"].isin(any_p)
    print(f"2년 내 교체 하한 (개업 후 2년 이상 관측, 영업 중 n {len(lim):,}, 연결 {int((lim['op_info'] == 'matched').sum()):,}):")
    for ind, g in lim.groupby("industry"):
        mg = g[g["op_info"] == "matched"]
        print(f"  {ind}: 확실 {g['sure2'].sum() / len(g):.1%} (전체 영업 중 n {len(g):,}) | 연결분 기준 확실 {mg['sure2'].mean():.1%}, "
              f"추정 포함 {mg['any2'].mean():.1%} (n {len(mg):,})")
    print(f"  전체: 확실 {lim['sure2'].mean():.1%} (n {len(lim):,}), 연결분 기준 확실 {lim[lim['op_info'] == 'matched']['sure2'].mean():.1%}")

    # 수동 대조 30건 (원문 상호 포함: raw 폴더에만)
    rng = np.random.default_rng(SEED)
    pick = []
    for label, pool, k in [("교체3+", mt[mt["op_changes"] >= 3], 6), ("교체1~2", mt[(mt["op_changes"] >= 1) & (mt["op_changes"] < 3)], 16),
                           ("교체0", mt[mt["op_changes"] == 0], 8)]:
        s = pool.sample(min(k, len(pool)), random_state=int(rng.integers(1 << 30))).assign(stratum=label)
        pick.append(s)
    tbl = pd.concat(pick)
    tbl = tbl.rename(columns={"사업장명": "우리_상호", "mfds_name": "식약처_상호", "gu": "자치구", "year": "연도"})
    tbl = tbl[["관리번호", "우리_상호", "식약처_상호", "자치구", "연도", "op_changes", "op_changes_sure", "op_tenure_bin", "stratum"]]
    outp = raw_dir / "mfds_changes/link_check_30.csv"
    tbl.to_csv(outp, index=False, encoding="utf-8-sig")
    print(f"link_check_30.csv {len(tbl)}건 (층화: {tbl['stratum'].value_counts().to_dict()}) -> {outp.relative_to(root)}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
