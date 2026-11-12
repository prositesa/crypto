"""Failure-only observation of original code positions and frozen raising-frame DATA."""

import ast
import dis
import inspect
import json
import textwrap
import threading
from dataclasses import dataclass
from types import CodeType, FrameType, FunctionType, TracebackType


@dataclass(frozen=True)
class FailureSite:
    code: CodeType
    word: str
    clauses: tuple[int, ...]
    refusal_line: int
    raise_offsets: tuple[int, ...]
    assignment_line: int | None


def original_failure_site(
    function: object,
    condition: str,
    word: str,
    *,
    assignment: tuple[str, str] | None = None,
) -> FailureSite:
    """Derive positions from actual source; assert its guard and original raise bytecode."""
    assert type(function) is FunctionType
    code = function.__code__
    source, first = inspect.getsourcelines(function)
    tree = ast.parse(textwrap.dedent("".join(source)))
    wanted = ast.dump(ast.parse(condition, mode="eval").body, include_attributes=False)
    candidates = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.If) and ast.dump(node.test, include_attributes=False) == wanted
    ]
    assert len(candidates) == 1, "original guard condition changed"
    guard = candidates[0]
    assert isinstance(guard.test, ast.BoolOp)
    assert isinstance(guard.test.op, ast.Or)
    assert len(guard.body) == 1
    assert isinstance(guard.body[0], ast.Raise)
    refusal = guard.body[0]
    assert isinstance(refusal.exc, ast.Call)
    assert len(refusal.exc.args) == 1
    assert isinstance(refusal.exc.args[0], ast.Constant)
    assert refusal.exc.args[0].value == word
    clauses = tuple(first + item.lineno - 1 for item in guard.test.values)
    refusal_line = first + refusal.lineno - 1
    present = {line for _start, _end, line in code.co_lines()}
    assert len(set(clauses)) == len(clauses)
    assert set(clauses) <= present
    offsets = tuple(
        item.offset
        for item in dis.get_instructions(code)
        if item.opname == "RAISE_VARARGS"
        and item.positions is not None
        and item.positions.lineno == refusal_line
    )
    assert len(offsets) == 1, "source raise does not match original code positions"
    assignment_line = None
    if assignment is not None:
        name, expression = assignment
        expression_ast = ast.dump(ast.parse(expression, mode="eval").body, include_attributes=False)
        assignments = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == name
            and ast.dump(node.value, include_attributes=False) == expression_ast
        ]
        assert len(assignments) == 1, "original observed assignment changed"
        assignment_line = first + assignments[0].lineno - 1
        assert assignment_line in present
    return FailureSite(code, word, clauses, refusal_line, offsets, assignment_line)


def _primitive(value: object, depth: int = 0) -> bool:
    if depth > 6:
        return False
    if value is None or type(value) in (bool, int):
        return True
    if type(value) is str:
        return len(value) <= 1024
    if type(value) is list or type(value) is tuple:
        return len(value) <= 32 and all(_primitive(item, depth + 1) for item in value)
    if type(value) is dict:
        return len(value) <= 32 and all(
            type(key) is str and len(key) <= 128 and _primitive(item, depth + 1)
            for key, item in value.items()
        )
    return False


@dataclass(frozen=True)
class FrozenFailure:
    site: FailureSite
    frame_id: int
    thread_id: int
    reached: tuple[int, ...]
    facts_json: str

    def matches(self, traceback: TracebackType, error: BaseException) -> bool:
        return (
            traceback.tb_frame.f_code is self.site.code
            and id(traceback.tb_frame) == self.frame_id
            and traceback.tb_lineno == self.site.refusal_line
            and traceback.tb_lasti in self.site.raise_offsets
            and error.args == (self.site.word,)
        )

    def report(self) -> dict[str, object]:
        return {
            "grade": "MATCHED_ORIGINAL_FAILED_FRAME",
            "thread": self.thread_id,
            "clause_index": len(self.reached) - 1,
            "clause_line": self.reached[-1],
            "stored": json.loads(self.facts_json),
        }


def freeze_original_raise(
    site: FailureSite,
    frame: FrameType,
    reached: tuple[int, ...],
    facts: dict[str, object],
) -> FrozenFailure | None:
    """Called on LINE at the original raise, before unwind or a Future crosses threads."""
    if (
        frame.f_code is not site.code
        or frame.f_lineno != site.refusal_line
        or not reached
        or reached != site.clauses[: len(reached)]
        or not _primitive(facts)
    ):
        return None
    encoded = json.dumps(facts, separators=(",", ":"), sort_keys=True, allow_nan=False)
    if len(encoded.encode("utf-8")) > 8192:
        return None
    return FrozenFailure(site, id(frame), threading.get_ident(), reached, encoded)
