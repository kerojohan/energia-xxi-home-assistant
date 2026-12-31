from __future__ import annotations

import logging
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import EnergiaXXIAuthError, EnergiaXXIClient, EnergiaXXIData, EnergiaXXIError
from .const import CONF_CONTRACT, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)
_TIME_ZONE = ZoneInfo("Europe/Madrid")


class EnergiaXXICoordinator(DataUpdateCoordinator[EnergiaXXIData]):
    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: EnergiaXXIClient,
    ) -> None:
        super().__init__(
            hass,
            logger=_LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self.entry = entry
        self.client = client

    async def async_force_reconnect(self) -> None:
        self.client.reset_authentication()
        await self.async_request_refresh()

    async def _async_update_data(self) -> EnergiaXXIData:
        try:
            data = await self.client.async_get_data(self.entry.data[CONF_CONTRACT])
        except EnergiaXXIAuthError as err:
            raise ConfigEntryAuthFailed from err
        except EnergiaXXIError as err:
            _LOGGER.debug("Unable to update Energía XXI data", exc_info=err)
            raise UpdateFailed(str(err)) from err
        self._import_statistics(data)
        return data

    def _import_statistics(self, data: EnergiaXXIData) -> None:
        energy_id = f"{DOMAIN}:{self.entry.unique_id}_daily_energy"
        energy_metadata = StatisticMetaData(
            has_mean=False,
            has_sum=True,
            mean_type=StatisticMeanType.NONE,
            name=f"{self.entry.title} daily energy",
            source=DOMAIN,
            statistic_id=energy_id,
            unit_class="energy",
            unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        )
        energy_sum = 0.0
        energy_statistics = []
        for item in data.consumptions:
            energy_sum += item.energy_kwh
            energy_statistics.append(
                StatisticData(
                    start=datetime.combine(item.date, time.min, _TIME_ZONE),
                    state=item.energy_kwh,
                    sum=round(energy_sum, 3),
                )
            )
        async_add_external_statistics(self.hass, energy_metadata, energy_statistics)

        cost_id = f"{DOMAIN}:{self.entry.unique_id}_bill_amount"
        cost_metadata = StatisticMetaData(
            has_mean=True,
            has_sum=False,
            mean_type=StatisticMeanType.ARITHMETIC,
            name=f"{self.entry.title} bill amount",
            source=DOMAIN,
            statistic_id=cost_id,
            unit_class=None,
            unit_of_measurement="EUR",
        )
        cost_statistics = [
            StatisticData(
                start=datetime.combine(item.date, time.min, _TIME_ZONE),
                mean=item.amount_eur,
                state=item.amount_eur,
            )
            for item in data.bills
        ]
        async_add_external_statistics(self.hass, cost_metadata, cost_statistics)
