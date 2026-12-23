import importlib.util
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def dummy_dir(tmp_path_factory):
    spec = importlib.util.spec_from_file_location("make_dummy", ROOT / "scripts" / "make_dummy_artifacts.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = tmp_path_factory.mktemp("dummy")
    mod.OUT = out
    mod.main()
    return out


@pytest.fixture
def art_env(dummy_dir, monkeypatch):
    from core import artifacts
    monkeypatch.setenv("SITE_DATA_DIR", str(dummy_dir))
    artifacts._cached.cache_clear()
    yield dummy_dir
    artifacts._cached.cache_clear()


def spots_df(rows):
    """rows: (floors, area, industry, open, close) -> synthetic spots on one building."""
    return pd.DataFrame([{
        "road_key": "노원구|상계로|12-0", "jibun_key": "노원구|상계동|100-1", "floors": fl, "area": ar,
        "industry": ind, "open_date": op, "close_date": cl, "is_open": cl is None}
        for fl, ar, ind, op, cl in rows])


D = date
