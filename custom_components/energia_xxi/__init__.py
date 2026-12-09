from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import EnergiaXXIClient
from .const import PLATFORMS
from .coordinator import EnergiaXXICoordinator

type EnergiaXXIConfigEntry = ConfigEntry[EnergiaXXICoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: EnergiaXXIConfigEntry) -> bool:
    session = async_create_clientsession(hass, cookies={})
    client = EnergiaXXIClient(
        session, entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD]
    )
    coordinator = EnergiaXXICoordinator(hass, entry, client)
    entry.runtime_data = coordinator
    # Raises ConfigEntryNotReady (or starts reauth) before any entity exists.
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EnergiaXXIConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
