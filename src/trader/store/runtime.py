"""Execution Store composition for the Core service's existing StorePort.

This owns real E4 writers and repositories, not SQLite handles or admission
capabilities. The service supplies validated file settings and its registered
journal wait budget. Opening Core does not pretend that paper or market opened.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from threading import RLock
from typing import TYPE_CHECKING

from trader.store import Store
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.errors import StoreError, StoreRefusal
from trader.store.journal_db import DbJournal
from trader.store.repos.amendments import AmendmentRepository
from trader.store.repos.events import Outbox
from trader.store.repos.execution import IntentRepository
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.repos.reconciliation import ReconciliationRepository
from trader.store.repos.risk import RiskAuditSink, SqlRiskStore
from trader.store.settings import DatabaseSettings, SynchronousMode
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.store.grade import SqliteGradeRecord
    from trader.store.migrate import SchemaFact
    from trader_domain.clock import Clock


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
        self._closed = False
        self._store: Store | None = None
        self._core: WriterThread | None = None
        self._paper: WriterThread | None = None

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
        self._store = Store(self.clock)
        return self._store

    def _grade(self) -> SqliteGradeRecord:
        if self._store is None:
            raise WriterClosedError("EXECUTION_STORE_NOT_OPEN")
        return self._store.grade()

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
                self._core = owner
                retained = True
                return fact
            finally:
                if not retained:
                    owner.close()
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
            if self._closed:
                return
            self._closed = True
            try:
                if self._paper is not None:
                    self._paper.close()
            finally:
                try:
                    if self._core is not None:
                        self._core.close()
                finally:
                    self._paper = self._core = None
                    self._store = None
