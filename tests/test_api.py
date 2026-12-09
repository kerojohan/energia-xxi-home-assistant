import asyncio
import importlib.util
import logging
import sys
import traceback
from pathlib import Path

import pytest
from aiohttp import (
    ClientConnectionError,
    ClientResponseError,
    RequestInfo,
    ServerTimeoutError,
    TooManyRedirects,
)
from multidict import CIMultiDict, CIMultiDictProxy
from yarl import URL

MODULE_PATH = Path(__file__).parents[1] / "custom_components" / "energia_xxi" / "api.py"
spec = importlib.util.spec_from_file_location("energia_xxi_api", MODULE_PATH)
api = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = api
spec.loader.exec_module(api)


def test_contract_data() -> None:
    contract = api.Contract(number="123", label="Home", attributes={"cups": "example"})

    assert contract.number == "123"
    assert contract.label == "Home"
    assert contract.attributes["cups"] == "example"


def test_consumption_data() -> None:
    consumption = api.Consumption(date=api.date(2026, 7, 20), energy_kwh=7.3)

    assert consumption.date.isoformat() == "2026-07-20"
    assert consumption.energy_kwh == 7.3


def test_current_consumption_dates_are_shifted_to_the_consumption_day() -> None:
    client = api.EnergiaXXIClient(_Session([]), "user", "password")

    consumptions = client._parse_current_consumptions(
        'arrayConsumptionByDay = "2026-07-24=10-10.49"'
    )

    assert consumptions == [
        api.Consumption(date=api.date(2026, 7, 25), energy_kwh=20.49)
    ]


def test_historical_consumption_dates_are_shifted_to_the_consumption_day() -> None:
    client = api.EnergiaXXIClient(_Session([]), "user", "password")

    consumptions = client._parse_historical_consumptions(
        'arrayDates = "2026-07-24"; '
        'arryHighArea = "10"; '
        'arryRestArea = "5"; '
        'arryLowArea = "5.49";'
    )

    assert consumptions == [
        api.Consumption(date=api.date(2026, 7, 25), energy_kwh=20.49)
    ]


class _Response:
    def __init__(self, text: str, status: int = 200) -> None:
        self._text = text
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise _response_error(self.status, "https://www.energiaxxi.com/")

    async def text(self) -> str:
        return self._text


class _Session:
    def __init__(self, responses: list[_Response]) -> None:
        self.responses = responses
        self.requests = []

    def request(self, method: str, url: str, **kwargs):
        self.requests.append((method, url, kwargs))
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def test_expired_session_is_authenticated_and_retried() -> None:
    session = _Session(
        [
            _Response('<form id="loginFormMain"><input name="IDToken1"></form>'),
            _Response("login page"),
            _Response("authenticated"),
            _Response("private content"),
        ]
    )
    client = api.EnergiaXXIClient(session, "user", "password")
    client._authenticated = True

    html = asyncio.run(client._get_private_page(api.CONSUMPTION_PATH))

    assert html == "private content"
    assert [request[0] for request in session.requests] == ["GET", "GET", "POST", "GET"]


def test_failed_session_restore_raises_auth_error() -> None:
    session = _Session(
        [
            _Response('<form id="loginFormMain"><input name="IDToken1"></form>'),
            _Response("login page"),
            _Response('<form id="loginFormMain"><input name="IDToken1"></form>'),
        ]
    )
    client = api.EnergiaXXIClient(session, "user", "password")
    client._authenticated = True

    try:
        asyncio.run(client._get_private_page(api.CONSUMPTION_PATH))
    except api.EnergiaXXIAuthError:
        pass
    else:
        raise AssertionError("Expected EnergiaXXIAuthError")


def test_connection_errors_log_only_safe_request_details(caplog) -> None:
    class _FailingSession:
        def request(self, method: str, url: str, **kwargs):
            raise api.ClientError()

    client = api.EnergiaXXIClient(_FailingSession(), "user", "password")

    with caplog.at_level(logging.DEBUG):
        try:
            asyncio.run(client._request_text("GET", "/private?contract=secret"))
        except api.EnergiaXXIError:
            pass
        else:
            raise AssertionError("Expected EnergiaXXIError")

    assert "method=GET path=/private error=ClientError" in caplog.text
    assert "contract=secret" not in caplog.text


def test_current_login_form_uses_alias_and_password_fields() -> None:
    class _Session:
        def __init__(self):
            self.requests = []

        def request(self, method: str, url: str, **kwargs):
            self.requests.append((method, url, kwargs))
            response = _Response(
                '<form id="loginFormMain">'
                '<input name="location" value="ib-es-mr">'
                '<input name="loginurl" value="/login.html">'
                '<input name="service" value="/oficina/gestion-online.html">'
                '<input name="ignored" value="not-sent">'
                '<input name="alias" value="">'
                '<input name="password" value="">'
                "</form>"
                if len(self.requests) == 1
                else "authenticated"
            )
            return response

    session = _Session()
    client = api.EnergiaXXIClient(session, "user", "password")

    asyncio.run(client.authenticate())

    assert session.requests[1][2]["data"]["alias"] == "user"
    assert session.requests[1][2]["data"]["password"] == "password"
    assert session.requests[1][2]["data"]["service"] == "/oficina/gestion-online.html"
    # No persistent ("remember me") portal session.
    assert "rememberMe" not in session.requests[1][2]["data"]
    assert "ignored" not in session.requests[1][2]["data"]
    assert "IDToken1" not in session.requests[1][2]["data"]


def test_login_redirect_loop_raises_auth_error() -> None:
    # The portal answers rejected logins with a redirect loop.
    class _FailingSession:
        def request(self, method: str, url: str, **kwargs):
            raise TooManyRedirects(
                _response_error(302, "https://www.energiaxxi.com/").request_info, ()
            )

    client = api.EnergiaXXIClient(_FailingSession(), "user", "password")

    try:
        asyncio.run(client._request_text("POST", api.LOGIN_ACTION))
    except api.EnergiaXXIAuthError:
        pass
    else:
        raise AssertionError("Expected EnergiaXXIAuthError")


def test_unauthorized_response_is_authenticated_and_retried() -> None:
    session = _Session(
        [
            _Response("", status=401),
            _Response("login page"),
            _Response("authenticated"),
            _Response("private content"),
        ]
    )
    client = api.EnergiaXXIClient(session, "user", "password")
    client._authenticated = True

    html = asyncio.run(client._get_private_page(api.CONSUMPTION_PATH))

    assert html == "private content"
    assert [request[0] for request in session.requests] == ["GET", "GET", "POST", "GET"]


def test_second_unauthorized_response_raises_auth_error() -> None:
    session = _Session(
        [
            _Response("", status=403),
            _Response("login page"),
            _Response("authenticated"),
            _Response("", status=401),
        ]
    )
    client = api.EnergiaXXIClient(session, "user", "password")
    client._authenticated = True

    try:
        asyncio.run(client._get_private_page(api.CONSUMPTION_PATH))
    except api.EnergiaXXIAuthError:
        pass
    else:
        raise AssertionError("Expected EnergiaXXIAuthError")

    assert len(session.requests) == 4


def test_reset_authentication_forces_new_login() -> None:
    session = _Session(
        [
            _Response("login page"),
            _Response("authenticated"),
            _Response("private content"),
        ]
    )
    client = api.EnergiaXXIClient(session, "user", "password")
    client._authenticated = True

    client.reset_authentication()
    html = asyncio.run(client._get_private_page(api.CONSUMPTION_PATH))

    assert html == "private content"
    assert [request[0] for request in session.requests] == ["GET", "POST", "GET"]


def _response_error(status: int, url: str) -> ClientResponseError:
    request_info = RequestInfo(
        URL(url), "GET", CIMultiDictProxy(CIMultiDict()), URL(url)
    )
    return ClientResponseError(request_info, (), status=status, message="Error")


def test_transport_errors_do_not_chain_aiohttp_details() -> None:
    # aiohttp puts the final URL (after SSO redirects) in the error string.
    error = _response_error(500, "https://www.energiaxxi.com/oficina/?ticket=ST-SECRET")

    class _FailingSession:
        def request(self, method: str, url: str, **kwargs):
            raise error

    client = api.EnergiaXXIClient(_FailingSession(), "user", "password")

    try:
        asyncio.run(client._request_text("GET", api.CONSUMPTION_PATH))
    except api.EnergiaXXIError as err:
        formatted = "".join(traceback.format_exception(err))
        message = str(err)
    else:
        raise AssertionError("Expected EnergiaXXIError")

    assert "ST-SECRET" not in formatted
    assert "ClientResponseError" in message


@pytest.mark.parametrize(
    "failure",
    [
        _Response("Service Unavailable", status=503),
        _Response("Internal Server Error", status=500),
        TimeoutError(),
        ServerTimeoutError(),
        ClientConnectionError(),
    ],
    ids=["503", "500", "timeout", "server-timeout", "connection"],
)
def test_transient_login_failures_are_not_auth_errors(failure) -> None:
    session = _Session([_Response("<form>alias password</form>"), failure])
    client = api.EnergiaXXIClient(session, "user", "password")

    with pytest.raises(api.EnergiaXXIError) as excinfo:
        asyncio.run(client.authenticate())

    assert not isinstance(excinfo.value, api.EnergiaXXIAuthError)
    assert [request[0] for request in session.requests] == ["GET", "POST"]


def test_server_error_message_includes_status_only() -> None:
    session = _Session([_Response("<form>alias password</form>"), _Response("", 503)])
    client = api.EnergiaXXIClient(session, "user", "password")

    with pytest.raises(api.EnergiaXXIError, match="HTTP 503"):
        asyncio.run(client.authenticate())


@pytest.mark.parametrize("status", [401, 403])
def test_login_rejected_with_status_is_auth_error(status: int) -> None:
    session = _Session(
        [_Response("<form>alias password</form>"), _Response("", status)]
    )
    client = api.EnergiaXXIClient(session, "user", "password")

    with pytest.raises(api.EnergiaXXIAuthError):
        asyncio.run(client.authenticate())


def test_login_form_served_again_is_auth_error() -> None:
    session = _Session(
        [
            _Response("<form>alias password</form>"),
            _Response('<form id="loginFormMain">alias password</form>'),
        ]
    )
    client = api.EnergiaXXIClient(session, "user", "password")

    with pytest.raises(api.EnergiaXXIAuthError):
        asyncio.run(client.authenticate())


def test_current_consumptions_skip_invalid_values() -> None:
    client = api.EnergiaXXIClient(_Session([]), "user", "password")

    consumptions = client._parse_current_consumptions(
        'arrayConsumptionByDay = "'
        "2026-07-20=1-nan;"
        "2026-07-21=inf-1;"
        "2026-07-22=1e308-1e308;"
        "2026-07-23=4999-2;"
        "2026-07-24=1-2"
        '"'
    )

    assert consumptions == [api.Consumption(date=api.date(2026, 7, 25), energy_kwh=3.0)]


def test_historical_consumptions_skip_invalid_values() -> None:
    client = api.EnergiaXXIClient(_Session([]), "user", "password")

    consumptions = client._parse_historical_consumptions(
        'arrayDates = "2026-07-20=2026-07-21=2026-07-22=2026-07-23=2026-07-24"; '
        'arryHighArea = "1=nan=1=-3=6000"; '
        'arryRestArea = "1=1=inf=1=1"; '
        'arryLowArea = "1=1=1=1=1";'
    )

    assert consumptions == [api.Consumption(date=api.date(2026, 7, 21), energy_kwh=3.0)]


def test_bills_skip_invalid_amounts_and_keep_credit_notes() -> None:
    def row(day: int, amount: str) -> str:
        return (
            f'<input id="emissionDate_{day}" value="{day:02d}/07/2026">'
            f"<td data-importe>{amount}</td>"
        )

    parser = api._BillParser()
    parser.feed(
        row(1, "NaN")
        + row(2, "inf")
        + row(3, "1.000.000,00")
        + row(4, "-12,50")
        + row(5, "45,10")
        + "<td data-importe>99,00</td>"  # no date of its own
    )

    assert parser.bills == [
        api.Bill(date=api.date(2026, 7, 4), amount_eur=-12.5),
        api.Bill(date=api.date(2026, 7, 5), amount_eur=45.1),
    ]
