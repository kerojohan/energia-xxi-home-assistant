from __future__ import annotations

from datetime import date
from typing import Any, cast

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import CURRENCY_EURO, UnitOfEnergy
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
    async_add_entities(
        [
            EnergiaXXILatestDailyEnergySensor(entry),
            EnergiaXXILatestBillSensor(entry),
        ]
    )


class EnergiaXXIEntity(CoordinatorEntity[EnergiaXXICoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, entry: EnergiaXXIConfigEntry, suffix: str) -> None:
        super().__init__(entry.runtime_data)
        self._attr_unique_id = f"{entry.unique_id}_{suffix}"
        self._attr_device_info = DeviceInfo(
            # The config flow always sets the unique ID (contract number).
            identifiers={(DOMAIN, cast(str, entry.unique_id))},
            manufacturer="Energía XXI",
            name=entry.title,
        )


class EnergiaXXILatestDailyEnergySensor(EnergiaXXIEntity):
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_icon = "mdi:calendar-check"
    _attr_translation_key = "latest_daily_energy"

    def __init__(self, entry: EnergiaXXIConfigEntry) -> None:
        super().__init__(entry, "latest_daily_energy")

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        return data.consumptions[-1].energy_kwh if data and data.consumptions else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        if not data or not data.consumptions:
            return None
        consumption_date: date = data.consumptions[-1].date
        return {
            "consumption_date": consumption_date.isoformat(),
            "historical_days": len(data.consumptions),
            "statistics_id": (
                f"{DOMAIN}:{self.coordinator.entry.unique_id}_daily_energy"
            ),
        }


class EnergiaXXILatestBillSensor(EnergiaXXIEntity):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = CURRENCY_EURO
    _attr_icon = "mdi:receipt-text"
    _attr_translation_key = "latest_bill"

    def __init__(self, entry: EnergiaXXIConfigEntry) -> None:
        super().__init__(entry, "latest_bill")

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        return data.bills[-1].amount_eur if data and data.bills else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        if not data or not data.bills:
            return None
        bill = data.bills[-1]
        return {
            "bill_date": bill.date.isoformat(),
            "historical_bills": len(data.bills),
            "statistics_id": f"{DOMAIN}:{self.coordinator.entry.unique_id}_bill_amount",
        }
