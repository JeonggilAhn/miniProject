"""Load offline artifacts from SITE_DATA_DIR (default data/processed) and verify SHA-256."""
from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import pandas as pd

from .types import ArtifactError

log = logging.getLogger("core.artifacts")

SCHEMA_VERSION = 1
DEFAULT_DIR = Path(__file__).resolve().parents[1] / "data" / "processed"  # 12/23: not cwd-relative

SPOTS_COLS = {"road_key", "jibun_key", "floors", "area", "industry", "open_date", "close_date", "is_open"}
COHORT_COLS = {"industry", "area_bin", "underground", "n", "rate_2y", "km_12", "km_24", "km_36",
               "timing", "at_risk_36", "xbar_z", "cell_grade"}
SALES_COLS = {"dong_code", "dong_name", "industry", "monthly_sales_per_store", "min_stores", "period"}
TRDAR_MAP_COLS = {"road_key", "trdar_cd", "trdar_name", "trdar_type"}
TRDAR_SALES_COLS = {"trdar_cd", "trdar_name", "industry", "monthly_sales_per_store", "min_stores", "period"}


@dataclass
class ModelBundle:
    pipeline: object
    meta: dict
    cuts: dict


@dataclass
class Artifacts:
    spots: pd.DataFrame
    cohort_table: pd.DataFrame
    baseline: dict
    model: ModelBundle | None = None
    sales: pd.DataFrame | None = None
    errors: tuple[str, ...] = field(default_factory=tuple)
    trdar_map: pd.DataFrame | None = None     # 12/23: road_key -> 상권 (optional)
    sales_trdar: pd.DataFrame | None = None   # 12/23: 상권 x 업종 매출 (optional)


def data_dir() -> Path:
    raw = os.environ.get("SITE_DATA_DIR") or DEFAULT_DIR
    return Path(raw).resolve()


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _verify(base: Path, manifest: dict, name: str) -> Path:
    path = base / name
    entry = manifest.get("files", {}).get(name)
    if not path.is_file() or not entry:
        raise ArtifactError(f"missing:{name}")
    if _sha256(path) != entry.get("sha256"):
        raise ArtifactError(f"sha_mismatch:{name}")
    return path


def _read_parquet(base: Path, manifest: dict, name: str, cols: set[str]) -> pd.DataFrame:
    df = pd.read_parquet(_verify(base, manifest, name))
    missing = cols - set(df.columns)
    if missing:
        raise ArtifactError(f"schema:{name}")
    return df


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _major_minor(v) -> tuple[str, str]:
    parts = str(v).split(".")
    return parts[0], parts[1] if len(parts) > 1 else ""


def _check_sklearn_version(meta: dict) -> None:
    """12/23 review: pickles from another sklearn major.minor may load wrongly. Logs only the two versions."""
    import sklearn

    built = meta.get("sklearn_version")
    if built is not None and _major_minor(built) != _major_minor(sklearn.__version__):
        log.warning("sklearn version mismatch: model=%s installed=%s", built, sklearn.__version__)
        raise ArtifactError("sklearn_version")


def _load_model(base: Path, manifest: dict) -> ModelBundle:
    import joblib

    files = manifest.get("files", {})
    for name in ("model_meta.json", "grade_cuts.json"):
        if name in files:
            _verify(base, manifest, name)
    meta = _read_json(base / "model_meta.json")
    model_path = base / "closure_model.joblib"
    if _sha256(model_path) != meta.get("sha256"):
        raise ArtifactError("sha_mismatch:model")
    entry = manifest.get("files", {}).get("closure_model.joblib")
    if entry and entry.get("sha256") != meta.get("sha256"):
        raise ArtifactError("sha_mismatch:model_manifest")
    _check_sklearn_version(meta)
    cuts = _read_json(base / "grade_cuts.json")
    if "low_max" not in cuts or "mid_max" not in cuts:
        raise ArtifactError("schema:grade_cuts")
    return ModelBundle(joblib.load(model_path), meta, cuts)


def load_artifacts(base: Path | None = None) -> Artifacts:
    base = Path(base) if base else data_dir()
    try:
        manifest = _read_json(base / "manifest.json")
    except (OSError, ValueError):
        raise ArtifactError("manifest") from None
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise ArtifactError("schema_version")
    try:
        spots = _read_parquet(base, manifest, "spots.parquet", SPOTS_COLS)
        cohort = _read_parquet(base, manifest, "cohort_table.parquet", COHORT_COLS)
        baseline = _read_json(_verify(base, manifest, "baseline.json"))
        if "overall_rate_2y" not in baseline or "closed_mean_months" not in baseline:
            raise ArtifactError("schema:baseline")
    except ArtifactError:
        raise
    except Exception:
        raise ArtifactError("load_failed") from None

    errors = []
    model = None
    try:
        model = _load_model(base, manifest)
    except Exception as exc:
        log.warning("model load failed: %s", type(exc).__name__)
        errors.append("model_load_failed")
    sales = None
    try:
        sales = _read_parquet(base, manifest, "sales_dong.parquet", SALES_COLS)
    except Exception as exc:
        log.warning("sales load failed: %s", type(exc).__name__)
        errors.append("sales_load_failed")
    trdar_map = sales_trdar = None
    try:  # 12/23 review: missing/broken/unverified 상권 files fall back to dong values, but not silently
        trdar_map = _read_parquet(base, manifest, "trdar_map.parquet", TRDAR_MAP_COLS)
        sales_trdar = _read_parquet(base, manifest, "sales_trdar.parquet", TRDAR_SALES_COLS)
    except Exception as exc:
        log.warning("trdar load failed: %s", type(exc).__name__)
        trdar_map = sales_trdar = None
        errors.append("trdar_unavailable")
    return Artifacts(spots, cohort, baseline, model, sales, tuple(errors), trdar_map, sales_trdar)


@lru_cache(maxsize=4)
def _cached(path: str) -> Artifacts:
    return load_artifacts(Path(path))


def get_artifacts() -> Artifacts:
    """Cached per resolved SITE_DATA_DIR."""
    return _cached(str(data_dir()))
