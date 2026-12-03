"""Execution Store composition for the Core service's existing StorePort.

This owns real E4 writers and repositories, not SQLite handles or admission
capabilities. The service supplies validated file settings and its registered
journal wait budget. Opening Core does not pretend that paper or market opened.
"""

from __future__ import annotations

import asyncio
import sqlite3
from concurrent.futures import Future
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import Event, RLock, get_ident
from typing import TYPE_CHECKING

from trader.store import Store
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.errors import StoreError, StoreRefusal
from trader.store.journal_db import DbJournal
from trader.store.market_schema import MarketSchemaOwner, validate_market_settings
from trader.store.market_schema import _Failures as _MarketCloseFailures
from trader.store.migrate import SchemaFact, observe_schema
from trader.store.repos.amendments import AmendmentRepository
from trader.store.repos.events import Outbox
from trader.store.repos.execution import IntentRepository
from trader.store.repos.paper import PaperRepository
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.repos.reconciliation import ReconciliationRepository
from trader.store.repos.risk import RiskAuditSink, SqlRiskStore
from trader.store.settings import DatabaseSettings, SynchronousMode
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.clock import NS_PER_MS
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from trader.store.connection import ReaderConnection, WriterConnection
    from trader.store.grade import SqliteGradeRecord
    from trader_domain.clock import Clock
    from trader_domain.paper_financial import PaperFinancialPolicy, PaperFinancialSource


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


@dataclass(slots=True)
class _CoreOpening:
    """Actual pending native owner, outcome and joined retirement; never readiness."""

    caller_thread: int = field(default_factory=get_ident)
    done: Event = field(default_factory=Event)
    cancelled: Event = field(default_factory=Event)
    owner: WriterThread | None = None
    fact: SchemaFact | None = None
    failure: BaseException | None = None
    cleanup_error: BaseException | None = None
    retirement_failure: BaseException | None = None


type NativeStoreHealth = tuple[
    Clock,
    WriterThread,
    tuple[bool | None, bool | None],
    WriterThread | None,
    tuple[bool | None, bool | None] | None,
]


class ExecutionStoreRuntime:
    """One lifetime for the actual durable execution ports of this Core process.

    open_writer/grade/close structurally implement the existing service StorePort.
    Core startup returns an observed checksum-bearing schema fact. An unopened
    paper and market files remain None until explicitly opened, never version 0.
    No getter creates a writer, mints a dispatch token or restores LIVE authority.
    """

    @staticmethod
    @contextmanager
    def startup_refusals() -> Iterator[None]:
        """Keep native SQLite startup/lifetime failures inside the Store boundary.

        The service's existing startup refusal maps consume this fixed StoreError.
        Other exception families and the general writer/journal contract are unchanged.
        """
        try:
            yield
        except sqlite3.Error:
            raise StoreError(StoreRefusal.OPEN_FAILED, "execution Store startup refused") from None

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
        self._market: MarketSchemaOwner | None = None
        self._close_failure: BaseException | None = None
        self._market_retirement_failure: BaseException | None = None
        self._generation: object | None = None
        self._paper_repository_claimed = False
        self._existing_core_opening: _CoreOpening | None = None
        self._existing_core_close: Future[None] | None = None

    def _core_owner(self) -> WriterThread:
        if self._closed or self._core is None:
            raise WriterClosedError("EXECUTION_STORE_NOT_OPEN")
        return self._core

    def health_snapshot(self) -> NativeStoreHealth | None:
        """Short lifetime metadata only: no Writer call, SQL, queue or future wait."""
        with self._lifetime:
            core, paper, clock = self._core, self._paper, self.clock
            if self._closed or core is None or core.closed or core.clock is not clock:
                return None
            if paper is not None and (paper.closed or paper.clock is not clock):
                return None
            core_health = core.health_snapshot()
            paper_health = None if paper is None else paper.health_snapshot()
            # Every exposed original Writer completed S1. Both unknown means
            # missing/closed/untrusted observation, never a valid Core fallback.
            if core_health == (None, None) or paper_health == (None, None):
                return None
            return (
                clock,
                core,
                core_health,
                paper,
                paper_health,
            )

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

    def startup_call[T](self, operation: Callable[[WriterThread, WriterConnection], T]) -> T:
        """Run one startup operation on the SAME opened native core Writer, unbounded.

        Only for a retained startup worker thread, never an asyncio loop thread. No Store lock
        is held while the job waits. The original ``WriterThread.call`` runs the original
        FULL/pragma/lock/file custody checks first; then, on the Writer thread, the captured
        owner, Store and Clock must still be this runtime's current ones, or the operation is
        not invoked (``STORE_STARTUP_OWNER_REVOKED``). Only then is ``operation(owner, writer)``
        invoked with that SAME owner and its own connection, so a consumer can build its
        repository on the owner and run its public calls inline through the original
        ``WriterThread.call`` in this one revalidated job. One call submits one job and invokes
        ``operation`` at most once; nothing retries, re-submits or cancels it. It grants no
        approval, LIVE authority, entry permission or timeout, and leaves ``core_writer``'s
        finite bound unchanged.

        Inside the operation the legacy getters that take this runtime's Store lock
        (``core_writer``, ``journal``, ``intents``, ``grade``, the repositories and schema
        facts) are FORBIDDEN: ``close`` holds that lock while it waits on this same Writer,
        so the two would deadlock. Use the passed owner and connection only.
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
            return operation(owner, writer)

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

    def _generation_current(self, owner: WriterThread, token: object, clock: Clock) -> bool:
        with self._lifetime:
            return (
                not self._closed
                and self._core is owner
                and self._generation is token
                and self.clock is clock
                and owner.clock is clock
            )

    def observe_configuration(
        self, baseline: ConfigurationGeneration, *, deadline_ns: int
    ) -> ConfigurationGeneration | None:
        """A fresh O(1) observation of the same core Writer, or None (unavailable now).

        The consumer may use its baseline only while the result equals it. ``deadline_ns`` is
        the caller's own budget on the runtime Clock's monotonic scale; no default exists. The
        Writer's own coalesced metadata job (``WriterThread.observe_configuration``) answers:
        None at once behind any queued or running write job, on the Writer thread, after
        close or once the one job already started; never a queue behind finance. The captured
        owner, lifetime token and Clock are checked again before a mark is returned.
        """
        if type(baseline) is not ConfigurationGeneration:
            raise TypeError("CONFIGURATION_BASELINE_REQUIRED")
        _require_off_loop("STORE_METADATA_WAIT_ON_EVENT_LOOP_REFUSED")
        with self._lifetime:
            owner, token, clock = self._core, self._generation, self.clock
            if self._closed or owner is None or token is None:
                return None
            if baseline.lifetime is not token:
                raise ValueError("CONFIGURATION_BASELINE_FOREIGN")
            if owner.clock is not clock:
                return None
        mark = owner.observe_configuration(deadline_ns)
        if mark is None or not self._generation_current(owner, token, clock):
            return None
        data_version, schema_version, schema_epoch, config_epoch = mark
        return ConfigurationGeneration(
            lifetime=token,
            data_version=data_version,
            schema_version=schema_version,
            schema_epoch=schema_epoch,
            config_epoch=config_epoch,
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
            if self._closed or self._core is not None or self._existing_core_opening is not None:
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

    def open_existing_core(
        self,
        settings: DatabaseSettings,
        *,
        wait_for_dead_holder: bool,
        check: Callable[[], None],
        deadline_ns: int,
        snapshot_directory: Path | None = None,
        snapshot_owner_uid: int | None = None,
    ) -> SchemaFact:
        """Normal startup: one retained existing Core opening, with the caller's fixed budget."""
        checked = _settings(settings, "core.db")
        if wait_for_dead_holder is not True:
            raise ValueError("WRITER_RECOVERY_WAIT_REQUIRED")
        if type(deadline_ns) is not int:
            raise ValueError("EXISTING_CORE_STARTUP_CONTEXT_REQUIRED")
        _require_off_loop("EXISTING_CORE_OPEN_ON_EVENT_LOOP_REFUSED")
        # Serialize only admission with legacy openers; no constructor or I/O under either lock.
        with self._lock, self._lifetime:
            if self._closed or self._core is not None or self._existing_core_opening is not None:
                raise WriterClosedError("EXECUTION_STORE_ALREADY_OPEN_OR_CLOSED")
            opening = self._existing_core_opening = _CoreOpening()

        current = self._existing_core_check(opening, check, deadline_ns)

        owner: WriterThread | None = None
        try:
            current()
            owner = WriterThread.prepare_existing_core(
                checked,
                self.clock,
                store_factory=self._make_store,
                deadline_ns=deadline_ns,
                snapshot_directory=snapshot_directory,
                snapshot_owner_uid=snapshot_owner_uid,
                cancellation=opening.cancelled,
            )
            with self._lifetime:
                opening.owner = owner
            owner.start_existing_core(check=current)

            fact = owner.call(
                lambda writer: self._record_existing_core_startup(writer, current, deadline_ns)
            )
            with self._lifetime:
                opening.fact = fact
            current()
            self._publish_existing_core(opening, owner)
        except BaseException as primary:
            self._retire_failed_core_opening(opening, owner, primary)
            raise
        else:
            return fact
        finally:
            # Includes the real late result and all native cleanup before close may dispose.
            opening.done.set()

    def _existing_core_check(
        self, opening: _CoreOpening, check: Callable[[], None], deadline_ns: int
    ) -> Callable[[], None]:
        def current() -> None:
            check()
            with self._lifetime:
                revoked = self._closed or self._existing_core_opening is not opening
            if revoked or opening.cancelled.is_set():
                raise WriterClosedError("EXISTING_CORE_OPEN_REVOKED")
            now = self.clock.monotonic_ns()
            if type(now) is not int or now < 0 or now >= deadline_ns:
                raise TimeoutError("EXISTING_CORE_OPEN_DEADLINE_EXPIRED")

        return current

    def _record_existing_core_startup(
        self, writer: WriterConnection, check: Callable[[], None], deadline_ns: int
    ) -> SchemaFact:
        with writer.existing_core_startup(check, deadline_ns=deadline_ns):
            record = self._grade()
            check()
            # The original FULL transaction and audit append keep the same row contract.
            with writer.transaction():
                AuditLog(writer, self.clock).append_pending(
                    "SQLITE_STARTUP_GRADE",
                    record.to_audit_payload(),
                    AuditContext("SYSTEM", "execution.store.startup", RiskBook.LIVE),
                )
                check()
            fact = observe_schema(writer, self.clock)
            if fact is None:
                raise StoreError(StoreRefusal.DATABASE_MISSING, "existing Core schema lost")
            return fact

    def _publish_existing_core(self, opening: _CoreOpening, owner: WriterThread) -> None:
        with self._lifetime:
            if self._closed or self._existing_core_opening is not opening:
                raise WriterClosedError("EXISTING_CORE_OPEN_REVOKED")
            self._core = owner
            self._generation = object()

    def _retire_failed_core_opening(
        self, opening: _CoreOpening, owner: WriterThread | None, primary: BaseException
    ) -> None:
        with self._lifetime:
            opening.failure = primary
        if owner is not None:
            try:
                owner.close()
            except BaseException as cleanup:
                with self._lifetime:
                    opening.cleanup_error = cleanup
                    if owner.existing_core_debt:
                        opening.retirement_failure = cleanup
                    else:
                        self._store = None
                if cleanup is not primary:
                    raise primary from cleanup
            else:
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

    def schema_read_context(
        self,
    ) -> tuple[Clock, WriterThread, MarketSchemaOwner | None, object, int] | None:
        """Current resource lifetime; no file, Writer job or authority is created."""
        with self._lifetime:
            core, token = self._core, self._generation
            budget = self.journal_timeout_ms
            if (
                self._closed
                or core is None
                or core.closed
                or core.clock is not self.clock
                or token is None
                or type(budget) is not int
                or budget <= 0
            ):
                return None
            market = self._market
            if market is not None and market.clock is not self.clock:
                return None
            return self.clock, core, market, token, budget

    async def read_core_schema(self, *, deadline_ns: int) -> SchemaFact | None:
        """Read the actual core.db in the existing asynchronous read-only worker.

        One caller deadline bounds the result. Cancellation retains the original
        ReaderThread work under its Writer lifetime until normal close joins it.
        """
        context = self.schema_read_context()
        if context is None:
            return None
        clock, owner, market, generation, budget = context
        started = clock.monotonic_ns()
        if (
            type(started) is not int
            or started < 0
            or type(deadline_ns) is not int
            or not started < deadline_ns <= started + budget * NS_PER_MS
            or deadline_ns - started < NS_PER_MS
        ):
            return None
        remaining_ms = (deadline_ns - started) // NS_PER_MS
        last = started

        def current() -> None:
            nonlocal last
            observed = self.schema_read_context()
            now = clock.monotonic_ns()
            if (
                observed is None
                or observed[0] is not clock
                or observed[1] is not owner
                or observed[2] is not market
                or observed[3] is not generation
                or observed[4] != budget
                or type(now) is not int
                or not last <= now < deadline_ns
            ):
                raise TimeoutError("SCHEMA_READ_CONTEXT_REVOKED")
            last = now

        def capture(reader: ReaderConnection, check: Callable[[], None]) -> SchemaFact | None:
            check()
            current()
            fact = observe_schema(reader, clock)
            check()
            current()
            return fact

        result = await owner.read_snapshot(capture, timeout_ms=remaining_ms)
        current()
        return result if type(result) is SchemaFact and result.database_name == "core.db" else None

    def paper_schema_fact(self) -> SchemaFact | None:
        with self._lock:
            self._core_owner()
            return None if self._paper is None else self._paper.schema_fact()

    def open_market_schema(
        self, settings: DatabaseSettings, *, wait_for_dead_holder: bool
    ) -> SchemaFact:
        """Explicit S1 metadata startup; a getter never provisions or opens this lifetime."""
        checked = validate_market_settings(settings)
        if wait_for_dead_holder is not True:
            raise ValueError("MARKET_RECOVERY_WAIT_REQUIRED")
        with self._lock:
            core = self._core_owner()
            if checked.path.parent != core.settings.path.parent:
                raise ValueError("MARKET_DATABASE_HOME_REFUSED")
            if self._market is not None:
                if self._market.settings != checked:
                    raise ValueError("MARKET_DATABASE_LIFETIME_CHANGED")
                observed = self._market.schema_fact()
                if observed is None:
                    raise WriterClosedError("MARKET_SCHEMA_UNAVAILABLE")
                return observed
            owner = MarketSchemaOwner(checked, self.clock, wait_timeout_ms=self.journal_timeout_ms)
            with self._lifetime:
                self._market = owner
            try:
                return owner.open(wait_for_dead_holder=True)
            except BaseException as primary:
                try:
                    owner.close()
                except BaseException as cleanup:
                    with self._lifetime:
                        self._market_retirement_failure = cleanup
                    if cleanup is primary:
                        raise
                    raise primary from cleanup
                else:
                    with self._lifetime:
                        self._market = None
                raise

    def market_schema_fact(self) -> SchemaFact | None:
        with self._lock:
            self._core_owner()
            return None if self._market is None else self._market.schema_fact()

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
        with self._lifetime:
            opening = self._existing_core_opening
        if opening is None:
            # Confirm under the new opening's admission lock. Otherwise close
            # could miss a ticket installed immediately after its first snapshot.
            with self._lock:
                with self._lifetime:
                    opening = self._existing_core_opening
                if opening is None:
                    self._close_legacy()
                    return
        # Existing-Core revocation precedes waiting on any legacy admission.
        self._close_existing_core(opening)

    def _close_legacy(self) -> None:
        with self._lock:
            with self._lifetime:
                if self._closed:
                    if self._close_failure is not None:
                        raise self._close_failure
                    return
                # Revoke jobs before any native owner wait, retaining actual cleanup debt.
                self._closed = True
            failures = _MarketCloseFailures()
            for name in ("_paper", "_market", "_core"):
                owner = getattr(self, name)
                if owner is None:
                    continue
                if name == "_market" and self._market_retirement_failure is not None:
                    failures.record("prior market retirement debt", self._market_retirement_failure)
                    continue
                attempt = failures.capture("execution Store " + name)
                with attempt:
                    owner.close()
                if attempt.error is None:
                    with self._lifetime:
                        setattr(self, name, None)
            with self._lifetime:
                if self._core is None:
                    self._store = None
                self._generation = None
                self._close_failure = failures.primary
            failures.finish()

    def _refuse_existing_core_self_join(self, opening: _CoreOpening) -> None:
        with self._lifetime:
            native_owners = (opening.owner, self._core, self._paper)
            market = self._market
            own_opening = not opening.done.is_set() and opening.caller_thread == get_ident()
        if own_opening:
            raise WriterClosedError("CANNOT_JOIN_OWN_CORE_OPENING")
        if any(owner is not None and owner.owns_current_thread() for owner in native_owners):
            raise WriterClosedError("CANNOT_JOIN_OWN_WRITER")
        if market is not None and market._owner == get_ident():  # noqa: SLF001 -- Preserve the original Market native-worker self-join refusal before any coalesced wait.
            raise WriterClosedError("CANNOT_JOIN_OWN_MARKET")

    def _close_existing_core(self, opening: _CoreOpening) -> None:
        self._refuse_existing_core_self_join(opening)
        with self._lifetime:
            closing = self._existing_core_close
            first = closing is None
            if closing is None:
                closing = self._existing_core_close = Future()
                self._closed = True
                opening.cancelled.set()
        if not first:
            closing.result()
            return
        failures = _MarketCloseFailures()
        try:
            opening.done.wait()
            if opening.retirement_failure is not None:
                failures.record("existing Core opening retirement debt", opening.retirement_failure)
            # An already-admitted legacy PAPER/Market opener may still own _lock.
            # Join that admission, snapshot its actual owners, then release before all I/O.
            with self._lock, self._lifetime:
                owners = tuple(
                    (name, getattr(self, name)) for name in ("_paper", "_market", "_core")
                )
            for name, owner in owners:
                if owner is None:
                    continue
                if name == "_market" and self._market_retirement_failure is not None:
                    failures.record("prior market retirement debt", self._market_retirement_failure)
                    continue
                attempt = failures.capture("execution Store " + name)
                with attempt:
                    owner.close()
                if attempt.error is None:
                    with self._lifetime:
                        setattr(self, name, None)
            with self._lifetime:
                if self._core is None and opening.retirement_failure is None:
                    self._store = None
                self._generation = None
                self._close_failure = failures.primary
            failures.finish()
        except BaseException as error:
            with self._lifetime:
                self._close_failure = error
            closing.set_exception(error)
            raise
        else:
            closing.set_result(None)


# SHIM-UNTIL-S17: paper_configuration and paper_financial_source still import these operations.
_PAPER_PROFILE_STARTUP_CALL = ExecutionStoreRuntime.startup_call
_PAPER_PROFILE_CONFIGURATION_GENERATION = ExecutionStoreRuntime.configuration_generation
_PAPER_PROFILE_OBSERVE_CONFIGURATION = ExecutionStoreRuntime.observe_configuration
_NATIVE_FLAT_GENERATION_CURRENT = ExecutionStoreRuntime._generation_current  # noqa: SLF001
