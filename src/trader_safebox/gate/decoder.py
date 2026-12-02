"""The market view's bounded incremental decoder (task SI5; PC2-12, E34).

Owner document: .cache/si-design/PLAN.md 4.4 "Latency targets on the router": json.loads is one C
    call that holds the GIL for the whole document, so a reload of exchangeInfo, leverageBracket,
    the Bybit risk limits, the OKX position tiers or the Kraken instruments would stall every
    write thread for 40-110 ms on the router. Therefore sbox decodes every large document
    incrementally: json.JSONDecoder().raw_decode one element at a time over the symbols,
    instruments, data and tier arrays, yielding (time.sleep(0)) every 0.3 ms; gc.collect before
    a reload and gc.disable/gc.freeze during it; only the fields the guard needs are kept; and
    sys.setswitchinterval(0.001) in sbox (sbx.py).

``decode_array`` walks the object keys of ``path`` with raw_decode (each value outside the path
is decoded on its own and dropped), then decodes the array one element at a time and keeps only
``keep`` of each element. Numbers stay exact (Decimal); a duplicate key, NaN or Infinity, a
document over ``max_bytes`` or an array over ``max_elements`` is refused whole.
"""

import gc
import json
import sys
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from decimal import Decimal
from typing import Final, cast

from trader_safebox.vault.clock import SystemClock

YIELD_EVERY_NS: Final = 300_000
"""Yield the GIL (time.sleep(0)) after at most 0.3 ms of decoding."""
YIELD_WAIT_S: Final = 0.0001
"""How long one yield keeps the GIL released: long enough for a write thread that waits for the
GIL to wake and take it (0.1 ms)."""
MAX_DOCUMENT_BYTES: Final = 16 * 1024 * 1024
MAX_ELEMENTS: Final = 20_000
_WHITESPACE: Final = " \t\n\r"


_CLOCK: Final = SystemClock()
_NEVER_SET: Final = threading.Event()


def yield_gil() -> None:
    """Hand the GIL to a waiting write thread once (the plan's time.sleep(0); host sleeps are
    banned, CLK-3, so this waits on an event that is never set, with a deadline).

    A release that does not block (os.sched_yield, as this was) hands nothing over: the decoding
    thread takes the GIL back before the woken writer runs, and CPython counts every take-back as
    a switch, so the writer's switch-interval timeout never forces one. Measured in SI5 Perf
    (Linux amd64): a write waited out a whole exchangeInfo reload, 23-36 ms. Waiting
    ``YIELD_WAIT_S`` with the GIL released lets a waiting writer take it at every yield."""
    if sys.platform == "linux":
        _NEVER_SET.wait(YIELD_WAIT_S)


class DecodeError(ValueError):
    """The document is refused whole (fixed text; nothing of it is echoed)."""


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found: dict[str, object] = {}
    for name, value in pairs:
        if name in found:
            raise DecodeError("duplicate key")
        found[name] = value
    return found


def _no_constant(_text: str) -> object:
    raise DecodeError("NaN or Infinity")


_DECODER: Final = json.JSONDecoder(
    object_pairs_hook=_unique, parse_float=Decimal, parse_constant=_no_constant
)


def decode_object(document: bytes) -> dict[str, object]:
    """One UTF-8 JSON object, with unique keys, finite numbers and exact decimals."""
    try:
        value: object = _DECODER.decode(document.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise DecodeError("invalid JSON object") from error
    if not isinstance(value, dict):
        raise DecodeError("expected a JSON object")
    return value


@contextmanager
def quiet_gc(*, reload: bool) -> Iterator[None]:
    """No collection runs while a document is decoded (gc.disable). A table RELOAD (exchangeInfo,
    brackets, risk limits, tiers, instruments) also runs gc.collect and gc.freeze before it, and
    gc.freeze again at its end while collection is still disabled (PC2-12); the 1 Hz arrays
    (markPrice) are not reloads and never collect.

    What a reload freezes stays frozen: the collector never scans it again, so no later
    collection holds the GIL over the long-lived tables (``settle_heap`` does the same once after
    sbox's composition). The freeze at the end covers the new table itself: without it the first
    young collection after gc.enable scans the whole table with the GIL held (measured in SI5
    Perf: 2-6 ms, and one write of 5-8 ms). The cost: a reference cycle among objects alive at a
    reload is not reclaimed by the cyclic collector; reference counting still frees everything
    else."""
    was_enabled = gc.isenabled()
    if reload:
        gc.collect()
        gc.freeze()
    gc.disable()
    try:
        yield
        if reload:
            gc.freeze()
    finally:
        if was_enabled:
            gc.enable()


def settle_heap() -> None:
    """Once, after sbox's composition: collect, then freeze the long-lived heap (PC2-12)."""
    gc.collect()
    gc.freeze()


class _Cursor:
    def __init__(self, text: str, pause: Callable[[], None], clock: Callable[[], int]) -> None:
        self.text = text
        self.at = 0
        self._pause = pause
        self._clock = clock
        self._since = clock()
        self.yields = 0

    def skip(self) -> None:
        text, at = self.text, self.at
        while at < len(text) and text[at] in _WHITESPACE:
            at += 1
        self.at = at

    def expect(self, char: str) -> None:
        self.skip()
        if self.text[self.at : self.at + 1] != char:
            raise DecodeError("unexpected document shape")
        self.at += 1

    def peek(self) -> str:
        self.skip()
        return self.text[self.at : self.at + 1]

    def value(self) -> object:
        self.skip()
        try:
            found, end = _DECODER.raw_decode(self.text, self.at)
        except json.JSONDecodeError:
            raise DecodeError("not JSON") from None
        self.at = end
        self.breathe()
        return found

    def breathe(self) -> None:
        now = self._clock()
        if now - self._since >= YIELD_EVERY_NS:
            self._pause()
            self.yields += 1
            self._since = self._clock()


def _enter(cursor: _Cursor, key: str) -> None:
    """Move the cursor to the value of ``key`` in the object that starts here."""
    cursor.expect("{")
    while True:
        if cursor.peek() == "}":
            raise DecodeError("path not found")
        name = cursor.value()
        if type(name) is not str:
            raise DecodeError("unexpected document shape")
        cursor.expect(":")
        if name == key:
            return
        cursor.value()  # a value off the path: decoded on its own and dropped
        if cursor.peek() == ",":
            cursor.at += 1


def decode_array(  # noqa: PLR0913 - every bound explicit
    data: bytes,
    path: Sequence[str],
    keep: frozenset[str],
    *,
    max_elements: int = MAX_ELEMENTS,
    max_bytes: int = MAX_DOCUMENT_BYTES,
    pause: Callable[[], None] | None = None,
    clock: Callable[[], int] | None = None,
    reload: bool = False,
) -> list[dict[str, object]]:
    """The elements of the array at ``path`` (object keys; () for a top-level array), each
    reduced to the ``keep`` fields, decoded one element at a time with a yield every 0.3 ms."""
    if type(data) is not bytes or len(data) > max_bytes:
        raise DecodeError("document over the cap")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise DecodeError("not UTF-8") from None
    cursor = _Cursor(text, pause or yield_gil, clock or _CLOCK.monotonic_ns)
    with quiet_gc(reload=reload):
        for key in path:
            _enter(cursor, key)
        cursor.expect("[")
        kept: list[dict[str, object]] = []
        if cursor.peek() == "]":
            return kept
        while True:
            element = cursor.value()
            if not isinstance(element, dict):
                raise DecodeError("an element is not an object")
            row = cast("dict[str, object]", element)
            kept.append({name: row[name] for name in keep if name in row})
            if len(kept) > max_elements:
                raise DecodeError("too many elements")
            following = cursor.peek()
            if following == "]":
                return kept
            if following != ",":
                raise DecodeError("unexpected document shape")
            cursor.at += 1
