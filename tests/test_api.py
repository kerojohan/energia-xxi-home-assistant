import asyncio
import importlib.util
import logging
import sys
from pathlib import Path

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
        return None

    async def text(self) -> str:
        return self._text


class _Session:
    def __init__(self, responses: list[_Response]) -> None:
        self.responses = responses
        self.requests = []

    def request(self, method: str, url: str, **kwargs):
        self.requests.append((method, url, kwargs))
        return self.responses.pop(0)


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


def test_failed_session_restore_is_temporary_error() -> None:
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
    except api.EnergiaXXIAuthError as err:
        raise AssertionError("SSO failure must not trigger reauthentication") from err
    except api.EnergiaXXIError:
        pass
    else:
        raise AssertionError("Expected EnergiaXXIError")


def test_explicit_invalid_credentials_raise_auth_error() -> None:
    session = _Session(
        [
            _Response("login page"),
            _Response(
                '<p id="textoError">El usuario o la contraseña son incorrectos</p>'
                '<form id="loginFormMain"></form>'
            ),
        ]
    )
    client = api.EnergiaXXIClient(session, "user", "wrong-password")

    try:
        asyncio.run(client.authenticate())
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
    assert session.requests[1][2]["data"]["rememberMe"] == "si"
    assert "ignored" not in session.requests[1][2]["data"]
    assert "IDToken1" not in session.requests[1][2]["data"]


def test_login_request_failure_is_connection_error() -> None:
    class _FailingSession:
        def request(self, method: str, url: str, **kwargs):
            raise api.ClientError()

    client = api.EnergiaXXIClient(_FailingSession(), "user", "password")

    try:
        asyncio.run(client._request_text("POST", api.LOGIN_ACTION))
    except api.EnergiaXXIAuthError as err:
        raise AssertionError(
            "Login request failure must not trigger reauthentication"
        ) from err
    except api.EnergiaXXIError:
        pass
    else:
        raise AssertionError("Expected EnergiaXXIError")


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


def test_second_unauthorized_response_is_temporary_error() -> None:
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
    except api.EnergiaXXIAuthError as err:
        raise AssertionError("Repeated 401 must not trigger reauthentication") from err
    except api.EnergiaXXIError:
        pass
    else:
        raise AssertionError("Expected EnergiaXXIError")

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
