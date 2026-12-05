"""PLN-1..10 of .cache/p10-design/PLAN.md OP0, with exact future leaves.

The fixtures run before the tree. These guards grant no runtime authority and
add no source-policy/grant exception. A future module is vacuous while absent;
once present, its own AST is checked. Float permissions name dimensionless scan
features and their numeric helpers, never the entire scan module or a money field.
"""

import ast
from dataclasses import dataclass
from typing import Final

from tests.architecture.rules.clock import scan_host_clock
from tests.architecture.rules.contracts import HTTP_LIBRARIES
from tests.architecture.rules.imports import collect_imports
from tests.architecture.rules.money import (
    FLOAT_TYPE_NAMES,
    MONEY_TOKENS,
    is_money_name,
    name_tokens,
    scan_money_floats,
)
from tests.architecture.rules.scope import (
    NETWORK_CALL_NAMES,
    NETWORK_MODULES,
    PROCESS_CALLS,
    PROCESS_MODULES,
)
from tests.architecture.rules.sources import Resolver, Violation

L0_PLAN_FILES: Final = frozenset(
    f"src/trader_domain/{name}.py"
    for name in (
        "plan_vocab",
        "arming",
        "plan_eval",
        "plan_intent",
        "plan_fire",
        "plan_params",
        "rule_specs",
        "scan_vocab",
        "scan_features",
        "scan_rank",
        "btc_state",
        "surge",
        "regime_v1",
        "manage_vocab",
        "manage_eval",
        "manage_liquidation",
        "manage_params",
        "manage_cluster",
        "manage_facts",
        "manage_entry",
        "manage_review",
        "manage_pack",
        "manage_record",
        "manage_campaign",
        "manage_view",
        "management_command",
        "management_horizon",
        "plan_records",
        "plan_ports",
        "swing_pivots",
        "weis_waves",
        "trading_range",
        "pattern_context",
        "chronos_forecast",
        "news_sentiment",
    )
)
PLAN_ROOT: Final = "src/trader/plans/"
INTEL_ROOT: Final = "src/trader/intel/"
SUBMIT_HOMES: Final = frozenset({PLAN_ROOT + "trigger.py", PLAN_ROOT + "exits.py"})
TRADE_INTENT_HOMES: Final = frozenset(
    {
        "src/trader_domain/plan_eval.py",  # OP6
        "src/trader_domain/manage_eval.py",  # OP15
        "src/trader_domain/risk_intent.py",  # P4 R2 strict parser
        "src/trader/agent/brain/intent.py",  # brain B16
        "src/trader/execution/intake.py",  # P5 E11
    }
)
FLOAT_FILES: Final = frozenset(
    {"src/trader_domain/scan_features.py", "src/trader/adapters/binance/scan_decode.py"}
)
"""Only the two exact files named by OP0 and section4.2; no package exemption."""
DIMENSIONLESS_FEATURES: Final = frozenset(
    {
        "r_1s",
        "r_5s",
        "r_60s",
        "r_5m",
        "r_15m",
        "vr_5s",
        "vr_60",
        "ti_60",
        "sigma_1m",
        "z_5s",
        "z_60",
        "basis_bps",
        "funding_rate",
        "funding_rate_change_1h",
        "spread_bps",
        "change_5m",
        "change_1h",
        "trades_per_s",
        "_ewma_num",
        "_ewma_den",
        "_decay",
        "_sigmas",
        "_rate",
        "LN2",
        "LN10",
        "_SQRT_HALF",
        "_ATANH_COEFF",
    }
)
"""OP7 named returns/ratios/sigma/imbalance/basis/funding/rates and their fixed math state.

Raw close, quote volume, contract size and open interest are not dimensionless;
the current tree is allowed to reveal debt rather than silently rename them.
"""
# Source-bound unit audit: these are coefficients, rates, relative changes or normalized shares.
# Exact scopes prevent another class from borrowing a generic ring/value binding.
_DIMENSIONAL_FIELDS: Final = frozenset(
    {
        "close",
        "quote_volume",
        "taker_buy_quote",
        "quote_volume_24h",
        "contract_size",
        "open_interest",
        "p",
        "i",
    }
)
_FLOAT_HELPERS: Final = {
    "": frozenset({"_LOG_SERIES"}),
    "_ratio_float": frozenset({"value", "return"}),
    "MarkScan.__init__": frozenset({"_ring"}),
    "MarkScan.update": frozenset({"r"}),
    "MarkScan.features": frozenset({"basis"}),
    "OpenInterestScan.change": frozenset({"changes"}),
    "_finite": frozenset({"return"}),
    "_signed": frozenset({"return"}),
    "scan_log": frozenset({"value", "return", "mantissa", "series", "s", "s2"}),
    "_log_ratio": frozenset({"numerator", "denominator", "return"}),
    "ewma_decay": frozenset({"return"}),
    "SymbolScan._sigma_for": frozenset({"return"}),
    "SymbolScan._bar_return": frozenset({"return"}),
    "SymbolScan._return": frozenset({"return"}),
    "scan_decimal": frozenset({"value"}),
    "_optional": frozenset({"value"}),
    "_direction": frozenset({"value"}),
    "_share": frozenset({"value", "bottom", "top", "return"}),
}
FORBIDDEN_IMPORTS: Final = (
    NETWORK_MODULES
    | HTTP_LIBRARIES
    | PROCESS_MODULES
    | {
        "asyncio.subprocess",
        "_posixsubprocess",
        "random",
        "_random",
        "secrets",
        "uuid",
        "numpy",
        "scipy",
    }
)
_FORBIDDEN_CALLS: Final = PROCESS_CALLS | {"os.urandom"}
_CONSTRUCTORS: Final = frozenset(
    {
        "model_validate",
        "model_validate_json",
        "model_construct",
        "model_copy",
        "parse_obj",
        "parse_raw",
    }
)
_WRITE_VERBS: Final = frozenset(
    {
        "set",
        "write",
        "update",
        "patch",
        "delete",
        "remove",
        "apply",
        "put",
        "setdefault",
        "__setitem__",
    }
)
_PROTECTED_KEYS: Final = ("risk.limits", "bench", "promo.", "learn.")
_MANAGE_ACTIONS: Final = ("TIGHTEN_STOP", "ADD_TRAIL", "REDUCE", "CLOSE", "CANCEL_ENTRY")
_RISK_INCREASING: Final = frozenset({"ADD", "ENTER_LONG", "ENTER_SHORT", "INCREASE", "OPEN"})


@dataclass(frozen=True, slots=True)
class EnumPin:
    """An independently spelled existing enum prefix, retained across appends."""

    path: str
    name: str
    members: tuple[tuple[str, str], ...]
    ignored_members: frozenset[str] = frozenset()


def _same_members(names: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
    return tuple((name, name) for name in names)


ENUM_PINS: Final = (
    EnumPin(
        "src/trader_domain/plan_vocab.py",
        "PredicateKind",
        _same_members(
            (
                "PRICE_CROSS",
                "PRICE_LEVEL",
                "RETURN",
                "HOUR_TO_DATE",
                "RANGE_POSITION",
                "VOLUME_RATIO",
                "TAKER_IMBALANCE",
                "BOOK_IMBALANCE",
                "SPREAD",
                "DEPTH",
                "LIQ_FLOW",
                "OI_CHANGE",
                "FUNDING",
                "TIME_TO_FUNDING",
                "PREMIUM",
                "BASIS",
                "MINUTE_OF_HOUR",
                "HOUR_OF_DAY",
                "DAY_OF_WEEK",
                "TIME_TO_HOUR_CLOSE",
                "EVENT_WINDOW",
                "SESSION_STATE",
                "BTC_SHOCK",
                "BTC_CALM",
                "REGIME_IS",
                "TREND_STATE",
                "DONCHIAN_BREAK",
                "RANGE_STATE",
                "COMPRESSION",
                "VOL_REGIME",
                "CHANGE_ALARM",
                "BREADTH",
                "LIQ_CLUSTER_DIST",
                "SURGE_ALARM",
            )
        ),
    ),
    EnumPin(
        "src/trader_domain/scan_vocab.py",
        "MissReason",
        _same_members(
            (
                "NOT_ARMED",
                "ARMING_EXPIRED",
                "NO_AUTHORITY",
                "AI_UNAVAILABLE",
                "QUOTA",
                "NOT_SHORTLISTED",
                "NOT_HOT",
                "NO_BOOK",
                "DATA_QUALITY",
                "DATA_GAP",
                "SCOUT_DOWN",
                "ROUTER_DOWN",
                "UNDETECTED",
                "BELOW_VOLUME_FLOOR",
                "SPREAD",
                "LISTING_COOLDOWN",
                "SESSION_CLOSED",
                "BTC_SHOCK_VETO",
                "REGIME_BLOCK",
                "LINEAGE_OFF",
                "STAGE_SIMULATION",
                "COST_GATE",
                "RISK_REJECTED",
                "FAST_BUDGET",
                "SLIPPAGE_CAP",
                "IOC_NOT_FILLED",
                "LATE",
                "CAPACITY",
                "ALGO_SLOTS",
                "MANUAL_LOCK",
                "POSITION_CONFLICT",
                "MAX_POSITIONS",
                "NO_ROUTE",
                "GATE_REFUSED",
                "GUARD_BLOCKED",
            )
        ),
    ),
    EnumPin("src/trader_domain/scan_vocab.py", "ScanFamily", _same_members(("CRYPTO", "TRADFI"))),
    EnumPin("src/trader_domain/scan_vocab.py", "OiScope", _same_members(("PERP_ONLY",))),
    EnumPin("src/trader_domain/scan_vocab.py", "OiBucketStamp", _same_members(("START", "END"))),
    EnumPin(
        "src/trader_domain/scan_vocab.py",
        "OiReadingState",
        _same_members(("OK", "NO_TRADE", "INSUFFICIENT")),
    ),
    EnumPin(
        "src/trader_domain/scan_vocab.py",
        "OiChangeClass",
        _same_members(("RISING", "FALLING", "FLAT")),
    ),
    EnumPin(
        "src/trader_domain/scan_vocab.py", "OiExclusion", _same_members(("NEW_LISTING", "LIQ"))
    ),
    EnumPin("src/trader_domain/manage_vocab.py", "ManageAction", _same_members(_MANAGE_ACTIONS)),
    EnumPin(
        "src/trader_domain/exec_machine.py",
        "ExitReason",
        _same_members(
            (
                "STOP_LOSS_HIT",
                "TAKE_PROFIT_HIT",
                "TRAILING_STOP_HIT",
                "LIQUIDATION",
                "ADL",
                "WIND_DOWN",
                "AI_OUTAGE_POLICY",
                "PROTECTION_UNVERIFIABLE",
                "STAGE_DEMOTION",
                "ACCOUNT_BREACH",
                "EXTERNAL_CLOSE",
                "TIME_STOP_HIT",
                "PLAN_INVALIDATED",
                "FUNDING_AVOIDANCE",
                "CLUSTER_DRIFT_REDUCE",
                "TRADFI_SESSION_CLOSE",
                "BTC_SHOCK_TIGHTEN",
            )
        ),
        ignored_members=frozenset(
            {
                "THESIS_INVALIDATED",
                "REGIME_CHANGE",
                "TARGET_REACHED",
                "MOMENTUM_EXHAUSTION",
                "REVERSAL",
                "RISK_INCREASE",
                "LIQUIDITY_CHANGE",
                "BETTER_OPPORTUNITY",
                "PORTFOLIO_RISK",
                "EMERGENCY",
            }
        ),
    ),
)
"""TV34 and MissReason35 include the accepted appends; ExitReason uses GL2.8 + OP3 groupB."""


def _qualified(node: ast.expr, resolver: Resolver, aliases: dict[str, str]) -> str | None:
    raw = resolver.qualified(node)
    if raw is not None and raw in aliases:
        return aliases[raw]
    if isinstance(node, ast.Attribute):
        base = _qualified(node.value, resolver, aliases)
        return None if base is None else aliases.get(f"{base}.{node.attr}", f"{base}.{node.attr}")
    return raw


def _wrapped_annotation_names(annotation: ast.Subscript, resolver: Resolver) -> list[str]:
    wrapper = resolver.qualified(annotation.value)
    arguments = (
        list(annotation.slice.elts)
        if isinstance(annotation.slice, ast.Tuple)
        else [annotation.slice]
    )
    if wrapper in {"typing.Callable", "collections.abc.Callable"}:
        return _annotation_names(arguments[-1], resolver)
    if wrapper == "typing.Annotated":
        return _annotation_names(arguments[0], resolver)
    if wrapper in {"typing.Optional", "typing.Union", "type", "builtins.type", "typing.Type"}:
        return [name for argument in arguments for name in _annotation_names(argument, resolver)]
    return []


def _annotation_names(annotation: ast.AST, resolver: Resolver) -> list[str]:
    names: list[str] = []
    if isinstance(annotation, ast.Name | ast.Attribute):
        name = resolver.qualified(annotation)
        if name is not None:
            names.append(name)
    elif isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        try:
            names.extend(_annotation_names(ast.parse(annotation.value, mode="eval").body, resolver))
        except SyntaxError:
            return []
    elif isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        names.extend(_annotation_names(annotation.left, resolver))
        names.extend(_annotation_names(annotation.right, resolver))
    elif isinstance(annotation, ast.Subscript):
        names.extend(_wrapped_annotation_names(annotation, resolver))
    return names


def _aliases(tree: ast.Module, resolver: Resolver) -> dict[str, str]:
    aliases: dict[str, str] = {}
    assignments = [node for node in ast.walk(tree) if isinstance(node, ast.Assign | ast.AnnAssign)]
    for node in ast.walk(tree):
        annotation = node.annotation if isinstance(node, ast.arg | ast.AnnAssign) else None
        if annotation is None:
            continue
        names = _annotation_names(annotation, resolver)
        kinds = {name.rsplit(".", 1)[-1] for name in names} & {"PlanIntake", "TradeIntent"}
        bound = (
            node.arg
            if isinstance(node, ast.arg)
            else resolver.qualified(node.target)
            if isinstance(node, ast.AnnAssign)
            else None
        )
        if len(kinds) == 1 and bound is not None:
            aliases[bound] = next(iter(kinds))
    for _ in range(len(assignments) + 1):
        changed = False
        for node in assignments:
            if node.value is None:
                continue
            name = _qualified(node.value, resolver, aliases)
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                bound = resolver.qualified(target)
                if bound is not None and name is not None and aliases.get(bound) != name:
                    aliases[bound] = name
                    changed = True
        if not changed:
            break
    return aliases


def _import_findings(tree: ast.Module, label: str) -> list[Violation]:
    imports, dynamic = collect_imports(tree)
    findings = [Violation(label, line, "PLN-1", "nonliteral import in pure L0") for line in dynamic]
    findings.extend(
        Violation(label, ref.line, "PLN-1", f"forbidden L0 import {ref.module}")
        for ref in imports
        if ref.module in _FORBIDDEN_CALLS
        or any(
            ref.module == name or ref.module.startswith(name + ".") for name in FORBIDDEN_IMPORTS
        )
    )
    findings.extend(
        Violation(label, node.lineno, "PLN-1", "star import in pure L0")
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names)
    )
    return findings


def _scope(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str:
    names = []
    parent = parents.get(node)
    while parent is not None:
        if isinstance(parent, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.append(parent.name)
        parent = parents.get(parent)
    return ".".join(reversed(names))


def _target_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
            return node.slice.value
        return _target_name(node.value)
    return None


def _target_names(node: ast.expr) -> list[str]:
    if isinstance(node, ast.Tuple | ast.List):
        return [name for element in node.elts for name in _target_names(element)]
    if isinstance(node, ast.Starred):
        return _target_names(node.value)
    if isinstance(node, ast.Attribute):
        parents = [
            name
            for name in _target_names(node.value)
            if _dimensional_owner(name) or name.startswith("unbound ")
        ]
        return [*parents, node.attr]
    if isinstance(node, ast.Subscript):
        parents = [
            name
            for name in _target_names(node.value)
            if _dimensional_owner(name) or name.startswith("unbound ")
        ]
        if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
            return [*parents, node.slice.value]
        return [*parents, "unbound assignment target"]
    name = _target_name(node)
    return [] if name is None else [name]


def _dimensional_owner(name: str) -> bool:
    return is_money_name(name) or name in _DIMENSIONAL_FIELDS


def _float_allowed(label: str, name: str, scope: str) -> bool:
    if label not in FLOAT_FILES or _dimensional_owner(name):
        return False
    if name in DIMENSIONLESS_FEATURES:
        return True
    return label == "src/trader_domain/scan_features.py" and name in _FLOAT_HELPERS.get(scope, ())


def _has_float(
    node: ast.AST,
    resolver: Resolver,
    aliases: dict[str, str],
    float_types: frozenset[str] = frozenset(),
) -> bool:
    for part in ast.walk(node):
        if isinstance(part, ast.Name | ast.Attribute):
            name = _qualified(part, resolver, aliases)
            if name is not None and (
                name.rsplit(".", 1)[-1] in FLOAT_TYPE_NAMES or name in float_types
            ):
                return True
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            try:
                inner = ast.parse(part.value, mode="eval").body
            except SyntaxError:
                continue
            if _has_float(inner, resolver, aliases, float_types):
                return True
    return False


def _float_type_names(
    tree: ast.Module, resolver: Resolver, aliases: dict[str, str]
) -> frozenset[str]:
    """Resolve float-bearing PEP695 and ordinary type aliases to a fixed point.

    Names are local syntax, not a dimensionless permission. A field using a
    resolved alias still needs its own exact allowed owner; cycles add no guess.
    """
    bindings: list[tuple[str, ast.expr]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.TypeAlias):
            bindings.append((node.name.id, node.value))
        elif isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            bindings.extend(
                (target.id, node.value) for target in targets if isinstance(target, ast.Name)
            )
    found: set[str] = set()
    for _ in range(len(bindings) + 1):
        previous = len(found)
        known = frozenset(found)
        found.update(
            name for name, value in bindings if _has_float(value, resolver, aliases, known)
        )
        if len(found) == previous:
            break
    return frozenset(found)


def _dictionary_owner(container: ast.Dict, child: ast.AST) -> list[str]:
    """A nested dictionary key owns its value before any outer feature name."""
    for key, value in zip(container.keys, container.values, strict=True):
        if value is child:
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                return [key.value]
            return ["unbound dictionary value"]
    return ["unbound dictionary key"]


def _owner_step(node: ast.AST, child: ast.AST) -> tuple[list[str], bool]:
    names: list[str] = []
    stop = False
    if isinstance(node, ast.Dict):
        names = _dictionary_owner(node, child)
    elif isinstance(node, ast.DictComp):
        names = ["unbound dictionary comprehension"]
    elif isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        names = [name for target in targets for name in _target_names(target)]
        stop = True
    elif isinstance(node, ast.keyword):
        names = ["unbound keyword"] if node.arg is None else [node.arg]
    elif isinstance(node, ast.Return):
        names, stop = ["return"], True
    elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        stop = True
    elif (
        isinstance(node, ast.Call)
        and child in node.args
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"append", "appendleft", "extend"}
    ):
        names, stop = _target_names(node.func.value), True
    return names, stop


def _float_owner(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> list[str]:
    """Retain every financial container before granting the nearest feature binding."""
    owners: list[str] = []
    nearest: list[str] = []
    child = node
    while (current := parents.get(child)) is not None:
        names, stop = _owner_step(current, child)
        if not nearest and names:
            nearest = names
        owners.extend(names)
        if stop:
            break
        child = current
    money = [name for name in owners if _dimensional_owner(name)]
    if money:
        return list(dict.fromkeys(money))
    unbound = [name for name in owners if name.startswith("unbound ")]
    return unbound or nearest


def _float_findings(
    tree: ast.Module, label: str, resolver: Resolver, aliases: dict[str, str]
) -> list[Violation]:
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    findings = [
        Violation(row.path, row.line, "PLN-3", row.detail) for row in scan_money_floats(tree, label)
    ]
    float_types = _float_type_names(tree, resolver, aliases)
    for node in ast.walk(tree):
        names: list[str] = []
        scope = _scope(node, parents)
        if isinstance(node, ast.TypeAlias) and _has_float(
            node.value, resolver, aliases, float_types
        ):
            names = [node.name.id]
        elif isinstance(node, ast.AnnAssign) and _has_float(
            node.annotation, resolver, aliases, float_types
        ):
            names = _target_names(node.target)
        elif (
            isinstance(node, ast.arg)
            and node.annotation is not None
            and _has_float(node.annotation, resolver, aliases, float_types)
        ):
            names = [node.arg]
        elif (
            isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
            and node.returns is not None
            and _has_float(node.returns, resolver, aliases, float_types)
        ):
            names = ["return"]
            scope = ".".join(filter(None, (scope, node.name)))
        elif (isinstance(node, ast.Constant) and isinstance(node.value, float)) or (
            isinstance(node, ast.Call)
            and _qualified(node.func, resolver, aliases) in {"float", "builtins.float"}
        ):
            names = _float_owner(node, parents) or ["unbound float"]
        for name in names:
            if not _float_allowed(label, name, scope):
                money = bool(name_tokens(name) & MONEY_TOKENS)
                detail = f"float outside explicit dimensionless feature list: {scope}:{name}"
                findings.append(
                    Violation(
                        label,
                        getattr(node, "lineno", 1),
                        "PLN-3",
                        ("money " if money else "") + detail,
                    )
                )
    return findings


def _strings(node: ast.AST, literals: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    if isinstance(node, ast.Name):
        return literals.get(node.id, ())
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _strings(node.left, literals), _strings(node.right, literals)
        return tuple(a + b for a in left for b in right) if left and right else left + right
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return (node.value,)
    return tuple(
        value for child in ast.iter_child_nodes(node) for value in _strings(child, literals)
    )


def _write_findings(
    tree: ast.Module, label: str, resolver: Resolver, aliases: dict[str, str]
) -> list[Violation]:
    literals: dict[str, tuple[str, ...]] = {}
    assignments = [node for node in ast.walk(tree) if isinstance(node, ast.Assign | ast.AnnAssign)]
    for _ in range(len(assignments) + 1):
        for node in assignments:
            if node.value is not None:
                for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                    if isinstance(target, ast.Name):
                        literals[target.id] = _strings(node.value, literals)
    findings = []
    for operation in ast.walk(tree):
        values: tuple[str, ...] = ()
        if isinstance(operation, ast.Call):
            name = _qualified(operation.func, resolver, aliases) or ""
            terminal = name.rsplit(".", 1)[-1]
            if terminal in _WRITE_VERBS or terminal.startswith(
                ("set_", "write_", "update_", "patch_")
            ):
                values = _strings(operation, literals)
        elif isinstance(operation, ast.Subscript) and isinstance(
            operation.ctx, ast.Store | ast.Del
        ):
            values = _strings(operation.slice, literals)
        if any(value.startswith(_PROTECTED_KEYS) for value in values):
            findings.append(
                Violation(
                    label,
                    getattr(operation, "lineno", 1),
                    "PLN-7",
                    "protected configuration write key",
                )
            )
    return findings


def _members(node: ast.ClassDef) -> tuple[tuple[str, str], ...]:
    result = []
    for statement in node.body:
        if isinstance(statement, ast.Assign | ast.AnnAssign) and statement.value is not None:
            value = statement.value
            targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    text = (
                        value.value
                        if isinstance(value, ast.Constant) and isinstance(value.value, str)
                        else "<nonliteral>"
                    )
                    result.append((target.id, text))
    return tuple(result)


def _enum_findings(tree: ast.Module, label: str) -> list[Violation]:
    findings = []
    for pin in ENUM_PINS:
        if pin.path != label:
            continue
        classes = [
            node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == pin.name
        ]
        raw_members = _members(classes[0]) if len(classes) == 1 else ()
        members = tuple(member for member in raw_members if member[0] not in pin.ignored_members)
        enum_type = len(classes) == 1 and any(
            Resolver(tree).qualified(base) == "enum.StrEnum" for base in classes[0].bases
        )
        if (
            not enum_type
            or members[: len(pin.members)] != pin.members
            or len({value for _, value in members}) != len(members)
            or any(value == "<nonliteral>" for _, value in members)
        ):
            line = classes[0].lineno if classes else 1
            findings.append(Violation(label, line, "PLN-8", f"{pin.name} pinned prefix changed"))
        if pin.name == "ManageAction":
            for key, value in members:
                if key not in _MANAGE_ACTIONS or value != key:
                    findings.append(
                        Violation(
                            label, classes[0].lineno, "PLN-9", f"unapproved management action {key}"
                        )
                    )
    return findings


def _agent_imports(tree: ast.Module, label: str) -> list[Violation]:
    imports, dynamic = collect_imports(tree)
    findings = [Violation(label, line, "PLN-10", "nonliteral plans import") for line in dynamic]
    findings.extend(
        Violation(label, ref.line, "PLN-10", "plans import the agent")
        for ref in imports
        if ref.module == "trader.agent" or ref.module.startswith("trader.agent.")
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level and node.module:
            package = label.removeprefix("src/").split("/")[:-1]
            prefix = package[: len(package) - node.level + 1]
            module = ".".join((*prefix, node.module))
            if module == "trader.agent" or module.startswith("trader.agent."):
                findings.append(
                    Violation(label, node.lineno, "PLN-10", "relative plans import the agent")
                )
    return findings


def _reference_findings(
    tree: ast.Module, label: str, resolver: Resolver, aliases: dict[str, str]
) -> list[Violation]:
    findings = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name | ast.Attribute):
            name = _qualified(node, resolver, aliases)
            if name in _FORBIDDEN_CALLS or (
                name is not None and name.rsplit(".", 1)[-1] in NETWORK_CALL_NAMES
            ):
                findings.append(
                    Violation(
                        label, node.lineno, "PLN-1", "network/process/entropy reference in pure L0"
                    )
                )
    return findings


def _boundary_findings(
    call: ast.Call, label: str, resolver: Resolver, aliases: dict[str, str]
) -> list[Violation]:
    name = _qualified(call.func, resolver, aliases) or ""
    parts = name.split(".")
    terminal = parts[-1]
    findings = []
    constructor = terminal == "TradeIntent" or (
        terminal in _CONSTRUCTORS and len(parts) > 1 and parts[-2] == "TradeIntent"
    )
    if constructor and label not in TRADE_INTENT_HOMES:
        findings.append(
            Violation(
                label, call.lineno, "PLN-5", "TradeIntent constructed outside its exact homes"
            )
        )
    intake = terminal == "submit" and (
        label.startswith((PLAN_ROOT, INTEL_ROOT)) or "PlanIntake" in parts or "plan_intake" in parts
    )
    if intake and label not in SUBMIT_HOMES:
        findings.append(
            Violation(label, call.lineno, "PLN-4", "intake submission outside trigger/exits")
        )
    if intake and label.startswith(INTEL_ROOT):
        findings.append(Violation(label, call.lineno, "PLN-6", "intelligence calls the intake"))
    if (
        intake
        and label == PLAN_ROOT + "exits.py"
        and any(
            isinstance(part, ast.Attribute) and part.attr in _RISK_INCREASING
            for part in ast.walk(call)
        )
    ):
        findings.append(
            Violation(label, call.lineno, "PLN-4", "risk-increasing literal in exit submission")
        )
    return findings


def scan_plans_static(tree: ast.Module, label: str) -> list[Violation]:
    """Scan exact P10/P11 L0 leaves plus the named application/constructor boundaries."""
    resolver = Resolver(tree)
    aliases = _aliases(tree, resolver)
    findings = _enum_findings(tree, label)
    if label in L0_PLAN_FILES:
        findings.extend(_import_findings(tree, label))
        findings.extend(
            Violation(row.path, row.line, "PLN-2", row.detail)
            for row in scan_host_clock(tree, label)
        )
    if label in L0_PLAN_FILES or label in FLOAT_FILES:
        findings.extend(_float_findings(tree, label, resolver, aliases))
    if label.startswith((PLAN_ROOT, INTEL_ROOT)):
        findings.extend(_write_findings(tree, label, resolver, aliases))
    if label.startswith(PLAN_ROOT):
        findings.extend(_agent_imports(tree, label))
    if label in L0_PLAN_FILES:
        findings.extend(_reference_findings(tree, label, resolver, aliases))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            findings.extend(_boundary_findings(node, label, resolver, aliases))
    return sorted(set(findings))
