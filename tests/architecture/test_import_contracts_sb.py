"""Boundary test, the safe-box contracts (.cache/si-design/PLAN.md C28, 4.9 TW3, task SI0).

tests/architecture/test_import_contracts.py proves, for every contract of
tests/architecture/rules/contracts.py, that its options are the documented ones and that its own
fixture breaks it alone. This file adds what is particular to AR-SB-01, AR-SB-02 and AR-SB-03:
the doors each one closes (directly and through a third module), and that the sources of AR-SB-03
together with its one documented legacy holder (the Core vault retired at P6R-08) cover every
package of the tree, so a new package cannot escape the rule unnoticed.
"""

import ast
from pathlib import Path

import pytest

from tests.architecture.rules.contracts import (
    CONTRACTS,
    LEGACY_SIGNING_HOLDERS,
    NOT_YET_ENFORCED,
    SAFEBOX_PACKAGE,
    SB03_SOURCES,
    SIGNING_AND_MAIL_LIBRARIES,
    TRADER_PACKAGES,
)
from tests.architecture.rules.imports import PROJECT_PACKAGES, collect_imports
from tests.architecture.rules.linter import build_fixture_project, run_import_linter
from tests.architecture.rules.sources import SRC_ROOT

SB01 = "AR-SB-01"
SB02 = "AR-SB-02"
SB03 = "AR-SB-03"
# Packages that are neither a source of AR-SB-03 nor a legacy holder, because they contain one:
# their OWN modules (not their sub-packages) are checked by the AST test below.
CONTAINERS = frozenset({"trader", "trader.adapters", "trader.adapters.base", "trader.admin"})


def _name(contract_id: str) -> str:
    return next(spec.name for spec in CONTRACTS if spec.contract_id == contract_id)


def _packages() -> set[str]:
    return {
        init.parent.relative_to(SRC_ROOT).as_posix().replace("/", ".")
        for init in SRC_ROOT.rglob("__init__.py")
        if "__pycache__" not in init.parts
    }


def _within(name: str, roots: frozenset[str]) -> bool:
    return any(name == root or name.startswith(f"{root}.") for root in roots)


def test_the_safe_box_is_a_project_package_and_the_rest_are_trader_packages() -> None:
    assert SAFEBOX_PACKAGE in PROJECT_PACKAGES
    assert set(PROJECT_PACKAGES) - {SAFEBOX_PACKAGE} == TRADER_PACKAGES
    assert {"cryptography", "smtplib"} == SIGNING_AND_MAIL_LIBRARIES


def test_every_package_is_a_source_of_ar_sb_03_a_legacy_holder_or_a_container() -> None:
    unbound = {
        name
        for name in _packages()
        if not _within(name, SB03_SOURCES | LEGACY_SIGNING_HOLDERS | {SAFEBOX_PACKAGE})
    }
    assert unbound == CONTAINERS


def test_the_own_modules_of_the_containers_import_no_signing_or_mail_library() -> None:
    findings: list[str] = []
    for container in sorted(CONTAINERS):
        directory = SRC_ROOT / container.replace(".", "/")
        for path in sorted(directory.glob("*.py")):
            imports, _ = collect_imports(ast.parse(path.read_bytes(), filename=str(path)))
            findings += [
                f"{path.relative_to(SRC_ROOT).as_posix()}:{ref.line} {ref.module}"
                for ref in imports
                if ref.module.split(".", 1)[0] in SIGNING_AND_MAIL_LIBRARIES
            ]
    assert findings == []


def test_the_legacy_holders_really_hold_cryptography_and_are_deferred() -> None:
    """The exemption is not vacuous: each holder imports cryptography today, and the deferral
    names the phase that moves it (Phase 5)."""
    for holder in sorted(LEGACY_SIGNING_HOLDERS):
        directory = SRC_ROOT / holder.replace(".", "/")
        modules = {
            ref.module.split(".", 1)[0]
            for path in directory.rglob("*.py")
            for ref in collect_imports(ast.parse(path.read_bytes(), filename=str(path)))[0]
        }
        assert "cryptography" in modules, holder
    deferred = next(item for item in NOT_YET_ENFORCED if item.rule_id == "AR-SB-03 legacy holders")
    assert "Phase 5" in deferred.owning_phase


# (case, files relative to src/, the contracts that must break, and only them)
DOORS: list[tuple[str, dict[str, str], set[str]]] = [
    (
        "the safe box imports the domain",
        {"trader_safebox/leak.py": "import trader_domain\n"},
        {SB01},
    ),
    (
        "the safe box imports the dashboard",
        {"trader_safebox/leak.py": "import trader_dash\n"},
        {SB01},
    ),
    (
        "the safe box imports a core package by from-import",
        {"trader_safebox/leak.py": "from trader.risk import engine\n"},
        {SB01},
    ),
    (
        "the domain imports the safe box",
        {"trader_domain/leak.py": "import trader_safebox\n"},
        {SB02, "AR-D-01-L0"},
    ),
    (
        "the dashboard imports the safe box",
        {"trader_dash/leak.py": "import trader_safebox.codes\n"},
        {SB02},
    ),
    (
        "the risk engine reaches the safe box through a third module",
        {
            "trader/bus/leak.py": "import trader_safebox.wire\n",
            "trader/execution/leak.py": "import trader.bus.leak\n",
        },
        {SB02},
    ),
    ("the domain sends mail", {"trader_domain/leak.py": "import smtplib\n"}, {SB03}),
    (
        "the risk engine seals",
        {"trader/risk/leak.py": "from cryptography.hazmat.primitives.ciphers import aead\n"},
        {SB03, "AR-B-01-VAULT-PRIMITIVES"},
    ),
    ("the Bybit adapter signs", {"trader/adapters/bybit/leak.py": "import cryptography\n"}, {SB03}),
    ("the observability helpers sign", {"trader/obs/leak.py": "import cryptography\n"}, {SB03}),
    (
        "the observability helpers seal",
        {"trader/obs/leak.py": "from cryptography.hazmat.primitives.ciphers import aead\n"},
        {SB03, "AR-B-01-VAULT-PRIMITIVES"},
    ),
    ("the ctl commands send mail", {"trader/admin/ctl/leak.py": "import smtplib\n"}, {SB03}),
]


@pytest.mark.parametrize(
    ("files", "broken"), [case[1:] for case in DOORS], ids=[case[0] for case in DOORS]
)
def test_each_door_breaks_exactly_the_safe_box_contracts_that_close_it(
    files: dict[str, str], broken: set[str], tmp_path: Path
) -> None:
    run = run_import_linter(build_fixture_project(tmp_path, files))
    assert run.broken() == {_name(contract_id) for contract_id in broken}, run.output
    assert run.returncode == 1


def test_the_safe_box_itself_may_sign_and_mail(tmp_path: Path) -> None:
    """AR-SB-03 binds everything outside the safe box, never the safe box itself."""
    files = {"trader_safebox/leak.py": "import smtplib\nimport cryptography\n"}
    run = run_import_linter(build_fixture_project(tmp_path, files))
    assert run.broken() == set(), run.output
