"""Boundary test, part 1: the import-linter contracts (ARCHITECTURE.md AR-R-01, AR-P-01).

For the exit key ``boundary_test`` of AR-P-01. Three things are proven, each of which would fail
if the contracts were weakened:

* the contracts in pyproject.toml are exactly the documented set, with the documented module
  lists, and none ignores an import;
* every one of them is KEPT on the real tree, and the linter really analysed it;
* every one of them is BROKEN, alone, by its own violating fixture (a mini tree judged by the
  same pyproject.toml).
"""

import tomllib
from pathlib import Path
from typing import Any

import pytest

from tests.architecture.rules.contracts import (
    CONTRACTS,
    NOT_YET_ENFORCED,
    ROOT_PACKAGES,
    ContractSpec,
)
from tests.architecture.rules.linter import (
    BROKEN,
    KEPT,
    LinterRun,
    build_fixture_project,
    run_import_linter,
)
from tests.architecture.rules.sources import python_files
from tests.conftest import PROJECT_ROOT


def _configuration() -> dict[str, Any]:
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as handle:
        return dict(tomllib.load(handle)["tool"]["importlinter"])


def _configured_contracts() -> dict[str, dict[str, Any]]:
    return {contract["id"]: contract for contract in _configuration()["contracts"]}


@pytest.fixture(scope="module")
def real_tree_run() -> LinterRun:
    return run_import_linter(PROJECT_ROOT)


def test_session_options_cover_every_project_package_and_external_imports() -> None:
    configuration = _configuration()
    assert set(configuration["root_packages"]) == ROOT_PACKAGES
    # Needed for every contract that forbids a third-party or standard library module.
    assert configuration["include_external_packages"] is True


def test_contracts_are_exactly_the_documented_set() -> None:
    configured = _configured_contracts()
    assert set(configured) == {spec.contract_id for spec in CONTRACTS}
    for spec in CONTRACTS:
        assert configured[spec.contract_id]["name"] == spec.name
        assert configured[spec.contract_id]["type"] == spec.kind


@pytest.mark.parametrize("spec", CONTRACTS, ids=lambda spec: spec.contract_id)
def test_contract_options_match_the_documented_module_lists(spec: ContractSpec) -> None:
    configured = _configured_contracts()[spec.contract_id]
    for option, expected in spec.options.items():
        assert set(configured[option]) == expected, option
    for option, expected_value in spec.scalars.items():
        assert configured.get(option) == expected_value, option
    # Any set-valued option the table does not know about would be an undocumented loophole.
    unknown = {key for key in configured if key.endswith("_modules")} - set(spec.options)
    assert unknown == set()


@pytest.mark.parametrize("spec", CONTRACTS, ids=lambda spec: spec.contract_id)
def test_no_contract_ignores_an_import(spec: ContractSpec) -> None:
    configured = _configured_contracts()[spec.contract_id]
    assert "ignore_imports" not in configured
    assert "unmatched_ignore_imports_alerting" not in configured


@pytest.mark.parametrize("spec", CONTRACTS, ids=lambda spec: spec.contract_id)
def test_every_contract_names_its_rule_when_broken(spec: ContractSpec) -> None:
    guidance = _configured_contracts()[spec.contract_id].get("broken_contract_guidance", "")
    assert guidance.strip(), "a broken contract must tell the developer which rule it protects"


def test_every_contract_has_a_violating_fixture() -> None:
    assert all(spec.fixture for spec in CONTRACTS)


def test_the_real_tree_keeps_every_contract(real_tree_run: LinterRun) -> None:
    assert real_tree_run.returncode == 0, real_tree_run.output
    assert set(real_tree_run.verdicts) == {spec.name for spec in CONTRACTS}, real_tree_run.output
    assert set(real_tree_run.verdicts.values()) == {KEPT}, real_tree_run.output


def test_the_linter_analysed_the_whole_source_tree(real_tree_run: LinterRun) -> None:
    """A linter that found nothing to analyse keeps every contract; rule that out."""
    assert real_tree_run.files >= len(python_files("src"))
    assert real_tree_run.edges > 0


@pytest.mark.parametrize("spec", CONTRACTS, ids=lambda spec: spec.contract_id)
def test_violating_fixture_breaks_exactly_its_contract(spec: ContractSpec, tmp_path: Path) -> None:
    project = build_fixture_project(tmp_path, spec.fixture)
    run = run_import_linter(project)
    assert set(run.verdicts) == {contract.name for contract in CONTRACTS}, run.output
    assert run.broken() == {spec.name}, run.output
    assert run.returncode == 1
    assert {run.verdicts[c.name] for c in CONTRACTS if c is not spec} == {KEPT}
    assert run.verdicts[spec.name] == BROKEN


def test_the_empty_mirror_keeps_every_contract(tmp_path: Path) -> None:
    """The fixtures start from this tree, so a fixture's only violation is the one it adds."""
    run = run_import_linter(build_fixture_project(tmp_path, {}))
    assert run.returncode == 0, run.output
    assert set(run.verdicts.values()) == {KEPT}


def test_deferred_rules_each_name_a_document_and_an_owning_phase() -> None:
    assert NOT_YET_ENFORCED
    for deferred in NOT_YET_ENFORCED:
        assert deferred.document.strip()
        assert "Phase" in deferred.owning_phase or "single_writer_test" in deferred.owning_phase
        assert deferred.why_not_now.strip()


# Phase 3 review, scope findings F6 and F9: the two market-data contracts are also broken by the
# packages and modules their first lists left open. One mini tree each; only the named contract may
# break (the fixture of each contract in CONTRACTS stays the single pinned one).
EXTRA_BREAKS: list[tuple[str, str, str, str]] = [
    ("the store", "trader/marketdata/leak.py", "import trader.store\n", "AR-D-08-MD"),
    ("the bus", "trader/marketdata/leak.py", "import trader.bus\n", "AR-D-08-MD"),
    ("Sys", "trader/marketdata/leak.py", "import trader.sys\n", "AR-D-08-MD"),
    ("the risk engine", "trader/marketdata/leak.py", "import trader.risk\n", "AR-D-08-MD"),
    ("the learner", "trader/marketdata/leak.py", "import trader.learn\n", "AR-D-08-MD"),
    ("ctypes in the hub", "trader/marketdata/leak.py", "import ctypes\n", "AR-D-06-WS"),
    ("ctypes in the codec", "trader/adapters/binance/leak.py", "import ctypes\n", "AR-D-06-WS"),
    ("selectors", "trader/marketdata/leak.py", "import selectors\n", "AR-D-06-WS"),
    ("the C socket module", "trader/marketdata/leak.py", "import _socket\n", "AR-D-06-WS"),
    ("anyio", "trader/adapters/binance/leak.py", "import anyio\n", "AR-D-06-WS"),
    ("trio", "trader/marketdata/leak.py", "import trio\n", "AR-D-06-WS"),
    ("wsproto", "trader/marketdata/leak.py", "import wsproto\n", "AR-D-06-WS"),
]


@pytest.mark.parametrize(
    ("path", "source", "contract_id"),
    [case[1:] for case in EXTRA_BREAKS],
    ids=[case[0] for case in EXTRA_BREAKS],
)
def test_the_market_data_contracts_close_the_doors_their_first_lists_left_open(
    path: str, source: str, contract_id: str, tmp_path: Path
) -> None:
    spec = next(spec for spec in CONTRACTS if spec.contract_id == contract_id)
    run = run_import_linter(build_fixture_project(tmp_path, {path: source}))
    assert run.broken() == {spec.name}, run.output
