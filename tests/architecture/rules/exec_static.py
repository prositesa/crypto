"""Phase5 E0 control-flow guards; no order permission or product code is introduced.

P5 PLAN4.1(d), E0 and AMENDMENT3: injected time and deterministic execution, crash
exceptions propagate, and authority is created only in its owning module. Durable
LiveAuthorization records remain valid; the superseded blanket persistence ban is absent.
"""

import ast

from tests.architecture.rules.clock import scan_host_clock
from tests.architecture.rules.sources import Resolver, Violation

EXECUTION_ROOTS = (
    "src/trader/execution/",
    "src/trader/recon/",
    "src/trader/bus/",
    "src/trader/adapters/sim/",
    "src/trader/adapters/paper/",
    "src/trader/admin/api/",
    "src/trader/admin/audit/",
    "src/trader/sys/control/",
)
EXECUTION_L0 = frozenset(
    {
        "exec_ids", "exec_machine", "exec_plan", "exec_journal", "venue_models",
        "venue_ports", "venue_core", "recon_model",
    }
)
DISPATCH = "src/trader/execution/dispatch.py"
AUTHORITY = "src/trader/sys/control/authority.py"
LICENSE = "src/trader/adapters/binance/license.py"
SERVICE_ROOT = "src/trader/sys/service/"
VENUE_WRITES = frozenset(
    {"submit_order", "submit_algo", "cancel_order", "cancel_algo", "amend_order",
     "set_leverage", "set_margin_type"}
)
_SERVICE_CONSTRUCTORS = frozenset({"BinanceTradeFace", "BinanceReconReads", "BinanceUserStream"})
_BROAD_EXCEPTIONS = frozenset({"BaseException", "builtins.BaseException"})
_POSTURE_FIELDS = frozenset({"margin_type", "ceiling_at_start"})


def is_execution_source(label: str) -> bool:
    """Only the packages and L0 files owned by Phase5 receive these added controls."""
    if label.startswith(EXECUTION_ROOTS) and label.endswith(".py"):
        return True
    prefix = "src/trader_domain/"
    if not label.startswith(prefix) or not label.endswith(".py"):
        return False
    name = label[len(prefix):-len(".py")]
    return name in EXECUTION_L0


def _terminal(name: str | None) -> str:
    return "" if name is None else name.rsplit(".", 1)[-1]


def _qualified(node: ast.expr, resolver: Resolver, aliases: dict[str, str]) -> str | None:
    if isinstance(node, ast.Name) and node.id in aliases:
        return aliases[node.id]
    if isinstance(node, ast.Attribute):
        base = _qualified(node.value, resolver, aliases)
        return None if base is None else f"{base}.{node.attr}"
    return resolver.qualified(node)


def _aliases(tree: ast.Module, resolver: Resolver) -> dict[str, str]:
    """Retain simple assignment aliases, so binding a forbidden callable cannot hide it."""
    aliases: dict[str, str] = {}
    assignments = [node for node in ast.walk(tree) if isinstance(node, ast.Assign | ast.AnnAssign)]
    for _ in assignments:
        changed = False
        for node in assignments:
            if node.value is None:
                continue
            name = _qualified(node.value, resolver, aliases)
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and name is not None and aliases.get(target.id) != name:
                    aliases[target.id] = name
                    changed = True
        if not changed:
            break
    return aliases


def scan_exec_controls(tree: ast.Module, label: str) -> list[Violation]:
    """Find crash swallowing, ambient clock/entropy, void posture and bench dependencies."""
    if not is_execution_source(label):
        return []
    resolver = Resolver(tree)
    aliases = _aliases(tree, resolver)
    findings = set(scan_host_clock(tree, label))
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                findings.add(Violation(label, node.lineno, "EXC-1", "bare except swallows a crash"))
            elif any(
                isinstance(part, ast.Name | ast.Attribute)
                and _qualified(part, resolver, aliases) in _BROAD_EXCEPTIONS
                for part in ast.walk(node.type)
            ):
                findings.add(Violation(label, node.lineno, "EXC-1", "except BaseException swallows a crash"))
        elif isinstance(node, ast.Import):
            for item in node.names:
                if item.name.split(".", 1)[0] in {"random", "uuid"}:
                    findings.add(Violation(label, node.lineno, "EXC-2", f"entropy import {item.name}"))
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".", 1)[0] in {"random", "uuid"}:
                findings.add(Violation(label, node.lineno, "EXC-2", f"entropy import {node.module}"))
        if isinstance(node, ast.Name | ast.Attribute) and isinstance(node.ctx, ast.Load):
            name = _qualified(node, resolver, aliases)
            if name is None:
                continue
            if name == "os.urandom" or name.split(".", 1)[0] in {"random", "uuid"}:
                findings.add(Violation(label, node.lineno, "EXC-2", f"entropy access {name}"))
            if _terminal(name) == "Rung" or (
                _terminal(name) in _POSTURE_FIELDS and ".CODE_CONSTANTS." in f".{name}"
            ):
                findings.add(Violation(label, node.lineno, "EXC-3", f"void posture dependency {name}"))
            if name == "bench" or name.startswith("bench.") or ".bench." in name:
                findings.add(Violation(label, node.lineno, "EXC-4", f"bench dependency {name}"))
            if name in {"time.time", "time.sleep", "datetime.datetime.now"}:
                findings.add(Violation(label, node.lineno, "EXC-5", f"ambient time alias {name}"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value == "bench" or "bench." in node.value:
                findings.add(Violation(label, node.lineno, "EXC-4", "bench string"))
    return sorted(findings)


def scan_exec_boundaries(tree: ast.Module, label: str) -> list[Violation]:
    """Enforce the exact constructor and venue-write homes named by P5 PLAN4.1(d)."""
    resolver = Resolver(tree)
    aliases = _aliases(tree, resolver)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _terminal(_qualified(node.func, resolver, aliases))
        detail: str | None = None
        if name in VENUE_WRITES and label != DISPATCH:
            detail = f"{name} belongs to {DISPATCH}"
        elif name == "DispatchToken" and label != DISPATCH:
            detail = f"DispatchToken belongs to {DISPATCH}"
        elif name in _SERVICE_CONSTRUCTORS and not label.startswith(SERVICE_ROOT):
            detail = f"{name} is constructed only by the service"
        elif name == "LiveLockOpen" and label != LICENSE:
            detail = f"LiveLockOpen belongs to {LICENSE}"
        elif name == "LiveAuthorization" and label != AUTHORITY:
            detail = f"LiveAuthorization belongs to {AUTHORITY}"
        if detail is not None:
            findings.append(Violation(label, node.lineno, "EXC-6", detail))
    return sorted(findings)
