"""Static rules of the hub package (tasks T10 to T14): what it may import, what it may not call.

The import contracts (AR-D-08-MD, AR-D-06-WS) and the scope tripwires are the teeth; these tests
state the same rules for the files of the package as it is, so that a module that drifts fails
here with a name. The core modules (settings, state, universe, health and the pure logic of the
connection supervisor: link, subscriptions, rotation, ingest; the order books: book_sync, resync,
topcheck; the verdict publisher of task T13; the candle store and its packed series of task T14)
are synchronous: only the feeds, the loop monitor, the supervisor, the snapshot scheduler, the
session of the hub, the history bootstrap and the candle keeper use ``asyncio`` (the other
asynchronous modules of task T13, the reconciler, the refreshers, the clock keeper and the metered
REST port, only define coroutines).
"""

import ast
from pathlib import Path
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT

PACKAGE: Final = PROJECT_ROOT / "src" / "trader" / "marketdata"
MODULES: Final = sorted(path for path in PACKAGE.glob("*.py") if path.name != "__init__.py")
CORE: Final = (
    "settings",
    "state",
    "universe",
    "health",
    "link",
    "subscriptions",
    "rotation",
    "ingest",
    "book_sync",
    "resync",
    "topcheck",
    "publisher",
    "candle_series",
    "candle_store",
)
ASYNC_MODULES: Final = frozenset(
    {
        "feeds",
        "loopmon",
        "supervisor",
        "snapshots",
        "session",
        "history",
        "candle_keeper",
        "trade_display_owner",
    }
)
ALLOWED_ROOTS: Final = frozenset(
    {
        "array",
        "asyncio",
        "bisect",
        "collections",
        "dataclasses",
        "decimal",
        "enum",
        "heapq",
        "types",
        "typing",
        "math",
        "pydantic",
        "trader",
        "trader_domain",
    }
)
FORBIDDEN_PREFIXES: Final = (
    "trader.adapters",
    "trader.admin",
    "trader.config",
    "trader.store",
    "trader.sys",
    "websockets",
    "socket",
    "ssl",
    "httpx2",
    "time",
    "datetime",
    "random",
    "os",
    "sys",
    "subprocess",
)


def trees() -> dict[str, ast.Module]:
    return {path.stem: ast.parse(path.read_text(encoding="utf-8")) for path in MODULES}


def imported_names(tree: ast.Module) -> list[str]:
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            names.append(node.module)
    return names


def test_the_modules_of_task_t10_exist() -> None:
    names = {path.stem for path in MODULES}
    assert names >= {"settings", "state", "universe", "feeds", "health", "loopmon"}


def test_the_modules_of_task_t11_exist() -> None:
    names = {path.stem for path in MODULES}
    assert names >= {"link", "subscriptions", "rotation", "ingest", "supervisor"}


def test_the_modules_of_task_t12_exist() -> None:
    names = {path.stem for path in MODULES}
    assert names >= {"book_sync", "snapshots", "resync", "topcheck"}


def test_the_modules_of_task_t13_exist() -> None:
    names = {path.stem for path in MODULES}
    assert names >= {
        "session",
        "reconcile",
        "clock_sync",
        "publisher",
        "events",
        "refresh",
        "restmeter",
    }


def test_the_modules_of_task_t14_exist() -> None:
    names = {path.stem for path in MODULES}
    assert names >= {"candle_series", "candle_store", "history", "candle_keeper"}


@pytest.mark.parametrize("path", MODULES, ids=lambda path: path.stem)
def test_every_module_names_its_owner_document_and_its_phase(path: Path) -> None:
    doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8")))
    assert doc
    assert "Owner document:" in doc
    if path.stem in {"native_events", "paper_capture"}:
        phase = "Phase 10"
    elif path.stem in {"trade_display", "trade_display_owner"}:
        phase = "Phase 6"
    else:
        phase = "Phase 3"
    assert f"Filled in: {phase}" in doc


@pytest.mark.parametrize("path", MODULES, ids=lambda path: path.stem)
def test_a_module_imports_only_the_standard_library_pydantic_and_the_layers_below(
    path: Path,
) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for name in imported_names(tree):
        assert name.split(".")[0] in ALLOWED_ROOTS, f"{path.stem} imports {name}"
        assert not name.startswith(FORBIDDEN_PREFIXES), f"{path.stem} imports {name}"
        if name.startswith("trader."):
            assert name.startswith("trader.marketdata"), f"{path.stem} imports {name}"


def test_the_hub_never_imports_the_adapters_the_ctl_or_the_registry() -> None:
    every = {name for tree in trees().values() for name in imported_names(tree)}
    assert not any(name.startswith("trader.adapters") for name in every)
    assert not any(name.startswith("trader.admin") for name in every)
    assert not any(name.startswith("trader.config") for name in every)


@pytest.mark.parametrize("name", CORE)
def test_the_core_modules_are_synchronous(name: str) -> None:
    tree = trees()[name]
    assert "asyncio" not in imported_names(tree)
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.AsyncFunctionDef)]


def test_only_the_asynchronous_modules_use_asyncio() -> None:
    users = {name for name, tree in trees().items() if "asyncio" in imported_names(tree)}
    assert users <= ASYNC_MODULES


def test_nothing_sleeps_and_nothing_reads_the_host_clock() -> None:
    banned = {"sleep", "time", "time_ns", "monotonic", "now", "utcnow", "today"}
    for name, tree in trees().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                called = (
                    node.func.attr
                    if isinstance(node.func, ast.Attribute)
                    else getattr(node.func, "id", "")
                )
                assert called not in banned, f"{name} calls {called}"


def test_the_clock_is_read_only_through_the_injected_clock() -> None:
    for name, tree in trees().items():
        for node in ast.walk(tree):
            is_read = (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "monotonic_ns"
            )
            if is_read:
                assert isinstance(node, ast.Call)
                assert isinstance(node.func, ast.Attribute)
                owner = node.func.value
                assert isinstance(owner, ast.Attribute), f"{name}: a bare monotonic_ns call"
                if name == "trade_display_owner":
                    # TradeDisplayParts.clock is the typed injected Clock port, not a host clock.
                    assert ast.unparse(owner) == "self._parts.clock"
                else:
                    assert owner.attr == "_clock", f"{name}: {ast.dump(owner)}"


def test_the_waiter_is_the_only_way_a_loop_waits() -> None:
    source = (PACKAGE / "loopmon.py").read_text(encoding="utf-8")
    assert "await self._waiter.wait_until(" in source


def test_every_public_class_and_function_has_a_docstring() -> None:
    missing: list[str] = []
    for name, tree in trees().items():
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            private = node.name.startswith("_") and not node.name.startswith("__")
            if not private and ast.get_docstring(node) is None:
                missing.append(f"{name}.{node.name}")
    assert missing == []
