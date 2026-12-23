"""Online pipeline. Reads only data/processed artifacts; never imports analysis/."""
import logging

logging.getLogger("core").setLevel(logging.WARNING)
for _name in ("requests", "urllib3"):
    logging.getLogger(_name).setLevel(logging.WARNING)

# Note: this shadows the core.geocode module attribute with the function; tests reach the module via
# importlib.import_module("core.geocode"). Kept on purpose (12/23 CTO review).
from .geocode import geocode, geocode_point  # noqa: E402
from .keyfile import load_runtime_keys, map_js_key  # noqa: E402
from .pipeline import apply_tier, render_report, run  # noqa: E402
from .types import ArtifactError, GeocodeError, InputError  # noqa: E402
from .validate import validate_input  # noqa: E402

__all__ = ["validate_input", "geocode", "geocode_point", "run", "apply_tier", "render_report", "load_runtime_keys", "map_js_key",
           "InputError", "GeocodeError", "ArtifactError"]
