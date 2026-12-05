"""Read one actual archived PAPER completion through its original Writer.

This projection retains native DATA and provenance. It emits no financial
action, attribution, normalized TrainingExample, funding allocation or R.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Literal

from pydantic import TypeAdapter

# ruff: noqa: SLF001 -- Same-package original PAPER reads on the borrowed Writer.
from trader.store.audit_db import _FIELDS, AuditIntegrityError
from trader.store.repos import paper_protection as protection
from trader.store.repos.paper import PaperRepository, _in_job_scope
from trader.store.repos.paper_financial import FINANCIAL_EVENT_KIND
from trader.store.repos.paper_risk import PaperRiskEvent
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_machine import TradeState
from trader_domain.paper_financial import PaperFinancialCut, decode_financial
from trader_domain.paper_ports import encode_transition
from trader_domain.paper_results import PaperResultBatch, result_batch
from trader_domain.risk_records import Sha256Hex

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader_domain.exec_machine import TradeRecord
    from trader_domain.paper_ports import (
        PaperEngineRecord,
        PaperFillFacts,
        PaperIntentContext,
        PaperSaved,
    )
    from trader_domain.venue_core import CoreFill, CoreIncome

_ID = TypeAdapter(Sha256Hex)
_FORMAT = "trader.native-paper-trade-completed.v1"


class PaperClosedSourceLimitError(ValueError):
    """An original raw source exceeds its explicit read allocation."""


@dataclass(frozen=True, slots=True)
class PaperClosedSourceLimits:
    max_rows: int
    max_audit_rows: int
    max_audit_bytes: int
    max_source_bytes: int
    max_document_bytes: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value <= 0
            for value in (
                self.max_rows,
                self.max_audit_rows,
                self.max_audit_bytes,
                self.max_source_bytes,
                self.max_document_bytes,
            )
        ):
            raise ValueError("positive original PAPER source allocations required")


@dataclass(frozen=True, slots=True)
class PaperClosedSourceUnavailable:
    completion_event: OutboxEvent
    reason: Literal["NATIVE_COMPLETION_SOURCE_UNAVAILABLE"]


@dataclass(frozen=True, slots=True)
class PaperClosedFillSource:
    """One original global engine position, its native row and stored mirror."""

    source_fill_index: int
    role: Literal["OPENING", "REDUCING"]
    native: CoreFill
    projected: PaperFillFacts


@dataclass(frozen=True, slots=True)
class OriginalPaperClosedSource:
    source_path: str
    completion_event: OutboxEvent
    checkpoint_event: OutboxEvent
    checkpoint: protection.ProtectionCheckpointCut
    origin: protection.PaperProtectionOrigin
    trade: TradeRecord
    completion: protection._TradeCompletion
    result: PaperResultBatch
    engine: PaperEngineRecord
    context: PaperIntentContext
    fills: tuple[PaperClosedFillSource, ...]
    native_income: tuple[CoreIncome, ...]
    economic_event: OutboxEvent | None
    economic_cut: PaperFinancialCut | None
    unbound_facts: tuple[str, ...]

    @property
    def saved(self) -> PaperSaved:
        return self.result.saved


type PaperClosedSourceResult = OriginalPaperClosedSource | PaperClosedSourceUnavailable


async def _settle[T](task: asyncio.Task[T]) -> T:
    while not task.done():
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            continue
    return task.result()


class NativePaperClosedRepository:
    """Borrow the original PAPER owner; create no connection, queue or authority."""

    def __init__(self, paper: PaperRepository, *, limits: PaperClosedSourceLimits) -> None:
        self.paper, self.limits = paper, limits
        self.owner, self.clock = paper.owner, paper.owner.clock

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("original monotonic PAPER read deadline required")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("PAPER_CLOSED_SOURCE_DEADLINE_EXPIRED")

    def _admission(self, deadline_ns: int) -> None:
        if (
            self.paper.owner is not self.owner
            or self.owner.clock is not self.clock
            or self.owner.closed
        ):
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_OWNER_CHANGED")
        self._deadline(deadline_ns)

    def _check(self, writer: WriterConnection, deadline_ns: int) -> Callable[[], None]:
        def check() -> None:
            if (
                self.paper.owner is not self.owner
                or self.owner.clock is not self.clock
                or not self.owner.audit_connection_is_owned(writer)
            ):
                raise AuditIntegrityError("PAPER_CLOSED_SOURCE_OWNER_CHANGED")
            self._deadline(deadline_ns)

        return check

    def _preflight(self, writer: WriterConnection) -> None:
        """Bound raw rows before the original replay or JSON/native decoders."""
        limits = self.limits
        names = writer.query(
            "SELECT name FROM sqlite_schema WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name LIMIT ?",
            (min(limits.max_rows + 1, 9_223_372_036_854_775_807),),
        )
        if len(names) > limits.max_rows:
            raise PaperClosedSourceLimitError("PAPER_CLOSED_SOURCE_TOTAL_LIMIT")
        total_rows = total_bytes = 0
        audit_columns = _FIELDS.split(",")
        for (name,) in protection.read_items(writer, names):
            if type(name) is not str:
                raise AuditIntegrityError("PAPER_CLOSED_SOURCE_TABLE_REQUIRED")
            table = '"' + name.replace('"', '""') + '"'
            columns = writer.query(f"PRAGMA table_info({table})")
            identifiers = []
            for row in protection.read_items(writer, columns):
                if len(row) <= 1 or type(row[1]) is not str:
                    raise AuditIntegrityError("PAPER_CLOSED_SOURCE_COLUMN_REQUIRED")
                if name != "audit_log" or row[1] in audit_columns:
                    identifiers.append('"' + row[1].replace('"', '""') + '"')
            size = " + ".join(
                f"COALESCE(length(CAST({column} AS BLOB)),0)" for column in identifiers
            )
            if not size:
                raise AuditIntegrityError("PAPER_CLOSED_SOURCE_COLUMNS_REQUIRED")
            count, amount, largest = writer.query(
                # Identifiers come from SQLite and are double-quoted above; no caller SQL.
                f"SELECT COUNT(*),COALESCE(SUM({size}),0),COALESCE(MAX({size}),0) FROM {table}"  # noqa: S608
            )[0]
            if (
                type(count) is not int
                or type(amount) is not int
                or type(largest) is not int
                or min(count, amount, largest) < 0
            ):
                raise AuditIntegrityError("PAPER_CLOSED_SOURCE_RAW_SIZE_REQUIRED")
            total_rows += count
            total_bytes += amount
            if largest > limits.max_document_bytes:
                raise PaperClosedSourceLimitError("PAPER_CLOSED_SOURCE_DOCUMENT_LIMIT")
            if name == "audit_log" and (
                count > limits.max_audit_rows or amount > limits.max_audit_bytes
            ):
                raise PaperClosedSourceLimitError("PAPER_CLOSED_SOURCE_AUDIT_LIMIT")
            if total_rows > limits.max_rows or total_bytes > limits.max_source_bytes:
                raise PaperClosedSourceLimitError("PAPER_CLOSED_SOURCE_TOTAL_LIMIT")

    def read_pending(
        self, writer: WriterConnection, completion_event_id: str, *, deadline_ns: int
    ) -> PaperClosedSourceResult:
        identity = _ID.validate_python(completion_event_id, strict=True)
        self._deadline(deadline_ns)
        check = self._check(writer, deadline_ns)
        budget = (
            writer.narrow_read_budget(check)
            if writer._active_read_budget() is not None
            else writer.read_budget(check)
        )
        with budget:
            check()
            # Original owner/FULL validation performs SQL too; it uses this same lease.
            protection.read_check(self.paper, writer, deadline_ns)()
            self._preflight(writer)
            self.paper._sync(writer, self.paper._financial_scopes)
            check()
            journal = self.paper._risk
            if journal is None:
                raise AuditIntegrityError("PAPER_CLOSED_SOURCE_NATIVE_HISTORY_REQUIRED")
            event = journal._event(writer, identity)
            if (
                event.kind != protection.TRADE_COMPLETED_KIND
                or event.payload.get("format") != _FORMAT
            ):
                return PaperClosedSourceUnavailable(event, "NATIVE_COMPLETION_SOURCE_UNAVAILABLE")
            result = self._source(writer, event)
            check()
            return result

    def _source(self, writer: WriterConnection, event: OutboxEvent) -> OriginalPaperClosedSource:
        journal = self.paper._risk
        if journal is None:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_NATIVE_HISTORY_REQUIRED")
        checkpoint_id = event.payload.get("checkpoint_event_id")
        if type(checkpoint_id) is not str:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_CHECKPOINT_REQUIRED")
        checkpoint = journal._event(writer, checkpoint_id)
        cut, checked = protection.checked_checkpoint_data(self.paper, writer, checkpoint)
        saved, completion = checked.saved, checked.completion
        if (
            saved is None
            or completion is None
            or checked.fill_projection is None
            or checked.trade.state is not TradeState.CLOSED
        ):
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_COMPLETED_CHECKPOINT_REQUIRED")
        self._bind(event, checkpoint, checked.origin, saved, completion)
        engines = tuple(
            row
            for row in protection.read_items(writer, saved.transition.state.engines)
            if row.profile.key == checked.trade.key
        )
        if len(engines) != 1 or saved.transition.scope != checked.trade.scope:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_NATIVE_ENGINE_REQUIRED")
        engine = engines[0]
        contexts = tuple(
            context
            for context in protection.read_items(writer, saved.transition.state.contexts)
            if context.dispatch_key == checked.origin.dispatch.key
        )
        if len(contexts) != 1:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_ORIGINAL_CONTEXT_REQUIRED")
        chains = tuple(
            chain
            for chain in protection.read_items(writer, self.paper._chains.values())
            if chain.scope == saved.transition.scope
        )
        if len(chains) != 1:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_ORIGINAL_CHAIN_REQUIRED")
        batch = result_batch(
            saved,
            from_utc_ns=chains[0].genesis.transition.utc_ns,
            gaps=tuple(protection.read_items(writer, self.paper._result_gaps)),
            coverage_complete=self.paper._result_coverage_complete,
        )
        economic, financial = self._economic(writer, event, saved)
        missing = [
            "ORIGINAL_TRADE_INTENT",
            "SEALED_ENTRY_RISK_CHECK",
            "ORIGINAL_PREENTRY_CONTEXT",
            "MODE_ASSIGNMENT",
            "TWIN_CUSTODY",
            "PER_TRADE_FUNDING_OWNERSHIP",
        ]
        if financial is None:
            missing.append("EXACT_CLOSING_ECONOMIC_CUT")
        return OriginalPaperClosedSource(
            self.owner.settings.path.as_posix(),
            event,
            checkpoint,
            cut,
            checked.origin,
            checked.trade,
            completion,
            batch,
            engine,
            contexts[0],
            self._fills(writer, saved, engine, checked),
            tuple(protection.read_items(writer, engine.income)),
            economic,
            financial,
            tuple(missing),
        )

    @staticmethod
    def _bind(
        event: OutboxEvent,
        checkpoint: OutboxEvent,
        origin: protection.PaperProtectionOrigin,
        saved: PaperSaved,
        completion: protection._TradeCompletion,
    ) -> None:
        payload = event.payload
        raw = checkpoint.payload.get("trade_completion_json")
        if type(raw) is not str:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_COMPLETION_REQUIRED")
        bindings = {
            "trade_id": completion[2].trade_id,
            "trade_completion_json": raw,
            "transition_sha256": sha256(raw.encode("utf-8")).hexdigest(),
            "primary_publication_id": origin.publication_id,
            "event_ordinal": origin.event_ordinal,
            "source_publication_id": origin.current_publication_id,
            "checkpoint_sequence": checkpoint.sequence,
            "checkpoint_audit_sequence": checkpoint.audit_sequence,
            "paper_result_event_id": saved.event_id,
            "paper_result_sequence": saved.sequence,
            "paper_result_audit_sequence": saved.audit_sequence,
            "paper_result_revision": saved.revision,
            "closed_utc_ns": saved.transition.utc_ns,
            "paper_transition_sha256": sha256(encode_transition(saved.transition)).hexdigest(),
            "opening_plan_json": origin.plan_json,
        }
        if (
            event.sequence <= checkpoint.sequence
            or event.audit_sequence <= checkpoint.audit_sequence
            or any(
                type(payload.get(key)) is not type(value) or payload.get(key) != value
                for key, value in bindings.items()
            )
        ):
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_REFERENCE_CHANGED")

    @staticmethod
    def _fills(
        writer: WriterConnection,
        saved: PaperSaved,
        engine: PaperEngineRecord,
        checked: protection._CheckedCheckpoint,
    ) -> tuple[PaperClosedFillSource, ...]:
        projection = checked.fill_projection
        if projection is None:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_FILL_PROJECTION_REQUIRED")
        opening = {
            (row.order_id, row.trade_id)
            for row in protection.read_items(writer, checked.origin.fills)
        }
        wanted = set(protection.read_items(writer, projection.native_fill_ids))
        native = (
            (core, index, fill)
            for core in protection.read_items(writer, saved.transition.state.engines)
            for index, fill in enumerate(protection.read_items(writer, core.fills), start=1)
        )
        result = []
        for (core, index, fill), projected in zip(
            native, protection.read_items(writer, saved.transition.fills), strict=True
        ):
            writer.check_read_budget()
            identity = projected.fill.order_id, projected.fill.trade_id
            if core.profile.key != engine.profile.key or identity not in wanted:
                continue
            result.append(
                PaperClosedFillSource(
                    index, "OPENING" if identity in opening else "REDUCING", fill, projected
                )
            )
        actual = tuple((row.projected.fill.order_id, row.projected.fill.trade_id) for row in result)
        if actual != projection.native_fill_ids:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_NATIVE_FILL_BINDING_CHANGED")
        return tuple(result)

    def _economic(
        self, writer: WriterConnection, event: OutboxEvent, saved: PaperSaved
    ) -> tuple[OutboxEvent | None, PaperFinancialCut | None]:
        journal = self.paper._risk
        if journal is None:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_NATIVE_HISTORY_REQUIRED")
        source_id = event.payload.get("source_publication_id")
        if type(source_id) is not str:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_PUBLICATION_REQUIRED")
        source = journal._event(writer, source_id)
        value = PaperRiskEvent.from_bytes(canonical_bytes(source.payload))
        economic = journal._event(writer, value.economic_event_id)
        if economic.kind != FINANCIAL_EVENT_KIND:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_ECONOMIC_EVENT_CHANGED")
        text = economic.payload.get("cut_json")
        if type(text) is not str:
            raise AuditIntegrityError("PAPER_CLOSED_SOURCE_ECONOMIC_CUT_REQUIRED")
        cut = decode_financial(text.encode("ascii"))
        journal._economic(writer, value, cut)
        if (
            cut.transition_sha256 != sha256(encode_transition(saved.transition)).hexdigest()
            or economic.payload.get("transition_audit_sequence") != saved.audit_sequence
        ):
            return None, None
        return economic, cut

    async def read(self, completion_event_id: str, *, deadline_ns: int) -> PaperClosedSourceResult:
        self._admission(deadline_ns)
        remaining = (deadline_ns - self.clock.monotonic_ns()) / 1_000_000_000
        if remaining <= 0:
            raise TimeoutError("PAPER_CLOSED_SOURCE_DEADLINE_EXPIRED")
        async with asyncio.timeout(remaining):
            task = asyncio.create_task(
                self.owner.run_read(
                    _in_job_scope(
                        lambda writer: self.read_pending(
                            writer, completion_event_id, deadline_ns=deadline_ns
                        )
                    ),
                    check=lambda: self._admission(deadline_ns),
                )
            )
            try:
                result = await asyncio.shield(task)
            except BaseException as original:
                try:
                    await _settle(task)
                except BaseException as cleanup:  # noqa: BLE001 -- Keep cancellation and cleanup failures visible.
                    if cleanup is not original:
                        raise BaseExceptionGroup(
                            "PAPER closed source read and cleanup both failed", [original, cleanup]
                        ) from None
                raise
        self._admission(deadline_ns)
        return result
