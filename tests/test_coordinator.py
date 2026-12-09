"""Tests for the Energía XXI update coordinator."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energia_xxi.api import EnergiaXXIError
from custom_components.energia_xxi.coordinator import EnergiaXXICoordinator


def _coordinator(
    hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock
) -> EnergiaXXICoordinator:
    entry.add_to_hass(hass)
    return EnergiaXXICoordinator(hass, entry, client)


async def test_update_failure_log_has_no_exception_chain(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = MagicMock()
    error = EnergiaXXIError("Unable to communicate with Energía XXI")
    error.__cause__ = ValueError("https://example.invalid/?ticket=ST-SECRET")
    client.async_get_data = AsyncMock(side_effect=error)
    coordinator = _coordinator(hass, config_entry, client)

    with caplog.at_level(logging.DEBUG):
        await coordinator.async_refresh()

    assert coordinator.last_update_success is False
    assert "Unable to communicate with Energía XXI" in caplog.text
    assert "ST-SECRET" not in caplog.text
