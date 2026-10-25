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

import json
import tomllib
from pathlib import Path
from typing import Any

import pytest

from tests.architecture.rules.contracts import (
    CONTRACTS,
    NOT_YET_ENFORCED,
    RISK_PACKAGE,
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
from importlinter.domain.contract import InvalidContractOptions

from tests.architecture.rules.sources import python_files
from tests.architecture.rules.vault_crypto import (
    PrimitiveScanError,
    VaultPrimitiveImportContract,
    scan_primitive_imports,
    scan_primitive_packages,
)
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
        "AR-B-01-VAULT-PRIMITIVES",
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


# Linux L6/L7: separate dotted primitive rule; the original Win32 graph rule stays exact.
PRIMITIVE_CONTRACT_ID = "AR-B-01-VAULT-PRIMITIVES"
PRIMITIVE_PREFIXES = frozenset(
    {"cryptography.hazmat.primitives.ciphers", "cryptography.hazmat.primitives.kdf"}
)
PRIMITIVE_PLUGIN = "tests.architecture.rules.vault_crypto"


def test_the_primitive_contract_has_exact_scope_and_a_supported_registered_plugin() -> None:
    config = _configuration()
    assert config["contract_types"] == [
        "vault_primitive_imports: tests.architecture.rules.vault_crypto.VaultPrimitiveImportContract"
    ]
    contract = _configured_contracts()[PRIMITIVE_CONTRACT_ID]
    assert contract["type"] == "vault_primitive_imports"
    assert set(contract["source_modules"]) == {
        "trader.config", "trader.store", "trader.bus", "trader.sys", "trader.marketdata",
        "trader.intel", "trader.risk", "trader.execution", "trader.recon", "trader.adapters",
        "trader.agent", "trader.tools", "trader.learn",
    }
    assert set(contract["forbidden_modules"]) == {
        "cryptography.hazmat.primitives.ciphers", "cryptography.hazmat.primitives.kdf"
    }
    assert "ignore_imports" not in contract
    assert "allow_indirect_imports" not in contract


def _origin_line(run: LinterRun, prefix: str) -> dict[str, str]:
    lines = [line.removeprefix(prefix) for line in run.output.splitlines() if line.startswith(prefix)]
    assert len(lines) == 1, run.output
    value = json.loads(lines[0])
    assert type(value) is dict
    assert all(type(key) is str and type(path) is str for key, path in value.items())
    return value


def test_the_real_linter_loads_the_primitive_plugin_from_this_repository(
    real_tree_run: LinterRun,
) -> None:
    origins = _origin_line(real_tree_run, "IMPORT_LINTER_ORIGINS ")
    assert set(origins) == ROOT_PACKAGES | {PRIMITIVE_PLUGIN}
    assert Path(origins[PRIMITIVE_PLUGIN]) == (
        PROJECT_ROOT / "tests/architecture/rules/vault_crypto.py"
    ).resolve()
    for name in ROOT_PACKAGES:
        assert Path(origins[name]) == (PROJECT_ROOT / "src" / name / "__init__.py").resolve()


def test_the_fixture_uses_regular_local_roots_and_its_actual_producer(tmp_path: Path) -> None:
    relative = "trader/adapters/base/vault_primitive_leak.py"
    project = build_fixture_project(
        tmp_path, {relative: "from cryptography.hazmat.primitives.kdf.hkdf import HKDF\n"}
    )
    run = run_import_linter(project)
    origins = _origin_line(run, "IMPORT_LINTER_ORIGINS ")
    assert set(origins) == ROOT_PACKAGES | {PRIMITIVE_PLUGIN}
    for name in ROOT_PACKAGES:
        expected = (tmp_path / "src" / name / "__init__.py").resolve()
        assert expected.is_file()
        assert Path(origins[name]) == expected
    assert Path(origins[PRIMITIVE_PLUGIN]) == (
        PROJECT_ROOT / "tests/architecture/rules/vault_crypto.py"
    ).resolve()
    assert _origin_line(run, "IMPORT_LINTER_SOURCES ") == {
        "trader.adapters.base.vault_primitive_leak": str((tmp_path / "src" / relative).resolve())
    }
    assert run.broken() == {_contract_name(PRIMITIVE_CONTRACT_ID)}, run.output
    assert run.returncode == 1


@pytest.mark.parametrize(
    "text",
    [
        "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n",
        "from cryptography.hazmat.primitives.kdf.hkdf import HKDF\n",
    ],
    ids=["AEAD", "HKDF"],
)
def test_each_primitive_import_independently_breaks_only_its_contract(
    text: str, tmp_path: Path
) -> None:
    run = run_import_linter(
        build_fixture_project(tmp_path, {"trader/adapters/base/primitive.py": text})
    )
    assert run.broken() == {_contract_name(PRIMITIVE_CONTRACT_ID)}, run.output
    assert set(run.verdicts) == {spec.name for spec in CONTRACTS}, run.output
    assert run.returncode == 1


@pytest.mark.parametrize("module", ["win32cred", "win32crypt"])
def test_each_original_windows_import_still_breaks_only_the_native_vault_contract(
    module: str, tmp_path: Path
) -> None:
    run = run_import_linter(
        build_fixture_project(tmp_path, {"trader/adapters/base/credential.py": f"import {module}\n"})
    )
    assert run.broken() == {_contract_name("AR-B-01-VAULT")}, run.output
    assert run.returncode == 1


@pytest.mark.parametrize("module", ["ciphers_extra", "kdf_extra"])
def test_a_near_prefix_is_not_a_forbidden_primitive(module: str, tmp_path: Path) -> None:
    run = run_import_linter(
        build_fixture_project(
            tmp_path,
            {"trader/adapters/base/near.py": f"import cryptography.hazmat.primitives.{module}\n"},
        )
    )
    assert run.returncode == 0, run.output
    assert run.broken() == set()
    assert set(run.verdicts.values()) == {KEPT}


@pytest.mark.parametrize("module", ["ciphers.aead", "kdf.hkdf"])
def test_the_primitive_contract_does_not_forbid_the_owned_admin_vault(
    module: str, tmp_path: Path
) -> None:
    run = run_import_linter(
        build_fixture_project(
            tmp_path,
            {"trader/admin/vault/owned.py": f"import cryptography.hazmat.primitives.{module}\n"},
        )
    )
    assert run.returncode == 0, run.output
    assert run.broken() == set()


def test_the_legacy_signer_is_not_caught_by_a_broader_crypto_root_ban(tmp_path: Path) -> None:
    run = run_import_linter(
        build_fixture_project(
            tmp_path,
            {"trader/adapters/base/transport/signing.py": (
                "from cryptography.hazmat.primitives.asymmetric import ed25519\n"
            )},
        )
    )
    assert run.returncode == 0, run.output
    assert run.broken() == set()


def test_the_primitive_scan_includes_a_configured_package_initializer(tmp_path: Path) -> None:
    run = run_import_linter(
        build_fixture_project(
            tmp_path,
            {"trader/adapters/__init__.py": (
                "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n"
            )},
        )
    )
    assert run.broken() == {_contract_name(PRIMITIVE_CONTRACT_ID)}, run.output
    assert run.returncode == 1


@pytest.mark.parametrize(
    "text",
    [
        "import cryptography.hazmat.primitives.ciphers as cipher\n",
        "import cryptography.hazmat.primitives.kdf.hkdf as derive\n",
        "from cryptography.hazmat.primitives import ciphers as cipher\n",
        "from cryptography.hazmat.primitives import kdf as derive\n",
        "if False:\n    from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n",
        "def delayed():\n    from cryptography.hazmat.primitives.kdf.hkdf import HKDF\n",
    ],
    ids=["import-cipher", "import-kdf", "from-cipher", "from-kdf", "conditional", "function"],
)
def test_the_primitive_ast_rule_catches_alias_members_and_deferred_imports(text: str) -> None:
    rows = scan_primitive_imports(text, label="fixture.py", forbidden_modules=PRIMITIVE_PREFIXES)
    assert rows
    assert all(row.path == "fixture.py" and row.line > 0 for row in rows)
    assert any(
        row.module == prefix or row.module.startswith(prefix + ".")
        for row in rows for prefix in PRIMITIVE_PREFIXES
    )


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("source_modules", []),
        ("source_modules", ["trader.*"]),
        ("source_modules", ["trader..adapters"]),
        ("forbidden_modules", []),
        ("forbidden_modules", ["cryptography.hazmat.**"]),
        ("forbidden_modules", ["cryptography.hazmat..kdf"]),
    ],
)
def test_the_primitive_contract_refuses_empty_or_nonliteral_configuration(
    option: str, value: Any
) -> None:
    options = {
        "source_modules": ["trader.adapters"],
        "forbidden_modules": sorted(PRIMITIVE_PREFIXES),
    }
    options[option] = value
    with pytest.raises(InvalidContractOptions):
        VaultPrimitiveImportContract("invalid configuration", {}, options)


@pytest.mark.parametrize("option", ["source_modules", "forbidden_modules"])
def test_the_primitive_contract_requires_both_configured_lists(option: str) -> None:
    options = {
        "source_modules": ["trader.adapters"],
        "forbidden_modules": sorted(PRIMITIVE_PREFIXES),
    }
    del options[option]
    with pytest.raises(InvalidContractOptions):
        VaultPrimitiveImportContract("missing configuration", {}, options)


@pytest.mark.parametrize("missing", ["src", "package", "initializer"])
def test_the_primitive_scan_cannot_keep_a_missing_source(tmp_path: Path, missing: str) -> None:
    if missing != "src":
        (tmp_path / "src").mkdir()
    if missing == "initializer":
        (tmp_path / "src/trader/adapters").mkdir(parents=True)
    with pytest.raises(PrimitiveScanError, match="missing"):
        scan_primitive_packages(
            tmp_path,
            source_modules=("trader.adapters",),
            forbidden_modules=PRIMITIVE_PREFIXES,
        )


def test_the_primitive_scan_refuses_malformed_source_instead_of_reporting_kept() -> None:
    with pytest.raises(PrimitiveScanError, match="cannot parse"):
        scan_primitive_imports("def broken(:", label="bad.py", forbidden_modules=PRIMITIVE_PREFIXES)


def test_a_fixture_without_a_configured_regular_root_cannot_fall_back_to_real_source(
    tmp_path: Path,
) -> None:
    project = build_fixture_project(tmp_path, {})
    (project / "src/trader/__init__.py").unlink()
    run = run_import_linter(project)
    assert run.returncode != 0, run.output
    assert "fixture package origin mismatch: trader" in run.output
    assert run.verdicts == {}
