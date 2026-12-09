from __future__ import annotations

import logging
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from html.parser import HTMLParser
from typing import Any

from aiohttp import (
    ClientError,
    ClientResponse,
    ClientResponseError,
    ClientSession,
    ClientTimeout,
    TooManyRedirects,
)

_LOGGER = logging.getLogger(__name__)

BASE_URL = "https://www.energiaxxi.com"
LOGIN_PATH = "/login.html?service=%2Foficina%2Fgestion-online.html"
LOGIN_ACTION = "/sso/login"
CONSUMPTION_PATH = "/oficina/Mi-consumo.html"
BILLS_PATH = "/oficina/mis-facturas.html"
COMBO_PATH = "/sites/Satellite?pagename=SiteEntry_IB_ES%2FConsum%2FComsumCombo"
CONSUMPTION_DETAIL_PATH = (
    "/sites/Satellite?pagename=SiteEntry_IB_ES%2FConsum%2FComsumMR"
)
BILL_LIST_PATH = (
    "/sites/Satellite?c=Page&pagename=SiteEntry_IB_ES%2FBill_Search%2FSearch_List"
)

# Portal pages are well under 1 MiB. HTML is parsed on the event loop, so cap
# what we read and parse.
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
_READ_CHUNK_BYTES = 64 * 1024
REQUEST_TIMEOUT = ClientTimeout(total=60, connect=20)

# One request per billing period is made on every update; the period list
# comes from the portal, so bound it (far more than the portal shows).
MAX_HISTORICAL_PERIODS = 36

# Hidden login form fields posted back to the portal (allowlist).
LOGIN_FORM_FIELDS = frozenset({"location", "loginurl", "service"})

# Sanity bounds for values parsed from portal HTML. 5,000 kWh/day is about
# 208 kW running all day, far above any supply Energía XXI serves.
MAX_DAILY_ENERGY_KWH = 5000.0
MAX_BILL_AMOUNT_EUR = 100_000.0


def is_valid_daily_energy(value: float) -> bool:
    """Daily consumption must be finite, non-negative and plausible."""
    return math.isfinite(value) and 0 <= value <= MAX_DAILY_ENERGY_KWH


def is_valid_bill_amount(value: float) -> bool:
    """Bills may be negative (credit notes) but must be finite and plausible."""
    return math.isfinite(value) and abs(value) <= MAX_BILL_AMOUNT_EUR


def _daily_energy(raw_values: Iterable[str]) -> float | None:
    """Sum the per-period values of one day, or None if any is invalid.

    Raises ValueError for values that are not numbers at all.
    """
    values = [float(value) for value in raw_values]
    if not all(math.isfinite(value) and value >= 0 for value in values):
        return None
    total = round(sum(values), 3)
    return total if is_valid_daily_energy(total) else None


class EnergiaXXIError(Exception):
    pass


class EnergiaXXIAuthError(EnergiaXXIError):
    pass


class EnergiaXXIParseError(EnergiaXXIError):
    pass


def masked_contract_label(number: str) -> str:
    """Return a non-identifying label such as "Contrato ••••1234"."""
    return f"Contrato ••••{number[-4:]}"


@dataclass(frozen=True, slots=True)
class Contract:
    number: str
    label: str
    attributes: dict[str, str]

    @property
    def address(self) -> str:
        """Supply address as shown by the portal (personal data)."""
        return self.attributes.get("data-address", "").strip()


@dataclass(frozen=True, slots=True)
class Consumption:
    date: date
    energy_kwh: float


@dataclass(frozen=True, slots=True)
class Bill:
    date: date
    amount_eur: float


@dataclass(frozen=True, slots=True)
class EnergiaXXIData:
    consumptions: list[Consumption]
    bills: list[Bill]


class _LoginFormParser(HTMLParser):
    """Collect the allowlisted hidden fields of the login form."""

    def __init__(self) -> None:
        super().__init__()
        self.fields: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "input":
            return
        values = {key.lower(): value for key, value in attrs}
        name = values.get("name")
        value = values.get("value")
        if name in LOGIN_FORM_FIELDS and value is not None:
            self.fields[name] = value


class _ContractParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.contracts: list[Contract] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): value or "" for key, value in attrs}
        if tag != "option" or values.get("hasconsum") != "true":
            return
        number = values.get("value", "")
        if number.isdigit():
            self.contracts.append(
                Contract(
                    number=number,
                    label=masked_contract_label(number),
                    attributes=values,
                )
            )


class _PeriodParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_periods = False
        self.periods: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): value or "" for key, value in attrs}
        if tag == "select" and values.get("id") == "periodo_consumo":
            self.in_periods = True
        elif tag == "option" and self.in_periods:
            self.periods.append(values)

    def handle_endtag(self, tag: str) -> None:
        if tag == "select" and self.in_periods:
            self.in_periods = False


class _BillParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.current_date: str | None = None
        self.in_amount = False
        self.amount_text = ""
        self.bills: list[Bill] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): value or "" for key, value in attrs}
        if tag == "input" and values.get("id", "").lower().startswith("emissiondate_"):
            self.current_date = values.get("value")
        if tag == "td" and "data-importe" in values:
            self.in_amount = True
            self.amount_text = ""

    def handle_data(self, data: str) -> None:
        if self.in_amount:
            self.amount_text += data

    def handle_endtag(self, tag: str) -> None:
        if tag != "td" or not self.in_amount:
            return
        self.in_amount = False
        # Each date belongs to one amount cell, valid or not.
        raw_date, self.current_date = self.current_date, None
        if not raw_date:
            return
        try:
            bill_date = date.fromisoformat("-".join(reversed(raw_date.split("/"))))
            amount = float(self.amount_text.strip().replace(".", "").replace(",", "."))
        except ValueError:
            return
        if not is_valid_bill_amount(amount):
            _LOGGER.debug("Skipping invalid bill amount dated %s", bill_date)
            return
        self.bills.append(Bill(date=bill_date, amount_eur=amount))


async def _read_text(response: ClientResponse) -> str:
    """Read at most MAX_RESPONSE_BYTES of the body and decode it leniently."""
    if (
        response.content_length is not None
        and response.content_length > MAX_RESPONSE_BYTES
    ):
        raise EnergiaXXIError("Energía XXI response is too large")
    body = bytearray()
    async for chunk in response.content.iter_chunked(_READ_CHUNK_BYTES):
        body += chunk
        if len(body) > MAX_RESPONSE_BYTES:
            raise EnergiaXXIError("Energía XXI response is too large")
    try:
        return body.decode(response.charset or "utf-8", errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


class EnergiaXXIClient:
    def __init__(self, session: ClientSession, username: str, password: str) -> None:
        self._session = session
        self._username = username
        self._password = password
        self._authenticated = False

    async def _request_text(
        self, method: str, path: str, *, retry_auth: bool = True, **kwargs: Any
    ) -> str:
        kwargs.setdefault("timeout", REQUEST_TIMEOUT)
        try:
            async with self._session.request(
                method, f"{BASE_URL}{path}", **kwargs
            ) as response:
                status = response.status
                if status not in (401, 403):
                    response.raise_for_status()
                    html = await _read_text(response)
                else:
                    html = ""
        except (TimeoutError, ClientError) as err:
            _LOGGER.debug(
                "Request to Energía XXI failed: method=%s path=%s error=%s",
                method,
                path.split("?", 1)[0],
                type(err).__name__,
            )
            # "from None": aiohttp error strings include the final URL after
            # redirects (which can carry SSO tickets), and HA logs exception
            # chains. Keep only the exception type and HTTP status.
            #
            # Only a redirect loop on the login POST means the portal rejected
            # the credentials. Timeouts, connection errors and 5xx responses
            # are transient: they must not trigger reauth.
            if (
                isinstance(err, TooManyRedirects)
                and method == "POST"
                and path == LOGIN_ACTION
            ):
                raise EnergiaXXIAuthError(
                    "Energía XXI rejected the login (redirect loop)"
                ) from None
            detail = type(err).__name__
            if isinstance(err, ClientResponseError):
                detail = f"{detail}, HTTP {err.status}"
            raise EnergiaXXIError(
                f"Unable to communicate with Energía XXI ({detail})"
            ) from None
        is_login_request = path in (LOGIN_PATH, LOGIN_ACTION)

        session_expired = (
            status in (401, 403) or "loginFormMain" in html or "IDToken1" in html
        )
        if not is_login_request and session_expired:
            if retry_auth:
                self.reset_authentication()
                await self.authenticate()
                return await self._request_text(
                    method, path, retry_auth=False, **kwargs
                )
            raise EnergiaXXIAuthError("Unable to restore Energía XXI session")
        if status in (401, 403):
            raise EnergiaXXIAuthError("Invalid Energía XXI credentials")
        return html

    def reset_authentication(self) -> None:
        self._authenticated = False

    async def authenticate(self) -> None:
        self._authenticated = False
        login_page = await self._request_text("GET", LOGIN_PATH, retry_auth=False)
        form_parser = _LoginFormParser()
        form_parser.feed(login_page)
        fields = dict(form_parser.fields)
        if "alias" in login_page and "password" in login_page:
            # No "rememberMe": it asks the SSO for a persistent session. It is
            # an optional checkbox, which browsers omit when unticked.
            fields.update({"alias": self._username, "password": self._password})
        else:
            fields.update(
                {
                    "IDToken1": self._username,
                    "IDToken2": self._password,
                    "goto": f"{BASE_URL}/oficina/",
                    "gotoOnFail": f"{BASE_URL}{LOGIN_PATH}",
                }
            )
        html = await self._request_text(
            "POST",
            LOGIN_ACTION,
            retry_auth=False,
            data=fields,
            headers={"Referer": f"{BASE_URL}{LOGIN_PATH}"},
        )
        if "loginFormMain" in html or "IDToken1" in html:
            raise EnergiaXXIAuthError("Invalid Energía XXI credentials")
        self._authenticated = True

    async def _get_private_page(self, path: str) -> str:
        if not self._authenticated:
            await self.authenticate()
        return await self._request_text("GET", path)

    async def async_get_contracts(self) -> list[Contract]:
        html = await self._get_private_page(CONSUMPTION_PATH)
        contracts = self._parse_contracts(html)
        if not contracts:
            raise EnergiaXXIParseError("No contracts with consumption data were found")
        return contracts

    async def async_get_data(self, contract_number: str) -> EnergiaXXIData:
        consumption_html = await self._get_private_page(CONSUMPTION_PATH)
        contract = next(
            (
                item
                for item in self._parse_contracts(consumption_html)
                if item.number == contract_number
            ),
            None,
        )
        if contract is None:
            raise EnergiaXXIParseError("The configured contract was not found")
        consumptions = await self._get_all_consumptions(consumption_html, contract)
        bills = await self._get_bills(contract_number)
        return EnergiaXXIData(consumptions=consumptions, bills=bills)

    async def async_get_daily_consumption(
        self, contract_number: str
    ) -> list[Consumption]:
        return (await self.async_get_data(contract_number)).consumptions

    def _parse_contracts(self, html: str) -> list[Contract]:
        parser = _ContractParser()
        parser.feed(html)
        return parser.contracts

    async def _get_all_consumptions(
        self, page: str, contract: Contract
    ) -> list[Consumption]:
        combo = await self._request_text(
            "POST",
            COMBO_PATH,
            data=self._combo_payload(page, contract),
            headers={"Referer": f"{BASE_URL}{CONSUMPTION_PATH}"},
        )
        consumptions = self._parse_current_consumptions(combo)
        period_parser = _PeriodParser()
        period_parser.feed(combo)
        historical = [
            period
            for period in period_parser.periods
            if period.get("isperiodactual") != "true"
        ]
        if len(historical) > MAX_HISTORICAL_PERIODS:
            _LOGGER.debug(
                "Portal offers %s historical periods; fetching the first %s",
                len(historical),
                MAX_HISTORICAL_PERIODS,
            )
        for period in historical[:MAX_HISTORICAL_PERIODS]:
            detail = await self._request_text(
                "POST",
                CONSUMPTION_DETAIL_PATH,
                data={
                    "fechaIni": period.get("fechaini", ""),
                    "fechaFin": period.get("fechafin", ""),
                    "isPeriodActual": "false",
                    "fromDatePick": "false",
                    "secBill": period.get("secbill", ""),
                    "cups": contract.attributes.get("cups", ""),
                    "contractNumber": contract.number,
                    "fechaSelected": period.get("fechaini", ""),
                    "numPeriods": "7",
                    "locale": "1383142275567",
                    "consolaAgente": "false",
                    "billConsum": period.get("billconsum", ""),
                    "codigoFiscalFactura": period.get("codbill", ""),
                },
                headers={"Referer": f"{BASE_URL}{CONSUMPTION_PATH}"},
            )
            consumptions.extend(self._parse_historical_consumptions(detail))
        by_date = {item.date: item for item in consumptions}
        if not by_date:
            raise EnergiaXXIParseError("No complete daily consumption data was found")
        return sorted(by_date.values(), key=lambda item: item.date)

    def _combo_payload(self, page: str, contract: Contract) -> dict[str, str]:
        attributes = contract.attributes
        payload = {
            "contractNumber": contract.number,
            "compHolder": attributes.get("compholder", ""),
            "fechaAlta": attributes.get("fechaalta", ""),
            "cups": attributes.get("cups", ""),
            "typeProduct": attributes.get("typeproduct", ""),
            "addressStreet": attributes.get("addressstreet", ""),
            "addressNumber": attributes.get("addressnumber", ""),
            "codPostal": attributes.get("codpostal", ""),
            "locale": "1383142275567",
            "contractState": attributes.get("contractstate", ""),
            "cuotaFijaFlag": attributes.get("cuotafijaflag", ""),
            "codProduct": attributes.get("codproduct", ""),
            "fechaAltaAutorizado": attributes.get("fechaaltaautorizado") or "vacio",
            "fechaBajaAutorizado": attributes.get("fechabajaautorizado") or "vacio",
        }
        for variable in ("clientIdURL", "contactPersonIdURL"):
            match = re.search(rf"{variable}\s*=\s*['\"]([^'\"]*)", page)
            if match:
                payload[variable] = match.group(1)
        return payload

    def _parse_current_consumptions(self, html: str) -> list[Consumption]:
        match = re.search(r"arrayConsumptionByDay\s*=\s*['\"]([^'\"]*)", html)
        if match is None:
            return []
        consumptions = []
        for item in match.group(1).split(";"):
            if "=" not in item:
                continue
            raw_date, raw_periods = item.split("=", 1)
            if not raw_periods:
                continue
            try:
                consumption_date = date.fromisoformat(raw_date) + timedelta(days=1)
                energy = _daily_energy(raw_periods.split("-"))
            except ValueError:
                continue
            if energy is None:
                _LOGGER.debug("Skipping invalid consumption for %s", consumption_date)
                continue
            consumptions.append(Consumption(date=consumption_date, energy_kwh=energy))
        return consumptions

    def _parse_historical_consumptions(self, html: str) -> list[Consumption]:
        patterns = {
            name: re.search(rf"{name}\s*=\s*['\"]([^'\"]*)", html)
            for name in ("arryHighArea", "arryRestArea", "arryLowArea", "arrayDates")
        }
        if any(match is None for match in patterns.values()):
            return []
        dates = patterns["arrayDates"].group(1).split("=")
        period_values = [
            patterns[name].group(1).split("=")
            for name in ("arryHighArea", "arryRestArea", "arryLowArea")
        ]
        consumptions = []
        for index, raw_date in enumerate(dates):
            try:
                consumption_date = date.fromisoformat(raw_date) + timedelta(days=1)
                energy = _daily_energy(values[index] for values in period_values)
            except (IndexError, ValueError):
                continue
            if energy is None:
                _LOGGER.debug("Skipping invalid consumption for %s", consumption_date)
                continue
            consumptions.append(Consumption(date=consumption_date, energy_kwh=energy))
        return consumptions

    async def _get_bills(self, contract_number: str) -> list[Bill]:
        await self._get_private_page(BILLS_PATH)
        html = await self._request_text(
            "POST",
            BILL_LIST_PATH,
            data={
                "billNumberPdf": "",
                "viewPdf": "false",
                "address": contract_number,
                "billNumber": "",
                "emissionDateFrom": "",
                "emissionDateTo": "",
                "payDateFrom": "",
                "payDateTo": "",
                "importe1": "",
                "importe2": "",
                "state": "Todos",
                "inicio": "null",
                "cid": "1383142275567",
                "locale": "1383142275567",
            },
            headers={"Referer": f"{BASE_URL}{BILLS_PATH}"},
        )
        parser = _BillParser()
        parser.feed(html)
        if not parser.bills:
            raise EnergiaXXIParseError("No billing history was found")
        by_date = {item.date: item for item in parser.bills}
        return sorted(by_date.values(), key=lambda item: item.date)
