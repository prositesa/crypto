"""IMP rules: import extraction and the process boundary check, on synthetic modules."""

from pathlib import Path

import pytest

from tests.architecture.rules.imports import (
    collect_imports,
    lock_closure,
    normalize_distribution,
    scan_process_boundary,
    top_level,
)
from tests.architecture.rules.sources import parse_source, rules_of

SHIM_CLOSURE = frozenset({"pydantic", "pydantic-core", "mcp", "pywin32"})
DISTRIBUTIONS = {
    "pydantic": frozenset({"pydantic"}),
    "pydantic_core": frozenset({"pydantic-core"}),
    "mcp": frozenset({"mcp"}),
    "numpy": frozenset({"numpy"}),
    "sqlalchemy": frozenset({"sqlalchemy"}),
    "win32cred": frozenset({"pywin32"}),
}


def _scan(source: str, package: str, closure: frozenset[str] = SHIM_CLOSURE) -> set[str]:
    tree = parse_source(source, "snippet.py")
    return rules_of(scan_process_boundary(tree, "snippet.py", package, closure, DISTRIBUTIONS))


@pytest.mark.parametrize(
    ("source", "package", "rules"),
    [
        ("import trader\n", "trader_shim", {"IMP-1"}),
        ("from trader.store import Store\n", "trader_dash", {"IMP-1"}),
        ("import trader_lab\n", "trader_dash", {"IMP-1"}),
        ("from trader_harness import x\n", "trader_shim", {"IMP-1"}),
        ("import trader\n", "trader_domain", {"IMP-2"}),
        ("from trader_shim import x\n", "trader_domain", {"IMP-2"}),
        ("import numpy\n", "trader_shim", {"IMP-3"}),
        ("from sqlalchemy import select\n", "trader_shim", {"IMP-3"}),
        ("import not_installed\n", "trader_shim", {"IMP-3"}),
        ("def f():\n    import numpy\n", "trader_shim", {"IMP-3"}),
        ("import importlib\nimportlib.import_module(name)\n", "trader_shim", {"IMP-4"}),
        ("__import__(name)\n", "trader_shim", {"IMP-4"}),
        ("import importlib\nimportlib.import_module('trader')\n", "trader_shim", {"IMP-1"}),
    ],
)
def test_violating_module_is_flagged(source: str, package: str, rules: set[str]) -> None:
    assert _scan(source, package) == rules


@pytest.mark.parametrize(
    ("source", "package"),
    [
        ("import os\nimport sys\nfrom pathlib import Path\n", "trader_shim"),
        ("from trader_domain.clock import Clock\n", "trader_shim"),
        ("import trader_domain\n", "trader_dash"),
        ("import pydantic\nfrom pydantic_core import ValidationError\n", "trader_shim"),
        ("import mcp\n", "trader_shim"),
        ("import trader_shim.sub\nfrom trader_shim import x\n", "trader_shim"),
        ("import trader_domain.clock\n", "trader_domain"),
        ("import trader_domain\nimport trader.store\n", "trader"),
        ("from trader_domain import clock\n", "trader"),
        ("import importlib\nimportlib.import_module('json')\n", "trader_shim"),
        ("from . import sibling\n", "trader_shim"),
    ],
)
def test_clean_module_is_not_flagged(source: str, package: str) -> None:
    assert _scan(source, package) == set()


def test_core_is_not_restricted_among_project_packages() -> None:
    """The documents restrict the satellites and the domain, not the core (AR-R-01)."""
    assert _scan("import trader_harness\n", "trader") == set()


def test_collect_imports_reports_module_lines_and_submodule_candidates() -> None:
    tree = parse_source(
        "import a.b\nfrom c.d import e as f, g\nimport importlib\nimportlib.import_module('h')\n",
        "snippet.py",
    )
    imports, unanalysable = collect_imports(tree)
    assert unanalysable == []
    primary = {(ref.module, ref.line) for ref in imports if not ref.candidate}
    candidates = {ref.module for ref in imports if ref.candidate}
    assert primary == {("a.b", 1), ("c.d", 2), ("importlib", 3), ("h", 4)}
    assert candidates == {"c.d.e", "c.d.g"}


def test_collect_imports_ignores_star_imports_for_candidates_and_relative_imports() -> None:
    tree = parse_source("from a import *\nfrom . import b\nfrom .c import d\n", "snippet.py")
    imports, _ = collect_imports(tree)
    assert {ref.module for ref in imports} == {"a"}


def test_collect_imports_flags_every_unreadable_dynamic_import() -> None:
    tree = parse_source(
        "import importlib\nimportlib.import_module(x)\n__import__(y)\nimportlib.import_module()\n",
        "snippet.py",
    )
    assert collect_imports(tree)[1] == [2, 3, 4]


def test_top_level_and_normalisation() -> None:
    assert top_level("a.b.c") == "a"
    assert top_level("a") == "a"
    assert normalize_distribution("Typing_Extensions") == "typing-extensions"
    assert normalize_distribution("pydantic.core") == "pydantic-core"


def test_lock_closure_reads_pinned_names_only(tmp_path: Path) -> None:
    (tmp_path / "demo.lock").write_text(
        "# comment\n"
        "--only-binary=:all:\n"
        "annotated-types==0.8.0 \\\n"
        "    --hash=sha256:" + "0" * 64 + "\n"
        "# pydantic_core-2.50.0-cp314-cp314-win_amd64.whl\n"
        "Pydantic_Core==2.50.0 \\\n"
        "    --hash=sha256:" + "1" * 64 + "\n",
        encoding="utf-8",
    )
    assert lock_closure("demo", tmp_path) == {"annotated-types", "pydantic-core"}
