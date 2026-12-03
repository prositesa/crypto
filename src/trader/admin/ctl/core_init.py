"""Explicit Core commissioning through the one original Store and FULL migration.

The native command consumer must supply its actual initialization lifetime and
absolute deadline. No production initialization budget has been selected, so this
module intentionally has no command parser, default timeout or alternate writer.
The caller retains the Store through physical retirement, including every failure.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditHead, AuditLog
from trader.store.migrate import SchemaFact, migrate

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.settings import DatabaseSettings
    from trader.store.store import Store
    from trader_domain.clock import Clock


@dataclass(frozen=True, slots=True)
class CoreInitialization:
    """Actual registered-schema and fresh whole-audit observations, never LIVE authority."""

    writer: WriterConnection
    schema: SchemaFact
    audit: AuditHead


def initialize_core(
    store: Store,
    settings: DatabaseSettings,
    clock: Clock,
    *,
    check: Callable[[], None],
    deadline_ns: int,
) -> CoreInitialization:
    """Create only an absent Core and complete its original bounded FULL initialization."""
    writer = store.open_initial_core(settings, check=check, deadline_ns=deadline_ns)
    try:
        with writer.existing_core_startup(check, deadline_ns=deadline_ns):
            schema = migrate(writer, clock)
            audit = AuditLog(writer, clock, abort_check=check).verify()
    except BaseException as error:
        writer.record_existing_core_failure(error)
        try:
            store.close()
        except BaseException as cleanup:
            if cleanup is error:
                raise
            raise BaseExceptionGroup(
                "Core initialization and retirement failed", [error, cleanup]
            ) from None
        raise
    return CoreInitialization(writer, schema, audit)
