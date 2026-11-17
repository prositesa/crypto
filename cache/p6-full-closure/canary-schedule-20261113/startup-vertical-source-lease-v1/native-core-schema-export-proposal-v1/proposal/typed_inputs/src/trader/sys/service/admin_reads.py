"""E17 safe Store reads plus optional actual authority and native risk facts.

Orders, fills and journal metadata come from one verified mode=ro snapshot of the core.db
owner. live.status reads the three booleans of THIS process's AuthorityState; risk.status
awaits a bounded typed source that never waits on the event loop. Every timestamp is the
read time, never a venue freshness claim. A failed read answers UNAVAILABLE and writes
nothing; an integrity failure is also reported to the optional composed observer.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import re
from types import FunctionType
from typing import TYPE_CHECKING, Protocol

from trader.admin.api.api import ReadResult
from trader.store.audit_db import AuditIntegrityError, now
from trader.store.errors import StoreError
from trader.store.market_schema import MarketSchemaOwner
from trader.store.migrate import MigrationError, SchemaFact
from trader.store.repos.admin import AdminReadError, AdminReadRepository
from trader.store.repos.base import RepositoryError
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.control.authority import AuthorityState
from trader.sys.service.retained_job import RetainedJob
from trader_domain.admin_wire import (
    MAX_ROWS,
    MAX_TEXT,
    AdminRequest,
    FillsListRequest,
    JournalTailRequest,
    LiveStatusRequest,
    OrdersListRequest,
    ReadReply,
    ReleaseSchemasRequest,
    RiskStatusRequest,
    Row,
    Scalar,
    decode_request,
    encode_reply,
    encode_request,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import OrderKind, Side
from trader_domain.exec_ids import Ownership
from trader_domain.exec_machine import OrderState
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_scope import ScopeKind
from trader_domain.risk_state import DayLedger, RiskState, StateStatus, Trip
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.repos.admin import JournalEntry
    from trader.store.repos.models import FillRow, OrderRow
    from trader.store.writer_thread import WriterThread

_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]*", re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _text(value: str | None) -> str | None:
    if value is not None and (
        type(value) is not str or len(value) > MAX_TEXT or _TOKEN.fullmatch(value) is None
    ):
        raise AdminReadError("ADMIN_PROJECTION_TEXT_REFUSED")
    return value


def _row(**values: Scalar) -> Row:
    return tuple(values.items())


def _order(value: OrderRow) -> Row:
    # er/raw exchange text and internal authorization references are never projected.
    state = "TRIGGERED" if value.state == "TRIGGERED" else OrderState(value.state).value
    return _row(
        client_id=_text(value.client_id),
        book=value.book.value,
        venue_id=value.venue_id.value,
        venue=value.venue.value,
        symbol=_text(value.symbol),
        order_id=_text(value.order_id),
        kind=OrderKind(value.kind).value,
        side=None if value.side is None else Side(value.side).value,
        state=state,
        qty=None if value.qty is None else decimal_text(value.qty),
        price=None if value.price is None else decimal_text(value.price),
        cum_qty=decimal_text(value.cum_qty),
        reduce_only=value.reduce_only,
        revision=value.revision,
        ts_utc_ns=value.ts_utc_ns,
    )


def _fill(value: FillRow) -> Row:
    return _row(
        trade_id=_text(value.trade_id),
        order_id=_text(value.order_id),
        client_id=_text(value.client_id),
        book=value.book.value,
        venue_id=value.venue_id.value,
        venue=value.venue.value,
        symbol=_text(value.symbol),
        side=Side(value.side).value,
        qty=decimal_text(value.qty),
        price=decimal_text(value.price),
        commission=None if value.commission is None else decimal_text(value.commission),
        commission_asset=_text(value.commission_asset),
        realized_pnl=None if value.realized_pnl is None else decimal_text(value.realized_pnl),
        ownership=Ownership(value.ownership).value,
        event_time_ms=value.event_time_ms,
        ts_utc_ns=value.ts_utc_ns,
    )


def _journal(value: JournalEntry) -> Row:
    if _SHA.fullmatch(value.row_hash) is None:
        raise AdminReadError("ADMIN_JOURNAL_HASH_REFUSED")
    return _row(
        sequence=value.sequence,
        book=None if value.book is None else value.book.value,
        ts_utc_ns=value.ts_utc_ns,
        component=_text(value.component),
        action=_text(value.action),
        row_hash=value.row_hash,
    )


class RiskReadPort(Protocol):
    async def states(self) -> tuple[RiskState, ...] | None:
        """Detached actual current native states; None when their owner cannot supply them.

        The coroutine must not wait on the event loop thread: the caller's wait can end it
        only at an await. A damaged verified source raises AuditIntegrityError.
        """
        ...


type IntegrityObserver = Callable[[str], None]
"""Called on the event loop with the closed read verb whose verified data failed integrity."""


def _native_bool(value: object) -> bool:
    return type(value) is bool


def _risk_facts_are_native(state: RiskState) -> bool:
    """Read exposed facts only; rebuilding a state would also rebuild working limits."""
    if type(state) is not RiskState:
        return False
    try:
        scope, day = state.scope, state.day
        return (
            type(state.book) is RiskBook
            and type(scope) is RiskScope
            and type(scope.kind) is ScopeKind
            and (scope.venue is None or type(scope.venue) is VenueId)
            and ((scope.kind is ScopeKind.VENUE) == (scope.venue is not None))
            and _native_bool(state.durable)
            and type(state.status) is StateStatus
            and type(day) is DayLedger
            and _native_bool(day.latched)
            and type(state.trips) is tuple
            and all(type(trip) is Trip for trip in state.trips)
            and type(state.last_observed_ns) is int
            and state.last_observed_ns >= 0
        )
    except AttributeError:
        return False


async def _risk(source: RiskReadPort) -> tuple[Row, ...] | None:
    states = await source.states()
    if states is None:
        return None
    if type(states) is not tuple or not 0 < len(states) <= MAX_ROWS:
        raise AdminReadError("ADMIN_RISK_STATES_REFUSED")
    rows: list[Row] = []
    seen: set[tuple[str, str, str | None]] = set()
    for state in states:
        if not _risk_facts_are_native(state):
            raise AdminReadError("ADMIN_RISK_STATE_REFUSED")
        scope = state.scope
        venue = None if scope.venue is None else scope.venue.value
        key = (state.book.value, scope.kind.value, venue)
        if key in seen:
            raise AdminReadError("ADMIN_RISK_SCOPE_DUPLICATE")
        seen.add(key)
        rows.append(
            _row(
                book=state.book.value,
                scope=scope.kind.value,
                venue_id=venue,
                durable=state.durable,
                status=state.status.value,
                day_latched=state.day.latched,
                trip_count=len(state.trips),
                last_observed_ns=state.last_observed_ns,
            )
        )
    return tuple(rows)


def _authority(authority: AuthorityState) -> Row | None:
    """THIS process's flags. A STOP or void recorded by an earlier process is not reflected
    here (AuthorityState enforces it from its durable history on restore/go_live), so the
    stop fields name their lifetime. No lva_ id or consent is ever projected."""
    captured = authority.status_nowait()
    if captured is None:
        return None
    live, stop, emergency = captured
    if not (_native_bool(live) and _native_bool(stop) and _native_bool(emergency)):
        raise AdminReadError("ADMIN_AUTHORITY_FLAGS_REFUSED")
    return _row(
        live_authorized=live,
        stop_live_this_process=stop,
        emergency_this_process=emergency,
    )


class SchemaReads:
    """Same-runtime schema observations and their retained native retirement."""

    def __init__(self, runtime: ExecutionStoreRuntime) -> None:
        proof = _SCHEMA_CHECK_ORIGIN
        if (
            _SCHEMA_CHECK is not proof
            or _schema_operations_current is not proof[0]
            or proof[0].__code__ is not proof[1]
            or proof[0].__globals__ is not proof[2]
            or proof[0].__closure__ is not proof[3]
            or not proof[0]()
            or type(runtime) is not ExecutionStoreRuntime
        ):
            raise AdminReadError("SCHEMA_DEFINITION_CHANGED")
        context = runtime.schema_read_context()
        if context is None:
            raise AdminReadError("SCHEMA_CORE_OWNER_REQUIRED")
        self.runtime, self.core_owner = runtime, context[1]
        self._context = context
        self._admission = asyncio.Lock()
        self._closed = self._failed = False
        self._job: RetainedJob[SchemaFact | None] | None = None
        self._cleanup: asyncio.Task[None] | None = None
        self._core_task: asyncio.Task[SchemaFact | None] | None = None

    def _previous_retired(self) -> bool:
        if self._core_task is not None:
            if not self._core_task.done():
                return False
            self._failed |= self._core_task.cancelled()
            if not self._core_task.cancelled():
                self._core_task.exception()
            self._core_task = None
        if self._cleanup is not None:
            if not self._cleanup.done():
                return False
            self._failed |= self._cleanup.cancelled()
            if not self._cleanup.cancelled():
                self._cleanup.exception()
            self._failed |= self._job is None or not self._job.physical_reaped
            if not self._failed:
                self._job = self._cleanup = None
        return not self._failed

    def _check_context(self, last: int, deadline: int) -> int:
        clock, owner, market, generation, budget = self._context
        current = self.runtime.schema_read_context()
        now = clock.monotonic_ns()
        if (
            current is None
            or current[0] is not clock
            or current[1] is not owner
            or current[2] is not market
            or current[3] is not generation
            or current[4] != budget
            or market is None
            or self._closed
            or type(now) is not int
            or not last <= now < deadline
        ):
            raise AdminReadError("SCHEMA_READ_CONTEXT_REVOKED")
        return now

    async def _market(self, deadline: int) -> SchemaFact | None:
        clock, _owner, _market, _generation, budget = self._context
        job = RetainedJob[SchemaFact | None](clock, wait_ms=budget)
        self._job = job
        try:
            job.start(self.runtime.market_schema_fact, deadline_ns=deadline)
            result = await job.collect(deadline_ns=deadline)
            if self._cleanup is None:
                self._cleanup = asyncio.create_task(job.reap())
            try:
                await asyncio.shield(self._cleanup)
            except (StoreError, MigrationError, WriterClosedError, TimeoutError, ValueError):
                if not job.physical_reaped:
                    raise
            self._job = self._cleanup = None
            return result
        finally:
            if self._job is job and self._cleanup is None:
                # Result timeout/cancellation leaves one actual native cleanup
                # retained. No late result is recycled into another request.
                self._cleanup = asyncio.create_task(self._job.reap())

    async def _pair(self, started: int, deadline: int) -> tuple[SchemaFact, SchemaFact] | None:
        core_fact: SchemaFact | None = None
        market_fact: SchemaFact | None = None
        last = started
        for stage in range(_SCHEMA_STAGE_COUNT):
            proof = _SCHEMA_CHECK_ORIGIN
            if (
                _SCHEMA_CHECK is not proof
                or _schema_operations_current is not proof[0]
                or proof[0].__code__ is not proof[1]
                or proof[0].__globals__ is not proof[2]
                or proof[0].__closure__ is not proof[3]
                or not proof[0]()
            ):
                return None
            last = self._check_context(last, deadline)
            if stage == 0:
                self._core_task = asyncio.create_task(
                    self.runtime.read_core_schema(deadline_ns=deadline)
                )
                core_fact = await asyncio.shield(self._core_task)
                self._core_task = None
                if core_fact is None:
                    return None
            elif stage == 1:
                market_fact = await self._market(deadline)
        if (
            type(core_fact) is not SchemaFact
            or core_fact.database_name != "core.db"
            or type(market_fact) is not SchemaFact
            or market_fact.database_name != "market.db"
        ):
            return None
        return core_fact, market_fact

    async def read(self) -> tuple[SchemaFact, SchemaFact] | None:
        proof = _SCHEMA_CHECK_ORIGIN
        if (
            _SCHEMA_CHECK is not proof
            or _schema_operations_current is not proof[0]
            or proof[0].__code__ is not proof[1]
            or proof[0].__globals__ is not proof[2]
            or proof[0].__closure__ is not proof[3]
            or not proof[0]()
            or self._closed
            or self._failed
            or self._admission.locked()
        ):
            return None
        async with self._admission:
            if not self._previous_retired():
                return None
            clock, _owner, _market, _generation, budget = self._context
            started = clock.monotonic_ns()
            if type(started) is not int or started < 0:
                return None
            try:
                return await self._pair(started, started + budget * NS_PER_MS)
            except (StoreError, MigrationError, WriterClosedError, TimeoutError, ValueError):
                return None

    async def reap(self) -> None:
        self._closed = True
        if self._core_task is not None:
            try:
                await asyncio.shield(self._core_task)
            except (StoreError, MigrationError, WriterClosedError, TimeoutError, ValueError):
                # An actual read refusal is not physical retirement failure:
                # the exact reader await has now finished, without data reuse.
                self._failed = True
            self._core_task = None
        job = self._job
        if job is not None:
            if self._cleanup is None:
                self._cleanup = asyncio.create_task(job.reap())
            try:
                await asyncio.shield(self._cleanup)
            except (StoreError, MigrationError, WriterClosedError, TimeoutError, ValueError):
                if not job.physical_reaped:
                    raise
            if not job.physical_reaped:
                raise AdminReadError("SCHEMA_RETIREMENT_UNCONFIRMED")
            self._job = self._cleanup = None


class StoreAdminReads:
    def __init__(
        self,
        owner: WriterThread,
        *,
        timeout_ms: int,
        authority: AuthorityState | None = None,
        risk: RiskReadPort | None = None,
        integrity: IntegrityObserver | None = None,
        schemas: SchemaReads | None = None,
    ) -> None:
        if type(timeout_ms) is not int or timeout_ms <= 0:
            raise AdminReadError("ADMIN_READ_WAIT_REQUIRED")
        if authority is not None and type(authority) is not AuthorityState:
            raise AdminReadError("ADMIN_AUTHORITY_OWNER_REQUIRED")
        if risk is not None and not inspect.iscoroutinefunction(getattr(risk, "states", None)):
            # A synchronous source would run its waits on the Core event loop.
            raise AdminReadError("ADMIN_RISK_OWNER_REQUIRED")
        if integrity is not None and not callable(integrity):
            raise AdminReadError("ADMIN_INTEGRITY_OBSERVER_REQUIRED")
        if schemas is not None and (
            type(schemas) is not SchemaReads or schemas.core_owner is not owner
        ):
            raise AdminReadError("ADMIN_SCHEMA_OWNER_REQUIRED")
        self._repository = AdminReadRepository(owner, timeout_ms=timeout_ms)
        self._timeout_ms = timeout_ms
        self._clock = owner.clock
        self._authority = authority
        self._risk = risk
        self._integrity = integrity
        self._schemas = schemas

    def _integrity_failed(self, verb: str) -> None:
        observer = self._integrity
        if observer is not None:
            # The read still answers UNAVAILABLE; an observer fault never leaves as raw text.
            with contextlib.suppress(Exception):
                observer(verb)

    async def _schemas_status(self) -> ReadResult | None:
        if self._schemas is not None:
            if _SCHEMA_OPERATIONS is not _SCHEMA_OPERATIONS_ORIGIN:
                return None
            for (
                binding,
                kind,
                name,
                operation,
                code,
                namespace,
                cells,
                values,
            ) in _SCHEMA_OPERATIONS:
                if (
                    globals().get(binding) is not kind
                    or vars(kind).get(name) is not operation
                    or type(operation) is not FunctionType
                    or operation.__code__ is not code
                    or operation.__globals__ is not namespace
                    or operation.__closure__ is not cells
                    or any(
                        cell.cell_contents is not value
                        for cell, value in zip(cells or (), values, strict=True)
                    )
                ):
                    return None
            facts = await self._schemas.read()
            if facts is None:
                return None
            rows = tuple(
                _row(
                    database_name=fact.database_name,
                    version=fact.version,
                    migration_name=fact.migration_name,
                    checksum=fact.checksum,
                    schema_sha256=fact.schema_sha256,
                    observed_utc_ns=fact.observed_utc_ns,
                )
                for fact in facts
            )
            return ReadResult(now(self._clock), rows)
        return None

    async def _status(self, checked: AdminRequest) -> ReadResult | None:
        if isinstance(checked, LiveStatusRequest) and self._authority is not None:
            row = _authority(self._authority)
            return None if row is None else ReadResult(now(self._clock), (row,))
        if isinstance(checked, RiskStatusRequest) and self._risk is not None:
            rows = await _risk(self._risk)
            return None if rows is None else ReadResult(now(self._clock), rows)
        return None

    async def _read(self, checked: AdminRequest) -> ReadResult | None:
        if isinstance(checked, ReleaseSchemasRequest):
            proof = _SCHEMA_CHECK_ORIGIN
            if (
                _SCHEMA_CHECK is not proof
                or _schema_operations_current is not proof[0]
                or proof[0].__code__ is not proof[1]
                or proof[0].__globals__ is not proof[2]
                or proof[0].__closure__ is not proof[3]
                or not proof[0]()
            ):
                return None
            return await self._schemas_status()
        if isinstance(checked, OrdersListRequest):
            orders = await self._repository.orders(checked.book, checked.limit)
            return ReadResult(orders.as_of_utc_ns, tuple(_order(row) for row in orders.rows))
        if isinstance(checked, FillsListRequest):
            fills = await self._repository.fills(checked.book, checked.limit)
            return ReadResult(fills.as_of_utc_ns, tuple(_fill(row) for row in fills.rows))
        if isinstance(checked, JournalTailRequest):
            journal = await self._repository.journal(checked.limit)
            return ReadResult(journal.as_of_utc_ns, tuple(_journal(row) for row in journal.rows))
        return await self._status(checked)

    async def read(self, request: AdminRequest) -> ReadResult | None:
        verb: str | None = None
        try:
            checked = decode_request(encode_request(request))
            if not isinstance(
                checked,
                (
                    OrdersListRequest,
                    FillsListRequest,
                    JournalTailRequest,
                    LiveStatusRequest,
                    RiskStatusRequest,
                    ReleaseSchemasRequest,
                ),
            ):
                return None
            verb = checked.verb
            if (
                isinstance(checked, (OrdersListRequest, FillsListRequest))
                and checked.book is not RiskBook.LIVE
            ):
                return None
            async with asyncio.timeout(self._timeout_ms / 1000):
                result = await self._read(checked)
                if result is None:
                    return None
                encode_reply(
                    ReadReply(
                        v=1,
                        request_id=checked.request_id,
                        verb=checked.verb,
                        as_of_utc_ns=result.as_of_utc_ns,
                        rows=result.rows,
                    )
                )
        except AuditIntegrityError:
            if verb is not None:
                self._integrity_failed(verb)
            return None
        except (
            AdminReadError,
            RepositoryError,
            StoreError,
            MigrationError,
            WriterClosedError,
            TimeoutError,
            ValueError,
            TypeError,
        ):
            return None
        else:
            return result


def _schema_operations_current() -> bool:
    if _SCHEMA_OPERATIONS is not _SCHEMA_OPERATIONS_ORIGIN:
        return False
    kind, mro, slots = _SCHEMA_JOB_NATIVE
    if (
        RetainedJob is not kind
        or type(kind) is not type
        or kind.__mro__ != mro
        or any(vars(kind).get(name) is not value for name, value in slots)
    ):
        return False
    return all(
        globals().get(binding) is kind
        and vars(kind).get(name) is operation
        and type(operation) is FunctionType
        and operation.__code__ is code
        and operation.__globals__ is namespace
        and operation.__closure__ is cells
        and all(
            cell.cell_contents is value for cell, value in zip(cells or (), values, strict=True)
        )
        for binding, kind, name, operation, code, namespace, cells, values in _SCHEMA_OPERATIONS
    )


_SCHEMA_STAGE_COUNT = 3
_SCHEMA_JOB_NATIVE = (
    RetainedJob,
    RetainedJob.__mro__,
    tuple(
        (name, vars(RetainedJob).get(name))
        for name in ("__new__", "__getattribute__", "__setattr__", "__delattr__", "__dict__")
    ),
)
_SCHEMA_OPERATIONS = tuple(
    (
        binding,
        kind,
        name,
        operation,
        operation.__code__,
        operation.__globals__,
        operation.__closure__,
        tuple(cell.cell_contents for cell in operation.__closure__ or ()),
    )
    for binding, kind, name in (
        ("ExecutionStoreRuntime", ExecutionStoreRuntime, "schema_read_context"),
        ("ExecutionStoreRuntime", ExecutionStoreRuntime, "read_core_schema"),
        ("ExecutionStoreRuntime", ExecutionStoreRuntime, "market_schema_fact"),
        ("MarketSchemaOwner", MarketSchemaOwner, "schema_fact"),
        ("MarketSchemaOwner", MarketSchemaOwner, "_call"),
        ("MarketSchemaOwner", MarketSchemaOwner, "_work"),
        ("RetainedJob", RetainedJob, "__init__"),
        ("RetainedJob", RetainedJob, "start"),
        ("RetainedJob", RetainedJob, "collect"),
        ("RetainedJob", RetainedJob, "reap"),
        ("SchemaReads", SchemaReads, "__init__"),
        ("SchemaReads", SchemaReads, "_previous_retired"),
        ("SchemaReads", SchemaReads, "_check_context"),
        ("SchemaReads", SchemaReads, "_market"),
        ("SchemaReads", SchemaReads, "_pair"),
        ("SchemaReads", SchemaReads, "read"),
        ("StoreAdminReads", StoreAdminReads, "_schemas_status"),
    )
    for operation in (vars(kind)[name],)
)
_SCHEMA_OPERATIONS_ORIGIN = _SCHEMA_OPERATIONS


_SCHEMA_CHECK = (
    _schema_operations_current,
    _schema_operations_current.__code__,
    _schema_operations_current.__globals__,
    _schema_operations_current.__closure__,
)
_SCHEMA_CHECK_ORIGIN = _SCHEMA_CHECK
