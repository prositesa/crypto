"""Actual E16 owners, borrowed Store/EJ lifetime; no startup LIVE/restore/provision.

Closing permanently ends this actual AuthorityState before releasing fallback,
without a durable void or consent burn. Consumers must quiesce before borrowed
Store/EJ owners close; this owner does not close or auto-monitor borrowed owners.
"""

# ruff: noqa: SLF001 -- Pin actual EJ/Store native lifetime; no replacement owner or metadata.
from __future__ import annotations

import os
from threading import RLock
from typing import TYPE_CHECKING

from trader.execution.ejournal import EmergencyJournal
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.control.authority import AuthorityState
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.control_fallback import ControlFallback

if TYPE_CHECKING:
    from trader_domain.clock import Clock


class ControlRuntime:
    """Own only the open-existing fallback and RAM authority; borrow native owners."""

    def __init__(
        self, store: ExecutionStoreRuntime, emergency: EmergencyJournal, clock: Clock | None
    ) -> None:
        if type(store) is not ExecutionStoreRuntime or type(emergency) is not EmergencyJournal:
            raise TypeError("ACTUAL_CONTROL_OWNERS_REQUIRED")
        budget = store.journal_timeout_ms
        if (
            type(budget) is not int
            or budget <= 0
            or clock is None
            or store.clock is not clock
            or emergency.clock is not clock
        ):
            raise ValueError("CONTROL_CLOCK_OR_BUDGET_DIFFERS")
        self._lock, self._closed = RLock(), False
        self._store, self._emergency, self._clock, self._budget = store, emergency, clock, budget
        self._writer = store.core_writer
        if type(self._writer) is not WriterThread or self._writer.clock is not clock:
            raise TypeError("ACTUAL_CORE_WRITER_REQUIRED")
        self._settings = self._writer.settings
        self._directory = emergency._directory
        self._path, self._identity = self._directory.path, self._directory.identity
        self._journal_name = emergency.file_name
        self._authority: AuthorityState | None = None
        self._fallback: ControlFallback | None = None
        retained = False
        try:
            self._fallback = ControlFallback(emergency, timeout_ms=budget)
            self._audit = StoreControlAudit(self._writer, timeout_ms=budget)
            self._check()
            self._authority = AuthorityState(
                audit=self._audit, fallback=self._fallback, clock=clock
            )
            retained = True
        finally:
            if not retained:
                self.close()

    def _check(self) -> None:
        if self._closed:
            raise RuntimeError("CONTROL_RUNTIME_CLOSED")
        if (
            self._store.clock is not self._clock
            or self._emergency.clock is not self._clock
            or self._writer.clock is not self._clock
            or type(self._store.journal_timeout_ms) is not int
            or self._store.journal_timeout_ms != self._budget
        ):
            raise ValueError("CONTROL_OWNER_BINDING_CHANGED")
        if self._store.core_writer is not self._writer or self._writer.settings != self._settings:
            raise ValueError("CONTROL_CORE_OWNER_CHANGED")
        opened = self._writer.call(lambda writer: writer.settings, wait_timeout_ms=self._budget)
        if opened != self._settings or opened.path.name != "core.db":
            raise ValueError("CONTROL_CORE_FILE_CHANGED")
        if (
            self._directory is not self._emergency._directory
            or self._path != self._directory.path
            or self._identity != self._directory.identity
            or self._journal_name != self._emergency.file_name
            or os.geteuid() != self._directory.owner_uid
        ):
            raise ValueError("CONTROL_EJ_BINDING_CHANGED")
        self._directory.check()
        if self._fallback is None:
            raise RuntimeError("CONTROL_RUNTIME_CLOSED")
        self._fallback.control_rows()
        tuple(self._audit.control_rows())

    @property
    def authority(self) -> AuthorityState:
        """Borrow the actual state only while consumers respect this owner's lifetime."""
        with self._lock:
            checked = False
            try:
                self._check()
                if self._authority is None:
                    raise RuntimeError("CONTROL_RUNTIME_CLOSED")
                checked = True
                return self._authority
            finally:
                if not checked:
                    self.close()

    def close(self) -> None:
        with self._lock:
            self._closed = True
            try:
                if self._authority is not None:
                    self._authority.end_lifetime()
            finally:
                self._authority = None
                if self._fallback is not None:
                    self._fallback.close()
                    self._fallback = None
