"""Actual Source/runtime join for native SYSTEM QUERY selections.

Source owns pass/context issuance and physical commit validation. This adapter
does not create a pass, an account fact, a receipt or permission from a DTO.
"""

# ruff: noqa: SLF001 -- Authenticate the original concrete borrowed owner graph.
from __future__ import annotations

from types import FunctionType
from typing import TYPE_CHECKING, cast

from trader.risk.durable_repository import native_method_matches
from trader.store.journal_db import DbJournal, system_orders_for
from trader.store.repos.system_orders import SystemOrderSnapshots
from trader.sys.service.oms_runtime import AsyncOmsRuntime

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.sys.service.recon_runtime import NativeLocalStateSource
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_machine import OrderEvidence, OrderRecord


class NativeSystemQuery:
    """Stable concrete adapter; no database work on the Source capture loop."""

    def __init__(self, source: NativeLocalStateSource, execution: AsyncOmsRuntime) -> None:
        from trader.sys.service import recon_runtime as defining  # noqa: PLC0415 -- Original Source module owns its issuer, avoid the service import cycle.

        if (
            type(source) is not defining.NativeLocalStateSource
            or type(execution) is not AsyncOmsRuntime
        ):
            raise TypeError("SYSTEM_QUERY_ACTUAL_SOURCE_AND_RUNTIME_REQUIRED")
        original = vars(defining).get("_SOURCE_ORIGINAL_VALIDATE_SYSTEM_QUERY_CONTEXT")
        if (
            type(original) is not FunctionType
            or original.__globals__ is not vars(defining)
            or type(source).__dict__.get("_validate_native_system_query_context") is not original
            or not native_method_matches(
                object.__getattribute__(source, "_validate_native_system_query_context"),
                source,
                original,
            )
        ):
            raise ValueError("SYSTEM_QUERY_SOURCE_SUPPLIER_REQUIRED")
        native = execution._native
        if native is None:
            raise ValueError("SYSTEM_QUERY_ACTUAL_NATIVE_RUNTIME_REQUIRED")
        self._source, self._execution, self._native = source, execution, native
        self._module, self._validate = defining, cast("FunctionType", original)
        self._writer, self._clock = native._writer, native._clock
        self._financial, self._journal = native._financial, native._journal
        self._snapshots = system_orders_for(self._journal)
        self._check()

    def _check(self) -> None:
        source, execution, native = self._source, self._execution, self._native
        if (
            execution._native is not native
            or execution._closed
            or execution._store._closed
            or native._closed
            or not execution._registration_closed
            or not execution._engine_scopes
            or set(execution._engine_scopes.values()) != set(execution._engine_actors)
            or source._closed
            or source._execution is not execution
            or source._store is not execution._store
            or source._writer is not self._writer
            or source._clock is not self._clock
            or source._financial is not self._financial
            or native._writer is not self._writer
            or native._clock is not self._clock
            or native._financial is not self._financial
            or type(self._journal) is not DbJournal
            or native._journal is not self._journal
            or self._journal.owner is not self._writer
            or self._journal.clock is not self._clock
            or type(self._snapshots) is not SystemOrderSnapshots
            or system_orders_for(self._journal) is not self._snapshots
            or self._snapshots.machine is not source._machine
            or self._snapshots.machine._reader is not execution._orders
            or vars(self._module).get("_SOURCE_ORIGINAL_VALIDATE_SYSTEM_QUERY_CONTEXT")
            is not self._validate
            or type(source).__dict__.get("_validate_native_system_query_context")
            is not self._validate
            or not native_method_matches(
                object.__getattribute__(source, "_validate_native_system_query_context"),
                source,
                self._validate,
            )
        ):
            raise ValueError("SYSTEM_QUERY_CAPTURED_NATIVE_OWNER_CHANGED")

    @property
    def snapshots(self) -> SystemOrderSnapshots:
        """Borrowed original port for the SAME retained inventory Writer turn."""
        self._check()
        if self._snapshots is None:
            raise ValueError("SYSTEM_QUERY_ORIGINAL_SNAPSHOTS_REQUIRED")
        return self._snapshots

    def current_pending(self, writer: WriterConnection, record: DispatchRecord) -> OrderRecord:
        self._check()
        return self.snapshots.current_pending(writer, record)

    def validate(
        self,
        context: object,
        record: DispatchRecord,
        selected: tuple[OrderRecord, OrderRecord, OrderEvidence],
    ) -> None:
        self._check()
        # This exact original Source function checks its own issuance registry,
        # observation/pass phase, whole selected tuple, Cover and current root.
        # A Writer/worker does not pretend to be asyncio.current_task().
        self._validate(self._source, self, context, record, selected)
        self._check()


_NATIVE_SYSTEM_QUERY_ORIGINAL_METHODS = (
    ("__init__", NativeSystemQuery.__init__),
    ("_check", NativeSystemQuery._check),
    ("current_pending", NativeSystemQuery.current_pending),
    ("validate", NativeSystemQuery.validate),
)
_NATIVE_SYSTEM_QUERY_SNAPSHOTS = NativeSystemQuery.__dict__["snapshots"].fget
