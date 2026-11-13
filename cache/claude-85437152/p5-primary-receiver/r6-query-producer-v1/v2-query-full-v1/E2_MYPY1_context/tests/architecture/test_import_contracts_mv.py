"""Boundary test, the multi-venue contracts (.cache/mv-design/PLAN.md, task MV0).

tests/architecture/test_import_contracts.py proves, for every contract of
tests/architecture/rules/contracts.py, that its options are the documented ones and that its own
fixture breaks it alone. This file adds what is particular to the three contracts of the
multi-venue build: their forbidden lists are exactly those of the pinned Binance contracts (which
keep their own sources), and the doors they close each break the expected contracts and no other.
The Kraken plan (.cache/kr-design/PLAN.md, task KR0) adds the two Kraken contracts AR-D-06-SEAM-KR
and AR-D-06-WS-KR with the same forbidden lists, and the independence contract covers four venue
adapters.
"""

import tomllib
from pathlib import Path
from typing import Any

import pytest

from tests.architecture.rules.contracts import (
    BINANCE_ADAPTER,
    CONTRACTS,
    KRAKEN_ADAPTER,
    SEAM_FORBIDDEN,
    VENUE_ADAPTERS,
    VENUE_ADAPTERS_MV,
    WS_FORBIDDEN,
)
from tests.architecture.rules.linter import build_fixture_project, run_import_linter
from tests.conftest import PROJECT_ROOT

SEAM = "AR-D-06-SEAM"
SEAM_MV = "AR-D-06-SEAM-MV"
WS = "AR-D-06-WS"
WS_MV = "AR-D-06-WS-MV"
INDEP = "AR-MV-INDEP"
SEAM_KR = "AR-D-06-SEAM-KR"
WS_KR = "AR-D-06-WS-KR"


def _configured() -> dict[str, dict[str, Any]]:
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as handle:
        contracts = tomllib.load(handle)["tool"]["importlinter"]["contracts"]
    return {contract["id"]: contract for contract in contracts}


def _name(contract_id: str) -> str:
    return next(spec.name for spec in CONTRACTS if spec.contract_id == contract_id)


def test_the_venue_contracts_forbid_exactly_what_the_binance_contracts_forbid() -> None:
    configured = _configured()
    assert set(configured[SEAM_MV]["forbidden_modules"]) == set(
        configured[SEAM]["forbidden_modules"]
    )
    assert set(configured[WS_MV]["forbidden_modules"]) == set(configured[WS]["forbidden_modules"])
    assert set(configured[SEAM_MV]["forbidden_modules"]) == SEAM_FORBIDDEN
    assert set(configured[WS_MV]["forbidden_modules"]) == WS_FORBIDDEN
    # the Kraken pair (task KR0): the same lists as the pinned AR-D-06-SEAM and AR-D-06-WS
    assert set(configured[SEAM_KR]["forbidden_modules"]) == set(
        configured[SEAM]["forbidden_modules"]
    )
    assert set(configured[WS_KR]["forbidden_modules"]) == set(configured[WS]["forbidden_modules"])


def test_the_pinned_binance_contracts_keep_their_own_sources() -> None:
    configured = _configured()
    assert set(configured[SEAM]["source_modules"]) == {BINANCE_ADAPTER}
    assert set(configured[WS]["source_modules"]) == {BINANCE_ADAPTER, "trader.marketdata"}
    assert set(configured[SEAM_MV]["source_modules"]) == VENUE_ADAPTERS_MV
    assert set(configured[WS_MV]["source_modules"]) == VENUE_ADAPTERS_MV
    assert set(configured[INDEP]["modules"]) == VENUE_ADAPTERS
    assert set(configured[SEAM_KR]["source_modules"]) == {KRAKEN_ADAPTER}
    assert set(configured[WS_KR]["source_modules"]) == {KRAKEN_ADAPTER}
    assert KRAKEN_ADAPTER == "trader.adapters.kraken"
    assert {
        BINANCE_ADAPTER,
        "trader.adapters.bybit",
        "trader.adapters.okx",
        "trader.adapters.kraken",
    } == VENUE_ADAPTERS
    assert len(VENUE_ADAPTERS) == 4  # Kraken task KR0: the fourth venue adapter


def test_the_venue_adapters_are_packages_of_the_tree() -> None:
    for name in VENUE_ADAPTERS:
        assert (PROJECT_ROOT / "src" / name.replace(".", "/") / "__init__.py").is_file(), name


# (case, files relative to src/, the contracts that must break, and only them)
DOORS: list[tuple[str, dict[str, str], set[str]]] = [
    ("okx speaks HTTP itself", {"trader/adapters/okx/leak.py": "import httpx2\n"}, {SEAM_MV}),
    (
        "bybit opens a socket",
        {"trader/adapters/bybit/leak.py": "import socket\n"},
        {SEAM_MV, WS_MV},
    ),
    (
        "bybit imports websockets",
        {"trader/adapters/bybit/leak.py": "import websockets\n"},
        {SEAM_MV, WS_MV},
    ),
    ("okx imports selectors", {"trader/adapters/okx/leak.py": "import selectors\n"}, {WS_MV}),
    ("bybit imports anyio", {"trader/adapters/bybit/leak.py": "import anyio\n"}, {WS_MV}),
    (
        "okx imports the bybit adapter",
        {"trader/adapters/okx/leak.py": "import trader.adapters.bybit\n"},
        {INDEP},
    ),
    (
        "the binance adapter imports okx",
        {"trader/adapters/binance/leak.py": "import trader.adapters.okx\n"},
        {INDEP},
    ),
    (
        "bybit reaches binance through the shared base package",
        {
            "trader/adapters/base/leak.py": "import trader.adapters.binance\n",
            "trader/adapters/bybit/leak.py": "import trader.adapters.base.leak\n",
        },
        {INDEP},
    ),
    # the Kraken adapter (task KR0)
    ("kraken speaks HTTP itself", {"trader/adapters/kraken/leak.py": "import httpx2\n"}, {SEAM_KR}),
    (
        "kraken opens a socket",
        {"trader/adapters/kraken/leak.py": "import socket\n"},
        {SEAM_KR, WS_KR},
    ),
    (
        "kraken imports websockets",
        {"trader/adapters/kraken/leak.py": "import websockets\n"},
        {SEAM_KR, WS_KR},
    ),
    ("kraken imports selectors", {"trader/adapters/kraken/leak.py": "import selectors\n"}, {WS_KR}),
    (
        "kraken imports the okx adapter",
        {"trader/adapters/kraken/leak.py": "import trader.adapters.okx\n"},
        {INDEP},
    ),
    (
        "the bybit adapter imports kraken",
        {"trader/adapters/bybit/leak.py": "import trader.adapters.kraken\n"},
        {INDEP},
    ),
    (
        "kraken reaches binance through the shared base package",
        {
            "trader/adapters/base/leak.py": "import trader.adapters.binance\n",
            "trader/adapters/kraken/leak.py": "import trader.adapters.base.leak\n",
        },
        {INDEP},
    ),
]


@pytest.mark.parametrize(
    ("files", "broken"), [case[1:] for case in DOORS], ids=[case[0] for case in DOORS]
)
def test_each_door_breaks_exactly_the_venue_contracts_that_close_it(
    files: dict[str, str], broken: set[str], tmp_path: Path
) -> None:
    run = run_import_linter(build_fixture_project(tmp_path, files))
    assert run.broken() == {_name(contract_id) for contract_id in broken}, run.output
    assert run.returncode == 1
