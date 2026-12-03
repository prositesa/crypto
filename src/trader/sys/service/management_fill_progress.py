"""Original PAPER fill publications consumed by the existing Core manager.

The service owner must capture Saved, TradeRecord and original dispatches in one
Paper Writer cut after FULL, then call this leaf outside Exec/Writer locks. This
leaf opens no database, owns no task/queue, and never treats an ACK as a fill.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from decimal import Context, Decimal, Inexact, localcontext
from functools import partial
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from trader.positions.manager import (
    DispatchState,
    ExecutionProgress,
    ExternalFillCursor,
    ManagedTrade,
    ManagementOpeningFillCut,
    ManagementRecord,
)
from trader.sys.service.management_execution import NativePaperManagementExecution
from trader.sys.service.management_runtime import NativeManagementRuntime, join_management_original
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, AlgoStatus, PositionDirection, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import TradeRecord
from trader_domain.guard_wire import WriteRequest, decode
from trader_domain.manage_vocab import ManagementFill, ManagementFillKind, TakeProfitKind, TpSlice
from trader_domain.management_take_profit import TakeProfitBindingV2
from trader_domain.paper_ports import PaperSaved
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueFill, VenueOrder

_MANAGEMENT = frozenset({DispatchPurpose.MANAGEMENT_CLOSE, DispatchPurpose.MANAGEMENT_REDUCE})
_EXTERNAL = frozenset(
    {DispatchPurpose.PROTECT_STOP, DispatchPurpose.PROTECT_TP, DispatchPurpose.PROTECT_TRAIL}
)
_ARITHMETIC = Context(prec=4 * DECIMAL_MAX_DIGITS, traps=[Inexact])
_TP_BINDING_V2: Final = 2


class PaperFillProgressUnavailableError(ValueError):
    """The original source cut cannot prove complete owned fill attribution."""


class PaperTakeProfitBindingV1(BaseModel):
    """Closed capture of the ORIGINAL planner slice, never an inferred ordinal.

    The original TP producer must save these bytes with its existing durable
    preparation. Decoding them alone is no proof that production saved them.
    """

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", hide_input_in_errors=True)

    v: Literal[1] = 1
    key: DispatchKey
    request_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    target: TpSlice
    prior_through: int = Field(ge=0, le=2)
    price_parameter: Literal["price", "triggerPrice"]

    @field_validator("v", "prior_through", mode="before")
    @classmethod
    def _native_integer(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("native TP binding version/count required")
        return value

    def bind(self, record: DispatchRecord) -> TpSlice:
        wire = decode(WriteRequest, record.canonical_request)
        if (
            self.key != record.key
            or self.request_hash != record.request_hash
            or record.key.purpose is not DispatchPurpose.PROTECT_TP
            or record.quantity != self.target.quantity
            or self.prior_through >= self.target.through
            or wire.params.get(self.price_parameter) is None
            or Decimal(wire.params[self.price_parameter]) != self.target.price
        ):
            raise PaperFillProgressUnavailableError("PAPER_MANAGEMENT_ORIGINAL_TP_SLICE_REQUIRED")
        return replace(self.target)


type PaperTakeProfitBinding = PaperTakeProfitBindingV1 | TakeProfitBindingV2


def take_profit_binding_bytes(binding: PaperTakeProfitBinding) -> bytes:
    return canonical_bytes(binding.model_dump(mode="json"))


def take_profit_binding_from_bytes(document: bytes) -> PaperTakeProfitBinding:
    data = loads_strict(document)
    wire = canonical_bytes(data)
    binding: PaperTakeProfitBinding = (
        TakeProfitBindingV2.model_validate_json(wire)
        if type(data) is dict and data.get("v") == _TP_BINDING_V2
        else PaperTakeProfitBindingV1.model_validate_json(wire)
    )
    if take_profit_binding_bytes(binding) != wire:
        raise ValueError("canonical original TP binding wire required")
    return binding


async def _collect_fill_observation(
    runtime: NativeManagementRuntime,
    key: tuple[object, ...],
    operation: Callable[[], Awaitable[ManagementRecord]],
) -> ManagementRecord:
    """Collect this original slot before propagating observer cancellation/error.

    No new Task or queue is created. A foreign BUSY stays with its actual owner;
    only a child first retained by this invocation with these exact arguments is
    drained and recollected. A physical error remains visible beside cancellation.
    """
    previous = runtime._observation_job  # noqa: SLF001 -- This leaf composes the same concrete retained runtime.
    try:
        return await operation()
    except BaseException as original:
        job = runtime._observation_job  # noqa: SLF001 -- Actual retained child, never a replacement operation.
        captured_key = runtime._observation_key  # noqa: SLF001 -- Capture this child's actual key before joining.
        if previous is None and job is not None and captured_key == key:
            try:
                await join_management_original(job)
            except BaseException as physical:
                if physical is original:
                    raise
                raise BaseExceptionGroup(
                    "PAPER fill observer and original Core operation failed", [original, physical]
                ) from None
            finally:
                # Another same-key observer may already have collected this
                # child and retired its slot. Never look up/re-enter operation;
                # this identity check cannot retire a later foreign child.
                runtime._retire_observation(job, captured_key)  # noqa: SLF001 -- Same concrete runtime's existing identity retirement.
        raise


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperManagementFillCut:
    """References captured together by the SAME existing Paper Writer/current cut."""

    saved: PaperSaved
    trade: TradeRecord
    dispatches: tuple[DispatchRecord, ...]
    take_profits: tuple[PaperTakeProfitBinding, ...] = ()

    def _fills(
        self, managed: ManagedTrade
    ) -> tuple[
        ManagementOpeningFillCut,
        tuple[tuple[DispatchRecord, VenueOrder], ...],
        tuple[tuple[PaperTakeProfitBinding, DispatchRecord, Decimal], ...],
    ]:
        trade, saved = replace(self.trade), self.saved
        if (
            type(saved) is not PaperSaved
            or saved.transition.scope.book is not RiskBook.PAPER
            or managed.entry.book is not RiskBook.PAPER
            or (trade.trade_id, trade.scope, trade.key)
            != (managed.trade_ref, saved.transition.scope, managed.entry.instrument_key)
            or managed.entry_client_id != trade.entry_client_id
            or trade.entry_side
            is not (
                Side.BUY if managed.entry.entry_direction is PositionDirection.LONG else Side.SELL
            )
        ):
            raise PaperFillProgressUnavailableError("PAPER_MANAGEMENT_ACTUAL_TRADE_CUT_REQUIRED")
        dispatches = {row.client_id: replace(row) for row in self.dispatches}
        if None in dispatches or len(dispatches) != len(self.dispatches):
            raise PaperFillProgressUnavailableError("PAPER_MANAGEMENT_UNIQUE_DISPATCHES_REQUIRED")
        targets = {item.key: item for item in self.take_profits}
        if len(targets) != len(self.take_profits):
            raise PaperFillProgressUnavailableError("PAPER_MANAGEMENT_UNIQUE_TP_BINDINGS_REQUIRED")
        fills = {(row.fill.order_id, row.fill.trade_id): row.fill for row in saved.transition.fills}
        if len(fills) != len(saved.transition.fills) or not set(trade.fill_ids).issubset(fills):
            raise PaperFillProgressUnavailableError(
                "PAPER_MANAGEMENT_COMPLETE_NATIVE_FILLS_REQUIRED"
            )
        external, entry, reducing = Decimal(0), Decimal(0), Decimal(0)
        membership = set(trade.fill_ids)
        per_client: dict[str, Decimal] = {}
        per_entry: dict[str, Decimal] = {}
        ordered: list[ManagementFill] = []
        native_fills = (
            fact.fill
            for fact in saved.transition.fills
            if (fact.fill.order_id, fact.fill.trade_id) in membership
        )
        with localcontext(_ARITHMETIC):
            # E2 stores fill_ids as a sorted membership set. native_facts keeps
            # the SAME engine's original append order through Paper FULL/reopen;
            # use that owner order, never lexical IDs or mutable UTC sorting.
            for raw in native_fills:
                fill = VenueFill.model_validate(raw, strict=True)
                identity = (fill.order_id, fill.trade_id)
                if (fill.scope, fill.key, fill.ownership) != (
                    trade.scope,
                    trade.key,
                    Ownership.OWN,
                ):
                    raise PaperFillProgressUnavailableError("PAPER_MANAGEMENT_OWN_FILL_REQUIRED")
                if fill.side is trade.entry_side and fill.client_id in trade.entry_client_ids:
                    client, limit = self._entry_dispatch(managed, trade, fill, dispatches)
                    per_entry[client] = per_entry.get(client, Decimal(0)) + fill.quantity
                    if per_entry[client] > limit:
                        raise PaperFillProgressUnavailableError(
                            "PAPER_MANAGEMENT_ENTRY_FILL_EXCEEDS_DISPATCH"
                        )
                    entry += fill.quantity
                    ordered.append(
                        ManagementFill(
                            identity=identity, kind=ManagementFillKind.ENTRY, quantity=fill.quantity
                        )
                    )
                    continue
                row = self._reducing_dispatch(managed, trade, fill, dispatches)
                if row.client_id is None:
                    raise PaperFillProgressUnavailableError("PAPER_MANAGEMENT_FILL_CLIENT_REQUIRED")
                reducing += fill.quantity
                prior = per_client.get(row.client_id, Decimal(0))
                per_client[row.client_id] = prior + fill.quantity
                ordered.append(
                    self._ordered_reducing_fill(
                        identity,
                        fill.quantity,
                        row,
                        targets.get(row.key),
                        prior,
                        per_client[row.client_id],
                    )
                )
                if row.key.purpose in _EXTERNAL:
                    external += fill.quantity
            if entry != trade.filled_quantity or reducing != trade.reduced_quantity:
                raise PaperFillProgressUnavailableError(
                    "PAPER_MANAGEMENT_TRADE_FILL_TOTALS_REQUIRED"
                )
        management, completed, unresolved = self._effects(
            trade, saved, dispatches, targets, per_client, managed.entry.intent_id
        )
        return (
            ManagementOpeningFillCut(
                cursor=ExternalFillCursor(
                    source_ref=saved.event_id,
                    saved_sequence=saved.sequence,
                    audit_sequence=saved.audit_sequence,
                    cumulative_quantity=external,
                    unresolved_take_profits=unresolved,
                ),
                filled_quantity=trade.filled_quantity,
                open_quantity=trade.open_quantity,
                fills=tuple(ordered),
                take_profit_progress=self._take_profit_progress(saved, dispatches, targets),
            ),
            tuple(management),
            tuple(completed),
        )

    @staticmethod
    def _entry_dispatch(
        managed: ManagedTrade,
        trade: TradeRecord,
        fill: VenueFill,
        dispatches: dict[str | None, DispatchRecord],
    ) -> tuple[str, Decimal]:
        row = dispatches.get(fill.client_id)
        if (
            row is None
            or row.client_id is None
            or row.client_id not in trade.entry_client_ids
            or row.key.purpose is not DispatchPurpose.PRIMARY
            or row.key.intent_id != managed.entry.intent_id
            or (row.scope, row.instrument, row.side) != (trade.scope, trade.key, trade.entry_side)
            or row.reduce_only
            or row.quantity is None
            or row.trade_id not in {None, trade.trade_id}
        ):
            raise PaperFillProgressUnavailableError(
                "PAPER_MANAGEMENT_ORIGINAL_ENTRY_DISPATCH_REQUIRED"
            )
        wire = decode(WriteRequest, row.canonical_request)
        if (
            wire.params.get("symbol") != trade.key.symbol
            or wire.params.get("side") != trade.entry_side.value
            or wire.params.get("quantity") is None
            or Decimal(wire.params["quantity"]) != row.quantity
        ):
            raise PaperFillProgressUnavailableError(
                "PAPER_MANAGEMENT_ORIGINAL_ENTRY_NONCE_REQUIRED"
            )
        return row.client_id, row.quantity

    @staticmethod
    def _reducing_dispatch(
        managed: ManagedTrade,
        trade: TradeRecord,
        fill: VenueFill,
        dispatches: dict[str | None, DispatchRecord],
    ) -> DispatchRecord:
        row = dispatches.get(fill.client_id)
        opposite = Side.SELL if trade.entry_side is Side.BUY else Side.BUY
        if (
            fill.side is not opposite
            or row is None
            or row.client_id is None
            or (row.scope, row.instrument, row.side) != (trade.scope, trade.key, opposite)
            or row.key.purpose not in _EXTERNAL | _MANAGEMENT
            or not (
                row.trade_id == trade.trade_id
                or (row.trade_id is None and row.key.intent_id == managed.entry.intent_id)
            )
        ):
            raise PaperFillProgressUnavailableError(
                "PAPER_MANAGEMENT_ORIGINAL_REDUCING_DISPATCH_REQUIRED"
            )
        wire = decode(WriteRequest, row.canonical_request)
        if not row.reduce_only and wire.params.get("closePosition") != "true":
            raise PaperFillProgressUnavailableError("PAPER_MANAGEMENT_REDUCING_REQUEST_REQUIRED")
        return row

    @staticmethod
    def _ordered_reducing_fill(
        identity: tuple[str, str],
        quantity: Decimal,
        row: DispatchRecord,
        binding: PaperTakeProfitBinding | None,
        prior: Decimal,
        cumulative: Decimal,
    ) -> ManagementFill:
        if row.key.purpose is not DispatchPurpose.PROTECT_TP:
            return ManagementFill(
                identity=identity, kind=ManagementFillKind.OTHER, quantity=quantity
            )
        plan, intent_id = None, None
        if isinstance(binding, TakeProfitBindingV2):
            try:
                binding.bind(row)
            except ValueError:
                pass  # The existing semantic debt remains visible; quantity is still actual.
            else:
                plan, intent_id = binding.command.plan, binding.command.intent.intent_id
        return ManagementFill(
            identity=identity,
            kind=ManagementFillKind.TAKE_PROFIT,
            quantity=quantity,
            plan=plan,
            intent_id=intent_id,
            prior_filled=prior,
            cumulative_filled=cumulative,
        )

    @staticmethod
    def _unresolved_working_tp(
        trade: TradeRecord,
        dispatches: dict[str | None, DispatchRecord],
        targets: dict[DispatchKey, PaperTakeProfitBinding],
        entry_intent_id: str,
    ) -> list[str]:
        unresolved: list[str] = []
        for row in dispatches.values():
            if not (
                row.key.purpose is DispatchPurpose.PROTECT_TP
                and row.scope == trade.scope
                and row.instrument == trade.key
                and (
                    row.trade_id == trade.trade_id
                    or (row.trade_id is None and row.key.intent_id == entry_intent_id)
                )
            ):
                continue
            binding = targets.get(row.key)
            if binding is None:
                unresolved.append(row.request_hash)
                continue
            try:
                binding.bind(row)
            except ValueError:
                unresolved.append(row.request_hash)
        return unresolved

    @staticmethod
    def _effects(
        trade: TradeRecord,
        saved: PaperSaved,
        dispatches: dict[str | None, DispatchRecord],
        targets: dict[DispatchKey, PaperTakeProfitBinding],
        per_client: dict[str, Decimal],
        entry_intent_id: str,
    ) -> tuple[
        tuple[tuple[DispatchRecord, VenueOrder], ...],
        tuple[tuple[PaperTakeProfitBinding, DispatchRecord, Decimal], ...],
        tuple[str, ...],
    ]:
        management: list[tuple[DispatchRecord, VenueOrder]] = []
        completed: list[tuple[PaperTakeProfitBinding, DispatchRecord, Decimal]] = []
        unresolved = PaperManagementFillCut._unresolved_working_tp(
            trade, dispatches, targets, entry_intent_id
        )
        opposite = Side.SELL if trade.entry_side is Side.BUY else Side.BUY
        for cid, quantity in per_client.items():
            row = dispatches[cid]
            if row.quantity is not None and quantity > row.quantity:
                raise PaperFillProgressUnavailableError("PAPER_MANAGEMENT_FILL_EXCEEDS_DISPATCH")
            orders = [
                fact.normal
                for fact in saved.transition.orders
                if fact.normal is not None and fact.normal.client_id == cid
            ]
            if len(orders) != 1 or orders[0].executed_quantity != quantity:
                raise PaperFillProgressUnavailableError(
                    "PAPER_MANAGEMENT_ACTUAL_ORDER_FILL_TOTAL_REQUIRED"
                )
            order = orders[0]
            if (order.scope, order.key, order.side, order.ownership) != (
                trade.scope,
                trade.key,
                opposite,
                Ownership.OWN,
            ):
                raise PaperFillProgressUnavailableError(
                    "PAPER_MANAGEMENT_ACTUAL_ORDER_OWNER_REQUIRED"
                )
            if row.key.purpose in _MANAGEMENT:
                management.append((row, order))
            elif row.key.purpose is DispatchPurpose.PROTECT_TP:
                target = targets.get(row.key)
                if target is None:
                    unresolved.append(row.request_hash)
                    continue
                try:
                    target.bind(row)
                except ValueError:
                    unresolved.append(row.request_hash)
                    continue
                completed.append((target, row, quantity))
        return tuple(management), tuple(completed), tuple(sorted(set(unresolved)))

    @staticmethod
    def _take_profit_progress(
        saved: PaperSaved,
        dispatches: dict[str | None, DispatchRecord],
        targets: dict[DispatchKey, PaperTakeProfitBinding],
    ) -> tuple[ExecutionProgress, ...]:
        """Actual normal/conditional fates from this same complete native cut."""
        result: list[ExecutionProgress] = []
        for row in dispatches.values():
            binding = targets.get(row.key)
            if not isinstance(binding, TakeProfitBindingV2):
                continue
            try:
                binding.bind(row)
            except ValueError:
                continue  # Quantity stays factual; invalid semantics are already visible debt.
            facts = tuple(
                fact
                for fact in saved.transition.orders
                if (fact.normal is not None and fact.normal.client_id == row.client_id)
                or (fact.conditional is not None and fact.conditional.client_id == row.client_id)
            )
            if len(facts) != 1:
                continue  # No original terminal fact is not NOT_SENT.
            fact, command = facts[0], binding.command
            if fact.normal is not None:
                result.append(
                    NativePaperManagementExecution._order_progress(  # noqa: SLF001 -- Same existing command/native-order binding, not an ACK-to-fill adapter.
                        command, fact.normal, row, saved.audit_sequence
                    )
                )
                continue
            parent = fact.conditional
            if parent is None or (
                (parent.scope, parent.key, parent.client_id, parent.side, parent.quantity)
                != (row.scope, row.instrument, row.client_id, row.side, row.quantity)
                or parent.ownership is not Ownership.OWN
                or not parent.reduce_only
                or parent.child_order_id is not None
            ):
                continue
            state = (
                DispatchState.REJECTED
                if parent.status in {AlgoStatus.CANCELED, AlgoStatus.REJECTED, AlgoStatus.EXPIRED}
                else DispatchState.ACKNOWLEDGED
                if parent.status is AlgoStatus.NEW
                else DispatchState.UNKNOWN
            )
            result.append(
                ExecutionProgress(
                    intent_id=command.intent.intent_id,
                    sequence=saved.audit_sequence,
                    state=state,
                    cumulative_filled=Decimal(0),
                )
            )
        return tuple(result)

    @staticmethod
    def _completed_target(
        targets: tuple[tuple[PaperTakeProfitBinding, DispatchRecord, Decimal], ...],
        through: int,
    ) -> tuple[TpSlice | None, tuple[str, ...]]:
        result = None
        unresolved: list[str] = []
        for binding, row, quantity in sorted(targets, key=lambda item: item[0].target.through):
            if not isinstance(binding, PaperTakeProfitBindingV1):
                # V2 carries actual parts/full-order proofs into the ordered
                # allocation fold. Its completed mask may legitimately be
                # out of order; legacy through is not a V2 debt predicate.
                continue
            if quantity != row.quantity or binding.target.through <= through:
                continue
            if binding.prior_through != through:
                unresolved.append(row.request_hash)
                continue
            result, through = binding.bind(row), binding.target.through
        return result, tuple(sorted(unresolved))

    @staticmethod
    def _with_tp_debt(
        cut: ManagementOpeningFillCut, unresolved: tuple[str, ...]
    ) -> ManagementOpeningFillCut:
        return replace(
            cut,
            cursor=replace(
                cut.cursor,
                unresolved_take_profits=tuple(
                    sorted(set(cut.cursor.unresolved_take_profits) | set(unresolved))
                ),
            ),
        )

    def opening(
        self, managed: ManagedTrade, *, take_profit_kind: TakeProfitKind | None = None
    ) -> tuple[ManagementOpeningFillCut, TpSlice | None]:
        """Baseline includes actual reductions, never a minted zero or Qfirst subtraction."""
        cut, management, targets = self._fills(managed)
        if management:
            raise PaperFillProgressUnavailableError(
                "PAPER_MANAGEMENT_PREOPEN_COMMAND_HISTORY_UNKNOWN"
            )
        target, unresolved = self._completed_target(targets, 0)
        cut = self._with_tp_debt(cut, unresolved)
        if (
            take_profit_kind is not None
            and cut.fills
            and not any(
                row.key.purpose is DispatchPurpose.PROTECT_TP
                and row.scope == self.trade.scope
                and row.instrument == self.trade.key
                and (
                    row.trade_id == self.trade.trade_id
                    or (row.trade_id is None and row.key.intent_id == managed.entry.intent_id)
                )
                for row in self.dispatches
            )
        ):
            cut = replace(
                cut,
                take_profit_kind=take_profit_kind,
                cursor=replace(cut.cursor, allocation_fill_id=cut.fills[-1].identity),
            )
        return cut, target

    async def deliver(
        self, runtime: NativeManagementRuntime, *, trade_ref: str, journal_deadline_ns: int
    ) -> ManagementRecord:
        """After Paper FULL/outside locks, observe original MGT then external fill FULL.

        Cancellation collects this invocation's exact original slot before it
        propagates. Foreign BUSY leaves that owner's slot intact. The source
        retains/redelivers this same cut; this leaf starts no replacement task.
        """
        record = await _collect_fill_observation(
            runtime,
            ("snapshot", trade_ref, journal_deadline_ns),
            lambda: runtime.snapshot_async(trade_ref, journal_deadline_ns=journal_deadline_ns),
        )
        cut, management, targets = self._fills(record.trade)
        for dispatch, order in management:
            command = next(
                (
                    item.command
                    for item in record.pending
                    if item.command.intent.intent_id == dispatch.key.intent_id
                ),
                None,
            )
            if command is None:
                if dispatch.key.intent_id not in record.completed_ids:
                    raise PaperFillProgressUnavailableError(
                        "PAPER_MANAGEMENT_ORIGINAL_COMMAND_REQUIRED"
                    )
                continue
            progress = NativePaperManagementExecution._order_progress(  # noqa: SLF001 -- Reuse the original command/order/dispatch binding, not an ACK adapter.
                command, order, dispatch, self.saved.audit_sequence
            )
            record = await _collect_fill_observation(
                runtime,
                ("progress", trade_ref, progress, journal_deadline_ns),
                partial(
                    runtime.progress, trade_ref, progress, journal_deadline_ns=journal_deadline_ns
                ),
            )
        target, unresolved = self._completed_target(targets, record.state.tp_filled)
        cut = self._with_tp_debt(cut, unresolved)
        return await _collect_fill_observation(
            runtime,
            ("external_fills", trade_ref, cut, target, journal_deadline_ns),
            lambda: runtime.observe_external_fills(
                trade_ref, cut, take_profit=target, journal_deadline_ns=journal_deadline_ns
            ),
        )
