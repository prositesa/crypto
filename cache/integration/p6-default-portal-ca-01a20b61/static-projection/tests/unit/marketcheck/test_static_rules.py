"""Static rules of the market check package (Phase 3, task T15).

The package consumes what the hub shows. It imports the layers below it and the hub, never the
adapters or the ctl (the composition root hands the runtime in), never a key, a Vault or a socket;
its checks are synchronous and pure, and only the runner waits (through the injected waiter).
"""

import ast
import dataclasses
import inspect
import pkgutil
from pathlib import Path
from types import ModuleType
from typing import Final

import pytest

import trader.admin.ctl.marketcheck as package
from tests.unit.marketcheck.support import healthy_facts
from trader.admin.ctl.marketcheck import (
    checks,
    checks_data,
    checks_hub,
    checks_listing,
    checks_streams,
    common,
    facts,
    gather,
    report,
    runner,
)

PACKAGE_DIR: Final = Path(package.__file__).resolve().parent
MODULES: Final = sorted(PACKAGE_DIR.glob("*.py"))
PURE: Final = ("common", "facts", "gather", "checks", "checks_data", "checks_hub")
PURE_WITH_LISTING: Final = (*PURE, "checks_listing", "checks_streams", "report")
ALLOWED_ROOTS: Final = frozenset(
    {
        "collections",
        "dataclasses",
        "decimal",
        "enum",
        "functools",
        "itertools",
        "math",
        "types",
        "typing",
        "trader",
        "trader_domain",
    }
)
ASYNC_OR_IO: Final = frozenset(
    {"asyncio", "time", "socket", "ssl", "os", "sys", "subprocess", "threading", "datetime"}
)
FORBIDDEN_PREFIXES: Final = (
    "trader.adapters",
    "trader.admin",
    "trader.config",
    "trader.store",
    "trader.vault",
    "websockets",
    "httpx",
    "httpx2",
    "win32cred",
    "keyring",
)


def imported_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            names.add(node.module)
    return names


def module_named(name: str) -> ModuleType:
    return {
        "common": common,
        "facts": facts,
        "gather": gather,
        "checks": checks,
        "checks_data": checks_data,
        "checks_hub": checks_hub,
        "checks_listing": checks_listing,
        "checks_streams": checks_streams,
        "report": report,
        "runner": runner,
    }[name]


def test_the_package_has_the_modules_of_the_task() -> None:
    names = {path.stem for path in MODULES}
    assert names >= {"__init__", "facts", "checks", "report", "runner"}
    assert names == {info.name for info in pkgutil.iter_modules([str(PACKAGE_DIR)])} | {"__init__"}


@pytest.mark.parametrize("path", MODULES, ids=lambda path: path.stem)
def test_every_module_names_its_owner_document_and_its_phase(path: Path) -> None:
    doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8")))
    assert doc
    assert "Owner document:" in doc
    assert "Filled in: Phase 3" in doc


@pytest.mark.parametrize("path", MODULES, ids=lambda path: path.stem)
def test_a_module_never_imports_the_adapters_the_ctl_the_registry_a_key_or_a_socket(
    path: Path,
) -> None:
    for name in imported_names(path):
        assert not name.startswith(FORBIDDEN_PREFIXES) or _diagnostic_dependency(name), (
            f"{path.stem} imports {name}"
        )
        assert name.split(".")[0] in ALLOWED_ROOTS, f"{path.stem} imports {name}"


@pytest.mark.parametrize("name", PURE_WITH_LISTING)
def test_the_checks_the_facts_and_the_report_are_synchronous_and_read_no_clock(name: str) -> None:
    path = PACKAGE_DIR / f"{name}.py"
    assert not (imported_names(path) & {"asyncio", "time", "datetime", "socket", "ssl", "os"})
    source = path.read_text(encoding="utf-8")
    assert "async def" not in source
    assert "await " not in source
    assert "monotonic_ns" not in source
    assert "now_utc_ns" not in source


def test_only_the_runner_waits_and_it_waits_through_the_injected_waiter() -> None:
    source = (PACKAGE_DIR / "runner.py").read_text(encoding="utf-8")
    assert "asyncio.sleep" not in source
    assert "time.sleep" not in source
    assert "waiter.wait_until" in source
    assert imported_names(PACKAGE_DIR / "runner.py") & ASYNC_OR_IO == set()


def test_no_check_function_is_a_coroutine() -> None:
    for module in (checks, checks_data, checks_hub, checks_listing, checks_streams, report):
        for name, function in inspect.getmembers(module, inspect.isfunction):
            if function.__module__ == module.__name__:
                assert not inspect.iscoroutinefunction(function), f"{module.__name__}.{name}"


def test_the_package_prints_nothing_and_holds_no_module_level_mutable_state() -> None:
    for path in MODULES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id != "print", path.stem
        for node in tree.body:
            if isinstance(node, ast.Assign | ast.AnnAssign):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(isinstance(item, ast.Name) and item.id == "__all__" for item in targets):
                    continue
                assert not isinstance(node.value, ast.List | ast.Dict | ast.Set), path.stem


def test_the_facts_are_immutable() -> None:
    run = healthy_facts()
    with pytest.raises(dataclasses.FrozenInstanceError):
        run.ready = False  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        run.connections[0].frames = 0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        run.connections[0].cells[0].frames = 0  # type: ignore[misc]


def test_the_package_exports_what_the_ctl_will_use() -> None:
    assert set(package.__all__) >= {
        "CheckPlan",
        "CheckRuntime",
        "MarketFacts",
        "all_checks",
        "collect_market_facts",
        "evaluate_market_check",
        "run_market_check",
    }
    for name in package.__all__:
        assert hasattr(package, name)


def code_words(path: Path) -> set[str]:
    """Names, attributes and string literals of the code of a module (docstrings left out)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    words: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            words.add(node.id.lower())
        elif isinstance(node, ast.Attribute):
            words.add(node.attr.lower())
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings
        ):
            words.add(node.value.lower())
    return words


def test_the_package_asks_for_public_data_only_and_knows_no_key_no_vault_no_private_route() -> None:
    forbidden = {"vault", "windowsvault", "apikey", "secret", "password", "signature", "listenkey"}
    for path in MODULES:
        words = code_words(path)
        assert not words & forbidden, (path.stem, words & forbidden)
        assert not any("/private" in word or "userdatastream" in word for word in words)


def _diagnostic_dependency(name: str) -> bool:
    """Only the two former Sys diagnostics owners, never arbitrary Admin code."""
    return any(
        name == prefix or name.startswith(prefix + ".")
        for prefix in ("trader.admin.ctl.marketcheck", "trader.admin.ctl.preflight")
    )


@pytest.mark.parametrize(
    "name",
    [
        "trader.admin",
        "trader.admin.ctl",
        "trader.admin.vault",
        "trader.admin.ctl.market_real_wiring",
        "trader.admin.ctl.marketcheck_evil",
        "trader.admin.ctl.preflight_extra",
    ],
)
def test_diagnostic_relocation_never_opens_other_admin_imports(name: str) -> None:
    assert name.startswith(FORBIDDEN_PREFIXES)
    assert not _diagnostic_dependency(name)


@pytest.mark.parametrize(
    "name",
    ["trader.admin.ctl.marketcheck.common", "trader.admin.ctl.preflight.model"],
)
def test_diagnostic_relocation_recognizes_the_exact_previous_dependencies(name: str) -> None:
    assert _diagnostic_dependency(name)
