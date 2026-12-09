"""Tests for the Energía XXI config flow."""

from __future__ import annotations

from collections.abc import Generator
from http import HTTPStatus
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
import voluptuous as vol
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.selector import TextSelector, TextSelectorType
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.energia_xxi.api import Contract, EnergiaXXIClient
from custom_components.energia_xxi.const import CONF_CONTRACT, DOMAIN

CONTRACT = "123456789"
ADDRESS = "Calle Falsa 123, 28001 Madrid"
CONTRACTS_HTML = (
    '<select id="contrato">'
    f'<option value="{CONTRACT}" hasConsum="true" data-address="{ADDRESS}"'
    ' cups="ES0021000000000000AA" compHolder="Persona Ejemplo">x</option>'
    '<option value="987654321" hasConsum="false" data-address="Otra 1">y</option>'
    "</select>"
)


def _contracts_from_fixture() -> list[Contract]:
    return EnergiaXXIClient(None, "", "")._parse_contracts(CONTRACTS_HTML)


@pytest.fixture
def portal() -> Generator[AsyncMock]:
    """Replace the portal client used by the config flow."""
    with patch(
        "custom_components.energia_xxi.config_flow.EnergiaXXIClient", autospec=True
    ) as client_class:
        client = client_class.return_value
        client.async_get_contracts.return_value = _contracts_from_fixture()
        yield client


@pytest.fixture
def no_setup() -> Generator[None]:
    """Don't set up the entry the flow creates (it would reach the portal)."""
    with patch("custom_components.energia_xxi.async_setup_entry", return_value=True):
        yield


def _field(schema: vol.Schema, key: str) -> Any:
    for marker, value in schema.schema.items():
        if marker == key:
            return value
    raise AssertionError(f"{key} not in schema")


def _assert_credential_selectors(schema: vol.Schema) -> None:
    password = _field(schema, CONF_PASSWORD)
    assert isinstance(password, TextSelector)
    assert password.config["type"] == TextSelectorType.PASSWORD
    assert password.config["autocomplete"] == "current-password"

    username = _field(schema, CONF_USERNAME)
    assert isinstance(username, TextSelector)
    assert username.config["type"] == TextSelectorType.TEXT
    assert username.config["autocomplete"] == "username"


def _entry(**kwargs: Any) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=CONTRACT,
        title=kwargs.pop("title", "Contrato ••••6789"),
        data={
            CONF_USERNAME: "user",
            CONF_PASSWORD: "old-password",
            CONF_CONTRACT: CONTRACT,
        },
        **kwargs,
    )


async def test_user_form_masks_password(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    assert result["type"] is FlowResultType.FORM
    _assert_credential_selectors(result["data_schema"])


async def test_reauth_form_masks_password(hass: HomeAssistant) -> None:
    entry = _entry()
    entry.add_to_hass(hass)

    result = await entry.start_reauth_flow(hass)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    _assert_credential_selectors(result["data_schema"])


def test_contract_label_does_not_contain_the_address() -> None:
    (contract,) = _contracts_from_fixture()

    assert contract.label == "Contrato ••••6789"
    assert contract.address == ADDRESS


async def test_new_entry_title_does_not_contain_the_address(
    hass: HomeAssistant, portal: AsyncMock, no_setup: None
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "user", CONF_PASSWORD: "secret"}
    )

    assert result["step_id"] == "contract"
    # The picker may show the address so multi-supply accounts can tell
    # contracts apart; it is transient and only shown to the account holder.
    options = _field(result["data_schema"], CONF_CONTRACT).container
    assert options == {CONTRACT: f"Contrato ••••6789 ({ADDRESS})"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_CONTRACT: CONTRACT}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Contrato ••••6789"
    assert "Calle" not in result["title"]
    assert result["result"].unique_id == CONTRACT
    assert result["data"] == {
        CONF_USERNAME: "user",
        CONF_PASSWORD: "secret",
        CONF_CONTRACT: CONTRACT,
    }


async def test_reauth_with_a_different_account_is_rejected(
    hass: HomeAssistant, portal: AsyncMock, no_setup: None
) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    other_account = '<option value="555000111" hasConsum="true">z</option>'
    portal.async_get_contracts.return_value = EnergiaXXIClient(
        None, "", ""
    )._parse_contracts(other_account)

    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "someone-else", CONF_PASSWORD: "theirs"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["errors"] == {"base": "wrong_account"}
    assert entry.data[CONF_USERNAME] == "user"
    assert entry.data[CONF_PASSWORD] == "old-password"


async def test_reauth_with_the_same_account_updates_credentials(
    hass: HomeAssistant, portal: AsyncMock, no_setup: None
) -> None:
    entry = _entry()
    entry.add_to_hass(hass)

    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "user", CONF_PASSWORD: "new-password"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data == {
        CONF_USERNAME: "user",
        CONF_PASSWORD: "new-password",
        CONF_CONTRACT: CONTRACT,
    }


async def test_user_form_reaches_the_frontend_with_masked_password(
    hass: HomeAssistant, hass_client: ClientSessionGenerator
) -> None:
    # What the frontend actually receives (schema serialized by HA's API).
    assert await async_setup_component(hass, "config", {})
    client = await hass_client()

    response = await client.post(
        "/api/config/config_entries/flow", json={"handler": DOMAIN}
    )

    assert response.status == HTTPStatus.OK
    fields = {field["name"]: field for field in (await response.json())["data_schema"]}
    password = fields[CONF_PASSWORD]["selector"]["text"]
    assert password["type"] == "password"
    assert password["autocomplete"] == "current-password"
    assert fields[CONF_USERNAME]["selector"]["text"]["autocomplete"] == "username"
