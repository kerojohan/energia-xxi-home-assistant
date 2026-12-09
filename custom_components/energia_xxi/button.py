from __future__ import annotations

from typing import cast

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EnergiaXXIConfigEntry
from .const import DOMAIN
from .coordinator import EnergiaXXICoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergiaXXIConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([EnergiaXXIRefreshButton(entry)])


class EnergiaXXIRefreshButton(CoordinatorEntity[EnergiaXXICoordinator], ButtonEntity):
    _attr_available = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True
    _attr_icon = "mdi:cloud-sync"
    _attr_translation_key = "refresh_data"

    def __init__(self, entry: EnergiaXXIConfigEntry) -> None:
        super().__init__(entry.runtime_data)
        self._attr_unique_id = f"{entry.unique_id}_refresh_data"
        self._attr_device_info = DeviceInfo(
            # The config flow always sets the unique ID (contract number).
            identifiers={(DOMAIN, cast(str, entry.unique_id))},
            manufacturer="Energía XXI",
            name=entry.title,
        )

    @property
    def available(self) -> bool:
        return True

    async def async_press(self) -> None:
        await self.coordinator.async_manual_refresh()
