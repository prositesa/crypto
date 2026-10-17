"""Review probe (read-only): does test_venue_static flag aliased or value-based segment branches?"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.architecture.rules.sources import scan_text  # noqa: E402
from tests.architecture.test_venue_static import _scan_all  # noqa: E402

LABEL = "src/trader/marketdata/scratch_mv0.py"
CASES = {
    "plain (the plan's M0-8)": "def f(v):\n    return 1 if v is ContractVenue.USD_M else 2\n",
    "import alias": (
        "from trader_domain.contract_family import ContractVenue as CV\n"
        "def f(v):\n    return 1 if v is CV.USD_M else 2\n"
    ),
    "member alias": (
        "from trader_domain.contract_family import ContractVenue\nUSD = ContractVenue.USD_M\n"
        "def f(v):\n    return 1 if v is USD else 2\n"
    ),
    "module attribute": (
        "from trader_domain import contract_family\n"
        "def f(v):\n    return 1 if v is contract_family.ContractVenue.USD_M else 2\n"
    ),
    "value text": "def f(v):\n    return 1 if v.value == 'USD_M' else 2\n",
    "local tuple of two members": (
        "from trader_domain.contract_family import ContractVenue\n"
        "_TWO = (ContractVenue.USD_M, ContractVenue.COIN_M)\n"
        "def f(v):\n    return 'fapi' if v is _TWO[0] else 'dapi'\n"
    ),
    "dict() call of two members": (
        "from trader_domain.contract_family import ContractVenue\n"
        "H = dict([(ContractVenue.USD_M, 'fapi'), (ContractVenue.COIN_M, 'dapi')])\n"
    ),
}
for name, source in CASES.items():
    found = scan_text(_scan_all, source, LABEL)
    print(f"{name:32s} flagged={bool(found)} {[v.render() for v in found]}")
