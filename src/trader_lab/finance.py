"""Bounded R ephemeral finance through the original P13 public VenueCore.

There is one engine per BASE/STRESS counterfactual, one explicitly selected seed
per engine, and no shared capital between them. Matching, fees, realized PnL,
funding and liquidation remain VenueCore operations. This consumer only projects
their actual state into the existing risk/account/virtual-guard records.

No trd_ id, closed-trade R, protection acknowledgement, midnight opening mark or
missing public book is invented. The route is one Binance USD-M USDT instrument
and one active UTC day. T0/T1 uses original FM2 matches and the public matched
booking port; T2 uses original frames and their independent book sequences.
T0/T1 conditional selection and original no-fill terminal metadata remain explicit
bindings. Original MARK bars feed the owner's mark-only funding/liquidation port;
native intrabar mark capture still needs its actual recording integration.
These partial executions cannot produce reports.
"""

from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from functools import partial
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field, TypeAdapter

from trader_domain.candles import CandleKind
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.crp3_economics import Crp3ExitObservation
from trader_domain.exchange_models import (
    AlgoStatus,
    MarginType,
    OrderStatus,
    PositionDirection,
    Side,
)
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.exec_plan import (
    DispatchPlan,
    plan_management_entry_cancel,
    plan_management_order,
)
from trader_domain.fill_model import FillPolicy, FillResult, Liquidity, marketable_arrival_ns
from trader_domain.guard_wire import CanaryFacts, GuardFacts
from trader_domain.lab_input import RiskSourcePublication
from trader_domain.latency_model import Profile
from trader_domain.manage_vocab import ManageAction, ManagementIntentState, ManageStep
<<<<<<< HEAD
from trader_domain.native_wire import native_wire
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_domain.paper_cash import scalar400_exact
from trader_domain.paper_financial import (
    CoreFastInputs,
    CoreFastProjection,
    PaperIntentFinancial,
    PaperPoolPrice,
    core_fast_projection,
)
from trader_domain.replay_events import (
    AggTradePrint,
    BarClosed,
    FundingSettled,
    ReplayEvent,
    event_order_key,
)
from trader_domain.replay_merge import OrderKey, ReplayClock
from trader_domain.risk_book import equity_for_sizing, equity_marked
from trader_domain.risk_ceilings import (
    FenceLeg,
    PaperAccount,
    PaperPendingEntry,
    PaperPool,
    PaperPosition,
    PaperSteps,
    PaperVenueAccount,
    paper_guard_snapshot,
)
from trader_domain.risk_evaluate import EvaluationPolicy
from trader_domain.risk_inputs import (
    AccountState,
    CanaryOtherVenues,
    CanarySource,
    FundingSample,
    GuardOrigin,
    GuardSource,
    HeldPosition,
    InstrumentRiskSpec,
    PoolBalance,
    RiskInputs,
    WorkingEntry,
    WorkingEntryState,
)
from trader_domain.risk_intent import (
    IntentAction,
    IntentEffect,
    RiskBook,
    TradeIntent,
    trade_ref_of_intent,
)
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.risk_state import (
    NavLedger,
    RiskObservation,
    RiskPolicy,
    RiskState,
    ScopedCommand,
    evaluate_trips,
)
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict, VerdictDecision
<<<<<<< HEAD
from trader_domain.venue_content import core_content
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_domain.venue_core import (
    CoreAlgo,
    CoreFill,
    CoreMarkObservation,
    CoreMatchedEnd,
    CoreMatchedFill,
    CoreOrder,
    CoreSnapshot,
    CoreTrade,
    MarketFrame,
    VenueCore,
)
<<<<<<< HEAD
from trader_domain.venue_data import core_request_data
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_domain.venue_models import AlgoType, CancelRequest, OrderRequest, OrderStore
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId
from trader_domain.virtual_account import (
    VirtualAccountConfig,
    build_flat_virtual_genesis,
    copy_virtual_account_config,
)
from trader_lab.episode_source import (
    EpisodeAcceptedSource,
    EpisodeDecisionSource,
    bind_episode_order,
)
from trader_lab.report_marks import (
    ReportArrivalMark,
    ReportDecisionMark,
    ReportExitMark,
    capture_arrival_mark,
    capture_decision_mark,
    capture_trigger_mark,
)

if TYPE_CHECKING:
    from trader_lab.risk_source import NativeRiskSnapshot

type _ReportMark = ReportDecisionMark | ReportArrivalMark | ReportExitMark

_DAY_NS = 86_400_000_000_000
_ACTIVE = frozenset({OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})
_UNIT_SOURCE = "ORIGINAL_VIRTUAL_USD_SEED_ACCOUNTING_UNIT"
_MANAGEMENT_UNRESOLVED = frozenset(
    {
        "ORIGINAL_MANAGEMENT_ENTRY_AMBIGUOUS",
        "ORIGINAL_MANAGEMENT_ACCEPTED_ENTRY_UNAVAILABLE",
        "ORIGINAL_MANAGEMENT_FIRST_FILL_GENESIS_UNAVAILABLE",
        "ORIGINAL_MANAGEMENT_ADDITIONAL_ENTRY_BINDING_UNAVAILABLE",
    }
)


@dataclass(frozen=True, slots=True)
class ReferenceBook:
    """An original frame and book sequence at its recorded public-event boundary."""

    before_event: OrderKey
    frame: MarketFrame
    book_sequence: int


@dataclass(frozen=True, slots=True)
class ReferenceMatchIdentity:
    """Original recording identities; the adapter never manufactures match ids."""

    paired_result_ref: str
    base: tuple[str, ...]
    stress: tuple[str, ...]
    base_terminal: Annotated[
        CoreMatchedEnd | None, Field(exclude_if=lambda value: value is None)
    ] = None
    stress_terminal: Annotated[
        CoreMatchedEnd | None, Field(exclude_if=lambda value: value is None)
    ] = None

    def __post_init__(self) -> None:
        if any(
            type(ref) is not str or not ref
            for ref in (self.paired_result_ref, *self.base, *self.stress)
        ):
            raise ValueError("original nonempty paired/per-profile match identities required")
        if len(set(self.base)) != len(self.base) or len(set(self.stress)) != len(self.stress):
            raise ValueError("one original match identity per recorded profile fill")


@dataclass(frozen=True, slots=True)
class ReferenceMatchPlan:
    result: FillResult
    policy: FillPolicy
    identities: ReferenceMatchIdentity
    cost_model_version: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ReferenceFinanceInput:
    seed: VirtualAccountConfig
    base: VenueProfile
    stress: VenueProfile
    isolated_collateral: Decimal
    leverage: int
    initial_state: RiskState
    steps: PaperSteps
    risk_policy: RiskPolicy
    canary: CanaryFacts | None
    canary_source: CanarySource
    canary_other_venues: CanaryOtherVenues | None
    books: tuple[ReferenceBook, ...]

    def __post_init__(self) -> None:
        seed = copy_virtual_account_config(self.seed)
        if seed.book is not RiskBook.BACKTEST or seed.static_positions:
            raise ValueError("R finance starts from its original flat BACKTEST seed")
        for profile, selected in ((self.base, "BASE"), (self.stress, "STRESS")):
            scope, queue, external = (
                profile.capabilities.scope,
                profile.maker_queue,
                profile.external_match,
            )
            if (
                scope.book is not RiskBook.BACKTEST
                or scope.segment is not ContractVenue.USD_M
                or profile.family is not ContractFamily.CRYPTO_PERPETUAL
                or profile.margin_asset != "USDT"
                or (queue is None and external is None)
                or (queue is not None and queue.profile != selected)
                or (external is not None and external.profile != selected)
            ):
                raise ValueError("bounded R requires its actual BASE/STRESS USD-M USDT profiles")
        if (self.base.external_match is None) != (self.stress.external_match is None) or (
            self.base.external_match is not None
            and self.stress.external_match is not None
            and self.base.external_match.tier != self.stress.external_match.tier
        ):
            raise ValueError("the two original counterfactuals use the same data tier")
        if self.base.model_dump(
            exclude={"maker_queue", "external_match", "profile_id", "latency_ns"}
        ) != self.stress.model_dump(
            exclude={"maker_queue", "external_match", "profile_id", "latency_ns"}
        ):
            raise ValueError("the two counterfactuals retain the same original instrument inputs")
        if self.stress.latency_ns < self.base.latency_ns:
            raise ValueError("original STRESS venue latency cannot be faster than BASE")
        state = self.initial_state
        if (
            state.book is not RiskBook.BACKTEST
            or state.durable
            or state.scope.venue is not VenueId.BINANCE
            or state.ledger.equity != seed.starting_equity_usd
            or set(self.steps.venues) != {VenueId.BINANCE}
        ):
            raise ValueError("R finance preserves its original seeded venue state and steps")
        if self.steps.pending or self.steps.b3:
            raise ValueError("pending step/reset-floor integration is not bound in this R route")
        step = self.steps.venues[VenueId.BINANCE]
        if state.ledger != NavLedger.start(seed.starting_equity_usd) or (
            state.working.risk_per_trade,
            state.working.daily_loss,
            state.working.drawdown,
            state.working.fast,
        ) != (step.risk_per_trade, step.daily_loss, step.drawdown, self.steps.fast.fast):
            raise ValueError(
                "R starts with the original flat NAV and matching effective guard steps"
            )


@dataclass(frozen=True, slots=True)
class AcceptedRiskOriginal:
    """Actual accepted decision sources for P14's planned-risk/R attribution.

    No R denominator or completed trade is inferred here. Keep the original
    equity, requested fraction, verdict and sealed approval together.
    """

    at_ns: int
    intent: TradeIntent
    equity_for_sizing: Decimal
    verdict: RiskVerdict
    approval: ApprovedOrderIntent
    instrument: Annotated[
        InstrumentRiskSpec | None, Field(exclude_if=lambda value: value is None)
    ] = None
    dispatch: Annotated[DispatchPlan | None, Field(exclude_if=lambda value: value is None)] = None


@dataclass(frozen=True, slots=True)
class ReferencePendingMatch:
    """Actual dispatched request and unapplied modeled fills, never booked capital."""

    request: OrderRequest
    source: AcceptedRiskOriginal
    matches: tuple[CoreMatchedFill, ...]
    terminal: CoreMatchedEnd | None = None

    @property
    def due_ns(self) -> int:
        if self.matches:
            return self.matches[0].match_ns
        if self.terminal is None:
            raise ValueError("an actual pending modeled request requires its original effect")
        return self.terminal.end_ns


@dataclass(frozen=True, slots=True)
class ReferenceFinancialBoundary:
    """Actual public-call prefix; original event/availability domains stay distinct.

    An FM2 modeled match supplies match time and identity, but no receipt time;
    available_ns remains None. BOOK_BOUNDARY availability is its original bound
    replay event's availability, not a fabricated native book receipt. A native
    ORDER_ADVANCE has its original order's ready/GTD/cancel time and reference, with no
    invented public event or capture timestamp.
    """

    kind: Literal[
        "BOOK_BOUNDARY",
        "PUBLIC_EVENT",
        "ENTRY_ACCEPT",
        "CONDITIONAL",
        "CANCEL",
        "MATCHED_FILL",
        "MATCHED_TERMINAL",
        "ORDER_ADVANCE",
        "MANAGEMENT",
    ]
    processed_ns: int
    event_ns: int | None
    available_ns: int | None
    source_ref: str | None
    source_sequence: int | None
    source_event_key: OrderKey | None
    source_event_kind: str | None
    fill_count: int
    income_count: int
    quantity: Decimal
    error_type: str | None
    wallet_before: Decimal
    wallet_after: Decimal


@dataclass(frozen=True, slots=True)
class ReferenceManagementState:
    """Actual first-fill/fixed-stop genesis and its subsequent native transitions.

    state_ver is local ephemeral DATA, never a database version. A terminal
    quantity retains the last observed stop source but has no positive intent
    state. The original boundary, job, profile and first fill remain attached.
    """

    job_sha256: str
    profile: Profile
    entry: AcceptedRiskOriginal
    entry_order_id: str
    entry_client_id: str
    entry_status: OrderStatus
    first_fill_index: int
    first_fill: CoreFill
    first_fill_sha256: str
    trade_ref: str
    quantity: Decimal
    stop: Decimal
    stop_order_id: str
    stop_active: bool
    state_ver: int
    at_ns: int
    boundary_index: int

    def intent_state(self) -> ManagementIntentState | None:
        if self.quantity == 0 or not self.stop_active:
            return None
        return ManagementIntentState(
            quantity=self.quantity, stop=self.stop, state_ver=self.state_ver
        )

    @property
    def entry_working(self) -> bool:
        return self.entry_status in _ACTIVE


@dataclass(frozen=True, slots=True)
class ProducedManagementIntent:
    """Original source, observation and unchanged owner-factory result before dispatch."""

    state: ReferenceManagementState
    observation: Crp3ExitObservation
    step: ManageStep
    intent: TradeIntent


@dataclass(frozen=True, slots=True)
class ManagementRiskDecision:
    """Actual publication, same-kernel operands and answer, retained once before dispatch."""

    produced: ProducedManagementIntent
    event: ReplayEvent
    source_publication: RiskSourcePublication
    inputs: RiskInputs
    limits_json: str
    pre_state: RiskState
    answer: GateAnswer
    context_json: str | None
    context_missing: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReferenceManagementExecution:
    """Original reducing request and its actual native submission prefix.

    A pending row is stored before any native operation. An error keeps that
    request and any actual native row; neither implies a successful execution.
    Later fill joins use this same original source and native identity.
    """

    decision: ManagementRiskDecision
    request: OrderRequest | CancelRequest
    submitted_at_ns: int
    boundary_index: int
    native_order: CoreOrder | None
    error_type: str | None


@dataclass(frozen=True, slots=True)
class ReferenceEpisodeManagementSource:
    """Original episode-selected native records; no accounting or authority is inferred."""

    states: tuple[ReferenceManagementState, ...]
    executions: tuple[ReferenceManagementExecution, ...]
    indexed_boundaries: tuple[tuple[int, ReferenceFinancialBoundary], ...]
    native_orders: tuple[CoreOrder, ...]
    native_algos: tuple[CoreAlgo, ...]
    prepared: Annotated[
        tuple[ProducedManagementIntent, ...], Field(exclude_if=lambda value: not value)
    ] = ()
    decisions: Annotated[
        tuple[ManagementRiskDecision, ...], Field(exclude_if=lambda value: not value)
    ] = ()


@dataclass(frozen=True, slots=True)
<<<<<<< HEAD
class ReferenceEpisodeCaptureSource:
    """Original decision and accepted native prefixes; no derived grouping or returns."""

    decisions: tuple[EpisodeDecisionSource, ...]
    accepted: tuple[EpisodeAcceptedSource, ...]
    marks: Annotated[tuple[_ReportMark, ...], Field(exclude_if=lambda value: not value)] = ()


@dataclass(frozen=True, slots=True)
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
class ReferenceFinanceSnapshot:
    """Current engine plus the exact last decision's account/state/guard projection."""

    profile: Profile
    engine: CoreSnapshot
    decision_account: AccountState | None
    state: RiskState
    accepted: tuple[AcceptedRiskOriginal, ...]
    commands: tuple[ScopedCommand, ...]
    guard: GuardFacts | None
    guard_origin: GuardOrigin | None
    pending_matches: tuple[ReferencePendingMatch, ...] = ()
    boundaries: tuple[ReferenceFinancialBoundary, ...] = ()
    boundary_limit: int | None = None
    fast_projection: Annotated[
        CoreFastProjection | None, Field(exclude_if=lambda value: value is None)
    ] = None
    management_states: Annotated[
        tuple[ReferenceManagementState, ...], Field(exclude_if=lambda value: not value)
    ] = ()
    management_unavailable: Annotated[str | None, Field(exclude_if=lambda value: value is None)] = (
        None
    )
    management_executions: Annotated[
        tuple[ReferenceManagementExecution, ...], Field(exclude_if=lambda value: not value)
    ] = ()
    management_prepared: Annotated[
        tuple[ProducedManagementIntent, ...], Field(exclude_if=lambda value: not value)
    ] = ()
    management_decisions: Annotated[
        tuple[ManagementRiskDecision, ...], Field(exclude_if=lambda value: not value)
    ] = ()
<<<<<<< HEAD
    episode_decisions: Annotated[
        tuple[EpisodeDecisionSource, ...], Field(exclude_if=lambda value: not value)
    ] = ()
    episode_entries: Annotated[
        tuple[EpisodeAcceptedSource, ...], Field(exclude_if=lambda value: not value)
    ] = ()
    report_marks: Annotated[tuple[_ReportMark, ...], Field(exclude_if=lambda value: not value)] = ()
    report_mark_errors: Annotated[tuple[str, ...], Field(exclude_if=lambda value: not value)] = ()
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973


@dataclass(frozen=True, slots=True)
class ReferenceProfilePosition:
    """Small current original-engine DATA, independent for each counterfactual profile."""

    profile: Profile
    at_ns: int
    key: InstrumentKey
    quantity: Decimal
    queued_match_count: int
    working_entry_count: int


@dataclass(slots=True)
class _Branch:
    profile: Profile
    engine: VenueCore
    state: RiskState
    guard_ledger: NavLedger
    day_start_equity: Decimal
    day_key: int
    accepted: list[AcceptedRiskOriginal]
    account: AccountState | None = None
    active_day: int | None = None
    guard: GuardFacts | None = None
    revision: int = 0
    commands: tuple[ScopedCommand, ...] = ()
    guard_origin: GuardOrigin | None = None
    protections: dict[str, DispatchPlan] = field(default_factory=dict)
    attached: set[str] = field(default_factory=set)
    cancellations: dict[str, int] = field(default_factory=dict)
    pending_matches: list[ReferencePendingMatch] = field(default_factory=list)
    boundaries: list[ReferenceFinancialBoundary] = field(default_factory=list)
    current_event: ReplayEvent | None = None
    fast_projection: CoreFastProjection | None = None
    management_states: list[ReferenceManagementState] = field(default_factory=list)
    management_entry: tuple[AcceptedRiskOriginal, CoreOrder, int] | None = None
    management_unavailable: str | None = None
    management_executions: list[ReferenceManagementExecution] = field(default_factory=list)
    management_prepared: list[ProducedManagementIntent] = field(default_factory=list)
    management_decisions: list[ManagementRiskDecision] = field(default_factory=list)
<<<<<<< HEAD
    episode_decisions: list[EpisodeDecisionSource] = field(default_factory=list)
    episode_entries: list[EpisodeAcceptedSource] = field(default_factory=list)
    episode_by_intent: dict[str, EpisodeDecisionSource] = field(default_factory=dict)
    episode_bound: dict[str, EpisodeAcceptedSource] = field(default_factory=dict)
    episode_due: dict[str, None] = field(default_factory=dict)
    report_marks: list[_ReportMark] = field(default_factory=list)
    report_mark_errors: list[str] = field(default_factory=list)
    report_decisions: set[str] = field(default_factory=set)
    report_arrivals: set[str] = field(default_factory=set)
    report_triggers: set[str] = field(default_factory=set)
    report_pending: deque[
        tuple[CoreOrder, CoreAlgo | None, MarketFrame | None, ReferenceFinancialBoundary]
    ] = field(default_factory=deque)
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973


def _amount(value: Fraction) -> Decimal:
    return scalar400_exact(value)


def _required_price(value: Decimal | None) -> Decimal:
    if value is None:
        raise ValueError("the original priced financial operand is missing")
    return value


def _working_entries(orders: Iterable[CoreOrder]) -> Iterator[CoreOrder]:
    return (
        order
        for order in orders
        if order.status in _ACTIVE
        and not order.request.reduce_only
        and order.request.quantity > order.executed_quantity
    )


def _operational_refusals(computed: GuardFacts, original: GuardFacts) -> GuardFacts:
    """Retain published operational refusals while the owner's money facts are updated."""
    venues = dict(computed.venues)
    for venue, facts in computed.venues.items():
        source = original.venues.get(venue)
        if source is None:
            continue
        rests = tuple(
            bound
            for bound in (facts.drawdown_rest_until_ns, source.drawdown_rest_until_ns)
            if bound is not None
        )
        venues[venue] = replace(
            facts,
            entry_blocked=facts.entry_blocked or source.entry_blocked,
            block_reasons=tuple(dict.fromkeys((*facts.block_reasons, *source.block_reasons))),
            unrestored=facts.unrestored or source.unrestored,
            stale=facts.stale or source.stale,
            daily_latch=facts.daily_latch or source.daily_latch,
            fast_latch=facts.fast_latch or source.fast_latch,
            drawdown_rest_until_ns=max(rests) if rests else None,
        )
    return replace(
        computed,
        venues=venues,
        halt=computed.halt or original.halt,
        sbox_unstable=computed.sbox_unstable or original.sbox_unstable,
        total_latch=computed.total_latch or original.total_latch,
        fast_latch_total=computed.fast_latch_total or original.fast_latch_total,
        # Money retains its own current account/FAST cut. Operational facts keep
        # their actual publication clock for the original P4 freshness check.
        as_of_ns=original.as_of_ns,
    )


class ReferenceFinance:
    """One owned job's two independent original engines, without storage or authority."""

    def __init__(
        self,
        original: ReferenceFinanceInput,
        start_ns: int,
        *,
        source_sha256: str,
        boundary_limit: int | None = None,
    ) -> None:
        if original.initial_state.last_observed_ns != start_ns:
            raise ValueError("R financial state begins at its original registered seed instant")
        self.original = original
        self._source_sha256 = source_sha256
        if boundary_limit is not None and (type(boundary_limit) is not int or boundary_limit <= 0):
            raise ValueError("financial trace allocation is an explicit positive caller bound")
        self.boundary_limit = boundary_limit
        self._boundary_count = 0
        self._episode_source_limit: int | None = None
        self._episode_source_bytes = 0
        self._episode_decision_count = 0
        self._episode_entry_count = 0
        self._episode_mark_count = 0
        self._episode_source_checkpoint: Callable[[], None] | None = None
        self.clock = ReplayClock(start_ns)
        self._books = iter(original.books)
        self._next_book = next(self._books, None)
        self._seen_boundaries: set[OrderKey] = set()
        self._funding: FundingSettled | None = None
        capital = original.seed.starting_equity_usd
        # Read only the declared stable accounting unit from the original model.
        # This is not a market quote, a PAPER cut or a replacement financial ledger.
        genesis = build_flat_virtual_genesis(
            book=original.seed.book, starting_equity_usd=capital, as_of_utc_ns=start_ns
        )
        self._unit_price = next(
            pool.usd_price
            for venue in genesis.paper_account.venues
            if venue.venue is VenueId.BINANCE
            for pool in venue.pools
            if pool.pool_id == original.base.margin_asset
        )
        self._branches = {
            selected: _Branch(
                selected,
                VenueCore(
                    profile,
                    self.clock,
                    wallet=capital,
                    isolated_collateral=original.isolated_collateral,
                    leverage=original.leverage,
                ),
                original.initial_state,
                NavLedger.start(capital),
                capital,
                start_ns // _DAY_NS,
                [],
            )
            for selected, profile in (
                (Profile.BASE, original.base),
                (Profile.STRESS, original.stress),
            )
        }

    def snapshots(self) -> tuple[ReferenceFinanceSnapshot, ...]:
        return tuple(
            ReferenceFinanceSnapshot(
                selected,
                row.engine.export_state(),
                row.account,
                row.state,
                tuple(row.accepted),
                row.commands,
                row.guard,
                row.guard_origin,
                tuple(row.pending_matches),
                tuple(row.boundaries),
                self.boundary_limit,
                row.fast_projection,
                tuple(row.management_states),
                row.management_unavailable,
                tuple(row.management_executions),
                tuple(row.management_prepared),
                tuple(row.management_decisions),
<<<<<<< HEAD
                tuple(row.episode_decisions),
                tuple(row.episode_entries),
                tuple(row.report_marks),
                tuple(row.report_mark_errors),
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
            )
            for selected, row in self._branches.items()
        )

    def state(self, selected: Profile) -> RiskState:
        """Read this world's original immutable risk state without exporting engine history."""
        return self._branches[selected].state

<<<<<<< HEAD
    @property
    def episode_source_bytes(self) -> int:
        """Actual canonical bytes of all retained source records across both worlds."""
        return self._episode_source_bytes

    def configure_episode_sources(
        self, max_source_bytes: int, checkpoint: Callable[[], None]
    ) -> None:
        """Bind the original independent TOTAL job allocation without renewing usage."""
        if type(max_source_bytes) is not int or max_source_bytes <= 0:
            raise ValueError("episode source has an independent positive admitted byte allocation")
        if (
            self._episode_source_limit is not None
            and self._episode_source_limit != max_source_bytes
        ):
            raise ValueError("the original job episode source allocation cannot change")
        if self._episode_source_checkpoint is None:
            # Enabling capture after an original cut cannot reconstruct that
            # cut from the currently held frame. Existing ready/triggered rows
            # remain explicitly missing, rather than receiving later marks.
            now = self.clock.now_utc_ns()
            for row in self._branches.values():
                row.report_arrivals.update(
                    order.order_id for order in row.engine.orders.values() if order.ready_ns <= now
                )
                row.report_triggers.update(
                    algo.child_order_id
                    for algo in row.engine.algos.values()
                    if algo.child_order_id is not None
                )
        self._episode_source_limit, self._episode_source_checkpoint = max_source_bytes, checkpoint

    def _episode_source_framing(self, kind: Literal["DECISION", "ENTRY"]) -> int:
        if self._episode_decision_count + self._episode_entry_count + self._episode_mark_count == 0:
            return len(
                native_wire(
                    TypeAdapter(ReferenceEpisodeCaptureSource),
                    ReferenceEpisodeCaptureSource((), ()),
                ).encode("utf-8")
            )
        return int(
            self._episode_decision_count > 0
            if kind == "DECISION"
            else self._episode_entry_count > 0
        )

    def remaining_episode_source_bytes(
        self, *, kind: Literal["DECISION", "ENTRY"] = "DECISION"
    ) -> int:
        bound = self._episode_source_limit
        framing = self._episode_source_framing(kind)
        if bound is None or self._episode_source_bytes + framing >= bound:
            raise ValueError("original episode source allocation is unavailable or exhausted")
        return bound - self._episode_source_bytes - framing

    def _charge_episode_source(self, source: EpisodeDecisionSource | EpisodeAcceptedSource) -> None:
        size = len(source.canonical_bytes())
        kind: Literal["DECISION", "ENTRY"] = (
            "ENTRY" if isinstance(source, EpisodeAcceptedSource) else "DECISION"
        )
        framing = self._episode_source_framing(kind)
        if size > self.remaining_episode_source_bytes(kind=kind):
            raise ValueError("episode source exceeds its original TOTAL job byte allocation")
        self._episode_source_bytes += size + framing
        if kind == "ENTRY":
            self._episode_entry_count += 1
        else:
            self._episode_decision_count += 1

    def retain_episode_decision(self, source: EpisodeDecisionSource) -> None:
        """Store the completed original source before a risk/financial operation can fail."""
        row = self._branches[source.profile]
        previous = row.episode_by_intent.get(source.intent.intent_id)
        if previous is not None:
            if previous != source:
                raise ValueError("an original episode decision already retains different source")
            return
        self._charge_episode_source(source)
        row.episode_decisions.append(source)
        row.episode_by_intent[source.intent.intent_id] = source

    def _report_remaining(self) -> int:
        maximum = self._episode_source_limit
        if maximum is None or self._episode_source_bytes >= maximum:
            raise ValueError("original TOTAL episode source allocation is unavailable or exhausted")
        return maximum - self._episode_source_bytes

    def _retain_report_mark(self, row: _Branch, source: _ReportMark) -> None:
        size = len(source.canonical_bytes())
        if self._episode_mark_count:
            framing = 1
        else:
            adapter = TypeAdapter(ReferenceEpisodeCaptureSource)
            framing = (
                len(
                    native_wire(adapter, ReferenceEpisodeCaptureSource((), (), (source,))).encode(
                        "ascii"
                    )
                )
                - size
            )
            if self._episode_decision_count + self._episode_entry_count:
                framing -= len(
                    native_wire(adapter, ReferenceEpisodeCaptureSource((), ())).encode("ascii")
                )
        if size + framing > self._report_remaining():
            raise ValueError("report mark exceeds its original TOTAL job source byte allocation")
        self._episode_source_bytes += size + framing
        self._episode_mark_count += 1
        # Retain completed owner DATA before any subsequent checkpoint.
        row.report_marks.append(source)

    @staticmethod
    def _report_error(row: _Branch, reference: str, error: ValueError) -> None:
        message = f"{reference}:{type(error).__name__}:{error}"
        if message not in row.report_mark_errors:
            row.report_mark_errors.append(message)

    def capture_report_decision(
        self,
        selected: Profile,
        intent: TradeIntent,
        snapshot: "NativeRiskSnapshot",
        *,
        boundary: OrderKey,
        query_utc_ns: int,
    ) -> None:
        """Keep the actual entry/management publication; missing marks never grant risk."""
        checkpoint = self._episode_source_checkpoint
        row = self._branches[selected]
        if checkpoint is None or intent.intent_id in row.report_decisions:
            return
        row.report_decisions.add(intent.intent_id)
        try:
            captured = capture_decision_mark(
                intent,
                snapshot,
                profile=selected,
                boundary=boundary,
                query_utc_ns=query_utc_ns,
                max_source_bytes=self._report_remaining(),
                checkpoint=checkpoint,
            )
            self._retain_report_mark(row, captured)
        except ValueError as error:
            self._report_error(row, intent.intent_id, error)

    def _queue_native_report_marks(
        self,
        row: _Branch,
        boundary: ReferenceFinancialBoundary,
        *,
        ready_cut_ns: int | None,
        children_before: frozenset[str],
    ) -> None:
        if self._episode_source_checkpoint is None or row.engine.profile.external_match is not None:
            return
        frame = row.engine.frame
        for order in row.engine.orders.values():
            if (
                order.request.dispatch_key.purpose is not DispatchPurpose.PRIMARY
                or order.request.reduce_only
                or ready_cut_ns is None
                or order.ready_ns != ready_cut_ns
                or order.order_id in row.report_arrivals
            ):
                continue
            row.report_arrivals.add(order.order_id)
            row.report_pending.append((order, None, frame, boundary))
        for algo in row.engine.algos.values():
            child_id = algo.child_order_id
            if (
                algo.status is not AlgoStatus.TRIGGERED
                or child_id is None
                or child_id in children_before
                or child_id in row.report_triggers
            ):
                continue
            child = row.engine.orders[child_id]
            row.report_triggers.add(child_id)
            row.report_pending.append((child, algo, frame, boundary))

    def _capture_native_report_marks(self, row: _Branch) -> None:
        """Encode exact queued operands after mandatory native protection operations.

        Queueing at the public call keeps its immutable original frame/order,
        without adding a processing checkpoint inside accept-to-STOP-ACK.
        """
        checkpoint = self._episode_source_checkpoint
        if checkpoint is None:
            return
        while row.report_pending:
            order, algo, frame, boundary = row.report_pending[0]
            try:
                captured: _ReportMark = (
                    capture_arrival_mark(
                        order,
                        frame,
                        profile=row.profile,
                        boundary=boundary,
                        max_source_bytes=self._report_remaining(),
                        checkpoint=checkpoint,
                    )
                    if algo is None
                    else capture_trigger_mark(
                        algo,
                        order,
                        frame,
                        profile=row.profile,
                        boundary=boundary,
                        max_source_bytes=self._report_remaining(),
                        checkpoint=checkpoint,
                    )
                )
                self._retain_report_mark(row, captured)
            except ValueError as error:
                self._report_error(row, order.order_id, error)
            row.report_pending.popleft()

    def _capture_episode_order(self, row: _Branch, order: CoreOrder) -> None:
        checkpoint = self._episode_source_checkpoint
        decision = row.episode_by_intent.get(order.request.dispatch_key.intent_id)
        previous = row.episode_bound.get(order.order_id)
        if (
            checkpoint is None
            or decision is None
            or (
                previous is not None
                and (previous.first_entry_fill_ns is not None or not order.fills)
            )
        ):
            row.episode_due.pop(order.order_id, None)
            return
        checkpoint()
        accepted = next(
            item for item in row.accepted if item.intent.intent_id == decision.intent.intent_id
        )
        captured = bind_episode_order(
            decision,
            accepted,
            order,
            max_source_bytes=self.remaining_episode_source_bytes(kind="ENTRY"),
            checkpoint=checkpoint,
        )
        self._charge_episode_source(captured)
        # Retain BOTH the original unfilled acceptance and actual first-fill
        # prefix; completed kernel snapshots may still reference the former.
        row.episode_entries.append(captured)
        row.episode_bound[order.order_id] = captured
        row.episode_due.pop(order.order_id, None)

    def _capture_episode_fills(self, row: _Branch) -> None:
        self._capture_native_report_marks(row)
        for identity in tuple(row.episode_due):
            self._capture_episode_order(row, row.engine.orders[identity])

    @staticmethod
    def _queue_episode_fills(row: _Branch, fill_before: int) -> None:
        if not row.episode_by_intent:
            return
        for fill in row.engine.fills[fill_before:]:
            order = row.engine.orders[fill.order_id]
            captured = row.episode_bound.get(order.order_id)
            if (
                not order.request.reduce_only
                and order.request.dispatch_key.purpose is DispatchPurpose.PRIMARY
                and order.request.dispatch_key.intent_id in row.episode_by_intent
                and (captured is None or captured.first_entry_fill_ns is None)
            ):
                row.episode_due.setdefault(order.order_id, None)

=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    def management_state(self, selected: Profile) -> ReferenceManagementState | None:
        """Read actual retained management DATA; an absent legacy state stays unavailable."""
        row = self._branches[selected]
        if not row.engine.quantity:
            return None
        if row.management_unavailable is not None or not row.management_states:
            raise ValueError(row.management_unavailable or "ORIGINAL_MANAGEMENT_STATE_UNAVAILABLE")
        state = row.management_states[-1]
        if state.intent_state() is None:
            raise ValueError("ORIGINAL_MANAGEMENT_FIXED_STOP_UNAVAILABLE")
        return state

    def management_executions(self, selected: Profile) -> tuple[ReferenceManagementExecution, ...]:
        """Read the actual bounded submission prefix without copying native financial history."""
        return tuple(self._branches[selected].management_executions)

    def retain_management_intents(self, produced: tuple[ProducedManagementIntent, ...]) -> None:
        """Retain completed original factory DATA before the caller's next checkpoint."""
        for original in produced:
            pending = self._branches[original.state.profile].management_prepared
            if original not in pending:
                pending.append(original)

    def retain_management_decision(self, decision: ManagementRiskDecision) -> None:
        """Keep actual P4 results, including a rejection with no native submission."""
        decisions = self._branches[decision.produced.state.profile].management_decisions
        if decision not in decisions:
            decisions.append(decision)

    def working_management_orders(self, selected: Profile) -> tuple[CoreOrder, ...]:
        """Original owned management orders that the same engine still reports active."""
        row = self._branches[selected]
        identities = {
            item.native_order.order_id
            for item in row.management_executions
            if item.native_order is not None and isinstance(item.request, OrderRequest)
        }
        return tuple(
            order
            for order in row.engine.own_orders()
            if order.order_id in identities and order.status in _ACTIVE
        )

    def position(self, selected: Profile) -> ReferenceProfilePosition:
        """Read actual public quantity/orders without exporting growing fill/income history."""
        row = self._branches[selected]
        return ReferenceProfilePosition(
            selected,
            self.clock.now_utc_ns(),
            row.engine.profile.key,
            row.engine.quantity,
            len(row.pending_matches),
            sum(1 for _ in _working_entries(row.engine.own_orders())),
        )

    def _engine_call[T](  # noqa: PLR0913 -- Original source/financial clocks and native ready cut.
        self,
        row: _Branch,
        kind: Literal[
            "BOOK_BOUNDARY",
            "PUBLIC_EVENT",
            "ENTRY_ACCEPT",
            "CONDITIONAL",
            "CANCEL",
            "MATCHED_FILL",
            "MATCHED_TERMINAL",
            "ORDER_ADVANCE",
            "MANAGEMENT",
        ],
        call: Callable[[], T],
        *,
        source_ref: str | None = None,
        source_sequence: int | None = None,
        original_time_ns: int | None = None,
        modeled: bool = False,
        ready_cut_ns: int | None = None,
    ) -> T:
        if self.boundary_limit is None:
            fill_before = len(row.engine.fills)
            try:
                return call()
            finally:
                self._queue_episode_fills(row, fill_before)
        if self._boundary_count >= self.boundary_limit:
            raise ValueError("actual financial prefix reached its caller-admitted allocation")
        event, error_type = row.current_event, None
        wallet_before = row.engine.wallet
        fill_before = len(row.engine.fills)
<<<<<<< HEAD
        children_before = (
            frozenset(
                algo.child_order_id
                for algo in row.engine.algos.values()
                if algo.child_order_id is not None
            )
            if self._episode_source_checkpoint is not None
            else frozenset()
        )
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        try:
            return call()
        except BaseException as error:
            error_type = type(error).__name__
            raise
        finally:
            row.boundaries.append(
                ReferenceFinancialBoundary(
                    kind=kind,
                    processed_ns=self.clock.now_utc_ns(),
                    event_ns=original_time_ns
                    if original_time_ns is not None
                    else None
                    if event is None
                    else event.exchange_ns,
                    available_ns=None if modeled or event is None else event.available_ns,
                    source_ref=source_ref,
                    source_sequence=source_sequence,
                    source_event_key=None if event is None else event_order_key(event),
                    source_event_kind=None if event is None else event.kind,
                    fill_count=len(row.engine.fills),
                    income_count=len(row.engine.income),
                    quantity=row.engine.quantity,
                    error_type=error_type,
                    wallet_before=wallet_before,
                    wallet_after=row.engine.wallet,
                )
            )
            self._boundary_count += 1
            self._management_transition(row, fill_before)
<<<<<<< HEAD
            self._queue_episode_fills(row, fill_before)
            if error_type is None:
                self._queue_native_report_marks(
                    row,
                    row.boundaries[-1],
                    ready_cut_ns=ready_cut_ns,
                    children_before=children_before,
                )
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973

    @staticmethod
    def _management_entries(row: _Branch, fill_before: int) -> set[str]:
        return {
            fill.order_id
            for fill in row.engine.fills[fill_before:]
            if any(
                order.order_id == fill.order_id
                and order.ownership is Ownership.OWN
                and not order.request.reduce_only
                and order.request.dispatch_key.purpose is DispatchPurpose.PRIMARY
                for order in row.engine.orders.values()
            )
        }

    def _management_genesis(
        self, row: _Branch, fill_before: int
    ) -> tuple[AcceptedRiskOriginal, CoreOrder, int] | None:
        entries = self._management_entries(row, fill_before)
        if len(entries) > 1:
            row.management_unavailable = "ORIGINAL_MANAGEMENT_ENTRY_AMBIGUOUS"
            return None
        if entries:
            identity = next(iter(entries))
            order = row.engine.orders[identity]
            sources = tuple(
                item
                for item in row.accepted
                if item.intent.intent_id == order.request.dispatch_key.intent_id
            )
            if len(sources) != 1:
                row.management_unavailable = "ORIGINAL_MANAGEMENT_ACCEPTED_ENTRY_UNAVAILABLE"
                return None
            first = next(
                index for index, fill in enumerate(row.engine.fills) if fill.order_id == identity
            )
            row.management_entry = sources[0], order, first
        if not row.engine.quantity:
            row.management_unavailable = None
            return None
        if row.management_entry is None:
            row.management_unavailable = "ORIGINAL_MANAGEMENT_FIRST_FILL_GENESIS_UNAVAILABLE"
        return row.management_entry

    def _management_transition(self, row: _Branch, fill_before: int) -> None:
        """Observe real public-call state changes without recreating position accounting."""
        if row.management_unavailable in _MANAGEMENT_UNRESOLVED:
            return
        previous = row.management_states[-1] if row.management_states else None
        if previous is None or previous.quantity == 0:
            pending = self._management_genesis(row, fill_before)
            if pending is None:
                if previous is None:
                    return
                entry, order, first = (
                    previous.entry,
                    row.engine.orders[previous.entry_order_id],
                    previous.first_fill_index,
                )
            else:
                entry, order, first = pending
        else:
            if self._management_entries(row, fill_before) - {previous.entry_order_id}:
                row.management_unavailable = (
                    "ORIGINAL_MANAGEMENT_ADDITIONAL_ENTRY_BINDING_UNAVAILABLE"
                )
                return
            entry, order, first = (
                previous.entry,
                row.engine.orders[previous.entry_order_id],
                previous.first_fill_index,
            )
        stops = tuple(
            algo
            for algo in row.engine.algos.values()
            if algo.status is AlgoStatus.NEW
            and algo.request.algo_type is AlgoType.STOP_MARKET
            and algo.request.dispatch_key.intent_id == entry.intent.intent_id
        )
        if len(stops) != 1 or stops[0].request.trigger_price is None:
            if previous is None or previous.entry_order_id != order.order_id:
                row.management_unavailable = "ORIGINAL_MANAGEMENT_FIXED_STOP_ACK_UNAVAILABLE"
                return
            stop, stop_id, active = previous.stop, previous.stop_order_id, False
        else:
            stop, stop_id, active = stops[0].request.trigger_price, stops[0].algo_id, True
        quantity = row.engine.quantity.copy_abs()
        same = previous is not None and previous.entry_order_id == order.order_id
        if (
            same
            and previous is not None
            and (previous.quantity, previous.stop, previous.stop_active, previous.entry_status)
            == (quantity, stop, active, order.status)
        ):
            return
        policy = row.engine.profile.maker_queue or row.engine.profile.external_match
        if policy is None or stop is None:
            row.management_unavailable = "ORIGINAL_MANAGEMENT_PROFILE_OR_STOP_UNAVAILABLE"
            return
        fill = row.engine.fills[first]
        row.management_states.append(
            ReferenceManagementState(
                self._source_sha256,
                Profile(policy.profile),
                entry,
                order.order_id,
                order.request.client_id,
                order.status,
                first,
                fill,
<<<<<<< HEAD
                content_hash(core_content(fill)),
=======
                content_hash(asdict(fill)),
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
                trade_ref_of_intent(entry.intent),
                quantity,
                stop,
                stop_id,
                active,
                previous.state_ver + 1 if same and previous is not None else 0,
                self.clock.now_utc_ns(),
                len(row.boundaries) - 1,
            )
        )
        row.management_unavailable = (
            None if active or not quantity else "ORIGINAL_MANAGEMENT_FIXED_STOP_UNAVAILABLE"
        )

    def _lifetime(self, now: int) -> None:
        for row in self._branches.values():
            if row.active_day is None or row.active_day == now // _DAY_NS:
                continue
            if (
                row.pending_matches
                or row.engine.quantity
                or any(order.status in _ACTIVE for order in row.engine.orders.values())
            ):
                raise ValueError("nonflat R midnight needs its actual opening source")
            row.active_day = now // _DAY_NS

    def _expire_entries(self, row: _Branch) -> None:
        for identity, deadline in tuple(row.cancellations.items()):
            if self.clock.monotonic_ns() >= deadline:
                self._engine_call(
                    row, "CANCEL", partial(row.engine.cancel, identity), source_ref=identity
                )
                del row.cancellations[identity]

    def _attach_stops(self, row: _Branch) -> None:
        if row.engine.profile.external_match is not None:
            # Conditional selection/ACK remains the actual FM2 protection binding.
            return
        for identity, plan in row.protections.items():
            if identity in row.attached or not row.engine.orders[identity].executed_quantity:
                continue
            if self.clock.monotonic_ns() >= plan.protection.deadline_mono_ns:
                raise ValueError(
                    "the original replay protection deadline expired after its actual fill"
                )
            if plan.protection.take_profits or plan.protection.trailing is not None:
                raise ValueError(
                    "target/trailing lifecycle integration remains explicit in this R route"
                )
            self._engine_call(
                row,
                "CONDITIONAL",
                partial(row.engine.conditional, core_request_data(plan.protection.stop)),
                source_ref=plan.protection.stop.client_id,
                ready_cut_ns=self.clock.now_utc_ns(),
            )
            row.attached.add(identity)

    def _cleanup_flat(self, row: _Branch, checkpoint: Callable[[], None]) -> None:
        """Cancel this actual closed entry's remaining native protection through Core.

        A working entry can still create exposure, so it retains its protection.
        No external order or conditional is adopted and no cancellation request
        or LIVE authority is synthesized for this ephemeral native account.
        """
        if row.engine.quantity or any(_working_entries(row.engine.own_orders())):
            return
        source = row.management_states[-1] if row.management_states else None
        if source is None or source.quantity:
            return
        for algo in tuple(row.engine.algos.values()):
            if (
                algo.status is AlgoStatus.NEW
                and algo.request.key == source.entry.intent.instrument_key
                and algo.request.dispatch_key.intent_id == source.entry.intent.intent_id
            ):
                checkpoint()
                self._engine_call(
                    row,
                    "CANCEL",
                    partial(row.engine.cancel_conditional, algo.algo_id),
                    source_ref=algo.algo_id,
                )
                checkpoint()

    def ingest(self, event: ReplayEvent, *, checkpoint: Callable[[], None]) -> None:
        """Consume original book boundaries, then this actual trade/funding event."""
        checkpoint()
        key = event_order_key(event)
        for row in self._branches.values():
            row.current_event = event
        self._seen_boundaries.add(key)
        self._lifetime(event.available_ns)
        book = self._next_book
        while book is not None and book.before_event == key:
            if book.frame.utc_ns > event.available_ns:
                raise ValueError("an original future book cannot enter the current finance state")
            self._matched_until(book.frame.utc_ns, checkpoint)
            self._native_before(book.frame.utc_ns, checkpoint)
            self.clock.advance_to(book.frame.utc_ns)
            for row in self._branches.values():
                checkpoint()
                self._expire_entries(row)
                checkpoint()
                self._engine_call(
                    row,
                    "BOOK_BOUNDARY",
                    partial(row.engine.observe, book.frame, book_sequence=book.book_sequence),
                    source_sequence=book.book_sequence,
                    original_time_ns=book.frame.utc_ns,
                    ready_cut_ns=book.frame.utc_ns,
                )
                checkpoint()
                self._attach_stops(row)
                checkpoint()
                self._cleanup_flat(row, checkpoint)
<<<<<<< HEAD
                self._capture_episode_fills(row)
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
            self._next_book = book = next(self._books, None)
        if book is not None and book.before_event in self._seen_boundaries:
            raise ValueError("recorded book boundaries must retain their actual source order")
        self._matched_until(event.available_ns, checkpoint)
        self._native_before(event.available_ns, checkpoint)
        self.clock.advance_to(event.available_ns)
        if event.key != self.original.base.key:
            return
        for row in self._branches.values():
            checkpoint()
            self._expire_entries(row)
            checkpoint()
            if (
                isinstance(event, AggTradePrint)
                and row.engine.profile.external_match is None
                and row.engine.frame is not None
            ):
                trade = CoreTrade(
                    event.seq,
                    event.exchange_ns,
                    event.price,
                    event.quantity,
                    Side.SELL if event.buyer_maker else Side.BUY,
                    event.trade_id,
                    available_utc_ns=event.available_ns,
                )
                self._engine_call(
                    row,
                    "PUBLIC_EVENT",
                    partial(row.engine.observe_trade, trade),
                    source_ref=event.trade_id,
                    source_sequence=event.seq,
                    ready_cut_ns=event.available_ns,
                )
            elif (
                isinstance(event, BarClosed)
                and event.candle.kind is CandleKind.MARK
                and row.engine.profile.external_match is not None
            ):
                mark = CoreMarkObservation(
                    source_event_ref=event.digest(),
                    key=event.key,
                    event_utc_ns=event.exchange_ns,
                    available_utc_ns=event.available_ns,
                    mark_price=event.candle.close,
                    source_sequence=None,
                )
                self._engine_call(
                    row,
                    "PUBLIC_EVENT",
                    partial(row.engine.observe_matched_mark, mark),
                    source_ref=event.source_ref,
                    source_sequence=event.seq,
                )
            elif isinstance(event, FundingSettled):
                self._prepare_native_funding(row, event, checkpoint)
                self._engine_call(
                    row,
                    "PUBLIC_EVENT",
                    partial(
                        row.engine.funding, event.digest(), event.rate, utc_ns=event.exchange_ns
                    ),
                    source_ref=event.source_ref,
                    source_sequence=event.seq,
                )
            else:
                self._engine_call(
                    row,
                    "PUBLIC_EVENT",
                    row.engine.advance,
                    source_ref=event.source_ref,
                    source_sequence=event.seq,
                    ready_cut_ns=event.available_ns,
                )
            checkpoint()
            self._attach_stops(row)
            checkpoint()
            self._cleanup_flat(row, checkpoint)
<<<<<<< HEAD
            self._capture_episode_fills(row)
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973

        if isinstance(event, FundingSettled):
            self._funding = event

    def _prepare_native_funding(
        self, row: _Branch, event: FundingSettled, checkpoint: Callable[[], None]
    ) -> None:
        # PAPER's original preparation advances native orders before booking
        # funding. Unlike a BOOK tie, an equal-ready order here meets the
        # already-current book, before the income is posted.
        now = self.clock.now_utc_ns()
        if row.engine.profile.external_match is not None or not any(
            order.status in _ACTIVE
            and (
                order.ready_ns <= now
                or (
                    order.request.good_till_date_ms is not None
                    and order.request.good_till_date_ms * NS_PER_MS <= now
                )
            )
            for order in row.engine.orders.values()
        ):
            return
        self._engine_call(
            row,
            "ORDER_ADVANCE",
            row.engine.advance,
            source_ref=event.source_ref,
            ready_cut_ns=now,
        )
        checkpoint()
        self._attach_stops(row)
        checkpoint()
        self._cleanup_flat(row, checkpoint)
<<<<<<< HEAD
        self._capture_episode_fills(row)
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973

    def finish(self) -> None:
        if self._next_book is not None:
            raise ValueError("an original financial book observation has no replay boundary")
        if any(row.pending_matches for row in self._branches.values()):
            raise ValueError("an original modeled financial match has not reached replay time")

    def _native_before(self, until_ns: int, checkpoint: Callable[[], None]) -> None:
        """Advance native orders at original deadlines strictly before the next input.

        This is SimExchange._step_before's public-engine composition. Equal-time
        books still enter Core.observe before matching, and equal-time funding
        receives the separate native preparation immediately before its income.
        Time progression consumes a ready occurrence even when GTX remains NEW;
        there is no retry interval, copied matching or second latency calculation.
        """
        while True:
            now = self.clock.now_utc_ns()
            due = [
                (stamp, branch_index, order_index, row, order.order_id)
                for branch_index, row in enumerate(self._branches.values())
                if row.engine.profile.external_match is None
                for order_index, order in enumerate(row.engine.orders.values())
                if order.status in _ACTIVE
                for stamp in (
                    order.ready_ns,
                    None
                    if order.request.good_till_date_ms is None
                    else order.request.good_till_date_ms * NS_PER_MS,
                    # ReplayClock.monotonic_ns is UTC elapsed from this exact
                    # original seed instant. Keep the original policy deadline;
                    # no incoming publication or new TTL supplies this mapping.
                    None
                    if order.order_id not in row.cancellations
                    else self.original.initial_state.last_observed_ns
                    + row.cancellations[order.order_id],
                )
                if stamp is not None and now < stamp < until_ns
            ]
            if not due:
                return
            stamp = min(item[0] for item in due)
            at_stamp: dict[int, tuple[_Branch, str]] = {}
            for candidate, branch_index, _order_index, row, identity in due:
                if candidate == stamp:
                    at_stamp.setdefault(branch_index, (row, identity))
            for row, identity in at_stamp.values():
                checkpoint()
                self.clock.advance_to(stamp)
                original_event, row.current_event = row.current_event, None
                try:
                    self._expire_entries(row)
                    checkpoint()
                    self._engine_call(
                        row,
                        "ORDER_ADVANCE",
                        row.engine.advance,
                        source_ref=identity,
                        original_time_ns=stamp,
                        ready_cut_ns=stamp,
                    )
                    checkpoint()
                    self._attach_stops(row)
                    checkpoint()
                    self._cleanup_flat(row, checkpoint)
<<<<<<< HEAD
                    self._capture_episode_fills(row)
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
                finally:
                    row.current_event = original_event

    def _matched_until(self, until_ns: int, checkpoint: Callable[[], None]) -> None:
        while True:
            due = [
                (pending.due_ns, index, row, pending)
                for index, row in enumerate(self._branches.values())
                for pending in row.pending_matches
                if pending.due_ns <= until_ns
            ]
            if not due:
                return
            _stamp, _index, row, pending = min(due, key=lambda item: item[:2])
            checkpoint()
            self.clock.advance_to(pending.due_ns)
            if pending.matches:
                matched = pending.matches[0]
                self._engine_call(
                    row,
                    "MATCHED_FILL",
                    partial(row.engine.book_matched, core_request_data(pending.request), matched),
                    source_ref=matched.match_ref,
                    original_time_ns=matched.match_ns,
                    modeled=True,
                )
            elif pending.terminal is not None:
                ended = pending.terminal
                self._engine_call(
                    row,
                    "MATCHED_TERMINAL",
                    partial(
                        row.engine.book_matched_terminal, core_request_data(pending.request), ended
                    ),
                    source_ref=ended.end_ref,
                    original_time_ns=ended.end_ns,
                    modeled=True,
                )
            row.pending_matches.remove(pending)
            if len(pending.matches) > 1:
                row.pending_matches.append(replace(pending, matches=pending.matches[1:]))
            checkpoint()
            self._capture_episode_fills(row)

    def _source_order(self, row: _Branch, order: CoreOrder) -> AcceptedRiskOriginal:
        entries = tuple(
            original
            for original in row.accepted
            if original.intent.intent_id == order.request.dispatch_key.intent_id
        )
        managed = tuple(
            execution.decision.produced.state.entry
            for execution in row.management_executions
            if execution.native_order is not None
            and execution.native_order.order_id == order.order_id
            and execution.native_order.request == order.request
<<<<<<< HEAD
            and isinstance(execution.request, OrderRequest)
            and core_request_data(execution.request) == order.request
=======
            and execution.request == order.request
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        )
        if len(entries) + len(managed) != 1:
            raise ValueError("ORIGINAL_NATIVE_ORDER_FINANCIAL_SOURCE_UNAVAILABLE")
        return (*entries, *managed)[0]

    def _account(
        self, row: _Branch, original: AccountState, now: int, mark: Decimal
    ) -> AccountState:
        core = row.engine
        if core.frame is None and core.profile.external_match is None:
            raise ValueError("R/T2 finance requires the original actual mark and depth frame")
        management = row.management_states[-1] if row.management_states else None
        if management is not None and management.quantity != core.quantity.copy_abs():
            management = None
        _, liquidation = core.liquidation_result()
        positions = (
            ()
            if core.quantity == 0
            else (
                HeldPosition(
                    symbol=core.profile.key.symbol,
                    venue=core.profile.key.segment,
                    direction=PositionDirection.LONG
                    if core.quantity > 0
                    else PositionDirection.SHORT,
                    quantity=core.quantity.copy_abs(),
                    entry_price=_required_price(core.entry_price),
                    liquidation_price=liquidation,
                    margin_type=MarginType.ISOLATED,
                    leverage=core.leverage,
                    isolated_wallet=core.collateral,
                    margin_asset=core.profile.margin_asset,
                    stop_price=None
                    if management is None or not management.stop_active
                    else management.stop,
                    trade_ref=None if management is None else management.trade_ref,
                ),
            )
        )
        pending = tuple(
            WorkingEntry(
                symbol=order.request.key.symbol,
                venue=order.request.key.segment,
                direction=PositionDirection.LONG
                if order.request.side is Side.BUY
                else PositionDirection.SHORT,
                quantity=_amount(
                    Fraction(order.request.quantity) - Fraction(order.executed_quantity)
                ),
                price=_required_price(order.request.price),
                stop_price=self._source_order(row, order).approval.stop.trigger_price,
                client_order_id=order.request.client_id,
                trade_ref=management.trade_ref
                if management is not None and management.entry_order_id == order.order_id
                else None,
                state=WorkingEntryState.WORKING,
            )
            for order in _working_entries(core.orders.values())
        )
        pending += tuple(
            WorkingEntry(
                symbol=item.request.key.symbol,
                venue=item.request.key.segment,
                direction=PositionDirection.LONG
                if item.request.side is Side.BUY
                else PositionDirection.SHORT,
                quantity=item.request.quantity,
                price=_required_price(item.request.price),
                stop_price=item.source.approval.stop.trigger_price,
                client_order_id=item.request.client_id,
                trade_ref=None,
                state=WorkingEntryState.WORKING,
            )
            for item in row.pending_matches
            if not any(
                order.request == core_request_data(item.request) for order in core.orders.values()
            )
        )
        posted = max(Decimal(0), core.collateral) if positions or pending else Decimal(0)
        margin = _amount(Fraction(core.wallet) + Fraction(core.unrealized(mark)))
        pool = PoolBalance(
            venue=core.profile.key.segment,
            asset=core.profile.margin_asset,
            wallet_balance=core.wallet,
            margin_balance=margin,
            available_balance=_amount(Fraction(core.wallet) - Fraction(posted)),
        )
        return original.model_copy(
            update={
                "as_of_utc_ns": now,
                "pools": (pool,),
                "positions": positions,
                "working_entries": pending,
            }
        )

    def _guard_account(
        self,
        row: _Branch,
        account: AccountState,
        policy: EvaluationPolicy,
        funding: FundingSample,
        mark: Decimal,
    ) -> PaperAccount:
        core, now = row.engine, account.as_of_utc_ns
        if (core.frame is None and core.profile.external_match is None) or not isinstance(
            policy.guard, GuardFacts
        ):
            raise ValueError("R guard projection requires actual virtual guard and mark originals")
        pool = account.pools[0]
        equity = min(pool.wallet_balance, pool.margin_balance)
        if equity < 0:
            raise ValueError("bankrupt R guard projection requires the original signed-cash route")
        same_day = now // _DAY_NS == row.day_key
        if not same_day:
            # With no position/order across midnight the original native wallet
            # is also opening E_v; no missing mark is approximated.
            row.day_start_equity, row.day_key = equity, now // _DAY_NS
        row.guard_ledger = row.guard_ledger.mark(equity)
        fast = self._fast(row, policy, now)
        row.fast_projection = fast
        posted = max(Decimal(0), core.collateral)
        positions = (
            ()
            if not core.quantity
            else (
                PaperPosition(
                    symbol=core.profile.key.symbol,
                    pool_id=core.profile.margin_asset,
                    side=PositionDirection.LONG if core.quantity > 0 else PositionDirection.SHORT,
                    notional_usd=core.notional(core.quantity, mark),
                    x_pos_usd=posted.copy_negate(),
                    isolated_margin_usd=posted,
                    s_star=mark,
                    whole_cover=False,
                    leverage=core.leverage,
                    predicted_rate=funding.predicted_rate,
                    last_rate=funding.last_rate,
                    is_fast=dict(fast.is_fast)[core.profile.key],
                    liquidation_price=core.liquidation_price(),
                ),
            )
        )
        pending = tuple(
            PaperPendingEntry(
                symbol=item.symbol,
                pool_id=core.profile.margin_asset,
                leg=FenceLeg(
                    side=item.direction,
                    quantity=item.quantity,
                    entry_price=item.price,
                    contract_size=None,
                ),
                declared_stop=_required_price(item.stop_price),
                mark_price=mark,
                leverage=core.leverage,
                predicted_rate=funding.predicted_rate,
                last_rate=funding.last_rate,
            )
            for item in account.working_entries
        )
        venue = PaperVenueAccount(
            venue=VenueId.BINANCE,
            pools=(
                PaperPool(
                    pool_id=core.profile.margin_asset,
                    wallet_balance=pool.wallet_balance,
                    margin_balance=pool.margin_balance,
                    usd_price=self._unit_price,
                ),
            ),
            positions=positions,
            pending_entries=pending,
            day_start_equity_usd=row.day_start_equity,
            hwm_nav=row.guard_ledger.hwm_nav.decimal,
            nav_units=row.guard_ledger.units.decimal,
            reference_capital_usd=row.guard_ledger.reference_capital,
            # BACKTEST guard uses its original scalar carrier; retain the full
            # owner's exact cash graph separately in fast_projection DATA.
            fast_realized_pnl_usd=dict(fast.fast_realized_pnl_usd)[
                VenueId.BINANCE
            ].scalar400_exact(),
            daily_latch=row.state.day.latched
            or (
                same_day and row.guard is not None and row.guard.venues[VenueId.BINANCE].daily_latch
            ),
            fast_latch=False if row.guard is None else row.guard.venues[VenueId.BINANCE].fast_latch,
            drawdown_rest_until_ns=None
            if row.guard is None
            else row.guard.venues[VenueId.BINANCE].drawdown_rest_until_ns,
        )
        return PaperAccount(
            book=RiskBook.BACKTEST,
            venues=(venue,),
            as_of_ns=now,
            facts_seq=row.revision,
            registered_authorities=policy.guard.registered_authorities,
            total_latch=policy.guard.total_latch
            or (row.guard is not None and row.guard.total_latch),
            fast_latch_total=policy.guard.fast_latch_total
            or (row.guard is not None and row.guard.fast_latch_total),
        )

    def _fast(self, row: _Branch, policy: EvaluationPolicy, now: int) -> CoreFastProjection:
        """Use the owner's one FAST/fee/funding history calculation on this actual world."""
        core = row.engine
        terms = {}
        for order in core.orders.values():
            original = self._source_order(row, order).intent
            stop = original.protection.stop if original.protection is not None else None
            terms[order.request.dispatch_key] = PaperIntentFinancial(
                dispatch_key=order.request.dispatch_key,
                is_fast=original.fast_budget,
                declared_stop=None if stop is None else stop.trigger_price,
            )
        return core_fast_projection(
            {core.profile.key: core},
            CoreFastInputs(
                utc_ns=now,
                source=_UNIT_SOURCE,
                max_price_age_ns=policy.book_terms.max_price_age_ns,
                prices=(
                    PaperPoolPrice(
                        venue=VenueId.BINANCE,
                        pool_id=f"{core.profile.key.segment.value}:{core.profile.margin_asset}",
                        usd_price=self._unit_price,
                        utc_ns=now,
                        source=_UNIT_SOURCE,
                    ),
                ),
                intents=tuple(terms.values()),
            ),
            root=self._source_sha256,
        )

    def _original_account(
        self, row: _Branch, inputs: RiskInputs, policy: EvaluationPolicy
    ) -> AccountState:
        origin = policy.guard_origin
        if (
            origin is None
            or origin.book is not RiskBook.BACKTEST
            or (origin.source is not GuardSource.VIRTUAL_ACCOUNT)
            or not isinstance(policy.guard, GuardFacts)
        ):
            raise ValueError("R finance retains actual BACKTEST virtual-guard source originals")
        if self.original.canary_source is not origin.canary_source or (
            self.original.canary_other_venues is not origin.canary_other_venues
        ):
            raise ValueError("R finance preserves the actual original canary source and policy")
        key, profile = row.engine.profile.key, row.engine.profile
        spec, fees = inputs.instrument(key), inputs.fee_rates(key)
        if (
            spec is None
            or fees is None
            or (
                spec.family is not profile.family
                or spec.margin_asset != profile.margin_asset
                or spec.step != profile.quantity_step
                or spec.tick != profile.price_tick
                or fees.maker_rate != profile.maker_fee
                or fees.taker_rate != profile.taker_fee
                or fees.as_of_utc_ns > inputs.now_utc_ns
            )
        ):
            raise ValueError("original financial profile filters and fees match actual risk inputs")
        original = inputs.account(VenueId.BINANCE)
        if (
            type(original) is not AccountState
            or original.durable
            or (len(original.pools) != 1 or original.pools[0].asset != "USDT")
        ):
            raise ValueError("R finance projects one original ephemeral USD-M USDT account")
        if not row.accepted and (original.positions or original.working_entries):
            raise ValueError(
                "initial R financial positions and pending entries require their original seed"
            )
        return original

    def prepare(
        self,
        selected: Profile,
        inputs: RiskInputs,
        policy: EvaluationPolicy,
        observation: RiskObservation,
    ) -> tuple[RiskInputs, RiskState, EvaluationPolicy]:
        row, now = self._branches[selected], inputs.now_utc_ns
        if now != self.clock.now_utc_ns() or observation.now_ns != now:
            raise ValueError("finance and risk retain their original current clock domains")
        if (
            observation.flow
            or observation.reference_flow not in (None, Decimal(0))
            or observation.outcomes
        ):
            raise ValueError(
                "unbound external cash flows or trade-R outcomes cannot enter this R route"
            )
        original = self._original_account(row, inputs, policy)
        market = inputs.market(row.engine.profile.key)
        if market is None or market.mark is None or market.mark.as_of_utc_ns > now:
            raise ValueError("R account marking requires its actual original current mark input")
        account = row.account = self._account(row, original, now, market.mark.mark_price)
        if inputs.reservations:
            raise ValueError(
                "external reservations require their actual owned financial settlement"
            )
        if any(pool.wallet_balance < 0 or pool.margin_balance < 0 for pool in account.pools):
            raise ValueError("bankrupt R account requires the original signed-cash projection")
        updated = inputs.model_copy(update={"accounts": (account,), "reservations": ()})
        marked = equity_marked(updated, row.state.scope, policy.book_terms)
        transition = evaluate_trips(
            row.state,
            observation.model_copy(
                update={
                    "equity": max(Decimal(0), marked.value),
                    "closed_equity": row.engine.wallet if not row.engine.quantity else None,
                    "positions_open": bool(row.engine.quantity),
                }
            ),
            self.original.risk_policy,
        )
        row.state, row.commands = transition.state, (*row.commands, *transition.commands)
        funding = next(
            (item for item in policy.funding if item.key == row.engine.profile.key), None
        )
        ceilings = policy.ceiling
        if funding is None or funding.as_of_utc_ns > now or ceilings is None:
            raise ValueError("R guard uses original actual funding observations and ceilings")
        if self._funding is not None:
            # A newer settlement never renews the prediction's original clock.
            funding = funding.model_copy(update={"last_rate": self._funding.rate})
            policy = replace(
                policy,
                funding=tuple(
                    funding if item.key == funding.key else item for item in policy.funding
                ),
            )
        row.revision += 1
        guard, origin = paper_guard_snapshot(
            self._guard_account(row, account, policy, funding, market.mark.mark_price),
            ceilings,
            self.original.steps,
            self.original.canary,
            canary_source=self.original.canary_source,
            canary_other_venues=self.original.canary_other_venues,
        )
        if isinstance(policy.guard, GuardFacts):
            guard = _operational_refusals(guard, policy.guard)
        row.guard, row.guard_origin = guard, origin
        if row.commands:
            raise ValueError(
                "R risk command dispatch remains an explicit financial integration gap"
            )
        return updated, row.state, replace(policy, guard=guard, guard_origin=origin)

    def prepare_management(
        self, selected: Profile, inputs: RiskInputs
    ) -> tuple[RiskInputs, RiskState]:
        """Project actual native ownership for reducing risk, without entry-fact defaults.

        The existing account model comes from the real admitted entry. Its cash,
        position, working orders and last actually observed native mark are read
        from the same engine. No external mark, incident flag or guard publication
        receives a new timestamp; missing entry-only operands remain unchanged.
        """
        row, now = self._branches[selected], self.clock.now_utc_ns()
        if inputs.book is not RiskBook.BACKTEST or inputs.now_utc_ns != now:
            raise ValueError("management finance retains actual BACKTEST input and replay time")
        if row.account is None or row.engine.frame is None:
            raise ValueError("ORIGINAL_MANAGEMENT_NATIVE_ACCOUNT_OR_MARK_UNAVAILABLE")
        account = row.account = self._account(row, row.account, now, row.engine.frame.mark_price)
        accounts = tuple(
            account if original.venue_id is VenueId.BINANCE else original
            for original in inputs.accounts
        )
        if not any(original.venue_id is VenueId.BINANCE for original in inputs.accounts):
            accounts = (*accounts, account)
        return inputs.model_copy(update={"accounts": accounts}), row.state

    def _management_target(
        self,
        decision: ManagementRiskDecision,
        request: OrderRequest | CancelRequest,
    ) -> tuple[_Branch, CoreOrder]:
        """Recheck the actual retained position/order join before a reducing write."""
        produced = decision.produced
        source, intent, answer = produced.state, produced.intent, decision.answer
        row, now = self._branches[source.profile], self.clock.now_utc_ns()
        entry = row.engine.orders.get(source.entry_order_id)
        if (
            self.boundary_limit is None
            or row.engine.profile.external_match is not None
            or source.job_sha256 != self._source_sha256
            or source not in row.management_states
            or entry is None
            or entry.ownership is not Ownership.OWN
            or entry.request.client_id != source.entry_client_id
            or entry.request.dispatch_key.intent_id != source.entry.intent.intent_id
            or entry.request.key != intent.instrument_key
            or request.key != entry.request.key
            or request.scope != entry.request.scope
            or request.dispatch_key.intent_id != intent.intent_id
            or intent.trade_ref != source.trade_ref
            or decision.pre_state != row.state
            or decision.inputs.now_utc_ns != now
            or decision.event.available_ns != now
            or produced.observation.evaluated_at_ns > now
            or answer.verdict.intent_id != intent.intent_id
            or answer.verdict.book is not RiskBook.BACKTEST
            or answer.verdict.effect is not IntentEffect.RISK_REDUCING
            or answer.verdict.decision is VerdictDecision.REJECTED
            or answer.verdict.dry_run
        ):
            raise ValueError("ORIGINAL_MANAGEMENT_CURRENT_NATIVE_JOIN_UNAVAILABLE")
        if isinstance(request, CancelRequest):
            if (
                produced.step.action is not ManageAction.CANCEL_ENTRY
                or intent.action is not IntentAction.CANCEL_ENTRY
                or request.store is not OrderStore.ORDER
                or intent.target_ref != entry.request.client_id
                or entry.status not in _ACTIVE
                or not (
                    request.client_id == entry.request.client_id
                    or request.venue_order_id == entry.order_id
                )
            ):
                raise ValueError("ORIGINAL_MANAGEMENT_WORKING_ENTRY_JOIN_UNAVAILABLE")
        elif (
            produced.step.action not in {ManageAction.CLOSE, ManageAction.REDUCE}
            or produced.observation.evaluated_at_ns != now
            or intent.action not in {IntentAction.CLOSE, IntentAction.REDUCE}
            or not request.reduce_only
            or request.side is entry.request.side
            or request.quantity != produced.step.quantity
            or not row.management_states
            or row.management_states[-1] != source
            or source.quantity != row.engine.quantity.copy_abs()
            or source.intent_state() is None
            or row.management_unavailable is not None
            or source.stop_order_id not in row.engine.algos
            or row.engine.algos[source.stop_order_id].status is not AlgoStatus.NEW
            or row.engine.algos[source.stop_order_id].request.trigger_price != source.stop
        ):
            raise ValueError("ORIGINAL_MANAGEMENT_HELD_STATE_JOIN_UNAVAILABLE")
        return row, entry

<<<<<<< HEAD
    @staticmethod
    def _entry_request(source: AcceptedRiskOriginal) -> OrderRequest:
        """Read actual accepted authority; native DATA cannot reconstruct it."""
        if source.dispatch is None:
            raise ValueError("ORIGINAL_MANAGEMENT_ENTRY_DISPATCH_UNAVAILABLE")
        return source.dispatch.request

    def management_order(self, decision: ManagementRiskDecision) -> OrderRequest:
        """Use the one owner planner with the actual original native entry operands."""
        source = decision.produced.state
        original = self._entry_request(source.entry)
=======
    def management_order(self, decision: ManagementRiskDecision) -> OrderRequest:
        """Use the one owner planner with the actual original native entry operands."""
        source = decision.produced.state
        original = self._branches[source.profile].engine.orders[source.entry_order_id].request
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        return plan_management_order(
            original_request=original,
            intent=decision.produced.intent,
            step=decision.produced.step,
            scope=original.scope,
            key=original.key,
            entry_side=original.side,
        )

    def management_entry_cancel(self, decision: ManagementRiskDecision) -> CancelRequest:
        """Use the owner planner; CancelRequest has no envelope or synthetic authority."""
        source = decision.produced.state
<<<<<<< HEAD
        original = self._entry_request(source.entry)
=======
        original = self._branches[source.profile].engine.orders[source.entry_order_id].request
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        return plan_management_entry_cancel(
            original_request=original,
            intent=decision.produced.intent,
            step=decision.produced.step,
        )

    def apply_management(
        self,
        decision: ManagementRiskDecision,
        request: OrderRequest | CancelRequest,
        *,
        checkpoint: Callable[[], None],
    ) -> ReferenceManagementExecution:
        """Submit an original owner-built request and retain its exact native prefix.

        No request, financial amount, permission or identity is constructed here.
        The pending record precedes the native operation and remains on every
        cancellation/error path. Later matching uses the existing public native
        scheduler; accepting a request is not a fill or closure claim.
        """
        row = self._branches[decision.produced.state.profile]
        index = len(row.management_executions)
        row.management_executions.append(
            ReferenceManagementExecution(
                decision,
                request,
                self.clock.now_utc_ns(),
                len(row.boundaries),
                None,
                None,
            )
        )
        native, error_type, entry = None, None, None
<<<<<<< HEAD
        data_request: OrderRequest | None = None
        try:
            checkpoint()
            row, entry = self._management_target(decision, request)
            if isinstance(request, CancelRequest):
                operation = partial(row.engine.cancel, entry.order_id)
            else:
                data_request = core_request_data(request)
                operation = partial(row.engine.accept, data_request)
=======
        try:
            checkpoint()
            row, entry = self._management_target(decision, request)
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
            row.current_event = decision.event
            native = self._engine_call(
                row,
                "MANAGEMENT",
<<<<<<< HEAD
                operation,
                source_ref=decision.produced.intent.trigger_ref,
                ready_cut_ns=None
                if isinstance(request, CancelRequest)
                else self.clock.now_utc_ns(),
=======
                partial(row.engine.cancel, entry.order_id)
                if isinstance(request, CancelRequest)
                else partial(row.engine.accept, request),
                source_ref=decision.produced.intent.trigger_ref,
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
            )
        except BaseException as error:
            error_type = type(error).__name__
            raise
        finally:
            if native is None:
                candidates = tuple(
                    order
                    for order in row.engine.own_orders()
                    if (
                        isinstance(request, OrderRequest)
<<<<<<< HEAD
                        and data_request is not None
                        and order.request == data_request
=======
                        and order.request == request
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
                        and order.request.client_id == request.client_id
                    )
                    or (
                        isinstance(request, CancelRequest)
                        and entry is not None
                        and order.order_id == entry.order_id
                    )
                )
                native = candidates[0] if len(candidates) == 1 else None
            row.management_executions[index] = replace(
                row.management_executions[index], native_order=native, error_type=error_type
            )
        checkpoint()
        self._cleanup_flat(row, checkpoint)
<<<<<<< HEAD
        self._capture_episode_fills(row)
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        return row.management_executions[index]

    def accept(
        self,
        selected: Profile,
        intent: TradeIntent,
        inputs: RiskInputs,
        policy: EvaluationPolicy,
        answer: GateAnswer,
        dispatch: DispatchPlan,
        *,
        match: ReferenceMatchPlan | None = None,
    ) -> CoreOrder | None:
        row = self._branches[selected]
        approval = answer.approval
        if approval is None or approval.target_leverage != row.engine.leverage:
            raise ValueError("R financial settings require the original selected leverage")
        instruments = tuple(
            item for item in inputs.instruments if item.key == intent.instrument_key
        )
        if len(instruments) != 1:
            raise ValueError("accepted R finance retains its original selected instrument source")
        source = AcceptedRiskOriginal(
            inputs.now_utc_ns,
            intent,
            equity_for_sizing(inputs, row.state.scope, policy.book_terms),
            answer.verdict,
            approval,
            instruments[0],
            dispatch,
        )
        row.accepted.append(source)
        row.active_day = inputs.now_utc_ns // _DAY_NS
        if row.engine.profile.external_match is not None:
            self._schedule_match(row, source, dispatch, match)
            return None
        if match is not None:
            raise ValueError("T2 matches only on its original public book/trade observations")
        order = self._engine_call(
            row,
            "ENTRY_ACCEPT",
            partial(row.engine.accept, core_request_data(dispatch.request)),
            source_ref=dispatch.request.client_id,
            ready_cut_ns=self.clock.now_utc_ns(),
        )
        row.protections[order.order_id] = dispatch
        if dispatch.entry_cancel_due_mono_ns is not None:
            row.cancellations[order.order_id] = dispatch.entry_cancel_due_mono_ns
        self._attach_stops(row)
        self._capture_native_report_marks(row)
        self._capture_episode_order(row, order)
        return order

    def _schedule_match(
        self,
        row: _Branch,
        source: AcceptedRiskOriginal,
        dispatch: DispatchPlan,
        plan: ReferenceMatchPlan | None,
    ) -> None:
        external = row.engine.profile.external_match
        if plan is None or external is None or plan.result.tier.value != external.tier:
            raise ValueError("T0/T1 requires its actual FM2 result and registered profile tier")
        selected = Profile(external.profile)
        outcome, budget = plan.result.outcome(selected), plan.policy.budget(selected)
        refs = plan.identities.base if selected is Profile.BASE else plan.identities.stress
        if not outcome.fills or outcome.status not in {"FILLED", "PARTIAL"}:
            self._schedule_terminal(row, source, dispatch, plan)
            return
        if len(refs) != len(outcome.fills):
            raise ValueError("every actual profile fill retains its original registered identity")
        if any(
            item.request.client_id == dispatch.request.client_id for item in row.pending_matches
        ):
            raise ValueError("an actual dispatched client identity is already pending")
        arrival = marketable_arrival_ns(source.at_ns, budget)
        matches = tuple(
            CoreMatchedFill(
                match_ref=refs[index],
                source_event_ref=fill.source_event_ref,
                key=dispatch.request.key,
                side=dispatch.request.side,
                dispatch_key=dispatch.request.dispatch_key,
                decision_ns=source.at_ns,
                arrival_ns=arrival,
                match_ns=fill.match_ns,
                price=fill.price,
                quantity=fill.quantity,
                maker=fill.liquidity is Liquidity.MAKER,
                final=index == len(outcome.fills) - 1,
                decision_price=plan.result.decision_price,
                arrival_price=fill.reference_price,
                latency_model_version=budget.model_version,
                latency_source=budget.source,
                cost_model_version=plan.cost_model_version,
                paired_result_ref=plan.identities.paired_result_ref,
                base_price=plan.result.base.fills[index].price
                if index < len(plan.result.base.fills)
                else None,
                stress_price=plan.result.stress.fills[index].price
                if index < len(plan.result.stress.fills)
                else None,
                labels=(*(label.value for label in plan.result.labels), budget.source),
            )
            for index, fill in enumerate(outcome.fills)
        )
        if any(matched.match_ns <= self.clock.now_utc_ns() for matched in matches):
            raise ValueError("an actual new marketable match follows its decision instant")
        row.pending_matches.append(ReferencePendingMatch(dispatch.request, source, matches))

    def _schedule_terminal(
        self,
        row: _Branch,
        source: AcceptedRiskOriginal,
        dispatch: DispatchPlan,
        plan: ReferenceMatchPlan,
    ) -> None:
        external = row.engine.profile.external_match
        if external is None:
            raise ValueError("original external matcher profile required")
        selected = Profile(external.profile)
        outcome, budget = plan.result.outcome(selected), plan.policy.budget(selected)
        ended = (
            plan.identities.base_terminal
            if selected is Profile.BASE
            else plan.identities.stress_terminal
        )
        if ended is None:
            raise ValueError(
                "an original no-fill terminal timestamp, identity and outcome are required"
            )
        if (
            outcome.fills
            or outcome.status not in {"EXPIRED", "REJECTED"}
            or ended.status.value != outcome.status
            or ended.reason != outcome.reason
            or ended.rejection_code != outcome.reject_code
            or ended.key != dispatch.request.key
            or ended.side is not dispatch.request.side
            or ended.dispatch_key != dispatch.request.dispatch_key
            or ended.decision_ns != source.at_ns
            or ended.arrival_ns != marketable_arrival_ns(source.at_ns, budget)
            or ended.decision_price != plan.result.decision_price
            or ended.latency_model_version != budget.model_version
            or ended.latency_source != budget.source
            or ended.cost_model_version != plan.cost_model_version
            or ended.paired_result_ref != plan.identities.paired_result_ref
        ):
            raise ValueError(
                "original terminal outcome retains the actual request, FM2 result and model clocks"
            )
        row.pending_matches.append(ReferencePendingMatch(dispatch.request, source, (), ended))
