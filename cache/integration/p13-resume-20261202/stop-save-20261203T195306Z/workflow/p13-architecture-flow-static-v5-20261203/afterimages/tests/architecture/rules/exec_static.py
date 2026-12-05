"""Phase5 E0 control-flow guards; no order permission or product code is introduced.

P5 PLAN4.1(d), E0 and AMENDMENT3: injected time and deterministic execution, crash
exceptions propagate, and authority is created only in its owning module. Durable
LiveAuthorization records remain valid; the superseded blanket persistence ban is absent.
"""

import ast
import hashlib
import re
from urllib.parse import unquote

from grimp import ImportGraph
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain.contract import ContractCheck, InvalidContractOptions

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
        "exec_ids",
        "exec_machine",
        "exec_plan",
        "exec_journal",
        "venue_models",
        "venue_ports",
        "venue_core",
        "paper_financial",
        "paper_cash",
        "venue_gap",
        "recon_model",
    }
)
DISPATCH = "src/trader/execution/dispatch.py"
AUTHORITY = "src/trader/sys/control/authority.py"
LICENSE = "src/trader/adapters/binance/license.py"
SERVICE_ROOT = "src/trader/sys/service/"
VENUE_WRITES = frozenset(
    {
        "submit_order",
        "submit_algo",
        "cancel_order",
        "cancel_algo",
        "amend_order",
        "set_leverage",
        "set_margin_type",
    }
)
_SERVICE_CONSTRUCTORS = frozenset(
    {"BinanceTradeFace", "BinanceReconReads", "BinanceUserStream", "SignedVenueClient"}
)
# AMENDMENT 5 E8: the keyless gate client is core's only write path, so only the trade face
# (its one .write caller) and the service (its one constructor) may import it, and its
# live_lock comes only from the licence (no write is even requested without it).
SBOX_CLIENT = "trader.adapters.base.sbox_client"
# MV17/MV18 (.cache/mv-design/PLAN.md): the shared Bybit/OKX face core catches the same client
# errors as the Binance face (NOT_SENT before the gate, unknown after); it never constructs it.
SBOX_CLIENT_IMPORTERS = frozenset(
    {
        "src/trader/adapters/base/sbox_client.py",
        "src/trader/adapters/binance/trade_face.py",
        "src/trader/adapters/base/gate_face.py",
    }
)
LICENCE_LOCK = "trader.adapters.binance.license.software_live_lock"
_BROAD_EXCEPTIONS = frozenset({"BaseException", "builtins.BaseException"})
_POSTURE_FIELDS = frozenset({"margin_type", "ceiling_at_start"})
READ_ENDPOINTS_FILE = "src/trader/adapters/binance/endpoints.py"
READ_ONLY_PATHS = {
    "POSITION_MODE": ("position_mode", "/fapi/v1/positionSide/dual"),
    "MULTI_ASSETS_MODE": ("multi_assets_mode", "/fapi/v1/multiAssetsMargin"),
    "API_RESTRICTIONS": ("api_restrictions", "/sapi/v1/account/apiRestrictions"),
}
REFUSED_ENDPOINT_NAMES = frozenset(
    {
        "batchorders",
        "batch-orders",
        "batchorder",
        "allopenorders",
        "algoopenorders",
        "countdowncancelall",
        "positionmargin",
        "mass-cancel",
        "cancel-all",
        "cancel-all-after",
        "cancelallorders",
        "cancelallordersafter",
        "cancel-batch",
        "create-batch",
        "amend-batch",
        "close-position",
    }
)
_FORBIDDEN_FINANCIAL_PART = re.compile(
    r"(?:^|[/_-])(?:withdraw(?:al)?|transfer|convert|sub-?account|asset|earn|lending|loan)(?:[/_-]|$)"
)
# Exact inherited READ-side debt, not a package exemption. These two pre-E7
# transport holders stay frozen until their planned signing migration.
LEGACY_SIGNING_AST = {
    "src/trader/adapters/base/transport/signing.py": (
        "1c09417e18247e5966a2c35cb8c4d2609581ed6c8c5918177709e3e26bbead84"
    ),
    "src/trader/adapters/binance/client.py": (
        "3a1c2a121ea0f427fffd9f8f969cea44d3828b2222a0e48b094b227e110ff32f"
    ),
}
# Q-SI3-1/A3 (readme-answers800-808) retains the program vault/KeyManager until
# SI9. These exact Linux sources are byte-identical to accepted PR18 e137/adffa;
# their path and AST must both match. No vault-package or new-holder exemption.
CORE_A3_VAULT_AST = {
    "src/trader/admin/vault/keypairs.py": (
        "aa740cd94fd70590172f24d1f4af698fb6e95eb9b2db10af36f1fd46fba76646"
    ),
    "src/trader/admin/vault/fileformat.py": (
        "f606699cadf5d4b38a15d6dc86c64c35547d8decd31ae6bce6115dac1a6d771c"
    ),
}
_SECRET_HEADER_KEYS = frozenset(
    {
        "apikey",
        "authent",
        "signature",
        "x-mbx-apikey",
        "x-bapi-api-key",
        "x-bapi-sign",
        "ok-access-key",
        "ok-access-sign",
        "ok-access-passphrase",
    }
)


class ExactOptionalSourcesForbiddenContract(ForbiddenContract):
    """Native forbidden contract with six exact, explicitly future source leaves.

    No wildcard approximation or ignored import: present sources use the native complete
    indirect check. An absent source outside this fixed set still raises the native error.
    The built-in class discovers fields in its own class dictionary, hence the explicit
    field-list delegation is required for a subclass on pinned import-linter2.15.
    """

    OPTIONAL_SOURCES = frozenset(
        {
            "trader.execution.dispatch",
            "trader.execution.emergency",
            "trader.execution.ejournal",
            "trader.execution.volatile",
            "trader.execution.guard",
            "trader.sys.control.emergency_mode",
        }
    )

    @classmethod
    def _get_field_names(cls) -> list[str]:
        return ForbiddenContract._get_field_names()

    def check(self, graph: ImportGraph, verbose: bool) -> ContractCheck:
        configured = self.contract_options["source_modules"]
        if not isinstance(configured, list):
            raise InvalidContractOptions({"source_modules": "exact source literals required"})
        sources: list[str] = []
        for name in configured:
            if not isinstance(name, str) or "*" in name:
                raise InvalidContractOptions(
                    {"source_modules": "wildcards are not optional sources"}
                )
            if name not in self.OPTIONAL_SOURCES or name in graph.modules:
                sources.append(name)
        native = ForbiddenContract(
            self.name, self.session_options, {**self.contract_options, "source_modules": sources}
        )
        return native.check(graph, verbose)


def is_execution_source(label: str) -> bool:
    """Only the packages and L0 files owned by Phase5 receive these added controls."""
    if label.startswith(EXECUTION_ROOTS) and label.endswith(".py"):
        return True
    prefix = "src/trader_domain/"
    if not label.startswith(prefix) or not label.endswith(".py"):
        return False
    name = label[len(prefix) : -len(".py")]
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
                if (
                    isinstance(target, ast.Name)
                    and name is not None
                    and aliases.get(target.id) != name
                ):
                    aliases[target.id] = name
                    changed = True
        if not changed:
            break
    return aliases


def _raises_original(
    node: ast.Raise, caught: str | None, resolver: Resolver, aliases: dict[str, str]
) -> bool:
    if node.exc is None:
        return True
    group = node.exc
    return (
        caught is not None
        and isinstance(group, ast.Call)
        and _qualified(group.func, resolver, aliases)
        in {"BaseExceptionGroup", "builtins.BaseExceptionGroup"}
        and len(group.args) == 2
        and isinstance(group.args[1], ast.List | ast.Tuple)
        and any(isinstance(item, ast.Name) and item.id == caught for item in group.args[1].elts)
    )


def _block_exits(
    body: list[ast.stmt],
    caught: str | None,
    resolver: Resolver,
    aliases: dict[str, str],
    *,
    active_original: bool = True,
) -> set[str]:
    """Keep terminal paths while only fallthrough reaches the following statement."""
    exits = {"fallthrough"}
    for statement in body:
        if "fallthrough" not in exits:
            break
        exits.remove("fallthrough")
        exits.update(
            _statement_exits(
                statement, caught, resolver, aliases, active_original=active_original
            )
        )
    return exits


def _statement_exits(
    statement: ast.stmt,
    caught: str | None,
    resolver: Resolver,
    aliases: dict[str, str],
    *,
    active_original: bool,
) -> set[str]:
    if isinstance(statement, ast.Raise):
        original = _raises_original(statement, caught, resolver, aliases)
        if statement.exc is None and not active_original:
            original = False
        return {"original" if original else "raised"}
    if isinstance(statement, ast.If):
        return _block_exits(
            statement.body, caught, resolver, aliases, active_original=active_original
        ) | _block_exits(
            statement.orelse, caught, resolver, aliases, active_original=active_original
        )
    if isinstance(statement, ast.TryStar) and any(
        _block_exits(handler.body, None, resolver, aliases) != {"original"}
        for handler in statement.handlers
    ):
        # A filtering handler can remove the original leaf while another leaf propagates.
        return {"unknown"}
    if isinstance(statement, ast.Try | ast.TryStar):
        return _try_exits(
            statement, caught, resolver, aliases, active_original=active_original
        )
    if isinstance(statement, ast.Return | ast.Break | ast.Continue):
        exits = {"stopped"}
    elif isinstance(statement, ast.Assign | ast.AnnAssign | ast.AugAssign | ast.Expr | ast.Pass):
        exits = {"fallthrough"}
    else:
        exits = {"unknown"}
    return exits


def _catches_every_crash(
    handler: ast.ExceptHandler, resolver: Resolver, aliases: dict[str, str]
) -> bool:
    return handler.type is None or any(
        isinstance(part, ast.Name | ast.Attribute)
        and _qualified(part, resolver, aliases) in _BROAD_EXCEPTIONS
        for part in ast.walk(handler.type)
    )


def _handler_exits(
    handlers: list[ast.ExceptHandler],
    body_exits: set[str],
    caught: str | None,
    resolver: Resolver,
    aliases: dict[str, str],
) -> set[str]:
    active = {True} if "original" in body_exits else set()
    if body_exits.intersection({"fallthrough", "raised", "unknown"}) or not active:
        active |= {False}
    result: set[str] = set()
    for handler in handlers:
        bound = None if handler.name == caught else caught
        for original in active:
            result.update(
                _block_exits(
                    handler.body, bound, resolver, aliases, active_original=original
                )
            )
    return result


def _try_exits(
    statement: ast.Try | ast.TryStar,
    caught: str | None,
    resolver: Resolver,
    aliases: dict[str, str],
    *,
    active_original: bool,
) -> set[str]:
    body = _block_exits(
        statement.body, caught, resolver, aliases, active_original=active_original
    )
    raised = body.intersection({"original", "raised"})
    if any(_catches_every_crash(handler, resolver, aliases) for handler in statement.handlers):
        raised = set()
    exits = body.difference({"fallthrough", "original", "raised"}) | raised
    if "fallthrough" in body:
        exits.update(
            _block_exits(
                statement.orelse, caught, resolver, aliases, active_original=active_original
            )
        )
    exits.update(_handler_exits(statement.handlers, body, caught, resolver, aliases))
    return _final_exits(
        statement.finalbody, exits, caught, resolver, aliases, active_original=active_original
    )


def _final_exits(
    finalbody: list[ast.stmt],
    exits: set[str],
    caught: str | None,
    resolver: Resolver,
    aliases: dict[str, str],
    *,
    active_original: bool,
) -> set[str]:
    if not finalbody:
        return exits
    result: set[str] = set()
    for previous in exits:
        final = _block_exits(
            finalbody,
            caught,
            resolver,
            aliases,
            active_original=previous == "original"
            or (previous in {"fallthrough", "stopped"} and active_original),
        )
        result.update(final - {"fallthrough"})
        if "fallthrough" in final:
            result.add(previous)
    return result


def _all_paths_reraise(
    body: list[ast.stmt], caught: str | None, resolver: Resolver, aliases: dict[str, str]
) -> bool:
    return _block_exits(body, caught, resolver, aliases) == {"original"}


def _finally_overrides(
    node: ast.ExceptHandler,
    parents: dict[ast.AST, ast.AST],
    caught: str | None,
    resolver: Resolver,
    aliases: dict[str, str],
) -> bool:
    current: ast.AST = node
    while current in parents:
        parent = parents[current]
        if isinstance(parent, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
            break
        if isinstance(parent, ast.Try | ast.TryStar) and current not in parent.finalbody:
            final = _block_exits(parent.finalbody, caught, resolver, aliases)
            if final - {"fallthrough", "original"}:
                return True
        current = parent
    return False


def _exception_findings(
    node: ast.ExceptHandler,
    label: str,
    resolver: Resolver,
    aliases: dict[str, str],
    parents: dict[ast.AST, ast.AST],
) -> list[Violation]:
    if node.type is None:
        return [Violation(label, node.lineno, "EXC-1", "bare except swallows a crash")]
    if any(
        isinstance(part, ast.Name | ast.Attribute)
        and _qualified(part, resolver, aliases) in _BROAD_EXCEPTIONS
        for part in ast.walk(node.type)
    ):
        caught = node.name
        if caught is not None and any(
            (
                isinstance(part, ast.Name)
                and part.id == caught
                and isinstance(part.ctx, ast.Store | ast.Del)
            )
            or (isinstance(part, ast.ExceptHandler) and part.name == caught)
            for statement in node.body
            for part in ast.walk(statement)
        ):
            caught = None  # A rebound or shadowed name cannot identify the original error.
        if not _finally_overrides(node, parents, caught, resolver, aliases) and _all_paths_reraise(
            node.body, caught, resolver, aliases
        ):
            return []
        return [Violation(label, node.lineno, "EXC-1", "except BaseException swallows a crash")]
    return []


def _import_findings(node: ast.Import | ast.ImportFrom, label: str) -> list[Violation]:
    modules = [item.name for item in node.names] if isinstance(node, ast.Import) else [node.module]
    findings = []
    for module in modules:
        if module is None:
            continue
        if module.split(".", 1)[0] in {"random", "uuid"}:
            findings.append(Violation(label, node.lineno, "EXC-2", f"entropy import {module}"))
        if module == "bench" or module.startswith("bench."):
            findings.append(Violation(label, node.lineno, "EXC-4", f"bench import {module}"))
    if (
        isinstance(node, ast.ImportFrom)
        and node.module == "trader_domain.posture"
        and any(item.name == "Rung" for item in node.names)
    ):
        findings.append(Violation(label, node.lineno, "EXC-3", "void Rung import"))
    return findings


def _reference_findings(
    node: ast.Name | ast.Attribute, label: str, resolver: Resolver, aliases: dict[str, str]
) -> list[Violation]:
    if not isinstance(node.ctx, ast.Load):
        return []
    name = _qualified(node, resolver, aliases)
    if name is None:
        return []
    findings = []
    if name == "os.urandom" or name.split(".", 1)[0] in {"random", "uuid"}:
        findings.append(Violation(label, node.lineno, "EXC-2", f"entropy access {name}"))
    if _terminal(name) == "Rung" or (
        _terminal(name) in _POSTURE_FIELDS and ".CODE_CONSTANTS." in f".{name}"
    ):
        findings.append(Violation(label, node.lineno, "EXC-3", f"void posture dependency {name}"))
    if name == "bench" or name.startswith("bench.") or ".bench." in name:
        findings.append(Violation(label, node.lineno, "EXC-4", f"bench dependency {name}"))
    if name in {"time.time", "time.sleep", "datetime.datetime.now"}:
        findings.append(Violation(label, node.lineno, "EXC-5", f"ambient time alias {name}"))
    return findings


def scan_exec_controls(tree: ast.Module, label: str) -> list[Violation]:
    """Find crash swallowing, ambient clock/entropy, void posture and bench dependencies."""
    if not is_execution_source(label):
        return []
    resolver = Resolver(tree)
    aliases = _aliases(tree, resolver)
    findings = set(scan_host_clock(tree, label))
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            findings.update(_exception_findings(node, label, resolver, aliases, parents))
        elif isinstance(node, ast.Import | ast.ImportFrom):
            findings.update(_import_findings(node, label))
        elif isinstance(node, ast.Name | ast.Attribute):
            findings.update(_reference_findings(node, label, resolver, aliases))
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and (node.value == "bench" or "bench." in node.value)
        ):
            findings.add(Violation(label, node.lineno, "EXC-4", "bench string"))
    return sorted(findings)


def scan_exec_boundaries(tree: ast.Module, label: str) -> list[Violation]:
    """Enforce the exact constructor and venue-write homes named by P5 PLAN4.1(d)."""
    resolver = Resolver(tree)
    aliases = _aliases(tree, resolver)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if (
            label != AUTHORITY
            and isinstance(node, ast.Assign | ast.AnnAssign | ast.NamedExpr | ast.Call)
            and _sets_live_authorized(node)
        ):
            findings.append(
                Violation(label, node.lineno, "EXC-6", "live_authorized is set only by authority")
            )
        if _reaches_sbox_client(node, resolver, aliases) and not _may_import_sbox_client(label):
            findings.append(
                Violation(
                    label,
                    getattr(node, "lineno", 1),
                    "EXC-6",
                    f"{SBOX_CLIENT} belongs to the trade face and the service",
                )
            )
        if not isinstance(node, ast.Call):
            continue
        detail = _call_detail(node, label, resolver, aliases)
        if detail is not None:
            findings.append(Violation(label, node.lineno, "EXC-6", detail))
    return sorted(findings)


def _call_detail(
    node: ast.Call, label: str, resolver: Resolver, aliases: dict[str, str]
) -> str | None:
    name = _terminal(_qualified(node.func, resolver, aliases))
    detail: str | None = None
    if name in VENUE_WRITES and label != DISPATCH:
        detail = f"{name} belongs to {DISPATCH}"
    elif name == "DispatchToken" and label != DISPATCH:
        detail = f"DispatchToken belongs to {DISPATCH}"
    elif name in _SERVICE_CONSTRUCTORS and not label.startswith(SERVICE_ROOT):
        detail = f"{name} is constructed only by the service"
    elif name == "SignedVenueClient" and not _live_lock_from_licence(node, resolver, aliases):
        detail = "SignedVenueClient needs live_lock=software_live_lock(...) of the licence"
    elif name == "SoftwareLiveLock" and label != LICENSE:
        detail = f"SoftwareLiveLock belongs to {LICENSE}"
    elif name == "LiveLockOpen" and label != LICENSE:
        detail = f"LiveLockOpen belongs to {LICENSE}"
    elif name == "LiveLockOpen" and not _live_lock_from_gate(node, resolver, aliases):
        detail = "LiveLockOpen needs the native phase_gate.live_lock_open result"
    elif name == "LiveAuthorization" and label != AUTHORITY:
        detail = f"LiveAuthorization belongs to {AUTHORITY}"
    return detail


def _may_import_sbox_client(label: str) -> bool:
    return label in SBOX_CLIENT_IMPORTERS or label.startswith(SERVICE_ROOT)


def _names_sbox_client(name: str | None) -> bool:
    return name is not None and (name == SBOX_CLIENT or name.startswith(SBOX_CLIENT + "."))


def _reaches_sbox_client(node: ast.AST, resolver: Resolver, aliases: dict[str, str]) -> bool:
    """An import of the gate client module, an attribute chain into it, or its dotted name."""
    if isinstance(node, ast.Import):
        return any(_names_sbox_client(alias.name) for alias in node.names)
    if isinstance(node, ast.ImportFrom):
        module = node.module or ""
        return _names_sbox_client(module) or (
            module == SBOX_CLIENT.rsplit(".", 1)[0]
            and any(alias.name == SBOX_CLIENT.rsplit(".", 1)[1] for alias in node.names)
        )
    if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
        return _names_sbox_client(_qualified(node, resolver, aliases))
    return isinstance(node, ast.Constant) and _names_sbox_client(
        node.value if isinstance(node.value, str) else None
    )


def _live_lock_from_licence(call: ast.Call, resolver: Resolver, aliases: dict[str, str]) -> bool:
    """live_lock is passed by keyword as a direct call of the licence's software_live_lock."""
    if any(keyword.arg is None for keyword in call.keywords):
        return False
    lock = next((keyword.value for keyword in call.keywords if keyword.arg == "live_lock"), None)
    return isinstance(lock, ast.Call) and _qualified(lock.func, resolver, aliases) == LICENCE_LOCK


def _sets_live_authorized(node: ast.AST) -> bool:
    if isinstance(node, ast.Call):
        return any(
            key.arg == "live_authorized"
            and isinstance(key.value, ast.Constant)
            and key.value.value is True
            for key in node.keywords
        )
    if not isinstance(node, ast.Assign | ast.AnnAssign | ast.NamedExpr):
        return False
    if not isinstance(node.value, ast.Constant) or node.value.value is not True:
        return False
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return any(
        (isinstance(target, ast.Name) and target.id == "live_authorized")
        or (isinstance(target, ast.Attribute) and target.attr == "live_authorized")
        for target in targets
    )


def _live_lock_from_gate(call: ast.Call, resolver: Resolver, aliases: dict[str, str]) -> bool:
    if len(call.args) != 1 or call.keywords:
        return False
    gate = call.args[0]
    return (
        isinstance(gate, ast.Call)
        and _qualified(gate.func, resolver, aliases) == "trader.config.phase_gate.live_lock_open"
        and len(gate.args) == 2
        and not gate.keywords
        and any(
            isinstance(node, ast.Name | ast.Attribute)
            and _qualified(node, resolver, aliases) == "trader.config.keys.PHASE_LIVE_REQUIRES"
            for node in ast.walk(gate.args[1])
        )
    )


def literal_text(node: ast.AST) -> str | None:
    """Read a literal or literal concatenation; never evaluate source code."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = literal_text(node.left), literal_text(node.right)
        return None if left is None or right is None else left + right
    if isinstance(node, ast.JoinedStr):
        return "".join(literal_text(part) or "{value}" for part in node.values)
    return None


def _legacy_read_nodes(tree: ast.Module, label: str) -> set[int]:
    if label != READ_ENDPOINTS_FILE:
        return set()
    accepted = set()
    for node in tree.body:
        if not isinstance(node, ast.AnnAssign) or not isinstance(node.target, ast.Name):
            continue
        expected = READ_ONLY_PATHS.get(node.target.id)
        call = node.value
        if expected is None or not isinstance(call, ast.Call):
            continue
        if (
            not isinstance(call.func, ast.Name)
            or call.func.id != "_endpoint"
            or len(call.args) != 2
        ):
            continue
        allowed_keywords = {
            "host",
            "signed",
            "weight",
            "weight_without_symbol",
            "lane",
            "cap",
            "source",
            "evidence",
            "weight_header_reliable",
        }
        if any(keyword.arg not in allowed_keywords for keyword in call.keywords):
            continue
        if tuple(literal_text(arg) for arg in call.args) == expected:
            accepted.add(id(call.args[1]))
    return accepted


def forbidden_path(path: str, *, method: str | None = None) -> bool:
    """AMD5 forbids financial escape paths and /sapi WRITES; one permission GET is retained."""
    text = unquote(path).split("?", 1)[0].split("#", 1)[0].lower()
    if "://" in text:
        text = "/" + text.split("://", 1)[1].partition("/")[2]
    if text == "/sapi" or text.startswith("/sapi/"):
        return not (method == "GET" and text == "/sapi/v1/account/apirestrictions")
    if text.startswith(("/api/v3/", "/api/v5/users/", "/api/v5/finance/", "/users/", "/finance/")):
        return True
    if text.startswith("/v5/user/"):
        return not (method == "GET" and text == "/v5/user/query-api")
    if _FORBIDDEN_FINANCIAL_PART.search(text) or any(
        name in text for name in REFUSED_ENDPOINT_NAMES
    ):
        return True
    if text.endswith(("/positionside/dual", "/multiassetsmargin")):
        return method != "GET"
    return text.endswith("/order/test") or "/listenkey" in text


def scan_forbidden_endpoints(tree: ast.Module, label: str) -> list[Violation]:
    """Refuse executable path literals, including folded and percent-encoded forms."""
    owners = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
    ]
    docstrings = {
        id(node.body[0].value)
        for node in owners
        if node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
        and isinstance(node.body[0].value.value, str)
    }
    legacy = _legacy_read_nodes(tree, label)
    findings = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Constant, ast.BinOp, ast.JoinedStr)):
            continue
        text = literal_text(node)
        if text is None or id(node) in docstrings or id(node) in legacy:
            continue
        # Prose/diagnostic strings do not select an endpoint. Actual paths and bare endpoint
        # ids do; the scope scanner separately catches dynamic request names and imports.
        if (
            not text.startswith(("/", "http://", "https://"))
            and text.lower() not in REFUSED_ENDPOINT_NAMES
        ):
            continue
        if forbidden_path(text):
            findings.add(Violation(label, node.lineno, "EXC-7", f"refused endpoint {text}"))
    return sorted(findings)


def _header_key(node: ast.AST | None, literal_aliases: dict[str, set[str]]) -> bool:
    if node is None:
        return False
    if isinstance(node, ast.Name):
        return any(
            value.casefold() in _SECRET_HEADER_KEYS for value in literal_aliases.get(node.id, set())
        )
    value = literal_text(node)
    return value is not None and value.casefold() in _SECRET_HEADER_KEYS


def _constructs_secret_header(node: ast.AST, literal_aliases: dict[str, set[str]]) -> bool:
    if isinstance(node, ast.Dict):
        return any(_header_key(key, literal_aliases) for key in node.keys)
    if isinstance(node, ast.Tuple | ast.List) and len(node.elts) == 2:
        return _header_key(node.elts[0], literal_aliases)
    if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
        return _header_key(node.slice, literal_aliases)
    if isinstance(node, ast.Call):
        return any(
            (keyword.arg or "").casefold() in _SECRET_HEADER_KEYS for keyword in node.keywords
        )
    return False


def _literal_string_aliases(tree: ast.Module) -> dict[str, set[str]]:
    """Retain every literal binding: a later rebind must not hide an earlier header write."""
    literal_aliases: dict[str, set[str]] = {}
    for binding in ast.walk(tree):
        if (
            isinstance(binding, ast.Assign | ast.AnnAssign)
            and isinstance(binding.value, ast.Constant)
            and isinstance(binding.value.value, str)
        ):
            targets = binding.targets if isinstance(binding, ast.Assign) else [binding.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    literal_aliases.setdefault(target.id, set()).add(binding.value.value)
    return literal_aliases


def signing_findings(tree: ast.Module, label: str) -> list[Violation]:
    """Raw signing/header-construction findings; no legacy exception is applied here."""
    resolver = Resolver(tree)
    aliases = _aliases(tree, resolver)
    literal_aliases = _literal_string_aliases(tree)
    findings = set()
    for node in ast.walk(tree):
        detail = None
        if isinstance(node, ast.Import | ast.ImportFrom):
            modules = (
                [part.name for part in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
            )
            if any(
                module == "cryptography" or module.startswith("cryptography.") for module in modules
            ):
                detail = "signing/AEAD library outside the safe box"
        elif isinstance(node, ast.Call):
            name = _qualified(node.func, resolver, aliases) or ""
            if name in {"hmac.new", "hmac.digest", "hmac.HMAC"} or _terminal(name) == "sign":
                detail = "signature construction outside the safe box"
        if detail is None and _constructs_secret_header(node, literal_aliases):
            detail = "secret header construction outside the safe box"
        elif isinstance(node, ast.Constant) and node.value == "listenKey":
            detail = "core holds a listenKey instead of stream.attach"
        if detail is not None and isinstance(node, ast.stmt | ast.expr):
            findings.add(Violation(label, node.lineno, "EXC-8", detail))
    return sorted(findings)


def scan_signing_boundary(tree: ast.Module, label: str) -> list[Violation]:
    """Keep exact pre-E7 READ debt and the approved interim A3 program vault pinned."""
    if label.startswith("src/trader_safebox/"):
        return []
    findings = signing_findings(tree, label)
    expected = LEGACY_SIGNING_AST.get(label)
    if expected is None:
        expected = CORE_A3_VAULT_AST.get(label)
    if expected is None:
        return findings
    actual = hashlib.sha256(ast.dump(tree, include_attributes=False).encode("utf-8")).hexdigest()
    if actual == expected:
        return []
    return [
        *findings,
        Violation(label, 1, "EXC-8", "inherited signing holder changed before migration"),
    ]
