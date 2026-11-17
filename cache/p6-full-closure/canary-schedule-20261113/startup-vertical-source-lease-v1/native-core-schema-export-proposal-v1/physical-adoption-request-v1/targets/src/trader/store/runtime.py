"""Execution Store composition for the Core service's existing StorePort.

This owns real E4 writers and repositories, not SQLite handles or admission
capabilities. The service supplies validated file settings and its registered
journal wait budget. Opening Core does not pretend that paper or market opened.
"""

from __future__ import annotations

import asyncio
import sqlite3
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from threading import RLock
from types import FunctionType, MethodType
from typing import TYPE_CHECKING

from trader import risk as _store_risk_parent
from trader.store import Store
from trader.store import migrate as schema_migrate
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.errors import StoreError, StoreRefusal
from trader.store.journal_db import DbJournal
from trader.store.market_schema import MarketSchemaOwner, validate_market_settings
from trader.store.market_schema import _Failures as _MarketCloseFailures
from trader.store.migrate import SchemaFact, observe_schema
from trader.store.reader_thread import ReaderThread
from trader.store.repos.amendments import AmendmentRepository
from trader.store.repos.events import Outbox
from trader.store.repos.execution import IntentRepository
from trader.store.repos.paper import PaperRepository
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.repos.reconciliation import ReconciliationRepository
from trader.store.repos.risk import RiskAuditSink, SqlRiskStore
from trader.store.settings import DatabaseSettings, SynchronousMode
from trader.store.writer_thread import (
    _NATIVE_STORE_WRITER_HEALTH,
    _NATIVE_STORE_WRITER_HEALTH_DEFINITION,
    WriterClosedError,
    WriterThread,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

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


type NativeStoreHealth = tuple[
    Clock,
    WriterThread,
    tuple[bool | None, bool | None],
    WriterThread | None,
    tuple[bool | None, bool | None] | None,
]
_LIFETIME_LOCK_TYPE = type(RLock())


class ExecutionStoreRuntime:
    """One lifetime for the actual durable execution ports of this Core process.

    open_writer/grade/close structurally implement the existing service StorePort.
    Core startup returns an observed checksum-bearing schema fact. An unopened
    paper file and the unsupported market migration remain None, never version 0.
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

    def _core_owner(self) -> WriterThread:
        if self._closed or self._core is None:
            raise WriterClosedError("EXECUTION_STORE_NOT_OPEN")
        return self._core

    def health_snapshot(self) -> NativeStoreHealth | None:  # noqa: PLR0911 -- Keep each original-owner refusal ahead of the scalar observation.
        """Short lifetime metadata only: no Writer call, SQL, queue or future wait."""
        if type(self) is not ExecutionStoreRuntime:
            return None
        original, code, globals_ = _NATIVE_STORE_WRITER_HEALTH_DEFINITION
        if (
            _NATIVE_STORE_WRITER_HEALTH is not original
            or original.__code__ is not code
            or original.__globals__ is not globals_
        ):
            return None
        namespace = object.__getattribute__(self, "__dict__")
        lock = namespace.get("_lifetime")
        if type(lock) is not _LIFETIME_LOCK_TYPE:
            return None
        with lock:
            core, paper = namespace.get("_core"), namespace.get("_paper")
            clock = namespace.get("clock")
            if namespace.get("_closed") is not False or type(core) is not WriterThread:
                return None
            original = object.__getattribute__(core, "__dict__")
            if original.get("clock") is not clock or original.get("_closed") is not False:
                return None
            if paper is not None:
                if type(paper) is not WriterThread:
                    return None
                other = object.__getattribute__(paper, "__dict__")
                if other.get("clock") is not clock or other.get("_closed") is not False:
                    return None
            core_health = _NATIVE_STORE_WRITER_HEALTH(core)
            paper_health = None if paper is None else _NATIVE_STORE_WRITER_HEALTH(paper)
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

    def schema_read_context(
        self,
    ) -> tuple[Clock, WriterThread, MarketSchemaOwner | None, object, int] | None:
        """Current same-runtime read DATA; no open, Writer job or authority is created."""
        if type(self) is not ExecutionStoreRuntime:
            return None
        with self._lifetime:
            core, token = self._core, self._generation
            budget = self.journal_timeout_ms
            if (
                self._closed
                or type(core) is not WriterThread
                or core.closed
                or core.clock is not self.clock
                or token is None
                or type(budget) is not int
                or budget <= 0
            ):
                return None
            market = self._market
            if market is not None and (
                type(market) is not MarketSchemaOwner or market.clock is not self.clock
            ):
                return None
            return self.clock, core, market, token, budget

    async def read_core_schema(self, *, deadline_ns: int) -> SchemaFact | None:
        """Observe core.db through the existing async, read-only ReaderThread.

        The trusted service supplies its one result deadline. The original reader
        has a relative worker timeout; caller cancellation leaves that worker
        owned by the same Writer/Reader lifetime until original close joins it.
        """
        if _RELEASE_SCHEMA_READER_TABLE is not _RELEASE_SCHEMA_READER_ORIGIN:
            return None
        proof = _RELEASE_READER_CHECK_ORIGIN
        if (
            _RELEASE_READER_CHECK is not proof
            or _release_reader_current is not proof[0]
            or proof[0].__code__ is not proof[1]
            or proof[0].__globals__ is not proof[2]
            or proof[0].__closure__ is not proof[3]
            or not proof[0]()
        ):
            return None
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
            proof = _RELEASE_READER_CHECK_ORIGIN
            if (
                _RELEASE_READER_CHECK is not proof
                or _release_reader_current is not proof[0]
                or proof[0].__code__ is not proof[1]
                or proof[0].__globals__ is not proof[2]
                or proof[0].__closure__ is not proof[3]
                or not proof[0]()
            ):
                raise TimeoutError("SCHEMA_READER_DEFINITION_CHANGED")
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
            if observe_schema is not _RELEASE_SCHEMA_OBSERVER:
                raise TimeoutError("SCHEMA_OBSERVER_CHANGED")
            fact = observe_schema(reader, clock)
            check()
            current()
            return fact

        result = await WriterThread.read_snapshot(owner, capture, timeout_ms=remaining_ms)
        proof = _RELEASE_READER_CHECK_ORIGIN
        if (
            _RELEASE_READER_CHECK is not proof
            or _release_reader_current is not proof[0]
            or proof[0].__code__ is not proof[1]
            or proof[0].__globals__ is not proof[2]
            or proof[0].__closure__ is not proof[3]
            or not proof[0]()
        ):
            return None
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


# Original operations frozen at defining-module completion for native PAPER profile DATA.
# No constructor, read, dispatch or authority is created by these references.
_PAPER_PROFILE_STARTUP_CALL = ExecutionStoreRuntime.startup_call
_PAPER_PROFILE_CONFIGURATION_GENERATION = ExecutionStoreRuntime.configuration_generation
_PAPER_PROFILE_OBSERVE_CONFIGURATION = ExecutionStoreRuntime.observe_configuration
_NATIVE_FLAT_GENERATION_CURRENT = ExecutionStoreRuntime._generation_current  # noqa: SLF001


class _PaperServiceProviderDeclaration(tuple[object, ...]):
    """One of four fixed defining completions; no instance or permission."""

    __slots__ = ()


def _make_paper_service_provider_completions() -> tuple[  # noqa: C901, PLR0915 -- Four fixed zero-argument defining completions share one private issued-origin boundary; no caller registration.
    Callable[[], _PaperServiceProviderDeclaration],
    Callable[[], _PaperServiceProviderDeclaration],
    Callable[[], _PaperServiceProviderDeclaration],
    Callable[[], _PaperServiceProviderDeclaration],
    Callable[[_PaperServiceProviderDeclaration], None],
]:
    import sys  # noqa: PLC0415 -- Defining completion after every original Store definition.
    from types import FunctionType, GetSetDescriptorType, MemberDescriptorType, ModuleType  # noqa: PLC0415
    from typing import Any, cast  # noqa: PLC0415 -- Fixed metadata only, not input validation or a new grant.

    native_type, native_tuple, native_vars, native_len, native_zip = type, tuple, vars, len, zip
    native_any, native_method, native_range = any, MethodType, range
    declaration_kind = _PaperServiceProviderDeclaration
    completed: dict[str, _PaperServiceProviderDeclaration] = {}

    def function_role(operation: object) -> tuple[object, ...]:
        if native_type(operation) is not FunctionType or operation.__class__ is not FunctionType:
            raise ValueError("PAPER_SERVICE_PROVIDER_OPERATION_CHANGED")
        cells = operation.__closure__
        return (
            operation,
            operation.__code__,
            operation.__globals__,
            cells,
            native_tuple(cell.cell_contents for cell in cells or ()),
        )

    absent = object()

    def class_image(owner_kind: type, fields: tuple[str, ...]) -> tuple[object, ...]:
        names = (
            "__dict__",
            "__getattribute__",
            "__getattr__",
            "__new__",
            "__setattr__",
            "__delattr__",
            *fields,
        )
        return (
            owner_kind,
            owner_kind.__mro__,
            native_tuple((name, native_vars(owner_kind).get(name, absent)) for name in names),
        )

    def current_image(image: tuple[object, ...]) -> None:
        owner_kind, mro, raw_slots = image
        if (
            native_type(owner_kind) is not native_type or owner_kind.__class__ is not type
        ) or owner_kind.__mro__ != mro:
            raise ValueError("PAPER_SERVICE_PROVIDER_DEFINITION_CHANGED")
        namespace = native_vars(owner_kind)
        if native_type(raw_slots) is not native_tuple or raw_slots.__class__ is not tuple:
            raise ValueError("PAPER_SERVICE_PROVIDER_DEFINITION_CHANGED")
        slots = cast("tuple[tuple[str, object], ...]", raw_slots)
        if native_any(namespace.get(name, absent) is not original for name, original in slots):
            raise ValueError("PAPER_SERVICE_PROVIDER_DEFINITION_CHANGED")

    def current_function(role: tuple[object, ...]) -> None:
        operation, code, namespace, cells, raw_values = role
        values = cast("tuple[object, ...]", raw_values)
        if (
            (native_type(operation) is not FunctionType or operation.__class__ is not FunctionType)
            or operation.__code__ is not code
            or operation.__globals__ is not namespace
            or operation.__closure__ is not cells
            or native_len(operation.__closure__ or ()) != native_len(values)
            or native_any(
                cell.cell_contents is not value
                for cell, value in native_zip(operation.__closure__ or (), values, strict=True)
            )
        ):
            raise ValueError("PAPER_SERVICE_PROVIDER_OPERATION_CHANGED")

    def canonical(declaration: _PaperServiceProviderDeclaration) -> None:
        width = native_len(
            ("tag", "namespace", "exported", "image", "definitions", "operations", "checker")
        )
        if (
            native_type(declaration) is not declaration_kind
            or native_tuple.__len__(declaration) != width
        ):
            raise ValueError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
        tag, raw_namespace, exported, raw_image, raw_definitions, raw_operations, _checker = (
            native_tuple.__getitem__(declaration, index) for index in native_range(width)
        )
        if (
            (native_type(tag) is not str or tag.__class__ is not str)
            or completed.get(tag) is not declaration
            or (native_type(raw_namespace) is not dict or raw_namespace.__class__ is not dict)
            or raw_namespace.get(exported) is not declaration
        ):
            raise ValueError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
        namespace = cast("dict[str, Any]", raw_namespace)
        image = cast("tuple[Any, ...]", raw_image)
        definitions = cast("tuple[tuple[object, ...], ...]", raw_definitions)
        operations = cast("tuple[tuple[str, tuple[object, ...]], ...]", raw_operations)
        current_image(image)
        owner_kind = image[0]
        if namespace.get(owner_kind.__name__) is not owner_kind:
            raise ValueError("PAPER_SERVICE_PROVIDER_DEFINITION_CHANGED")
        for role in (*definitions, *(role for _name, role in operations)):
            current_function(role)

    def complete(
        tag: str,
        namespace: dict[str, object],
        exported: str,
        image: tuple[object, ...],
        definitions: tuple[tuple[object, ...], ...],
        operations: tuple[tuple[str, tuple[object, ...]], ...],
    ) -> _PaperServiceProviderDeclaration:
        if tag in completed or exported in namespace:
            raise ValueError("PAPER_SERVICE_PROVIDER_ALREADY_COMPLETED")
        declaration = native_tuple.__new__(
            declaration_kind,
            (
                tag,
                namespace,
                exported,
                image,
                (*definitions, function_role(current_image), function_role(current_function)),
                operations,
                function_role(canonical),
            ),
        )
        completed[tag] = declaration
        return declaration

    # Defined by the SAME completed provider owner, before Runtime imports its constructor.
    store_kind = ExecutionStoreRuntime
    store_storage = native_vars(store_kind)["__dict__"]
    original_repository = native_vars(store_kind)["open_paper_repository"]
    original_repository_role = function_role(original_repository)
    constructor_defaults = original_repository.__kwdefaults__
    constructor_keywords = native_tuple((constructor_defaults or {}).items())

    def collector_for_engine(engine: object) -> object:
        # Only this original owner's issued row may select the actual Service bridge.
        declaration = completed.get("STORE")
        if declaration is None:
            raise ValueError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
        canonical(declaration)
        bridge_declaration = completed.get("SERVICE_BRIDGE")
        if bridge_declaration is None:
            return None
        canonical(bridge_declaration)
        operations = native_tuple.__getitem__(bridge_declaration, 5)
        if native_type(operations) is not native_tuple or operations.__class__ is not tuple:
            raise ValueError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
        require_bridge = (role[0] for name, role in operations if name == "require").__next__()
        service_operations = require_bridge(bridge_declaration)
        service_home = service_operations.constructor.__globals__
        return service_home["_native_inputs_for_engine"](engine)

    collector_role = (
        collector_for_engine,
        collector_for_engine.__code__,
        collector_for_engine.__globals__,
        collector_for_engine.__closure__,
        native_tuple(cell.cell_contents for cell in collector_for_engine.__closure__ or ()),
        collector_for_engine.__defaults__,
        collector_for_engine.__kwdefaults__,
    )

    def open_repository(
        owner: ExecutionStoreRuntime,
        *,
        financial_policy: PaperFinancialPolicy | None = None,
        financial_source: PaperFinancialSource | None = None,
    ) -> PaperRepository:
        declaration = completed.get("STORE")
        if declaration is None:
            raise ValueError("PAPER_SERVICE_PROVIDER_COMPLETION_REQUIRED")
        canonical(declaration)
        current_function(original_repository_role)
        if (
            original_repository.__defaults__ is not None
            or original_repository.__kwdefaults__ is not constructor_defaults
            or native_len(original_repository.__kwdefaults__ or {})
            != native_len(constructor_keywords)
            or native_any(
                (original_repository.__kwdefaults__ or {}).get(name) is not value
                for name, value in constructor_keywords
            )
            or native_type(owner) is not store_kind
        ):
            raise ValueError("PAPER_SERVICE_PROVIDER_OPERATION_CHANGED")
        paper: PaperRepository = original_repository(
            owner, financial_policy=financial_policy, financial_source=financial_source
        )
        canonical(declaration)
        current_function(original_repository_role)
        # Constructor result transport, not a public register/first-use receipt.
        storage = store_storage.__get__(owner, store_kind)
        storage["_paper_input_constructor_origin"] = native_method(
            collector_for_engine, (owner, paper, collector_role, declaration)
        )
        return paper

    native_type.__setattr__(store_kind, "open_paper_repository", open_repository)

    def declare_open() -> _PaperServiceProviderDeclaration:
        owner_kind = ExecutionStoreRuntime
        image = class_image(owner_kind, ("open_paper", "open_paper_repository", "clock"))
        storage = native_vars(owner_kind).get("__dict__")
        original = native_vars(owner_kind).get("open_paper")
        if (
            native_type(storage) is not GetSetDescriptorType
            or storage.__class__ is not GetSetDescriptorType
        ) or (native_type(original) is not FunctionType or original.__class__ is not FunctionType):
            raise ValueError("PAPER_SERVICE_ORIGINAL_STORE_DEFINITION_REQUIRED")

        def fields(declaration: _PaperServiceProviderDeclaration, owner: object) -> object:
            canonical(declaration)
            if native_type(owner) is not owner_kind:
                raise ValueError("PAPER_SERVICE_ORIGINAL_STORE_REQUIRED")
            return storage.__get__(owner, owner_kind)

        def open_paper(
            declaration: _PaperServiceProviderDeclaration,
            owner: object,
            settings: DatabaseSettings,
        ) -> object:
            fields(declaration, owner)
            return original(owner, settings)

        return complete(
            "STORE",
            globals(),
            "_PAPER_SERVICE_OPEN_ORIGINALS",
            image,
            (function_role(original), function_role(open_repository)),
            (
                ("fields", function_role(fields)),
                ("open", function_role(open_paper)),
                ("collector", function_role(collector_for_engine)),
            ),
        )

    def declare_parts() -> _PaperServiceProviderDeclaration:
        module = sys.modules.get("trader.admin.ctl.clock_service")
        if native_type(module) is not ModuleType or module.__class__ is not ModuleType:
            raise ValueError("PAPER_SERVICE_CLOCK_DEFINING_MODULE_REQUIRED")
        namespace = native_vars(module)
        owner_kind = namespace.get("BinanceNativeClockParts")
        if native_type(owner_kind) is not native_type or owner_kind.__class__ is not type:
            raise ValueError("PAPER_SERVICE_ORIGINAL_PARTS_DEFINITION_REQUIRED")
        image = class_image(
            owner_kind,
            (
                "__init__",
                "clock_config",
                "_settings",
                "_clock",
                "_transport",
                "_budgets",
                "_cell",
                "_provider",
                "_client",
                "_handler",
            ),
        )
        storage = native_vars(owner_kind).get("__dict__")
        constructor, configuration = (
            native_vars(owner_kind).get(name) for name in ("__init__", "clock_config")
        )
        if (
            (
                native_type(storage) is not GetSetDescriptorType
                or storage.__class__ is not GetSetDescriptorType
            )
            or (
                native_type(constructor) is not FunctionType
                or constructor.__class__ is not FunctionType
            )
            or (
                native_type(configuration) is not property
                or configuration.__class__ is not property
            )
            or (
                native_type(configuration.fget) is not FunctionType
                or configuration.fget.__class__ is not FunctionType
            )
        ):
            raise ValueError("PAPER_SERVICE_ORIGINAL_PARTS_DEFINITION_REQUIRED")
        getter = configuration.fget

        def parts(declaration: _PaperServiceProviderDeclaration, owner: object) -> object:
            canonical(declaration)
            if native_type(owner) is not owner_kind:
                raise ValueError("PAPER_SERVICE_ORIGINAL_PARTS_REQUIRED")
            return getter(owner), storage.__get__(owner, owner_kind)

        def construct(
            declaration: _PaperServiceProviderDeclaration,
            *,
            settings: object,
            transport: object,
            clock: object,
            budgets: object,
        ) -> object:
            canonical(declaration)
            return owner_kind(settings=settings, transport=transport, clock=clock, budgets=budgets)

        return complete(
            "PARTS",
            namespace,
            "_PAPER_SERVICE_PARTS_ORIGINALS",
            image,
            (function_role(constructor), function_role(getter)),
            (("parts", function_role(parts)), ("construct", function_role(construct))),
        )

    def declare_wiring() -> _PaperServiceProviderDeclaration:  # noqa: C901 -- Preserve original fixed completion and add its native DATA holder/slot fence.
        module = sys.modules.get("trader.admin.ctl.market_real_wiring")
        if native_type(module) is not ModuleType or module.__class__ is not ModuleType:
            raise ValueError("PAPER_SERVICE_WIRING_DEFINING_MODULE_REQUIRED")
        namespace = native_vars(module)
        owner_kind = namespace.get("BinanceMarketWiring")
        if native_type(owner_kind) is not native_type or owner_kind.__class__ is not type:
            raise ValueError("PAPER_SERVICE_ORIGINAL_WIRING_DEFINITION_REQUIRED")
        image = class_image(
            owner_kind,
            (
                "paper_runtime",
                "_read",
                "_config",
                "_stream_origins",
                "_allow_plaintext_loopback",
            ),
        )
        storage, original = (
            native_vars(owner_kind).get(name) for name in ("__dict__", "paper_runtime")
        )
        if (
            native_type(storage) is not GetSetDescriptorType
            or storage.__class__ is not GetSetDescriptorType
        ) or (native_type(original) is not FunctionType or original.__class__ is not FunctionType):
            raise ValueError("PAPER_SERVICE_ORIGINAL_WIRING_DEFINITION_REQUIRED")
        generator = native_vars(original).get("__wrapped__")
        if (
            native_type(generator) is not FunctionType or generator.__class__ is not FunctionType
        ) or not native_any(cell.cell_contents is generator for cell in original.__closure__ or ()):
            raise ValueError("PAPER_SERVICE_ORIGINAL_MARKET_GENERATOR_REQUIRED")

        runtime_module = sys.modules.get("trader.admin.ctl.market_wiring")
        if (
            native_type(runtime_module) is not ModuleType
            or runtime_module.__class__ is not ModuleType
        ):
            raise ValueError("PAPER_SERVICE_MARKET_RUNTIME_DEFINING_MODULE_REQUIRED")
        runtime_namespace = native_vars(runtime_module)
        runtime_kind = runtime_namespace.get("MarketRuntime")
        if native_type(runtime_kind) is not native_type or runtime_kind.__class__ is not type:
            raise ValueError("PAPER_SERVICE_ORIGINAL_MARKET_RUNTIME_REQUIRED")
        runtime_image = class_image(
            runtime_kind,
            (
                "__init__",
                "__slots__",
                "hub",
                "rest",
                "clock",
                "waiter",
                "policy",
                "exchange_time",
                "native_source",
            ),
        )
        native_slot = native_vars(runtime_kind).get("native_source")
        if (
            (
                native_type(native_slot) is not MemberDescriptorType
                or native_slot.__class__ is not MemberDescriptorType
            )
            or native_slot.__objclass__ is not runtime_kind
            or native_slot.__name__ != "native_source"
        ):
            raise ValueError("PAPER_SERVICE_ORIGINAL_NATIVE_SOURCE_SLOT_REQUIRED")

        def native_source(declaration: _PaperServiceProviderDeclaration, owner: object) -> object:
            canonical(declaration)
            if (
                sys.modules.get("trader.admin.ctl.market_wiring") is not runtime_module
                or runtime_namespace.get("MarketRuntime") is not runtime_kind
                or native_type(owner) is not runtime_kind
            ):
                raise ValueError("PAPER_SERVICE_ORIGINAL_MARKET_RUNTIME_REQUIRED")
            current_image(runtime_image)  # Original holder/slot before any descriptor execution.
            try:
                source = native_slot.__get__(owner, runtime_kind)
            except AttributeError as error:
                raise ValueError("PAPER_SERVICE_NATIVE_SOURCE_SLOT_UNINITIALIZED") from error
            if source is None:
                raise ValueError("PAPER_SERVICE_ACTUAL_NATIVE_SOURCE_REQUIRED")
            return source

        def fields(declaration: _PaperServiceProviderDeclaration, owner: object) -> object:
            canonical(declaration)
            if native_type(owner) is not owner_kind:
                raise ValueError("PAPER_SERVICE_ORIGINAL_WIRING_REQUIRED")
            return storage.__get__(owner, owner_kind)

        def market(
            declaration: _PaperServiceProviderDeclaration, owner: object, bundle: object
        ) -> object:
            fields(declaration, owner)
            return original(owner, bundle)

        return complete(
            "WIRING",
            namespace,
            "_PAPER_SERVICE_WIRING_ORIGINALS",
            image,
            (function_role(original), function_role(generator)),
            (
                ("fields", function_role(fields)),
                ("market", function_role(market)),
                ("native_source", function_role(native_source)),
            ),
        )

    def declare_service_bridge() -> _PaperServiceProviderDeclaration:
        module = sys.modules.get("trader.admin.ctl.paper_clock_binding")
        if native_type(module) is not ModuleType or module.__class__ is not ModuleType:
            raise ValueError("PAPER_SERVICE_BRIDGE_DEFINING_MODULE_REQUIRED")
        namespace = native_vars(module)
        owner_kind = namespace.get("_PaperServiceCompletionBridge")
        bridge = namespace.get("_require_paper_service_completion")
        declaring = namespace.get("_DECLARE_NATIVE_PAPER_SERVICE_COMPLETION")
        if (
            (native_type(owner_kind) is not native_type or owner_kind.__class__ is not type)
            or (native_type(bridge) is not FunctionType or bridge.__class__ is not FunctionType)
            or (
                native_type(declaring) is not FunctionType
                or declaring.__class__ is not FunctionType
            )
        ):
            raise ValueError("PAPER_SERVICE_ORIGINAL_BRIDGE_REQUIRED")

        def current(declaration: _PaperServiceProviderDeclaration) -> None:
            canonical(declaration)
            if (
                namespace.get("_require_paper_service_completion") is not bridge
                or namespace.get("_DECLARE_NATIVE_PAPER_SERVICE_COMPLETION") is not declaring
            ):
                raise ValueError("PAPER_SERVICE_ORIGINAL_BRIDGE_REQUIRED")

        def require(declaration: _PaperServiceProviderDeclaration) -> object:
            current(declaration)
            return bridge()

        def declare(declaration: _PaperServiceProviderDeclaration) -> None:
            current(declaration)
            declaring()

        return complete(
            "SERVICE_BRIDGE",
            namespace,
            "_PAPER_SERVICE_BRIDGE_ORIGINALS",
            class_image(owner_kind, ()),
            (function_role(bridge), function_role(declaring), function_role(current)),
            (("require", function_role(require)), ("declare", function_role(declare))),
        )

    return declare_open, declare_parts, declare_wiring, declare_service_bridge, canonical


(
    _DECLARE_PAPER_SERVICE_OPEN,
    _DECLARE_PAPER_SERVICE_PARTS,
    _DECLARE_PAPER_SERVICE_WIRING,
    _DECLARE_PAPER_SERVICE_BRIDGE,
    _PAPER_SERVICE_PROVIDER_CANONICAL,
) = _make_paper_service_provider_completions()
_PAPER_SERVICE_OPEN_ORIGINALS = _DECLARE_PAPER_SERVICE_OPEN()
_NATIVE_OPERATING_STORE_HEALTH = ExecutionStoreRuntime.health_snapshot
_NATIVE_OPERATING_STORE_HEALTH_DEFINITION = (
    _NATIVE_OPERATING_STORE_HEALTH,
    _NATIVE_OPERATING_STORE_HEALTH.__code__,
    _NATIVE_OPERATING_STORE_HEALTH.__globals__,
)


# Finite module-completion witnesses for this qualified Core reader path.
# Imported reader definitions are retained here, not claimed as a new defining
# authority export or a whole-heap verifier.
_RELEASE_SCHEMA_READER_TABLE = tuple(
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
        ("WriterThread", WriterThread, "read_snapshot"),
        ("ReaderThread", ReaderThread, "run"),
        ("ReaderThread", ReaderThread, "_work"),
        ("schema_migrate", schema_migrate, "observe_schema"),
    )
    for operation in (vars(kind)[name],)
)
_RELEASE_SCHEMA_READER_ORIGIN = _RELEASE_SCHEMA_READER_TABLE
_RELEASE_SCHEMA_OBSERVER = observe_schema


def _release_reader_current() -> bool:
    table = _RELEASE_SCHEMA_READER_TABLE
    if table is not _RELEASE_SCHEMA_READER_ORIGIN:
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
        for binding, kind, name, operation, code, namespace, cells, values in table
    )


_RELEASE_READER_CHECK = (
    _release_reader_current,
    _release_reader_current.__code__,
    _release_reader_current.__globals__,
    _release_reader_current.__closure__,
)
_RELEASE_READER_CHECK_ORIGIN = _RELEASE_READER_CHECK


# Publish only from this actual defining frame through the EXISTING original parent issuer.
_store_native_type: Callable[[object], type[object]] = ().__class__.__class__
_store_type_of: Callable[[object], type[object]] = _store_native_type
_store_native_tuple: type[tuple[object, ...]] = ().__class__
_store_sys = (lambda: None).__globals__.get("sys")
_store_module_kind = _store_type_of(_store_sys)
if (
    _store_type_of(_store_module_kind) is not _store_native_type
    or _store_module_kind.__name__ != "module"
    or _store_module_kind.__flags__ & (1 << 9)
    or not _store_module_kind.__flags__ & (1 << 8)
    or _store_module_kind.__mro__ != (_store_module_kind, ().__class__.__base__)
    or _store_sys is not sys
    or _store_type_of(_store_sys.__dict__.get("_getframe")) is not [].append.__class__
    or _store_sys.__dict__["_getframe"].__self__ is not _store_sys
    or _store_type_of(_store_modules := _store_sys.__dict__.get("modules")) is not {}.__class__
    or _store_type_of(_store_risk_parent) is not _store_module_kind
    or _store_modules.get("trader.risk") is not _store_risk_parent
    or _store_type_of(_store_native := _store_modules.get("trader.risk.native_paper"))
    is not _store_module_kind
):
    raise RuntimeError("PAPER_INPUTS_STORE_DEFINING_PARENT_REQUIRED")
_store_parent_home = _store_risk_parent.__dict__
_store_parent_metadata = _store_parent_home.get("_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA")
if (
    _store_type_of(_store_parent_metadata) is not _store_native_tuple
    or _store_parent_metadata.__len__()
    != ("module", "home", "kind", "mro", "image", "operations", "helpers").__len__()
    or _store_native.__dict__.get("_NATIVE_OPERATING_EXECUTION_PARENT_METADATA")
    is not _store_parent_metadata
    or _store_parent_metadata[0] is not _store_risk_parent
    or _store_parent_metadata[1] is not _store_parent_home
    or _store_parent_home.get("_NativeOperatingExecutionOrigin") is not _store_parent_metadata[2]
    or _store_type_of(_store_parent_metadata[2]) is not _store_native_type
    or _store_type_of(_store_parent_metadata[3]) is not _store_native_tuple
    or _store_type_of(_store_parent_metadata[4]) is not _store_native_tuple
    or _store_type_of(_store_parent_metadata[6]) is not _store_native_tuple
    or _store_parent_metadata[2].__mro__ != _store_parent_metadata[3]
    or True
    in _store_native_tuple(
        _store_type_of(pair) is not _store_native_tuple
        or pair.__len__() != ("name", "value").__len__()
        or _store_type_of(pair[0]) is not "".__class__
        for pair in _store_parent_metadata[4]
    )
    or True
    in _store_native_tuple(
        _store_parent_metadata[2].__dict__.get(name) is not value
        for name, value in _store_parent_metadata[4]
    )
    or _store_type_of(_store_parent_metadata[5]) is not _store_native_tuple
    or _store_parent_metadata[5].__len__() != ("declare", "require").__len__()
):
    raise RuntimeError("PAPER_INPUTS_STORE_DEFINING_PARENT_REQUIRED")
if True in _store_native_tuple(
    _store_type_of(pair) is not _store_native_tuple
    or pair.__len__() != ("name", "role").__len__()
    or _store_type_of(pair[0]) is not "".__class__
    or _store_type_of(pair[1]) is not _store_native_tuple
    or pair[1].__len__()
    != ("fn", "code", "home", "cells", "values", "defaults", "keywords", "items").__len__()
    for pair in _store_parent_metadata[5]
):
    raise RuntimeError("PAPER_INPUTS_STORE_DEFINING_PARENT_REQUIRED")
for _store_name, _store_role in _store_parent_metadata[5]:
    if _store_parent_home.get(_store_name) is not _store_role[0]:
        raise RuntimeError("PAPER_INPUTS_STORE_DEFINING_PARENT_REQUIRED")
for _store_role in (
    *(_store_pair[1] for _store_pair in _store_parent_metadata[5]),
    *_store_parent_metadata[6],
):
    if (
        _store_type_of(_store_role) is not _store_native_tuple
        or _store_role.__len__()
        != ("fn", "code", "home", "cells", "values", "defaults", "keywords", "items").__len__()
        or _store_type_of(_store_role[0]) is not (lambda: None).__class__
        or _store_role[0].__code__ is not _store_role[1]
        or _store_role[0].__globals__ is not _store_role[2]
        or _store_role[2] is not _store_parent_home
        or _store_role[0].__closure__ is not _store_role[3]
        or _store_type_of(_store_role[4]) is not _store_native_tuple
        or (_store_role[0].__closure__ or ()).__len__() != _store_role[4].__len__()
        or True
        in _store_native_tuple(
            _store_cell.cell_contents is not _store_values.__next__()
            for _store_values in (_store_role[4].__iter__(),)
            for _store_cell in _store_role[0].__closure__ or ()
        )
        or _store_role[0].__defaults__ is not None
        or _store_role[0].__kwdefaults__ is not None
        or _store_role[5] is not None
        or _store_role[6] is not None
        or _store_type_of(_store_role[7]) is not _store_native_tuple
        or _store_role[7].__len__() != 0
    ):
        raise RuntimeError("PAPER_INPUTS_STORE_DEFINING_PARENT_REQUIRED")
_NATIVE_PAPER_INPUT_STORE_ORIGIN = _store_parent_metadata[5][0][1][0]()
