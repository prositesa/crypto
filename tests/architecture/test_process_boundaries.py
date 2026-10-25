"""Boundary test, part 2: the process boundaries read straight from the syntax trees.

``import-linter`` (test_import_contracts.py) judges the import graph it builds. This module
re-derives the same boundaries from ``ast`` with its own code, and adds what the graph tool
cannot say: that every third-party import of a process lies in that process's lock closure
(DEPLOYMENT_DESKTOP.md section 2: one hash-pinned lock per process, the shim environment small).
Two implementations that agree are harder to fool than one.

Trust boundaries asserted (ARCHITECTURE section 2 and AR-R-01, SECURITY sections 3 and 4):

* ``shim``, ``harness``, ``ctl``, ``dash``, ``lab`` import ``trader_domain`` and third-party
  packages only, never ``trader`` and never each other;
* ``trader_domain`` (L0) imports no other project package;
* nobody imports a library that is not installed in that process's environment;
* at run time, importing a satellite loads neither the core nor a database library nor a
  credential library.

The domain and each satellite are also judged on their own (IMP-1, IMP-2 and their IMP-3), so a
whole-tree failure cannot mask a breach of an individual process boundary. The AR-D-01 boundary
of L0 has an independent pin that fails by itself, alongside the import-linter contract AR-D-01-L0.
This separation does not depend on any known failure or a platform-specific ledger.
"""

import subprocess
import sys

import pytest

from tests.architecture.rules.imports import (
    BASE_LOCK_GROUP,
    DOMAIN,
    LOCK_GROUP_OF,
    PROJECT_PACKAGES,
    SATELLITES,
    collect_imports,
    installed_distributions,
    lock_closure,
    owner_package,
    scan_process_boundary,
)
from tests.architecture.rules.sources import SRC_ROOT, label_of, parse_source, python_files
from tests.conftest import PROJECT_ROOT

SOURCE_FILES = python_files("src")
CLOCK_MODULE = SRC_ROOT / "trader_domain" / "clock.py"

# Modules whose presence in sys.modules after `import <satellite>` is a boundary breach.
FORBIDDEN_AT_RUNTIME = (
    "sqlalchemy",
    "alembic",
    "apsw",
    "win32cred",
    "win32crypt",
    "keyring",
    "cryptography.hazmat.primitives.ciphers",
)
# The safe box (.cache/si-design/PLAN.md task SI0) has its own lock without the base set.
SAFEBOX = "trader_safebox"


def test_every_source_file_belongs_to_a_known_process() -> None:
    owners = {owner_package(path) for path in SOURCE_FILES}
    assert owners <= set(PROJECT_PACKAGES)
    assert set(LOCK_GROUP_OF) == set(PROJECT_PACKAGES)


def test_the_source_tree_is_not_empty() -> None:
    assert len(SOURCE_FILES) >= len(PROJECT_PACKAGES)
    assert CLOCK_MODULE in SOURCE_FILES


def test_the_import_collector_reads_real_code() -> None:
    tree = parse_source(CLOCK_MODULE.read_bytes(), label_of(CLOCK_MODULE))
    imports, unanalysable = collect_imports(tree)
    assert {"time", "datetime", "typing"} <= {ref.module for ref in imports}
    assert unanalysable == []


@pytest.mark.parametrize("package", [name for name in PROJECT_PACKAGES if name != SAFEBOX])
def test_every_process_has_a_lock_closure(package: str) -> None:
    closure = lock_closure(LOCK_GROUP_OF[package])
    assert "pydantic" in closure, "every process imports trader_domain, which needs pydantic"


def test_the_safe_box_closure_is_its_four_packages_and_nothing_else() -> None:
    """The safe box imports no trader_domain (AR-SB-01), so its venv holds no pydantic: exactly
    cryptography with cffi and pycparser, and websockets (si-design 4.3, task SI0)."""
    assert lock_closure(LOCK_GROUP_OF[SAFEBOX]) == {
        "cffi",
        "cryptography",
        "pycparser",
        "websockets",
    }


def test_the_base_closure_is_the_pydantic_set_and_nothing_else() -> None:
    """`ctl` stands in for the base set; if it ever gains a dependency this test must say so."""
    assert lock_closure(BASE_LOCK_GROUP) == {
        "annotated-types",
        "pydantic",
        "pydantic-core",
        "typing-extensions",
        "typing-inspection",
    }


def test_the_shim_closure_has_no_database_array_or_exchange_library() -> None:
    shim = lock_closure(LOCK_GROUP_OF["trader_shim"])
    assert not shim & {"sqlalchemy", "alembic", "numpy", "fastapi", "websockets"}


def test_every_import_respects_the_process_boundaries() -> None:
    distributions = installed_distributions()
    closures = {package: lock_closure(group) for package, group in LOCK_GROUP_OF.items()}
    findings = []
    for path in SOURCE_FILES:
        package = owner_package(path)
        label = label_of(path)
        tree = parse_source(path.read_bytes(), label)
        findings += scan_process_boundary(tree, label, package, closures[package], distributions)
    assert [finding.render() for finding in findings] == []


@pytest.mark.parametrize("package", [DOMAIN, *SATELLITES])
def test_the_domain_and_each_satellite_keep_their_boundary_on_their_own(package: str) -> None:
    distributions = installed_distributions()
    closure = lock_closure(LOCK_GROUP_OF[package])
    files = [path for path in SOURCE_FILES if owner_package(path) == package]
    assert files
    findings = []
    for path in files:
        label = label_of(path)
        tree = parse_source(path.read_bytes(), label)
        findings += scan_process_boundary(tree, label, package, closure, distributions)
    assert [finding.render() for finding in findings] == []


def _modules_loaded_by(package: str) -> set[str]:
    """Names in ``sys.modules`` after importing ``package`` in a fresh isolated interpreter."""
    code = (
        "import importlib, sys\n"
        f"importlib.import_module({package!r})\n"
        "print('\\n'.join(sorted(sys.modules)))\n"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=PROJECT_ROOT,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return set(done.stdout.split())


@pytest.mark.parametrize("package", SATELLITES)
def test_importing_a_satellite_loads_no_core_no_peer_no_database_no_credential_library(
    package: str,
) -> None:
    loaded = _modules_loaded_by(package)
    peers = set(SATELLITES) - {package}
    assert not {name for name in loaded if name.split(".")[0] in {"trader", *peers}}
    assert not _forbidden_runtime_modules(loaded)


def test_importing_the_domain_loads_no_other_project_package() -> None:
    loaded = _modules_loaded_by(DOMAIN)
    others = set(PROJECT_PACKAGES) - {DOMAIN}
    assert not {name for name in loaded if name.split(".")[0] in others}
    assert not _forbidden_runtime_modules(loaded)


def _forbidden_runtime_modules(loaded: set[str]) -> set[str]:
    return {
        name
        for name in loaded
        if any(name == prefix or name.startswith(f"{prefix}.") for prefix in FORBIDDEN_AT_RUNTIME)
    }


def test_runtime_bans_match_dotted_children_without_confusing_near_prefixes() -> None:
    assert _forbidden_runtime_modules(
        {
            "win32cred",
            "win32crypt.child",
            "cryptography.hazmat.primitives.ciphers",
            "cryptography.hazmat.primitives.ciphers.aead",
        }
    ) == {
        "win32cred",
        "win32crypt.child",
        "cryptography.hazmat.primitives.ciphers",
        "cryptography.hazmat.primitives.ciphers.aead",
    }
    assert (
        _forbidden_runtime_modules(
            {
                "cryptography.hazmat.primitives.ciphers_near",
                "win32credential",
                "trader_domain",
            }
        )
        == set()
    )
