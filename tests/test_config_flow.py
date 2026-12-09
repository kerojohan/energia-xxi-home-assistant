"""Tests for the Energía XXI config flow."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.selector import TextSelector, TextSelectorType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energia_xxi.const import CONF_CONTRACT, DOMAIN

CONTRACT = "123456789"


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
