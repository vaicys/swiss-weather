"""Test configuration for Swiss Meteo unit tests."""

from __future__ import annotations

from pathlib import Path
import sys
import types

# Allow importing const.py and api.py without requiring a full Home Assistant install
REPO_ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = REPO_ROOT / "custom_components" / "swiss_meteo"


def _register_lightweight_package() -> None:
    if "custom_components" not in sys.modules:
        cc_pkg = types.ModuleType("custom_components")
        cc_pkg.__path__ = [str(REPO_ROOT / "custom_components")]
        sys.modules["custom_components"] = cc_pkg

    if "custom_components.swiss_meteo" not in sys.modules:
        sm_pkg = types.ModuleType("custom_components.swiss_meteo")
        sm_pkg.__path__ = [str(PKG_DIR)]
        sys.modules["custom_components.swiss_meteo"] = sm_pkg


_register_lightweight_package()
