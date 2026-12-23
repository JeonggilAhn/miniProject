import hashlib
import json

import pandas as pd
import pytest

from analysis import trdar as T
from analysis.build import CORE_ARTIFACTS, write_manifest


def _make(out, names):
    for n in names:
        p = out / n
        if n.endswith(".parquet"):
            pd.DataFrame({"a": [1, 2, 3]}).to_parquet(p, index=False)
        else:
            p.write_bytes(n.encode())


def _check(out, expected):
    mf = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert set(mf["files"]) == set(expected)
    for n, e in mf["files"].items():
        assert e["sha256"] == hashlib.sha256((out / n).read_bytes()).hexdigest()
    return mf


def test_build_keeps_and_rehashes_trdar(tmp_path):
    _make(tmp_path, CORE_ARTIFACTS + ["trdar_map.parquet", "sales_trdar.parquet"])
    write_manifest(tmp_path, built_at="t1")
    _make(tmp_path, ["trdar_map.parquet"])  # 내용 바뀜
    pd.DataFrame({"a": [9]}).to_parquet(tmp_path / "trdar_map.parquet", index=False)
    write_manifest(tmp_path, built_at="t2")  # build.py 재실행 모사
    mf = _check(tmp_path, CORE_ARTIFACTS + ["trdar_map.parquet", "sales_trdar.parquet"])
    assert mf["files"]["trdar_map.parquet"]["rows"] == 1 and mf["built_at"] == "t2"


def test_trdar_update_keeps_core_entries(tmp_path):
    _make(tmp_path, CORE_ARTIFACTS)
    write_manifest(tmp_path, built_at="t1")
    _make(tmp_path, ["trdar_map.parquet", "sales_trdar.parquet"])
    write_manifest(tmp_path, require_core=False)  # trdar build 모사
    mf = _check(tmp_path, CORE_ARTIFACTS + ["trdar_map.parquet", "sales_trdar.parquet"])
    assert mf["built_at"] == "t1"


def test_trdar_update_without_manifest(tmp_path):
    _make(tmp_path, ["trdar_map.parquet"])
    write_manifest(tmp_path, require_core=False)
    _check(tmp_path, ["trdar_map.parquet"])


def test_core_missing_fails_in_build(tmp_path):
    with pytest.raises(FileNotFoundError):
        write_manifest(tmp_path, built_at="t")


def test_centroid_share_gate():
    assert T.check_centroid_share(96, 100) == pytest.approx(0.96)
    with pytest.raises(SystemExit) as e:
        T.check_centroid_share(94, 100)
    assert "94.0%" in str(e.value)
    with pytest.raises(SystemExit):
        T.check_centroid_share(0, 0)
