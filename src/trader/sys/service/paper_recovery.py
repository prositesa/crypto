"""P5 S9: original restore math over a current, physically joined PAPER census.

These frozen values are DATA.  The actual Source must authenticate its issued
cut, original owners and same Writer before calling this module and again in
the publication transaction.  Constructing or copying one never grants STATE,
SYSTEM, ENTRY, reconciliation, an audit receipt or a successful recovery.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from types import FunctionType
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from trader.admin.ctl.virtual_account import _LOCAL_FUNCTIONS as _SEGMENT_LOCAL_FUNCTIONS
from trader.admin.ctl.virtual_account import _NATIVE_GLOBALS as _SEGMENT_NATIVE_GLOBALS
from trader.execution.protection import Cover, ProtectionStatus
from trader.recon.recovery import (
    _NATIVE_PAPER_RECOVERY_MATH_COMPLETION,
    _PAPER_RECOVERY_MATH_CHECK_ROLE,
    _PAPER_RECOVERY_MATH_CHECK_SLOT,
    _PAPER_RECOVERY_MATH_KIND,
    _PaperRecoveryMathOriginals,
)
from trader.risk.memory_store import PreparedStateEvents
from trader.risk.native_paper import (
    NativePaperMachineSnapshot,
    _economic_backend_originals,
    _native_paper_issuer,
)
from trader.risk.paper_config import PaperConfigurationUnavailable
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
from trader_domain.paper_financial import native_paper_projection
from trader_domain.paper_ports import PaperIntentContext, PaperSaved, encode_state
from trader_domain.risk_book import RiskScope, _down
from trader_domain.risk_inputs import PaperWorkingEntry, WorkingEntryState
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationItem, ReservationPhase, reservation_views
from trader_domain.risk_state import RiskState, StateTransition, transition_records
from trader_domain.venue_models import VenueIncome

if TYPE_CHECKING:
    import asyncio
    from collections.abc import Callable

    from trader.adapters.paper.venue import PaperVenue
    from trader.recon.recovery import BookFacts
    from trader.risk.memory_store import AdmissionStamp
    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_protection import NativePaperProtectionCensus
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.clock import Clock
    from trader_domain.paper_financial import PaperNativeProjection
    from trader_domain.paper_ports import PaperEngineRecord
    from trader_domain.risk_records import RiskEventRecord, RiskStateRecord
    from trader_domain.venues import MarginModel


_NS_PER_MS = 1_000_000
_RECOVERY_CHECK_ROLE_SIZE = 5
_PROTECTION_CHECKPOINT_SIZE = 3


class NativePaperRecoveryUnavailableError(RuntimeError):
    """A real recovery input/lineage is missing; existing state stays held."""


def _original_recovery_math() -> tuple[type[BookFacts], Callable[..., StateTransition]]:
    """Use the independent defining class check before any getter/declaration."""
    if (
        _PAPER_RECOVERY_MATH_KIND is not _PaperRecoveryMathOriginals
        or type(_PaperRecoveryMathOriginals) is not type
        or type(_NATIVE_PAPER_RECOVERY_MATH_COMPLETION) is not _PaperRecoveryMathOriginals
    ):
        raise NativePaperRecoveryUnavailableError(
            "PAPER_RECOVERY_MATH_ORIGINAL_COMPLETION_REQUIRED"
        )
    raw = vars(_PAPER_RECOVERY_MATH_KIND).get("check")
    role = _PAPER_RECOVERY_MATH_CHECK_ROLE
    if (
        raw is not _PAPER_RECOVERY_MATH_CHECK_SLOT
        or type(raw) is not staticmethod
        or type(role) is not tuple
        or len(role) != _RECOVERY_CHECK_ROLE_SIZE
        or type(role[4]) is not tuple
    ):
        raise NativePaperRecoveryUnavailableError(
            "PAPER_RECOVERY_MATH_ORIGINAL_COMPLETION_REQUIRED"
        )
    check = raw.__func__
    if (
        type(check) is not FunctionType
        or check is not role[0]
        or check.__code__ is not role[1]
        or check.__globals__ is not role[2]
        or check.__closure__ is not role[3]
        or any(
            cell.cell_contents is not original
            for cell, original in zip(check.__closure__ or (), role[4], strict=True)
        )
    ):
        raise NativePaperRecoveryUnavailableError(
            "PAPER_RECOVERY_MATH_ORIGINAL_COMPLETION_REQUIRED"
        )
    return cast(
        "tuple[type[BookFacts], Callable[..., StateTransition]]",
        check(_NATIVE_PAPER_RECOVERY_MATH_COMPLETION),
    )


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


@dataclass(frozen=True, slots=True, eq=False)
class NativePaperRecoveryCut:
    """Private Source-registry key and exact capture members; never self-issued.

    The existing Source owns the issuance/retirement registry.  Its checker
    must validate the exact object and descriptor layout BEFORE reading these
    fields, then compare each original owner/member and canonical body before
    any getter, calculation or SQL.  No registry is introduced in this module.
    """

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


def _joined_flat_census(observed: NativePaperRecoveryObservation) -> None:
    """Refusal-only DATA checks after Source's physical/owner authentication."""
    history, machine = observed.history, observed.machine
    if (
        type(history) is not _NativeFlatHistory
        or type(machine) is not NativePaperMachineSnapshot
        or type(observed.pending_effects) is not tuple
        or type(observed.unresolved_dispatches) is not tuple
        or type(observed.cash_holds) is not tuple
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
    import sys as _diag_sys  # noqa: PLC0415 -- DIAG (temporary, to be reverted)

    _diag_fin = history.financial
    _diag = {
        "cut_ne_fin": cut != _diag_fin,
        "pub_ne": source.risk_publication_id != machine.publication_id,
        "rev_ne": source.risk_revision != observed.expected.revision,
        "head_ne": source.risk_audit_head != observed.expected.audit_head,
        "book_not_paper": observed.expected.book is not RiskBook.PAPER,
        "now_bad": type(observed.corrected_now_ns) is not int
        or observed.corrected_now_ns < cut.inputs.utc_ns,
        "unpublished": bool(cut.unpublished_scopes),
        "pending_effects": len(observed.pending_effects),
        "unresolved_dispatches": len(observed.unresolved_dispatches),
        "cash_holds": len(observed.cash_holds),
    }
    if _diag["cut_ne_fin"] and _diag_fin is not None:
        _diag["cut_fields_ne"] = [
            name
            for name in type(cut).model_fields
            if getattr(cut, name) != getattr(_diag_fin, name)
        ]
        _diag["inputs_fields_ne"] = [
            name
            for name in type(cut.inputs).model_fields
            if getattr(cut.inputs, name) != getattr(_diag_fin.inputs, name)
        ]
        _diag["utc"] = (cut.inputs.utc_ns, _diag_fin.inputs.utc_ns)
    print("DIAG-RECOVERY", repr(_diag)[:1500], file=_diag_sys.stderr, flush=True)
    if (
        cut != history.financial
        or source.risk_publication_id != machine.publication_id
        or source.risk_revision != observed.expected.revision
        or source.risk_audit_head != observed.expected.audit_head
        or observed.expected.book is not RiskBook.PAPER
        or type(observed.corrected_now_ns) is not int
        or observed.corrected_now_ns < cut.inputs.utc_ns
        or cut.unpublished_scopes
        or observed.pending_effects
        or observed.unresolved_dispatches
        or observed.cash_holds
    ):
        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
    require_binance_segment, _ = _NATIVE_OPERATING_RECOVERY_COMPLETION.segment_operations()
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
    # Original tombstones remain.  FILLED coverage is not released here, and a
    # terminal order never substitutes for the actual receiver/effect closure.
    reservations = reservation_views(projection.reservation_ledger)
    has_filled_history = any(engine.fills for row in saved_states for engine in row.engines)
    if has_filled_history:
        _joined_nonflat_census(observed, projection)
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
        retained = tuple(
            item for item in ledger.items if item.spec.original.intent_id == cover.binding.intent_id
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
        native = tuple(
            row.fill
            for saved in observed.history.latest
            if saved is not None and saved.transition.scope == trade.scope
            for row in saved.transition.fills
            if row.fill.key == trade.key and row.fill.client_id in trade.entry_client_ids
        )
        if (
            not native
            or len({(row.order_id, row.trade_id) for row in native}) != len(native)
            or len(cover.fills) != len(native)
            or sorted(cover.fills, key=lambda row: (row.order_id, row.trade_id))
            != sorted(native, key=lambda row: (row.order_id, row.trade_id))
            or set(trade.fill_ids) != {(row.order_id, row.trade_id) for row in native}
            or any(
                row.ownership is not Ownership.OWN or row.side is not trade.entry_side
                for row in native
            )
            or sum((Fraction(row.quantity) for row in native), Fraction(0))
            != Fraction(trade.filled_quantity)
        ):
            raise NativePaperRecoveryUnavailableError(
                "PAPER_RECOVERY_COMPLETE_NATIVE_FILLS_REQUIRED"
            )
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


def recovery_book_facts(
    observed: NativePaperRecoveryObservation,
) -> tuple[tuple[RiskScope, BookFacts], ...]:
    """Pure original-input projection, not evidence of reconciliation/issuance."""
    facts_kind, _restore = _original_recovery_math()
    _joined_flat_census(observed)
    financial = observed.history.financial
    if financial is None:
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
                ),
            )
        )
    return tuple(facts)


def prepare_operating_recovery(cut: NativePaperRecoveryCut) -> PreparedStateEvents:
    """Call original restore_book; Source must authenticate this cut BEFORE call."""
    _facts_kind, restore = _original_recovery_math()
    observed = cut.observation
    facts = dict(recovery_book_facts(observed))
    transitions = tuple(
        restore(StateTransition(state=state), facts=facts[state.scope]) for state in observed.states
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
    """Only the Store defining completion authenticates these finite DATA operations."""

    observation: type[NativePaperRecoveryObservation]
    cut: type[NativePaperRecoveryCut]
    prepare: Callable[[NativePaperRecoveryCut], PreparedStateEvents]
    check: Callable[[object], None]
    fields: tuple[str, ...]
    observation_fields: tuple[str, ...]

    (_segment_root_record,) = (
        expected for name, expected in _SEGMENT_LOCAL_FUNCTIONS if name == "_PAPER_SEGMENT_ROOT"
    )
    _segment_configuration = (
        _segment_root_record,
        _SEGMENT_LOCAL_FUNCTIONS,
        _SEGMENT_NATIVE_GLOBALS,
        (type, FunctionType, tuple, dict, str, len, any, zip, ValueError),
        NativePaperRecoveryUnavailableError,
        "PAPER_RECOVERY_SUPPORTED_ACCOUNTING_SCOPE_REQUIRED",
        PaperConfigurationUnavailable,
    )
    del _segment_root_record

    def segment_operations(
        self,
    ) -> tuple[Callable[[ContractVenue], ContractVenue], Callable[[ContractVenue], MarginModel]]:
        """Delegate only the earlier original guard held by the existing VA owner."""
        root, local_table, global_table, primitives, refusal, _scope_code, root_error = (
            self.__class__.__dict__["_segment_configuration"]
        )
        (
            kind_of,
            function_kind,
            tuple_kind,
            dict_kind,
            str_kind,
            length_of,
            any_true,
            paired,
            value_error,
        ) = primitives
        own_role = self.__class__.__dict__["_segment_helper_shape"]
        operation = own_role[0]
        if (
            operation.__code__ is not own_role[1]
            or operation.__globals__ is not own_role[2]
            or operation.__closure__ is not own_role[3]
            or operation.__defaults__ is not own_role[5]
            or operation.__kwdefaults__ is not own_role[6]
            or any_true(
                cell.cell_contents is not value
                for cell, value in paired(operation.__closure__ or (), own_role[4], strict=True)
            )
        ):
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        root_size, early_size, role_size, roles_size, binding_size = 2, 7, 7, 4, 3
        if (
            kind_of(root) is not tuple_kind
            or length_of(root) != root_size
            or kind_of(root[0]) is not tuple_kind
            or length_of(root[0]) != early_size
            or kind_of(root[0][0]) is not tuple_kind
            or length_of(root[0][0]) != roles_size
            or any_true(
                kind_of(role) is not tuple_kind
                or length_of(role) != role_size
                or kind_of(role[0]) is not function_kind
                for role in root[0][0]
            )
            or kind_of(root[0][2]) is not dict_kind
            or kind_of(root[0][3]) is not dict_kind
            or kind_of(root[0][4]) is not tuple_kind
            or kind_of(root[1]) is not tuple_kind
            or any_true(
                kind_of(binding) is not tuple_kind
                or length_of(binding) != binding_size
                or kind_of(binding[0]) is not dict_kind
                or kind_of(binding[1]) is not str_kind
                for binding in (*root[0][4], *root[1])
            )
        ):
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        early, bindings = root
        roles, declared, defining_scope, home, primitive_bindings, guard_row, absent = early
        if (
            home.get("_PAPER_SEGMENT_EARLY") is not early
            or home.get("_PAPER_SEGMENT_ROOT") is not root
            or home.get("_LOCAL_FUNCTIONS") is not local_table
            or home.get("_NATIVE_GLOBALS") is not global_table
            or not any_true(row is guard_row for row in global_table)
            or roles[0][0] is not guard_row[2]
            or defining_scope.get("_NATIVE_SEGMENT_SUPPLIER") is not declared
            or defining_scope.get("_native_segment_operations") is not roles[1][0]
            or home.get("_original_native_functions") is not roles[2][0]
            or home.get("_original_ordering_fields") is not roles[3][0]
            or any_true(
                scope.get(key, absent) is not value
                for scope, key, value in (*primitive_bindings, *bindings)
            )
            or any_true(
                current.__code__ is not code
                or current.__globals__ is not scope
                or current.__closure__ is not cells
                or current.__defaults__ is not defaults
                or current.__kwdefaults__ is not keywords
                or length_of(current.__closure__ or ()) != length_of(values)
                or any_true(
                    cell.cell_contents is not value
                    for cell, value in paired(current.__closure__ or (), values, strict=True)
                )
                for current, code, scope, cells, values, defaults, keywords in roles
            )
        ):
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        check, getter = roles[2][0], roles[1][0]
        try:
            check()
            guard, model = getter()
        except (value_error, root_error) as cause:
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from cause
        if guard is not roles[0][0]:
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        return guard, model

    _segment_helper_shape = (
        segment_operations,
        segment_operations.__code__,
        segment_operations.__globals__,
        segment_operations.__closure__,
        tuple(cell.cell_contents for cell in segment_operations.__closure__ or ()),
        segment_operations.__defaults__,
        segment_operations.__kwdefaults__,
    )


# Old pure-math controls reload their consumer after restoring its imports.
# Reload never reissues operating provenance: changed class/function identities
# remain held by the original Store declaration until a genuine fresh process.
if "_NATIVE_OPERATING_RECOVERY_COMPLETION" not in globals():
    _economic_backend_originals()
    _recovery_declaration_issuer = _native_paper_issuer()
    _recovery_declaration = next(
        function
        for name, function, _code, _globals, bound in _recovery_declaration_issuer.economic
        if name == "_DECLARE_NATIVE_OPERATING_RECOVERY" and not bound
    )
    _NATIVE_OPERATING_RECOVERY_COMPLETION = _recovery_declaration()
    del _recovery_declaration_issuer, _recovery_declaration
