"""P5 S9: original restore math over a current, physically joined PAPER census.

These frozen values are DATA. The Source retains the actual recovery operation
and checks its Task, owners, Writer and current census before publication.
The durable STATE and its recovery records are committed by that same Writer.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from fractions import Fraction
from hashlib import sha256
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from trader.execution.protection import Cover, ProtectionStatus
from trader.recon.recovery import BookFacts, restore_book
from trader.risk.memory_store import PreparedStateEvents
from trader.risk.native_paper import (
    NativePaperMachineSnapshot,
)
from trader.store.repos.paper import _NativeFlatHistory
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import AlgoStatus, OrderStatus, PositionDirection, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.exec_machine import (
    TERMINAL,
    AlgoState,
    EvidenceSource,
    OrderRecord,
    OrderState,
    PendingOp,
    TradeState,
)
from trader_domain.paper_cash import cash_scalar
from trader_domain.paper_financial import native_paper_projection
from trader_domain.paper_observation import PaperObservationHeldError
from trader_domain.paper_ports import PaperIntentContext, PaperSaved, encode_state
from trader_domain.risk_book import RiskScope, _down
from trader_domain.risk_inputs import (
    PaperWorkingEntry,
    RealizedResult,
    TradeOutcome,
    WorkingEntryState,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationItem, ReservationPhase, reservation_views
from trader_domain.risk_sizing import KellyTerms, kelly_cap, kelly_start
from trader_domain.risk_state import (
    DAY_NS,
    KellyBucket,
    RiskObservation,
    RiskPolicy,
    RiskState,
    StateStatus,
    StateTransition,
    TripKind,
    evaluate_trips,
    transition_records,
)
from trader_domain.venue_models import VenueIncome
from trader_domain.venues import margin_model_of, require_binance_segment

if TYPE_CHECKING:
    import asyncio
    from collections.abc import Callable
    from decimal import Decimal

    from trader.adapters.paper.venue import PaperVenue
    from trader.risk.cash import OpeningCashRequirement
    from trader.risk.memory_store import AdmissionStamp, CashHoldView
    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_protection import NativePaperProtectionCensus
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.clock import Clock
    from trader_domain.paper_financial import PaperFinancialCut, PaperNativeProjection
    from trader_domain.paper_ports import PaperEngineRecord
    from trader_domain.risk_records import RiskEventRecord, RiskStateRecord
    from trader_domain.venues import MarginModel


_NS_PER_MS = 1_000_000
_PROTECTION_CHECKPOINT_SIZE = 3


class NativePaperRecoveryUnavailableError(RuntimeError):
    """A real recovery input/lineage is missing; existing state stays held."""


class NativePaperRecoveryHeldError(NativePaperRecoveryUnavailableError, PaperObservationHeldError):
    """A current physical census has outstanding obligations; no S9 is published."""


@dataclass(frozen=True, slots=True, eq=False)
class NativePaperRecoveryObservation:
    """One Source-checked read image, not the proof that the read happened.

    ``pending_effects`` and ``unresolved_dispatches`` must come from the actual
    verified machine/effect read in this SAME physical census.  An empty tuple
    supplied by a caller cannot stand in for either original producer.
    """

    history: _NativeFlatHistory
    machine: NativePaperMachineSnapshot
    expected: AdmissionStamp
    states: tuple[RiskState, ...]
    cash_holds: tuple[object, ...]
    pending_effects: tuple[object, ...]
    unresolved_dispatches: tuple[DispatchKey, ...]
    corrected_now_ns: int
    protection: NativePaperProtectionCensus | None = None
    # Calculation DATA captured from the same original Root receipt/record join.
    cash_requirements: tuple[OpeningCashRequirement, ...] = ()
    observe_only: bool = False
    risk_policy: RiskPolicy = field(default_factory=RiskPolicy)
    outcomes: tuple[TradeOutcome, ...] | None = None
    kelly_terms: KellyTerms | None = None


@dataclass(frozen=True, slots=True, eq=False)
class NativePaperRecoveryCut:
    """Recovery data and the retained Task, resource owners and absolute horizon."""

    source: NativePaperFinancialSource
    runtime: NativePaperRuntime
    repository: NativePaperRiskRepository
    before: object
    task: asyncio.Task[object]
    writer: WriterConnection
    controller: object
    clock: Clock
    configuration: object
    venues: tuple[PaperVenue, ...]
    venue_inputs: tuple[tuple[object, ...], ...]
    observation: NativePaperRecoveryObservation
    unit_json: bytes
    deadline_ns: int


def _require_closed_obligations(observed: NativePaperRecoveryObservation) -> None:
    """Effects and unknown sends cannot be settled by the later cash/exposure join."""
    if observed.pending_effects or observed.unresolved_dispatches:
        raise NativePaperRecoveryHeldError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")


def _joined_flat_census(observed: NativePaperRecoveryObservation) -> None:  # noqa: C901, PLR0912 -- Preserve restoration's full census; ongoing observation keeps the common physical joins.
    """Refusal-only DATA checks after Source's physical/owner authentication."""
    history, machine = observed.history, observed.machine
    if (
        type(history) is not _NativeFlatHistory
        or type(machine) is not NativePaperMachineSnapshot
        or type(observed.pending_effects) is not tuple
        or type(observed.unresolved_dispatches) is not tuple
        or type(observed.cash_holds) is not tuple
        or type(observed.cash_requirements) is not tuple
        or type(observed.states) is not tuple
    ):
        raise NativePaperRecoveryUnavailableError(
            "PAPER_RECOVERY_COMPLETE_PHYSICAL_CENSUS_REQUIRED"
        )
    source = history.risk
    if (
        source is None
        or history.financial is None
        or len(history.latest) != len(history.scopes)
        or not history.scopes
        or any(type(saved) is not PaperSaved for saved in history.latest)
    ):
        raise NativePaperRecoveryUnavailableError(
            "PAPER_RECOVERY_COMPLETE_PHYSICAL_CENSUS_REQUIRED"
        )
    projection = native_paper_projection(source)
    cut = projection.cut
    if (
        cut != history.financial
        or source.risk_publication_id != machine.publication_id
        or source.risk_revision != observed.expected.revision
        or source.risk_audit_head != observed.expected.audit_head
        or observed.expected.book is not RiskBook.PAPER
        or type(observed.corrected_now_ns) is not int
        or observed.corrected_now_ns < cut.inputs.utc_ns
        or cut.unpublished_scopes
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
    if not observed.observe_only:
        _require_closed_obligations(observed)
    try:
        _ = (*(require_binance_segment(pool.segment) for pool in cut.pools),)
    except ValueError:
        raise NativePaperRecoveryUnavailableError(
            "PAPER_RECOVERY_SUPPORTED_ACCOUNTING_SCOPE_REQUIRED"
        ) from None
    if any(pool.segment is not ContractVenue.USD_M or pool.asset != "USDT" for pool in cut.pools):
        raise NativePaperRecoveryUnavailableError(
            "PAPER_RECOVERY_SUPPORTED_ACCOUNTING_SCOPE_REQUIRED"
        )
    saved_states = tuple(saved.transition.state for saved in history.latest if saved is not None)
    if (
        tuple(row.scope for row in saved_states) != history.scopes
        or tuple(encode_state(row) for row in saved_states)
        != tuple(encode_state(row) for row in cut.states)
        or any(row.scope.book is not RiskBook.PAPER for row in saved_states)
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_ORIGINAL_SAVED_PAIR_REQUIRED")
    expected_scopes = {RiskScope.aggregate(), *(RiskScope.of_venue(row.venue) for row in cut.pools)}
    if (
        {state.scope for state in observed.states} != expected_scopes
        or len(observed.states) != len(expected_scopes)
        or any(
            state.book is not RiskBook.PAPER
            or not state.durable
            or not cut.genesis_utc_ns <= state.last_observed_ns <= observed.corrected_now_ns
            for state in observed.states
        )
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_ORIGINAL_STATE_SCOPES_REQUIRED")
    if observed.observe_only:
        if any(
            state.status is not StateStatus.RESTORED
            or state.ledger.total_hwm_nav is None
            or state.day.start_equity is None
            for state in observed.states
        ):
            raise NativePaperRecoveryHeldError("PAPER_OBSERVATION_RESTORED_BASELINE_REQUIRED")
        return
    # Original tombstones remain.  FILLED coverage is not released here, and a
    # terminal order never substitutes for the actual receiver/effect closure.
    reservations = reservation_views(projection.reservation_ledger)
    has_filled_history = any(engine.fills for row in saved_states for engine in row.engines)
    if has_filled_history:
        _joined_nonflat_census(observed, projection)
    elif observed.cash_holds:
        raise NativePaperRecoveryHeldError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
    elif (
        reservations.views
        or reservations.blocks_new_increases
        or any(account.positions or account.working_entries for account in projection.accounts)
        or any(engine.quantity != 0 for row in saved_states for engine in row.engines)
        or any(
            amount != 0
            for pool in cut.pools
            for amount in (
                pool.posted_margin,
                pool.pending_margin,
                pool.undispatched_reservation_margin,
                pool.isolated_debt,
                pool.unrealized_pnl,
            )
        )
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_FLAT_CLOSED_OBLIGATIONS_REQUIRED")
    orders = tuple(
        TypeAdapter(OrderRecord).validate_json(raw, strict=True) for _, raw in machine.orders
    )
    # The original Source/Writer census has already verified these exact Saved
    # rows. A never-primary market tick is operating history, not pristine GENESIS.
    observed_flat_market = (
        not orders
        and not machine.dispatches
        and not machine.dispatch_states
        and not projection.reservation_ledger.items
        and not cut.inputs.reservation_ledger.items
        and not cut.inputs.intents
        and not cut.inputs.flows
        and not cut.inputs.day_openings
        and not cut.inputs.registered_authorities
        and not cut.fill_ids
        and not cut.income_ids
        and not cut.settlements
        and any(
            saved is not None and saved.transition.operation == "MARKET" and saved.revision > 1
            for saved in history.latest
        )
        and all(
            saved is not None
            and saved.revision == saved.transition.expected_revision + 1
            and (
                (
                    saved.transition.operation == "GENESIS"
                    and saved.revision == 1
                    and saved.transition.state.wire_counter == 0
                )
                or (
                    saved.transition.operation == "MARKET"
                    and saved.revision > 1
                    and saved.transition.state.wire_counter > 0
                )
            )
            and not saved.transition.orders
            and not saved.transition.fills
            and not saved.transition.events
            and not saved.transition.state.contexts
            for saved in history.latest
        )
        and not any(
            engine.collateral != 0
            or engine.quantity != 0
            or engine.entry_price is not None
            or engine.orders
            or engine.algos
            or engine.fills
            or engine.income
            or engine.funding_ids
            or engine.native_allocation is None
            or engine.native_allocation.selected_leverage is not None
            or engine.native_allocation.principal != 0
            for state in saved_states
            for engine in state.engines
        )
    )
    if (not orders and not observed_flat_market) or any(
        row.state not in TERMINAL or row.pending_op is not PendingOp.NONE for row in orders
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_COMPLETED_PRIMARY_REQUIRED")
    order_keys = {key for key, _ in machine.orders}
    if any(
        key.purpose is DispatchPurpose.PRIMARY and key not in order_keys
        for key, _ in machine.dispatches
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_COMPLETE_ORDER_CENSUS_REQUIRED")


def _working_reservation_data(
    key: DispatchKey,
    order: OrderRecord,
    context: PaperIntentContext,
    reservation: ReservationItem,
    working: PaperWorkingEntry,
) -> None:
    """Refuse a changed working-order/reservation DATA join; grant no recovery.

    The caller still owes the original SENT/native Saved census, authenticated
    current durable QUERY and effect/protection closure, and its pre-FULL twin.
    A QUERY enum, this helper's return or a copied row supplies none of those.
    This check neither releases filled exposure nor prorates the original margin.
    """
    if (
        type(key) is not DispatchKey
        or type(order) is not OrderRecord
        or type(context) is not PaperIntentContext
        or type(reservation) is not ReservationItem
        or type(working) is not PaperWorkingEntry
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_WORKING_DATA_TYPES_REQUIRED")
    if (
        key.purpose is not DispatchPurpose.PRIMARY
        or order.scope.book is not RiskBook.PAPER
        or order.state not in {OrderState.ACKED, OrderState.PARTIALLY_FILLED}
        or order.pending_op is not PendingOp.NONE
        or order.last_source is not EvidenceSource.QUERY
        or order.order_id is None
        or context.dispatch_key != key
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_WORKING_QUERY_DATA_REQUIRED")
    original, binding = reservation.spec.original, reservation.binding
    quantity, filled = Fraction(order.quantity), Fraction(order.cumulative_quantity)
    remainder = quantity - filled
    if (
        reservation.phase is not ReservationPhase.DISPATCHED
        or reservation.conflicts
        or binding is None
        or remainder <= 0
        or original.intent_id != key.intent_id
        or original.book is not RiskBook.PAPER
        or original.key != order.key
        or reservation.spec.scope.venue is not order.scope.venue_id
        or context.reservation_id != original.reservation_id
        or Fraction(original.quantity) != quantity
        or reservation.known_filled_units != filled
        or reservation.unfilled_units != remainder
        or reservation.retained_units != quantity
        or binding.book is not RiskBook.PAPER
        or binding.key != order.key
        or binding.client_order_id != order.client_id
        or binding.trade_ref != original.trade_ref
    ):
        raise NativePaperRecoveryUnavailableError(
            "PAPER_RECOVERY_WORKING_RESERVATION_CONSERVATION_REQUIRED"
        )
    if (
        working.state is not WorkingEntryState.WORKING
        or working.key != order.key
        or working.client_order_id != order.client_id
        or working.direction is not original.direction
        or Fraction(working.quantity) != remainder
        or working.stop_price != original.stop_price
        or working.trade_ref != original.trade_ref
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_WORKING_REMAINDER_REQUIRED")


def _nonflat_covers(observed: NativePaperRecoveryObservation) -> tuple[Cover, ...]:
    """Decode original replay DATA only after the Source's same-Writer join.

    A checkpoint alone is never an effect acknowledgement. The Source includes
    the complete census in its issued cut and the Store rechecks it before FULL.
    """
    census = observed.protection
    if census is None:
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_PROTECTION_CENSUS_REQUIRED")
    from trader.store.repos.paper_protection import (  # noqa: PLC0415 -- Optional nonflat producer; flat recovery keeps its original imports.
        NativePaperProtectionCensus,
    )

    if (
        type(census) is not NativePaperProtectionCensus
        or census.publication_id != observed.machine.publication_id
        or type(census.checkpoints) is not tuple
        or type(census.pending_primary) is not tuple
        or type(census.unresolved_dispatches) is not tuple
        or census.pending_primary
        or census.unresolved_dispatches
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_PROTECTION_CLOSURE_REQUIRED")
    adapter = TypeAdapter(Cover)
    covers: list[Cover] = []
    for cell in census.checkpoints:
        if (
            type(cell) is not tuple
            or len(cell) != _PROTECTION_CHECKPOINT_SIZE
            or type(cell[0]) is not str
            or type(cell[1]) is not str
            or type(cell[2]) is not bytes
            or sha256(cell[2]).hexdigest() != cell[1]
        ):
            raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_ORIGINAL_COVER_REQUIRED")
        cover = adapter.validate_json(cell[2], strict=True)
        if (
            canonical_bytes(loads_strict(adapter.dump_json(cover))) != cell[2]
            or cover.trade.trade_id != cell[0]
            or cover.closing is not None
            or cover.close_owed is not None
            or cover.cancels_owed
            or cover.retry_pending
            or cover.depth != 0
            or cover.extras
            or (
                cover.trade.open_quantity > 0
                and (
                    cover.status is not ProtectionStatus.VERIFIED
                    or cover.trade.state is not TradeState.OPEN_PROTECTED
                )
            )
            or (
                cover.trade.open_quantity == 0
                and (
                    cover.status is not ProtectionStatus.FLAT
                    or cover.trade.state is not TradeState.CLOSED
                )
            )
        ):
            raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_CURRENT_COVER_REQUIRED")
        covers.append(cover)
    if not covers or len({cover.trade.trade_id for cover in covers}) != len(covers):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_COMPLETE_COVER_CENSUS_REQUIRED")
    return tuple(covers)


def _nonflat_native_fills(observed: NativePaperRecoveryObservation, cover: Cover) -> None:
    """Join the desk's entry-only fills and the trade's full entry/reduction ID ledger."""
    trade = cover.trade
    saved = next(
        (
            row
            for row in observed.history.latest
            if row is not None and row.transition.scope == trade.scope
        ),
        None,
    )
    if saved is None:
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_ORIGINAL_SAVED_PAIR_REQUIRED")
    reducing = {
        order.order_id: order.request
        for engine in saved.transition.state.engines
        if engine.profile.key == trade.key
        for order in engine.orders
        if order.request.dispatch_key.intent_id == cover.binding.intent_id
        and order.request.dispatch_key.purpose is not DispatchPurpose.PRIMARY
        and order.request.reduce_only
        and order.ownership is Ownership.OWN
    }
    entry_fills = tuple(
        row.fill
        for row in saved.transition.fills
        if row.fill.key == trade.key and row.fill.client_id in trade.entry_client_ids
    )
    reducing_fills = tuple(
        row.fill
        for row in saved.transition.fills
        if row.fill.key == trade.key and row.fill.order_id in reducing
    )
    fill_ids = {(row.order_id, row.trade_id) for row in (*entry_fills, *reducing_fills)}
    if (
        not entry_fills
        or len(fill_ids) != len(entry_fills) + len(reducing_fills)
        or len(cover.fills) != len(entry_fills)
        or sorted(cover.fills, key=lambda row: (row.order_id, row.trade_id))
        != sorted(entry_fills, key=lambda row: (row.order_id, row.trade_id))
        or set(trade.fill_ids) != fill_ids
        or any(
            row.scope != trade.scope
            or row.ownership is not Ownership.OWN
            or row.side is not trade.entry_side
            for row in entry_fills
        )
        or any(
            row.scope != trade.scope
            or row.ownership is not Ownership.OWN
            or row.side is trade.entry_side
            or row.client_id != reducing[row.order_id].client_id
            or row.side is not reducing[row.order_id].side
            for row in reducing_fills
        )
        or sum((Fraction(row.quantity) for row in entry_fills), Fraction(0))
        != Fraction(trade.filled_quantity)
        or sum((Fraction(row.quantity) for row in reducing_fills), Fraction(0))
        != Fraction(trade.reduced_quantity)
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_COMPLETE_NATIVE_FILLS_REQUIRED")


def _nonflat_primary_join(
    observed: NativePaperRecoveryObservation, covers: tuple[Cover, ...]
) -> None:
    """Join each retained entry fill to its actual terminal PRIMARY and reservation."""
    source = observed.history.risk
    if source is None:
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
    orders = tuple(
        (key, TypeAdapter(OrderRecord).validate_json(raw, strict=True))
        for key, raw in observed.machine.orders
    )
    covered: set[DispatchKey] = set()
    ledger = source.reservation_ledger
    for cover in covers:
        trade = cover.trade
        entries = tuple(
            (key, order)
            for key, order in orders
            if key.purpose is DispatchPurpose.PRIMARY
            and key.intent_id == cover.binding.intent_id
            and order.scope == trade.scope
            and order.key == trade.key
            and order.client_id in trade.entry_client_ids
        )
        if (
            not entries
            or {row.client_id for _, row in entries} != set(trade.entry_client_ids)
            or any(key in covered for key, _ in entries)
            or any(
                row.state not in TERMINAL or row.pending_op is not PendingOp.NONE
                for _, row in entries
            )
            or sum((Fraction(row.cumulative_quantity) for _, row in entries), Fraction(0))
            != Fraction(trade.filled_quantity)
        ):
            raise NativePaperRecoveryUnavailableError(
                "PAPER_RECOVERY_ORIGINAL_FILLED_PRIMARY_REQUIRED"
            )
        # Rechecks retain never-dispatched EXPIRED approvals as zero-unit
        # history. Match the current held exposure, as reservation_views does;
        # UNKNOWN/conflicted and any extra retained item remain in this census.
        retained = tuple(
            item
            for item in ledger.items
            if item.spec.original.intent_id == cover.binding.intent_id and item.retained_units > 0
        )
        if (
            len(retained) != 1
            or retained[0].phase is not ReservationPhase.TERMINAL_PENDING_RECONCILIATION
            or retained[0].unfilled_units != 0
            or retained[0].known_filled_units != Fraction(trade.filled_quantity)
            or retained[0].retained_units != Fraction(trade.filled_quantity)
            or retained[0].binding is None
            or retained[0].binding.client_order_id not in trade.entry_client_ids
            or retained[0].spec.scope.venue is not trade.scope.venue_id
            or retained[0].spec.original.key != trade.key
            or retained[0].spec.original.direction
            is not (
                PositionDirection.LONG if trade.entry_side is Side.BUY else PositionDirection.SHORT
            )
            or retained[0].spec.original.stop_price != cover.binding.trade.stop.trigger_price
        ):
            raise NativePaperRecoveryUnavailableError(
                "PAPER_RECOVERY_ORIGINAL_FILLED_RESERVATION_REQUIRED"
            )
        _nonflat_native_fills(observed, cover)
        covered.update(key for key, _ in entries)
    filled = {
        key
        for key, row in orders
        if key.purpose is DispatchPurpose.PRIMARY and row.cumulative_quantity != 0
    }
    if covered != filled or any(
        item.retained_units != 0
        and item.spec.original.intent_id not in {cover.binding.intent_id for cover in covers}
        for item in ledger.items
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_COMPLETE_FILLED_CENSUS_REQUIRED")


def _nonflat_open_cover(cover: Cover, engine: PaperEngineRecord) -> str:
    """Match the actual working native stop; historical VERIFIED is insufficient."""
    trade, algo = cover.trade, cover.algo
    if (
        cover.status is not ProtectionStatus.VERIFIED
        or trade.state is not TradeState.OPEN_PROTECTED
        or trade.protection_verified_mono_ns is None
        or trade.first_fill_mono_ns is None
        or algo is None
        or algo.state is not AlgoState.ACKED
        or algo.pending_op is not PendingOp.NONE
        or algo.algo_id is None
        or algo.request.scope != trade.scope
        or algo.request.key != trade.key
        or algo.request.side is trade.entry_side
        or algo.request.price_protect
        or not (
            algo.request.close_position
            or (
                algo.request.reduce_only
                and algo.request.quantity is not None
                and algo.request.quantity >= trade.open_quantity
            )
        )
    ):
        raise NativePaperRecoveryUnavailableError(
            "PAPER_RECOVERY_CURRENT_NATIVE_PROTECTION_REQUIRED"
        )
    actual = tuple(row for row in engine.algos if row.request.client_id == algo.client_id)
    # The saved native request has already consumed its authority. Compare the
    # complete original request with only that exact documented field removed.
    if (
        len(actual) != 1
        or actual[0].status is not AlgoStatus.NEW
        or actual[0].algo_id != algo.algo_id
        or actual[0].request != algo.request.model_copy(update={"envelope": None})
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_SAVED_STOP_JOIN_REQUIRED")
    return algo.client_id


def _nonflat_positions(observed: NativePaperRecoveryObservation, covers: tuple[Cover, ...]) -> None:
    """Reconcile every saved position against complete original fills and covers."""
    matched: set[str] = set()
    for saved in observed.history.latest:
        if saved is None:
            raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_ORIGINAL_SAVED_PAIR_REQUIRED")
        for engine in saved.transition.state.engines:
            own = tuple(
                cover
                for cover in covers
                if cover.trade.scope == saved.transition.scope
                and cover.trade.key == engine.profile.key
            )
            matched.update(cover.trade.trade_id for cover in own)
            signed = sum(
                (
                    Fraction(cover.trade.open_quantity)
                    * (1 if cover.trade.entry_side is Side.BUY else -1)
                    for cover in own
                ),
                Fraction(0),
            )
            native = tuple(
                row.fill for row in saved.transition.fills if row.fill.key == engine.profile.key
            )
            native_net = sum(
                (Fraction(row.quantity) * (1 if row.side is Side.BUY else -1) for row in native),
                Fraction(0),
            )
            if signed != Fraction(engine.quantity) or native_net != signed:
                raise NativePaperRecoveryUnavailableError(
                    "PAPER_RECOVERY_NATIVE_POSITION_QUANTITY_CHANGED"
                )
            active: set[str] = set()
            for cover in own:
                if cover.trade.open_quantity == 0:
                    if (
                        cover.status is not ProtectionStatus.FLAT
                        or cover.trade.state is not TradeState.CLOSED
                    ):
                        raise NativePaperRecoveryUnavailableError(
                            "PAPER_RECOVERY_ORIGINAL_CLOSED_TRADE_REQUIRED"
                        )
                else:
                    active.add(_nonflat_open_cover(cover, engine))
            working = {
                row.request.client_id for row in engine.algos if row.status is AlgoStatus.NEW
            }
            if active != working or any(
                row.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
                for row in engine.orders
            ):
                raise NativePaperRecoveryUnavailableError(
                    "PAPER_RECOVERY_COMPLETE_WORKING_CENSUS_REQUIRED"
                )
    if matched != {cover.trade.trade_id for cover in covers}:
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_COVER_POSITION_SCOPE_CHANGED")


def _retained_cash_exposure(
    cut: PaperFinancialCut, engine: PaperEngineRecord, cover: Cover, item: ReservationItem
) -> bool:
    """Retain a whole hold against current exposure or its proved completed lifetime."""
    trade = cover.trade
    if trade.open_quantity > 0:
        return engine.quantity != 0
    binding = item.binding
    if (
        cover.status is not ProtectionStatus.FLAT
        or trade.state is not TradeState.CLOSED
        or trade.reduced_quantity != trade.filled_quantity
        or item.phase is not ReservationPhase.TERMINAL_PENDING_RECONCILIATION
        or item.conflicts
        or item.unfilled_units != 0
        or item.retained_units != item.known_filled_units
        or binding is None
    ):
        return False
    completed = tuple(
        row
        for row in cut.completed_roundtrips or ()
        if row.trade_ref == trade.trade_id
        and row.key == trade.key
        and row.direction is trade.entry_side
    )
    settlements = tuple(
        row
        for row in cut.settlements
        if row.reservation_id == item.spec.original.reservation_id and row.key == trade.key
    )
    if len(completed) != 1 or len(settlements) != 1:
        return False
    lifetime, settlement = completed[0], settlements[0]
    legs = tuple(
        leg
        for leg in lifetime.opening_legs
        if leg.client_order_id == binding.client_order_id
        and leg.dispatch_key.intent_id == cover.binding.intent_id
    )
    closed_order_ids = {
        order_id for order_id, fill_id in trade.fill_ids if fill_id == lifetime.closing_fill_id
    }
    entry_order_ids = {
        fill.order_id for fill in cover.fills if fill.client_id == binding.client_order_id
    }
    return (
        bool(legs)
        and {leg.dispatch_key for leg in legs} == set(settlement.dispatch_keys)
        and sum((Fraction(leg.quantity) for leg in legs), Fraction(0)) == item.retained_units
        and Fraction(settlement.executed) == item.retained_units
        and settlement.pending == 0
        and set(settlement.order_ids) == entry_order_ids
        and any(
            order.order_id in closed_order_ids
            and order.ownership is Ownership.OWN
            and order.request.reduce_only
            and order.request.dispatch_key.intent_id == cover.binding.intent_id
            and order.request.dispatch_key.purpose is not DispatchPurpose.PRIMARY
            and order.request.side is not trade.entry_side
            for order in engine.orders
        )
    )


def _nonflat_cash_join(
    observed: NativePaperRecoveryObservation,
    projection: PaperNativeProjection,
    covers: tuple[Cover, ...],
) -> None:
    """Retain each whole original cash hold against its authenticated trade lifetime.

    Source captured each requirement from its stored receipt/context/record,
    independently of these summaries, after joining that Root to the FULL Store.
    This calculation does not release cash, prorate it, charge it again or grant
    recovery by itself. A completed native roundtrip can still retain its original H1 margin.
    """
    holds = cast("tuple[CashHoldView, ...]", observed.cash_holds)
    retained = tuple(
        item for item in projection.reservation_ledger.items if item.retained_units > 0
    )
    held = {hold.reservation_id: hold for hold in holds}
    originals = {
        requirement.reservation_spec.original.reservation_id: requirement
        for requirement in observed.cash_requirements
    }
    reservations = {item.spec.original.reservation_id: item for item in retained}
    if (
        len(held) != len(holds)
        or len(originals) != len(observed.cash_requirements)
        or len(reservations) != len(retained)
        or held.keys() != originals.keys()
        or held.keys() != reservations.keys()
    ):
        raise NativePaperRecoveryHeldError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
    for reservation_id, hold in held.items():
        item, requirement = reservations[reservation_id], originals[reservation_id]
        original, pool = item.spec.original, hold.paying_pool
        bound = tuple(cover for cover in covers if cover.binding.intent_id == original.intent_id)
        engines = tuple(
            engine
            for saved in observed.history.latest
            if saved is not None
            for engine in saved.transition.state.engines
            if engine.profile.key == original.key
        )
        actual_pool = tuple(
            row
            for row in projection.cut.pools
            if (row.venue, row.segment, row.asset) == (pool.venue, pool.segment, pool.asset)
        )
        if (
            len(bound) != 1
            or len(engines) != 1
            or len(actual_pool) != 1
            or not _retained_cash_exposure(projection.cut, engines[0], bound[0], item)
            or pool.book is not RiskBook.PAPER
            or pool.venue is not original.key.venue
            or pool.segment is not original.key.segment
            or pool.asset != engines[0].profile.margin_asset
            or requirement.reservation_spec != item.spec
            or requirement.paying_pool != pool
            or hold.native_amount != requirement.native_amount
            or hold.context_hash != requirement.expected_context_hash
            or hold.release_sha256 != requirement.expected_release_sha256
        ):
            raise NativePaperRecoveryHeldError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")


def _joined_nonflat_census(
    observed: NativePaperRecoveryObservation, projection: PaperNativeProjection
) -> None:
    """Observe original nonzero exposure; never clear or fabricate a reservation."""
    if any(account.working_entries for account in projection.accounts) or any(
        item.conflicts for item in projection.reservation_ledger.items
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_NONFLAT_UNRESOLVED_EXPOSURE")
    covers = _nonflat_covers(observed)
    _nonflat_primary_join(observed, covers)
    _nonflat_positions(observed, covers)
    _nonflat_cash_join(observed, projection, covers)


def _saved_income(saved: PaperSaved, asset: str) -> list[VenueIncome]:
    rows: list[VenueIncome] = []
    for engine in saved.transition.state.engines:
        if engine.profile.margin_asset != asset:
            raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_INCOME_ASSET_CHANGED")
        for index, fill in enumerate(engine.fills, 1):
            identity = f"PAPERF-{engine.profile.key.text}-{index}"
            rows.extend(
                VenueIncome(
                    scope=saved.transition.scope,
                    key=engine.profile.key,
                    transaction_id=f"{identity}:{kind}",
                    income_type=kind,
                    asset=asset,
                    amount=amount,
                    event_time_ms=fill.utc_ns // _NS_PER_MS,
                )
                for kind, amount in (
                    ("REALIZED_PNL", fill.realized_pnl),
                    ("COMMISSION", fill.commission.copy_negate()),
                )
            )
        rows.extend(
            VenueIncome(
                scope=saved.transition.scope,
                key=engine.profile.key,
                transaction_id=f"{engine.profile.key.text}:{income.transaction_id}",
                income_type=income.income_type,
                asset=asset,
                amount=income.amount,
                event_time_ms=income.utc_ns // _NS_PER_MS,
            )
            for income in engine.income
        )
    return rows


def _flow_income(
    observed: NativePaperRecoveryObservation, scope: RiskScope, asset: str
) -> list[VenueIncome]:
    history = observed.history
    cut = history.financial
    if cut is None:
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_FINANCIAL_CUT_REQUIRED")
    rows: list[VenueIncome] = []
    for flow in cut.inputs.flows:
        if scope.venue is not None and flow.venue is not scope.venue:
            continue
        owned = next(
            (
                saved
                for saved in history.latest
                if saved is not None and saved.transition.scope.venue_id is flow.venue
            ),
            None,
        )
        if owned is None or Fraction(flow.usd_price) != 1:
            raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_ORIGINAL_FLOW_ASSET_REQUIRED")
        # Original BookFacts uses milliseconds. Never move a real flow across
        # the original saved observation boundary during that projection.
        relevant = tuple(state for state in observed.states if state.scope == scope)
        rounded = flow.utc_ns // _NS_PER_MS * _NS_PER_MS
        if any(
            (flow.utc_ns >= state.last_observed_ns) != (rounded >= state.last_observed_ns)
            for state in relevant
        ):
            raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_EXACT_FLOW_TIME_REQUIRED")
        rows.append(
            VenueIncome(
                scope=owned.transition.scope,
                key=None,
                transaction_id=f"FLOW:{flow.flow_id}",
                income_type="TRANSFER",
                asset=asset,
                amount=flow.amount,
                event_time_ms=flow.utc_ns // _NS_PER_MS,
            )
        )
    return rows


def _income(observed: NativePaperRecoveryObservation, scope: RiskScope) -> tuple[VenueIncome, ...]:
    """Project original retained economic rows; this never books them again."""
    history = observed.history
    if history.financial is None:
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_FINANCIAL_CUT_REQUIRED")
    cut = history.financial
    pool_assets = {row.asset for row in cut.pools}
    # This is the original virtual USD-M accounting convention, not observed
    # FX or a fallback price. Other currencies need their real original join.
    if len(pool_assets) != 1 or any(Fraction(row.usd_price) != 1 for row in cut.pools):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_EXACT_ACCOUNTING_ASSET_REQUIRED")
    asset = next(iter(pool_assets))
    rows: list[VenueIncome] = []
    for saved in history.latest:
        if saved is not None and (
            scope.venue is None or saved.transition.scope.venue_id is scope.venue
        ):
            rows.extend(_saved_income(saved, asset))
    rows.extend(_flow_income(observed, scope, asset))
    if any(row.event_time_ms * _NS_PER_MS > observed.corrected_now_ns for row in rows) or len(
        {row.transaction_id for row in rows}
    ) != len(rows):
        raise NativePaperRecoveryUnavailableError(
            "PAPER_RECOVERY_COMPLETE_INCOME_TIME_OR_ID_CHANGED"
        )
    return tuple(sorted(rows, key=lambda row: (row.event_time_ms, row.transaction_id)))


def _liquidation_reviewed(state: RiskState, financial: PaperFinancialCut) -> bool:
    liquidation = state.trip(TripKind.LIQUIDATION)
    return liquidation is not None and any(
        fill.liquidation and fill.utc_ns >= liquidation.started_ns
        for row in financial.states
        for engine in row.engines
        if engine.quantity == 0
        and (state.scope.venue is None or engine.profile.key.venue is state.scope.venue)
        for fill in engine.fills
    )


def recovery_book_facts(
    observed: NativePaperRecoveryObservation,
) -> tuple[tuple[RiskScope, BookFacts], ...]:
    """Pure original-input projection, not evidence of reconciliation/issuance."""
    facts_kind = BookFacts
    _joined_flat_census(observed)
    financial = observed.history.financial
    source = observed.history.risk
    if financial is None or source is None:
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_FINANCIAL_CUT_REQUIRED")
    facts: list[tuple[RiskScope, BookFacts]] = []
    for state in observed.states:
        pools = tuple(
            pool
            for pool in financial.pools
            if state.scope.venue is None or pool.venue is state.scope.venue
        )
        income = _income(observed, state.scope)
        assets = {pool.asset for pool in pools}
        if len(assets) != 1:
            raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_EXACT_BOOK_ASSET_REQUIRED")
        equity = sum((pool.margin_terms.fraction() for pool in pools), Fraction(0))
        unrealized = sum((pool.unrealized_pnl_terms.fraction() for pool in pools), Fraction(0))
        midnight = observed.corrected_now_ns // DAY_NS * DAY_NS
        opening = None
        if financial.day_start_utc_ns == midnight:
            adjusted = sum(
                (
                    Fraction(cash_scalar(row.day_start_equity_usd))
                    for row in financial.account_graph.venues
                    if state.scope.venue is None or row.venue is state.scope.venue
                ),
                Fraction(0),
            )
            today_flows = sum(
                (
                    Fraction(row.amount) * Fraction(row.usd_price)
                    for row in financial.inputs.flows
                    if row.utc_ns >= midnight
                    and (state.scope.venue is None or row.venue is state.scope.venue)
                ),
                Fraction(0),
            )
            opening = _down(adjusted - today_flows)
        facts.append(
            (
                state.scope,
                facts_kind(
                    corrected_now_ns=observed.corrected_now_ns,
                    reconciled=True,
                    equity_asset=next(iter(assets)),
                    equity_now=_down(equity),
                    unrealized_now=_down(unrealized),
                    # Current flat is NOT evidence of the midnight position. A later
                    # actual original midnight producer can supply that closed fact.
                    unrealized_at_midnight=None,
                    income=income,
                    realized_results=_realized_results(observed, state.scope),
                    day_opening_equity=opening,
                    positions_open=any(
                        engine.quantity != 0
                        for row in financial.states
                        for engine in row.engines
                        if state.scope.venue is None
                        or engine.profile.key.venue is state.scope.venue
                    ),
                    engine_restart_checked=True,
                    reconciliation_corrected=True,
                    liquidation_reviewed=(
                        not observed.pending_effects
                        and not observed.unresolved_dispatches
                        and _liquidation_reviewed(state, financial)
                    ),
                    risk_policy=observed.risk_policy,
                    outcomes=observed.outcomes or (),
                    closed_equity=_closed_equity(observed, state.scope),
                ),
            )
        )
    return tuple(facts)


def _realized_results(
    observed: NativePaperRecoveryObservation, scope: RiskScope
) -> tuple[RealizedResult, ...]:
    financial = observed.history.financial
    if financial is None or financial.realized_closes is None:
        raise NativePaperRecoveryHeldError("PAPER_OBSERVATION_CLOSED_RESULT_HISTORY_REQUIRED")
    return tuple(
        RealizedResult(
            event_id=row.event_id,
            book=RiskBook.PAPER,
            venue=row.key.venue,
            at_ns=row.utc_ns,
            pnl_net=cash_scalar(row.net_usd_terms),
        )
        for row in financial.realized_closes
        if row.key.venue in scope.venues
    )


def _closed_equity(observed: NativePaperRecoveryObservation, scope: RiskScope) -> Decimal:
    financial = observed.history.financial
    if financial is None or financial.realized_closes is None:
        raise NativePaperRecoveryHeldError("PAPER_OBSERVATION_CLOSED_RESULT_HISTORY_REQUIRED")
    value = sum(
        (
            (row.seed_terms.fraction() + row.external_flows_terms.fraction())
            * Fraction(row.usd_price)
            for row in financial.pools
            if row.venue in scope.venues
        ),
        Fraction(0),
    )
    value += sum(
        (
            row.net_usd_terms.fraction()
            for row in financial.realized_closes
            if row.key.venue in scope.venues
        ),
        Fraction(0),
    )
    if value < 0:
        raise NativePaperRecoveryHeldError("PAPER_OBSERVATION_NONNEGATIVE_CLOSED_EQUITY_REQUIRED")
    return _down(value)


def _kelly_updated(
    state: RiskState, observed: NativePaperRecoveryObservation, closed: Decimal
) -> RiskState:
    outcomes = observed.outcomes
    if outcomes is None:
        return state  # Calculation DATA alone is not an issued Source performance fact.
    selected = tuple(
        row for row in outcomes if row.book is state.book and row.key.venue in state.scope.venues
    )
    if not set(state.outcomes_seen) <= {row.trade_ref for row in selected}:
        raise NativePaperRecoveryHeldError("PAPER_OUTCOME_COMPLETE_CONSUMED_HISTORY_REQUIRED")
    if not selected:
        return state
    terms = observed.kelly_terms
    if terms is None:
        raise NativePaperRecoveryHeldError("PAPER_OUTCOME_CURRENT_KELLY_TERMS_REQUIRED")
    terms = replace(terms, max_fraction=min(terms.max_fraction, state.working.risk_per_trade))
    buckets = {row.strategy_version_id: row.state for row in state.kelly}
    pooled = min((row.cap for row in buckets.values()), default=None)
    high = Fraction(closed) / state.ledger.units.fraction >= state.ledger.hwm_closed_nav.fraction
    for strategy in sorted({row.strategy_version_id for row in selected}):
        rows = tuple(row for row in selected if row.strategy_version_id == strategy)
        prior = buckets.get(strategy)
        if prior is not None and prior.trades > len(rows):
            raise NativePaperRecoveryHeldError("PAPER_OUTCOME_COMPLETE_KELLY_HISTORY_REQUIRED")
        fresh = prior is None or prior.trades < len(rows)
        if prior is None:
            prior = kelly_start(terms, at_utc_ns=rows[0].opened_utc_ns, pooled_cap=pooled)
        buckets[strategy] = kelly_cap(
            prior,
            rows,
            terms=terms,
            now_utc_ns=observed.corrected_now_ns,
            # Current terms may tighten on any observation. Only a new completed
            # trade may supply the evidence for a larger cap.
            at_closed_equity_high=high and fresh,
            pooled_cap=pooled,
        )
    return state.model_copy(
        update={
            "kelly": tuple(
                KellyBucket(strategy_version_id=strategy, state=value)
                for strategy, value in sorted(buckets.items())
            )
        }
    )


def _observe_current_states(
    observed: NativePaperRecoveryObservation,
) -> tuple[StateTransition, ...]:
    _joined_flat_census(observed)
    financial = observed.history.financial
    source = observed.history.risk
    if financial is None or source is None:
        raise NativePaperRecoveryHeldError("PAPER_OBSERVATION_FINANCIAL_CUT_REQUIRED")
    native_venues = {row.venue: row for row in financial.account_graph.venues}
    transitions = []
    for stored in observed.states:
        state = stored
        pools = tuple(
            row
            for row in financial.pools
            if state.scope.venue is None or row.venue is state.scope.venue
        )
        equity = sum((row.margin_terms.fraction() for row in pools), Fraction(0))
        venue = None if state.scope.venue is None else native_venues.get(state.scope.venue)
        opening = (
            _down(equity)
            if state.scope.venue is None
            else None
            if venue is None
            else cash_scalar(venue.day_start_equity_usd)
        )
        if financial.day_start_utc_ns != observed.corrected_now_ns // DAY_NS * DAY_NS:
            opening = None
        results = _realized_results(observed, state.scope)
        positions_open = any(
            engine.quantity != 0
            for row in financial.states
            for engine in row.engines
            if state.scope.venue is None or engine.profile.key.venue is state.scope.venue
        )
        # Flat means no position AND no possible pending exposure. Known working entries
        # remain valid observation inputs, but never start a drawdown flat-book clock.
        positions_open = (
            positions_open
            or any(
                row.pending_entries
                for row in financial.account_graph.venues
                if state.scope.venue is None or row.venue is state.scope.venue
            )
            or any(
                item.retained_units > 0
                and (state.scope.venue is None or item.spec.original.key.venue is state.scope.venue)
                for item in source.reservation_ledger.items
            )
        )
        reconciled = not observed.pending_effects and not observed.unresolved_dispatches
        flows = tuple(
            row
            for row in financial.inputs.flows
            if (state.scope.venue is None or row.venue is state.scope.venue)
            and "FLOW:" + row.flow_id not in state.flow_ids
        )
        if any(row.usd_price != 1 for row in flows):
            raise NativePaperRecoveryHeldError("PAPER_OBSERVATION_ORIGINAL_FLOW_UNIT_REQUIRED")
        if flows:
            total_flow = sum((Fraction(row.amount) for row in flows), Fraction(0))
            ledger = state.ledger.mark(_down(equity - total_flow))
            for flow in sorted(flows, key=lambda row: (row.utc_ns, row.flow_id)):
                ledger = ledger.flow(flow.amount)
            state = state.model_copy(
                update={
                    "ledger": ledger,
                    "flow_ids": (*state.flow_ids, *("FLOW:" + row.flow_id for row in flows)),
                }
            )
        if opening is not None and state.day.day_key == observed.corrected_now_ns // DAY_NS:
            state = state.model_copy(
                update={"day": state.day.model_copy(update={"start_equity": opening})}
            )
        closed = _closed_equity(observed, state.scope)
        state = _kelly_updated(state, observed, closed)
        reviewed = reconciled and _liquidation_reviewed(state, financial)
        transitions.append(
            evaluate_trips(
                state,
                RiskObservation(
                    now_ns=observed.corrected_now_ns,
                    equity=_down(equity),
                    closed_equity=closed,
                    outcomes=observed.outcomes or (),
                    realized_results=results,
                    day_opening_equity=opening,
                    positions_open=positions_open,
                    reconciled=reconciled,
                    reconciliation_corrected=reconciled,
                    liquidation_reviewed=reviewed,
                    active_conditions=tuple(
                        trip.kind
                        for trip in state.trips
                        if trip.condition_holds
                        and trip.kind
                        not in {
                            TripKind.DAILY_LOSS,
                            TripKind.DRAWDOWN,
                            TripKind.TOTAL_LOSS,
                            TripKind.LOSS_VELOCITY,
                            TripKind.CONSECUTIVE_LOSSES,
                            TripKind.ENGINE_FAULT,
                        }
                        and not (trip.kind is TripKind.RECON_UNRESOLVED and reconciled)
                        and not (trip.kind is TripKind.LIQUIDATION and reviewed)
                    ),
                ),
                observed.risk_policy,
            )
        )
    return tuple(transitions)


def prepare_operating_recovery(cut: NativePaperRecoveryCut) -> PreparedStateEvents:
    """Restore from the Source's current complete recovery census."""
    restore = restore_book
    observed = cut.observation
    if observed.observe_only:
        transitions = _observe_current_states(observed)
    else:
        facts = dict(recovery_book_facts(observed))
        transitions = tuple(
            restore(StateTransition(state=state), facts=facts[state.scope])
            for state in observed.states
        )
        transitions = tuple(
            row.model_copy(
                update={
                    "state": _kelly_updated(
                        row.state, observed, _closed_equity(observed, row.state.scope)
                    )
                }
            )
            for row in transitions
        )
    records: list[RiskEventRecord | RiskStateRecord] = []
    head = observed.expected.audit_head
    for transition in transitions:
        chunk = transition_records(transition, at_utc_ns=observed.corrected_now_ns, prev_hash=head)
        records.extend(chunk)
        head = chunk[-1].record_hash
    return PreparedStateEvents(
        observed.expected, tuple(row.state for row in transitions), tuple(records)
    )


@dataclass(frozen=True, slots=True, eq=False)
class NativePaperRecoveryOperations:
    """Plain recovery DATA operations consumed by the retained Source."""

    observation: type[NativePaperRecoveryObservation]
    cut: type[NativePaperRecoveryCut]
    prepare: Callable[[NativePaperRecoveryCut], PreparedStateEvents]
    fields: tuple[str, ...]
    observation_fields: tuple[str, ...]

    def segment_operations(
        self,
    ) -> tuple[Callable[[ContractVenue], ContractVenue], Callable[[ContractVenue], MarginModel]]:
        return require_binance_segment, margin_model_of


_NATIVE_OPERATING_RECOVERY_COMPLETION = NativePaperRecoveryOperations(
    NativePaperRecoveryObservation,
    NativePaperRecoveryCut,
    prepare_operating_recovery,
    tuple(field.name for field in fields(NativePaperRecoveryCut)),
    tuple(field.name for field in fields(NativePaperRecoveryObservation)),
)
