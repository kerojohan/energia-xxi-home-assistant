from __future__ import annotations

import logging
import math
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
from homeassistant.exceptions import ConfigEntryAuthFailed, ServiceValidationError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    EnergiaXXIAuthError,
    EnergiaXXIClient,
    EnergiaXXIData,
    EnergiaXXIError,
    is_valid_daily_energy,
)
from .const import CONF_CONTRACT, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)
_TIME_ZONE = ZoneInfo("Europe/Madrid")

# Each refresh can log in to the portal; repeated logins risk a CAPTCHA or an
# account lockout.
MANUAL_REFRESH_COOLDOWN = timedelta(minutes=5)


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
        self._last_manual_refresh: datetime | None = None

    async def async_manual_refresh(self) -> None:
        """Refresh on user request, at most once per cooldown period.

        The portal session is reused: the client logs in again by itself if
        the portal reports it expired. A new login is forced only when the
        previous update failed, since the session may then be broken.
        """
        now = dt_util.utcnow()
        if self._last_manual_refresh is not None:
            elapsed = now - self._last_manual_refresh
            # A negative elapsed time means the clock went back: don't block.
            if timedelta(0) <= elapsed < MANUAL_REFRESH_COOLDOWN:
                remaining = MANUAL_REFRESH_COOLDOWN - elapsed
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="refresh_cooldown",
                    translation_placeholders={
                        "minutes": str(math.ceil(remaining.total_seconds() / 60))
                    },
                )
        self._last_manual_refresh = now
        if not self.last_update_success:
            self.client.reset_authentication()
        await self.async_request_refresh()

    async def _async_update_data(self) -> EnergiaXXIData:
        try:
            data = await self.client.async_get_data(self.entry.data[CONF_CONTRACT])
        except EnergiaXXIAuthError as err:
            raise ConfigEntryAuthFailed from err
        except EnergiaXXIError as err:
            # No exc_info: the message is enough and the chain could carry
            # portal details.
            _LOGGER.debug("Unable to update Energía XXI data: %s", err)
            raise UpdateFailed(str(err)) from None
        self._import_statistics(data)
        return data

    def _import_statistics(self, data: EnergiaXXIData) -> None:
        energy_id = f"{DOMAIN}:{self.entry.unique_id}_daily_energy"
        energy_metadata = StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            name=f"{self.entry.title} daily energy",
            source=DOMAIN,
            statistic_id=energy_id,
            unit_class="energy",
            unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        )
        energy_sum = 0.0
        energy_statistics = []
        for item in data.consumptions:
            # The parser already validates; a bad value must never reach the
            # cumulative sum, which would poison every later row.
            if not is_valid_daily_energy(item.energy_kwh):
                _LOGGER.debug("Not importing invalid consumption for %s", item.date)
                continue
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
            mean_type=StatisticMeanType.ARITHMETIC,
            has_sum=False,
            name=f"{self.entry.title} bill amount",
            source=DOMAIN,
            statistic_id=cost_id,
            # EUR has no unit converter; this is what HA derived implicitly.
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
