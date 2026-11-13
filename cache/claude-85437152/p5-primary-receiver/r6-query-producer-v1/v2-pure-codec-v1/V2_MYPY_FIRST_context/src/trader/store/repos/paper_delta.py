"""Exact flat deltas between consecutive canonical PAPER transition objects.

A delta is data, never trust. A reader applies it to the previous revision it
verified, re-encodes the complete canonical transition and compares the SHA-256
with the digest the writer audited; only then is the transition decoded.

Operations are flat ``["S", path, value]`` (set an existing key or index, or
append at the list's end) and ``["T", path, length]`` (shorten a list). A path
is a list of object keys (text) and list indexes (integers). The flat form keeps
an audited delta no deeper than the complete transition it replaces.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from trader.store.audit_db import AuditIntegrityError

if TYPE_CHECKING:
    from trader_domain.risk_records import JsonObject, JsonValue

_SET: Final = "S"
_TRIM: Final = "T"
_SET_SIZE: Final = 3


def diff(old: JsonObject, new: JsonObject) -> list[JsonValue]:
    """The operations that turn ``old`` into ``new`` (empty when they are equal)."""
    operations: list[JsonValue] = []
    _diff(old, new, [], operations)
    return operations


def _same_scalar(old: JsonValue, new: JsonValue) -> bool:
    # A bool is never equal to an int here: their canonical bytes differ.
    return type(old) is type(new) and type(old) not in {dict, list} and old == new


def _diff(
    old: JsonValue, new: JsonValue, path: list[str | int], operations: list[JsonValue]
) -> None:
    if old is new or _same_scalar(old, new):
        return
    if isinstance(old, dict) and isinstance(new, dict) and old.keys() == new.keys():
        for key, value in new.items():
            path.append(key)
            _diff(old[key], value, path, operations)
            path.pop()
        return
    if isinstance(old, list) and isinstance(new, list):
        shared = min(len(old), len(new))
        for index in range(shared):
            path.append(index)
            _diff(old[index], new[index], path, operations)
            path.pop()
        operations.extend([_SET, [*path, index], new[index]] for index in range(shared, len(new)))
        if len(new) < len(old):
            operations.append([_TRIM, list(path), len(new)])
        return
    if not path:
        raise ValueError("a transition object cannot be replaced as a whole by a delta")
    operations.append([_SET, list(path), new])


def _refused() -> AuditIntegrityError:
    return AuditIntegrityError("PAPER_DELTA_OPERATION_REFUSED")


def _index(node: list[JsonValue], step: object, *, append: bool) -> int:
    if type(step) is not int or not 0 <= step <= len(node) - (0 if append else 1):
        raise _refused()
    return step


def _child(node: JsonValue, step: object) -> JsonValue:
    if isinstance(node, dict):
        if type(step) is not str or step not in node:
            raise _refused()
        return node[step]
    if isinstance(node, list):
        return node[_index(node, step, append=False)]
    raise _refused()


def _owned(
    parent: JsonObject | list[JsonValue], step: str | int, fresh: set[int]
) -> JsonObject | list[JsonValue]:
    """The child container at ``step``, copied once per application before any change."""
    child = _child(parent, step)
    if not isinstance(child, dict | list):
        raise _refused()
    if id(child) not in fresh:
        child = dict(child) if isinstance(child, dict) else list(child)
        fresh.add(id(child))
        # _child already proved the step's type for this parent kind.
        if isinstance(parent, dict):
            parent[str(step)] = child
        else:
            parent[int(step)] = child
    return child


def _path(value: JsonValue) -> list[str | int]:
    if not isinstance(value, list):
        raise _refused()
    steps: list[str | int] = []
    for step in value:
        if type(step) is not str and type(step) is not int:
            raise _refused()
        steps.append(step)
    return steps


def _set(root: JsonObject, path: list[str | int], value: JsonValue, fresh: set[int]) -> None:
    if not path:
        raise _refused()
    node: JsonObject | list[JsonValue] = root
    for step in path[:-1]:
        node = _owned(node, step, fresh)
    last = path[-1]
    if isinstance(node, dict):
        if type(last) is not str or last not in node:
            raise _refused()
        node[last] = value
    elif _index(node, last, append=True) == len(node):
        node.append(value)
    else:
        node[_index(node, last, append=False)] = value


def _trim(root: JsonObject, path: list[str | int], value: JsonValue, fresh: set[int]) -> None:
    target: JsonObject | list[JsonValue] = root
    for step in path:
        target = _owned(target, step, fresh)
    if not isinstance(target, list) or type(value) is not int or not 0 <= value < len(target):
        raise _refused()
    del target[value:]


def apply(base: JsonObject, operations: JsonValue) -> JsonObject:
    """``base`` with ``operations`` applied; ``base`` itself is never changed."""
    if not isinstance(operations, list) or not operations:
        raise _refused()
    root: JsonObject = dict(base)
    fresh: set[int] = {id(root)}
    for operation in operations:
        if not isinstance(operation, list) or len(operation) != _SET_SIZE:
            raise _refused()
        kind, raw_path, value = operation
        if kind == _SET:
            _set(root, _path(raw_path), value, fresh)
        elif kind == _TRIM:
            _trim(root, _path(raw_path), value, fresh)
        else:
            raise _refused()
    return root
