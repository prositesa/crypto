"""Source discovery, parsing, name resolution and the Violation record shared by every rule."""

import ast
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]

SRC_ROOT = PROJECT_ROOT / "src"
# Directories that hold project code. `_wf`, `.cache`, `.venv`, `docs` and `deps` are never scanned.
CODE_ROOTS = ("src", "tests", "scripts", "tools")
_PRUNED_PARTS = frozenset({"__pycache__", ".venv", ".cache", "_wf"})


@dataclass(frozen=True, slots=True, order=True)
class Violation:
    """One finding of a static rule: where it is, which rule, and what exactly was seen."""

    path: str
    line: int
    rule: str
    detail: str

    def render(self) -> str:
        """One line for an assertion message."""
        return f"{self.path}:{self.line} [{self.rule}] {self.detail}"


Scanner = Callable[[ast.Module, str], list[Violation]]


def python_files(*roots: str, base: Path = PROJECT_ROOT) -> list[Path]:
    """Every ``*.py`` file below the named roots of ``base``, sorted, caches pruned."""
    found: list[Path] = []
    for root in roots:
        top = base / root
        if top.is_dir():
            found.extend(
                path
                for path in top.rglob("*.py")
                if _PRUNED_PARTS.isdisjoint(path.relative_to(base).parts)
            )
    return sorted(found)


def label_of(path: Path, base: Path = PROJECT_ROOT) -> str:
    """The posix path of ``path`` relative to ``base``, the stable name used in findings."""
    return path.relative_to(base).as_posix()


def parse_source(source: str | bytes, label: str) -> ast.Module:
    """Parse one module. Bytes honour a PEP 263 declaration; the default is UTF-8."""
    return ast.parse(source, filename=label)


def scan_files(
    scanner: Scanner,
    files: Iterable[Path],
    base: Path = PROJECT_ROOT,
    exempt: frozenset[str] = frozenset(),
) -> list[Violation]:
    """Run ``scanner`` over ``files``; a file whose label is in ``exempt`` is skipped."""
    findings: list[Violation] = []
    for path in files:
        label = label_of(path, base)
        if label in exempt:
            continue
        findings.extend(scanner(parse_source(path.read_bytes(), label), label))
    return sorted(findings)


def scan_text(scanner: Scanner, source: str, label: str = "snippet.py") -> list[Violation]:
    """Run ``scanner`` over a source string (the violating and clean snippets of the unit tests)."""
    return scanner(parse_source(source, label), label)


def rules_of(findings: Iterable[Violation]) -> set[str]:
    """The distinct rule ids in ``findings``."""
    return {finding.rule for finding in findings}


def docstring_node(tree: ast.Module) -> ast.Constant | None:
    """The module docstring expression constant, if there is one."""
    if (
        tree.body
        and isinstance(tree.body[0], ast.Expr)
        and isinstance(tree.body[0].value, ast.Constant)
        and isinstance(tree.body[0].value.value, str)
    ):
        return tree.body[0].value
    return None


class Resolver:
    """Flow-insensitive map from the names a module binds by import to their dotted origin.

    ``import a.b as x`` binds ``x`` to ``a.b``; ``from a.b import c as d`` binds ``d`` to
    ``a.b.c``; ``import a.b`` binds ``a`` to ``a``. A name that was not imported resolves to
    itself, so builtins such as ``open`` keep their name. Relative imports are ignored: ruff bans
    them (TID252) and they cannot leave their top-level package.
    """

    def __init__(self, tree: ast.AST) -> None:
        """Collect the import bindings anywhere in ``tree`` (function-local ones included)."""
        self._aliases: dict[str, str] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    self._aliases[alias.asname or top] = alias.name if alias.asname else top
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                for alias in node.names:
                    if alias.name != "*":
                        self._aliases[alias.asname or alias.name] = f"{node.module}.{alias.name}"

    def qualified(self, node: ast.expr) -> str | None:
        """The dotted name ``node`` stands for, or None if it is not a plain name chain."""
        if isinstance(node, ast.Name):
            return self._aliases.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            base = self.qualified(node.value)
            return None if base is None else f"{base}.{node.attr}"
        return None


def keyword_names(call: ast.Call) -> set[str]:
    """The keyword-argument names of ``call`` (``**kwargs`` expansion has no name)."""
    return {keyword.arg for keyword in call.keywords if keyword.arg is not None}


def argument(call: ast.Call, position: int | None, name: str) -> ast.expr | None:
    """The expression passed as ``name`` (by keyword) or at ``position`` (positionally)."""
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    if position is not None and position < len(call.args):
        candidate = call.args[position]
        if not isinstance(candidate, ast.Starred):
            return candidate
    return None


def has_star_expansion(call: ast.Call) -> bool:
    """True if ``call`` passes ``*args`` or ``**kwargs``, so arguments cannot be counted."""
    return any(isinstance(arg, ast.Starred) for arg in call.args) or any(
        keyword.arg is None for keyword in call.keywords
    )
