"""AMENDMENT 6 tripwire: the working limits are written only by R8's resets and tightenings.

Phase 4 plan AMENDMENT 6 (.cache/p4-design/PLAN.md:1611-1613, mechanism kept by AMENDMENT 7): the
working limits (class W) are written ONLY by the learning governance, never by a brain prompt or a
setting tool, and "the working layer can only be written through the learning path (tripwire)".
The learning governance does not exist yet (Learn, Phase 14). Until it does, the one writer is R8
in ``src/trader_domain/risk_state.py``: the starting values of a new state, the reset floor of
every automatic stop and resume (step.reset, QR2-05, si-design G17) and the one-step tightenings
(step.lower; P4 AMENDMENT 8 section 6, R8, PLAN.md:1717). R11 and every other module only read
``RiskState.working``.

The scan covers every module of ``src``: the engine (``src/trader/risk``), the AI's tools, agent,
provider harness and MCP shim, the setting tools (configuration, AdminApi, ctl, dashboard) and every
L0 module. A write is any of:

    WLW-1  a WorkingLimits is made: a call of ``WorkingLimits`` (under any import or alias) or of
           one of its pydantic constructors, a call of ``reset_working``, a copy of a working
           object (``x.working.model_copy``, ``copy.replace(x.working)``, ``type(x.working)()``,
           ...), or either name as a string (``getattr(risk_state, "WorkingLimits")``)
    WLW-2  a RiskState gets other working limits: a keyword ``working=`` in any call, the field
           name ``"working"`` as a string (an update or validate mapping, ``setattr``, a subscript),
           an assignment or deletion of ``x.working`` or of a field of a working object, or a
           ``setattr``, ``vars`` or ``__dict__`` reach into one

The field name is reserved: the scan cannot tell a RiskState from another model, so a keyword or a
key named ``working`` is a finding wherever it appears; other code says ``working_orders`` or
``working_entries``. Reading (``state.working.daily_loss``, passing ``state.working`` on, an exact
type check against ``WorkingLimits``), calling an R8 transition (``resume``) and restoring a stored
state verbatim are not writes.

Every finding names the def or class around it, so the allow-list ``WRITER_GRANTS`` holds one row
per (file, rule, function and finding), and a write in a new function, even in risk_state.py, is a
new finding. The rules are proven able to fail first: a seeded break (an in-memory source string)
for every kind of write, a clean module that reads like real engine code, the real risk_state.py
with a loosening function appended, and seeded tool, engine, ctl and learning modules that the
allow-list must not hide.
"""

import ast
from collections.abc import Iterator
from functools import cache

import pytest

from tests.architecture.rules.scope import Grant, apply_grants, unused_grants
from tests.architecture.rules.sources import (
    Resolver,
    Violation,
    label_of,
    parse_source,
    python_files,
    rules_of,
    scan_files,
    scan_text,
)
from tests.conftest import PROJECT_ROOT

RULES = ("WLW-1", "WLW-2")
RISK_STATE = "src/trader_domain/risk_state.py"
# The learning governance (Learn, Phase 14) is the only other writer AMENDMENT 6 allows.
LEARNING_ROOT = "src/trader/learn/"
# The AI's way in (tool calls, the agent, the provider harness, the MCP shim) and the setting tools
# (the configuration, AdminApi and ctl, the dashboard). AMENDMENT 6: a brain prompt or a setting
# tool never writes the working limits, so no row may name a file below these roots.
NEVER_WRITER_ROOTS = (
    "src/trader/tools/", "src/trader/agent/", "src/trader_harness/", "src/trader_shim/",
    "src/trader/config/", "src/trader/admin/", "src/trader_ctl/", "src/trader_dash/",
)  # fmt: skip
SRC_CODE = python_files("src")
MODULE_SCOPE = "<module>"

CLASS = "WorkingLimits"
FIELD = "working"
# WLW-1: the class and the one R8 function that returns a new working object.
BUILDERS = frozenset({CLASS, "reset_working"})
# pydantic's ways to make an instance without calling the class (v2 names and the v1 aliases).
CONSTRUCTORS = frozenset(
    {
        "model_validate", "model_validate_json", "model_validate_strings", "model_construct",
        "construct", "parse_obj", "parse_raw", "parse_file", "from_orm",
    }
)  # fmt: skip
# An attribute of a working object that makes a new one from it.
DERIVING = frozenset({"model_copy", "copy", "__class__", "__copy__", "__deepcopy__", "__replace__"})
COPY_CALLS = frozenset({"copy.copy", "copy.deepcopy", "copy.replace", "dataclasses.replace"})
# WLW-2: the ways into the fields of a frozen working object.
MUTATING = frozenset({"__dict__", "__setattr__", "__delattr__"})
MUTATING_CALLS = frozenset(
    {"setattr", "delattr", "vars", "object.__setattr__", "object.__delattr__"}
)
# A name written as a string is the same write by reflection.
STRING_RULES = {CLASS: "WLW-1", "reset_working": "WLW-1", FIELD: "WLW-2"}


# --- the scanner ----------------------------------------------------------------------------


def _scoped(node: ast.AST, scope: str) -> Iterator[tuple[str, ast.AST]]:
    """Every node below ``node`` with the dotted name of the innermost def or class around it."""
    for child in ast.iter_child_nodes(node):
        yield scope, child
        inner = scope
        if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            inner = child.name if scope == MODULE_SCOPE else f"{scope}.{child.name}"
        yield from _scoped(child, inner)


def _names_working(node: ast.expr) -> bool:
    """True for ``x.working`` and for a name ``working`` (the local copy R8 itself uses)."""
    if isinstance(node, ast.Attribute):
        return node.attr == FIELD
    return isinstance(node, ast.Name) and node.id == FIELD


def _string(node: ast.AST) -> str | None:
    """The value of a string constant, or of a ``+`` chain of them; else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _string(node.left), _string(node.right)
        if left is not None and right is not None:
            return left + right
    return None


def _first_names_working(call: ast.Call) -> bool:
    return bool(call.args) and _names_working(call.args[0])


def _call_write(call: ast.Call, resolver: Resolver) -> tuple[str, str] | None:
    func = call.func
    if isinstance(func, ast.Call):
        # ``type(x.working)(...)``: the class of a working object, called.
        made = resolver.qualified(func.func) == "type" and _first_names_working(func)
        return ("WLW-1", "calls the class of working") if made else None
    name = resolver.qualified(func) or ""
    parts = name.split(".")
    if parts[-1] in BUILDERS:
        return "WLW-1", f"calls {parts[-1]}"
    if parts[-2:-1] == [CLASS] and parts[-1] in CONSTRUCTORS:
        return "WLW-1", f"calls {CLASS}.{parts[-1]}"
    if name in COPY_CALLS and _first_names_working(call):
        return "WLW-1", f"copies working by {name}"
    if name in MUTATING_CALLS and _first_names_working(call):
        return "WLW-2", f"calls {name} on working"
    return None


def _attribute_write(node: ast.Attribute) -> tuple[str, str] | None:
    if isinstance(node.ctx, ast.Store | ast.Del):
        verb = "deletes" if isinstance(node.ctx, ast.Del) else "assigns"
        if node.attr == FIELD:
            return "WLW-2", f"{verb} .working"
        if _names_working(node.value):
            return "WLW-2", f"{verb} a field of working"
        return None
    if _names_working(node.value) and node.attr in DERIVING:
        return "WLW-1", f"copies working by {node.attr}"
    if _names_working(node.value) and node.attr in MUTATING:
        return "WLW-2", f"reaches working by {node.attr}"
    return None


def _write(node: ast.AST, resolver: Resolver) -> tuple[str, str] | None:
    """The rule and the finding text of ``node`` when it writes the working limits."""
    if isinstance(node, ast.Call):
        return _call_write(node, resolver)
    if isinstance(node, ast.Attribute):
        return _attribute_write(node)
    if isinstance(node, ast.keyword) and node.arg == FIELD:
        return "WLW-2", "passes working="
    value = _string(node)
    if value is not None and value in STRING_RULES:
        return STRING_RULES[value], f"names {value} as a string"
    return None


def scan_working_writers(tree: ast.Module, label: str) -> list[Violation]:
    """Flag every write of the working limits in one module, named by the def or class around it
    (``<module>`` at the top level, ``Class.method`` for a method)."""
    resolver = Resolver(tree)
    findings: list[Violation] = []
    for scope, node in _scoped(tree, MODULE_SCOPE):
        write = _write(node, resolver)
        if write is not None and isinstance(node, ast.expr | ast.keyword):
            findings.append(Violation(label, node.lineno, write[0], f"{scope}: {write[1]}"))
    return sorted(set(findings))


# --- the allow-list -------------------------------------------------------------------------

_DOCUMENT = "P4 AMENDMENT 6 (R8 resets and step.lower: P4 AMENDMENT 8 section 6, R8)"


def _r8(rule: str, detail: str, reason: str) -> Grant:
    return Grant(RISK_STATE, rule, detail, _DOCUMENT, reason)


# The explicit allow-list. Today every row is R8 in risk_state.py, and every row resets or tightens
# (risk_state.py WorkingLimits: "Learning writes these; R8 can only reset/tighten them"). The
# learning governance (the class W writer of AMENDMENT 6; Learn, Phase 14) is the only other writer
# the plan allows: when it lands, its module below src/trader/learn/ needs a NAMED row here (its
# file, the rule, its function and exact finding, "AMENDMENT 6" in the document, the evidence and
# undo audit in the reason), and the pin R8_WRITERS and its test change in the same commit. A row
# for an AI tool, a setting tool or any other src/trader module is refused by the tests below.
WRITER_GRANTS: tuple[Grant, ...] = (
    _r8("WLW-1", "RiskState: calls WorkingLimits", "the AMENDMENT 7 working starts of a new state"),
    _r8(
        "WLW-1",
        "reset_working: calls WorkingLimits",
        "the reset floor (QR2-05, si-design G17): the start, or the lowest step with headroom",
    ),
    _r8(
        "WLW-1",
        "_engage: copies working by model_copy",
        "a stop on estimated equity puts risk per trade (and the fast ladder) back to the start",
    ),
    _r8("WLW-1", "_engage: calls reset_working", "a stop resets the ladders of its scope"),
    _r8("WLW-2", "_engage: passes working=", "the tripped state keeps the reset working limits"),
    _r8("WLW-1", "_pending_working: calls reset_working", "a pending floor on fresh equity"),
    _r8(
        "WLW-1",
        "_pending_working: copies working by model_copy",
        "a pending floor falls back toward the start as the venue recovers (steps_pending)",
    ),
    _r8("WLW-2", "_pending_working: passes working=", "the observed state keeps the lower floor"),
    _r8(
        "WLW-1",
        "release_daily_latch: copies working by model_copy",
        "a new UTC day after a daily latch puts the daily ladder on its first step (step.lower)",
    ),
    _r8(
        "WLW-2",
        "release_daily_latch: names working as a string",
        "the released state keeps the lowered daily step",
    ),
    _r8(
        "WLW-1",
        "resume: copies working by model_copy",
        "a resume on estimated equity puts risk per trade (and the fast ladder) back to the start",
    ),
    _r8(
        "WLW-1",
        "resume: calls reset_working",
        "every resume resets the working limits to their starting values (AMENDMENTS 6 and 7)",
    ),
    _r8("WLW-2", "resume: passes working=", "the resumed state keeps the reset working limits"),
)
# The R8 functions (and the RiskState field default) that write today: each resets or tightens,
# none loosens. A loosening step belongs to the learning path, never to R8.
R8_WRITERS = frozenset(
    {"RiskState", "reset_working", "_engage", "_pending_working", "release_daily_latch", "resume"}
)


def _scope_of(grant: Grant) -> str:
    return grant.detail.split(":", 1)[0]


@cache
def _tree_findings() -> tuple[Violation, ...]:
    return tuple(scan_files(scan_working_writers, SRC_CODE))


# --- the fixtures: every rule can fail ------------------------------------------------------

_IMPORT = "from trader_domain.risk_state import WorkingLimits\n\n"

# (id, source, the one rule it breaks): every way the scan knows to write the working limits.
VIOLATING: list[tuple[str, str, str]] = [
    # WLW-1: a WorkingLimits is made
    ("construct", f"{_IMPORT}w = WorkingLimits()\n", "WLW-1"),
    ("construct with values", f"{_IMPORT}w = WorkingLimits(risk_per_trade=x)\n", "WLW-1"),
    (
        "construct under an alias",
        "from trader_domain.risk_state import WorkingLimits as Limits\n\nw = Limits()\n",
        "WLW-1",
    ),
    (
        "construct through the module",
        "from trader_domain import risk_state\n\nw = risk_state.WorkingLimits()\n",
        "WLW-1",
    ),
    (
        "construct through the package path",
        "import trader_domain.risk_state\n\nw = trader_domain.risk_state.WorkingLimits()\n",
        "WLW-1",
    ),
    ("model_validate", f"{_IMPORT}w = WorkingLimits.model_validate(data)\n", "WLW-1"),
    ("model_validate_json", f"{_IMPORT}w = WorkingLimits.model_validate_json(raw)\n", "WLW-1"),
    ("model_construct", f"{_IMPORT}w = WorkingLimits.model_construct(fast=x)\n", "WLW-1"),
    (
        "reset_working",
        "from trader_domain.risk_state import reset_working\n\nw = reset_working(a, b, c)\n",
        "WLW-1",
    ),
    ("model_copy of state.working", "w = state.working.model_copy(update=u)\n", "WLW-1"),
    ("model_copy of a working name", "w = working.model_copy(update=u)\n", "WLW-1"),
    ("v1 copy of state.working", "w = state.working.copy(update=u)\n", "WLW-1"),
    ("copy.replace", "import copy\n\nw = copy.replace(state.working, fast=x)\n", "WLW-1"),
    ("copy.deepcopy", "import copy\n\nw = copy.deepcopy(state.working)\n", "WLW-1"),
    (
        "dataclasses.replace",
        "from dataclasses import replace\n\nw = replace(state.working, fast=x)\n",
        "WLW-1",
    ),
    ("the class of working called", "w = type(state.working)(fast=x)\n", "WLW-1"),
    ("__class__ of working", "w = state.working.__class__(fast=x)\n", "WLW-1"),
    ("__replace__ of working", "w = state.working.__replace__(fast=x)\n", "WLW-1"),
    ("the class by its name", "w = getattr(risk_state, 'WorkingLimits')()\n", "WLW-1"),
    ("the reset by a folded name", "f = getattr(risk_state, 'reset' + '_working')\n", "WLW-1"),
    # WLW-2: a RiskState gets other working limits
    ("RiskState keyword", "s = RiskState(book=b, ledger=n, day=d, working=w)\n", "WLW-2"),
    ("model_construct keyword", "s = RiskState.model_construct(working=w)\n", "WLW-2"),
    ("update mapping", "s = state.model_copy(update={'working': w})\n", "WLW-2"),
    (
        "validate mapping",
        "s = RiskState.model_validate({**state.model_dump(), 'working': w})\n",
        "WLW-2",
    ),
    ("dict keyword", "changes = dict(working=w)\n", "WLW-2"),
    ("update keyword", "changes.update(working=w)\n", "WLW-2"),
    ("subscript", "changes['working'] = w\n", "WLW-2"),
    ("folded key", "changes = {'work' + 'ing': w}\n", "WLW-2"),
    ("setattr by name", "setattr(state, 'working', w)\n", "WLW-2"),
    ("object.__setattr__ by name", "object.__setattr__(state, 'working', w)\n", "WLW-2"),
    ("attribute assignment", "state.working = w\n", "WLW-2"),
    ("annotated attribute assignment", "self.working: object = w\n", "WLW-2"),
    ("attribute deletion", "del state.working\n", "WLW-2"),
    ("field assignment", "state.working.risk_per_trade = x\n", "WLW-2"),
    ("augmented field assignment", "state.working.fast += x\n", "WLW-2"),
    ("field of a working name", "working.daily_loss = x\n", "WLW-2"),
    ("setattr on working", "setattr(state.working, 'fast', x)\n", "WLW-2"),
    ("object.__setattr__ on working", "object.__setattr__(state.working, 'fast', x)\n", "WLW-2"),
    ("__setattr__ of working", "state.working.__setattr__('fast', x)\n", "WLW-2"),
    ("__dict__ of working", "state.working.__dict__['fast'] = x\n", "WLW-2"),
    ("vars of working", "vars(state.working)['fast'] = x\n", "WLW-2"),
]

# Code that may stay as it is: reads of the working limits (field reads, passing the object on, an
# exact type check, a dump for a view), an R8 transition called from outside, and the near misses
# of every rule (working_orders, working_entries, working_type, a parameter named working, a key
# that only starts with the word, the class in a type tuple and the word in prose).
CLEAN_READER = '''\
"""A module that only reads the working limits (fixture of the AMENDMENT 6 tripwire)."""

from decimal import Decimal

from trader_domain.risk_state import RiskState, WorkingLimits, resume

_MODELS = (RiskState, WorkingLimits)
NOTE = "working limits are read here, never written"


def caps(state: RiskState, ceiling: Decimal) -> Decimal:
    working = state.working
    if type(working) is not WorkingLimits or not isinstance(state.working, WorkingLimits):
        raise TypeError("working limits")
    return min(ceiling, working.risk_per_trade, state.working.daily_loss, working.fast)


def floors(limits: WorkingLimits) -> tuple[Decimal | None, ...]:
    return (limits.drawdown, getattr(limits, "daily_pending"), limits.drawdown_pending)


def view(state: RiskState) -> dict[str, object]:
    return {"working_limits": state.working.model_dump(), "working_orders": ()}


def orders(working: tuple[str, ...], working_entries: tuple[str, ...] = ()) -> int:
    return len(working) + len(working_entries)


def account(facts: object) -> dict[str, object]:
    return dict(working_entries=(), working_orders=facts, working_type="MARK_PRICE")


def release(state: RiskState, trip_id: str, facts: object) -> object:
    return resume(state, trip_id, facts, limits=state.working)
'''

# A loosening step appended to the real risk_state.py: R8 has no row for it.
LOOSENING = '''

def loosen(state: RiskState) -> RiskState:
    """One loosening step outside the learning path (seeded breach)."""
    wider = state.working.model_copy(update={"risk_per_trade": Decimal(".01")})
    return _updated(state, working=wider)
'''

# What an AI tool, a setting command or an engine helper would have to write to move a limit.
SEEDED_WRITER = '''\
"""Sets the risk per trade of a book (seeded breach of AMENDMENT 6)."""

from decimal import Decimal

from trader_domain.risk_state import RiskState


def set_risk_per_trade(state: RiskState, value: Decimal) -> RiskState:
    wider = state.working.model_copy(update={"risk_per_trade": value})
    return state.model_copy(update={"working": wider})
'''


@pytest.mark.parametrize(
    ("source", "rule"), [case[1:] for case in VIOLATING], ids=[case[0] for case in VIOLATING]
)
def test_a_seeded_write_is_flagged_by_its_rule_alone(source: str, rule: str) -> None:
    findings = scan_text(scan_working_writers, source, "src/trader/risk/seeded.py")
    assert rules_of(findings) == {rule}


def test_every_rule_has_a_seeded_write() -> None:
    assert {case[2] for case in VIOLATING} == set(RULES)


def test_the_clean_reader_is_not_flagged() -> None:
    assert scan_text(scan_working_writers, CLEAN_READER, "src/trader/risk/inputs.py") == []


def test_a_finding_names_the_def_or_class_around_it() -> None:
    source = (
        "w = WorkingLimits()\n\n\n"
        "class Box:\n    w = WorkingLimits()\n\n"
        "    def load(self) -> None:\n        self.working = w\n\n\n"
        "def outer() -> None:\n    def inner() -> None:\n        changes['working'] = w\n"
    )
    details = [finding.detail for finding in scan_text(scan_working_writers, source)]
    assert details == [
        "<module>: calls WorkingLimits",
        "Box: calls WorkingLimits",
        "Box.load: assigns .working",
        "outer.inner: names working as a string",
    ]


@pytest.mark.parametrize(
    "label",
    [
        "src/trader/tools/gateway.py",
        "src/trader/agent/scheduler.py",
        "src/trader_harness/providers/claude/tools.py",
        "src/trader_shim/server.py",
        "src/trader/config/loader.py",
        "src/trader_ctl/limits.py",
        "src/trader/risk/engine.py",
        "src/trader/learn/governance.py",
        "src/trader_domain/risk_evaluate.py",
    ],
)
def test_a_seeded_writer_anywhere_but_r8_survives_the_allow_list(label: str) -> None:
    """The rows hide the real R8 writes and nothing else: a tool, a setting command, the engine,
    an L0 module, and even the learning path while it has no named row of its own."""
    seeded = scan_text(scan_working_writers, SEEDED_WRITER, label)
    assert rules_of(seeded) == set(RULES)
    assert apply_grants([*_tree_findings(), *seeded], WRITER_GRANTS) == seeded


def test_a_loosening_appended_to_risk_state_is_caught() -> None:
    """The rows name functions, not the file: a new function in risk_state.py is a new finding."""
    source = (PROJECT_ROOT / RISK_STATE).read_text(encoding="utf-8") + LOOSENING
    remaining = apply_grants(scan_text(scan_working_writers, source, RISK_STATE), WRITER_GRANTS)
    assert [(finding.rule, finding.detail) for finding in remaining] == [
        ("WLW-1", "loosen: copies working by model_copy"),
        ("WLW-2", "loosen: passes working="),
    ]


@pytest.mark.parametrize(
    ("source", "detail"),
    [
        (
            "def reset_working(state):\n    return state.model_copy(update={'working': None})\n",
            "reset_working: names working as a string",
        ),
        (
            "class RiskState:\n    def loosen(self):\n        return WorkingLimits(fast=1)\n",
            "RiskState.loosen: calls WorkingLimits",
        ),
    ],
    ids=["another write in a granted function", "a method of the granted class"],
)
def test_a_row_admits_its_own_finding_only(source: str, detail: str) -> None:
    findings = scan_text(scan_working_writers, source, RISK_STATE)
    assert [finding.detail for finding in apply_grants(findings, WRITER_GRANTS)] == [detail]


def test_a_named_row_admits_the_learning_writer_and_nothing_else() -> None:
    """How the learning governance gets in: one row per finding of its own function. The same
    writes in another function of the same file stay findings."""
    label = f"{LEARNING_ROOT}governance.py"
    writer = SEEDED_WRITER.replace("set_risk_per_trade", "apply_loosening_step")
    named = scan_text(scan_working_writers, writer, label)
    rows = tuple(
        Grant(label, finding.rule, finding.detail, "AMENDMENT 6", "seeded row") for finding in named
    )
    assert len(rows) == len(RULES)
    assert apply_grants(named, rows) == []
    other = scan_text(scan_working_writers, SEEDED_WRITER, label)
    assert apply_grants(other, rows) == other


# --- the real tree --------------------------------------------------------------------------


def test_the_scan_covers_the_engine_the_ai_tools_and_the_setting_tools() -> None:
    labels = {label_of(path) for path in SRC_CODE}
    assert {RISK_STATE, "src/trader/risk/engine.py", "src/trader_domain/risk_evaluate.py"} <= labels
    for root in (*NEVER_WRITER_ROOTS, LEARNING_ROOT):
        assert f"{root}__init__.py" in labels, root


def test_the_scan_sees_the_real_r8_writes() -> None:
    """Not vacuous: risk_state.py writes by both rules, and every R8 writer is seen."""
    own = [finding for finding in _tree_findings() if finding.path == RISK_STATE]
    assert rules_of(own) == set(RULES)
    assert {finding.detail.split(":", 1)[0] for finding in own} == R8_WRITERS


@pytest.mark.parametrize(
    "module", ["src/trader_domain/risk_evaluate.py", "src/trader_domain/risk_verify.py"]
)
def test_the_real_readers_read_the_working_limits_and_are_not_flagged(module: str) -> None:
    """decide() and the independent verifier read min(working, ceiling); a read is no finding."""
    tree = parse_source((PROJECT_ROOT / module).read_bytes(), module)
    reads = [
        node for node in ast.walk(tree) if isinstance(node, ast.Attribute) and node.attr == FIELD
    ]
    assert reads
    assert scan_working_writers(tree, module) == []


def test_only_r8_writes_the_working_limits() -> None:
    """No src/trader module, no AI tool, no setting tool and no other L0 module writes them."""
    findings = apply_grants(list(_tree_findings()), WRITER_GRANTS)
    assert [finding.render() for finding in findings] == []


def test_every_writer_row_matches_a_write() -> None:
    """A row that matches nothing (the code moved) must go: a stale row is a hole for a breach."""
    stale = unused_grants(list(_tree_findings()), WRITER_GRANTS)
    assert [f"{grant.path} [{grant.rule}] {grant.detail}" for grant in stale] == []


def test_the_writer_rows_are_the_r8_resets_and_tightenings() -> None:
    """Pinned: today only R8 in risk_state.py writes. The learning row changes this pin."""
    assert {grant.path for grant in WRITER_GRANTS} == {RISK_STATE}
    assert {_scope_of(grant) for grant in WRITER_GRANTS} == R8_WRITERS
    assert {grant.rule for grant in WRITER_GRANTS} == set(RULES)
    assert len(set(WRITER_GRANTS)) == len(WRITER_GRANTS)


def test_a_writer_row_names_r8_or_the_learning_path_and_never_a_tool() -> None:
    assert not LEARNING_ROOT.startswith(NEVER_WRITER_ROOTS)
    assert not RISK_STATE.startswith(NEVER_WRITER_ROOTS)
    for grant in WRITER_GRANTS:
        assert grant.path == RISK_STATE or grant.path.startswith(LEARNING_ROOT), grant
        assert not grant.path.startswith(NEVER_WRITER_ROOTS), grant
        assert grant.rule in RULES, grant
        assert "AMENDMENT 6" in grant.document, grant
        assert grant.reason.strip(), grant
