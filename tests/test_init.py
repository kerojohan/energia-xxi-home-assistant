"""Tests for setting up the Energía XXI integration."""

from unittest.mock import MagicMock

from homeassistant.components.recorder.statistics import get_metadata
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.energia_xxi.api import (
    EnergiaXXIAuthError,
    EnergiaXXIError,
    masked_contract_label,
)
from custom_components.energia_xxi.const import CONF_CONTRACT, DOMAIN

from .conftest import CONTRACT, PASSWORD, USERNAME


async def test_integration_is_discoverable(hass: HomeAssistant) -> None:
    integration = await async_get_integration(hass, DOMAIN)

    assert integration.domain == DOMAIN
    assert integration.config_flow is True


async def test_setup_and_unload(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    assert config_entry.runtime_data.config_entry is config_entry
    assert (
        len(
            er.async_entries_for_config_entry(er.async_get(hass), config_entry.entry_id)
        )
        == 3
    )

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_first_refresh_failure_retries_without_creating_entities(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    mock_client.async_get_data.side_effect = EnergiaXXIError("Portal down")
    config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert not er.async_entries_for_config_entry(
        er.async_get(hass), config_entry.entry_id
    )


async def test_first_refresh_auth_failure_starts_reauth(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    mock_client.async_get_data.side_effect = EnergiaXXIAuthError("Rejected")
    config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_new_entry_entity_ids_do_not_contain_the_address(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=CONTRACT,
        title=masked_contract_label(CONTRACT),
        data={
            CONF_USERNAME: USERNAME,
            CONF_PASSWORD: PASSWORD,
            CONF_CONTRACT: CONTRACT,
        },
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    entity_ids = sorted(
        item.entity_id
        for item in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
    )
    assert entity_ids == [
        "button.contrato_4321_reconnect_and_refresh",
        "sensor.contrato_4321_latest_bill",
        "sensor.contrato_4321_latest_daily_energy",
    ]


async def test_renaming_an_old_entry_renames_device_and_statistics(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    # Older entries are titled with the address; the README tells users to
    # rename them.
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    hass.config_entries.async_update_entry(config_entry, title="Contrato 4321")
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    (device,) = dr.async_entries_for_config_entry(
        dr.async_get(hass), config_entry.entry_id
    )
    assert device.identifiers == {(DOMAIN, CONTRACT)}
    assert device.name == "Contrato 4321"
    metadata = await hass.async_add_executor_job(
        lambda: get_metadata(hass, statistic_ids={f"{DOMAIN}:{CONTRACT}_daily_energy"})
    )
    assert metadata[f"{DOMAIN}:{CONTRACT}_daily_energy"][1]["name"] == (
        "Contrato 4321 daily energy"
    )
