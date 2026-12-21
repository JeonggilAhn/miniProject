"""사전 검증 재현용: 좌표(EPSG:5174) -> 행정동 코드(8자리). 서비스는 쓰지 않는다."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

OLD = {"11740525": "11740520", "11740526": "11740520", "11680675": "11680740",
       "11230515": "11230536", "11230533": "11230536"}


def assign_dong(d: pd.DataFrame, geojson_path, epsg: str = "EPSG:5174") -> pd.Series:
    from pyproj import Transformer
    from shapely import STRtree, points
    from shapely.geometry import shape
    gj = json.load(open(Path(geojson_path), encoding="utf-8"))
    feats = [f for f in gj["features"] if str(f["properties"]["adm_cd2"]).startswith("11")]
    polys = [shape(f["geometry"]) for f in feats]
    codes = np.array([str(f["properties"]["adm_cd2"])[:8] for f in feats])
    tree = STRtree(polys)
    xy = d[["좌표정보(X)", "좌표정보(Y)"]].apply(pd.to_numeric, errors="coerce")
    has = xy.notna().all(axis=1).values
    lon, lat = Transformer.from_crs(epsg, "EPSG:4326", always_xy=True).transform(
        xy["좌표정보(X)"].values[has], xy["좌표정보(Y)"].values[has])
    pt, poly = tree.query(points(lon, lat), predicate="within")
    res = np.full(has.sum(), -1)
    res[pt] = poly
    out = np.full(len(d), None, dtype=object)
    out[np.where(has)[0][res >= 0]] = codes[res[res >= 0]]
    return pd.Series(out, index=d.index).map(lambda c: OLD.get(c, c) if c else None)
