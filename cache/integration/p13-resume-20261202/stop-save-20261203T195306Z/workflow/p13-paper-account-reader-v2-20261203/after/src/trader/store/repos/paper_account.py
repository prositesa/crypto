# ruff: noqa: SLF001 -- Same Store original replay and physical-resource custody.
"""One bounded original PAPER account read and selected public-frame adapter.

No financial equation or source verifier lives here. The same opened repository
performs its original sync/rebuild. The caller's byte resource admits each real
raw fetch through the shared hooks, including repeated historical references.
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass, fields, is_dataclass, replace
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.raw_read_admission import raw_read_admission
from trader_domain.canonical_json import canonical_bytes
from trader_domain.paper_account_port import (
    PaperAccountCursorChangedError as PaperAccountCursorChangedError,
    PaperAccountReadLimitError as PaperAccountReadLimitError,
    PaperAccountUnavailableError as PaperAccountUnavailableError,
    PaperAccountUnknownScopeError as PaperAccountUnknownScopeError,
)
from trader_domain.paper_account_read import (
    PaperAccountFrame,
    PaperAccountReadCut,
    PaperAccountSourceRef,
    PaperAmountView,
    PaperBalanceView,
    PaperFillView,
    PaperGapView,
    PaperOrderView,
    PaperPositionView,
    PaperResultView,
    decode_paper_account_cut,
    paper_account_cut_sha256,
)
from trader_domain.paper_cash import PaperCashScalarUnavailableError, cash_scalar
from trader_domain.paper_money import paper_decimal_text
from trader_domain.paper_results import PAPER_UNREPLAYED_GAP_KIND, result_batch
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import Sha256Hex
from trader_domain.venue_models import VenueScope

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from decimal import Decimal

    from trader.store.audit_db import AuditHead

    from trader.store.connection import SqlValue, WriterConnection
    from trader.store.repos.paper import PaperRepository, _Chain
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock
    from trader_domain.paper_cash import PaperCashAmount
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.paper_results import PaperResultBatch
    from trader_domain.venue_models import VenueAlgo, VenueOrder
    from trader_domain.venue_profile import VenueProfile
    from trader_domain.venues import InstrumentKey

_REQUEST_HASH: TypeAdapter[str] = TypeAdapter(Sha256Hex)


@dataclass(frozen=True, slots=True)
class PaperAccountPage:
    """Core-only original objects plus the ONE selected public transport frame."""

    financial: PaperFinancialCut | None
    batches: tuple[PaperResultBatch, ...]
    audit_head: AuditHead
    frame: PaperAccountFrame
    frame_bytes: bytes

def _amount(value: Decimal | PaperCashAmount | None) -> PaperAmountView:
    if value is None:
        return PaperAmountView(None, "UNKNOWN")
    try:
        scalar = cash_scalar(value)
    except PaperCashScalarUnavailableError:
        return PaperAmountView(None, "SCALAR_UNAVAILABLE")
    return PaperAmountView(paper_decimal_text(scalar), "KNOWN")

def _normal_order(
    native: VenueOrder, profile: VenueProfile | None, source: PaperAccountSourceRef
) -> PaperOrderView:
    return PaperOrderView(
        native.key.text, "ORDER", native.order_id, native.client_id, native.side.value,
        None if profile is None else profile.qty_unit.value,
        None if profile is None else profile.margin_asset,
        native.order_type.value, native.status.value, _amount(native.quantity),
        _amount(native.executed_quantity), _amount(native.price), _amount(None),
        native.update_time_ms, source,
    )

def _conditional_order(
    native: VenueAlgo, profile: VenueProfile | None, source: PaperAccountSourceRef
) -> PaperOrderView:
    return PaperOrderView(
        native.key.text, "ALGO", native.algo_id, native.client_id, native.side.value,
        None if profile is None else profile.qty_unit.value,
        None if profile is None else profile.margin_asset,
        native.algo_type.value, native.status.value, _amount(native.quantity),
        _amount(None), _amount(native.limit_price), _amount(native.trigger_price),
        native.update_time_ms, source,
    )

@dataclass(slots=True)
class _SourceBudget:
    limit: int
    used: int = 0

    def check(self, byte_count: int) -> None:
        if self.used + byte_count > self.limit:
            raise PaperAccountReadLimitError("PAPER_ACCOUNT_SOURCE_BYTES_EXCEEDED")

    def charge(self, byte_count: int) -> None:
        self.used += byte_count


@dataclass(frozen=True, slots=True)
class _ReadGuard:
    repository: PaperRepository
    owner: WriterThread
    clock: Clock
    current_check: Callable[[], None]
    deadline_ns: int

    def check(self) -> None:
        if (
            self.repository.owner is not self.owner
            or self.owner.clock is not self.clock
            or self.owner.closed
        ):
            raise PaperAccountUnavailableError("PAPER_ACCOUNT_ORIGINAL_OWNER_UNAVAILABLE")
        self.current_check()
        if self.clock.monotonic_ns() >= self.deadline_ns:
            raise TimeoutError("PAPER_ACCOUNT_ORIGINAL_READ_DEADLINE_EXPIRED")


def _scope_key(scope: VenueScope) -> str:
    from trader.store.repos.paper import _scope  # noqa: PLC0415 -- Original grammar after import cycle.

    return _scope(scope)


def _roster(repository: PaperRepository, check: Callable[[], None]) -> tuple[VenueScope, ...]:
    """Only original policy scopes or verified legacy chains; no UI default."""
    if repository.financial is not None:
        return repository._financial_scopes
    scopes: list[VenueScope] = []
    for chain in repository._chains.values():
        check()
        scopes.append(chain.scope)
    return tuple(sorted(scopes, key=_scope_key))


def _reference(
    writer: WriterConnection,
    event_id: str,
    *,
    saved: PaperSaved | None = None,
    transition_sha256: str | None = None,
) -> PaperAccountSourceRef:
    writer.check_read_budget()
    rows = writer.query(
        "SELECT o.seq,o.event_id,o.kind,o.audit_seq,a.row_hash,o.payload_hash "
        "FROM event_outbox o JOIN audit_log a ON a.seq=o.audit_seq WHERE o.event_id=?",
        (event_id,),
    )
    if len(rows) != 1:
        raise AuditIntegrityError("PAPER_ACCOUNT_ORIGINAL_SOURCE_MISSING")
    sequence, identity, kind, audit_sequence, audit_hash, payload_hash = rows[0]
    if (
        type(sequence) is not int or type(audit_sequence) is not int
        or type(identity) is not str or type(kind) is not str
        or type(audit_hash) is not str or type(payload_hash) is not str
    ):
        raise AuditIntegrityError("PAPER_ACCOUNT_ORIGINAL_SOURCE_CHANGED")
    if saved is not None and (sequence, audit_sequence, identity) != (
        saved.sequence, saved.audit_sequence, saved.event_id,
    ):
        raise AuditIntegrityError("PAPER_ACCOUNT_SAVED_SOURCE_CHANGED")
    return PaperAccountSourceRef(
        sequence, identity, kind, audit_sequence, audit_hash, payload_hash,
        None if saved is None else saved.revision, transition_sha256,
    )


def _captured_cut(
    repository: PaperRepository, writer: WriterConnection, scope: VenueScope, chain: _Chain | None,
) -> tuple[PaperAccountReadCut, AuditHead]:
    from trader.store.repos.paper import _KIND  # noqa: PLC0415 -- Original journal kind.
    from trader.store.repos.paper_financial import FINANCIAL_EVENT_KIND  # noqa: PLC0415

    head = AuditLog(writer, repository.owner.clock).head()
    rows = writer.query(
        "SELECT COALESCE(MAX(seq),0) FROM event_outbox WHERE kind IN (?,?,?)",
        (_KIND, FINANCIAL_EVENT_KIND, PAPER_UNREPLAYED_GAP_KIND),
    )
    if len(rows) != 1 or type(rows[0][0]) is not int:
        raise AuditIntegrityError("PAPER_ACCOUNT_SOURCE_CUT_CHANGED")
    source_sequence = rows[0][0]
    financial = repository._financial_cut
    financial_source = None
    if financial is not None:
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq DESC LIMIT 1",
            (FINANCIAL_EVENT_KIND,),
        )
        if len(rows) != 1 or type(rows[0][0]) is not str:
            raise AuditIntegrityError("PAPER_ACCOUNT_FINANCIAL_SOURCE_MISSING")
        financial_source = _reference(writer, rows[0][0])
    scope_head = None if chain is None else _reference(
        writer, chain.latest.event_id, saved=chain.latest,
        transition_sha256=chain.revisions[-1].sha256,
    )
    return PaperAccountReadCut(
        scope.venue_id.value, scope.segment.value, source_sequence,
        None if financial is None else financial.revision,
        repository._financial_cut_sha256,
        None if financial is None else financial.inputs.utc_ns,
        scope_head, financial_source, repository._result_coverage_complete,
        head.database_name, head.sequence, head.row_hash,
    ), head


def _requested_cut(cut: PaperAccountReadCut | None, expected: str | None) -> tuple[str | None, str | None]:
    expected_hash = None if expected is None else _REQUEST_HASH.validate_python(expected, strict=True)
    copied = None if cut is None else decode_paper_account_cut(asdict(cut))
    return None if copied is None else paper_account_cut_sha256(copied), expected_hash


def _compare_cut(current: PaperAccountReadCut, requested: tuple[str | None, str | None]) -> None:
    body, envelope = requested
    if body is not None and envelope is not None and body != envelope:
        raise ValueError("PAPER_ACCOUNT_CUT_ENVELOPE_BODY_HASH_MISMATCH")
    digest = envelope if envelope is not None else body
    if digest is not None and digest != paper_account_cut_sha256(current):
        raise PaperAccountCursorChangedError("PAPER_ACCOUNT_CUT_CHANGED")


async def _settle_read[T](task: asyncio.Task[T]) -> T:
    cancelled: asyncio.CancelledError | None = None
    while True:
        try:
            result = await asyncio.shield(task)
        except asyncio.CancelledError as error:
            if task.cancelled():
                raise
            if cancelled is None:
                cancelled = error
        except BaseException as error:
            if cancelled is not None:
                raise BaseExceptionGroup(
                    "PAPER account read cancellation and original Store failure",
                    [cancelled, error],
                ) from None
            raise
        else:
            if cancelled is not None:
                raise cancelled
            return result


class _FrameSize:
    """Exact size-only walk; scalar spelling always comes from original canonical_bytes."""

    def __init__(self, limit: int, check: Callable[[], None]) -> None:
        self.limit, self.check = limit, check

    def _fit(self, size: int, available: int) -> int:
        self.check()
        if size > available:
            raise PaperAccountReadLimitError("PAPER_ACCOUNT_FRAME_BYTES_EXCEEDED")
        return size

    def _text(self, value: str, cap: int) -> int:
        size = self._fit(2, cap)
        for character in value:
            # Original encoder, one bounded token; never encode an oversized string.
            size = self._fit(size + len(canonical_bytes(character)) - 2, cap)
        return size

    def _integer(self, value: int, cap: int) -> int:
        remaining = cap - int(value < 0)
        if remaining < 1:
            return self._fit(1, 0)
        magnitude = abs(value)
        if magnitude.bit_length() > remaining and magnitude >= 10 ** remaining:
            raise PaperAccountReadLimitError("PAPER_ACCOUNT_FRAME_BYTES_EXCEEDED")
        return self._fit(len(canonical_bytes(value)), cap)

    def _object(self, value: object, cap: int) -> int:
        size = self._fit(2, cap)
        for index, item in enumerate(fields(value)):
            self.check()
            if index:
                size = self._fit(size + 1, cap)
            size += self.size(item.name, cap - size)
            size = self._fit(size + 1, cap)
            size += self.size(getattr(value, item.name), cap - size)
        return size

    def _array(self, value: tuple[object, ...] | list[object], cap: int) -> int:
        size = self._fit(2, cap)
        for index, item in enumerate(value):
            self.check()
            if index:
                size = self._fit(size + 1, cap)
            size += self.size(item, cap - size)
        return size

    def size(self, value: object, available: int | None = None) -> int:
        self.check()
        cap = self.limit if available is None else available
        if cap < 0:
            return self._fit(0, cap)
        if value is None or type(value) is bool:
            return self._fit(len(canonical_bytes(value)), cap)
        if isinstance(value, str):
            return self._text(value, cap)
        if type(value) is int:
            return self._integer(value, cap)
        if is_dataclass(value) and not isinstance(value, type):
            return self._object(value, cap)
        if isinstance(value, tuple | list):
            return self._array(value, cap)
        raise TypeError("selected PAPER frame requires native JSON public values")


type _PublicRow = PaperBalanceView | PaperPositionView | PaperOrderView | PaperFillView | PaperResultView


class _FrameCollector:
    """Admit each public row/gap before allocating the combined selected payload."""

    def __init__(self, empty: PaperAccountFrame, *, limit: int, check: Callable[[], None]) -> None:
        self.empty, self.sizer = empty, _FrameSize(limit, check)
        self.used = self.sizer.size(empty)
        self.balances: list[PaperBalanceView] = []
        self.positions: list[PaperPositionView] = []
        self.orders: list[PaperOrderView] = []
        self.fills: list[PaperFillView] = []
        self.results: list[PaperResultView] = []

    def _reserve(self, size: int) -> None:
        self.used = self.sizer._fit(self.used + size, self.sizer.limit)

    def _admit(self, row: _PublicRow, count: int) -> None:
        comma = int(count > 0)
        self._reserve(comma + self.sizer.size(row, self.sizer.limit - self.used - comma))

    def add_balance(self, row: PaperBalanceView) -> None:
        self._admit(row, len(self.balances))
        self.balances.append(row)

    def add_position(self, row: PaperPositionView) -> None:
        self._admit(row, len(self.positions))
        self.positions.append(row)

    def add_order(self, row: PaperOrderView) -> None:
        self._admit(row, len(self.orders))
        self.orders.append(row)

    def add_fill(self, row: PaperFillView) -> None:
        self._admit(row, len(self.fills))
        self.fills.append(row)

    def add_result(self, batch: PaperResultBatch, source: PaperAccountSourceRef) -> None:
        empty = PaperResultView(
            source, batch.from_utc_ns, batch.through_utc_ns,
            batch.quality.value, batch.coverage_complete, (),
        )
        self._admit(empty, len(self.results))
        gaps: list[PaperGapView] = []
        for gap in batch.unreplayed_gaps:
            self.sizer.check()
            projected = PaperGapView(
                gap.key.text, gap.saved_event_id, gap.saved_sequence, gap.saved_revision,
                gap.processed_utc_ns, gap.restart_utc_ns,
            )
            comma = int(bool(gaps))
            self._reserve(
                comma + self.sizer.size(projected, self.sizer.limit - self.used - comma)
            )
            gaps.append(projected)
        self.results.append(replace(empty, unreplayed_gaps=tuple(gaps)))

    def finish(self) -> tuple[PaperAccountFrame, bytes]:
        self.sizer.check()
        frame = replace(
            self.empty, balances=tuple(self.balances), positions=tuple(self.positions),
            orders=tuple(self.orders), fills=tuple(self.fills), results=tuple(self.results),
        )
        # The whole selected structure has been admitted BEFORE payload/asdict/encoding.
        if self.sizer.size(frame) != self.used:
            raise RuntimeError("PAPER_ACCOUNT_SELECTED_FRAME_SIZE_CHANGED")
        payload = frame.payload()
        encoded = canonical_bytes(payload)
        if len(encoded) != self.used:
            raise RuntimeError("PAPER_ACCOUNT_CANONICAL_FRAME_SIZE_CHANGED")
        self.sizer.check()
        return frame, encoded


def _public_balances(
    financial: PaperFinancialCut | None, scope: VenueScope, check: Callable[[], None],
) -> Iterator[PaperBalanceView]:
    if financial is not None:
        for pool in financial.pools:
            check()
            if pool.venue is scope.venue_id and pool.segment is scope.segment:
                yield PaperBalanceView(
                    pool.venue.value, pool.segment.value, pool.pool_id, pool.asset,
                    _amount(pool.wallet_terms), _amount(pool.available_cash_terms),
                    _amount(pool.margin_terms), _amount(pool.realized_pnl_terms),
                    _amount(pool.unrealized_pnl_terms), _amount(pool.commissions_terms),
                    _amount(pool.funding_terms),
                )


def _public_positions(
    latest: PaperSaved | None, cut: PaperAccountReadCut, check: Callable[[], None],
) -> Iterator[PaperPositionView]:
    if latest is not None and cut.scope_head is not None:
        for engine in latest.transition.state.engines:
            check()
            yield PaperPositionView(
                engine.profile.key.text, engine.profile.qty_unit.value,
                _amount(engine.quantity), _amount(engine.entry_price),
                _amount(None if engine.frame is None else engine.frame.mark_price),
                None if engine.frame is None else engine.frame.utc_ns,
                engine.leverage, cut.scope_head,
            )


def _public_rows(
    collector: _FrameCollector, batch: PaperResultBatch, source: PaperAccountSourceRef,
    check: Callable[[], None],
) -> None:
    profiles = {row.profile.key: row.profile for row in batch.saved.transition.state.engines}
    for facts in batch.saved.transition.orders:
        check()
        if facts.normal is not None:
            native = facts.normal
            collector.add_order(_normal_order(native, profiles.get(native.key), source))
        elif facts.conditional is not None:
            conditional = facts.conditional
            collector.add_order(_conditional_order(conditional, profiles.get(conditional.key), source))
        else:
            raise AuditIntegrityError("PAPER_ACCOUNT_ORIGINAL_ORDER_REQUIRED")
    for facts in batch.saved.transition.fills:
        check()
        fill = facts.fill
        profile = profiles.get(fill.key)
        collector.add_fill(PaperFillView(
            fill.key.text, fill.trade_id, fill.order_id, fill.client_id, fill.side.value,
            None if profile is None else profile.qty_unit.value,
            _amount(fill.quantity), _amount(fill.price), _amount(fill.commission),
            fill.commission_asset, _amount(fill.realized_pnl),
            None if profile is None else profile.margin_asset,
            fill.event_time_ms, facts.gap_replay, source,
        ))
    collector.add_result(batch, source)


def _selected_frame(
    financial: PaperFinancialCut | None, latest: PaperSaved | None,
    batches: tuple[PaperResultBatch, ...], sources: tuple[PaperAccountSourceRef, ...],
    cut: PaperAccountReadCut, scope: VenueScope, *, after_sequence: int, has_more: bool,
    source_bytes: int, max_frame_bytes: int, check: Callable[[], None],
) -> tuple[PaperAccountFrame, bytes]:
    empty = PaperAccountFrame(
        cut, financial is not None, after_sequence,
        after_sequence if not batches else batches[-1].saved.sequence, has_more,
        (), (), (), (), (), source_bytes, "ORIGINAL_RAW_READ_ADMISSIONS",
    )
    collector = _FrameCollector(empty, limit=max_frame_bytes, check=check)
    for balance in _public_balances(financial, scope, check):
        collector.add_balance(balance)
    for position in _public_positions(latest, cut, check):
        collector.add_position(position)
    for batch, source in zip(batches, sources, strict=True):
        check()
        _public_rows(collector, batch, source, check)
    return collector.finish()


def _original_job[T](
    operation: Callable[[WriterConnection], T],
) -> Callable[[WriterConnection], T]:
    from trader.store.repos.paper import _in_job_scope  # noqa: PLC0415 -- Original job cache scope.

    return _in_job_scope(operation)


async def _read_account_page(
    repository: PaperRepository, scope: VenueScope, *, after_sequence: int, limit: int,
    cut: PaperAccountReadCut | None, expected_cut_sha256: str | None,
    max_source_bytes: int, max_frame_bytes: int, deadline_ns: int,
    current_check: Callable[[], None],
) -> PaperAccountPage:
    requested = _requested_cut(cut, expected_cut_sha256)
    guard = _ReadGuard(
        repository, repository.owner, repository.owner.clock, current_check, deadline_ns,
    )
    guard.check()

    def read(writer: WriterConnection) -> PaperAccountPage:
        guard.check()
        if not guard.owner.audit_connection_is_owned(writer):
            raise PaperAccountUnavailableError("PAPER_ACCOUNT_ORIGINAL_WRITER_UNAVAILABLE")
        budget = _SourceBudget(max_source_bytes)
        with raw_read_admission(writer, budget):
            # run_read already applied the same check before its FIRST owner SQL.
            scopes = repository._financial_scopes or (scope,)
            repository._sync(writer, scopes)
            writer.check_read_budget()
            if scope not in _roster(repository, writer.check_read_budget):
                raise PaperAccountUnknownScopeError("PAPER_ACCOUNT_SCOPE_NOT_FOUND")
            chain = repository._chains.get(_scope_key(scope))
            current_cut, audit_head = _captured_cut(repository, writer, scope, chain)
            _compare_cut(current_cut, requested)
            if after_sequence > (0 if chain is None else chain.latest.sequence):
                raise PaperAccountCursorChangedError("PAPER_ACCOUNT_CURSOR_OUTSIDE_CUT")
            batches: tuple[PaperResultBatch, ...] = ()
            sources: tuple[PaperAccountSourceRef, ...] = ()
            has_more = False
            if chain is not None:
                # Reuse original bounded rebuild in one pass, not a second verifier/cache.
                from bisect import bisect_right  # noqa: PLC0415

                start = bisect_right(chain.sequences, after_sequence)
                stop = min(start + limit, len(chain.revisions))
                original_rows = () if start >= stop else repository._rebuild(writer, chain, start, stop)
                results: list[PaperResultBatch] = []
                references: list[PaperAccountSourceRef] = []
                gaps_list = []
                for gap in repository._result_gaps:
                    writer.check_read_budget()
                    gaps_list.append(gap)
                gaps = tuple(gaps_list)
                for saved in original_rows:
                    writer.check_read_budget()
                    results.append(result_batch(
                        saved, from_utc_ns=chain.genesis.transition.utc_ns, gaps=gaps,
                        coverage_complete=repository._result_coverage_complete,
                    ))
                    references.append(_reference(
                        writer, saved.event_id, saved=saved,
                        transition_sha256=chain.revisions[saved.revision - 1].sha256,
                    ))
                batches, sources = tuple(results), tuple(references)
                has_more = stop < len(chain.revisions)
            writer.check_read_budget()
            frame, encoded = _selected_frame(
                repository._financial_cut, None if chain is None else chain.latest,
                batches, sources, current_cut, scope, after_sequence=after_sequence,
                has_more=has_more, source_bytes=budget.used,
                max_frame_bytes=max_frame_bytes, check=writer.check_read_budget,
            )
            writer.check_read_budget()
            return PaperAccountPage(repository._financial_cut, batches, audit_head, frame, encoded)

    task = asyncio.create_task(
        guard.owner.run_read(_original_job(read), check=guard.check),
        name="paper-account-page",
    )
    result = await _settle_read(task)
    guard.check()
    return result


async def _read_account_scopes(
    repository: PaperRepository, *, max_source_bytes: int, deadline_ns: int,
    current_check: Callable[[], None],
) -> tuple[VenueScope, ...]:
    guard = _ReadGuard(
        repository, repository.owner, repository.owner.clock, current_check, deadline_ns,
    )
    guard.check()

    def read(writer: WriterConnection) -> tuple[VenueScope, ...]:
        guard.check()
        if not guard.owner.audit_connection_is_owned(writer):
            raise PaperAccountUnavailableError("PAPER_ACCOUNT_ORIGINAL_WRITER_UNAVAILABLE")
        budget = _SourceBudget(max_source_bytes)
        with raw_read_admission(writer, budget):
            repository._sync(writer, repository._financial_scopes)
            writer.check_read_budget()
            result = _roster(repository, writer.check_read_budget)
            writer.check_read_budget()
            return result

    task = asyncio.create_task(
        guard.owner.run_read(_original_job(read), check=guard.check),
        name="paper-account-scopes",
    )
    result = await _settle_read(task)
    guard.check()
    return result


class PaperAccountReader:
    """Concrete borrowed reader; constructor owns no Store, thread, clock or account.

    max_source_bytes is the required native caller allocation, captured once.
    Each request creates its own cumulative admission resource inside the one
    original owner callback. current_check is the actual thread-safe runtime
    lifetime check, not a caller ready flag or a bound event-loop-only getter.
    """

    def __init__(
        self, repository: PaperRepository, *, max_source_bytes: int,
        current_check: Callable[[], None],
    ) -> None:
        if type(max_source_bytes) is not int or max_source_bytes <= 0:
            raise ValueError("PAPER_ACCOUNT_ORIGINAL_SOURCE_BOUND_REQUIRED")
        if not callable(current_check):
            raise TypeError("PAPER_ACCOUNT_ORIGINAL_CURRENT_CHECK_REQUIRED")
        self._repository, self._source_bound, self._current_check = (
            repository, max_source_bytes, current_check,
        )
        self._owner, self._clock = repository.owner, repository.owner.clock

    def _current(self) -> None:
        if (
            self._repository.owner is not self._owner
            or self._owner.clock is not self._clock
            or self._owner.closed
        ):
            raise PaperAccountUnavailableError("PAPER_ACCOUNT_ORIGINAL_OWNER_UNAVAILABLE")
        self._current_check()

    async def admitted_scopes(self, *, deadline_ns: int) -> tuple[VenueScope, ...]:
        self._current()
        result = await self._repository.account_scopes(
            max_source_bytes=self._source_bound, deadline_ns=deadline_ns,
            current_check=self._current,
        )
        self._current()
        return result

    async def read_frame(
        self, scope: VenueScope, *, after_sequence: int, limit: int,
        expected_cut_sha256: str | None, max_frame_bytes: int, deadline_ns: int,
    ) -> bytes:
        self._current()
        result = await self._repository.account_page(
            scope, after_sequence=after_sequence, limit=limit,
            expected_cut_sha256=expected_cut_sha256, max_source_bytes=self._source_bound,
            max_frame_bytes=max_frame_bytes, deadline_ns=deadline_ns, current_check=self._current,
        )
        self._current()
        return result.frame_bytes
