"""운영자 교체 연결 (기획서 3.2 판정 5): 식약처 변경 이력 -> 우리 인허가 -> spots.op_* 컬럼.

교체 = reason == "변경민원" AND kind == "rep", 같은 인허가·같은 날짜는 1회.
같은 날 kind == "name"도 있으면 확실(sure), 없으면 추정.
연결 = 정규화 상호 + 자치구 + 업종(일반/휴게) + 인허가 연도가 양쪽 모두 1:1인 것만.
상호·인허가번호·변경일은 data/raw/mfds_changes/ 중간 산출물에만 두고 spots에는 넣지 않는다.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

MFDS_FILE = "mfds_changes/mfds_changes_seoul.parquet"
LINK_FILE = "mfds_changes/op_link.parquet"      # raw 전용 중간 산출물 (상호·관리번호·prmt_no 포함)
SECTOR_MFDS = {"일반음식점": "일반", "휴게음식점": "휴게"}
OP_COLS = ["op_info", "op_changes", "op_changes_sure", "op_tenure_bin", "op_tenures", "op_years", "op_sure_seq"]
TENURE_LABELS = ["lt1y", "1to3y", "ge3y"]


_PAREN = re.compile(r"[\(\[].*?[\)\]]")


def norm_name(s) -> str | None:
    """공백·괄호(내용 포함)·법인 표기·특수문자 제거, 소문자. 빈 값이면 None."""
    s = str(s)
    s = s.replace("주식회사", "").replace("유한회사", "").replace("㈜", "").replace("(주)", "")
    s = s.replace("（", "(").replace("）", ")")
    s = _PAREN.sub(" ", s)
    s = "".join(ch for ch in s.lower() if ch.isalnum())
    return s or None


def norm_names(names: pd.Series) -> pd.Series:
    """고유 값마다 한 번만 정규화(같은 상호가 많아 빠름). 결과는 names.map(norm_name)과 같다."""
    txt = names.astype(str)  # norm_name도 str()부터 시작하므로 결측도 같은 결과
    cache = {v: norm_name(v) for v in txt.drop_duplicates()}
    return pd.Series(txt.map(cache.get), index=names.index, name=names.name)


def _valid_prmt(m: pd.DataFrame) -> pd.DataFrame:
    """prmt_no가 비었거나 앞 4자리가 연도(숫자)가 아닌 행은 연결에 쓸 수 없어 제외."""
    p = m["prmt_no"]
    return m[p.notna() & p.astype(str).str.match(r"^\d{4}")]


def replacements(m: pd.DataFrame) -> pd.DataFrame:
    """식약처 변경 이력 -> 인허가별 교체 일자 표(prmt_no, chng_dt, sure). 같은 날 1회.

    교체 = kind rep AND reason이 `변경민원` 또는 `변경민원(지위승계 : ...)`로 시작.
    확실 = 그날 지위승계 사유가 있거나 같은 날 kind name도 있음, 추정 = 그 외.
    """
    m = _valid_prmt(m.drop_duplicates())
    chg = m["reason"].str.startswith("변경민원")
    succ = m["reason"].str.startswith("변경민원(지위승계")
    rep = m[chg & (m["kind"] == "rep")][["prmt_no", "chng_dt"]].drop_duplicates()
    sure_days = pd.concat([m[chg & (m["kind"] == "name")][["prmt_no", "chng_dt"]],
                           m[succ & (m["kind"] == "rep")][["prmt_no", "chng_dt"]]]).drop_duplicates()
    sure_days = sure_days.assign(sure=True)
    out = rep.merge(sure_days, on=["prmt_no", "chng_dt"], how="left")
    out["sure"] = out["sure"].eq(True)
    out["dt"] = pd.to_datetime(out["chng_dt"], format="%Y%m%d", errors="coerce")
    return out.dropna(subset=["dt"]).reset_index(drop=True)


def tenure_bin(dates) -> str | None:
    """교체가 3번 이상일 때만: 연속 교체 간격 중앙값 -> lt1y / 1to3y / ge3y."""
    d = np.sort(pd.to_datetime(pd.Series(list(dates))).values)
    if len(d) < 3:
        return None
    gaps = np.diff(d).astype("timedelta64[D]").astype(int)
    med = float(np.median(gaps))
    if med < 365:
        return "lt1y"
    return "1to3y" if med < 365 * 3 else "ge3y"


def _bin(days: float) -> str:
    return "lt1y" if days < 365 else ("1to3y" if days < 365 * 3 else "ge3y")


def tenure_seq(open_date, dates) -> str | None:
    """지난 운영자별 운영 기간 구간을 순서대로 쉼표로 잇는다 (지금 운영자는 넣지 않음).

    1번째 = 인허가일 -> 1번째 교체, k번째 = (k-1)번째 교체 -> k번째 교체. 날짜는 남기지 않는다.
    """
    if dates is None or len(dates) == 0 or pd.isna(open_date):
        return None
    d = np.sort(pd.to_datetime(pd.Series(list(dates))).values)
    starts = np.concatenate([[np.datetime64(pd.Timestamp(open_date))], d[:-1]])
    days = np.maximum((d - starts).astype("timedelta64[D]").astype(int), 0)
    return ",".join(_bin(x) for x in days)


def year_seq(open_date, dates) -> str | None:
    """인허가 연도 + 교체 연도를 순서대로 쉼표로 (연도만, 월·일 없음). 운영자 k = years[k-1]~years[k]."""
    if dates is None or len(dates) == 0 or pd.isna(open_date):
        return None
    d = sorted(pd.to_datetime(pd.Series(list(dates))))
    return ",".join(str(y) for y in [pd.Timestamp(open_date).year] + [x.year for x in d])


def sure_seq(rows: pd.DataFrame | None) -> str | None:
    """교체마다 확실(1)/추정(0)을 날짜 순서대로."""
    if rows is None or len(rows) == 0:
        return None
    return ",".join("1" if s else "0" for s in rows.sort_values("dt")["sure"])


def short_share(spots: pd.DataFrame) -> dict:
    """업종별: 연결된 영업 중 인허가의 지난 운영자 중 1년 안에 넘긴 비율 (+ 운영자 수)."""
    t = spots.loc[spots["op_tenures"].notna(), ["industry", "op_tenures"]].copy()
    t["bins"] = t["op_tenures"].str.split(",")
    t = t.explode("bins")
    g = t.groupby("industry")["bins"]
    return {ind: {"share": round(float((s == "lt1y").mean()), 4), "n": int(len(s))} for ind, s in g}


def mfds_licences(m: pd.DataFrame) -> pd.DataFrame:
    """식약처 쪽 인허가 1행(prmt_no, 정규화 상호, 자치구, 업종, 연도). 일반/휴게만."""
    m = _valid_prmt(m.drop_duplicates())
    lic = m.drop_duplicates("prmt_no")[["prmt_no", "bssh_nm", "industry", "gu"]].copy()
    lic["sec"] = lic["industry"].map(SECTOR_MFDS)
    lic = lic.dropna(subset=["sec"])
    lic["nname"] = norm_names(lic["bssh_nm"])
    lic["year"] = lic["prmt_no"].str[:4].astype(int)
    lic = lic.dropna(subset=["nname"])
    return lic[lic["gu"].ne("")]


def our_licences(raw: pd.DataFrame) -> pd.DataFrame:
    """우리 쪽 영업 중 인허가(관리번호, 정규화 상호, 자치구, 업종, 연도). raw는 load_raw 결과."""
    r = raw[~raw["closed"] & raw["open"].notna()].copy()
    r["sec"] = r["src"]
    r["gu"] = r["지번주소"].astype(str).str.extract(r"서울특별시 (\S+구)")[0]
    r["nname"] = norm_names(r["사업장명"])
    r["year"] = r["open"].dt.year
    r = r.dropna(subset=["gu", "nname"])
    return r[["관리번호", "사업장명", "sec", "gu", "nname", "year", "open"]]


def link(ours: pd.DataFrame, theirs: pd.DataFrame) -> pd.DataFrame:
    """키 단위로 양쪽 건수를 세어 1:1만 matched. 반환: 우리 행 + prmt_no(없으면 NaN) + op_info."""
    key = ["nname", "gu", "sec", "year"]
    nt = theirs.groupby(key).size().rename("n_their")
    no = ours.groupby(key).size().rename("n_ours")
    o = ours.join(no, on=key).join(nt, on=key)
    o["n_their"] = o["n_their"].fillna(0).astype(int)
    one = (o["n_ours"] == 1) & (o["n_their"] == 1)
    o["op_info"] = np.where(one, "matched", np.where(o["n_their"] > 0, "ambiguous", "none"))
    o = o.merge(theirs[key + ["prmt_no", "bssh_nm"]].rename(columns={"bssh_nm": "mfds_name"}),
                on=key, how="left")
    o.loc[o["op_info"] != "matched", ["prmt_no", "mfds_name"]] = np.nan
    # 다대일이면 병합이 행을 늘리므로 ambiguous 행은 우리 쪽 1행으로 접는다
    o = o.drop_duplicates("관리번호")
    return o


def summarize(linked: pd.DataFrame, rep: pd.DataFrame) -> pd.DataFrame:
    """연결된 행에 교체 수·확실 수·tenure 구간을 붙인다 (교체 없는 연결 업소는 0)."""
    g = rep.groupby("prmt_no")
    agg = pd.DataFrame({"op_changes": g.size(), "op_changes_sure": g["sure"].sum().astype(int)})
    agg["op_tenure_bin"] = g["dt"].apply(tenure_bin)
    o = linked.join(agg, on="prmt_no")
    seqs = g["dt"].apply(list)
    o["op_tenures"] = [tenure_seq(op, seqs.get(p)) if isinstance(p, str) else None
                       for op, p in zip(o["open"], o["prmt_no"])]
    o["op_years"] = [year_seq(op, seqs.get(p)) if isinstance(p, str) else None
                     for op, p in zip(o["open"], o["prmt_no"])]
    groups = dict(tuple(rep.groupby("prmt_no")))
    o["op_sure_seq"] = [sure_seq(groups.get(p)) if isinstance(p, str) else None for p in o["prmt_no"]]
    m = o["op_info"] == "matched"
    o.loc[m, ["op_changes", "op_changes_sure"]] = o.loc[m, ["op_changes", "op_changes_sure"]].fillna(0)
    o.loc[~m, ["op_changes", "op_changes_sure", "op_tenure_bin", "op_tenures", "op_years", "op_sure_seq"]] = np.nan
    o["op_changes"] = o["op_changes"].astype("Int64")
    o["op_changes_sure"] = o["op_changes_sure"].astype("Int64")
    return o


def default_columns(n: int) -> pd.DataFrame:
    return pd.DataFrame({"op_info": ["none"] * n,
                         "op_changes": pd.array([pd.NA] * n, dtype="Int64"),
                         "op_changes_sure": pd.array([pd.NA] * n, dtype="Int64"),
                         "op_tenure_bin": pd.Series([None] * n, dtype=object),
                         "op_tenures": pd.Series([None] * n, dtype=object),
                         "op_years": pd.Series([None] * n, dtype=object),
                         "op_sure_seq": pd.Series([None] * n, dtype=object)})


def add_operator_columns(spots: pd.DataFrame, d: pd.DataFrame, raw: pd.DataFrame, raw_dir) -> tuple[pd.DataFrame, dict]:
    """spots(d와 같은 행 순서)에 op_* 4컬럼을 붙여 반환. 식약처 파일이 없으면 기본값.

    d는 정제 결과(관리번호 포함), raw는 load_raw 결과(우리 영업 중 인허가 전체: 1:1 판정용).
    중간 산출물(상호·prmt_no 포함)은 raw_dir/mfds_changes/op_link.parquet에만 저장한다.
    """
    raw_dir = Path(raw_dir)
    f = raw_dir / MFDS_FILE
    if not f.exists():
        return pd.concat([spots.reset_index(drop=True), default_columns(len(spots))], axis=1), {"mfds": False}
    m = pd.read_parquet(f)
    rep = replacements(m)
    linked = summarize(link(our_licences(raw), mfds_licences(m)), rep)
    (raw_dir / LINK_FILE).parent.mkdir(parents=True, exist_ok=True)
    linked.to_parquet(raw_dir / LINK_FILE, index=False)
    cols = d[["관리번호"]].reset_index(drop=True).merge(
        linked[["관리번호"] + OP_COLS], on="관리번호", how="left")
    cols["op_info"] = cols["op_info"].fillna("none")
    out = pd.concat([spots.reset_index(drop=True), cols[OP_COLS]], axis=1)
    out.loc[~out["is_open"], OP_COLS[1:]] = pd.NA
    out.loc[~out["is_open"], "op_info"] = "none"
    return out, {"mfds": True, "linked": linked, "rep": rep}
