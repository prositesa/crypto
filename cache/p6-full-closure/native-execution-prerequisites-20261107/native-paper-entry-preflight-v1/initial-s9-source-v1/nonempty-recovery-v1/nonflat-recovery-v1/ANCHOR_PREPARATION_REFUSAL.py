"""P5 S9: original restore math over a current, physically joined PAPER census.

These frozen values are DATA.  The actual Source must authenticate its issued
cut, original owners and same Writer before calling this module and again in
the publication transaction.  Constructing or copying one never grants STATE,
SYSTEM, ENTRY, reconciliation, an audit receipt or a successful recovery.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
from types import FunctionType
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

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
from trader.store.repos.paper import _NativeFlatHistory
from trader_domain.contract_family import ContractVenue
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import AlgoStatus, OrderStatus, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.exec_machine import TERMINAL, AlgoState, OrderRecord, PendingOp, TradeState
from trader_domain.paper_financial import native_paper_projection
from trader_domain.paper_ports import PaperSaved, encode_state
from trader_domain.risk_book import RiskScope, _down
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationPhase, reservation_views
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


_NS_PER_MS = 1_000_000
_RECOVERY_CHECK_ROLE_SIZE = 5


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
    has_filled_history = any(engine.fills for row in saved_states for engine in row.engines)
    if has_filled_history:
        _joined_nonflat_census(observed, projection)
    elif (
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
    if (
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
    if not orders or any(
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
