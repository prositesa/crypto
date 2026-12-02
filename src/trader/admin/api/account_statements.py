"""Kernel-peer account statement exports; HTTP/download/PDF binding stays with its owner."""

from __future__ import annotations

import asyncio
import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pydantic import ValidationError

from trader.store.audit_db import AuditIntegrityError
from trader.store.errors import StoreError
from trader.store.migrate import MigrationError
from trader.store.repos.account_statements import AccountStatementRepository, StatementSourceError
from trader.store.repos.base import RepositoryError
from trader.store.writer_thread import WriterClosedError
from trader_domain.account_statement import StatementLimitError
from trader_domain.admin_wire import PORTAL_VERB_SPECS, PortalRefusalCode, PortalVerb

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.account_statement import StatementExport, StatementFormat, StatementQuery


@dataclass(frozen=True, slots=True)
class StatementRefused:
    code: PortalRefusalCode
    detail: Literal["PEER_REFUSED", "LIMIT", "SOURCE_UNAVAILABLE"]


class AccountStatementApi:
    def __init__(
        self,
        repository: AccountStatementRepository,
        *,
        integrity: Callable[[str], None] | None = None,
    ) -> None:
        if integrity is not None and not callable(integrity):
            raise TypeError("STATEMENT_INTEGRITY_OBSERVER_REQUIRED")
        self.repository = repository
        self._integrity = integrity

    def _notify_integrity(self) -> None:
        if self._integrity is not None:
            self._integrity("account.statement.export")

    async def export(
        self, uid: int, query: StatementQuery, export_format: StatementFormat, *, deadline_ns: int
    ) -> StatementExport | StatementRefused:
        """uid is original SO_PEERCRED, never supplied as an exported query field."""
        if type(uid) is not int or uid not in PORTAL_VERB_SPECS[PortalVerb.ACCOUNT_INCOME].peers:
            return StatementRefused(PortalRefusalCode.PEER_REFUSED, "PEER_REFUSED")
        try:
            return await self.repository.export(query, export_format, deadline_ns=deadline_ns)
        except StatementLimitError:
            return StatementRefused(PortalRefusalCode.LIMIT, "LIMIT")
        except AuditIntegrityError:
            self._notify_integrity()
            return StatementRefused(PortalRefusalCode.UNAVAILABLE, "SOURCE_UNAVAILABLE")
        except (asyncio.CancelledError, TimeoutError) as interrupted:
            # A drained late audit failure still reaches the original lifetime.
            # Keep caller interruption primary, including when its observer fails.
            late_integrity = interrupted.__cause__
            if isinstance(late_integrity, AuditIntegrityError):
                try:
                    self._notify_integrity()
                except BaseException as observer_error:  # noqa: BLE001 -- Both original failures are retained in the explicit group.
                    failures = BaseExceptionGroup(
                        "Statement integrity observation failed",
                        (late_integrity, observer_error),
                    )
                    raise interrupted from failures
            if isinstance(interrupted, asyncio.CancelledError):
                raise
            return StatementRefused(PortalRefusalCode.UNAVAILABLE, "SOURCE_UNAVAILABLE")
        except (
            StatementSourceError,
            RepositoryError,
            ValidationError,
            WriterClosedError,
            StoreError,
            MigrationError,
            sqlite3.Error,
        ):
            return StatementRefused(PortalRefusalCode.UNAVAILABLE, "SOURCE_UNAVAILABLE")
