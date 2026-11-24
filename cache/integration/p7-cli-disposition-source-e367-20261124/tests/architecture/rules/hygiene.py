"""Rule family HYG: no import-time side effects, no mutable global state, no silenced code rules.

Code rules (Step 1b): "No import-time side effects, no mutable global state, no magic numbers
(named constants with a cited document id, or configuration keys)". ruff holds the magic-number
rule (``PLR2004``) and the clock and encoding rules, but a ``# noqa`` silences ruff, so the
suppression of those particular rules in ``src/`` is itself a finding here.

Rules:
    HYG-1  a module-level statement that does work at import time (a call statement, a loop, a
           ``with``, an augmented assignment, a ``raise``). A bare string or ``...`` is not work
           (attribute docstrings).
    HYG-2  mutable global state: a module-level name bound to an empty container or to a
           container constructor call (a cache, a registry in the making), or to any container
           that a function later mutates (``append``, ``update``, item assignment, ...). A
           non-empty table that nothing mutates is a constant and is accepted; make it a
           ``MappingProxyType``, a tuple or a frozenset if it must be provably read-only.
    HYG-3  a ``global`` statement
    HYG-4  a ``# noqa`` that silences a code rule (blanket, clock, encoding, magic number)
"""

import ast
import io
import re
import tokenize

from tests.architecture.rules.sources import Resolver, Violation

MUTABLE_CONSTRUCTORS = frozenset(
    {
        "list", "dict", "set", "bytearray", "collections.deque", "collections.defaultdict",
        "collections.OrderedDict", "collections.Counter", "collections.ChainMap", "deque",
        "defaultdict", "OrderedDict", "Counter",
    }
)  # fmt: skip
MUTABLE_DISPLAYS = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
EXEMPT_MODULE_NAMES = frozenset({"__all__"})
MUTATING_METHODS = frozenset(
    {
        "append", "extend", "insert", "add", "update", "setdefault", "pop", "popitem", "clear",
        "remove", "discard", "sort", "reverse", "appendleft", "extendleft", "popleft",
    }
)  # fmt: skip
# Rules that carry a Step 1b code rule; suppressing one of them in src/ is a finding.
PROTECTED_CODES = re.compile(r"^(TID251|PLW1514|PLR2004|DTZ\d+)$")
_NOQA = re.compile(r"#\s*noqa\b(?::\s*(?P<codes>[A-Za-z0-9_, ]+))?", re.IGNORECASE)
_CODE_SEPARATOR = re.compile(r"[,\s]+")
_WORK_STATEMENTS = (
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.With,
    ast.AsyncWith,
    ast.AugAssign,
    ast.Delete,
    ast.Raise,
    ast.Assert,
    ast.Match,
)


def _is_main_guard(test: ast.expr) -> bool:
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.comparators) == 1
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


def _is_container_display(value: ast.expr) -> bool:
    return isinstance(value, MUTABLE_DISPLAYS)


def _is_empty_or_constructed(value: ast.expr | None, resolver: Resolver) -> bool:
    """An empty container display, or a call of a container constructor."""
    if value is None:
        return False
    if isinstance(value, ast.List | ast.Set) and not value.elts:
        return True
    if isinstance(value, ast.Dict) and not value.keys:
        return True
    if isinstance(value, ast.ListComp | ast.DictComp | ast.SetComp):
        return True
    return isinstance(value, ast.Call) and resolver.qualified(value.func) in MUTABLE_CONSTRUCTORS


def _bound_names(node: ast.Assign | ast.AnnAssign) -> list[str]:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return [target.id for target in targets if isinstance(target, ast.Name)]


def _module_containers(statements: list[ast.stmt], resolver: Resolver) -> dict[str, ast.stmt]:
    """Module-level names bound to a mutable container display or constructor call."""
    found: dict[str, ast.stmt] = {}
    for node in statements:
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            mutable = _is_container_display(node.value) or _is_empty_or_constructed(
                node.value, resolver
            )
            if mutable:
                found.update(
                    {name: node for name in _bound_names(node) if name not in EXEMPT_MODULE_NAMES}
                )
        elif isinstance(node, ast.If):
            found.update(_module_containers(node.body + node.orelse, resolver))
        elif isinstance(node, ast.Try):
            found.update(_module_containers(node.body + node.orelse + node.finalbody, resolver))
    return found


def _locally_bound(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    args = function.args
    names = {a.arg for a in [*args.posonlyargs, *args.args, *args.kwonlyargs]}
    names.update(a.arg for a in (args.vararg, args.kwarg) if a is not None)
    declared_global: set[str] = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.Global):
            declared_global.update(node.names)
    return names - declared_global


def _mutated_names(tree: ast.Module, containers: set[str]) -> dict[str, int]:
    """Names of ``containers`` that some function mutates, with the line of the first mutation."""
    mutated: dict[str, int] = {}
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        candidates = containers - _locally_bound(function)
        for node in ast.walk(function):
            hit = _mutated_name(node)
            if hit is not None and hit[0] in candidates:
                mutated.setdefault(hit[0], hit[1])
    return mutated


def _mutated_name(node: ast.AST) -> tuple[str, int] | None:
    """The module-level name that ``node`` mutates in place, and the line, if it is one."""
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in MUTATING_METHODS
        and isinstance(node.func.value, ast.Name)
    ):
        return node.func.value.id, node.lineno
    if isinstance(node, ast.Assign | ast.Delete):
        targets = node.targets
    elif isinstance(node, ast.AugAssign | ast.AnnAssign):
        targets = [node.target]
    else:
        return None
    for target in targets:
        if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
            return target.value.id, node.lineno
    return None


def _statement_findings(
    statements: list[ast.stmt], resolver: Resolver, label: str
) -> list[Violation]:
    findings: list[Violation] = []
    for node in statements:
        if isinstance(node, ast.Expr):
            if not isinstance(node.value, ast.Constant):
                findings.append(Violation(label, node.lineno, "HYG-1", "statement runs at import"))
        elif isinstance(node, _WORK_STATEMENTS):
            findings.append(
                Violation(label, node.lineno, "HYG-1", f"{type(node).__name__} at module level")
            )
        elif isinstance(node, ast.If):
            if not _is_main_guard(node.test):
                findings += _statement_findings(node.body, resolver, label)
                findings += _statement_findings(node.orelse, resolver, label)
        elif isinstance(node, ast.Try):
            for block in (node.body, node.orelse, node.finalbody, *(h.body for h in node.handlers)):
                findings += _statement_findings(block, resolver, label)
    return findings


def scan_import_time_state(tree: ast.Module, label: str) -> list[Violation]:
    """Flag import-time work, mutable global state and ``global`` statements in ``tree``."""
    resolver = Resolver(tree)
    findings = _statement_findings(tree.body, resolver, label)
    containers = _module_containers(tree.body, resolver)
    mutated = _mutated_names(tree, set(containers))
    for name, node in containers.items():
        value = node.value if isinstance(node, ast.Assign | ast.AnnAssign) else None
        if _is_empty_or_constructed(value, resolver):
            findings.append(Violation(label, node.lineno, "HYG-2", f"mutable global {name}"))
        elif name in mutated:
            findings.append(
                Violation(label, mutated[name], "HYG-2", f"module-level {name} is mutated")
            )
    findings.extend(
        Violation(label, node.lineno, "HYG-3", f"global {', '.join(node.names)}")
        for node in ast.walk(tree)
        if isinstance(node, ast.Global)
    )
    return sorted(findings)


def scan_suppressions(source: str, label: str) -> list[Violation]:
    """Flag ``# noqa`` comments that silence a code rule (HYG-4)."""
    findings: list[Violation] = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        match = _NOQA.search(token.string)
        if match is None:
            continue
        codes = match["codes"]
        if codes is None:
            findings.append(Violation(label, token.start[0], "HYG-4", "blanket noqa"))
            continue
        findings.extend(
            Violation(label, token.start[0], "HYG-4", f"noqa {code}")
            for code in _CODE_SEPARATOR.split(codes.strip())
            if PROTECTED_CODES.match(code.upper())
        )
    return sorted(findings)
