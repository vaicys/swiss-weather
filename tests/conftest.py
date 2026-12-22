"""Shared pytest configuration for Swiss Meteo tests."""

from __future__ import annotations

import pytest


@pytest.fixture
def enable_swiss_meteo(enable_custom_integrations: None) -> None:
    """Enable loading custom_components/swiss_meteo in Home Assistant tests."""
