"""Tests for the Energía XXI diagnostics."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.energia_xxi.api import EnergiaXXIError

from .conftest import ADDRESS, CONTRACT, PASSWORD, USERNAME

REDACTED = "**REDACTED**"


async def test_diagnostics_redact_personal_data(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    mock_client: MagicMock,
) -> None:
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    diagnostics = await get_diagnostics_for_config_entry(
        hass, hass_client, config_entry
    )

    dumped = json.dumps(diagnostics)
    for secret in (USERNAME, PASSWORD, CONTRACT, ADDRESS, "Calle"):
        assert secret not in dumped
    assert diagnostics["entry"]["data"] == {
        "username": REDACTED,
        "password": REDACTED,
        "contract": REDACTED,
    }
    assert diagnostics["entry"]["title"] == REDACTED
    assert diagnostics["entry"]["unique_id"] == REDACTED
    assert diagnostics["coordinator"]["last_update_success"] is True
    assert diagnostics["data"] == {
        "consumption_days": 2,
        "first_consumption_date": "2026-07-24",
        "last_consumption_date": "2026-07-25",
        "bill_count": 1,
        "first_bill_date": "2026-07-01",
        "last_bill_date": "2026-07-01",
    }


async def test_diagnostics_while_portal_is_unreachable(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    mock_client: MagicMock,
) -> None:
    mock_client.async_get_data.side_effect = EnergiaXXIError("Portal down")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_RETRY

    diagnostics = await get_diagnostics_for_config_entry(
        hass, hass_client, config_entry
    )

    dumped = json.dumps(diagnostics)
    for secret in (USERNAME, PASSWORD, CONTRACT, ADDRESS):
        assert secret not in dumped
    assert diagnostics["coordinator"] == {
        "last_update_success": False,
        "last_exception": "UpdateFailed",
    }
    assert diagnostics["data"] is None
