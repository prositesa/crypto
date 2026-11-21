"""Private replay reuse during one synchronous financial snapshot decode or publish job.

Only primitive bytes/anchors identify a fully checked original. The private pair
never leaves: every scoped return is a fresh deep copy, including the first.

A snapshot scope keeps ONE entry. A publish-job scope (REPLAY-ONCE-PER-PUBLISH-20261120)
keeps every exact key verified inside ONE Writer publish job, so each durable
receipt/context is replayed once per job; its dict is created by the job and
discarded when the job ends, never shared across jobs, publishes or processes.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token
from copy import deepcopy
from dataclasses import dataclass, field
from threading import get_ident
from typing import TYPE_CHECKING

from trader_domain.financial_job_scope import financial_job_scope
from trader_domain.risk_replay import _decode_replayed_context as _full_decode

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from trader_domain.risk_replay import DecisionContextV2, DecisionContextV3, ReplayedDecision

    type _Pair = tuple[DecisionContextV2 | DecisionContextV3, ReplayedDecision]
    type _Key = tuple[bytes, str, str, bytes]


@dataclass(slots=True)
class _Frame:
    thread: int
    active: bool = True
    entry: tuple[_Key, _Pair] | None = None
    token: Token[_Frame | None] | None = None


_CURRENT: ContextVar[_Frame | None] = ContextVar("financial_snapshot_replay", default=None)


@dataclass(slots=True)
class _JobFrame:
    thread: int
    active: bool = True
    entries: dict[_Key, _Pair] = field(default_factory=dict)
    token: Token[_JobFrame | None] | None = None


_JOB: ContextVar[_JobFrame | None] = ContextVar("publish_job_replay", default=None)


@contextmanager
def _publish_job_replay_scope() -> Iterator[None]:
    """One Writer publish job: each exact receipt replay is verified once, then reused."""
    frame = _JobFrame(get_ident())
    frame.token = _JOB.set(frame)
    try:
        # VALIDATE-SOURCE-ONCE-PER-JOB-20261120: the same job validates each distinct
        # financial cut/policy byte string and encodes each immutable cut once.
        with financial_job_scope():
            yield
    finally:
        frame.active = False
        frame.entries.clear()
        if frame.token is not None:
            _JOB.reset(frame.token)


def _job_owned(frame: _JobFrame) -> bool:
    if not frame.active or frame.thread != get_ident() or frame.token is None:
        return False
    try:
        _JOB.reset(frame.token)
    except (ValueError, RuntimeError):
        return False
    frame.token = _JOB.set(frame)
    return True


def _detached(pair: _Pair) -> _Pair | None:
    """A fresh deep copy of a verified pair, or None when no independent copy exists."""
    try:
        detached = deepcopy(pair)
    except Exception:  # noqa: BLE001 - never expose pristine state after any failed copy
        return None
    if detached is pair or detached[0] is pair[0] or detached[1] is pair[1]:
        return None
    return detached


@contextmanager
def _snapshot_replay_scope() -> Iterator[None]:
    frame = _Frame(get_ident())
    frame.token = _CURRENT.set(frame)
    try:
        yield
    finally:
        frame.active = False
        frame.entry = None
        if frame.token is not None:
            _CURRENT.reset(frame.token)


def _owned(frame: _Frame) -> bool:
    if not frame.active or frame.thread != get_ident() or frame.token is None:
        return False
    try:
        # Tokens are confined to their exact native Context, including on this thread.
        # Merely copying the ContextVar value cannot acquire its owner's token.
        _CURRENT.reset(frame.token)
    except (ValueError, RuntimeError):
        return False
    frame.token = _CURRENT.set(frame)
    return True


def _decode_replayed_context(
    data: bytes,
    *,
    expected_context_hash: str,
    expected_release_sha256: str,
    expected_record_bytes: bytes,
) -> _Pair:
    frame = _CURRENT.get()

    def original() -> _Pair:
        from trader import _diagt as _dg  # noqa: PLC0415 DIAG

        _ds = _dg.now()  # DIAG
        try:  # DIAG
            return _full_decode(
                data,
                expected_context_hash=expected_context_hash,
                expected_release_sha256=expected_release_sha256,
                expected_record_bytes=expected_record_bytes,
            )
        finally:  # DIAG
            _dg.acc("replay_full", _ds)  # DIAG

    job = _JOB.get()
    if job is not None and _job_owned(job):
        from trader import _diagt as _dg  # noqa: PLC0415 DIAG

        _ds = _dg.now()  # DIAG
        try:  # DIAG
            return _job_decode(
                job,
                data,
                original,
                (expected_context_hash, expected_release_sha256, expected_record_bytes),
            )
        finally:  # DIAG
            _dg.acc("replay_job_call", _ds)  # DIAG
    if frame is None or not _owned(frame):
        return original()
    if (
        type(data) is not bytes
        or type(expected_context_hash) is not str
        or type(expected_release_sha256) is not str
        or type(expected_record_bytes) is not bytes
    ):
        frame.entry = None
        return original()
    key = (data, expected_context_hash, expected_release_sha256, expected_record_bytes)
    entry = frame.entry
    if entry is None or entry[0] != key:
        frame.entry = None  # A failed new original must never leave an earlier proof reusable.
        pair = original()
        frame.entry = (key, pair)
    else:
        pair = entry[1]
    try:
        detached = deepcopy(pair)
    except Exception:  # noqa: BLE001 - never expose pristine state after any failed copy
        frame.entry = None
        return original()  # Original full validation, returning a fresh uncached graph.
    if detached is pair or detached[0] is pair[0] or detached[1] is pair[1]:
        frame.entry = None
        return original()
    return detached


def _job_decode(
    job: _JobFrame,
    data: bytes,
    original: Callable[[], _Pair],
    anchors: tuple[str, str, bytes],
) -> _Pair:
    expected_context_hash, expected_release_sha256, expected_record_bytes = anchors
    if (
        type(data) is not bytes
        or type(expected_context_hash) is not str
        or type(expected_release_sha256) is not str
        or type(expected_record_bytes) is not bytes
    ):
        return original()
    key = (data, expected_context_hash, expected_release_sha256, expected_record_bytes)
    pair = job.entries.get(key)
    if pair is None:
        pair = original()  # A failed original raises and stores nothing.
        job.entries[key] = pair
    detached = _detached(pair)
    if detached is None:
        job.entries.pop(key, None)
        return original()  # Original full validation, returning a fresh uncached graph.
    return detached
