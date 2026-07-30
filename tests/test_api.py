import asyncio
import importlib.util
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
