"""Shared fixtures for the Energía XXI tests."""

from __future__ import annotations

import pytest
from homeassistant.components.recorder import Recorder


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    recorder_mock: Recorder, enable_custom_integrations: None
) -> None:
    """Load the integration from custom_components, with its recorder dependency.

    recorder_mock has to be requested before hass, which
    enable_custom_integrations pulls in.
    """
