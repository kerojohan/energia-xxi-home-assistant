from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import Contract, EnergiaXXIAuthError, EnergiaXXIClient, EnergiaXXIError
from .const import CONF_CONTRACT, DOMAIN

_LOGGER = logging.getLogger(__name__)

CREDENTIALS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): TextSelector(
            TextSelectorConfig(type=TextSelectorType.TEXT, autocomplete="username")
        ),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(
                type=TextSelectorType.PASSWORD, autocomplete="current-password"
            )
        ),
    }
)


class EnergiaXXIConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._credentials: dict[str, str] = {}
        self._contracts: dict[str, Contract] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            contracts, error = await self._async_validate_credentials(user_input)
            if error:
                errors["base"] = error
            else:
                self._credentials = user_input
                self._contracts = contracts
                return await self.async_step_contract()

        return self.async_show_form(
            step_id="user",
            data_schema=CREDENTIALS_SCHEMA,
            errors=errors,
        )

    async def async_step_contract(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            contract = user_input[CONF_CONTRACT]
            await self.async_set_unique_id(contract)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                # Never the address: the title ends up in device and
                # statistic names, entity IDs and log lines.
                title=self._contracts[contract].label,
                data={**self._credentials, CONF_CONTRACT: contract},
            )

        # The address is shown only here, so accounts with several supplies
        # can tell them apart. It is not stored.
        options = {
            number: f"{item.label} ({item.address})" if item.address else item.label
            for number, item in self._contracts.items()
        }
        return self.async_show_form(
            step_id="contract",
            data_schema=vol.Schema({vol.Required(CONF_CONTRACT): vol.In(options)}),
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()
        if user_input is not None:
            contracts, error = await self._async_validate_credentials(user_input)
            if error:
                errors["base"] = error
            elif reauth_entry.data[CONF_CONTRACT] not in contracts:
                # Valid credentials, but for an account that can't see the
                # configured contract.
                errors["base"] = "wrong_account"
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates=user_input,
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=CREDENTIALS_SCHEMA,
            errors=errors,
        )

    async def _async_validate_credentials(
        self, credentials: dict[str, str]
    ) -> tuple[dict[str, Contract], str | None]:
        client = EnergiaXXIClient(
            async_create_clientsession(self.hass, cookies={}),
            credentials[CONF_USERNAME],
            credentials[CONF_PASSWORD],
        )
        try:
            contracts = await client.async_get_contracts()
        except EnergiaXXIAuthError:
            return {}, "invalid_auth"
        except EnergiaXXIError:
            return {}, "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error connecting to Energía XXI")
            return {}, "unknown"
        return {contract.number: contract for contract in contracts}, None
