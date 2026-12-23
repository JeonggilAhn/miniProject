"""인허가 CSV(cp949) 로드와 대상 업종 매핑."""
from pathlib import Path

import pandas as pd

FILES = ["식품_일반음식점_서울특별시.csv", "식품_휴게음식점_서울특별시.csv"]
COLS = ["관리번호", "인허가일자", "폐업일자", "영업상태명", "업태구분명", "지번주소", "도로명주소",
        "소재지면적", "좌표정보(X)", "좌표정보(Y)", "사업장명"]

# 업태구분명 -> 서비스 업종 (7종)
SECTOR = {"한식": "한식", "분식": "분식", "경양식": "경양식", "일식": "일식", "중국식": "중국식",
          "호프/통닭": "호프치킨", "통닭(치킨)": "호프치킨", "커피숍": "카페", "까페": "카페"}


def load_raw(raw_dir) -> pd.DataFrame:
    """두 CSV를 합쳐 원본 컬럼 그대로 반환. 날짜는 open/close, 폐업 여부는 closed 로 파싱."""
    raw_dir = Path(raw_dir)
    parts = []
    for f, src in zip(FILES, ["일반", "휴게"]):
        p = pd.read_csv(raw_dir / f, encoding="cp949", usecols=COLS, low_memory=False)
        p["src"] = src  # 원본 파일 구분 (식약처 업종 일반/휴게와 연결용)
        parts.append(p)
    df = pd.concat(parts, ignore_index=True)
    df["open"] = pd.to_datetime(df["인허가일자"], errors="coerce")
    df["close"] = pd.to_datetime(df["폐업일자"], errors="coerce")
    df["closed"] = df["영업상태명"].eq("폐업")
    return df
