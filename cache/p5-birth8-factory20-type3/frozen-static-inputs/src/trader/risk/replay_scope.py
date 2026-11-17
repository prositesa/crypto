"""Private ONE-entry replay reuse during one synchronous financial snapshot decode.

Only primitive bytes/anchors identify a fully checked original. The private pair
never leaves: every scoped return is a fresh deep copy, including the first.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token
from copy import deepcopy
from dataclasses import dataclass
from threading import get_ident
from typing import TYPE_CHECKING

from trader_domain.risk_replay import _decode_replayed_context as _full_decode

if TYPE_CHECKING:
    from collections.abc import Iterator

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
        return _full_decode(
            data,
            expected_context_hash=expected_context_hash,
            expected_release_sha256=expected_release_sha256,
            expected_record_bytes=expected_record_bytes,
        )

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
