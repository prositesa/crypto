"""Static tripwires of the venue vocabulary (multi-venue plan .cache/mv-design/PLAN.md, task MV0).

``ContractVenue`` gained BYBIT_LINEAR and OKX_SWAP. Before that, 14 branches of the form
``X if venue is ContractVenue.USD_M else Y`` (or ``is COIN_M``) sat in Binance-only code (plan
check K1): appending a member would have sent Bybit and OKX to the COIN-M host and paths without a
word. Every such branch now calls ``trader_domain.venues.require_binance_segment`` on the same
value first, and these rules keep it so for every file of ``src/``:

    VEN-1  a binary branch over ``ContractVenue`` (a comparison ``is``, ``is not``, ``==``, ``!=``,
           ``in`` or ``not in`` with a member, or a ``case`` pattern of a member) outside
           ``GUARDED_BRANCHES``, or inside it without a ``require_binance_segment`` call on the
           compared value on an earlier line of the same function. (Task MV1 replaced the two
           branches of the Phase 4 risk inputs by the total per-segment table
           ``risk_inputs._SEGMENT_RULES``; no branch is pending any more.)
    VEN-2  an iteration over ``ContractVenue`` itself (``for x in ContractVenue``, a comprehension
           over it, ``list(ContractVenue)``, ``dict.fromkeys(ContractVenue, ...)`` and the like)
           outside ``ITERATION_FILES``: a Binance-only loop iterates ``BINANCE_SEGMENTS``.
    VEN-3  a mapping literal keyed by ``ContractVenue`` members that is neither TOTAL (every
           member) nor Binance-scoped (exactly the members of ``BINANCE_SEGMENTS``, and named in
           ``BINANCE_SCOPED_MAPPINGS``); the named ones are checked again at run time.
    VEN-4  the text ``fapi`` or ``dapi`` (any case) or ``binance`` (lower case), and, from the
           Kraken task KR0 (.cache/kr-design/PLAN.md), ``kraken`` (lower case) or ``xbt`` or
           ``futures.kraken`` (any case), in a string, an identifier or a comment of an L0 venue
           or risk module (``risk_*.py``, ``venue*.py``, ``coin_map.py``, ``two_leg.py``,
           ``settlement.py``, ``xv.py``); docstrings are prose and are not scanned, the guard's
           own name ``require_binance_segment`` is allowed, and so is each exact (file,
           identifier) pair of ``ALLOWED_KRAKEN_KERNELS`` (the five Kraken spot-margin kernels
           of ``risk_cash.py``, FV plan task FV2, written before the Kraken words joined, and
           the KRAKEN_PF liquidation line ``kraken_isolated_line`` of ``venue_liquidation.py``,
           named by Kraken task KR1; pinned below, each must still be defined in its file).

A MEMBER is any spelling of one (mutation review of MV0, finding MUT-MV-02: three planted two-way
branches, by a value string, through an alias of the enum and by a ``match`` on ``venue.value``,
passed every rule): ``ContractVenue.X``; the same through any name the module binds to the enum
(``import ... as``, ``segment = ContractVenue``, a chain of them) or through an attribute that names
it (``contract_family.ContractVenue.X``); ``ContractVenue("X")``, ``ContractVenue["X"]`` and
``getattr(ContractVenue, "X")``; a name the module binds to a member (``S = ContractVenue.X``); a
``tuple``, ``list``, ``set`` or ``frozenset`` of members; and a string constant equal to a member's
value or name (a ``StrEnum`` member equals its value: ``venue == "USD_M"``, ``case "USD_M":``, a
mapping keyed by ``"USD_M"``). A compared ``x.value`` or ``x.name`` is the value ``x`` for the guard
check. VEN-2 finds the enum through the same names.

The rules are proven able to fail first (one violating snippet each, and the mutation M0-8 of the
plan: a new unguarded branch in a scratch file of ``src/``), then applied to the real tree. The
tables of ``trader_domain.venues`` and ``trader_domain.contract_family`` are checked for totality.
"""

import ast
import importlib
import io
import re
import tokenize
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from types import MappingProxyType
from typing import Final

import pytest

from tests.architecture.rules.sources import (
    SRC_ROOT,
    Violation,
    label_of,
    python_files,
    rules_of,
    scan_files,
    scan_text,
)
from tests.conftest import PROJECT_ROOT
from trader_domain import contract_family, outcomes, risk_inputs, venues
from trader_domain.contract_family import ContractVenue, QuantityUnit
from trader_domain.venues import (
    BINANCE_SEGMENTS,
    SEGMENTS_OF,
    VENUE_DESCRIPTORS,
    MarginModel,
    VenueId,
    margin_model_of,
    quantity_unit_of,
    venue_of,
)

ENUM_NAME: Final = "ContractVenue"
GUARD: Final = "require_binance_segment"
_MARKET_ENDPOINTS = "src/trader/adapters/binance/market_endpoints.py"
_RESTMETER = "src/trader/marketdata/restmeter.py"
_FACTS = "src/trader/admin/ctl/marketcheck/facts.py"
_RISK_INPUTS = "src/trader_domain/risk_inputs.py"
_RISK_VERIFY = "src/trader_domain/risk_verify.py"
_OUTCOMES = "src/trader_domain/outcomes.py"
_EXEC_MACHINE = "src/trader_domain/exec_machine.py"

# H2's independent cash primitive compares validated MarginModel.value, not ContractVenue.
# Those two modeled values happen to share the enum's spelling. This exact row is not a
# segment-branch grant: its operand, preceding typed lineage and one occurrence are checked.
TYPED_MARGIN_MODEL_BRANCHES: Final = MappingProxyType(
    {
        (_RISK_VERIFY, "approval_pool_requirement_usd"): (
            "model",
            "spec",
            frozenset({"BYBIT_LINEAR", "OKX_SWAP"}),
        )
    }
)

# AR-SB-02: trader_safebox may not import trader_domain, so the SafeBox's closed-request check
# of the CORE-CUSTODY-V1 local read (255487e876) cannot call require_binance_segment. This
# exact row is not a segment-branch grant: the one comparison is exempt only as a direct operand
# of the `or` test of an `if` whose whole body is `return None` and that has no else (it can
# only refuse, never route), and only while it occurs once in its scope.
_SAFEBOX_VERBS = "src/trader_safebox/gate/verbs.py"
SAFEBOX_CLOSED_REFUSALS: Final = MappingProxyType(
    {(_SAFEBOX_VERBS, "GateRead.__call__"): "segment != 'USD_M'"}
)

# VEN-1: original14 K1 sites and E1 write rejection remain after retiring funding-history.

# R17: exact native Binance/PAPER owners and statistics DATA; each has its real early guard.
NATIVE_PAPER_GUARDED_BRANCHES: Final = frozenset(
    {
        ("src/trader/risk/native_paper.py", "NativeMarketQuotes.refresh"),
        (
            "src/trader/sys/service/paper_financial_source.py",
            "_native_quote_refresh_adapter.refresh",
        ),
        ("src/trader/sys/service/paper_financial_source.py", "_native_quote_quote_adapter.quote"),
        ("src/trader/sys/service/binance_capabilities.py", "NativeBinanceCapabilities.snapshot"),
        ("src/trader/sys/service/execution_bootstrap.py", "_paper_keys"),
        ("src/trader/sys/service/paper_financial_source.py", "NativePaperFinancialSource.__init__"),
        ("src/trader/sys/service/paper_funding.py", "_snapshot"),
        ("src/trader/sys/service/paper_funding.py", "NativePaperFunding.__init__"),
        ("src/trader/sys/service/paper_plans.py", "NativePaperPlans.__init__"),
        ("src/trader/sys/service/paper_profiles.py", "native_usdm_paper_profile"),
        ("src/trader/sys/service/paper_recovery.py", "_joined_flat_census"),
        ("src/trader/sys/service/paper_service.py", "NativePaperService.__init__"),
        ("src/trader_domain/paper_native_flat.py", "NativeFlatInstrumentGenesis.paper_only"),
        ("src/trader_domain/usdm_funding_history.py", "_instrument"),
        (
            "src/trader/sys/service/paper_financial_source.py",
            "NativePaperFinancialSource._check_unexposed_market_source",
        ),
        ("src/trader_domain/market_models.py", "UsdMQuoteStatistics24h.__post_init__"),
        ("src/trader_domain/market_models.py", "HubQuoteStatistics24hRead.__post_init__"),
    }
)

TRADE_DISPLAY_GUARDED_BRANCHES: Final = frozenset(
    {("src/trader/adapters/binance/parse_market_rest.py", "parse_trade_tickers_24h")}
)

RECOVERY_GUARDED_BRANCHES: Final = frozenset(
    {
        (
            "src/trader/sys/service/recon_runtime.py",
            "NativeLocalStateSource.observe_account_positions",
        ),
        ("src/trader_domain/recovered_primary.py", "RecoveredAccountProtection.covers"),
        ("src/trader/store/repos/primary_recovery.py", "_decode_account_clock_receipts"),
        ("src/trader/store/repos/primary_recovery.py", "_record_account_clock_receipts"),
        (
            "src/trader/sys/service/recovered_management.py",
            "RecoveredManagementPackSource.__init__",
        ),
    }
)

SESSION_STREAM_GUARDED_BRANCHES: Final = frozenset(
    {("src/trader/adapters/binance/user_stream.py", "_decode_user_frame")}
)


GUARDED_BRANCHES: Final = (
    frozenset(
        {
            (_MARKET_ENDPOINTS, "_host_of"),
            (_MARKET_ENDPOINTS, "exchange_info_endpoint"),
            (_MARKET_ENDPOINTS, "book_ticker_endpoint"),
            (_MARKET_ENDPOINTS, "premium_index_endpoint"),
            ("src/trader/adapters/binance/parse_instrument_risk.py", "_spec"),
            ("src/trader/adapters/binance/parse_market_rest.py", "_contract_record"),
            ("src/trader/admin/ctl/market_render_history.py", "candles_lines"),
            ("src/trader/admin/ctl/market_render_observe.py", "_depth_lines"),
            (_RESTMETER, "MeteredRest.fetch_book_tickers"),
            (_RESTMETER, "MeteredRest.fetch_mark_prices"),
            ("src/trader/admin/ctl/marketcheck/checks_listing.py", "check_listing_cross"),
            (_FACTS, "MarketFacts.listing_of"),
            (_FACTS, "MarketFacts.book_of"),
            ("src/trader_domain/market_models.py", "stream_host_for"),
            (_OUTCOMES, "_write_rejection"),
            (_EXEC_MACHINE, "_algo_binance_queries"),
            ("src/trader_domain/binance_write.py", "_number"),
            ("src/trader_domain/binance_write.py", "_amend_params"),
            ("src/trader_domain/binance_write.py", "_gate_shape"),
        }
    )
    | NATIVE_PAPER_GUARDED_BRANCHES
    | TRADE_DISPLAY_GUARDED_BRANCHES
    | RECOVERY_GUARDED_BRANCHES
    | SESSION_STREAM_GUARDED_BRANCHES
)
# VEN-2: the vocabulary modules, where a total table may be built by iterating the enum.
ITERATION_FILES: Final = frozenset(
    {"src/trader_domain/contract_family.py", "src/trader_domain/venues.py"}
)
ITERATING_CALLS: Final = frozenset(
    {"list", "tuple", "set", "frozenset", "sorted", "enumerate", "iter", "fromkeys", "sampled_from"}
)
# VEN-3: the mappings keyed by exactly the two Binance segments, as (file, name).
BINANCE_SCOPED_MAPPINGS: Final = frozenset(
    {
        ("src/trader/adapters/binance/parse_instrument_risk.py", "_STATUS_KEYS"),
        ("src/trader/adapters/binance/parse_instrument_risk.py", "_OTHER_STATUS_KEYS"),
        ("src/trader/adapters/binance/parse_market_rest.py", "_STATUS_KEYS"),
        ("src/trader/adapters/binance/parse_market_rest.py", "_OTHER_STATUS_KEYS"),
        ("src/trader/admin/ctl/market_render_observe.py", "_REST_HOST"),
        ("src/trader/marketdata/book_sync.py", "_VENUE_TAGS"),
        ("src/trader/marketdata/state.py", "_VENUE_TAGS"),
        (_RESTMETER, "_HOSTS"),
        (_OUTCOMES, "WRITE_REJECTED_EXTRA"),
        (_OUTCOMES, "WRITE_INDETERMINATE_EXTRA"),
        (_OUTCOMES, "_WRITE_CLOCK"),
        (_OUTCOMES, "_WRITE_CONFLICT"),
        (_OUTCOMES, "_WRITE_REJECTION_RULES"),
        ("src/trader_safebox/gate/listenkey.py", "LISTEN_ROWS"),  # SI5: sbox's own user stream
        ("src/trader/adapters/binance/recon_reads.py", "SEGMENT_PROFILES"),  # P5 E8 gate.read
        # SI6 (si-design PLAN 4.5 B1-B4, 4.6): the backstops' Binance allow-list row prefixes.
        ("src/trader_safebox/guard/shell.py", "BINANCE_ROW_PREFIX"),
        # P5 PLAN E15 / section 8: the PaperVenue latency samples the hub's REST round trips per
        # Binance host (fapi and dapi separately); MV PLAN MV0 "Binance-scoped through
        # BINANCE_SEGMENTS".
        ("src/trader/adapters/paper/settings.py", "_RTT_HOSTS"),
    }
)
# VEN-4 (the Kraken words, settlement.py and xv.py: Kraken task KR0).
L0_VENUE_GLOBS: Final = (
    "risk_*.py",
    "venue*.py",
    "coin_map.py",
    "two_leg.py",
    "settlement.py",
    "xv.py",
)
FAPI_DAPI: Final = re.compile(r"(?i)fapi|dapi")
BINANCE_WORD: Final = re.compile(r"binance")
# ``kraken`` in lower case (the venue's value KRAKEN and its name Kraken are words of the
# vocabulary, as BINANCE and Binance are); ``xbt`` (Kraken's name of BTC, as in PF_XBTUSD) and the
# host fragment ``futures.kraken`` in any case.
KRAKEN_WORDS: Final = re.compile(r"kraken|(?i:xbt|futures\.kraken)")
ALLOWED_IDENTIFIERS: Final = frozenset({GUARD})
_RISK_CASH = "src/trader_domain/risk_cash.py"
_VENUE_LIQUIDATION = "src/trader_domain/venue_liquidation.py"
# The exact (file, identifier) pairs that may hold a Kraken word: identifiers only (never a string
# or a comment), each pinned below and each still defined in its own file (a test below), so a
# row can never hide a new name. Today: the Kraken spot-margin kernels of the FV plan
# (.cache/fv-design/PLAN.md sections 7.1 and 7.2, task FV2), named before task KR0 made
# ``kraken`` a VEN-4 word. A later task that names a Kraken function in an L0 venue module adds
# its pair here and to the pin, or uses a venue-neutral name: Kraken task KR1 added the KRAKEN_PF
# liquidation line of venue_liquidation.py under the name its plan gives it, and every other
# module reaches it through the venue-neutral ``isolated_line`` table (no other pair needed).
ALLOWED_KRAKEN_KERNELS: Final = frozenset(
    {
        (_RISK_CASH, "kraken_hourly_rate"),
        (_RISK_CASH, "kraken_ml_long"),
        (_RISK_CASH, "kraken_ml_short"),
        (_RISK_CASH, "kraken_margin_level"),
        (_RISK_CASH, "_kraken_stop"),
        (_VENUE_LIQUIDATION, "kraken_isolated_line"),
    }
)

SRC_CODE = python_files("src")


# --- the scanner ----------------------------------------------------------------------------


# Every spelling of a member as text: its value and its name (equal today; both are matched).
MEMBER_TEXTS: Final = {member.value: member.name for member in ContractVenue} | {
    member.name: member.name for member in ContractVenue
}
_COLLECTION_CALLS: Final = frozenset({"tuple", "list", "set", "frozenset"})


@dataclass(frozen=True, slots=True)
class EnumNames:
    """The names a module binds to the enum, and the names it binds to one member."""

    enum: frozenset[str]
    members: Mapping[str, str]


def _refers_to_enum(node: ast.AST | None, names: EnumNames) -> bool:
    """``ContractVenue``, a name bound to it, or an attribute naming it (``cf.ContractVenue``)."""
    if isinstance(node, ast.Name):
        return node.id in names.enum
    return isinstance(node, ast.Attribute) and node.attr == ENUM_NAME


def _assignments(tree: ast.Module) -> Iterator[tuple[list[ast.expr], ast.expr]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            yield list(node.targets), node.value
        elif isinstance(node, ast.AnnAssign | ast.NamedExpr) and node.value is not None:
            yield [node.target], node.value


def enum_names(tree: ast.Module) -> EnumNames:
    """``ContractVenue`` and every name the module binds to it (``import ... as``, assignments and
    chains of them), and every name it binds to a member (``S = ContractVenue.USD_M``)."""
    enum = {ENUM_NAME}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            enum.update(a.asname for a in node.names if a.name == ENUM_NAME and a.asname)
    members: dict[str, str] = {}
    changed = True
    while changed:
        changed = False
        names = EnumNames(frozenset(enum), MappingProxyType(dict(members)))
        for targets, value in _assignments(tree):
            bound = [target.id for target in targets if isinstance(target, ast.Name)]
            member = _member(value, names)
            for name in bound:
                if _refers_to_enum(value, names) and name not in enum:
                    enum.add(name)
                    changed = True
                elif member is not None and members.get(name) != member:
                    members[name] = member
                    changed = True
    return EnumNames(frozenset(enum), MappingProxyType(members))


def _text_of(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return MEMBER_TEXTS.get(node.value)
    return None


def _called_member(node: ast.Call, names: EnumNames) -> str | None:
    """``ContractVenue("X")`` and ``getattr(ContractVenue, "X")``."""
    if node.args and _refers_to_enum(node.func, names):
        return _text_of(node.args[0])
    getter = isinstance(node.func, ast.Name) and node.func.id == "getattr"
    if getter and len(node.args) > 1 and _refers_to_enum(node.args[0], names):
        return _text_of(node.args[1])
    return None


def _member(node: ast.AST | None, names: EnumNames) -> str | None:
    """The member name ``node`` spells (see the module docstring), else None."""
    if isinstance(node, ast.Name):
        return names.members.get(node.id)
    if isinstance(node, ast.Attribute) and _refers_to_enum(node.value, names):
        return node.attr if node.attr in MEMBER_TEXTS else None
    if isinstance(node, ast.Subscript) and _refers_to_enum(node.value, names):
        return _text_of(node.slice)
    if isinstance(node, ast.Call):
        return _called_member(node, names)
    return _text_of(node)


def _is_member(node: ast.AST | None, names: EnumNames) -> bool:
    return _member(node, names) is not None


def _members_of(node: ast.expr, names: EnumNames) -> list[str]:
    """The member names in ``node`` when it is a member or a collection of members."""
    single = _member(node, names)
    if single is not None:
        return [single]
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _COLLECTION_CALLS
        and len(node.args) == 1
    ):
        return _members_of(node.args[0], names)
    if isinstance(node, ast.Tuple | ast.List | ast.Set):
        return [name for element in node.elts if (name := _member(element, names)) is not None]
    return []


def _compared(node: ast.expr | None) -> ast.expr | None:
    """``x`` for ``x.value`` and ``x.name`` (the member's text), else the node itself."""
    if isinstance(node, ast.Attribute) and node.attr in {"value", "name"}:
        return node.value
    return node


class _Scopes(ast.NodeVisitor):
    """Every node of a module with the qualified name of the function or class that holds it."""

    def __init__(self) -> None:
        self.found: list[tuple[str, ast.AST]] = []
        self._stack: list[str] = []

    def visit(self, node: ast.AST) -> None:
        name = getattr(node, "name", None)
        scoped = isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
        if scoped and isinstance(name, str):
            self._stack.append(name)
        self.found.append((".".join(self._stack), node))
        self.generic_visit(node)
        if scoped:
            self._stack.pop()


def _scoped_nodes(tree: ast.Module) -> list[tuple[str, ast.AST]]:
    scopes = _Scopes()
    scopes.visit(tree)
    return scopes.found


def _branch_nodes(
    tree: ast.Module,
) -> Iterator[tuple[str, ast.Compare | ast.MatchValue, ast.expr | None]]:
    """Keep the exact comparison identity, including two comparisons on one source line."""
    names = enum_names(tree)
    for scope, node in _scoped_nodes(tree):
        if isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
            if any(_members_of(operand, names) for operand in operands):
                other = next((item for item in operands if not _members_of(item, names)), None)
                yield scope, node, _compared(other)
        elif isinstance(node, ast.MatchValue) and _is_member(node.value, names):
            yield scope, node, None


def _branches(tree: ast.Module) -> Iterator[tuple[str, int, ast.expr | None]]:
    """Preserve the existing (qualified scope, line, compared value) scanner API."""
    for scope, node, value in _branch_nodes(tree):
        yield scope, node.lineno, value


def _guards(tree: ast.Module) -> dict[str, list[tuple[int, str]]]:
    """Per scope: (line, dumped argument) of every ``require_binance_segment(x)`` call."""
    found: dict[str, list[tuple[int, str]]] = {}
    for scope, node in _scoped_nodes(tree):
        if isinstance(node, ast.Call) and node.args:
            func = node.func
            called = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
            if called == GUARD:
                found.setdefault(scope, []).append((node.lineno, ast.dump(node.args[0])))
    return found


def _guarded(guards: list[tuple[int, str]], line: int, value: ast.expr | None) -> bool:
    if value is None:
        return False
    wanted = ast.dump(value)
    return any(guard_line < line and argument == wanted for guard_line, argument in guards)


def _same_expression(node: ast.AST, source: str) -> bool:
    return ast.dump(node) == ast.dump(ast.parse(source, mode="eval").body)


def _margin_type_guard(node: ast.stmt, subject: str) -> bool:
    if not isinstance(node, ast.If) or node.orelse or len(node.body) != 1:
        return False
    failure = node.body[0]
    return (
        _same_expression(node.test, f"type({subject}.margin_model) is not MarginModel")
        and isinstance(failure, ast.Raise)
        and isinstance(failure.exc, ast.Call)
        and isinstance(failure.exc.func, ast.Name)
        and failure.exc.func.id == "TypeError"
    )


def _margin_comparison(node: ast.AST, operand: str, members: frozenset[str]) -> bool:
    if not isinstance(node, ast.Compare) or len(node.ops) != 1:
        return False
    if not isinstance(node.ops[0], ast.In) or not _same_expression(node.left, operand):
        return False
    values = node.comparators[0]
    if not isinstance(values, ast.Set) or len(values.elts) != len(members):
        return False
    return (
        all(isinstance(item, ast.Constant) and type(item.value) is str for item in values.elts)
        and {item.value for item in values.elts if isinstance(item, ast.Constant)} == members
    )


def _margin_lineage(
    function: ast.FunctionDef, comparison: ast.AST, operand: str, subject: str
) -> bool:
    branches = [
        index
        for index, statement in enumerate(function.body)
        if isinstance(statement, ast.If) and statement.test is comparison
    ]
    if len(branches) != 1:
        return False
    before = function.body[: branches[0]]
    guards = [
        index for index, statement in enumerate(before) if _margin_type_guard(statement, subject)
    ]
    bindings = [
        index
        for index, statement in enumerate(before)
        if isinstance(statement, ast.Assign)
        and len(statement.targets) == 1
        and isinstance(statement.targets[0], ast.Name)
        and statement.targets[0].id == operand
        and _same_expression(statement.value, f"{subject}.margin_model.value")
    ]
    writes = [
        node.id
        for statement in before
        for node in ast.walk(statement)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del)
    ]
    return (
        len(guards) == len(bindings) == 1
        and guards[0] < bindings[0]
        and writes.count(operand) == 1
        and subject not in writes
        and not any(
            isinstance(node, ast.Attribute)
            and isinstance(node.ctx, ast.Store | ast.Del)
            and ast.unparse(node).startswith(subject + ".")
            for statement in before
            for node in ast.walk(statement)
        )
    )


def _binding_names(nodes: Iterator[ast.AST]) -> list[str]:
    found: list[str] = []
    for node in nodes:
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
            found.append(node.id)
        elif isinstance(node, ast.arg):
            found.append(node.arg)
        elif isinstance(node, ast.Import | ast.ImportFrom):
            found.extend(alias.asname or alias.name.split(".")[0] for alias in node.names)
        elif (
            isinstance(
                node,
                ast.FunctionDef
                | ast.AsyncFunctionDef
                | ast.ClassDef
                | ast.ExceptHandler
                | ast.MatchAs
                | ast.MatchStar,
            )
            and node.name
        ):
            found.append(node.name)
    return found


def _margin_model_identity(tree: ast.Module, function: ast.FunctionDef) -> bool:
    imported = [
        alias
        for node in tree.body
        if isinstance(node, ast.ImportFrom)
        and node.level == 0
        and node.module == "trader_domain.venues"
        for alias in node.names
        if alias.name == "MarginModel" and alias.asname is None
    ]
    module_names = _binding_names(
        node
        for scope, node in _scoped_nodes(tree)
        if not scope
        or (
            isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
            and scope == node.name
        )
    )
    local_names = _binding_names(ast.walk(function))
    return (
        len(imported) == 1
        and module_names.count("MarginModel") == 1
        and not {"type", "*"}.intersection(module_names)
        and not {"MarginModel", "type"}.intersection(local_names)
    )


def _typed_margin_branches(tree: ast.Module, label: str) -> set[ast.Compare]:
    found: set[ast.Compare] = set()
    for scope, function in _scoped_nodes(tree):
        registration = TYPED_MARGIN_MODEL_BRANCHES.get((label, scope))
        if registration is None or not isinstance(function, ast.FunctionDef):
            continue
        if not _margin_model_identity(tree, function):
            continue
        operand, subject, members = registration
        comparisons = [
            node
            for node in ast.walk(function)
            if isinstance(node, ast.Compare) and _margin_comparison(node, operand, members)
        ]
        if len(comparisons) == 1 and _margin_lineage(function, comparisons[0], operand, subject):
            found.add(comparisons[0])
    return found


_RETURN_NONE: Final = ast.dump(ast.parse("return None").body[0])


def _closed_refusals(tree: ast.Module, label: str) -> set[ast.Compare]:
    """The registered SafeBox refusal operand of its scope, when it can only refuse."""
    found: set[ast.Compare] = set()
    scoped = _scoped_nodes(tree)
    for site, text in SAFEBOX_CLOSED_REFUSALS.items():
        if site[0] != label:
            continue
        nodes = [node for scope, node in scoped if scope == site[1]]
        matches = [
            node for node in nodes if isinstance(node, ast.Compare) and ast.unparse(node) == text
        ]
        refusing = {
            id(operand)
            for node in nodes
            if isinstance(node, ast.If)
            and not node.orelse
            and [ast.dump(item) for item in node.body] == [_RETURN_NONE]
            and isinstance(node.test, ast.BoolOp)
            and isinstance(node.test.op, ast.Or)
            for operand in node.test.values
        }
        if len(matches) == 1 and id(matches[0]) in refusing:
            found.add(matches[0])
    return found


def scan_branches(tree: ast.Module, label: str) -> list[Violation]:
    """VEN-1 over one module."""
    guards = _guards(tree)
    typed_models = _typed_margin_branches(tree, label)
    closed_refusals = _closed_refusals(tree, label)
    findings: list[Violation] = []
    for scope, node, value in _branch_nodes(tree):
        if node in typed_models or node in closed_refusals:
            continue
        line = node.lineno
        site = (label, scope)
        if site not in GUARDED_BRANCHES:
            findings.append(Violation(label, line, "VEN-1", f"unlisted branch in {scope or '-'}"))
        elif not _guarded(guards.get(scope, []), line, value):
            findings.append(Violation(label, line, "VEN-1", f"unguarded branch in {scope}"))
    return findings


def _call_name(node: ast.Call) -> str | None:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    return func.attr if isinstance(func, ast.Attribute) else None


def scan_iterations(tree: ast.Module, label: str) -> list[Violation]:
    """VEN-2 over one module."""
    if label in ITERATION_FILES:
        return []
    names = enum_names(tree)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        iterated: list[ast.expr] = []
        if isinstance(node, ast.For | ast.AsyncFor | ast.comprehension):
            iterated.append(node.iter)
        elif isinstance(node, ast.Call) and _call_name(node) in ITERATING_CALLS:
            iterated.extend(node.args)
        findings.extend(
            Violation(label, getattr(node, "lineno", 0), "VEN-2", f"iterates {ENUM_NAME}")
            for item in iterated
            if _refers_to_enum(item, names)
        )
    return findings


def _mapping_names(tree: ast.Module) -> dict[int, str]:
    """id of every dict display inside an assignment, to the name it is assigned to."""
    names: dict[int, str] = {}
    for node in ast.walk(tree):
        target: ast.expr | None = None
        value: ast.expr | None = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        elif isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        if target is None or value is None:
            continue
        name = target.id if isinstance(target, ast.Name) else getattr(target, "attr", None)
        if isinstance(name, str):
            for inner in ast.walk(value):
                if isinstance(inner, ast.Dict):
                    names.setdefault(id(inner), name)
    return names


def scan_mappings(tree: ast.Module, label: str) -> list[Violation]:
    """VEN-3 over one module."""
    every = {member.name for member in ContractVenue}
    binance = {member.name for member in BINANCE_SEGMENTS}
    assigned = _mapping_names(tree)
    names = enum_names(tree)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        keys = [member for key in node.keys if (member := _member(key, names)) is not None]
        if not keys:
            continue
        name = assigned.get(id(node), "-")
        if set(keys) == every and len(keys) == len(node.keys):
            continue
        if set(keys) == binance and (label, name) in BINANCE_SCOPED_MAPPINGS:
            continue
        findings.append(
            Violation(label, node.lineno, "VEN-3", f"{name} keyed by {', '.join(sorted(keys))}")
        )
    return findings


def _docstring_ids(tree: ast.Module) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    # attribute docstrings: a bare string statement right after an assignment
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list):
            for before, after in pairwise(body):
                if (
                    isinstance(before, ast.Assign | ast.AnnAssign)
                    and isinstance(after, ast.Expr)
                    and isinstance(after.value, ast.Constant)
                    and isinstance(after.value.value, str)
                ):
                    ids.add(id(after.value))
    return ids


def _export_ids(tree: ast.Module) -> set[int]:
    """The string constants of ``__all__`` (names spelled as text)."""
    ids: set[int] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets
        ):
            ids.update(id(inner) for inner in ast.walk(node.value))
    return ids


def _binance_text(text: str) -> bool:
    return bool(FAPI_DAPI.search(text) or BINANCE_WORD.search(text))


def _kraken_text(text: str) -> bool:
    return KRAKEN_WORDS.search(text) is not None


def _venue_text(text: str) -> bool:
    return _binance_text(text) or _kraken_text(text)


def _forbidden_name(label: str, name: str) -> bool:
    if name in ALLOWED_IDENTIFIERS:
        return False
    kraken = _kraken_text(name) and (label, name) not in ALLOWED_KRAKEN_KERNELS
    return _binance_text(name) or kraken


def _identifier_names(node: ast.AST) -> list[str]:
    return [
        value
        for field in ("name", "id", "attr", "arg", "asname", "module")
        if isinstance(value := getattr(node, field, None), str)
    ]


def scan_venue_text(tree: ast.Module, label: str, source: str = "") -> list[Violation]:
    """VEN-4 over one module (``source`` adds the comments)."""
    skip = _docstring_ids(tree) | _export_ids(tree)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str | bytes):
            if id(node) in skip:
                continue
            text = node.value if isinstance(node.value, str) else node.value.decode("latin-1")
            if _venue_text(text):
                findings.append(Violation(label, node.lineno, "VEN-4", f"text {text[:40]!r}"))
        findings.extend(
            Violation(label, getattr(node, "lineno", 0), "VEN-4", f"name {name}")
            for name in _identifier_names(node)
            if _forbidden_name(label, name)
        )
    findings.extend(
        Violation(label, token.start[0], "VEN-4", "comment")
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type == tokenize.COMMENT and _venue_text(token.string)
    )
    return findings


def _l0_venue_files(root: Path = SRC_ROOT / "trader_domain") -> list[Path]:
    return sorted({path for pattern in L0_VENUE_GLOBS for path in root.glob(pattern)})


def _scan_venue_files(paths: list[Path]) -> list[Violation]:
    findings: list[Violation] = []
    for path in paths:
        source = path.read_text(encoding="utf-8")
        findings += scan_venue_text(ast.parse(source), label_of(path), source)
    return sorted(findings)


def _render(findings: list[Violation]) -> list[str]:
    return [finding.render() for finding in findings]


# --- the rules can fail ----------------------------------------------------------------------

_ENDPOINTS_LABEL = _MARKET_ENDPOINTS
VIOLATING: list[tuple[str, str, str, str]] = [
    (
        "funding-history listed site without its guard",
        "src/trader_domain/funding_history.py",
        "def _instrument(venue, symbol):\n    return venue is not ContractVenue.COIN_M\n",
        "VEN-1",
    ),
    (
        "funding-history guard on the wrong operand",
        "src/trader_domain/funding_history.py",
        (
            "def _instrument(venue, symbol):\n    require_binance_segment(symbol)\n"
            "    return venue is not ContractVenue.COIN_M\n"
        ),
        "VEN-1",
    ),
    (
        "an unguarded branch in a scratch file (mutation M0-8)",
        "src/trader/marketdata/scratch_mv0.py",
        "def f(v):\n    return 1 if v is ContractVenue.USD_M else 2\n",
        "VEN-1",
    ),
    (
        "a listed site without its guard",
        _ENDPOINTS_LABEL,
        "def _host_of(venue):\n    return 1 if venue is ContractVenue.USD_M else 2\n",
        "VEN-1",
    ),
    (
        "a guard after the branch",
        _ENDPOINTS_LABEL,
        (
            "def _host_of(venue):\n    x = 1 if venue is ContractVenue.USD_M else 2\n"
            "    require_binance_segment(venue)\n    return x\n"
        ),
        "VEN-1",
    ),
    (
        "a guard on another value",
        _ENDPOINTS_LABEL,
        (
            "def _host_of(venue, other):\n    require_binance_segment(other)\n"
            "    return 1 if venue is ContractVenue.USD_M else 2\n"
        ),
        "VEN-1",
    ),
    ("an equality branch", "src/x.py", "y = v == ContractVenue.COIN_M\n", "VEN-1"),
    ("a not-equal branch", "src/x.py", "y = v != ContractVenue.COIN_M\n", "VEN-1"),
    ("an is-not branch", "src/x.py", "y = v is not ContractVenue.USD_M\n", "VEN-1"),
    ("a membership branch", "src/x.py", "y = v in (ContractVenue.USD_M,)\n", "VEN-1"),
    (
        "a match on a member",
        "src/x.py",
        "match v:\n    case ContractVenue.COIN_M:\n        pass\n",
        "VEN-1",
    ),
    ("a for loop over the enum", "src/x.py", "for v in ContractVenue:\n    pass\n", "VEN-2"),
    ("a comprehension over the enum", "src/x.py", "x = [v for v in ContractVenue]\n", "VEN-2"),
    ("a list of the enum", "src/x.py", "x = list(ContractVenue)\n", "VEN-2"),
    ("a fromkeys of the enum", "src/x.py", "x = dict.fromkeys(ContractVenue, 0)\n", "VEN-2"),
    (
        "a mapping of two members not listed",
        "src/x.py",
        "M = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2}\n",
        "VEN-3",
    ),
    (
        "a mapping of one member",
        "src/x.py",
        "M = {ContractVenue.USD_M: 1}\n",
        "VEN-3",
    ),
    (
        "a listed Binance mapping with a third member",
        _RESTMETER,
        "_HOSTS = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2, ContractVenue.OKX_SWAP: 3}\n",
        "VEN-3",
    ),
    # finding MUT-MV-02: the three planted bypasses of the review, verbatim (restmeter.py)
    (
        "review mutant P02: a branch by the value string",
        _RESTMETER,
        (
            "def _host_by_value(venue: ContractVenue) -> str:\n"
            '    """Reviewer mutant P02."""\n'
            '    return HOST_FAPI if venue == "USD_M" else HOST_DAPI\n'
        ),
        "VEN-1",
    ),
    (
        "review mutant P03: a branch through an alias of the enum",
        _RESTMETER,
        (
            "def _host_by_alias(venue: ContractVenue) -> str:\n"
            '    """Reviewer mutant P03."""\n'
            "    segment = ContractVenue\n"
            "    return HOST_FAPI if venue is segment.USD_M else HOST_DAPI\n"
        ),
        "VEN-1",
    ),
    (
        "review mutant P04: a match on the member's value",
        _RESTMETER,
        (
            "def _host_by_match(venue: ContractVenue) -> str:\n"
            '    """Reviewer mutant P04."""\n'
            "    match venue.value:\n"
            '        case "USD_M":\n'
            "            return HOST_FAPI\n"
            "        case _:\n"
            "            return HOST_DAPI\n"
        ),
        "VEN-1",
    ),
    (
        "a branch through an import alias",
        "src/x.py",
        "from trader_domain.contract_family import ContractVenue as CV\ny = v is CV.COIN_M\n",
        "VEN-1",
    ),
    (
        "a branch through a chain of aliases",
        "src/x.py",
        "A = ContractVenue\nB: type = A\ny = v is B.COIN_M\n",
        "VEN-1",
    ),
    (
        "a branch through the module attribute",
        "src/x.py",
        "y = v is contract_family.ContractVenue.USD_M\n",
        "VEN-1",
    ),
    (
        "a branch through a name bound to a member",
        "src/x.py",
        "S = ContractVenue.USD_M\nT = S\ny = v is T\n",
        "VEN-1",
    ),
    ("a branch by the name string", "src/x.py", 'y = v.name == "COIN_M"\n', "VEN-1"),
    ("a branch by the enum call", "src/x.py", 'y = v is ContractVenue("USD_M")\n', "VEN-1"),
    ("a branch by the enum lookup", "src/x.py", 'y = v is ContractVenue["USD_M"]\n', "VEN-1"),
    ("a branch by getattr", "src/x.py", 'y = v is getattr(ContractVenue, "USD_M")\n', "VEN-1"),
    ("a membership in value strings", "src/x.py", 'y = v in ("USD_M", "COIN_M")\n', "VEN-1"),
    (
        "a membership in a frozenset of members",
        "src/x.py",
        "y = v in frozenset({ContractVenue.USD_M})\n",
        "VEN-1",
    ),
    (
        "a match on a value string with an or-pattern",
        "src/x.py",
        'match v:\n    case "USD_M" | "COIN_M":\n        pass\n',
        "VEN-1",
    ),
    (
        "a listed site whose guard is on another value than the compared x.value",
        _ENDPOINTS_LABEL,
        (
            "def _host_of(venue, other):\n    require_binance_segment(other)\n"
            '    return 1 if venue.value == "USD_M" else 2\n'
        ),
        "VEN-1",
    ),
    (
        "a for loop over an alias of the enum",
        "src/x.py",
        "from trader_domain.contract_family import ContractVenue as CV\nfor v in CV:\n    pass\n",
        "VEN-2",
    ),
    ("a list of the module attribute", "src/x.py", "x = list(cf.ContractVenue)\n", "VEN-2"),
    (
        "a mapping keyed by the value strings, not listed",
        "src/x.py",
        'M = {"USD_M": 1, "COIN_M": 2}\n',
        "VEN-3",
    ),
    (
        "a mapping keyed through an alias",
        "src/x.py",
        "S = ContractVenue\nM = {S.USD_M: 1, S.COIN_M: 2}\n",
        "VEN-3",
    ),
    (
        "a mapping of the four segments before Kraken (task KR0: no longer total)",
        "src/x.py",
        (
            "M = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2, ContractVenue.BYBIT_LINEAR: 3,"
            " ContractVenue.OKX_SWAP: 4}\n"
        ),
        "VEN-3",
    ),
    (
        "a two-way branch that sends the Kraken segment to the USD-M arm (mutation K0-7)",
        _ENDPOINTS_LABEL,
        "def _host_of(venue):\n    return 1 if venue != ContractVenue.COIN_M else 2\n",
        "VEN-1",
    ),
    (
        "the registered SafeBox closed-request comparison used to route (AR-SB-02 row)",
        _SAFEBOX_VERBS,
        (
            "class GateRead:\n    def __call__(self, segment):\n"
            "        return self.a if segment != 'USD_M' else self.b\n"
        ),
        "VEN-1",
    ),
]


def _scan_all(tree: ast.Module, label: str) -> list[Violation]:
    return scan_branches(tree, label) + scan_iterations(tree, label) + scan_mappings(tree, label)


@pytest.mark.parametrize(
    ("label", "source", "rule"), [case[1:] for case in VIOLATING], ids=[c[0] for c in VIOLATING]
)
def test_a_violating_snippet_is_flagged_by_its_rule(label: str, source: str, rule: str) -> None:
    assert rules_of(scan_text(_scan_all, source, label)) == {rule}


CLEAN: list[tuple[str, str, str]] = [
    (
        "funding-history exact operand is guarded before its branch",
        "src/trader_domain/usdm_funding_history.py",
        (
            "def _instrument(venue, symbol):\n    require_binance_segment(venue)\n"
            "    return venue is not ContractVenue.USD_M\n"
        ),
    ),
    (
        "a guarded listed site",
        _ENDPOINTS_LABEL,
        (
            "def _host_of(venue):\n    require_binance_segment(venue)\n"
            "    return 1 if venue is ContractVenue.USD_M else 2\n"
        ),
    ),
    (
        "a guarded listed method on an attribute",
        _FACTS,
        (
            "class MarketFacts:\n    def listing_of(self, venue):\n"
            "        require_binance_segment(venue)\n"
            "        return self.a if venue is ContractVenue.USD_M else self.b\n"
        ),
    ),
    ("a loop over the Binance segments", "src/x.py", "for v in BINANCE_SEGMENTS:\n    pass\n"),
    (
        "a total mapping",
        "src/x.py",
        (
            "M = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2, ContractVenue.BYBIT_LINEAR: 3,"
            " ContractVenue.OKX_SWAP: 4, ContractVenue.KRAKEN_PF: 5}\n"
        ),
    ),
    (
        "a listed Binance-scoped mapping",
        _RESTMETER,
        "_HOSTS = {ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2}\n",
    ),
    ("a member as a value", "src/x.py", "x = ContractVenue.USD_M\ny = f(ContractVenue)\n"),
    ("an isinstance check", "src/x.py", "ok = isinstance(v, ContractVenue)\n"),
    (
        "a loop over the enum in the vocabulary",
        "src/trader_domain/venues.py",
        "x = list(ContractVenue)\n",
    ),
    (
        "a guarded listed site that compares the member's value",
        _ENDPOINTS_LABEL,
        (
            "def _host_of(venue):\n    require_binance_segment(venue)\n"
            '    return 1 if venue.value == "USD_M" else 2\n'
        ),
    ),
    (
        "a listed Binance-scoped mapping keyed by the value strings",
        _RESTMETER,
        '_HOSTS = {"USD_M": 1, "COIN_M": 2}\n',
    ),
    ("another string", "src/x.py", 'y = v == "USD"\nz = {"COIN": 1}\n'),
    ("an alias that is a member, not the enum", "src/x.py", "S = ContractVenue.USD_M\nx = [S]\n"),
]


@pytest.mark.parametrize(("label", "source"), [c[1:] for c in CLEAN], ids=[c[0] for c in CLEAN])
def test_a_clean_snippet_is_not_flagged(label: str, source: str) -> None:
    assert scan_text(_scan_all, source, label) == []


@pytest.mark.parametrize(
    ("source", "named"),
    [
        ("HOST = 'fapi.example.org'\n", True),
        ("PATH = '/dapi/v1/order'\n", True),
        ("MODULE = 'trader.adapters.binance'\n", True),
        ("fapi_host = 1\n", True),
        ("def f():\n    return 1  # read from dapi\n", True),
        ("from x import binance_rows\n", True),
        ('"""Docstrings are prose: fapi, dapi and binance."""\n', False),
        ("VENUE = 'BINANCE'\nNAME = 'Binance'\nBINANCE_SEGMENTS = ()\n", False),
        ("__all__ = ['require_binance_segment']\nrequire_binance_segment(x)\n", False),
        ('X = 1\n"""An attribute docstring that names fapi."""\n', False),
        # the Kraken words (task KR0)
        ("HOST = 'futures.kraken.com'\n", True),
        ("HOST = 'FUTURES.KRAKEN.COM'\n", True),
        ("PATH = '/derivatives/api/v3/tickers/kraken'\n", True),
        ("SYMBOL = 'PF_XBTUSD'\n", True),
        ("CURRENCY = 'xbt'\n", True),
        ("def kraken_rows():\n    return 1\n", True),
        ("xbt_price = 1\n", True),
        ("def f():\n    return 1  # the kraken row\n", True),
        ("def kraken_ml_long():\n    return 1\n", True),  # allowed in risk_cash.py only
        ('"""Docstrings are prose: kraken, XBT and futures.kraken.com."""\n', False),
        ("VENUE = 'KRAKEN'\nNAME = 'Kraken'\nKRAKEN_PF = 1\n", False),
        ('X = 1\n"""An attribute docstring that names PF_XBTUSD on kraken."""\n', False),
    ],
)
def test_the_venue_text_rule_fires_on_code_and_not_on_prose(source: str, named: bool) -> None:
    found = scan_venue_text(ast.parse(source), "src/trader_domain/venues.py", source)
    assert bool(found) is named, found


@pytest.mark.parametrize(
    ("source", "named"),
    [
        ("def kraken_ml_long():\n    return _kraken_stop()\n", False),
        ("def kraken_rows():\n    return 1\n", True),  # a sixth name is a finding
        ("HOST = 'futures.kraken.com'\n", True),
        ("x = 1  # the kraken_ml_long row\n", True),  # a comment is never allowed
        ("NAME = 'kraken_hourly_rate'\n", True),  # nor a string
    ],
)
def test_the_allowed_kraken_kernel_names_are_identifiers_of_one_file_only(
    source: str, named: bool
) -> None:
    found = scan_venue_text(ast.parse(source), _RISK_CASH, source)
    assert bool(found) is named, found


# --- the rules on the real tree --------------------------------------------------------------


def test_the_scans_look_at_real_files() -> None:
    assert len(SRC_CODE) > 100
    labels = {label_of(path) for path in _l0_venue_files()}
    assert {"src/trader_domain/venues.py", "src/trader_domain/risk_inputs.py"} <= labels
    assert "src/trader_domain/venue_liquidation.py" in labels


def test_every_binary_branch_over_the_segments_is_listed_and_guarded() -> None:
    assert _render(scan_files(scan_branches, SRC_CODE)) == []


_MODELED_CASH_GUARD = (
    "    if type(spec.margin_model) is not MarginModel:\n"
    "        raise TypeError('exact margin model required')\n"
)
_MODELED_CASH_BINDING = "    model = spec.margin_model.value\n"
_MODELED_CASH_SOURCE = (
    "from trader_domain.venues import MarginModel\n\n"
    "def approval_pool_requirement_usd(spec):\n"
    + _MODELED_CASH_GUARD
    + _MODELED_CASH_BINDING
    + (
        "    if model in {'BYBIT_LINEAR', 'OKX_SWAP'}:\n"
        "        return 1\n"
        "    raise ValueError('unsupported model')\n"
    )
)


def test_the_typed_margin_model_registry_is_exact_and_has_one_native_branch() -> None:
    assert dict(TYPED_MARGIN_MODEL_BRANCHES) == {
        (_RISK_VERIFY, "approval_pool_requirement_usd"): (
            "model",
            "spec",
            frozenset({"BYBIT_LINEAR", "OKX_SWAP"}),
        )
    }
    tree = ast.parse((PROJECT_ROOT / _RISK_VERIFY).read_bytes())
    found = _typed_margin_branches(tree, _RISK_VERIFY)
    assert len(found) == 1
    assert _margin_comparison(next(iter(found)), "model", frozenset({"BYBIT_LINEAR", "OKX_SWAP"}))
    assert (
        len(
            GUARDED_BRANCHES
            - NATIVE_PAPER_GUARDED_BRANCHES
            - TRADE_DISPLAY_GUARDED_BRANCHES
            - RECOVERY_GUARDED_BRANCHES
            - SESSION_STREAM_GUARDED_BRANCHES
        )
        == 19
    )


def test_only_the_validated_margin_model_discriminator_is_clean() -> None:
    assert scan_branches(ast.parse(_MODELED_CASH_SOURCE), _RISK_VERIFY) == []


_CLOSED_REFUSAL_IF = (
    "        if target_key != 'read_id' or role != 'core' or segment != 'USD_M' or params:\n"
    "            return None\n"
)
_CLOSED_REFUSAL_SOURCE = (
    "class GateRead:\n"
    "    def __call__(self, target_key, role, segment, params):\n"
    + _CLOSED_REFUSAL_IF
    + "        return self.custody()\n"
)


def test_the_safebox_closed_refusal_registry_is_exact_and_has_one_native_site() -> None:
    assert dict(SAFEBOX_CLOSED_REFUSALS) == {
        ("src/trader_safebox/gate/verbs.py", "GateRead.__call__"): "segment != 'USD_M'"
    }
    tree = ast.parse((PROJECT_ROOT / _SAFEBOX_VERBS).read_bytes())
    found = _closed_refusals(tree, _SAFEBOX_VERBS)
    assert [ast.unparse(node) for node in found] == ["segment != 'USD_M'"]
    assert scan_branches(tree, _SAFEBOX_VERBS) == []


def test_only_the_refusal_only_closed_request_check_is_clean() -> None:
    assert scan_branches(ast.parse(_CLOSED_REFUSAL_SOURCE), _SAFEBOX_VERBS) == []


@pytest.mark.parametrize(
    ("label", "old", "new"),
    [
        ("src/trader_safebox/gate/other.py", "", ""),
        (_SAFEBOX_VERBS, "def __call__", "def other"),
        (_SAFEBOX_VERBS, "'USD_M'", "'COIN_M'"),
        (_SAFEBOX_VERBS, "segment != 'USD_M'", "segment == 'USD_M'"),
        (_SAFEBOX_VERBS, "segment != 'USD_M'", "not (segment != 'USD_M')"),
        (_SAFEBOX_VERBS, " or segment != 'USD_M'", " and segment != 'USD_M'"),
        (_SAFEBOX_VERBS, "return None", "return self.coin_m()"),
        (_SAFEBOX_VERBS, "return None\n", "return None\n        else:\n            pass\n"),
        (_SAFEBOX_VERBS, _CLOSED_REFUSAL_IF, _CLOSED_REFUSAL_IF * 2),
    ],
    ids=[
        "wrong-file",
        "wrong-function",
        "other-segment",
        "other-operator",
        "nested-operand",
        "and-operand",
        "routing-body",
        "else-arm",
        "duplicate",
    ],
)
def test_the_closed_refusal_registration_does_not_cover_any_other_branch(
    label: str, old: str, new: str
) -> None:
    source = _CLOSED_REFUSAL_SOURCE.replace(old, new) if old else _CLOSED_REFUSAL_SOURCE
    assert label != _SAFEBOX_VERBS or source != _CLOSED_REFUSAL_SOURCE
    assert rules_of(scan_branches(ast.parse(source), label)) == {"VEN-1"}


@pytest.mark.parametrize(
    ("label", "source"),
    [
        ("src/trader_domain/other.py", _MODELED_CASH_SOURCE),
        (
            _RISK_VERIFY,
            _MODELED_CASH_SOURCE.replace("def approval_pool_requirement_usd", "def other"),
        ),
    ],
    ids=["wrong-file", "wrong-function"],
)
def test_a_copied_typed_margin_model_branch_is_still_unlisted(label: str, source: str) -> None:
    assert rules_of(scan_branches(ast.parse(source), label)) == {"VEN-1"}


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("spec.margin_model.value", "spec.venue.value"),
        ("spec.margin_model.value", "raw_input"),
        (_MODELED_CASH_GUARD, ""),
        ("raise TypeError('exact margin model required')", "pass"),
        ("type(spec.margin_model)", "type(other.margin_model)"),
        (_MODELED_CASH_BINDING, ""),
        (_MODELED_CASH_BINDING, _MODELED_CASH_BINDING + "    model = raw_input\n"),
        (_MODELED_CASH_BINDING, "    spec = other\n" + _MODELED_CASH_BINDING),
        (_MODELED_CASH_BINDING, "    spec.margin_model = other\n" + _MODELED_CASH_BINDING),
        ("{'BYBIT_LINEAR', 'OKX_SWAP'}", "{'BYBIT_LINEAR', 'KRAKEN_PF'}"),
        ("{'BYBIT_LINEAR', 'OKX_SWAP'}", "{'BYBIT_LINEAR', 'OKX_SWAP', 'USD_M'}"),
        ("if model in", "if other in"),
    ],
    ids=[
        "venue-lineage",
        "raw-input",
        "missing-type-guard",
        "nonrefusing-guard",
        "wrong-guard-subject",
        "missing-binding",
        "overwritten-model",
        "overwritten-subject",
        "overwritten-model-field",
        "changed-model",
        "extra-segment",
        "wrong-operand",
    ],
)
def test_the_typed_model_registration_does_not_cover_broken_lineage(old: str, new: str) -> None:
    source = _MODELED_CASH_SOURCE.replace(old, new)
    assert source != _MODELED_CASH_SOURCE
    assert rules_of(scan_branches(ast.parse(source), _RISK_VERIFY)) == {"VEN-1"}


@pytest.mark.parametrize("late", ["guard", "binding"])
def test_the_typed_model_lineage_must_precede_the_branch(late: str) -> None:
    moved = _MODELED_CASH_GUARD if late == "guard" else _MODELED_CASH_BINDING
    source = _MODELED_CASH_SOURCE.replace(moved, "") + moved
    assert rules_of(scan_branches(ast.parse(source), _RISK_VERIFY)) == {"VEN-1"}


def test_a_real_segment_branch_in_the_typed_model_function_is_not_exempt() -> None:
    source = _MODELED_CASH_SOURCE + "    return spec.venue is ContractVenue.USD_M\n"
    found = scan_branches(ast.parse(source), _RISK_VERIFY)
    assert len(found) == 1
    assert found[0].rule == "VEN-1"


def test_duplicate_typed_model_discriminators_are_not_exempt() -> None:
    branch = "    if model in {'BYBIT_LINEAR', 'OKX_SWAP'}:\n        return 1\n"
    source = _MODELED_CASH_SOURCE.replace(branch, branch * 2)
    found = scan_branches(ast.parse(source), _RISK_VERIFY)
    assert len(found) == 2
    assert {finding.rule for finding in found} == {"VEN-1"}


@pytest.mark.parametrize("operand", ["spec.venue", "model"])
def test_a_real_segment_comparison_on_the_registered_line_is_not_exempt(operand: str) -> None:
    branch = "    if model in {'BYBIT_LINEAR', 'OKX_SWAP'}:\n        return 1\n"
    replacement = (
        f"    if model in {{'BYBIT_LINEAR', 'OKX_SWAP'}}: return {operand} is ContractVenue.USD_M\n"
    )
    source = _MODELED_CASH_SOURCE.replace(branch, replacement)
    found = scan_branches(ast.parse(source), _RISK_VERIFY)
    assert len(found) == 1
    assert found[0].rule == "VEN-1"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (
            "    if type(spec.margin_model)",
            "    MarginModel = ContractVenue\n    if type(spec.margin_model)",
        ),
        ("(spec):", "(spec, MarginModel):"),
        (
            "def approval_pool_requirement_usd",
            "MarginModel = ContractVenue\n\ndef approval_pool_requirement_usd",
        ),
        ("from trader_domain.venues import MarginModel", "from elsewhere import MarginModel"),
        ("from trader_domain.venues import MarginModel\n", ""),
        (
            "from trader_domain.venues import MarginModel",
            "from trader_domain.venues import MarginModel as Other",
        ),
        ("    if type(spec.margin_model)", "    type = fake_type\n    if type(spec.margin_model)"),
        ("(spec):", "(spec, type):"),
    ],
    ids=[
        "local-model-alias",
        "model-parameter",
        "module-model-rebind",
        "wrong-import",
        "missing-import",
        "renamed-import",
        "local-type-alias",
        "type-parameter",
    ],
)
def test_the_typed_model_identity_cannot_be_shadowed(old: str, new: str) -> None:
    source = _MODELED_CASH_SOURCE.replace(old, new)
    assert source != _MODELED_CASH_SOURCE
    assert rules_of(scan_branches(ast.parse(source), _RISK_VERIFY)) == {"VEN-1"}


_WRITE_BRANCH_SOURCE = (
    "from trader_domain.contract_family import ContractVenue\n"
    "from trader_domain.venues import require_binance_segment\n\n"
    "def _write_rejection(segment, code):\n"
    "    require_binance_segment(segment)\n"
    "    return code if segment is ContractVenue.USD_M else None\n"
)


def test_e1_write_registration_preserves_all_fifteen_original_guarded_sites() -> None:
    assert (
        GUARDED_BRANCHES
        - NATIVE_PAPER_GUARDED_BRANCHES
        - TRADE_DISPLAY_GUARDED_BRANCHES
        - RECOVERY_GUARDED_BRANCHES
        - SESSION_STREAM_GUARDED_BRANCHES
    ) - {
        (_OUTCOMES, "_write_rejection"),
        (_EXEC_MACHINE, "_algo_binance_queries"),
        ("src/trader_domain/binance_write.py", "_number"),
        ("src/trader_domain/binance_write.py", "_amend_params"),
        ("src/trader_domain/binance_write.py", "_gate_shape"),
    } == {
        (_MARKET_ENDPOINTS, "_host_of"),
        (_MARKET_ENDPOINTS, "exchange_info_endpoint"),
        (_MARKET_ENDPOINTS, "book_ticker_endpoint"),
        (_MARKET_ENDPOINTS, "premium_index_endpoint"),
        ("src/trader/adapters/binance/parse_instrument_risk.py", "_spec"),
        ("src/trader/adapters/binance/parse_market_rest.py", "_contract_record"),
        ("src/trader/admin/ctl/market_render_history.py", "candles_lines"),
        ("src/trader/admin/ctl/market_render_observe.py", "_depth_lines"),
        (_RESTMETER, "MeteredRest.fetch_book_tickers"),
        (_RESTMETER, "MeteredRest.fetch_mark_prices"),
        ("src/trader/admin/ctl/marketcheck/checks_listing.py", "check_listing_cross"),
        (_FACTS, "MarketFacts.listing_of"),
        (_FACTS, "MarketFacts.book_of"),
        ("src/trader_domain/market_models.py", "stream_host_for"),
    }
    assert (
        len(
            GUARDED_BRANCHES
            - NATIVE_PAPER_GUARDED_BRANCHES
            - TRADE_DISPLAY_GUARDED_BRANCHES
            - RECOVERY_GUARDED_BRANCHES
            - SESSION_STREAM_GUARDED_BRANCHES
        )
        == 19
    )
    assert {name for label, name in BINANCE_SCOPED_MAPPINGS if label == _OUTCOMES} == {
        "WRITE_REJECTED_EXTRA",
        "WRITE_INDETERMINATE_EXTRA",
        "_WRITE_CLOCK",
        "_WRITE_CONFLICT",
        "_WRITE_REJECTION_RULES",
    }
    assert scan_branches(ast.parse(_WRITE_BRANCH_SOURCE), _OUTCOMES) == []


@pytest.mark.parametrize(
    ("label", "source", "detail"),
    [
        (
            _OUTCOMES,
            _WRITE_BRANCH_SOURCE.replace("    require_binance_segment(segment)\n", ""),
            "unguarded branch in _write_rejection",
        ),
        (
            _OUTCOMES,
            _WRITE_BRANCH_SOURCE.replace(
                "require_binance_segment(segment)", "require_binance_segment(other)"
            ),
            "unguarded branch in _write_rejection",
        ),
        (
            _OUTCOMES,
            _WRITE_BRANCH_SOURCE.replace("    require_binance_segment(segment)\n", "")
            + "    require_binance_segment(segment)\n",
            "unguarded branch in _write_rejection",
        ),
        (
            "src/trader_domain/copied_outcomes.py",
            _WRITE_BRANCH_SOURCE,
            "unlisted branch in _write_rejection",
        ),
        (
            _OUTCOMES,
            _WRITE_BRANCH_SOURCE.replace("def _write_rejection", "def copied_write_rejection"),
            "unlisted branch in copied_write_rejection",
        ),
    ],
    ids=["missing-guard", "wrong-operand", "late-guard", "copied-file", "copied-function"],
)
def test_e1_write_branch_registration_still_requires_the_native_guard(
    label: str, source: str, detail: str
) -> None:
    found = scan_branches(ast.parse(source), label)
    assert len(found) == 1
    assert found[0].rule == "VEN-1"
    assert found[0].detail == detail


@pytest.mark.parametrize(
    "name",
    [
        "WRITE_REJECTED_EXTRA",
        "WRITE_INDETERMINATE_EXTRA",
        "_WRITE_CLOCK",
        "_WRITE_CONFLICT",
        "_WRITE_REJECTION_RULES",
    ],
)
def test_e1_mapping_registration_is_exact_to_its_file_name_and_binance_keys(name: str) -> None:
    source = f"{name} = {{ContractVenue.USD_M: 1, ContractVenue.COIN_M: 2}}\n"
    assert scan_mappings(ast.parse(source), _OUTCOMES) == []
    assert rules_of(scan_mappings(ast.parse(source), "src/trader_domain/copied_outcomes.py")) == {
        "VEN-3"
    }
    assert rules_of(scan_mappings(ast.parse(source.replace(name, "copied_table")), _OUTCOMES)) == {
        "VEN-3"
    }
    wider = source.replace("ContractVenue.COIN_M: 2", "ContractVenue.BYBIT_LINEAR: 2")
    assert rules_of(scan_mappings(ast.parse(wider), _OUTCOMES)) == {"VEN-3"}


@pytest.mark.parametrize(
    "segment", [ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP, ContractVenue.KRAKEN_PF]
)
def test_private_write_rejection_refuses_foreign_segments_before_any_lookup(
    segment: ContractVenue, monkeypatch: pytest.MonkeyPatch
) -> None:
    class ForbiddenLookup:
        def __getitem__(self, _key: object) -> object:
            pytest.fail("foreign segment reached a Binance rejection lookup")

    monkeypatch.setattr(outcomes, "WRITE_REJECTED_EXTRA", ForbiddenLookup())
    with pytest.raises(ValueError, match="Binance"):
        outcomes._write_rejection(segment, -2010)


def test_every_listed_branch_still_exists_so_that_no_row_can_hide_a_new_one() -> None:
    seen: set[tuple[str, str]] = set()
    for path in SRC_CODE:
        label = label_of(path)
        tree = ast.parse(path.read_bytes())
        seen.update((label, scope) for scope, _, _ in _branches(tree))
    assert GUARDED_BRANCHES - seen == set()
    assert {
        ("src/trader/adapters/binance/user_stream.py", "_decode_user_frame")
    } == SESSION_STREAM_GUARDED_BRANCHES
    assert {
        ("src/trader/adapters/binance/parse_market_rest.py", "parse_trade_tickers_24h")
    } == TRADE_DISPLAY_GUARDED_BRANCHES
    assert (
        len(
            GUARDED_BRANCHES
            - NATIVE_PAPER_GUARDED_BRANCHES
            - TRADE_DISPLAY_GUARDED_BRANCHES
            - RECOVERY_GUARDED_BRANCHES
            - SESSION_STREAM_GUARDED_BRANCHES
        )
        == 19
    )  # 15 retained original sites + E2 algo query + three native write helpers


def test_the_risk_inputs_branch_on_no_segment() -> None:
    """Task MV1: the Phase 4 risk inputs read the total per-segment table, never a member."""
    tree = ast.parse(PROJECT_ROOT.joinpath(_RISK_INPUTS).read_bytes())
    assert list(_branches(tree)) == []
    assert set(risk_inputs._SEGMENT_RULES) == set(ContractVenue)


def test_only_the_vocabulary_iterates_the_segments() -> None:
    assert _render(scan_files(scan_iterations, SRC_CODE)) == []


def test_every_mapping_keyed_by_segments_is_total_or_binance_scoped() -> None:
    assert _render(scan_files(scan_mappings, SRC_CODE)) == []


def _module_of(label: str) -> str:
    return label.removeprefix("src/").removesuffix(".py").replace("/", ".")


@pytest.mark.parametrize(("label", "name"), sorted(BINANCE_SCOPED_MAPPINGS))
def test_a_binance_scoped_mapping_has_exactly_the_binance_segments(label: str, name: str) -> None:
    mapping = getattr(importlib.import_module(_module_of(label)), name)
    assert isinstance(mapping, Mapping)
    assert set(mapping) == set(BINANCE_SEGMENTS)


def test_no_l0_venue_or_risk_module_names_a_binance_host_path_or_package() -> None:
    assert _render(_scan_venue_files(_l0_venue_files())) == []


def test_every_allowed_kraken_kernel_name_still_exists_so_that_no_row_can_hide_a_new_one() -> None:
    """Kraken tasks KR0 and KR1: the allowed pairs are exactly these, each a function of its own
    file."""
    assert (
        frozenset(
            {
                (_RISK_CASH, "kraken_hourly_rate"),
                (_RISK_CASH, "kraken_ml_long"),
                (_RISK_CASH, "kraken_ml_short"),
                (_RISK_CASH, "kraken_margin_level"),
                (_RISK_CASH, "_kraken_stop"),
                (_VENUE_LIQUIDATION, "kraken_isolated_line"),
            }
        )
        == ALLOWED_KRAKEN_KERNELS
    )
    for label, name in ALLOWED_KRAKEN_KERNELS:
        assert label in {label_of(path) for path in _l0_venue_files()}, label
        tree = ast.parse(PROJECT_ROOT.joinpath(label).read_bytes())
        defined = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
        assert name in defined, (label, name)


def test_the_kraken_words_are_scanned_in_exactly_the_planned_l0_files(tmp_path: Path) -> None:
    """Kraken task KR0 (and its review): VEN-4 reads risk_*.py, venue*.py, coin_map.py, two_leg.py,
    settlement.py and xv.py of trader_domain, including the two files KR1 and the XV tasks add."""
    assert L0_VENUE_GLOBS == (
        "risk_*.py",
        "venue*.py",
        "coin_map.py",
        "two_leg.py",
        "settlement.py",
        "xv.py",
    )
    planted = [
        "risk_new.py",
        "venue_new.py",
        "coin_map.py",
        "two_leg.py",
        "settlement.py",
        "xv.py",
    ]
    for name in [*planted, "settlement_extra.py", "xv_new.py", "contract_family.py"]:
        tmp_path.joinpath(name).write_text("ASSET = 'xbt'  # the kraken row\n", encoding="utf-8")
    found = _l0_venue_files(tmp_path)
    assert [path.name for path in found] == sorted(planted)
    for path in found:
        source = path.read_text(encoding="utf-8")
        rules = {finding.rule for finding in scan_venue_text(ast.parse(source), path.name, source)}
        assert rules == {"VEN-4"}, path.name


# --- the tables are total ---------------------------------------------------------------------


def test_the_venue_and_segment_tables_are_total_and_inverse() -> None:
    assert set(SEGMENTS_OF) == set(VenueId)
    listed = [segment for segments in SEGMENTS_OF.values() for segment in segments]
    assert sorted(listed) == sorted(ContractVenue)  # each segment exactly once
    for venue, segments in SEGMENTS_OF.items():
        assert all(venue_of(segment) is venue for segment in segments)
    assert SEGMENTS_OF[VenueId.BINANCE] == BINANCE_SEGMENTS
    assert set(VENUE_DESCRIPTORS) == set(VenueId)
    assert {margin_model_of(segment) for segment in ContractVenue} == set(MarginModel)
    assert {quantity_unit_of(segment) for segment in ContractVenue} == set(QuantityUnit)


def test_the_private_tables_of_the_vocabulary_are_total() -> None:
    every = set(ContractVenue)
    assert set(venues._VENUE_OF_SEGMENT) == every
    assert set(venues._MARGIN_MODELS) == every
    assert set(contract_family._QUANTITY_UNITS) == every
    assert set(contract_family._SEGMENT_SIZES) == every
    assert {segment for segment, _ in contract_family._RULES} == every
    assert set(risk_inputs._SEGMENT_RULES) == every


def test_the_tables_are_read_only() -> None:
    for table in (
        venues._VENUE_OF_SEGMENT,
        venues._MARGIN_MODELS,
        SEGMENTS_OF,
        VENUE_DESCRIPTORS,
        contract_family._QUANTITY_UNITS,
        contract_family._SEGMENT_SIZES,
        risk_inputs._SEGMENT_RULES,
    ):
        with pytest.raises(TypeError):
            table[ContractVenue.USD_M] = None  # type: ignore[index]


def test_the_l0_vocabulary_lives_where_the_plan_puts_it() -> None:
    """ContractVenue stays in contract_family (the plan: appended there, never renamed)."""
    assert ContractVenue.__module__ == "trader_domain.contract_family"
    assert venues.ContractVenue is ContractVenue
    assert PROJECT_ROOT.joinpath("src/trader_domain/venues.py").is_file()


_E2_QUERY_SOURCE = (
    "from trader_domain.contract_family import ContractVenue\n"
    "from trader_domain.venues import require_binance_segment\n\n"
    "def _algo_binance_queries(segment):\n"
    "    require_binance_segment(segment)\n"
    "    return 1 if segment is ContractVenue.USD_M else 2\n"
)


def test_e2_query_registration_preserves_all_remaining_prior_guarded_sites() -> None:
    assert (_EXEC_MACHINE, "_algo_binance_queries") in GUARDED_BRANCHES
    assert (
        len(
            GUARDED_BRANCHES
            - NATIVE_PAPER_GUARDED_BRANCHES
            - TRADE_DISPLAY_GUARDED_BRANCHES
            - RECOVERY_GUARDED_BRANCHES
            - SESSION_STREAM_GUARDED_BRANCHES
            - {
                (_EXEC_MACHINE, "_algo_binance_queries"),
                ("src/trader_domain/binance_write.py", "_number"),
                ("src/trader_domain/binance_write.py", "_amend_params"),
                ("src/trader_domain/binance_write.py", "_gate_shape"),
            }
        )
        == 15
    )
    assert (_OUTCOMES, "_write_rejection") in GUARDED_BRANCHES
    assert scan_branches(ast.parse(_E2_QUERY_SOURCE), _EXEC_MACHINE) == []


@pytest.mark.parametrize("fault", ["missing", "wrong", "late", "file", "name"])
def test_e2_query_row_still_requires_its_native_guard(fault: str) -> None:
    source = _E2_QUERY_SOURCE
    label = _EXEC_MACHINE
    if fault == "missing":
        source = source.replace("    require_binance_segment(segment)\n", "")
    elif fault == "wrong":
        source = source.replace(
            "require_binance_segment(segment)", "require_binance_segment(other)"
        )
    elif fault == "late":
        source = source.replace("    require_binance_segment(segment)\n", "")
        source += "    require_binance_segment(segment)\n"
    elif fault == "file":
        label = "src/trader_domain/copied_machine.py"
    else:
        source = source.replace("def _algo_binance_queries", "def copied_queries")
    findings = scan_branches(ast.parse(source), label)
    assert len(findings) == 1
    assert findings[0].rule == "VEN-1"


@pytest.mark.parametrize("function", ["_number", "_amend_params", "_gate_shape"])
@pytest.mark.parametrize("mutation", ["missing", "wrong-operand", "late"])
def test_e8_exact_binance_branch_registrations_require_the_early_native_guard(
    function: str,
    mutation: str,
) -> None:
    source = (
        "from trader_domain.contract_family import ContractVenue\n"
        "from trader_domain.venues import require_binance_segment\n"
        f"def {function}(segment, other):\n"
        "    require_binance_segment(segment)\n"
        "    return 1 if segment is ContractVenue.COIN_M else 0\n"
    )
    label = "src/trader_domain/binance_write.py"
    assert scan_branches(ast.parse(source), label) == []
    if mutation == "missing":
        changed = source.replace("    require_binance_segment(segment)\n", "")
    elif mutation == "wrong-operand":
        changed = source.replace(
            "require_binance_segment(segment)", "require_binance_segment(other)"
        )
    else:
        changed = source.replace("    require_binance_segment(segment)\n", "")
        changed += "    require_binance_segment(segment)\n"
    assert changed != source
    assert rules_of(scan_branches(ast.parse(changed), label)) == {"VEN-1"}


_NATIVE_PAPER_GUARD_OPERANDS = MappingProxyType(
    {
        ("src/trader/risk/native_paper.py", "NativeMarketQuotes.refresh"): "key.segment",
        (
            "src/trader/sys/service/paper_financial_source.py",
            "_native_quote_refresh_adapter.refresh",
        ): "key.segment",
        (
            "src/trader/sys/service/paper_financial_source.py",
            "_native_quote_quote_adapter.quote",
        ): "key.segment",
        (
            "src/trader/sys/service/binance_capabilities.py",
            "NativeBinanceCapabilities.snapshot",
        ): "key.segment",
        ("src/trader/sys/service/execution_bootstrap.py", "_paper_keys"): "listing.venue",
        (
            "src/trader/sys/service/paper_financial_source.py",
            "NativePaperFinancialSource.__init__",
        ): "key.segment",
        ("src/trader/sys/service/paper_funding.py", "_snapshot"): "snapshot.record.venue",
        ("src/trader/sys/service/paper_funding.py", "NativePaperFunding.__init__"): "k.segment",
        ("src/trader/sys/service/paper_plans.py", "NativePaperPlans.__init__"): "scope.segment",
        ("src/trader/sys/service/paper_profiles.py", "native_usdm_paper_profile"): "key.segment",
        ("src/trader/sys/service/paper_recovery.py", "_joined_flat_census"): "pool.segment",
        ("src/trader/sys/service/paper_service.py", "NativePaperService.__init__"): "key.segment",
        (
            "src/trader_domain/paper_native_flat.py",
            "NativeFlatInstrumentGenesis.paper_only",
        ): "self.profile.key.segment",
        ("src/trader_domain/usdm_funding_history.py", "_instrument"): "venue",
        (
            "src/trader/sys/service/paper_financial_source.py",
            "NativePaperFinancialSource._check_unexposed_market_source",
        ): "pool.segment",
        (
            "src/trader_domain/market_models.py",
            "UsdMQuoteStatistics24h.__post_init__",
        ): "self.venue",
        (
            "src/trader_domain/market_models.py",
            "HubQuoteStatistics24hRead.__post_init__",
        ): "self.venue",
    }
)


def _native_guard_model(site: tuple[str, str], fault: str) -> str:
    """AST MODEL only; this is never a Source, issuance or runtime-positive fixture."""
    _label, scope = site
    parts = scope.split(".")
    name = parts[-1]
    if fault == "copied_function":
        name = "copied_" + name
    operand = _NATIVE_PAPER_GUARD_OPERANDS[site]
    guard = f"require_binance_segment({operand})"
    if fault == "wrong_operand":
        guard = "require_binance_segment(other.segment)"
    body = [] if fault in {"missing", "late"} else [guard]
    body.extend((f"if {operand} is ContractVenue.USD_M:", "    return True"))
    if fault == "late":
        body.append(guard)
    if fault == "second_operand":
        body.extend(("if other.segment is ContractVenue.COIN_M:", "    return True"))
    body.append("return False")
    source = f"def {name}(self, key, k, scope, listing, snapshot, pool, venue, other):\n"
    source += "".join("    " + line + "\n" for line in body)
    if len(parts) == 2:
        source = f"class {parts[0]}:\n" + "".join(
            "    " + line + "\n" for line in source.splitlines()
        )
    return source


def test_native_paper_guard_rows_are_exact_and_preserve_the_original_twenty() -> None:
    expected = frozenset(
        {
            ("src/trader/risk/native_paper.py", "NativeMarketQuotes.refresh"),
            (
                "src/trader/sys/service/paper_financial_source.py",
                "_native_quote_refresh_adapter.refresh",
            ),
            (
                "src/trader/sys/service/paper_financial_source.py",
                "_native_quote_quote_adapter.quote",
            ),
            (
                "src/trader/sys/service/binance_capabilities.py",
                "NativeBinanceCapabilities.snapshot",
            ),
            ("src/trader/sys/service/execution_bootstrap.py", "_paper_keys"),
            (
                "src/trader/sys/service/paper_financial_source.py",
                "NativePaperFinancialSource.__init__",
            ),
            ("src/trader/sys/service/paper_funding.py", "_snapshot"),
            ("src/trader/sys/service/paper_funding.py", "NativePaperFunding.__init__"),
            ("src/trader/sys/service/paper_plans.py", "NativePaperPlans.__init__"),
            ("src/trader/sys/service/paper_profiles.py", "native_usdm_paper_profile"),
            ("src/trader/sys/service/paper_recovery.py", "_joined_flat_census"),
            ("src/trader/sys/service/paper_service.py", "NativePaperService.__init__"),
            ("src/trader_domain/paper_native_flat.py", "NativeFlatInstrumentGenesis.paper_only"),
            ("src/trader_domain/usdm_funding_history.py", "_instrument"),
            (
                "src/trader/sys/service/paper_financial_source.py",
                "NativePaperFinancialSource._check_unexposed_market_source",
            ),
            ("src/trader_domain/market_models.py", "UsdMQuoteStatistics24h.__post_init__"),
            ("src/trader_domain/market_models.py", "HubQuoteStatistics24hRead.__post_init__"),
        }
    )
    assert expected == NATIVE_PAPER_GUARDED_BRANCHES
    assert set(_NATIVE_PAPER_GUARD_OPERANDS) == NATIVE_PAPER_GUARDED_BRANCHES
    assert (
        len(
            GUARDED_BRANCHES
            - NATIVE_PAPER_GUARDED_BRANCHES
            - TRADE_DISPLAY_GUARDED_BRANCHES
            - RECOVERY_GUARDED_BRANCHES
            - SESSION_STREAM_GUARDED_BRANCHES
        )
        == 19
    )
    assert len(NATIVE_PAPER_GUARDED_BRANCHES) == 17
    assert not any(
        label.endswith("recon_model.py") for label, _name in NATIVE_PAPER_GUARDED_BRANCHES
    )


@pytest.mark.parametrize("site", sorted(NATIVE_PAPER_GUARDED_BRANCHES))
def test_native_paper_guard_model_is_clean_only_at_its_actual_site(site: tuple[str, str]) -> None:
    assert scan_branches(ast.parse(_native_guard_model(site, "healthy")), site[0]) == []


@pytest.mark.parametrize(
    "fault",
    ["missing", "late", "wrong_operand", "copied_function", "foreign_file", "second_operand"],
)
@pytest.mark.parametrize("site", sorted(NATIVE_PAPER_GUARDED_BRANCHES))
def test_native_paper_guard_model_refuses_missing_foreign_or_non_dominating_calls(
    site: tuple[str, str], fault: str
) -> None:
    source = _native_guard_model(site, fault)
    label = "src/not_the_owner.py" if fault == "foreign_file" else site[0]
    findings = scan_branches(ast.parse(source), label)
    assert len(findings) == 1
    assert findings[0].rule == "VEN-1"
