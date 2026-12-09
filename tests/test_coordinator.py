"""Tests for the Energía XXI update coordinator."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest
from aiohttp import ClientResponseError
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    get_metadata,
    statistics_during_period,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.energia_xxi.api import (
    Consumption,
    EnergiaXXIClient,
    EnergiaXXIData,
    EnergiaXXIError,
)
from custom_components.energia_xxi.const import DOMAIN
from custom_components.energia_xxi.coordinator import EnergiaXXICoordinator

from .conftest import CONTRACT, sample_data

ENERGY_ID = f"{DOMAIN}:{CONTRACT}_daily_energy"
_MADRID = ZoneInfo("Europe/Madrid")
BILL_ID = f"{DOMAIN}:{CONTRACT}_bill_amount"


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


def _chunks(body: bytes):
    """Stand-in for aiohttp's StreamReader.iter_chunked."""

    async def iter_chunked(size: int):
        yield body

    return iter_chunked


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
            response.content_length = None
            response.charset = "utf-8"
            response.content.iter_chunked = _chunks(b"<form>alias password</form>")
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


async def test_statistics_metadata_is_explicit(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # HA 2026.10 warns and HA >= 2026.11 raises when mean_type or unit_class is
    # missing from external statistics metadata.
    client = MagicMock()
    client.async_get_data = AsyncMock(return_value=sample_data())
    coordinator = _coordinator(hass, config_entry, client)

    await coordinator.async_refresh()
    await async_wait_recording_done(hass)

    assert coordinator.last_update_success is True
    assert "doesn't specify mean_type" not in caplog.text
    assert "doesn't specify unit_class" not in caplog.text
    metadata = await hass.async_add_executor_job(
        lambda: get_metadata(hass, statistic_ids={ENERGY_ID, BILL_ID})
    )
    energy = metadata[ENERGY_ID][1]
    assert energy["mean_type"] is StatisticMeanType.NONE
    assert energy["has_sum"] is True
    assert energy["unit_class"] == "energy"
    assert energy["unit_of_measurement"] == "kWh"
    bill = metadata[BILL_ID][1]
    assert bill["mean_type"] is StatisticMeanType.ARITHMETIC
    assert bill["has_sum"] is False
    assert bill["unit_class"] is None
    assert bill["unit_of_measurement"] == "EUR"


def _data(*daily: tuple[int, float]) -> EnergiaXXIData:
    """Consumption for days of July 2026, plus the sample bills."""
    return EnergiaXXIData(
        consumptions=[Consumption(date(2026, 7, day), kwh) for day, kwh in daily],
        bills=sample_data().bills,
    )


async def _energy_rows(hass: HomeAssistant) -> list[tuple[str, float, float]]:
    """Stored energy rows as (local date, state, sum)."""
    await async_wait_recording_done(hass)
    stats: dict[str, list[dict[str, Any]]] = await hass.async_add_executor_job(
        statistics_during_period,
        hass,
        datetime(2026, 1, 1, tzinfo=UTC),
        None,
        {ENERGY_ID},
        "hour",
        None,
        {"state", "sum"},
    )
    return [
        (
            datetime.fromtimestamp(row["start"], _MADRID).date().isoformat(),
            row["state"],
            row["sum"],
        )
        for row in stats.get(ENERGY_ID, [])
    ]


async def test_invalid_energy_values_do_not_poison_the_sum(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    client = MagicMock()
    client.async_get_data = AsyncMock(
        return_value=_data(
            (20, 7.5), (21, float("nan")), (22, 8.25), (23, -1.0), (24, 1e9), (25, 2.0)
        )
    )
    coordinator = _coordinator(hass, config_entry, client)

    await coordinator.async_refresh()

    assert await _energy_rows(hass) == [
        ("2026-07-20", 7.5, 7.5),
        ("2026-07-22", 8.25, 15.75),
        ("2026-07-25", 2.0, 17.75),
    ]


def _assert_continuous(rows: list[tuple[str, float, float]]) -> None:
    """Each stored sum must be the previous sum plus that day's value."""
    previous = 0.0
    for day, state, total in rows:
        assert total == pytest.approx(previous + state), day
        previous = total


async def _import(
    hass: HomeAssistant,
    coordinator: EnergiaXXICoordinator,
    client: MagicMock,
    data: EnergiaXXIData,
) -> None:
    client.async_get_data.return_value = data
    await coordinator.async_refresh()
    assert coordinator.last_update_success is True
    await async_wait_recording_done(hass)


@pytest.fixture
def portal_client() -> MagicMock:
    client = MagicMock()
    client.async_get_data = AsyncMock()
    return client


async def test_sliding_window_keeps_the_sum_continuous(
    hass: HomeAssistant, config_entry: MockConfigEntry, portal_client: MagicMock
) -> None:
    coordinator = _coordinator(hass, config_entry, portal_client)

    await _import(hass, coordinator, portal_client, _data((20, 1), (21, 2), (22, 3)))
    # The portal's window moves forward: day 20 is no longer returned.
    await _import(hass, coordinator, portal_client, _data((21, 2), (22, 3), (23, 4)))

    rows = await _energy_rows(hass)
    assert rows == [
        ("2026-07-20", 1.0, 1.0),
        ("2026-07-21", 2.0, 3.0),
        ("2026-07-22", 3.0, 6.0),
        ("2026-07-23", 4.0, 10.0),
    ]
    _assert_continuous(rows)


async def test_reimporting_the_same_window_is_idempotent(
    hass: HomeAssistant, config_entry: MockConfigEntry, portal_client: MagicMock
) -> None:
    coordinator = _coordinator(hass, config_entry, portal_client)
    window = _data((20, 1.5), (21, 2.25), (22, 3))

    await _import(hass, coordinator, portal_client, window)
    first = await _energy_rows(hass)
    await _import(hass, coordinator, portal_client, window)

    assert await _energy_rows(hass) == first
    assert first[-1] == ("2026-07-22", 3.0, 6.75)


async def test_gap_continues_from_the_last_stored_sum(
    hass: HomeAssistant, config_entry: MockConfigEntry, portal_client: MagicMock
) -> None:
    coordinator = _coordinator(hass, config_entry, portal_client)

    await _import(hass, coordinator, portal_client, _data((1, 1), (2, 2)))
    # Home Assistant was offline: the new window doesn't overlap.
    await _import(hass, coordinator, portal_client, _data((20, 5), (21, 6)))

    rows = await _energy_rows(hass)
    assert rows[-2:] == [("2026-07-20", 5.0, 8.0), ("2026-07-21", 6.0, 14.0)]
    _assert_continuous(rows)


async def test_older_history_recomputes_the_whole_window(
    hass: HomeAssistant, config_entry: MockConfigEntry, portal_client: MagicMock
) -> None:
    coordinator = _coordinator(hass, config_entry, portal_client)

    await _import(hass, coordinator, portal_client, _data((22, 3), (23, 4)))
    # The portal now returns history older than anything stored.
    await _import(
        hass, coordinator, portal_client, _data((20, 1), (21, 2), (22, 3), (23, 4))
    )

    rows = await _energy_rows(hass)
    assert rows[-1] == ("2026-07-23", 4.0, 10.0)
    _assert_continuous(rows)
