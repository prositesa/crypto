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

    WLW-1  a WorkingLimits is made: the class or ``reset_working`` (under any import, alias or
           module path), or the class of a working object (``type(x.working)``,
           ``x.working.__class__``), called, reached (``.model_validate``, ``.__new__``, any
           attribute) or used as a value (an alias, a base class, an argument such as
           ``default_factory=``, ``TypeAdapter(...)`` or ``partial(...)``); a working object copied
           or rebuilt (``.model_copy``, ``.model_validate``, ``copy.replace(...)``, a ``getattr``
           of one of them or of a computed name); or either name as a string
    WLW-2  a RiskState gets other working limits: a keyword ``working=`` in any call, the field
           name ``"working"`` as a string (an update or validate mapping, ``setattr``, a subscript),
           an assignment or deletion of ``x.working`` or of a field of a working object, or a
           ``setattr``, ``vars``, ``__dict__`` or ``__init__`` reach into one
    WLW-3  a RiskState is made from data: the class, ``restore_state`` or R8's ``from_record``
           called, reached or used as a value, so no tool hands the engine a whole state with
           working limits of its own; ``RiskState.start`` (the AMENDMENT 7 starts) is R8's entry

A working object is ``x.working``, a name ``working``, and a name the module binds to one: a
parameter or variable annotated with the class, or a name assigned from a working object (flow
insensitive, like the import resolver). The field name is reserved: the scan cannot tell a
RiskState from another model, so a keyword or a key named ``working`` is a finding wherever it
appears; other code says ``working_orders`` or ``working_entries``. A class may be named where it
only names a type: an annotation, the class argument of ``isinstance`` or ``issubclass``, an
identity, equality or membership test, a tuple of types bound to one name. Reading
(``state.working.daily_loss``, passing ``state.working`` on) and calling an R8 transition
(``resume``) are not writes. Out of reach of a static scan, and left to the R8 unit tests and the
P4-07 property: other values inside an existing R8 update, a mapping built at run time
(``model_copy(update=payload)``), a working object returned by a call or taken from a container,
and reflection beyond ``getattr`` and the listed attributes.

Every finding names the def or class around it, and every row of the allow-lists names its file,
rule, function and finding and how many writes it admits (the first ones by line). A write in a
new function, even in risk_state.py, and one more write of a granted kind in a granted function
are new findings. The rules are proven able to fail first: a seeded break (an in-memory source
string) for every kind of write and every table entry, a clean module that reads like real engine
code, the real risk_state.py with a loosening added, and seeded tool, engine, ctl and learning
modules that the allow-lists must not hide.
"""

import ast
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache

import pytest

from tests.architecture.rules.scope import Grant, apply_grants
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

RULES = ("WLW-1", "WLW-2", "WLW-3")
WRITE_RULES = ("WLW-1", "WLW-2")
RISK_STATE = "src/trader_domain/risk_state.py"
MEMORY_STORE = "src/trader/risk/memory_store.py"
ENGINE = "src/trader/risk/engine.py"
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
STATE = "RiskState"
# The names that make limits, by the dotted tail they resolve to: WLW-1 for the working class and
# the R8 reset, WLW-3 for a whole state and R8's restore. from_record is matched with its module
# (RiskLimits and RiskVerdict have a from_record of their own).
MAKERS = {
    CLASS: "WLW-1", "reset_working": "WLW-1",
    STATE: "WLW-3", "restore_state": "WLW-3", "risk_state.from_record": "WLW-3",
}  # fmt: skip
# The class of a working object is the class itself.
WORKING_CLASS = "type(working)"
# RiskState.start makes a state at the AMENDMENT 7 working starts: R8's own entry, not data.
R8_ENTRIES = frozenset({(STATE, "start")})
# Where a class only names a type: these calls (its class argument) and these tests.
TYPE_CHECKS = frozenset({"isinstance", "issubclass"})
TYPE_TESTS = (ast.Is, ast.IsNot, ast.Eq, ast.NotEq, ast.In, ast.NotIn)
# Ways to make an instance without calling the class: pydantic's (v2 names and the v1 aliases),
# its validator, and object's own.
CONSTRUCTORS = frozenset(
    {
        "model_validate", "model_validate_json", "model_validate_strings", "model_construct",
        "construct", "parse_obj", "parse_raw", "parse_file", "from_orm",
        "__pydantic_validator__", "__new__",
    }
)  # fmt: skip
# An attribute of a working object that makes a new one from it.
DERIVING = frozenset({"model_copy", "copy", "__copy__", "__deepcopy__", "__replace__"})
COPY_CALLS = frozenset({"copy.copy", "copy.deepcopy", "copy.replace", "dataclasses.replace"})
# WLW-2: the ways into the fields of a frozen working object.
MUTATING = frozenset({"__dict__", "__setattr__", "__delattr__", "__init__", "__setstate__"})
MUTATING_CALLS = frozenset(
    {"setattr", "delattr", "vars", "object.__setattr__", "object.__delattr__"}
)
# A name written as a string is the same write by reflection.
STRING_RULES = {
    CLASS: "WLW-1", "reset_working": "WLW-1", FIELD: "WLW-2",
    STATE: "WLW-3", "restore_state": "WLW-3",
}  # fmt: skip


# --- the scanner ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Module:
    """What the rules know of one module beyond a node: its imports, the parent of every node,
    the nodes inside annotations and the names bound to working objects."""

    resolver: Resolver
    parents: dict[int, ast.AST]
    annotations: frozenset[int]
    working_names: frozenset[str]

    def is_working(self, node: ast.AST) -> bool:
        """True for ``x.working`` and for a name bound to a working object."""
        if isinstance(node, ast.Attribute):
            return node.attr == FIELD
        return isinstance(node, ast.Name) and node.id in self.working_names


def _scoped(node: ast.AST, scope: str) -> Iterator[tuple[str, ast.AST]]:
    """Every node below ``node`` with the dotted name of the innermost def or class around it."""
    for child in ast.iter_child_nodes(node):
        yield scope, child
        inner = scope
        if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            inner = child.name if scope == MODULE_SCOPE else f"{scope}.{child.name}"
        yield from _scoped(child, inner)


def _named(node: ast.AST, resolver: Resolver) -> str | None:
    """The maker that a name or attribute stands for, under any import, alias or module path."""
    if not isinstance(node, ast.Name | ast.Attribute) or not isinstance(node.ctx, ast.Load):
        return None
    dotted = resolver.qualified(node) or (node.attr if isinstance(node, ast.Attribute) else "")
    return next((key for key in MAKERS if dotted == key or dotted.endswith(f".{key}")), None)


def _annotations(tree: ast.Module) -> frozenset[int]:
    """Every node inside an annotation, except a call there and its arguments
    (``Annotated[..., Field(default_factory=...)]`` is not a type)."""
    roots: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            roots.append(node.annotation)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.returns is not None:
            roots.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            roots.append(node.annotation)
    inside: set[int] = set()
    while roots:
        node = roots.pop()
        if not isinstance(node, ast.Call):
            inside.add(id(node))
            roots.extend(ast.iter_child_nodes(node))
    return frozenset(inside)


def _working_names(tree: ast.Module, resolver: Resolver) -> frozenset[str]:
    """``working`` and every name the module binds to a working object: a parameter or variable
    annotated with the class, or a name assigned from a working object (flow-insensitive)."""
    names = {FIELD}
    annotated: list[tuple[str, ast.expr]] = []
    bound: list[tuple[str, ast.expr]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            annotated.append((node.arg, node.annotation))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            annotated.append((node.target.id, node.annotation))
            if node.value is not None:
                bound.append((node.target.id, node.value))
        elif isinstance(node, ast.NamedExpr):
            bound.append((node.target.id, node.value))
        elif isinstance(node, ast.Assign):
            bound.extend(
                (name.id, node.value) for name in node.targets if isinstance(name, ast.Name)
            )
    for name, annotation in annotated:
        if any(_named(part, resolver) == CLASS for part in ast.walk(annotation)):
            names.add(name)
    while grown := {
        name
        for name, value in bound
        if name not in names
        and (
            (isinstance(value, ast.Attribute) and value.attr == FIELD)
            or (isinstance(value, ast.Name) and value.id in names)
        )
    }:
        names |= grown
    return frozenset(names)


def _module(tree: ast.Module) -> _Module:
    resolver = Resolver(tree)
    parents = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    return _Module(resolver, parents, _annotations(tree), _working_names(tree, resolver))


def _string(node: ast.AST) -> str | None:
    """The value of a string constant, or of a ``+`` chain, an f-string or a ``sep.join`` over a
    literal list or tuple of them; else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    glue: str | None = ""
    pieces: list[ast.AST] = []
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        pieces = [node.left, node.right]
    elif isinstance(node, ast.JoinedStr):
        pieces = list(node.values)
    elif isinstance(node, ast.FormattedValue) and node.conversion == -1 and not node.format_spec:
        pieces = [node.value]
    elif (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "join"
        and len(node.args) == 1
        and not node.keywords
        and isinstance(node.args[0], ast.List | ast.Tuple)
    ):
        glue, pieces = _string(node.func.value), list(node.args[0].elts)
    if glue is None or not pieces:
        return None
    folded: list[str] = []
    for piece in pieces:
        value = _string(piece)
        if value is None:
            return None
        folded.append(value)
    return glue.join(folded)


def _class_of_working(node: ast.AST, module: _Module) -> bool:
    """True for ``type(<working>)`` and for ``<working>.__class__`` read."""
    if isinstance(node, ast.Call):
        return (
            module.resolver.qualified(node.func) == "type"
            and len(node.args) == 1
            and module.is_working(node.args[0])
        )
    return (
        isinstance(node, ast.Attribute)
        and isinstance(node.ctx, ast.Load)
        and node.attr == "__class__"
        and module.is_working(node.value)
    )


def _names_a_type(node: ast.AST, module: _Module) -> bool:
    """True where a class only names a type: an annotation, the class argument of isinstance or
    issubclass, an identity, equality or membership test, a tuple of types bound to one name."""
    if id(node) in module.annotations:
        return True
    holder, parent = node, module.parents.get(id(node))
    while isinstance(parent, ast.Tuple) or (
        isinstance(parent, ast.BinOp) and isinstance(parent.op, ast.BitOr)
    ):
        holder, parent = parent, module.parents.get(id(parent))
    if isinstance(parent, ast.Compare):
        return all(isinstance(op, TYPE_TESTS) for op in parent.ops)
    if isinstance(parent, ast.Call):
        return (
            module.resolver.qualified(parent.func) in TYPE_CHECKS
            and len(parent.args) == 2
            and parent.args[1] is holder
        )
    if not isinstance(holder, ast.Tuple):
        return False
    if isinstance(parent, ast.Assign):
        return len(parent.targets) == 1 and isinstance(parent.targets[0], ast.Name)
    return isinstance(parent, ast.AnnAssign) and isinstance(parent.target, ast.Name)


def _folded_further(node: ast.AST, module: _Module) -> bool:
    """True for a piece of a larger string fold (the fold is reported, not its pieces)."""
    parent = module.parents.get(id(node))
    if isinstance(parent, ast.List | ast.Tuple):
        parent = module.parents.get(id(parent))
    return parent is not None and _string(parent) is not None


def _maker_use(node: ast.AST, maker: str, module: _Module) -> str | None:
    """How a maker is used: called, reached by an attribute, or as a value; None for a type."""
    parent = module.parents.get(id(node))
    if isinstance(parent, ast.Call) and parent.func is node:
        return f"calls {maker}"
    if isinstance(parent, ast.Attribute):
        return None if (maker, parent.attr) in R8_ENTRIES else f"reaches {maker}.{parent.attr}"
    return None if _names_a_type(node, module) else f"uses {maker} as a value"


def _working_attribute(attr: str) -> tuple[str, str] | None:
    """The write of reading ``attr`` from a working object, if it is one."""
    if attr in DERIVING:
        return "WLW-1", f"copies working by {attr}"
    if attr in CONSTRUCTORS:
        return "WLW-1", f"rebuilds working by {attr}"
    if attr in MUTATING:
        return "WLW-2", f"reaches working by {attr}"
    if attr == "__class__":
        return "WLW-1", f"uses {WORKING_CLASS} as a value"
    return None


def _call_write(call: ast.Call, module: _Module) -> tuple[str, str] | None:
    if not call.args or not module.is_working(call.args[0]):
        return None
    name = module.resolver.qualified(call.func) or ""
    if name in COPY_CALLS:
        return "WLW-1", f"copies working by {name}"
    if name in MUTATING_CALLS:
        return "WLW-2", f"calls {name} on working"
    if name == "getattr":
        attr = _string(call.args[1]) if len(call.args) > 1 else None
        if attr is None:
            return "WLW-1", "calls getattr on working with a computed name"
        return _working_attribute(attr)
    return None


def _attribute_write(node: ast.Attribute, module: _Module) -> tuple[str, str] | None:
    if isinstance(node.ctx, ast.Store | ast.Del):
        verb = "deletes" if isinstance(node.ctx, ast.Del) else "assigns"
        if node.attr == FIELD:
            return "WLW-2", f"{verb} .working"
        if module.is_working(node.value):
            return "WLW-2", f"{verb} a field of working"
        return None
    return _working_attribute(node.attr) if module.is_working(node.value) else None


def _string_write(node: ast.AST, module: _Module) -> tuple[str, str] | None:
    """A reserved name written as a string, reported once for the whole fold."""
    value = _string(node)
    if value is None or value not in STRING_RULES or _folded_further(node, module):
        return None
    return STRING_RULES[value], f"names {value} as a string"


def _write(node: ast.AST, module: _Module) -> tuple[str, str] | None:
    """The rule and the finding text of ``node`` when it writes the working limits."""
    maker = _named(node, module.resolver)
    if maker is None and _class_of_working(node, module):
        maker = WORKING_CLASS
    if maker is not None:
        use = _maker_use(node, maker, module)
        return None if use is None else (MAKERS.get(maker, "WLW-1"), use)
    if isinstance(node, ast.Attribute):
        return _attribute_write(node, module)
    if isinstance(node, ast.keyword) and node.arg == FIELD:
        return "WLW-2", "passes working="
    if isinstance(node, ast.Call) and (write := _call_write(node, module)) is not None:
        return write
    return _string_write(node, module)


def scan_working_writers(tree: ast.Module, label: str) -> list[Violation]:
    """Flag every write of the working limits in one module, named by the def or class around it
    (``<module>`` at the top level, ``Class.method`` for a method)."""
    module = _module(tree)
    findings: list[Violation] = []
    for scope, node in _scoped(tree, MODULE_SCOPE):
        write = _write(node, module)
        if write is not None and isinstance(node, ast.expr | ast.keyword):
            findings.append(Violation(label, node.lineno, write[0], f"{scope}: {write[1]}"))
    return sorted(set(findings))


# --- the allow-lists ------------------------------------------------------------------------

Row = tuple[Grant, int]  # a grant and the number of writes it admits

_DOCUMENT = "P4 AMENDMENT 6 (R8 resets and step.lower: P4 AMENDMENT 8 section 6, R8)"
_RESTORE = "P4 AMENDMENT 6 (R8 restore D-01, KS-02; R11 audit-first store KS-03)"


def _r8(rule: str, detail: str, reason: str, writes: int = 1) -> Row:
    return Grant(RISK_STATE, rule, detail, _DOCUMENT, reason), writes


def admit(findings: list[Violation], rows: tuple[Row, ...]) -> list[Violation]:
    """The findings the rows do not admit. A row admits as many findings as it counts, the first
    ones by line, so one more write of a granted kind in a granted function stays a finding."""
    left = dict(rows)
    remaining: list[Violation] = []
    for finding in sorted(findings):
        grant = next((row for row, count in left.items() if count and row.matches(finding)), None)
        if grant is None:
            remaining.append(finding)
        else:
            left[grant] -= 1
    return remaining


# The explicit allow-list of WLW-1 and WLW-2. Today every row is R8 in risk_state.py, and every row
# resets or tightens (risk_state.py WorkingLimits: "Learning writes these; R8 can only
# reset/tighten them"). The learning governance (the class W writer of AMENDMENT 6; Learn, Phase
# 14) is the only other writer the plan allows: when it lands, its module below src/trader/learn/
# needs a NAMED row here (its file, the rule, its function and exact finding, the writes it
# admits, "AMENDMENT 6" in the document, the evidence and undo audit in the reason), and the pin
# R8_WRITERS and its tests change in the same commit. A row for an AI tool, a setting tool or any
# other src/trader module is refused by the tests below.
WRITER_ROWS: tuple[Row, ...] = (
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
    _r8(
        "WLW-1",
        "_pending_working: calls reset_working",
        "a pending floor on fresh equity (the reset branch, and the floor the step compares with)",
        writes=2,
    ),
    _r8(
        "WLW-1",
        "_pending_working: copies working by model_copy",
        "a pending floor falls back toward the start as the venue recovers (steps_pending)",
    ),
    _r8(
        "WLW-2",
        "_pending_working: passes working=",
        "the observed state keeps the lower floor (the reset branch and the step branch)",
        writes=2,
    ),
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

# The explicit allow-list of WLW-3: R8 validating its own states and records, the R11 store checking
# a state R8 made against its audit record, and the R11 engine copying a stored state verbatim. No
# row may name a tool or a setting tool.
RESTORE_ROWS: tuple[Row, ...] = (
    (
        Grant(
            RISK_STATE, "WLW-3", "_updated: reaches RiskState.model_validate", _RESTORE,
            "every R8 transition revalidates the whole state it changed",
        ),
        1,
    ),
    (
        Grant(
            RISK_STATE, "WLW-3", "from_record: reaches RiskState.model_validate", _RESTORE,
            "the verified restore of a sealed record (the caller maps a failure to ENGINE_FAULT)",
        ),
        1,
    ),
    (
        Grant(
            MEMORY_STORE, "WLW-3", "_state: uses RiskState as a value", _RESTORE,
            "a verbatim copy of a state R8 made, checked field by field (_same_shape)",
        ),
        1,
    ),
    (
        Grant(
            MEMORY_STORE, "WLW-3", "_states: reaches RiskState.model_validate", _RESTORE,
            "reads the audit record of each declared update back to pair them one to one",
        ),
        1,
    ),
    (
        Grant(
            ENGINE, "WLW-3", "RiskEngine._preview: uses RiskState as a value", _RESTORE,
            "the dry-run preview evaluates a detached verbatim copy of the stored state (_model)",
        ),
        1,
    ),
    (
        Grant(
            "src/trader/risk/durable_state.py", "WLW-3",
            "durable_state: uses RiskState as a value", _RESTORE,
            "the durable owner's verbatim copy of a state R8 made (_model, checked field by field "
            "with _same_shape) that must keep its durable identity; no construction from data, "
            "no working mutation, no RESTORED status",
        ),
        1,
    ),
    (
        Grant(
            "src/trader/store/repos/risk.py", "WLW-3",
            "SqlRiskStore.save.write: reaches RiskState.model_validate", _RESTORE,
            "E4 SQL materializes only the latest actual sealed/audited R8 state of the exact "
            "book/scope, with full canonical equality before and after native validation; "
            "no state construction, working mutation, RESTORED status or R8 append",
        ),
        1,
    ),
)  # fmt: skip
ROWS = WRITER_ROWS + RESTORE_ROWS
WRITER_GRANTS = tuple(grant for grant, _ in WRITER_ROWS)
GRANTS = tuple(grant for grant, _ in ROWS)


def _scope_of(grant: Grant) -> str:
    return grant.detail.split(":", 1)[0]


@cache
def _tree_findings() -> tuple[Violation, ...]:
    return tuple(scan_files(scan_working_writers, SRC_CODE))


def _found(source: str, label: str = "snippet.py") -> list[tuple[str, str]]:
    return [
        (finding.rule, finding.detail) for finding in scan_text(scan_working_writers, source, label)
    ]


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
    ("construct through a loaded module", "w = import_module(m).WorkingLimits()\n", "WLW-1"),
    ("model_validate", f"{_IMPORT}w = WorkingLimits.model_validate(data)\n", "WLW-1"),
    ("unbound model_copy", f"{_IMPORT}w = WorkingLimits.model_copy(w0, update=u)\n", "WLW-1"),
    ("an alias by assignment", f"{_IMPORT}make = WorkingLimits\nw = make(fast=x)\n", "WLW-1"),
    ("an alias by unpacking", f"{_IMPORT}make, other = WorkingLimits, None\n", "WLW-1"),
    ("a subclass", f"{_IMPORT}class Wider(WorkingLimits):\n    fast: Decimal\n", "WLW-1"),
    (
        "default_factory",
        (
            f"{_IMPORT}class Shadow(BaseModel):\n"
            "    limits: WorkingLimits = Field(default_factory=WorkingLimits)\n"
        ),
        "WLW-1",
    ),
    (
        "default_factory inside an annotation",
        f"{_IMPORT}limits: Annotated[WorkingLimits, Field(default_factory=WorkingLimits)]\n",
        "WLW-1",
    ),
    (
        "TypeAdapter",
        f"{_IMPORT}w = TypeAdapter(WorkingLimits).validate_python(data)\n",
        "WLW-1",
    ),
    ("partial", f"{_IMPORT}w = functools.partial(WorkingLimits, fast=x)()\n", "WLW-1"),
    ("getattr of the class", f"{_IMPORT}f = getattr(WorkingLimits, 'model_validate')\n", "WLW-1"),
    (
        "reset_working",
        "from trader_domain.risk_state import reset_working\n\nw = reset_working(a, b, c)\n",
        "WLW-1",
    ),
    (
        "reset_working as a value",
        (
            "from trader_domain.risk_state import reset_working\n\n"
            "f = functools.partial(reset_working, reset_fast=True)\n"
        ),
        "WLW-1",
    ),
    ("model_copy of state.working", "w = state.working.model_copy(update=u)\n", "WLW-1"),
    ("model_copy of a working name", "w = working.model_copy(update=u)\n", "WLW-1"),
    ("v1 copy of state.working", "w = state.working.copy(update=u)\n", "WLW-1"),
    ("model_validate of state.working", "w = state.working.model_validate(data)\n", "WLW-1"),
    ("model_construct of a working name", "w = working.model_construct(fast=x)\n", "WLW-1"),
    (
        "model_copy of a parameter annotated with the class",
        (
            f"{_IMPORT}def f(limits: WorkingLimits | None) -> object:\n"
            "    return limits.model_copy(update=u)\n"
        ),
        "WLW-1",
    ),
    (
        "model_copy of a variable annotated with the class",
        f"{_IMPORT}limits: WorkingLimits = load()\nw = limits.model_copy(update=u)\n",
        "WLW-1",
    ),
    (
        "model_copy of a local alias of working",
        "w = state.working\nv = w.model_copy(update=u)\n",
        "WLW-1",
    ),
    (
        "copy of an alias of an alias",
        "import copy\n\na = state.working\nb = a\nif (c := b):\n    d = copy.copy(c)\n",
        "WLW-1",
    ),
    ("copy.replace", "import copy\n\nw = copy.replace(state.working, fast=x)\n", "WLW-1"),
    (
        "dataclasses.replace",
        "from dataclasses import replace\n\nw = replace(state.working, fast=x)\n",
        "WLW-1",
    ),
    ("the class of working called", "w = type(state.working)(fast=x)\n", "WLW-1"),
    ("the class of working validated", "w = type(state.working).model_validate(d)\n", "WLW-1"),
    ("the class of working as a value", "make = type(working)\n", "WLW-1"),
    ("__class__ of working called", "w = state.working.__class__(fast=x)\n", "WLW-1"),
    ("__class__ of working validated", "w = working.__class__.model_construct()\n", "WLW-1"),
    ("getattr copy of working", "w = getattr(state.working, 'model_copy')(update=u)\n", "WLW-1"),
    ("getattr __class__ of working", "make = getattr(state.working, '__class__')\n", "WLW-1"),
    ("getattr with a computed name", "f = getattr(state.working, name)\n", "WLW-1"),
    ("the class by its name", "w = getattr(risk_state, 'WorkingLimits')()\n", "WLW-1"),
    ("the reset by a folded name", "f = getattr(risk_state, 'reset' + '_working')\n", "WLW-1"),
    ("the reset by an f-string", "f = getattr(risk_state, f\"reset_{'working'}\")\n", "WLW-1"),
    # WLW-2: a RiskState gets other working limits
    ("constructor keyword", "s = Shadow(book=b, ledger=n, day=d, working=w)\n", "WLW-2"),
    ("R8 update keyword", "s = _updated(state, working=w)\n", "WLW-2"),
    ("model_construct keyword", "s = state.model_construct(working=w)\n", "WLW-2"),
    ("update mapping", "s = state.model_copy(update={'working': w})\n", "WLW-2"),
    (
        "validate mapping",
        "s = type(state).model_validate({**state.model_dump(), 'working': w})\n",
        "WLW-2",
    ),
    ("dict keyword", "changes = dict(working=w)\n", "WLW-2"),
    ("update keyword", "changes.update(working=w)\n", "WLW-2"),
    ("subscript", "changes['working'] = w\n", "WLW-2"),
    ("folded key", "changes = {'work' + 'ing': w}\n", "WLW-2"),
    ("f-string key", "changes = {f\"work{'ing'}\": w}\n", "WLW-2"),
    ("joined key", "changes = {''.join(['work', 'ing']): w}\n", "WLW-2"),
    ("joined tuple key", "changes = {''.join(('wor', 'king')): w}\n", "WLW-2"),
    ("setattr by name", "setattr(state, 'working', w)\n", "WLW-2"),
    ("object.__setattr__ by name", "object.__setattr__(state, 'working', w)\n", "WLW-2"),
    ("attribute assignment", "state.working = w\n", "WLW-2"),
    ("annotated attribute assignment", "self.working: object = w\n", "WLW-2"),
    ("attribute deletion", "del state.working\n", "WLW-2"),
    ("field assignment", "state.working.risk_per_trade = x\n", "WLW-2"),
    ("augmented field assignment", "state.working.fast += x\n", "WLW-2"),
    ("field of a working name", "working.daily_loss = x\n", "WLW-2"),
    ("field of a local alias", "w = state.working\nw.fast = x\n", "WLW-2"),
    ("the class of working swapped", "state.working.__class__ = Wider\n", "WLW-2"),
    ("setattr on working", "setattr(state.working, 'fast', x)\n", "WLW-2"),
    ("__init__ of working", "state.working.__init__(fast=x)\n", "WLW-2"),
    ("__dict__ of working", "state.working.__dict__['fast'] = x\n", "WLW-2"),
    ("vars of working", "vars(state.working)['fast'] = x\n", "WLW-2"),
    # WLW-3: a RiskState is made from data
    ("a state from a payload", "s = RiskState.model_validate_json(payload)\n", "WLW-3"),
    ("a state called with a mapping", "s = RiskState(**payload)\n", "WLW-3"),
    ("a state through TypeAdapter", "s = TypeAdapter(RiskState).validate_python(d)\n", "WLW-3"),
    (
        "from_record",
        "from trader_domain.risk_state import from_record\n\ns = from_record(record)\n",
        "WLW-3",
    ),
    (
        "from_record through the module",
        "from trader_domain import risk_state\n\ns = risk_state.from_record(record)\n",
        "WLW-3",
    ),
    (
        "restore_state",
        (
            "from trader_domain.risk_state import restore_state\n\n"
            "t = restore_state(record, fallback=f, now_ns=n)\n"
        ),
        "WLW-3",
    ),
    ("the state by its name", "s = getattr(risk_state, 'RiskState')(**payload)\n", "WLW-3"),
]

# Code that may stay as it is: reads of the working limits (field reads, passing the object on, an
# exact type check, a dump for a view), an R8 transition and R8's start called from outside, and
# the near misses of every rule (working_orders, working_entries, working_type, a parameter named
# working, a key that only starts with the word, a from_record of another class, the classes in
# annotations, type checks and a type tuple, and the word in prose).
CLEAN_READER = '''\
"""A module that only reads the working limits (fixture of the AMENDMENT 6 tripwire)."""

from decimal import Decimal

from trader_domain.risk_limits import RiskLimits
from trader_domain.risk_state import RiskState, WorkingLimits, resume

_MODELS = (RiskState, WorkingLimits)
_LIMIT_MODELS: tuple[type, ...] = (WorkingLimits,)
NOTE = "working limits are read here, never written"


def caps(state: RiskState, ceiling: Decimal) -> Decimal:
    working = state.working
    if type(working) is not WorkingLimits or not isinstance(state.working, WorkingLimits):
        raise TypeError("working limits")
    return min(ceiling, working.risk_per_trade, state.working.daily_loss, working.fast)


def floors(limits: WorkingLimits) -> tuple[Decimal | None, ...]:
    return (limits.drawdown, getattr(limits, "daily_pending"), limits.drawdown_pending)


def exact(value: object, limits: WorkingLimits | None = None) -> bool:
    return (
        type(value) in (RiskState, WorkingLimits)
        or isinstance(value, WorkingLimits | None)
        or issubclass(type(value), (RiskState, WorkingLimits))
        or value.__class__ is WorkingLimits
        or limits.__class__ is not WorkingLimits
        or type(limits) == WorkingLimits
    )


def view(state: RiskState) -> dict[str, object]:
    return {"working_limits": state.working.model_dump(), "working_orders": ()}


def orders(working: tuple[str, ...], working_entries: tuple[str, ...] = ()) -> int:
    return len(working) + len(working_entries)


def account(facts: object) -> dict[str, object]:
    return dict(working_entries=(), working_orders=facts, working_type="MARK_PRICE")


def start(book: object, scope: object, equity: Decimal, now_ns: int) -> RiskState:
    return RiskState.start(book=book, scope=scope, equity=equity, durable=False, now_ns=now_ns)


def limits_of(record: dict[str, object]) -> RiskLimits:
    return RiskLimits.from_record(record)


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

# One more write of a granted kind inside a granted R8 function (in memory, before the anchor).
INSERTED_LOOSENINGS = [
    (
        "resume",
        "    state = _updated(\n        state,\n        ledger=ledger,\n        working=working,\n",
        '    working = working.model_copy(update={"risk_per_trade": Decimal(".05")})\n',
        "resume: copies working by model_copy",
    ),
    (
        "release_daily_latch",
        "    changes: dict[str, object] = {\n",
        '    working = state.working.model_copy(update={"daily_loss": Decimal(".20")})\n',
        "release_daily_latch: copies working by model_copy",
    ),
]

# What an AI tool, a setting command or an engine helper would have to write to move a limit.
SEEDED_WRITER = '''\
"""Sets the risk per trade of a book (seeded breach of AMENDMENT 6)."""

from decimal import Decimal

from trader_domain.risk_state import RiskState


def set_risk_per_trade(state: RiskState, value: Decimal, payload: bytes) -> RiskState:
    wider = state.working.model_copy(update={"risk_per_trade": value})
    stored = RiskState.model_validate_json(payload)
    return stored.model_copy(update={"working": wider})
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


# --- every table entry is pinned by a seeded case (the expected names are written out) -----------

_CONSTRUCTORS = (
    "model_validate", "model_validate_json", "model_validate_strings", "model_construct",
    "construct", "parse_obj", "parse_raw", "parse_file", "from_orm",
    "__pydantic_validator__", "__new__",
)  # fmt: skip
_DERIVING = ("model_copy", "copy", "__copy__", "__deepcopy__", "__replace__")
_COPY_CALLS = ("copy.copy", "copy.deepcopy", "copy.replace", "dataclasses.replace")
_MUTATING = ("__dict__", "__setattr__", "__delattr__", "__init__", "__setstate__")
_MUTATING_CALLS = ("setattr", "delattr", "vars", "object.__setattr__", "object.__delattr__")
_MAKERS = (
    ("WorkingLimits", "WorkingLimits", "WLW-1"),
    ("reset_working", "reset_working", "WLW-1"),
    ("RiskState", "RiskState", "WLW-3"),
    ("restore_state", "restore_state", "WLW-3"),
    ("from_record", "risk_state.from_record", "WLW-3"),
)
_STRINGS = (
    ("WorkingLimits", "WLW-1"),
    ("reset_working", "WLW-1"),
    ("working", "WLW-2"),
    ("RiskState", "WLW-3"),
    ("restore_state", "WLW-3"),
)


def test_the_tables_are_the_pinned_entries() -> None:
    """A table entry without a seeded case below fails here; a dropped one fails below."""
    assert frozenset(_CONSTRUCTORS) == CONSTRUCTORS
    assert frozenset(_DERIVING) == DERIVING
    assert frozenset(_COPY_CALLS) == COPY_CALLS
    assert frozenset(_MUTATING) == MUTATING
    assert frozenset(_MUTATING_CALLS) == MUTATING_CALLS
    assert {key: rule for _, key, rule in _MAKERS} == MAKERS
    assert dict(_STRINGS) == STRING_RULES


@pytest.mark.parametrize("name", _CONSTRUCTORS)
def test_every_constructor_is_a_write_on_the_class_and_on_a_working_object(name: str) -> None:
    assert _found(f"{_IMPORT}w = WorkingLimits.{name}(d)\n") == [
        ("WLW-1", f"<module>: reaches WorkingLimits.{name}")
    ]
    assert _found(f"w = state.working.{name}(d)\n") == [
        ("WLW-1", f"<module>: rebuilds working by {name}")
    ]
    assert _found(f"w = getattr(working, '{name}')(d)\n") == [
        ("WLW-1", f"<module>: rebuilds working by {name}")
    ]


@pytest.mark.parametrize("name", _DERIVING)
def test_every_deriving_attribute_copies_working(name: str) -> None:
    expected = [("WLW-1", f"<module>: copies working by {name}")]
    assert _found(f"w = state.working.{name}()\n") == expected
    assert _found(f"w = getattr(state.working, '{name}')()\n") == expected


@pytest.mark.parametrize("name", _COPY_CALLS)
def test_every_copy_call_copies_working(name: str) -> None:
    source = f"import copy\nimport dataclasses\n\nw = {name}(state.working)\n"
    assert _found(source) == [("WLW-1", f"<module>: copies working by {name}")]


@pytest.mark.parametrize("name", _MUTATING)
def test_every_mutating_attribute_reaches_into_working(name: str) -> None:
    expected = [("WLW-2", f"<module>: reaches working by {name}")]
    assert _found(f"x = state.working.{name}\n") == expected
    assert _found(f"x = getattr(state.working, '{name}')\n") == expected


@pytest.mark.parametrize("name", _MUTATING_CALLS)
def test_every_mutating_call_reaches_into_working(name: str) -> None:
    assert _found(f"{name}(state.working, 'fast')\n") == [
        ("WLW-2", f"<module>: calls {name} on working")
    ]


@pytest.mark.parametrize(("name", "maker", "rule"), _MAKERS, ids=[case[0] for case in _MAKERS])
def test_every_maker_is_flagged_called_reached_and_as_a_value(
    name: str, maker: str, rule: str
) -> None:
    source = (
        f"from trader_domain.risk_state import {name}\n\n"
        f"a = {name}(d)\nb = {name}.load\nc = {name}\nok = isinstance(c, {name})\n"
    )
    assert _found(source) == [
        (rule, f"<module>: calls {maker}"),
        (rule, f"<module>: reaches {maker}.load"),
        (rule, f"<module>: uses {maker} as a value"),
    ]


@pytest.mark.parametrize("cls", ["type(state.working)", "state.working.__class__"])
def test_the_class_of_working_is_the_class(cls: str) -> None:
    """Both spellings of the class of a working object are the class: called, reached or used
    as a value they make one; in a type check they are read."""
    source = f"a = {cls}(d)\nb = {cls}.load\nc = {cls}\nok = {cls} is WorkingLimits\n"
    assert _found(source) == [
        ("WLW-1", "<module>: calls type(working)"),
        ("WLW-1", "<module>: reaches type(working).load"),
        ("WLW-1", "<module>: uses type(working) as a value"),
    ]


@pytest.mark.parametrize(("name", "rule"), _STRINGS, ids=[case[0] for case in _STRINGS])
def test_every_reserved_name_is_a_write_as_a_string(name: str, rule: str) -> None:
    assert _found(f"x = getattr(m, {name!r})\n") == [(rule, f"<module>: names {name} as a string")]


def test_a_finding_names_the_def_or_class_around_it() -> None:
    source = (
        "w = WorkingLimits()\n\n\n"
        "class Box:\n    w = WorkingLimits()\n\n"
        "    def load(self) -> None:\n        self.working = w\n\n\n"
        "def outer() -> None:\n    def inner() -> None:\n        changes['working'] = w\n\n"
        "    async def ainner() -> None:\n        state.working = w\n"
    )
    details = [finding.detail for finding in scan_text(scan_working_writers, source)]
    assert details == [
        "<module>: calls WorkingLimits",
        "Box: calls WorkingLimits",
        "Box.load: assigns .working",
        "outer.inner: names working as a string",
        "outer.ainner: assigns .working",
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
def test_a_seeded_writer_anywhere_but_r8_survives_the_allow_lists(label: str) -> None:
    """The rows hide the real R8 writes and nothing else: a tool, a setting command, the engine,
    an L0 module, and even the learning path while it has no named row of its own."""
    seeded = scan_text(scan_working_writers, SEEDED_WRITER, label)
    assert rules_of(seeded) == set(RULES)
    assert admit([*_tree_findings(), *seeded], ROWS) == seeded


def test_a_loosening_appended_to_risk_state_is_caught() -> None:
    """The rows name functions, not the file: a new function in risk_state.py is a new finding."""
    source = (PROJECT_ROOT / RISK_STATE).read_text(encoding="utf-8") + LOOSENING
    remaining = admit(scan_text(scan_working_writers, source, RISK_STATE), ROWS)
    assert [(finding.rule, finding.detail) for finding in remaining] == [
        ("WLW-1", "loosen: copies working by model_copy"),
        ("WLW-2", "loosen: passes working="),
    ]


@pytest.mark.parametrize(
    ("anchor", "inserted", "detail"),
    [case[1:] for case in INSERTED_LOOSENINGS],
    ids=[case[0] for case in INSERTED_LOOSENINGS],
)
def test_a_loosening_inside_a_granted_function_is_caught(
    anchor: str, inserted: str, detail: str
) -> None:
    """A row admits its count, not its kind: one more copy in resume or in the daily release is a
    finding, although a row for that function and that finding exists."""
    real = (PROJECT_ROOT / RISK_STATE).read_text(encoding="utf-8")
    assert real.count(anchor) == 1
    line = real[: real.index(anchor)].count("\n") + 1
    findings = scan_text(scan_working_writers, real.replace(anchor, inserted + anchor), RISK_STATE)
    remaining = admit(findings, ROWS)
    assert [(finding.line, finding.rule, finding.detail) for finding in remaining] == [
        (line, "WLW-1", detail)
    ]
    assert apply_grants(findings, GRANTS) == []  # the count is what catches it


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
        (
            (
                "def resume(state):\n    async def helper():\n"
                "        return state.working.model_copy(update=u)\n"
            ),
            "resume.helper: copies working by model_copy",
        ),
        (
            (
                "def resume(state):\n    a = state.working.model_copy(update=u)\n"
                "    b = state.working.model_copy(update=v)\n"
            ),
            "resume: copies working by model_copy",
        ),
    ],
    ids=[
        "another kind of write in a granted function",
        "a method of the granted class",
        "an async def inside a granted function",
        "a second write of a granted kind",
    ],
)
def test_a_row_admits_its_own_finding_only(source: str, detail: str) -> None:
    findings = scan_text(scan_working_writers, source, RISK_STATE)
    assert [finding.detail for finding in admit(findings, ROWS)] == [detail]


def test_a_named_row_admits_the_learning_writer_and_nothing_else() -> None:
    """How the learning governance gets in: one row per finding of its own function. The same
    writes in another function of the same file stay findings."""
    label = f"{LEARNING_ROOT}governance.py"
    writer = SEEDED_WRITER.replace("set_risk_per_trade", "apply_loosening_step")
    named = scan_text(scan_working_writers, writer, label)
    rows = tuple(
        (Grant(label, finding.rule, finding.detail, "AMENDMENT 6", "seeded row"), 1)
        for finding in named
    )
    assert len(rows) == len(RULES)
    assert admit(named, rows) == []
    other = scan_text(scan_working_writers, SEEDED_WRITER, label)
    assert admit(other, rows) == other


# --- the real tree --------------------------------------------------------------------------


def test_the_scan_covers_the_engine_the_ai_tools_and_the_setting_tools() -> None:
    labels = {label_of(path) for path in SRC_CODE}
    assert {RISK_STATE, MEMORY_STORE, "src/trader_domain/risk_evaluate.py"} <= labels
    for root in (*NEVER_WRITER_ROOTS, LEARNING_ROOT):
        assert f"{root}__init__.py" in labels, root


def test_the_scan_sees_the_real_r8_writes() -> None:
    """Not vacuous: risk_state.py writes by every rule, and every R8 writer is seen."""
    own = [finding for finding in _tree_findings() if finding.path == RISK_STATE]
    assert rules_of(own) == set(RULES)
    writes = {finding.detail.split(":", 1)[0] for finding in own if finding.rule in WRITE_RULES}
    assert writes == R8_WRITERS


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
    findings = admit(list(_tree_findings()), ROWS)
    assert [finding.render() for finding in findings] == []


def test_every_row_admits_exactly_its_count() -> None:
    """Pinned per row: a row that matches fewer writes than it counts (the code moved) must change,
    a stale row is a hole for a breach; one that matches more is a new write."""
    seen = Counter(
        grant for finding in _tree_findings() for grant in GRANTS if grant.matches(finding)
    )
    assert {(grant.path, grant.detail): seen[grant] for grant in GRANTS} == {
        (grant.path, grant.detail): writes for grant, writes in ROWS
    }


def test_the_writer_rows_are_the_r8_resets_and_tightenings() -> None:
    """Pinned: today only R8 in risk_state.py writes. The learning row changes this pin."""
    assert {grant.path for grant in WRITER_GRANTS} == {RISK_STATE}
    assert {_scope_of(grant) for grant in WRITER_GRANTS} == R8_WRITERS
    assert {grant.rule for grant in WRITER_GRANTS} == set(WRITE_RULES)
    assert {grant.rule for grant, _ in RESTORE_ROWS} == {"WLW-3"}
    assert {grant.path for grant, _ in RESTORE_ROWS} == {
        RISK_STATE,
        MEMORY_STORE,
        ENGINE,
        "src/trader/risk/durable_state.py",
        "src/trader/store/repos/risk.py",
    }
    assert len(set(GRANTS)) == len(GRANTS)
    assert all(type(writes) is int and writes >= 1 for _, writes in ROWS)


def test_a_writer_row_names_r8_or_the_learning_path_and_never_a_tool() -> None:
    assert not LEARNING_ROOT.startswith(NEVER_WRITER_ROOTS)
    assert not RISK_STATE.startswith(NEVER_WRITER_ROOTS)
    assert not MEMORY_STORE.startswith(NEVER_WRITER_ROOTS)
    assert not ENGINE.startswith(NEVER_WRITER_ROOTS)
    for grant in WRITER_GRANTS:
        assert grant.path == RISK_STATE or grant.path.startswith(LEARNING_ROOT), grant
    for grant in GRANTS:
        assert not grant.path.startswith(NEVER_WRITER_ROOTS), grant
        assert grant.rule in RULES, grant
        assert "AMENDMENT 6" in grant.document, grant
        assert grant.reason.strip(), grant


@pytest.mark.parametrize("extra", ["validate-again", "working-copy"])
def test_sql_restore_registration_cannot_admit_extra_validation_or_working_mutation(
    extra: str,
) -> None:
    label = "src/trader/store/repos/risk.py"
    source = (PROJECT_ROOT / label).read_text(encoding="utf-8")
    anchor = "                parsed = RiskState.model_validate(data)\n"
    assert source.count(anchor) == 1
    inserted = (
        anchor
        if extra == "validate-again"
        else "                parsed.working.model_copy(update=change)\n"
    )
    changed = source.replace(anchor, anchor + inserted)
    assert changed != source
    findings = scan_text(scan_working_writers, changed, label)
    remaining = admit(findings, ROWS)
    assert remaining
    if extra == "working-copy":
        assert "WLW-1" in {item.rule for item in remaining}
    else:
        assert "WLW-3" in {item.rule for item in remaining}


@pytest.mark.parametrize("extra", ["copy-again", "from-data", "working-copy"])
def test_durable_copy_registration_admits_only_its_one_verbatim_copy(extra: str) -> None:
    """The durable_state row admits its single _model copy: a second copy, a state made from
    data or a working mutation in the same function is still a finding."""
    label = "src/trader/risk/durable_state.py"
    source = (PROJECT_ROOT / label).read_text(encoding="utf-8")
    anchor = "    checked = _model(RiskState, value)\n"
    assert source.count(anchor) == 1
    inserted = {
        "copy-again": "    checked = _model(RiskState, checked)\n",
        "from-data": "    checked = RiskState.model_validate(payload)\n",
        "working-copy": "    checked.working.model_copy(update=change)\n",
    }[extra]
    changed = source.replace(anchor, anchor + inserted)
    assert changed != source
    assert admit(scan_text(scan_working_writers, source, label), ROWS) == []
    remaining = admit(scan_text(scan_working_writers, changed, label), ROWS)
    assert remaining
    assert ("WLW-1" if extra == "working-copy" else "WLW-3") in {item.rule for item in remaining}
