"""Placement of the commit-time content checks inside the native PAPER FULL (slice W2-S06).

PRICE-MOVES-LIMIT-ORDERS-20261119 and OQ6: the DECISION commit admission and the TX1 ENTRY
restriction run INSIDE the FULL transaction, after the configuration check and before the first
write, and judge the CURRENT Root read inside that transaction, never the Work's issued
predecessor. The pure predicates are tested in tests/unit/risk/test_commit_admission.py; the
functional receiver rows that drive them on the real Writer stay RED until the native PAPER
composition approves an entry (slices S07, S10 and S16). Until then this structural control
pins what no predicate test can see: where the Store calls them and on which Root.

Every mutant below is applied to the real source text and must turn the control RED (lesson 81).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import trader.store.repos.paper as paper_module

_CHECKS = (
    ("_require_admitted", "commit_admission"),
    ("_require_entry_unrestricted", "_entry_restriction"),
)


def _source() -> str:
    path = paper_module.__file__
    assert path is not None
    return Path(path).read_text(encoding="utf-8")


def _publish(tree: ast.Module) -> ast.FunctionDef:
    """The FULL callback ``publish`` nested in ``PaperRepository._publish_native_decision``."""
    repository = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "PaperRepository"
    )
    outer = next(
        node
        for node in repository.body
        if isinstance(node, ast.FunctionDef) and node.name == "_publish_native_decision"
    )
    return next(
        node for node in outer.body if isinstance(node, ast.FunctionDef) and node.name == "publish"
    )


def _is_transaction(node: ast.With) -> bool:
    return any(
        isinstance(item.context_expr, ast.Call)
        and isinstance(item.context_expr.func, ast.Attribute)
        and item.context_expr.func.attr == "transaction"
        and isinstance(item.context_expr.func.value, ast.Name)
        and item.context_expr.func.value.id == "writer"
        for item in node.items
    )


def _call_name(node: ast.AST) -> str | None:
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    return func.attr if isinstance(func, ast.Attribute) else None


def _assigned(block: ast.With, name: str) -> ast.Assign | None:
    return next(
        (
            node
            for node in ast.walk(block)
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == name
        ),
        None,
    )


def _reads_current_root(assign: ast.Assign | None) -> bool:
    """``latest = work._owner._capture_root()``: the Root current inside the transaction."""
    if assign is None or _call_name(assign.value) != "_capture_root":
        return False
    call = assign.value
    assert isinstance(call, ast.Call)
    owner = call.func
    return (
        isinstance(owner, ast.Attribute)
        and isinstance(owner.value, ast.Attribute)
        and owner.value.attr == "_owner"
        and isinstance(owner.value.value, ast.Name)
        and owner.value.value.id == "work"
    )


def _placement_faults(source: str) -> list[str]:
    """Every placement property the in-FULL checks must keep; empty when all hold."""
    faults: list[str] = []
    publish = _publish(ast.parse(source))
    blocks = [node for node in ast.walk(publish) if isinstance(node, ast.With)]
    transaction = next((node for node in blocks if _is_transaction(node)), None)
    if transaction is None:
        return ["no writer.transaction() block"]
    calls = {
        name: [
            node
            for node in ast.walk(transaction)
            if isinstance(node, ast.Call) and _call_name(node) == name
        ]
        for name in ("check_executable", "append_records_pending")
    }
    latest = _assigned(transaction, "latest")
    if not _reads_current_root(latest):
        faults.append("latest is not work._owner._capture_root() inside the transaction")
    first_write = min((node.lineno for node in calls["append_records_pending"]), default=0)
    # CHEAP-CHECKS-FIRST-20261120: the configuration check runs in the same Writer callback
    # before the transaction (and before the replay/encode work), so it is looked up in all of
    # ``publish``; it must still precede every in-FULL admission check.
    configured = min(
        (
            node.lineno
            for node in ast.walk(publish)
            if isinstance(node, ast.Call) and _call_name(node) == "check_executable"
        ),
        default=0,
    )
    for guard, predicate in _CHECKS:
        found = [
            node
            for node in ast.walk(transaction)
            if _call_name(node) == guard
            and isinstance(node, ast.Call)
            and len(node.args) == 1
            and _call_name(node.args[0]) == predicate
        ]
        if len(found) != 1:
            faults.append(guard + ": not called exactly once inside the transaction")
            continue
        inner = found[0].args[0]
        assert isinstance(inner, ast.Call)
        names = [arg.id if isinstance(arg, ast.Name) else ast.unparse(arg) for arg in inner.args]
        if names[-2:] != ["latest", "moment"]:
            faults.append(predicate + ": judged on " + ", ".join(names[-2:]))
        if not configured < found[0].lineno < first_write or latest is None:
            faults.append(guard + ": not between check_executable and the first write")
        elif latest.lineno > found[0].lineno:
            faults.append(guard + ": runs before the current Root is read")
    return faults


def test_the_in_full_checks_judge_the_current_root_before_the_first_write() -> None:
    """The real Store source keeps every placement property (positive control)."""
    assert _placement_faults(_source()) == []


_MUTANTS = {
    # The refusal is dropped: the reason is computed and discarded.
    "decision-admission-deleted": ("_require_admitted(\n", "str(\n"),
    "decision-judged-on-issued-predecessor": (
        "commit_admission(admission[0], admission[1], latest, moment)",
        "commit_admission(admission[0], admission[1], work._before, moment)",
    ),
    "entry-restriction-deleted": ("_require_entry_unrestricted(\n", "str(\n"),
    "entry-judged-on-issued-predecessor": (
        "_entry_restriction(entry_admission, latest, moment)",
        "_entry_restriction(entry_admission, work._before, moment)",
    ),
    "current-root-read-from-issued-predecessor": (
        "                            latest = work._owner._capture_root()  # noqa: SLF001\n",
        "                            latest = work._before  # noqa: SLF001\n",
    ),
}


@pytest.mark.parametrize("mutant", sorted(_MUTANTS))
def test_each_placement_mutant_turns_the_control_red(mutant: str) -> None:
    """Lesson 81: each mutant of the real source is caught by the control above."""
    source = _source()
    old, new = _MUTANTS[mutant]
    assert source.count(old) == 1
    assert _placement_faults(source.replace(old, new)) != []


_EXPENSIVE = ("capture_source", "prepare_native_paper_decision", "prepare_native_paper_entry")


def _cheap_first_faults(source: str) -> list[str]:
    """CHEAP-CHECKS-FIRST-20261120: the configuration READ check precedes the expensive work."""
    publish = _publish(ast.parse(source))
    checks = [
        node.lineno
        for node in ast.walk(publish)
        if isinstance(node, ast.Call) and _call_name(node) == "check_executable"
    ]
    expensive = [
        node.lineno
        for node in ast.walk(publish)
        if isinstance(node, ast.Call) and _call_name(node) in _EXPENSIVE
    ]
    if not checks:
        return ["check_executable is not called in publish"]
    if not expensive:
        return ["the replay/encode work was not found"]
    if min(checks) > min(expensive):
        return ["check_executable runs after the replay/encode work"]
    return []


def test_the_configuration_check_runs_before_the_replay_and_encode_work() -> None:
    """The DECISION/ENTRY FULL judges its configuration READ (and its deadline) before the
    seconds-long replay and encode work, so that work cannot make an on-time READ miss it."""
    assert _cheap_first_faults(_source()) == []


def test_moving_the_configuration_check_back_after_the_work_turns_the_control_red() -> None:
    """Lesson 81: the configuration check moved back into the transaction is caught."""
    source = _source()
    early = "            if executable:\n                # DECISION CHEAP-CHECKS-FIRST-20261120"
    assert source.count(early) == 1
    start = source.index(early)
    call = "configured.check_executable(work)\n"
    end = source.index(call, start) + len(call)
    anchor = "                        if admission is not None or entry_admission is not None:\n"
    assert source.count(anchor) == 1
    moved = (source[:start] + source[end:]).replace(
        anchor, "                        " + call + anchor
    )
    assert _cheap_first_faults(moved) != []


def _outer_check_faults(source: str) -> list[str]:
    """VALIDATE-AT-BOUNDARY-20261121: the configuration check runs once, inside the FULL job
    (``publish``), never a second identical time before the job in ``_publish_native_decision``."""
    tree = ast.parse(source)
    repository = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "PaperRepository"
    )
    outer = next(
        node
        for node in repository.body
        if isinstance(node, ast.FunctionDef) and node.name == "_publish_native_decision"
    )
    nested = _publish(tree)
    inside = [
        node.lineno
        for node in ast.walk(nested)
        if isinstance(node, ast.Call) and _call_name(node) == "check_executable"
    ]
    outside = [
        node.lineno
        for statement in outer.body
        if statement is not nested
        for node in ast.walk(statement)
        if isinstance(node, ast.Call) and _call_name(node) == "check_executable"
    ]
    faults = []
    if len(inside) != 1:
        faults.append(f"check_executable runs {len(inside)} times in publish, not once")
    if outside:
        faults.append(f"check_executable also runs before the job at lines {outside}")
    return faults


def test_the_configuration_check_runs_once_inside_the_full_job() -> None:
    assert _outer_check_faults(_source()) == []


def test_a_second_configuration_check_before_the_job_turns_the_control_red() -> None:
    """Lesson 81: the duplicate pre-job check put back is caught."""
    source = _source()
    anchor = "            configured.check_generation(deadline_ns=deadline)\n"
    at = source.index(anchor, source.index("    def _publish_native_decision(")) + len(anchor)
    duplicated = source[:at] + "            configured.check_executable(work)\n" + source[at:]
    assert _outer_check_faults(duplicated) != []
