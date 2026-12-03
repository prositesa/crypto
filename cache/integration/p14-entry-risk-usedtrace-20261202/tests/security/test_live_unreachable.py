"""P5 E16 LG-5: the static rules that keep LIVE unreachable before Phase 19 and authority
in memory (C-36, C-37, D-15, RC-14, RC-E01).

- live_authorized is set true only in sys/control/authority.py and is never persisted;
- AuthorityState takes no Store; authority imports no store or SQL driver;
- emergency mode and the procedures never open core.db (no store import, no SQL driver, no
  core.db literal) and reach no durable service (AR-P-05-DISPATCH);
- the GO LIVE package has exactly eight items and one builder;
- the software live lock is closed for every phase set missing any of rows 1..19;
- the new control modules carry zero exec-static and scope-law findings.
"""

import ast
import inspect
import itertools
from pathlib import Path

import pytest

from tests.architecture.rules.exec_static import scan_exec_boundaries, scan_exec_controls
from tests.architecture.rules.scope import scan_scope_law
from tests.architecture.rules.sources import label_of, parse_source, python_files
from tests.conftest import PROJECT_ROOT
from trader.config import keys
from trader.config.phase_gate import live_lock_open
from trader.sys.control import golive_package
from trader.sys.control.authority import AuthorityState

SRC = PROJECT_ROOT / "src"
CONTROL = SRC / "trader/sys/control"
AUTHORITY = CONTROL / "authority.py"
NO_DB_MODULES = (CONTROL / "emergency_mode.py", SRC / "trader/execution/emergency.py")
E16_MODULES = (*sorted(CONTROL.glob("*.py")), SRC / "trader/execution/emergency.py")
FORBIDDEN_FOR_NO_DB = ("trader.store", "sqlite3", "trader.risk", "trader.recon", "trader.bus")


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _imports(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def _docstrings(tree: ast.Module) -> set[int]:
    found: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                found.add(id(body[0].value))
    return found


def _sets_true(node: ast.AST) -> bool:
    if not isinstance(node, ast.Assign | ast.AnnAssign) or node.value is None:
        return False
    if not isinstance(node.value, ast.Constant) or node.value.value is not True:
        return False
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    for target in targets:
        name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
        if name in {"live_authorized", "_live_authorized"}:
            return True
    return False


def test_only_authority_sets_live_authorized_true() -> None:
    offenders = [
        label_of(path)
        for path in python_files("src")
        if path != AUTHORITY and any(_sets_true(node) for node in ast.walk(_tree(path)))
    ]
    assert offenders == []
    assert any(_sets_true(node) for node in ast.walk(_tree(AUTHORITY)))


def _persisted_live_flags(tree: ast.Module) -> list[int]:
    """Literal payload writes in the two authority-to-durable audit producers.

    RAM attributes and reads remain allowed. This is a syntactic tripwire, not a
    proof against computed keys or arbitrary interprocedural aliasing.
    """
    flags = {"live_authorized", "_live_authorized"}
    found: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            if any(isinstance(key, ast.Constant) and key.value in flags for key in node.keys):
                found.append(node.lineno)
        elif isinstance(node, ast.Call) and (
            (isinstance(node.func, ast.Name) and node.func.id == "dict")
            or (isinstance(node.func, ast.Attribute) and node.func.attr == "update")
        ):
            if any(keyword.arg in flags for keyword in node.keywords):
                found.append(node.lineno)
        elif (
            isinstance(node, ast.Subscript)
            and isinstance(node.ctx, ast.Store)
            and isinstance(node.slice, ast.Constant)
            and node.slice.value in flags
        ):
            found.append(node.lineno)
    return found


def test_live_authorized_is_never_persisted() -> None:
    store = SRC / "trader/store"
    for path in sorted(store.rglob("*")):
        if path.suffix in {".sql", ".py"}:
            assert "live_authorized" not in path.read_text(encoding="utf-8"), path
    for path in CONTROL.glob("*.py"):
        assert not any(n.startswith("trader.store") for n in _imports(_tree(path))), path
    for path in (AUTHORITY, SRC / "trader/sys/service/admin_wiring.py"):
        assert _persisted_live_flags(_tree(path)) == [], path


def test_authority_state_takes_no_store_and_imports_no_store() -> None:
    parameters = set(inspect.signature(AuthorityState.__init__).parameters)
    assert parameters == {"self", "audit", "fallback", "clock"}
    imported = _imports(_tree(AUTHORITY))
    assert not any(name.startswith(("trader.store", "sqlite3")) for name in imported)


@pytest.mark.parametrize("path", NO_DB_MODULES, ids=lambda path: path.name)
def test_emergency_mode_and_procedures_never_open_core_db(path: Path) -> None:
    tree = _tree(path)
    imported = _imports(tree)
    assert not any(name.startswith(FORBIDDEN_FOR_NO_DB) for name in imported), imported
    docstrings = _docstrings(tree)
    literals = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    ]
    assert not [text for text in literals if "core.db" in text or ".db" in text]


def test_the_package_has_exactly_eight_items_and_one_builder() -> None:
    assert len(golive_package.GOLIVE_ITEMS) == 8
    assert len(set(golive_package.GOLIVE_ITEMS)) == 8
    builders = [
        label_of(path)
        for path in python_files("src")
        for node in ast.walk(_tree(path))
        if isinstance(node, ast.FunctionDef) and node.name == "build_golive_package"
    ]
    assert builders == ["src/trader/sys/control/golive_package.py"]


def test_the_software_live_lock_is_closed_without_every_row_1_to_19() -> None:
    assert keys.LIVE_LOCK_PHASE == 19
    everything = tuple(range(1, 20))
    for missing in range(1, 20):
        assert live_lock_open(tuple(p for p in everything if p != missing), 19) is False
    for size in range(19):
        assert live_lock_open(tuple(range(1, size + 1)), 19) is False
    for smaller in range(19):
        assert live_lock_open(everything, smaller) is False
    for pair in itertools.combinations(range(1, 20), 2):
        assert live_lock_open(tuple(p for p in everything if p not in pair), 19) is False


@pytest.mark.parametrize("path", E16_MODULES, ids=lambda path: path.name)
def test_e16_modules_have_no_static_or_scope_findings(path: Path) -> None:
    label = label_of(path)
    tree = parse_source(path.read_bytes(), label)
    findings = [
        *scan_exec_controls(tree, label),
        *scan_exec_boundaries(tree, label),
        *scan_scope_law(tree, label),
    ]
    assert findings == [], "\n".join(row.render() for row in findings)
