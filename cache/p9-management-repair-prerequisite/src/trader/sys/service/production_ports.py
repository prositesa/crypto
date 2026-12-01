"""Phase 5 E8/E11: actual durable context for the keyless Binance face.

Only the allowed service composition imports both Store and the private face.
This reader supplies committed data, never a DispatchToken, an entry admission,
a send, or a verified exchange result. The Domain-only dispatcher remains separate.
"""

from __future__ import annotations

import asyncio
import hashlib
from typing import TYPE_CHECKING, Final

from trader.adapters.base.face_context import DispatchContext
from trader.execution.dispatch import AcceptanceBounds, send_window
from trader.execution.ejournal import JournalChain
from trader.store.journal_db import DbJournal, key_text
from trader.store.repos.base import load_row
from trader.store.repos.models import DispatchRow
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_journal import DispatchRecord, JournalConflictError
from trader_domain.guard_wire import WriteRequest, decode, encode
from trader_domain.risk_records import canonical_json

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader_domain.exec_ids import DispatchKey


# The existing DispatchRow starts at revision 1; tx2 increments it.
MIN_SENT_REVISION: Final = 2


class DispatchContextError(ValueError):
    """Durable dispatch data failed its local identity or caller-budget check."""


def _bound_record(row: DispatchRow) -> DispatchRecord:
    record = DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
    expected = {
        "dk": key_text(record.key),
        "client_id": record.client_id,
        "intent_id": record.key.intent_id,
        "purpose": record.key.purpose.value,
        "attempt": record.key.attempt,
        "slice": record.key.slice,
        "book": record.scope.book,
        "venue_id": record.scope.venue_id,
        "venue": record.scope.segment,
        "symbol": record.instrument.symbol,
        "family": record.family,
        "kind": None if record.kind is None else record.kind.value,
        "side": None if record.side is None else record.side.value,
        "qty": record.quantity,
        "reduce_only": record.reduce_only,
        "origin": record.origin.value,
        "trade_id": record.trade_id,
        "safety_exit": record.safety_exit,
        "canonical_request": record.canonical_request.decode("ascii"),
        "request_hash": record.request_hash,
        "sign_ts_ms": record.sign_ts_ms,
        "sign_ts": record.sign_ts_ms,
        "recv_window_ms": record.recv_window_ms,
        "horizon_local_ns": record.horizon_local_ns,
        "journal_source": record.journal_source,
        "gate_request_sha256": record.gate_request_sha256,
        "tx2_boot_id": record.tx2_boot_id,
    }
    if any(getattr(row, name) != value for name, value in expected.items()) or (
        row.record_json != canonical_json(record.body())
    ):
        raise DispatchContextError("DISPATCH_CONTEXT_BINDING_CHANGED")
    return record


class StoreDispatchContexts:
    """Read the real single writer's audited SENT facts for the current boot only.

    boot_id is the native owner's explicit boot identity, not an authority claim.
    Reading an old SENT row never authorizes recovery to repeat its exchange call.
    With the JournalChain that owns the same DbJournal, a safety exit that THIS chain
    claimed through the EmergencyJournal or the volatile sink is served from that
    record without core.db (M§54/INV-20, RC-FT23); every other key still needs its
    committed core.db SENT row.
    """

    def __init__(
        self,
        journal: DbJournal,
        *,
        boot_id: str,
        bounds: AcceptanceBounds,
        chain: JournalChain | None = None,
    ) -> None:
        if (
            type(bounds) is not AcceptanceBounds
            or type(journal) is not DbJournal
            or type(journal.owner) is not WriterThread
            or journal.clock is not journal.owner.clock
            or type(journal.timeout_ms) is not int
            or journal.timeout_ms <= 0
            or type(boot_id) is not str
            or not boot_id
            or (
                chain is not None
                and (type(chain) is not JournalChain or chain.database is not journal)
            )
        ):
            raise DispatchContextError("DISPATCH_CONTEXT_OWNER_REFUSED")
        self._owner = journal.owner
        self._clock = journal.clock
        self._timeout_ms = journal.timeout_ms
        self._boot_id = boot_id
        self._bounds = bounds
        self._chain = chain

    def _reading(self) -> int:
        value = self._clock.monotonic_ns()
        if type(value) is not int or value < 0:
            raise DispatchContextError("DISPATCH_CONTEXT_CLOCK_REFUSED")
        return value

    def _bound(self, record: DispatchRecord, before: int) -> tuple[DispatchContext, int]:
        # The stored horizon is never a signing deadline. The gate may sign up to its write
        # timeout after the frame reaches it (AMENDMENT 5), so the context ends at the SAME
        # send cutoff the dispatcher uses (send_window: horizon - recvWindow - clock
        # uncertainty - acceptance margin - gate timeout), and it carries that cutoff as the
        # face's frame-write deadline: a frame written while the context is served is signed
        # by the last signing time the stored horizon covers (P5 6, T3; PR20 review).
        cutoff, _ = send_window(record, self._bounds)
        if record.tx2_boot_id != self._boot_id or cutoff <= before:
            raise DispatchContextError("DISPATCH_CONTEXT_STALE_TX2")
        wire = decode(WriteRequest, record.canonical_request)
        if (
            (record.client_id is not None and wire.client_id != record.client_id)
            or wire.intent_id != record.key.intent_id
            or encode(wire) != record.canonical_request
            or hashlib.sha256(encode(wire)).hexdigest() != record.gate_request_sha256
        ):
            raise DispatchContextError("DISPATCH_CONTEXT_REQUEST_CHANGED")
        return (
            DispatchContext(
                key=record.key,
                scope=record.scope,
                instrument=record.instrument,
                request_id=wire.request_id,
                client_id=wire.client_id,
                envelope=wire.envelope,
                gate_request_sha256=record.gate_request_sha256,
                send_by_ns=cutoff,
                stored_request=wire,
            ),
            cutoff,
        )

    def _journaled(self, key: DispatchKey) -> DispatchRecord | None:
        """The safety record the chain claimed outside core.db, read without any Store I/O."""
        if self._chain is None:
            return None
        try:
            return self._chain.fallback_handed(key)
        except JournalConflictError:
            raise DispatchContextError("DISPATCH_CONTEXT_BINDING_CHANGED") from None

    async def context(self, key: DispatchKey, *, deadline_ns: int) -> DispatchContext | None:
        text = key_text(key)
        started = self._reading()
        if type(deadline_ns) is not int or deadline_ns <= started:
            raise DispatchContextError("DISPATCH_CONTEXT_DEADLINE_REFUSED")
        wait_ns = min(deadline_ns - started, self._timeout_ms * 1_000_000)
        routed = self._journaled(key)

        def read(writer: WriterConnection) -> tuple[DispatchContext, int] | None:
            before = self._reading()
            if before < started or before >= deadline_ns:
                raise DispatchContextError("DISPATCH_CONTEXT_DEADLINE_REFUSED")
            row = load_row(writer, DispatchRow, (text,), self._clock)
            if row is None or row.state != "SENT":
                return None
            if row.sent_utc_ns is None or row.revision < MIN_SENT_REVISION:
                raise DispatchContextError("DISPATCH_CONTEXT_TX2_MISSING")
            return self._bound(_bound_record(row), before)

        if routed is not None:
            before = self._reading()
            if before < started or before >= deadline_ns:
                raise DispatchContextError("DISPATCH_CONTEXT_DEADLINE_REFUSED")
            result: tuple[DispatchContext, int] | None = self._bound(routed, before)
        else:
            try:
                result = await asyncio.wait_for(
                    self._owner.run(read), timeout=wait_ns / 1_000_000_000
                )
            except TimeoutError:
                raise DispatchContextError("DISPATCH_CONTEXT_DEADLINE_REFUSED") from None
        finished = self._reading()
        if finished < started or finished >= deadline_ns:
            raise DispatchContextError("DISPATCH_CONTEXT_DEADLINE_REFUSED")
        if result is None:
            return None
        context, cutoff_ns = result
        if finished >= cutoff_ns:
            raise DispatchContextError("DISPATCH_CONTEXT_STALE_TX2")
        return context
