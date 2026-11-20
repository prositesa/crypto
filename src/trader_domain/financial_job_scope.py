"""Reuse of validated immutable financial objects inside ONE job.

VALIDATE-SOURCE-ONCE-PER-JOB-20261120: within one job each distinct durable byte string
(a financial cut, a financial policy) is validated once, and each immutable financial
object is canonically encoded once; later uses in the same job get that same validated
object or encoding. The entries are created by the job and discarded when it ends. They
are never shared across jobs, publishes, threads or processes, and a different byte
string or object is validated again. Outside a job every call is the full original.

A job is one Writer publish job, or (VALIDATE-AT-BOUNDARY-20261121) one synchronous risk
judge on the loop: no await runs inside it, so no other task can use its entries.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from threading import get_ident
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


@dataclass(slots=True)
class _Frame:
    thread: int
    active: bool = True
    entries: dict[tuple[str, object], tuple[object, object]] = field(default_factory=dict)
    token: Token[_Frame | None] | None = None


_JOB: ContextVar[_Frame | None] = ContextVar("financial_job_scope", default=None)


@contextmanager
def financial_job_scope() -> Iterator[None]:
    """One job: each distinct durable financial input is validated once."""
    frame = _Frame(get_ident())
    frame.token = _JOB.set(frame)
    try:
        yield
    finally:
        frame.active = False
        frame.entries.clear()
        if frame.token is not None:
            _JOB.reset(frame.token)


def _owned(frame: _Frame) -> bool:
    if not frame.active or frame.thread != get_ident() or frame.token is None:
        return False
    try:
        # A copied Context cannot reset its owner's token, so it never borrows these entries.
        _JOB.reset(frame.token)
    except (ValueError, RuntimeError):
        return False
    frame.token = _JOB.set(frame)
    return True


def _active() -> _Frame | None:
    frame = _JOB.get()
    return frame if frame is not None and _owned(frame) else None


def once_by_bytes[T](kind: str, data: bytes | str, build: Callable[[], T]) -> T:
    """``build()`` once per exact byte/text value in this job; a failed build stores nothing."""
    frame = _active()
    if frame is None or type(data) not in (bytes, str):
        return build()
    key = (kind, data)
    found = frame.entries.get(key)
    if found is not None:
        return cast("T", found[1])
    value = build()
    frame.entries[key] = (data, value)
    return value


def once_by_identity[T](kind: str, value: object, build: Callable[[], T]) -> T:
    """``build()`` once per exact immutable object in this job (the entry keeps it alive)."""
    frame = _active()
    if frame is None:
        return build()
    key = (kind, id(value))
    found = frame.entries.get(key)
    if found is not None and found[0] is value:
        return cast("T", found[1])
    result = build()
    frame.entries[key] = (value, result)
    return result


def once_by_bytes_detached[T](
    kind: str, data: bytes | str, build: Callable[[], T], detach: Callable[[T], T]
) -> T:
    """``once_by_bytes`` for a validated value that still holds mutable parts.

    DECODE-ONCE-PER-JOB-20261122: the job validates the byte value once and keeps that
    pristine object; EVERY return, the first included, is ``detach(pristine)``, an
    independent copy, so no caller can change what a later caller receives. A copy that
    fails or is not independent is never returned: the full original ``build()`` runs
    instead. Outside a job ``build()`` is returned as it is, with no extra copy.
    """
    frame = _active()
    if frame is None or type(data) not in (bytes, str):
        return build()
    key = (kind, data)
    found = frame.entries.get(key)
    if found is None:
        pristine = build()  # A failed build raises and stores nothing.
        frame.entries[key] = (data, pristine)
    else:
        pristine = cast("T", found[1])
    try:
        detached = detach(pristine)
    except Exception:  # noqa: BLE001 - never expose the pristine object after a failed copy
        frame.entries.pop(key, None)
        return build()
    if detached is pristine:
        frame.entries.pop(key, None)
        return build()
    return detached
