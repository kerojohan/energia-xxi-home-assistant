"""Tests for the Energía XXI update coordinator."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import ClientResponseError
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energia_xxi.api import EnergiaXXIClient, EnergiaXXIError
from custom_components.energia_xxi.const import DOMAIN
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


class _OutageSession:
    """The login page loads, then the login POST fails with a 503."""

    def __init__(self) -> None:
        self.methods: list[str] = []

    def request(self, method: str, url: str, **kwargs: object) -> MagicMock:
        self.methods.append(method)
        response = MagicMock()
        response.__aenter__ = AsyncMock(return_value=response)
        response.__aexit__ = AsyncMock(return_value=None)
        if method == "GET":
            response.status = 200
            response.text = AsyncMock(return_value="<form>alias password</form>")
        else:
            response.status = 503
            response.raise_for_status.side_effect = ClientResponseError(
                MagicMock(), (), status=503
            )
        return response


async def test_portal_outage_during_login_does_not_start_reauth(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    session = _OutageSession()
    coordinator = _coordinator(
        hass, config_entry, EnergiaXXIClient(session, "user", "password")
    )

    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert session.methods == ["GET", "POST"]
    assert coordinator.last_update_success is False
    assert isinstance(coordinator.last_exception, UpdateFailed)
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
