"""Shared fixtures for the Energía XXI tests."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.components.recorder import Recorder
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energia_xxi.api import Bill, Consumption, EnergiaXXIData
from custom_components.energia_xxi.const import CONF_CONTRACT, DOMAIN

USERNAME = "persona@example.com"
PASSWORD = "s3cr3t-pa55"
CONTRACT = "987654321"
ADDRESS = "Calle Falsa 123, 28001 Madrid"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    recorder_mock: Recorder, enable_custom_integrations: None
) -> None:
    """Load the integration from custom_components, with its recorder dependency.

    recorder_mock has to be requested before hass, which
    enable_custom_integrations pulls in.
    """


def sample_data() -> EnergiaXXIData:
    return EnergiaXXIData(
        consumptions=[
            Consumption(date=date(2026, 7, 24), energy_kwh=7.5),
            Consumption(date=date(2026, 7, 25), energy_kwh=8.25),
        ],
        bills=[Bill(date=date(2026, 7, 1), amount_eur=61.2)],
    )


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """An entry created before titles were masked (title is the address)."""
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=CONTRACT,
        title=ADDRESS,
        data={
            CONF_USERNAME: USERNAME,
            CONF_PASSWORD: PASSWORD,
            CONF_CONTRACT: CONTRACT,
        },
    )


@pytest.fixture
def mock_client() -> Generator[MagicMock]:
    """Replace the portal client the integration creates at setup."""
    with patch(
        "custom_components.energia_xxi.EnergiaXXIClient", autospec=True
    ) as client_class:
        client = client_class.return_value
        client.async_get_data.return_value = sample_data()
        yield client
