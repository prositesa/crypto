"""Execution Store composition for the Core service's existing StorePort.

This owns real E4 writers and repositories, not SQLite handles or admission
capabilities. The service supplies validated file settings and its registered
journal wait budget. Opening Core does not pretend that paper or market opened.
"""

from __future__ import annotations

import asyncio
import sqlite3
from dataclasses import dataclass
from threading import Event, RLock
from typing import TYPE_CHECKING

from trader.store import Store
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.errors import StoreError
from trader.store.journal_db import DbJournal
from trader.store.migrate import MigrationError
from trader.store.repos.amendments import AmendmentRepository
from trader.store.repos.events import Outbox
from trader.store.repos.execution import IntentRepository
from trader.store.repos.paper import PaperRepository
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.repos.reconciliation import ReconciliationRepository
from trader.store.repos.risk import RiskAuditSink, SqlRiskStore
from trader.store.settings import DatabaseSettings, SynchronousMode
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.grade import SqliteGradeRecord
    from trader.store.migrate import SchemaFact
    from trader_domain.clock import Clock
    from trader_domain.paper_financial import PaperFinancialPolicy, PaperFinancialSource

_Mark = tuple[int, int, int, int]


def _settings(proposed: DatabaseSettings, name: str) -> DatabaseSettings:
    if (
        type(proposed) is not DatabaseSettings
        or set(vars(proposed)) != set(DatabaseSettings.model_fields)
        or proposed.__pydantic_extra__
        or proposed.__pydantic_private__
        or not proposed.model_fields_set <= DatabaseSettings.model_fields.keys()
    ):
        raise ValueError("NATIVE_DATABASE_SETTINGS_REQUIRED")
    settings = DatabaseSettings.model_validate(dict(vars(proposed)), strict=True)
    if settings.path.name != name or settings.synchronous is not SynchronousMode.FULL:
        raise ValueError("EXECUTION_DATABASE_HOME_REQUIRED")
    return settings


def _require_off_loop(code: str) -> None:
    """A startup/metadata wait may block only a worker thread, never an asyncio loop thread."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return
    raise WriterClosedError(code)


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfigurationGeneration:
    """One same-connection native observation of the opened core.db Writer.

    DATA, never configuration, approval or a Ready flag. Two equal generations mean: no
    accepted config DML/DDL on this Writer connection and no commit by another connection
    between them. ``lifetime`` is the opaque token of ONE opened core Writer lifetime and is
    compared by identity.
    """

    lifetime: object
    data_version: int
    schema_version: int
    schema_epoch: int
    config_epoch: int


class _ConfigurationProbe:
    """The one coalesced metadata job of one core Writer, queued through the public call.

    ``started`` is read and written only under the runtime's ``_lifetime`` lock.
    """

    __slots__ = ("done", "mark", "started")

    def __init__(self) -> None:
        self.started = False
        self.done = Event()
        self.mark: _Mark | None = None


@dataclass(frozen=True, slots=True)
class _ProbeTicket:
    """One caller's admitted share of the coalesced metadata job."""

    owner: WriterThread
    token: object
    clock: Clock
    probe: _ConfigurationProbe
    bound_ms: int
    submit: bool


class ExecutionStoreRuntime:
    """One lifetime for the actual durable execution ports of this Core process.

    open_writer/grade/close structurally implement the existing service StorePort.
    Core startup returns an observed checksum-bearing schema fact. An unopened
    paper file and the unsupported market migration remain None, never version 0.
    No getter creates a writer, mints a dispatch token or restores LIVE authority.
    """

    def __init__(self, clock: Clock, *, journal_timeout_ms: int) -> None:
        if type(journal_timeout_ms) is not int or journal_timeout_ms <= 0:
            raise ValueError("NATIVE_JOURNAL_WAIT_BUDGET_REQUIRED")
        self.clock = clock
        self.journal_timeout_ms = journal_timeout_ms
        self._lock = RLock()
        # Guards only the lifetime fields below; never held across a Writer wait, I/O or a
        # caller operation, so a Writer callback may take it while _lock waits on that Writer.
        # Lock order: _lock, then _lifetime; never the reverse.
        self._lifetime = RLock()
        self._closed = False
        self._store: Store | None = None
        self._core: WriterThread | None = None
        self._paper: WriterThread | None = None
        self._generation: object | None = None
        self._paper_repository_claimed = False
        self._config_probe: _ConfigurationProbe | None = None

    def _core_owner(self) -> WriterThread:
        if self._closed or self._core is None:
            raise WriterClosedError("EXECUTION_STORE_NOT_OPEN")
        return self._core

    @property
    def core_writer(self) -> WriterThread:
        """The same opened native Core owner, never a new writer or admission grant."""
        with self._lock:
            owner = self._core_owner()
            # Reuse the registered finite wait and original FULL/file/lock checks.
            owner.call(lambda _writer: None, wait_timeout_ms=self.journal_timeout_ms)
            return owner

    def _make_store(self) -> Store:
        # Called by WriterThread on its actual owning thread, before exposure.
        store = Store(self.clock)
        with self._lifetime:
            self._store = store
        return store

    def _grade(self) -> SqliteGradeRecord:
        if self._store is None:
            raise WriterClosedError("EXECUTION_STORE_NOT_OPEN")
        return self._store.grade()

    def startup_call[T](self, operation: Callable[[WriterConnection], T]) -> T:
        """Run one startup operation on the SAME opened native core Writer, unbounded.

        Only for a retained startup worker thread, never an asyncio loop thread. No Store lock
        is held while the job waits. The original ``WriterThread.call`` runs the original
        FULL/pragma/lock/file custody checks first; then, on the Writer thread, the captured
        owner, Store and Clock must still be this runtime's current ones, or the operation is
        not invoked (``STORE_STARTUP_OWNER_REVOKED``). One call submits one job and invokes
        ``operation`` at most once; nothing retries, re-submits or cancels it. It grants no
        approval, LIVE authority, entry permission or timeout, and leaves ``core_writer``'s
        finite bound unchanged.
        """
        if not callable(operation):
            raise TypeError("STORE_STARTUP_OPERATION_REQUIRED")
        _require_off_loop("STORE_STARTUP_CALL_ON_EVENT_LOOP_REFUSED")
        with self._lifetime:
            owner = self._core_owner()
            clock, store = self.clock, self._store

        def loaned(writer: WriterConnection) -> T:
            with self._lifetime:
                current = (
                    not self._closed
                    and self._core is owner
                    and self._store is store
                    and store is not None
                    and not store.closed
                    and self.clock is clock
                    and owner.clock is clock
                    and owner.audit_connection_is_owned(writer)
                )
            if not current:
                raise WriterClosedError("STORE_STARTUP_OWNER_REVOKED")
            return operation(writer)

        return owner.call(loaned)

    def configuration_generation(self, writer: WriterConnection) -> ConfigurationGeneration:
        """The current generation, read on the Writer thread inside a job of the current owner.

        Call it inside ``startup_call`` (or another job of the CURRENT core owner) so the
        generation and the caller's own full row capture share one Writer job. Allowed inside
        an open transaction. DATA only: no rows, values, actor or approval.
        """
        with self._lifetime:
            owner, token = self._core, self._generation
            current = (
                not self._closed
                and owner is not None
                and owner.clock is self.clock
                and owner.audit_connection_is_owned(writer)
            )
        if not current or token is None:
            raise WriterClosedError("CONFIGURATION_GENERATION_OWNER_REQUIRED")
        data_version, schema_version, schema_epoch, config_epoch = writer.configuration_mark()
        return ConfigurationGeneration(
            lifetime=token,
            data_version=data_version,
            schema_version=schema_version,
            schema_epoch=schema_epoch,
            config_epoch=config_epoch,
        )

    def _probe_job(
        self, owner: WriterThread, probe: _ConfigurationProbe
    ) -> Callable[[WriterConnection], None]:
        def job(writer: WriterConnection) -> None:
            with self._lifetime:
                probe.started = True
            try:
                if owner.audit_connection_is_owned(writer) and not writer.transaction_active:
                    probe.mark = writer.configuration_mark()
            except (StoreError, sqlite3.Error):
                probe.mark = None  # No proof; the consumer keeps configuration unavailable.
            finally:
                probe.done.set()

        return job

    def _admit_observation(
        self, baseline: ConfigurationGeneration, deadline_ns: int
    ) -> _ProbeTicket | None:
        with self._lifetime:
            owner, token, clock = self._core, self._generation, self.clock
            if self._closed or owner is None or token is None:
                return None
            if baseline.lifetime is not token:
                raise ValueError("CONFIGURATION_BASELINE_FOREIGN")
            now = clock.monotonic_ns()
            if (
                owner.clock is not clock
                or type(now) is not int
                or type(deadline_ns) is not int
                or now < 0
                or now >= deadline_ns
            ):
                return None
            probe, bound_ms = self._config_probe, (deadline_ns - now) // NS_PER_MS
            if probe is None or probe.done.is_set():
                if bound_ms < 1:
                    return None
                probe = self._config_probe = _ConfigurationProbe()
                return _ProbeTicket(owner, token, clock, probe, bound_ms, submit=True)
            if probe.started:
                return None  # A running job cannot attest freshness for this newer caller.
            return _ProbeTicket(owner, token, clock, probe, bound_ms, submit=False)

    def _await_mark(self, ticket: _ProbeTicket, deadline_ns: int) -> _Mark | None:
        probe = ticket.probe
        if ticket.submit:
            try:
                ticket.owner.call(
                    self._probe_job(ticket.owner, probe), wait_timeout_ms=ticket.bound_ms
                )
            except TimeoutError:
                return None  # The one probe stays queued; callers arriving now share it.
            except (WriterClosedError, MigrationError, StoreError, sqlite3.Error):
                probe.done.set()  # Not run (closed/own thread) or refused before the job.
                return None
            return probe.mark
        current = ticket.clock.monotonic_ns()
        if (
            type(current) is not int
            or current >= deadline_ns
            or not probe.done.wait(timeout=(deadline_ns - current) / NS_PER_S)
        ):
            return None
        return probe.mark

    def observe_configuration(
        self, baseline: ConfigurationGeneration, *, deadline_ns: int
    ) -> ConfigurationGeneration | None:
        """A fresh O(1) observation of the same core Writer, or None (unavailable now).

        The consumer may use its baseline only while the result equals it. ``deadline_ns`` is
        the caller's own budget on the runtime Clock's monotonic scale; no default exists. At
        most one metadata job is queued or running per runtime: callers that arrive while it is
        still queued share it, a caller that arrives after it started gets None (it cannot
        attest freshness for that caller). A deadline that passes leaves the job queued, never
        cancelled; close() retires it with the Writer's FIFO.
        """
        if type(baseline) is not ConfigurationGeneration:
            raise TypeError("CONFIGURATION_BASELINE_REQUIRED")
        _require_off_loop("STORE_METADATA_WAIT_ON_EVENT_LOOP_REFUSED")
        ticket = self._admit_observation(baseline, deadline_ns)
        mark = None if ticket is None else self._await_mark(ticket, deadline_ns)
        if ticket is None or mark is None:
            return None
        with self._lifetime:
            current = (
                not self._closed
                and self._core is ticket.owner
                and self._generation is ticket.token
                and self.clock is ticket.clock
                and ticket.owner.clock is ticket.clock
            )
        if not current:
            return None
        return ConfigurationGeneration(
            lifetime=ticket.token,
            data_version=mark[0],
            schema_version=mark[1],
            schema_epoch=mark[2],
            config_epoch=mark[3],
        )

    def open_paper_repository(
        self,
        *,
        financial_policy: PaperFinancialPolicy | None = None,
        financial_source: PaperFinancialSource | None = None,
    ) -> PaperRepository:
        """Construct, once per runtime lifetime, the original PaperRepository on the SAME
        paper.db Writer that ``open_paper`` opened.

        Startup worker only; the inner wait is the original unbounded one and no Store lock is
        held while it waits. The claim is consumed even when the original constructor refuses
        (no second constructor). No second Writer, PaperVenue, policy or capital is built here.
        """
        _require_off_loop("STORE_STARTUP_CALL_ON_EVENT_LOOP_REFUSED")
        with self._lifetime:
            core = self._core_owner()
            owner = self._paper
            if owner is None:
                raise WriterClosedError("PAPER_STORE_NOT_OPEN")
            if self._paper_repository_claimed:
                raise ValueError("PAPER_REPOSITORY_ALREADY_CONSTRUCTED")
            self._paper_repository_claimed = True
            clock = self.clock

        def construct(writer: WriterConnection) -> PaperRepository:
            with self._lifetime:
                current = (
                    not self._closed
                    and self._core is core
                    and self._paper is owner
                    and self.clock is clock
                    and owner.clock is clock
                    and owner.settings.path.parent == core.settings.path.parent
                    and owner.audit_connection_is_owned(writer)
                )
            if not current:
                raise WriterClosedError("PAPER_STARTUP_OWNER_REVOKED")
            return PaperRepository(
                owner, financial_policy=financial_policy, financial_source=financial_source
            )

        return owner.call(construct)

    def open_writer(self, settings: DatabaseSettings, *, wait_for_dead_holder: bool) -> SchemaFact:
        checked = _settings(settings, "core.db")
        if wait_for_dead_holder is not True:
            raise ValueError("WRITER_RECOVERY_WAIT_REQUIRED")
        with self._lock:
            if self._closed or self._core is not None:
                raise WriterClosedError("EXECUTION_STORE_ALREADY_OPEN_OR_CLOSED")
            owner = WriterThread(checked, self.clock, store_factory=self._make_store)
            retained = False
            try:
                record = owner.call(lambda _writer: self._grade())
                owner.call(
                    lambda writer: AuditLog(writer, self.clock).append(
                        "SQLITE_STARTUP_GRADE",
                        record.to_audit_payload(),
                        AuditContext("SYSTEM", "execution.store.startup", RiskBook.LIVE),
                    )
                )
                fact = owner.schema_fact()
                with self._lifetime:
                    self._core = owner
                    self._generation = object()
                retained = True
                return fact
            finally:
                if not retained:
                    owner.close()
                    with self._lifetime:
                        self._store = None

    def open_paper(self, settings: DatabaseSettings) -> SchemaFact:
        checked = _settings(settings, "paper.db")
        with self._lock:
            core = self._core_owner()
            if self._paper is not None or checked.path.parent != core.settings.path.parent:
                raise ValueError("PAPER_DATABASE_HOME_OR_LIFETIME_REFUSED")
            # E4 per-file atomicity: this is a different file, never a second
            # writer for core.db or a pretend cross-file transaction.
            store = Store(self.clock)
            owner = WriterThread(checked, self.clock, store_factory=lambda: store)
            retained = False
            try:
                record = owner.call(lambda _writer: store.grade())
                owner.call(
                    lambda writer: AuditLog(writer, self.clock).append(
                        "SQLITE_STARTUP_GRADE",
                        record.to_audit_payload(),
                        AuditContext("SYSTEM", "execution.store.startup", RiskBook.PAPER),
                    )
                )
                fact = owner.schema_fact()
                with self._lifetime:
                    self._paper = owner
                retained = True
                return fact
            finally:
                if not retained:
                    owner.close()

    def grade(self) -> SqliteGradeRecord:
        with self._lock:
            return self._core_owner().call(lambda _writer: self._grade())

    def core_schema_fact(self) -> SchemaFact:
        with self._lock:
            return self._core_owner().schema_fact()

    def paper_schema_fact(self) -> SchemaFact | None:
        with self._lock:
            self._core_owner()
            return None if self._paper is None else self._paper.schema_fact()

    def market_schema_fact(self) -> SchemaFact | None:
        with self._lock:
            self._core_owner()
            return None

    @property
    def amendments(self) -> AmendmentRepository:
        with self._lock:
            return AmendmentRepository(self._core_owner())

    @property
    def journal(self) -> DbJournal:
        with self._lock:
            return DbJournal(self._core_owner(), timeout_ms=self.journal_timeout_ms)

    @property
    def intents(self) -> IntentRepository:
        with self._lock:
            return IntentRepository(self._core_owner(), timeout_ms=self.journal_timeout_ms)

    @property
    def risk(self) -> SqlRiskStore:
        with self._lock:
            return SqlRiskStore(self._core_owner())

    @property
    def risk_audit(self) -> RiskAuditSink:
        with self._lock:
            return RiskAuditSink(self._core_owner())

    @property
    def portfolio(self) -> PortfolioRepository:
        with self._lock:
            return PortfolioRepository(self._core_owner())

    @property
    def reconciliation(self) -> ReconciliationRepository:
        with self._lock:
            return ReconciliationRepository(self._core_owner())

    @property
    def outbox(self) -> Outbox:
        with self._lock:
            return Outbox(self._core_owner())

    def close(self) -> None:
        with self._lock:
            with self._lifetime:
                if self._closed:
                    return
                # Set before any Writer wait: a queued startup/paper/metadata job then refuses.
                self._closed = True
            try:
                if self._paper is not None:
                    self._paper.close()
            finally:
                try:
                    if self._core is not None:
                        self._core.close()
                finally:
                    with self._lifetime:
                        self._paper = self._core = None
                        self._store = None
                        self._generation = None
