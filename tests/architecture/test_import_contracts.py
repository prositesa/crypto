"""Boundary test, part 1: the import-linter contracts (ARCHITECTURE.md AR-R-01, AR-P-01).

For the exit key ``boundary_test`` of AR-P-01. Three things are proven, each of which would fail
if the contracts were weakened:

* the contracts in pyproject.toml are exactly the documented set, with the documented module
  lists, and none ignores an import; the set of their ids is pinned a second time, as a literal
  here, so removing a contract from pyproject.toml AND from rules/contracts.py fails as well;
* every one of them is KEPT on the real tree, and the linter really analysed it;
* every one of them is BROKEN, alone, by its own violating fixture (a mini tree judged by the
  same pyproject.toml).
"""

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Any

import pytest
from grimp import ImportGraph
from importlinter.domain.contract import InvalidContractOptions

from tests.architecture.rules.contracts import (
    CONTRACTS,
    NOT_YET_ENFORCED,
    P5_DISPATCH_SOURCES,
    P5_FUTURE_MODULES,
    P5_TRADE_FACE_SOURCES,
    RISK_PACKAGE,
    ROOT_PACKAGES,
    ContractSpec,
)
from tests.architecture.rules.exec_static import ExactOptionalSourcesForbiddenContract
from tests.architecture.rules.linter import (
    BROKEN,
    KEPT,
    LinterRun,
    build_fixture_project,
    run_import_linter,
)
from tests.architecture.rules.sources import python_files
from tests.conftest import PROJECT_ROOT
from tests.unit.scaffold.test_layout import EXPECTED_PACKAGES

# The ids of the enforced contracts, typed in again (never derived from CONTRACTS): the second,
# independent pin of the set. A contract is added or removed here, in rules/contracts.py and in
# pyproject.toml together, by a documented decision.
ENFORCED_CONTRACT_IDS = frozenset(
    {
        "AR-R-01",
        "AR-R-01-IND",
        "AR-D-01-L0",
        "SW-4",
        "AR-B-01-NOCRED",
        "AR-R-01-ENG",
        "AR-R-01-SQL",
        "AR-B-01-VAULT",
        "AR-D-01-ACYC",
        "AR-D-06-SEAM",
        "AR-D-08-MD",
        "AR-D-06-WS",
        "AR-T-NOKEYRING",
        "AR-P-04-RISK",
        "AR-D-06-SEAM-MV",
        "AR-D-06-WS-MV",
        "AR-MV-INDEP",
        "AR-D-06-SEAM-KR",
        "AR-D-06-WS-KR",
        "AR-SB-01",
        "AR-SB-02",
        "AR-SB-03",
        "AR-P-05-DISPATCH",
        "AR-P-05-GUARD",
        "AR-P-05-TRADEFACE",
        "AR-P-05-VENUES",
        "AR-P-05-INV03",
    }
)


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


def test_the_contract_ids_are_the_pinned_set() -> None:
    ids = [spec.contract_id for spec in CONTRACTS]
    assert len(ids) == len(set(ids)) == len(ENFORCED_CONTRACT_IDS)
    assert set(ids) == ENFORCED_CONTRACT_IDS
    assert set(_configured_contracts()) == ENFORCED_CONTRACT_IDS


def test_the_l0_contract_keeps_the_domain_off_every_other_project_package() -> None:
    # AR-D-01 (section 6, L0): pinned by value, not only through the CONTRACTS table.
    configured = _configured_contracts()["AR-D-01-L0"]
    assert configured["type"] == "forbidden"
    assert set(configured["source_modules"]) == {"trader_domain"}
    assert set(configured["forbidden_modules"]) == set(ROOT_PACKAGES) - {"trader_domain"}
    assert not configured.get("ignore_imports")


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
    # Phase 4 plan task R0: the risk engine reaches no other core package and no satellite, each
    # door alone (trader.adapters is below: it breaks AR-R-01-ENG as well).
    ("risk to market data", "trader/risk/leak.py", "import trader.marketdata\n", "AR-P-04-RISK"),
    ("risk to the store", "trader/risk/leak.py", "import trader.store\n", "AR-P-04-RISK"),
    ("risk to admin", "trader/risk/leak.py", "import trader.admin.ctl\n", "AR-P-04-RISK"),
    ("risk to the dashboard", "trader/risk/leak.py", "import trader_dash\n", "AR-P-04-RISK"),
    ("P5 recon to risk", "trader/recon/leak.py", "import trader.risk\n", "AR-P-05-GUARD"),
    (
        "P5 paper to Binance",
        "trader/adapters/paper/leak.py",
        "import trader.adapters.binance\n",
        "AR-P-05-VENUES",
    ),
    ("P5 agent to execution", "trader/agent/leak.py", "import trader.execution\n", "AR-P-05-INV03"),
]


def _phase_5_pattern_covers(module: str, pattern: str) -> bool:
    """Independent frontier check for the two native wildcard forms used by P5."""
    if pattern.endswith(".**"):
        root = pattern[:-3]
        return module.startswith(root + ".")
    if ".**." in pattern:
        root, tail = pattern.split(".**.", 1)
        return module.startswith(root + ".") and module.endswith("." + tail)
    return module == pattern


def test_phase_5_dispatch_patterns_pin_every_named_future_source() -> None:
    assert {
        "trader.execution.dispatch",
        "trader.execution.emergency",
        "trader.execution.ejournal",
        "trader.execution.volatile",
        "trader.sys.control.emergency_mode",
    } == P5_DISPATCH_SOURCES
    named = {
        "trader.execution.dispatch",
        "trader.execution.emergency",
        "trader.execution.ejournal",
        "trader.execution.volatile",
        "trader.sys.control.emergency_mode",
    }
    assert all(
        any(_phase_5_pattern_covers(name, pattern) for pattern in P5_DISPATCH_SOURCES)
        for name in named
    )
    assert all(
        not _phase_5_pattern_covers("trader.execution.oms", pattern)
        for pattern in P5_DISPATCH_SOURCES
    )


def test_phase_5_forbidden_lists_are_pinned_independently_of_the_contract_specs() -> None:
    expected = {
        "AR-P-05-DISPATCH": {
            "trader.store",
            "trader.execution.oms",
            "trader.bus",
            "trader.recon",
            "trader.risk",
            "trader.agent",
            "trader.tools",
            "trader.learn",
            "trader.admin.api",
            "trader_dash",
            "trader_ctl",
            "trader_harness",
            "trader_shim",
            "trader_lab",
        },
        "AR-P-05-GUARD": {"trader.risk"},
        "AR-P-05-TRADEFACE": {
            "trader.adapters.binance.trade_face",
            "trader.adapters.binance.trade_endpoints",
            "trader.adapters.binance.user_stream",
            "trader.adapters.binance.recon_reads",
            "trader.adapters.binance.license",
        },
        "AR-P-05-VENUES": {"trader.adapters.binance", "sqlite3", "sqlalchemy", "alembic"},
        "AR-P-05-INV03": {"trader.execution", "trader.adapters.binance.trade_face"},
    }
    configured = _configured_contracts()
    for name, modules in expected.items():
        assert set(configured[name]["forbidden_modules"]) == modules, name
        assert configured[name]["allow_indirect_imports"] is False, name
    assert set(configured["AR-P-05-GUARD"]["source_modules"]) == {
        "trader.execution.guard",
        "trader.recon",
    }
    assert set(configured["AR-P-05-VENUES"]["source_modules"]) == {
        "trader.adapters.sim",
        "trader.adapters.paper",
    }
    assert set(configured["AR-P-05-INV03"]["source_modules"]) == {
        "trader.tools",
        "trader.agent",
        "trader.learn",
        "trader_dash",
        "trader_ctl",
        "trader_harness",
        "trader_shim",
    }
    assert configured["AR-P-05-TRADEFACE"]["as_packages"] is False


def test_the_exact_optional_contract_names_only_the_six_owned_future_leaves() -> None:
    assert {
        "trader.execution.dispatch",
        "trader.execution.emergency",
        "trader.execution.ejournal",
        "trader.execution.volatile",
        "trader.execution.guard",
        "trader.sys.control.emergency_mode",
    } == ExactOptionalSourcesForbiddenContract.OPTIONAL_SOURCES
    assert _configuration()["contract_types"] == [
        (
            "exact_optional_forbidden: "
            "tests.architecture.rules.exec_static.ExactOptionalSourcesForbiddenContract"
        )
    ]
    custom = {
        name
        for name, contract in _configured_contracts().items()
        if contract["type"] == "exact_optional_forbidden"
    }
    assert custom == {"AR-P-05-DISPATCH", "AR-P-05-GUARD"}


@pytest.mark.parametrize("source", ["trader.recon", "trader.execution.dispatch_typo"])
def test_a_missing_required_or_misspelled_source_still_raises_the_native_error(source: str) -> None:
    graph = ImportGraph()
    graph.add_module("trader")
    contract = ExactOptionalSourcesForbiddenContract(
        "negative",
        {},
        {
            "source_modules": [source],
            "forbidden_modules": ["trader.store"],
        },
    )
    with pytest.raises(ValueError, match="does not exist"):
        contract.check(graph, verbose=False)


def test_the_optional_source_contract_cannot_accept_a_wildcard() -> None:
    graph = ImportGraph()
    graph.add_module("trader")
    contract = ExactOptionalSourcesForbiddenContract(
        "negative",
        {},
        {
            "source_modules": ["trader.execution.*"],
            "forbidden_modules": ["trader.store"],
        },
    )
    with pytest.raises(InvalidContractOptions) as refused:
        contract.check(graph, verbose=False)
    assert refused.value.errors == {"source_modules": "wildcards are not optional sources"}


def test_phase_5_trade_face_frontier_covers_every_core_module_except_the_service() -> None:
    assert {"trader.sys.preflight", "trader.sys.marketcheck"} <= P5_TRADE_FACE_SOURCES
    assert "trader.sys.**" not in P5_TRADE_FACE_SOURCES
    assert "trader.**" not in P5_TRADE_FACE_SOURCES
    assert not any(
        _phase_5_pattern_covers("trader.sys.service.wiring", pattern)
        for pattern in P5_TRADE_FACE_SOURCES
    )
    assert not any(
        _phase_5_pattern_covers("trader.sys.service_extra.wiring", pattern)
        for pattern in P5_TRADE_FACE_SOURCES
    )
    paths = python_files("src/trader")
    assert paths
    for path in paths:
        parts = list(path.relative_to(PROJECT_ROOT / "src").with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        module = ".".join(parts)
        if module == "trader.sys.service" or module.startswith("trader.sys.service."):
            continue
        assert any(_phase_5_pattern_covers(module, pattern) for pattern in P5_TRADE_FACE_SOURCES), (
            module
        )


def test_internal_contract_modules_exist_or_are_exact_future_phase_5_targets() -> None:
    """Pinned2.15 silently skips absent FORBIDDEN modules; only declared future homes may do so."""
    assert {
        "trader.adapters.binance.trade_face",
        "trader.adapters.binance.trade_endpoints",
        "trader.adapters.binance.user_stream",
        "trader.adapters.binance.recon_reads",
        "trader.adapters.binance.license",
        "trader.execution.dispatch",
        "trader.execution.emergency",
        "trader.execution.ejournal",
        "trader.execution.volatile",
        "trader.execution.guard",
        "trader.execution.oms",
        "trader.sys.control.emergency_mode",
        "trader.admin.api",
    } == P5_FUTURE_MODULES
    for contract in CONTRACTS:
        for option in ("source_modules", "forbidden_modules"):
            for module in contract.options.get(option, frozenset()):
                if "*" in module or module.split(".", 1)[0] not in ROOT_PACKAGES:
                    continue
                path = PROJECT_ROOT / "src" / module.replace(".", "/")
                assert (
                    path.with_suffix(".py").is_file()
                    or (path / "__init__.py").is_file()
                    or module in P5_FUTURE_MODULES
                ), module


def test_phase_5_closes_only_its_owned_deferred_import_rows() -> None:
    pending = {row.rule_id for row in NOT_YET_ENFORCED}
    assert not {"EX-T06 / RC-14", "Guard never imports trader.risk", "INV-03 import path"} & pending
    assert {
        "private stream path / listenKey allow-list",
        "AR-R-01-ENG scope",
        "AR-R-01-IND scope",
        "AR-B-03 / AR-B-04 channels",
        "AR-SB-03 legacy holders",
    } <= pending


@pytest.mark.parametrize("module", ["emergency", "ejournal", "volatile", "emergency_mode"])
def test_each_future_dispatch_home_is_actually_guarded_by_the_native_linter(
    module: str, tmp_path: Path
) -> None:
    relative = f"trader/execution/{module}.py"
    files = {}
    if module == "emergency_mode":
        relative = "trader/sys/control/emergency_mode.py"
        files["trader/sys/control/__init__.py"] = ""
    files[relative] = "import trader.store\n"
    run = run_import_linter(build_fixture_project(tmp_path, files))
    assert run.broken() == {_contract_name("AR-P-05-DISPATCH")}, run.output
    assert run.returncode == 1


def test_phase_5_dispatch_indirect_path_is_not_a_direct_import_loophole(tmp_path: Path) -> None:
    files = {
        "trader/execution/dispatch.py": "import trader\n",
        "trader/__init__.py": "import trader.store\n",
    }
    run = run_import_linter(build_fixture_project(tmp_path, files))
    assert run.broken() == {_contract_name("AR-P-05-DISPATCH")}, run.output
    assert run.returncode == 1


@pytest.mark.parametrize(
    "module", ["trade_face", "trade_endpoints", "user_stream", "recon_reads", "license"]
)
def test_phase_5_each_private_face_is_closed_to_ctl(module: str, tmp_path: Path) -> None:
    files = {
        "trader/admin/ctl/leak.py": f"import trader.adapters.binance.{module}\n",
        f"trader/adapters/binance/{module}.py": "",
    }
    run = run_import_linter(build_fixture_project(tmp_path, files))
    assert run.broken() == {_contract_name("AR-P-05-TRADEFACE")}, run.output
    assert run.returncode == 1


def test_phase_5_service_can_compose_the_private_face_without_a_global_exemption(
    tmp_path: Path,
) -> None:
    files = {
        "trader/sys/service/__init__.py": "",
        "trader/sys/service/wiring.py": "import trader.adapters.binance.trade_face\n",
        "trader/adapters/binance/trade_face.py": "",
    }
    run = run_import_linter(build_fixture_project(tmp_path, files))
    assert run.returncode == 0, run.output
    assert run.broken() == set()


@pytest.mark.parametrize(
    "package", ["adapters", "admin", "execution", "sys/preflight", "sys/marketcheck"]
)
def test_phase_5_core_parent_initializers_cannot_import_a_private_face(
    package: str,
    tmp_path: Path,
) -> None:
    files = {
        f"trader/{package}/__init__.py": "import trader.adapters.binance.license\n",
        "trader/adapters/binance/license.py": "",
    }
    run = run_import_linter(build_fixture_project(tmp_path, files))
    expected = {_contract_name("AR-P-05-TRADEFACE")}
    if package == "execution":
        expected.add(_contract_name("AR-R-01-ENG"))
    assert run.broken() == expected, run.output
    assert run.returncode == 1


def test_native_fixture_uses_the_pinned_plugin_and_its_own_complete_product_mirror(
    tmp_path: Path,
) -> None:
    source = "import trader.store\n"
    project = build_fixture_project(tmp_path, {"trader/execution/dispatch.py": source})
    run = run_import_linter(project)
    assert run.broken() == {_contract_name("AR-P-05-DISPATCH")}, run.output
    records = [
        json.loads(line.removeprefix("LINTER-PROVENANCE "))
        for line in run.output.splitlines()
        if line.startswith("LINTER-PROVENANCE ")
    ]
    assert len(records) == 1, run.output
    proof = records[0]
    plugin = PROJECT_ROOT / "tests/architecture/rules/exec_static.py"
    assert proof["plugin"] == {
        "path": plugin.resolve().as_posix(),
        "sha256": hashlib.sha256(plugin.read_bytes()).hexdigest(),
    }
    assert proof["pythonpath"] == [str(project / "src"), str(PROJECT_ROOT)]
    assert set(proof["roots"]) == ROOT_PACKAGES
    for name, actual in proof["roots"].items():
        directory = project / "src" / name.replace(".", "/")
        init = directory / "__init__.py"
        assert init.is_file()
        assert not init.is_symlink()
        assert actual == {
            "origin": init.resolve().as_posix(),
            "sha256": hashlib.sha256(init.read_bytes()).hexdigest(),
            "locations": [directory.resolve().as_posix()],
        }, name
    producer = project / "src/trader/execution/dispatch.py"
    assert producer.is_file()
    assert not producer.is_symlink()
    assert producer.read_bytes() == source.encode("utf-8")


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


def _contract_name(contract_id: str) -> str:
    return next(spec.name for spec in CONTRACTS if spec.contract_id == contract_id)


@pytest.mark.parametrize(
    "source",
    [
        "import trader.adapters\n",
        "import trader.adapters.binance\n",
        "import trader.adapters.base\n",
    ],
    ids=["the adapters package", "the Binance adapter", "the adapter interface"],
)
def test_the_risk_engine_reaching_an_adapter_breaks_both_engine_contracts(
    source: str, tmp_path: Path
) -> None:
    """AR-R-01-ENG already forbade it; AR-P-04-RISK forbids it again (Phase 4 plan task R0)."""
    run = run_import_linter(build_fixture_project(tmp_path, {"trader/risk/leak.py": source}))
    assert run.broken() == {_contract_name("AR-R-01-ENG"), _contract_name("AR-P-04-RISK")}, (
        run.output
    )


def test_the_risk_engine_reaching_a_core_package_through_a_third_module_breaks_its_contract(
    tmp_path: Path,
) -> None:
    """allow_indirect_imports is false, and that is not only a pinned option: the risk engine
    imports the root package ``trader``, which no contract forbids to it, and the root package
    imports trader.config. Only the indirect chain risk -> trader -> trader.config is a breach."""
    files = {
        "trader/risk/leak.py": "import trader\n",
        "trader/__init__.py": "import trader.config\n",
    }
    run = run_import_linter(build_fixture_project(tmp_path, files))
    assert run.broken() == {_contract_name("AR-P-04-RISK")}, run.output


def test_the_risk_contract_forbids_every_other_core_package_of_the_layout() -> None:
    """Every first-level package of trader (tests/unit/scaffold/test_layout.py) but trader.risk,
    and every satellite, is forbidden to trader.risk (Phase 4 plan task R0)."""
    core = {
        name
        for name in EXPECTED_PACKAGES
        if name.startswith("trader.") and name.count(".") == 1 and name != RISK_PACKAGE
    }
    satellites = {"trader_harness", "trader_shim", "trader_ctl", "trader_dash", "trader_lab"}
    assert len(core) == 13
    spec = next(spec for spec in CONTRACTS if spec.contract_id == "AR-P-04-RISK")
    assert spec.options["forbidden_modules"] == frozenset(core | satellites)
    assert spec.options["source_modules"] == frozenset({RISK_PACKAGE})
    assert spec.scalars["allow_indirect_imports"] is False
