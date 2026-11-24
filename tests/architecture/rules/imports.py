"""Import extraction and the process boundaries of ARCHITECTURE.md AR-R-01 / GLOSSARY.md 1.1.

This is a second, independent implementation of the import boundary: ``import-linter`` reads the
contracts of pyproject.toml, this module reads the syntax tree. Both must agree on the real tree;
a bug in one does not silently disable the other.

Rules:
    IMP-1  a satellite process (harness, shim, ctl, dash, lab) imports a project package other
           than ``trader_domain`` and itself (AR-R-01)
    IMP-2  ``trader_domain`` (L0) imports another project package (AR-D-01)
    IMP-3  a third-party import is not in the dependency closure of the process (the shim
           "runs in a smaller environment", AR-R-01 / RT-R03; one lock file per group,
           DEPLOYMENT_DESKTOP.md section 2)
    IMP-4  an import whose name cannot be determined statically (``importlib.import_module(x)``)
"""

import ast
import importlib.metadata
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from tests.architecture.rules.sources import (
    SRC_ROOT,
    Resolver,
    Violation,
)
from tests.conftest import PROJECT_ROOT

LOCK_DIRECTORY = PROJECT_ROOT / "deps" / "locks"
PROJECT_PACKAGES = (
    "trader_domain",
    "trader",
    "trader_harness",
    "trader_shim",
    "trader_ctl",
    "trader_dash",
    "trader_lab",
    "trader_safebox",
)
SATELLITES = ("trader_harness", "trader_shim", "trader_ctl", "trader_dash", "trader_lab")
DOMAIN = "trader_domain"
CORE = "trader"
DYNAMIC_IMPORTERS = frozenset({"importlib.import_module", "__import__", "importlib.__import__"})

# The base set (every process imports trader_domain, which validates with Pydantic) has no lock
# file of its own: `ctl` has no extra dependencies, so its lock file is exactly the base closure.
BASE_LOCK_GROUP = "ctl"
# Process package -> the lock group that is installed in that process's environment.
LOCK_GROUP_OF = {
    DOMAIN: BASE_LOCK_GROUP,
    CORE: "core",
    "trader_harness": "harness",
    "trader_shim": "shim",
    "trader_ctl": "ctl",
    "trader_dash": "dash",
    "trader_lab": "lab",
    # The safe box runs from its own venv (si-design 4.3): the stdlib plus cryptography (with cffi
    # and pycparser) and websockets, rows copied from requirements.lock by task SI0. No pydantic.
    "trader_safebox": "safebox",
}
# The domain is imported by every process, so its third-party imports must lie in the base set
# AND in every group; checking it against the base closure is the strictest form.

_PIN_LINE = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)==")
_NAME_SEPARATORS = re.compile(r"[-_.]+")


@dataclass(frozen=True, slots=True)
class ImportRef:
    """One import found in a module: the dotted module name as written, and where."""

    module: str
    line: int
    candidate: bool = False  # `from a import b`: `a.b` may be a submodule or just a name


def normalize_distribution(name: str) -> str:
    """PEP 503 normalised distribution name."""
    return _NAME_SEPARATORS.sub("-", name).lower()


def collect_imports(tree: ast.Module) -> tuple[list[ImportRef], list[int]]:
    """Every absolute import in ``tree``, plus the lines of imports that cannot be analysed.

    ``from a.b import c`` yields both ``a.b`` and ``a.b.c`` (``c`` may be a submodule). A call of
    ``importlib.import_module("x")`` or ``__import__("x")`` with a literal yields ``x``; with
    anything else its line is returned among the unanalysable ones.
    """
    resolver = Resolver(tree)
    imports: list[ImportRef] = []
    unanalysable: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(ImportRef(alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imports.append(ImportRef(node.module, node.lineno))
            imports.extend(
                ImportRef(f"{node.module}.{alias.name}", node.lineno, candidate=True)
                for alias in node.names
                if alias.name != "*"
            )
        elif isinstance(node, ast.Call) and resolver.qualified(node.func) in DYNAMIC_IMPORTERS:
            first = node.args[0] if node.args else None
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                imports.append(ImportRef(first.value, node.lineno))
            else:
                unanalysable.append(node.lineno)
    return imports, unanalysable


def top_level(module: str) -> str:
    """The first dotted component of ``module``."""
    return module.split(".", 1)[0]


def owner_package(path: Path) -> str:
    """The top-level package a file under ``src/`` belongs to."""
    return path.relative_to(SRC_ROOT).parts[0]


def lock_closure(group: str, lock_directory: Path = LOCK_DIRECTORY) -> frozenset[str]:
    """Normalised distribution names pinned in ``deps/locks/<group>.lock``."""
    text = (lock_directory / f"{group}.lock").read_text(encoding="utf-8")
    names = {
        normalize_distribution(match["name"])
        for line in text.splitlines()
        if (match := _PIN_LINE.match(line))
    }
    return frozenset(names)


def installed_distributions() -> dict[str, frozenset[str]]:
    """Top-level import name -> normalised distribution names that provide it."""
    return {
        name: frozenset(normalize_distribution(dist) for dist in dists)
        for name, dists in importlib.metadata.packages_distributions().items()
    }


def is_stdlib(module: str) -> bool:
    """True if the top-level name of ``module`` is a standard library module."""
    return top_level(module) in sys.stdlib_module_names


def _module_typing_guard_names(tree: ast.Module) -> frozenset[str]:
    """Resolve only a single module-level typing binding, not another scope's alias."""
    bindings: list[tuple[str, ast.stmt, bool]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            bindings.extend(
                (alias.asname or alias.name.split(".", 1)[0], node, alias.name == "typing")
                for alias in node.names
            )
        elif isinstance(node, ast.ImportFrom):
            if any(alias.name == "*" for alias in node.names):
                return frozenset()
            bindings.extend(
                (
                    alias.asname or alias.name,
                    node,
                    node.level == 0 and node.module == "typing" and alias.name == "TYPE_CHECKING",
                )
                for alias in node.names
            )
    counts = Counter(name for name, _node, _canonical in bindings)
    return frozenset(
        name
        for name, node, canonical in bindings
        if canonical and node in tree.body and counts[name] == 1
    )


def _type_checking_stub_lines(tree: ast.Module) -> set[int]:
    """Only _typeshed imports under an unrebound typing.TYPE_CHECKING guard are static."""
    if any(
        isinstance(node, ast.Attribute)
        and node.attr == "TYPE_CHECKING"
        and isinstance(node.ctx, ast.Store | ast.Del)
        for node in ast.walk(tree)
    ):
        return set()
    resolver = Resolver(tree)
    module_typing = _module_typing_guard_names(tree)
    rebound = {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }
    rebound.update(node.arg for node in ast.walk(tree) if isinstance(node, ast.arg))
    rebound.update(
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
    )
    rebound.update(
        node.name
        for node in ast.walk(tree)
        if isinstance(
            node,
            ast.ExceptHandler
            | ast.MatchAs
            | ast.MatchStar
            | ast.TypeVar
            | ast.ParamSpec
            | ast.TypeVarTuple,
        )
        and node.name is not None
    )
    rebound.update(
        node.rest
        for node in ast.walk(tree)
        if isinstance(node, ast.MatchMapping) and node.rest is not None
    )
    result: set[int] = set()
    for guard in ast.walk(tree):
        if (
            not isinstance(guard, ast.If)
            or resolver.qualified(guard.test) != "typing.TYPE_CHECKING"
        ):
            continue
        root = guard.test
        while isinstance(root, ast.Attribute):
            root = root.value
        if not isinstance(root, ast.Name) or root.id in rebound or root.id not in module_typing:
            continue
        for statement in guard.body:
            for node in ast.walk(statement):
                if (
                    isinstance(node, ast.ImportFrom)
                    and node.level == 0
                    and node.module == "_typeshed"
                ) or (
                    isinstance(node, ast.Import)
                    and all(alias.name == "_typeshed" for alias in node.names)
                ):
                    result.add(node.lineno)
    return result


def scan_process_boundary(
    tree: ast.Module,
    label: str,
    package: str,
    closure: frozenset[str],
    distributions: dict[str, frozenset[str]],
) -> list[Violation]:
    """Check one module of ``package`` against its process boundary and dependency closure."""
    imports, unanalysable = collect_imports(tree)
    static_stubs = _type_checking_stub_lines(tree)
    findings = [
        Violation(label, line, "IMP-4", "import name is not a literal") for line in unanalysable
    ]
    for ref in imports:
        top = top_level(ref.module)
        if ref.candidate or top == package or is_stdlib(top):
            continue
        if top in PROJECT_PACKAGES:
            findings.extend(_project_edge(package, top, ref, label))
            continue
        if top == "_typeshed" and ref.line in static_stubs:
            continue
        providers = distributions.get(top)
        if not providers:
            findings.append(
                Violation(label, ref.line, "IMP-3", f"{top}: no installed distribution provides it")
            )
        elif providers.isdisjoint(closure):
            findings.append(
                Violation(
                    label,
                    ref.line,
                    "IMP-3",
                    f"{top} ({', '.join(sorted(providers))}) not in the lock closure of {package}",
                )
            )
    return sorted(set(findings))


def _project_edge(package: str, imported: str, ref: ImportRef, label: str) -> list[Violation]:
    if package == DOMAIN:
        return [Violation(label, ref.line, "IMP-2", f"trader_domain imports {ref.module}")]
    if package in SATELLITES and imported != DOMAIN:
        return [Violation(label, ref.line, "IMP-1", f"{package} imports {ref.module}")]
    return []
