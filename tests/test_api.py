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
