"""Tests for the Energía XXI refresh button."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN
from homeassistant.components.button import SERVICE_PRESS
from homeassistant.const import ATTR_ENTITY_ID, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.energia_xxi.api import EnergiaXXIError
from custom_components.energia_xxi.const import DOMAIN

from .conftest import CONTRACT, sample_data


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entity_id = er.async_get(hass).async_get_entity_id(
        BUTTON_DOMAIN, DOMAIN, f"{CONTRACT}_refresh_data"
    )
    assert entity_id is not None
    return entity_id


async def _press(hass: HomeAssistant, entity_id: str) -> None:
    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    await hass.async_block_till_done()


async def test_press_refreshes_without_forcing_a_new_login(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    entity_id = await _setup(hass, config_entry)
    assert mock_client.async_get_data.call_count == 1

    await _press(hass, entity_id)

    assert mock_client.async_get_data.call_count == 2
    mock_client.reset_authentication.assert_not_called()


async def test_press_within_cooldown_is_rejected(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_client: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    entity_id = await _setup(hass, config_entry)
    await _press(hass, entity_id)

    freezer.tick(timedelta(minutes=4))
    with pytest.raises(HomeAssistantError) as excinfo:
        await _press(hass, entity_id)

    assert excinfo.value.translation_key == "refresh_cooldown"
    assert excinfo.value.translation_placeholders == {"minutes": "1"}
    assert str(excinfo.value) == (
        "Energía XXI was refreshed less than 5 minutes ago. Try again in 1 min"
    )
    assert mock_client.async_get_data.call_count == 2

    freezer.tick(timedelta(minutes=1, seconds=1))
    # Also let the coordinator's 10 s request debouncer timer run.
    async_fire_time_changed(hass)
    await _press(hass, entity_id)

    assert mock_client.async_get_data.call_count == 3


async def test_press_after_failed_update_forces_a_new_login(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    entity_id = await _setup(hass, config_entry)
    coordinator = config_entry.runtime_data
    mock_client.async_get_data.side_effect = EnergiaXXIError("Portal down")
    await coordinator.async_refresh()
    assert coordinator.last_update_success is False

    mock_client.async_get_data.side_effect = None
    mock_client.async_get_data.return_value = sample_data()
    await _press(hass, entity_id)

    mock_client.reset_authentication.assert_called_once()
    assert coordinator.last_update_success is True


async def test_button_is_a_diagnostic_entity(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    entity_id = await _setup(hass, config_entry)

    entry = er.async_get(hass).async_get(entity_id)
    assert entry is not None
    assert entry.entity_category is EntityCategory.DIAGNOSTIC


async def test_existing_button_moves_to_diagnostic(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    config_entry.add_to_hass(hass)
    registry = er.async_get(hass)
    existing = registry.async_get_or_create(
        BUTTON_DOMAIN,
        DOMAIN,
        f"{CONTRACT}_refresh_data",
        config_entry=config_entry,
        suggested_object_id="mi_casa_reconnect_and_refresh",
    )
    assert existing.entity_category is None

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    updated = registry.async_get(existing.entity_id)
    assert updated is not None
    assert updated.entity_id == "button.mi_casa_reconnect_and_refresh"
    assert updated.entity_category is EntityCategory.DIAGNOSTIC
