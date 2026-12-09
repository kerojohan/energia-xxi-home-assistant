"""Diagnostics support for Energía XXI."""

from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from . import EnergiaXXIConfigEntry
from .const import CONF_CONTRACT

# Keys are matched exactly, at any depth. Besides the entry data, this covers
# the contract attributes the portal returns, in case they are ever added.
TO_REDACT = {
    CONF_USERNAME,
    CONF_PASSWORD,
    CONF_CONTRACT,
    # Entry title (may be the supply address on older entries) and unique ID
    # (the contract number).
    "title",
    "unique_id",
    "address",
    "data-address",
    "addressstreet",
    "addressnumber",
    "codpostal",
    "cups",
    "holder",
    "compholder",
    "contract_number",
    "contractnumber",
    "cookie",
    "cookies",
    "token",
    "access_token",
    "refresh_token",
    "ticket",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EnergiaXXIConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry, with personal data redacted."""
    coordinator = getattr(entry, "runtime_data", None)
    coordinator_info: dict[str, Any] | None = None
    data_info: dict[str, Any] | None = None
    if coordinator is not None:
        exception = coordinator.last_exception
        coordinator_info = {
            "last_update_success": coordinator.last_update_success,
            "last_exception": type(exception).__name__ if exception else None,
        }
        if (data := coordinator.data) is not None:
            # Counts and dates only: daily values reveal occupancy patterns.
            consumptions, bills = data.consumptions, data.bills
            data_info = {
                "consumption_days": len(consumptions),
                "first_consumption_date": _iso(consumptions[0].date)
                if consumptions
                else None,
                "last_consumption_date": _iso(consumptions[-1].date)
                if consumptions
                else None,
                "bill_count": len(bills),
                "first_bill_date": _iso(bills[0].date) if bills else None,
                "last_bill_date": _iso(bills[-1].date) if bills else None,
            }
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "coordinator": coordinator_info,
        "data": data_info,
    }


def _iso(value: date) -> str:
    return value.isoformat()
