"""Scoped risk state and kill-switch transitions (L0, Phase 4 task R8).

Owner document: .cache/p4-design/PLAN.md R8, D-01/D-06/D-24 and amendments 4-8;
    .cache/mv-design/PLAN.md 4.4 (NAV flows); si-design 4.5 G17 (reset floor).
Filled in: Phase 4 (AR-P-04), R8, after the SI0 wire landed.

Every time is exchange-corrected and supplied by the caller. No clock, I/O or order execution
lives here. A transition describes audit events FIRST, then commands and the new state; R11
must append its events durably before publishing the state or executing its commands. Failure
to append is ENGINE_FAULT, never permission to resume. Records are ready for Phase 5's store.
NAV units are exact rational pairs, so deposits cannot create drawdown through rounding.
The engine's marked-equity ledger is independent of the guard's E_v ledger.
"""

from decimal import ROUND_FLOOR, Context, Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Final, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, model_validator

from trader_domain.clock import NS_PER_S, SECONDS_PER_DAY
from trader_domain.guard_wire import (
    GuardCode,
    GuardFacts,
    HumanResumeKind,
    RefusalKind,
    encode,
    kind_of,
)
from trader_domain.risk_book import RiskScope, ScopeKind
from trader_domain.risk_codes import RiskCode, catalogue_order
from trader_domain.risk_inputs import RealizedResult, TradeOutcome
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_records import (
    GENESIS_HASH,
    EventKind,
    ExactDecimal,
    KillSwitchEngaged,
    KillSwitchReleased,
    RecordIntegrityError,
    RecordKind,
    ReleaseCause,
    RiskEvent,
    RiskEventRecord,
    RiskStateRecord,
    content_hash,
    plain_object,
)
from trader_domain.risk_sizing import KellyState
from trader_domain.venues import InstrumentKey, venue_of

DAY_NS: Final = SECONDS_PER_DAY * NS_PER_S
HOUR_S: Final = 3600
DISAGREEMENT_LIMIT: Final = 3
DAILY_STEPS: Final = (Decimal(".20"),)
DRAWDOWN_STEPS: Final = (Decimal(".25"),)
_DIVISION: Final = Context(prec=50, rounding=ROUND_FLOOR)
NonnegativeInt = Annotated[StrictInt, Field(ge=0)]
PositiveInt = Annotated[StrictInt, Field(gt=0)]
Share = Annotated[ExactDecimal, Field(gt=0, le=1)]


class StateError(ValueError):
    """State, an observation or a requested transition is not admissible."""


class ResumeRefusedError(StateError):
    """The actor, evidence, cooldown or continuing condition prevents release."""


class StateStatus(StrEnum):
    FRESH = "FRESH"
    RESTORED = "RESTORED"
    UNRESTORED = "UNRESTORED"


class TripSource(StrEnum):
    ENGINE = "ENGINE"
    GUARD = "GUARD"


class ResumeActor(StrEnum):
    SYSTEM = "SYSTEM"
    HUMAN = "HUMAN"
    HUMAN_SAFEBOX = "HUMAN_SAFEBOX"


class TripKind(StrEnum):
    DRAWDOWN = "DRAWDOWN"
    LOSS_VELOCITY = "LOSS_VELOCITY"
    CONSECUTIVE_LOSSES = "CONSECUTIVE_LOSSES"
    DATA_OUTAGE = "DATA_OUTAGE"
    AI_FAULT = "AI_FAULT"
    EXCHANGE_FAULT = "EXCHANGE_FAULT"
    ENGINE_FAULT = "ENGINE_FAULT"
    USER_STOP = "USER_STOP"
    RECON_UNRESOLVED = "RECON_UNRESOLVED"
    LIQUIDATION = "LIQUIDATION"
    WITHDRAWALS_ENABLED = "WITHDRAWALS_ENABLED"
    KEY_OR_ACCOUNT_CHANGE = "KEY_OR_ACCOUNT_CHANGE"
    TOTAL_LOSS = "TOTAL_LOSS"
    GUARD_DISAGREE = "GUARD_DISAGREE"
    DAILY_LOSS = "DAILY_LOSS"
    FAST_LOSS = "FAST_LOSS"
    FAST_TOTAL_LOSS = "FAST_TOTAL_LOSS"
    SBOX_UNSTABLE = "SBOX_UNSTABLE"


class KillCommand(StrEnum):
    CANCEL_ENTRIES = "CANCEL_ENTRIES"
    FLATTEN = "FLATTEN"


class FaultKind(StrEnum):
    INVALID_INTENT = "INVALID_INTENT"
    MALFORMED_RESPONSE = "MALFORMED_RESPONSE"
    CALC_FAILURE = "CALC_FAILURE"
    VERIFIER_FAILURE = "VERIFIER_FAILURE"
    OUTAGE_EPISODE = "OUTAGE_EPISODE"
    VALID_RESPONSE = "VALID_RESPONSE"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class Rational(_Model):
    """A reduced exact ratio, persistable without a float or a repeating decimal."""

    numerator: StrictInt
    denominator: PositiveInt

    @classmethod
    def of(cls, value: Fraction | Decimal | int) -> Self:
        number = Fraction(value)
        return cls(numerator=number.numerator, denominator=number.denominator)

    @property
    def fraction(self) -> Fraction:
        return Fraction(self.numerator, self.denominator)

    @property
    def decimal(self) -> Decimal:
        return _DIVISION.divide(Decimal(self.numerator), Decimal(self.denominator))

    @model_validator(mode="after")
    def _reduced(self) -> Self:
        if self.fraction.denominator != self.denominator:
            raise ValueError("a rational pair is reduced")
        return self


class NavLedger(_Model):
    """Marked-equity NAV, closed-equity HWM and reference capital R (A4/A5)."""

    equity: Annotated[ExactDecimal, Field(ge=0)]
    # R is initial capital plus net flows; withdrawing realised profits may make it <= 0.
    reference_capital: ExactDecimal
    units: Rational
    nav: Rational
    hwm_nav: Rational
    hwm_closed_nav: Rational
    # Old records did not retain this high across drawdown resumes. None is unknown,
    # and requires a verified history rebuild rather than inventing a historical high.
    total_hwm_nav: Rational | None = Field(default=None, exclude_if=lambda value: value is None)
    estimated: StrictBool = False

    @classmethod
    def start(cls, equity: Decimal) -> Self:
        return cls(
            equity=equity,
            reference_capital=equity,
            units=Rational.of(equity),
            nav=Rational.of(1),
            hwm_nav=Rational.of(1),
            hwm_closed_nav=Rational.of(1),
            total_hwm_nav=Rational.of(1),
        )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.units.fraction <= 0 or self.hwm_nav.fraction <= 0:
            raise ValueError("units and HWM are positive")
        if self.nav.fraction != Fraction(self.equity) / self.units.fraction:
            raise ValueError("NAV equals marked equity divided by units")
        if (
            not self.estimated and self.hwm_nav.fraction < self.nav.fraction
        ) or self.hwm_closed_nav.fraction <= 0:
            raise ValueError("a HWM cannot be below the current NAV")
        if self.total_hwm_nav is not None and (
            self.total_hwm_nav.fraction <= 0
            or (not self.estimated and self.total_hwm_nav.fraction < self.nav.fraction)
        ):
            raise ValueError("the total-loss high is positive and covers the current NAV")
        return self

    def mark(
        self, equity: Decimal, *, closed_equity: Decimal | None = None, estimated: bool = False
    ) -> Self:
        nav = Fraction(equity) / self.units.fraction
        closed = self.hwm_closed_nav.fraction
        if closed_equity is not None and not estimated:
            closed = max(closed, Fraction(closed_equity) / self.units.fraction)
        return self.model_validate(
            {
                **self.model_dump(),
                "equity": equity,
                "nav": Rational.of(nav),
                "hwm_nav": self.hwm_nav
                if estimated
                else Rational.of(max(self.hwm_nav.fraction, nav)),
                "hwm_closed_nav": Rational.of(closed),
                "total_hwm_nav": self.total_hwm_nav
                if estimated or self.total_hwm_nav is None
                else Rational.of(max(self.total_hwm_nav.fraction, nav)),
                "estimated": estimated,
            }
        )

    def flow(self, amount: Decimal, *, reference_delta: Decimal | None = None) -> Self:
        """A capital flow; the original same-amount NAV/R-E law is unchanged by default.

        KR12 explicitly separates p_last/par trip-NAV units (``amount``) from booked
        worst-case aggregate reference (``reference_delta``). With that purpose-specific
        operation, approval-projection R-E and trip NAV/DD are neutral; stored reference
        minus trip equity need not be. Neither prior R nor the unit history is revalued.
        """
        if reference_delta is not None and (
            type(reference_delta) is not Decimal or not reference_delta.is_finite()
        ):
            raise StateError("an explicit reference flow is a finite Decimal")
        if self.nav.fraction <= 0:
            raise StateError("a flow cannot be unitised at zero NAV")
        units = self.units.fraction + Fraction(amount) / self.nav.fraction
        return self.model_validate(
            {
                **self.model_dump(),
                "equity": _exact_decimal(Fraction(self.equity) + Fraction(amount)),
                "reference_capital": _exact_decimal(
                    Fraction(self.reference_capital)
                    + Fraction(amount if reference_delta is None else reference_delta)
                ),
                "units": Rational.of(units),
            }
        )

    def rebase(self) -> Self:
        """A drawdown resume changes only its HWM, never the total-loss reference."""
        if self.nav.fraction <= 0:
            raise ResumeRefusedError("a zero-equity account cannot resume")
        return self.model_copy(update={"hwm_nav": self.nav})

    @property
    def drawdown(self) -> Fraction:
        return max(Fraction(0), 1 - self.nav.fraction / self.hwm_nav.fraction)

    @property
    def total_drawdown(self) -> Fraction:
        if self.total_hwm_nav is None:
            raise StateError("the total-loss high needs verified history")
        return max(Fraction(0), 1 - self.nav.fraction / self.total_hwm_nav.fraction)

    def rebase_total(self) -> Self:
        """Only the authenticated resume of this venue's total-loss stop resets its high."""
        if self.nav.fraction <= 0 or self.estimated:
            raise ResumeRefusedError("total-loss resume needs fresh positive equity")
        return self.model_copy(update={"total_hwm_nav": self.nav})


def _exact_decimal(value: Fraction) -> Decimal:
    number = _DIVISION.divide(Decimal(value.numerator), Decimal(value.denominator))
    if Fraction(number) != value:
        raise StateError("an amount cannot be represented exactly as a Decimal")
    return number


class DayLedger(_Model):
    day_key: NonnegativeInt
    start_nav: Rational
    start_equity: Annotated[ExactDecimal, Field(ge=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    realized_net: Rational = Field(
        default=Rational.of(0), exclude_if=lambda value: value.numerator == 0
    )
    latched: StrictBool = False

    @classmethod
    def start(cls, *, now_ns: int, nav: Rational, equity: Decimal | None = None) -> Self:
        return cls(day_key=_day_key(now_ns), start_nav=nav, start_equity=equity)

    def loss(self, nav: Rational) -> Fraction:
        """Closed-trade net loss / this venue's day-start equity; marks never enter it.

        ``nav`` remains accepted for existing readers; the daily result is independent of it.
        An old record without the closed-result baseline remains blocked until reconstructed.
        """
        del nav
        if self.start_equity is None or self.start_equity == 0:
            return Fraction(1)
        return max(Fraction(0), -self.realized_net.fraction / Fraction(self.start_equity))


def _day_key(now_ns: int) -> int:
    if type(now_ns) is not int or now_ns < 0:
        raise StateError("time is a nonnegative corrected-clock integer")
    return now_ns // DAY_NS


class WorkingLimits(_Model):
    """Learning writes these; R8 can only reset/tighten them (A7 and G17)."""

    risk_per_trade: Share = Decimal(".005")
    daily_loss: Share = Decimal(".20")
    drawdown: Share = Decimal(".25")
    fast: Share = Decimal(".02")
    daily_pending: Share | None = None
    drawdown_pending: Share | None = None


def _floor_step(old: Decimal, loss: Fraction, steps: tuple[Decimal, ...]) -> Decimal:
    if len(steps) == 1:
        return min(old, steps[0])
    width = Fraction(steps[1]) - Fraction(steps[0])
    eligible = [step for step in steps if Fraction(step) - loss >= width]
    return min(old, eligible[0] if eligible else steps[-1])


def reset_working(
    limits: WorkingLimits, ledger: NavLedger, day: DayLedger, *, reset_fast: bool = False
) -> WorkingLimits:
    """QR2-05: resetting cannot create a drawdown/daily breach by lowering its limit."""
    daily = _floor_step(limits.daily_loss, day.loss(ledger.nav), DAILY_STEPS)
    drawdown = _floor_step(limits.drawdown, ledger.drawdown, DRAWDOWN_STEPS)
    return WorkingLimits(
        daily_loss=daily,
        drawdown=drawdown,
        daily_pending=daily if daily > DAILY_STEPS[0] else None,
        drawdown_pending=drawdown if drawdown > DRAWDOWN_STEPS[0] else None,
        fast=Decimal(".02") if reset_fast else limits.fast,
    )


class RiskPolicy(_Model):
    """Documented defaults; callers supply the current effective/working values."""

    total_loss_fraction: Share = Decimal(".40")
    daily_loss_fraction: Share = Decimal(".20")
    max_drawdown_fraction: Share = Decimal(".25")
    loss_velocity_fraction: Share = Decimal(".015")
    loss_velocity_window_s: PositiveInt = HOUR_S
    max_consecutive_losses: PositiveInt = 10
    data_outage_trip_s: PositiveInt = 1800
    data_outage_trip_episodes: PositiveInt = 6
    ai_invalid_trip_count: PositiveInt = 5
    ai_malformed_trip_count: PositiveInt = 3
    engine_fault_trip_count: PositiveInt = 20
    engine_fault_window_s: PositiveInt = 600
    transient_cool_s: PositiveInt = 900
    loss_cool_s: PositiveInt = SECONDS_PER_DAY
    drawdown_cool_s: PositiveInt = SECONDS_PER_DAY
    resume_multiplier: Share = Decimal(".5")
    resume_trades: PositiveInt = 5
    flatten_drawdown: StrictBool = False


class Trip(_Model):
    trip_id: StrictStr
    kind: TripKind
    source: TripSource
    scope: RiskScope
    started_ns: NonnegativeInt
    clean_since_ns: NonnegativeInt | None = None
    condition_holds: StrictBool = True
    flatten: StrictBool = False
    flat_since_ns: NonnegativeInt | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class FaultReport(_Model):
    event_id: Annotated[StrictStr, Field(min_length=1)]
    kind: FaultKind
    at_ns: NonnegativeInt
    code: RiskCode | None = None


class EquityPoint(_Model):
    at_ns: NonnegativeInt
    nav: Rational


class KellyBucket(_Model):
    strategy_version_id: StrictStr
    state: KellyState


class LastLoss(_Model):
    key: InstrumentKey
    at_ns: NonnegativeInt
    quantity: Annotated[ExactDecimal, Field(gt=0)]
    risk_fraction: Share


class ResumeAuthorization(_Model):
    resume_id: StrictStr
    trip_ids: tuple[StrictStr, ...]


class RiskState(_Model):
    book: RiskBook
    scope: RiskScope
    durable: StrictBool
    status: StateStatus
    ledger: NavLedger
    day: DayLedger
    working: WorkingLimits = WorkingLimits()
    trips: tuple[Trip, ...] = ()
    consecutive_losses: NonnegativeInt = 0
    malformed_streak: NonnegativeInt = 0
    outcomes_seen: tuple[StrictStr, ...] = ()
    realized_seen: tuple[StrictStr, ...] = Field(default=(), exclude_if=lambda value: not value)
    last_outcome_key: tuple[NonnegativeInt, StrictStr] | None = None
    last_losses: tuple[LastLoss, ...] = ()
    kelly: tuple[KellyBucket, ...] = ()
    served_intent_ids: tuple[StrictStr, ...] = ()
    faults: tuple[FaultReport, ...] = ()
    incident_ids: tuple[StrictStr, ...] = ()
    equity_points: tuple[EquityPoint, ...] = ()
    guard_disagreements: tuple[NonnegativeInt, ...] = ()
    headroom_refusals: tuple[NonnegativeInt, ...] = ()
    consumed_resumes: tuple[StrictStr, ...] = ()
    resume_authorizations: tuple[ResumeAuthorization, ...] = ()
    trip_sequence: NonnegativeInt = 0
    flow_ids: tuple[StrictStr, ...] = ()
    outage_started_ns: NonnegativeInt | None = None
    resume_remaining: NonnegativeInt = 0
    resume_multiplier: Share = Decimal(".5")
    last_observed_ns: NonnegativeInt
    last_guard_seq: NonnegativeInt | None = None
    last_guard_as_of_ns: NonnegativeInt | None = None
    last_guard_sha256: StrictStr | None = None
    equity_estimated: StrictBool = False
    working_reset_pending: StrictBool = False

    @classmethod
    def start(
        cls, *, book: RiskBook, scope: RiskScope, equity: Decimal, durable: bool, now_ns: int
    ) -> Self:
        ledger = NavLedger.start(equity)
        return cls(
            book=book,
            scope=scope,
            durable=durable,
            status=StateStatus.UNRESTORED if durable else StateStatus.FRESH,
            ledger=ledger,
            day=DayLedger.start(now_ns=now_ns, nav=ledger.nav, equity=equity),
            last_observed_ns=now_ns,
            equity_points=(EquityPoint(at_ns=now_ns, nav=ledger.nav),),
        )

    @model_validator(mode="after")
    def _identities(self) -> Self:
        ids = [trip.trip_id for trip in self.trips]
        identities = [(trip.kind, trip.source, trip.scope) for trip in self.trips]
        if len(ids) != len(set(ids)) or len(identities) != len(set(identities)):
            raise ValueError("an active trip has one id and one scoped identity")
        if self.durable and self.status is StateStatus.FRESH:
            raise ValueError("a durable account is never FRESH")
        return self

    def trip(self, kind: TripKind, source: TripSource = TripSource.ENGINE) -> Trip | None:
        return next(
            (trip for trip in self.trips if trip.kind is kind and trip.source is source), None
        )

    def blocks(self, effect: IntentEffect) -> bool:
        """Effects, rather than action names: a widening protection move increases risk."""
        if effect is not IntentEffect.RISK_INCREASING:
            return False
        return self.day.latched or bool(self.trips) or self.status is StateStatus.UNRESTORED


def _absent(value: object) -> bool:
    return value is None


class RiskObservation(_Model):
    """One fresh caller-owned snapshot; event IDs make incident/flow processing idempotent."""

    now_ns: NonnegativeInt
    equity: Annotated[ExactDecimal, Field(ge=0)]
    closed_equity: Annotated[ExactDecimal, Field(ge=0)] | None = None
    flow: ExactDecimal = Decimal(0)
    reference_flow: ExactDecimal | None = Field(default=None, exclude_if=_absent)
    flow_id: StrictStr | None = None
    positions_open: StrictBool = False
    data_bad: StrictBool = False
    no_brain: StrictBool = False
    exchange_fault: StrictBool = False
    active_conditions: tuple[TripKind, ...] = ()
    faults: tuple[FaultReport, ...] = ()
    outcomes: tuple[TradeOutcome, ...] = ()
    realized_results: tuple[RealizedResult, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    day_opening_equity: Annotated[ExactDecimal, Field(ge=0)] | None = Field(
        default=None, exclude_if=_absent
    )
    estimated: StrictBool = False
    clock_usable: StrictBool = True
    reconciled: StrictBool = True
    brain_delay: StrictBool = False
    engine_restart_checked: StrictBool = Field(default=False, exclude_if=lambda value: not value)
    reconciliation_corrected: StrictBool = Field(default=False, exclude_if=lambda value: not value)
    liquidation_reviewed: StrictBool = Field(default=False, exclude_if=lambda value: not value)


class ResumeFacts(_Model):
    now_ns: NonnegativeInt
    condition_holds: StrictBool
    reconciled: StrictBool
    positions_flat: StrictBool = False
    brain_delay: StrictBool = False
    guard: GuardFacts | None = None
    clock_usable: StrictBool = True
    engine_restart_checked: StrictBool = False
    reconciliation_corrected: StrictBool = False
    liquidation_reviewed: StrictBool = False


class ScopedCommand(_Model):
    kind: KillCommand
    scope: RiskScope
    trip_id: StrictStr


class StateTransition(_Model):
    """Ordered effect description: audit ``events`` before state/commands become effective."""

    state: RiskState
    events: tuple[RiskEvent, ...] = ()
    commands: tuple[ScopedCommand, ...] = ()
    step_resets: tuple[RiskScope, ...] = ()
    fast_step_reset: StrictBool = False
    notices: tuple[StrictStr, ...] = ()


_HUMAN_ONLY: Final = frozenset(
    {
        TripKind.USER_STOP,
        TripKind.WITHDRAWALS_ENABLED,
        TripKind.KEY_OR_ACCOUNT_CHANGE,
        TripKind.TOTAL_LOSS,
    }
)
_TRANSIENT: Final = frozenset(
    {TripKind.DATA_OUTAGE, TripKind.AI_FAULT, TripKind.EXCHANGE_FAULT, TripKind.GUARD_DISAGREE}
)


def human_only(kind: TripKind) -> bool:
    """A trip only his own act clears (P4 AMENDMENT 4); since P5 AMENDMENT 5 that act is on the
    safe-box page, so core.sock's risk.resume refuses it."""
    return kind in _HUMAN_ONLY


_LOSS_TRIPS: Final = frozenset({TripKind.CONSECUTIVE_LOSSES, TripKind.LOSS_VELOCITY})
_INVALID_CODES: Final = frozenset(
    {
        RiskCode.NO_STOP,
        RiskCode.STOP_WRONG_SIDE,
        RiskCode.STOP_BEYOND_LIQUIDATION,
        RiskCode.STOP_TOO_TIGHT,
        RiskCode.PRICE_OUT_OF_BAND,
        RiskCode.TAKE_PROFIT_WRONG_SIDE,
    }
)
_HUMAN_KIND: Final = {
    TripKind.ENGINE_FAULT: HumanResumeKind.ENGINE_FAULT,
    TripKind.USER_STOP: HumanResumeKind.STOP_LIVE,
    TripKind.RECON_UNRESOLVED: HumanResumeKind.RECON_UNRESOLVED,
    TripKind.LIQUIDATION: HumanResumeKind.LIQUIDATION,
    TripKind.WITHDRAWALS_ENABLED: HumanResumeKind.WITHDRAWALS_ENABLED,
    TripKind.KEY_OR_ACCOUNT_CHANGE: HumanResumeKind.KEY_OR_ACCOUNT_CHANGE,
    TripKind.TOTAL_LOSS: HumanResumeKind.TOTAL_LOSS,
}
_TRIP_CODE: Final = {
    TripKind.DRAWDOWN: RiskCode.LIMIT_DRAWDOWN,
    TripKind.DAILY_LOSS: RiskCode.LIMIT_DAILY_LOSS,
    TripKind.LOSS_VELOCITY: RiskCode.LIMIT_LOSS_VELOCITY,
    TripKind.CONSECUTIVE_LOSSES: RiskCode.LIMIT_CONSECUTIVE_LOSSES,
}


def _scope_text(scope: RiskScope) -> str:
    return scope.venue.value if scope.venue is not None else "AGGREGATE"


def _updated(state: RiskState, **changes: object) -> RiskState:
    return RiskState.model_validate({**state.model_dump(), **changes})


def mark_pre_flow_equity(state: RiskState, equity: Decimal, *, estimated: bool) -> RiskState:
    """Mark the native pre-flow ledger; working limits and all other state stay unchanged."""
    return _updated(state, ledger=state.ledger.mark(equity, estimated=estimated))


def _engage(
    state: RiskState,
    *,
    kind: TripKind,
    source: TripSource,
    now_ns: int,
    flatten: bool = False,
    scope: RiskScope | None = None,
) -> StateTransition:
    if state.trip(kind, source) is not None:
        return StateTransition(state=state)
    scope = scope or (
        RiskScope.aggregate()
        if kind in _HUMAN_ONLY and kind is not TripKind.TOTAL_LOSS
        else state.scope
    )
    trip_id = "trip_" + content_hash(
        {
            "book": state.book.value,
            "scope": _scope_text(scope),
            "kind": kind.value,
            "source": source.value,
            "at_ns": now_ns,
            "sequence": state.trip_sequence,
        }
    )
    trip = Trip(
        trip_id=trip_id, kind=kind, source=source, scope=scope, started_ns=now_ns, flatten=flatten
    )
    commands = [ScopedCommand(kind=KillCommand.CANCEL_ENTRIES, scope=scope, trip_id=trip_id)]
    if flatten:
        commands.append(ScopedCommand(kind=KillCommand.FLATTEN, scope=scope, trip_id=trip_id))
    event = KillSwitchEngaged(
        event_kind=EventKind.KILL_SWITCH_ENGAGED,
        book=state.book,
        trip_id=trip_id,
        reason_codes=catalogue_order(
            (RiskCode.KILL_SWITCH_ACTIVE, _TRIP_CODE.get(kind, RiskCode.KILL_SWITCH_ACTIVE))
        ),
        flatten=flatten,
        scope=_scope_text(scope),
        source=source.value,
    )
    reset_fast = scope.kind is ScopeKind.AGGREGATE or kind is TripKind.FAST_LOSS
    if state.equity_estimated:
        working = state.working.model_copy(
            update={
                "risk_per_trade": Decimal(".005"),
                "fast": Decimal(".02") if reset_fast else state.working.fast,
            }
        )
    else:
        working = reset_working(state.working, state.ledger, state.day, reset_fast=reset_fast)
    return StateTransition(
        state=_updated(
            state,
            trips=(*state.trips, trip),
            working=working,
            trip_sequence=state.trip_sequence + 1,
            working_reset_pending=state.working_reset_pending or state.equity_estimated,
        ),
        events=(event,),
        commands=tuple(commands),
        step_resets=(scope,),
        fast_step_reset=reset_fast,
        notices=(f"{kind.value}: {_scope_text(scope)}",),
    )


def _combine(first: StateTransition, second: StateTransition) -> StateTransition:
    return StateTransition(
        state=second.state,
        events=(*first.events, *second.events),
        commands=(*first.commands, *second.commands),
        step_resets=tuple(dict.fromkeys((*first.step_resets, *second.step_resets))),
        fast_step_reset=first.fast_step_reset or second.fast_step_reset,
        notices=(*first.notices, *second.notices),
    )


def _consume_outcomes(state: RiskState, outcomes: tuple[TradeOutcome, ...]) -> RiskState:
    count = state.consecutive_losses
    remaining = state.resume_remaining
    seen = set(state.outcomes_seen)
    losses = {loss.key: loss for loss in state.last_losses}
    last_key = state.last_outcome_key
    for outcome in sorted(outcomes, key=lambda row: (row.closed_utc_ns, row.trade_ref)):
        if outcome.book is not state.book or venue_of(outcome.venue) not in state.scope.venues:
            continue
        if outcome.trade_ref in seen:
            continue
        if outcome.closed_utc_ns > state.last_observed_ns:
            raise StateError("a closed trade cannot come from the future")
        key = (outcome.closed_utc_ns, outcome.trade_ref)
        if last_key is not None and key < last_key:
            raise StateError("closed outcomes must arrive in chronological order")
        last_key = key
        seen.add(outcome.trade_ref)
        remaining = max(0, remaining - 1)
        if outcome.r_net < 0:
            count += 1
            losses[outcome.key] = LastLoss(
                key=outcome.key,
                at_ns=outcome.closed_utc_ns,
                quantity=outcome.quantity,
                risk_fraction=outcome.risk_fraction,
            )
        elif outcome.r_net > 0:
            count = 0
        # A breakeven trade does not reset a consecutive-loss counter (M52).
        if outcome.r_net >= 0:
            losses.pop(outcome.key, None)
    return _updated(
        state,
        consecutive_losses=count,
        resume_remaining=remaining,
        outcomes_seen=tuple(sorted(seen)),
        last_outcome_key=last_key,
        last_losses=tuple(losses.values()),
    )


def _consume_realized(state: RiskState, results: tuple[RealizedResult, ...]) -> RiskState:
    seen = set(state.realized_seen)
    realized = state.day.realized_net.fraction
    for result in results:
        if result.book is not state.book or result.venue not in state.scope.venues:
            continue
        if result.at_ns > state.last_observed_ns:
            raise StateError("a realized result cannot come from the future")
        if result.event_id in seen:
            continue
        seen.add(result.event_id)
        if _day_key(result.at_ns) == state.day.day_key:
            realized += Fraction(result.pnl_net)
    return _updated(
        state,
        realized_seen=tuple(sorted(seen)),
        day=state.day.model_copy(update={"realized_net": Rational.of(realized)}),
    )


def _consume_faults(state: RiskState, observation: RiskObservation) -> RiskState:
    known = set(state.incident_ids)
    reports = list(state.faults)
    malformed = state.malformed_streak
    for report in observation.faults:
        if report.at_ns > observation.now_ns:
            raise StateError("an incident cannot come from the future")
        if report.event_id in known:
            continue
        known.add(report.event_id)
        if report.kind is FaultKind.INVALID_INTENT and report.code not in _INVALID_CODES:
            continue
        reports.append(report)
        if report.kind is FaultKind.MALFORMED_RESPONSE:
            malformed += 1
        elif report.kind is FaultKind.VALID_RESPONSE:
            malformed = 0
    cutoff = observation.now_ns - DAY_NS
    return _updated(
        state,
        faults=tuple(row for row in reports if row.at_ns >= cutoff),
        incident_ids=tuple(sorted(known)),
        malformed_streak=malformed,
    )


def _fault_count(state: RiskState, kinds: frozenset[FaultKind], cutoff: int) -> int:
    return sum(row.kind in kinds and row.at_ns >= cutoff for row in state.faults)


def _conditions(state: RiskState, obs: RiskObservation, policy: RiskPolicy) -> set[TripKind]:
    conditions = set(obs.active_conditions)
    if obs.no_brain:
        conditions.add(TripKind.AI_FAULT)
    if obs.exchange_fault:
        conditions.add(TripKind.EXCHANGE_FAULT)
    hour_cutoff = obs.now_ns - HOUR_S * NS_PER_S
    invalid = _fault_count(state, frozenset({FaultKind.INVALID_INTENT}), hour_cutoff)
    if (
        invalid >= policy.ai_invalid_trip_count
        or state.malformed_streak >= policy.ai_malformed_trip_count
    ):
        conditions.add(TripKind.AI_FAULT)
    engine = _fault_count(
        state,
        frozenset({FaultKind.CALC_FAILURE, FaultKind.VERIFIER_FAILURE}),
        obs.now_ns - policy.engine_fault_window_s * NS_PER_S,
    )
    if engine >= policy.engine_fault_trip_count and not obs.engine_restart_checked:
        conditions.add(TripKind.ENGINE_FAULT)
    return conditions


def _loss_conditions(state: RiskState, obs: RiskObservation, policy: RiskPolicy) -> set[TripKind]:
    # Every exchange has its own loss calculations. Aggregate equity never stops a venue.
    if state.scope.kind is not ScopeKind.VENUE:
        return set()
    conditions: set[TripKind] = set()
    if (
        not obs.estimated
        and state.ledger.total_hwm_nav is not None
        and state.ledger.total_drawdown >= Fraction(policy.total_loss_fraction)
    ):
        conditions.add(TripKind.TOTAL_LOSS)
    if not obs.estimated and state.ledger.drawdown >= Fraction(
        min(state.working.drawdown, policy.max_drawdown_fraction)
    ):
        conditions.add(TripKind.DRAWDOWN)
    if state.consecutive_losses >= policy.max_consecutive_losses:
        conditions.add(TripKind.CONSECUTIVE_LOSSES)
    peak = max(
        (point.nav.fraction for point in state.equity_points), default=state.ledger.nav.fraction
    )
    if peak > 0 and 1 - state.ledger.nav.fraction / peak >= Fraction(policy.loss_velocity_fraction):
        conditions.add(TripKind.LOSS_VELOCITY)
    return conditions


def _observe(state: RiskState, obs: RiskObservation, policy: RiskPolicy) -> RiskState:
    if obs.now_ns < state.last_observed_ns:
        raise StateError("corrected observation time cannot run backwards")
    ledger = state.ledger
    day = state.day
    flow_ids = state.flow_ids
    if obs.flow != 0 or obs.reference_flow not in {None, Decimal(0)}:
        if not obs.flow_id:
            raise StateError("a capital flow needs an id")
        if obs.flow_id not in flow_ids:
            ledger = ledger.flow(obs.flow, reference_delta=obs.reference_flow)
            if day.start_equity is not None:
                day = day.model_copy(
                    update={
                        "start_equity": max(
                            Decimal(0),
                            _exact_decimal(Fraction(day.start_equity) + Fraction(obs.flow)),
                        )
                    }
                )
            flow_ids = (*flow_ids, obs.flow_id)
    ledger = ledger.mark(obs.equity, closed_equity=obs.closed_equity, estimated=obs.estimated)
    points = tuple(
        point
        for point in state.equity_points
        if point.at_ns >= obs.now_ns - policy.loss_velocity_window_s * NS_PER_S
    )
    if not obs.estimated:
        points = (*points, EquityPoint(at_ns=obs.now_ns, nav=ledger.nav))
    outage = state.outage_started_ns
    if not obs.data_bad:
        outage = None
    elif outage is None:
        outage = obs.now_ns
    state = _updated(
        state,
        ledger=ledger,
        day=day,
        flow_ids=flow_ids,
        equity_points=points,
        outage_started_ns=outage,
        last_observed_ns=obs.now_ns,
        equity_estimated=obs.estimated,
    )
    return _consume_faults(state, obs)


def _pending_working(state: RiskState, *, fresh: bool) -> RiskState:
    if not fresh:
        return state
    if state.working_reset_pending:
        return _updated(
            state,
            working=reset_working(state.working, state.ledger, state.day),
            working_reset_pending=False,
        )
    working = state.working
    floor = reset_working(working, state.ledger, state.day)
    daily = floor.daily_loss if working.daily_pending is not None else working.daily_loss
    drawdown = floor.drawdown if working.drawdown_pending is not None else working.drawdown
    return _updated(
        state,
        working=working.model_copy(
            update={
                "daily_loss": daily,
                "drawdown": drawdown,
                "daily_pending": daily
                if daily > DAILY_STEPS[0] and working.daily_pending is not None
                else None,
                "drawdown_pending": drawdown
                if drawdown > DRAWDOWN_STEPS[0] and working.drawdown_pending is not None
                else None,
            }
        ),
    )


def _automatic_resumes(
    result: StateTransition, obs: RiskObservation, policy: RiskPolicy
) -> StateTransition:
    trips = tuple(
        trip.model_copy(
            update={
                "flat_since_ns": None
                if obs.positions_open or not obs.reconciled or obs.estimated
                else (obs.now_ns if trip.flat_since_ns is None else trip.flat_since_ns)
            }
        )
        if trip.kind is TripKind.DRAWDOWN and trip.source is TripSource.ENGINE
        else trip
        for trip in result.state.trips
    )
    result = result.model_copy(update={"state": _updated(result.state, trips=trips)})
    for trip in result.state.trips:
        if trip.source is TripSource.GUARD or trip.kind in _HUMAN_ONLY:
            continue
        facts = ResumeFacts(
            now_ns=obs.now_ns,
            condition_holds=trip.condition_holds,
            reconciled=obs.reconciled,
            positions_flat=not obs.positions_open,
            brain_delay=obs.brain_delay,
            engine_restart_checked=obs.engine_restart_checked,
            reconciliation_corrected=obs.reconciliation_corrected,
            liquidation_reviewed=obs.liquidation_reviewed,
        )
        try:
            released = resume(
                result.state,
                ResumeActor.SYSTEM,
                trip.trip_id,
                "Automatic cooldown completed",
                facts,
                policy=policy,
            )
        except ResumeRefusedError:
            continue
        result = _combine(result, released)
    return result


def evaluate_trips(
    state: RiskState, observation: RiskObservation, policy: RiskPolicy
) -> StateTransition:
    """Observe one scope, engage trips once, and advance automatic-resume clean timers.

    ``estimated`` equity may block entries by the daily latch, never flatten or raise TOTAL_LOSS.
    Gates (network/clock/reconciliation pending) are handled by R10; unusable corrected time
    cannot release a latch or progress a cooldown here.
    """
    if not observation.clock_usable:
        return StateTransition(state=state)
    state = _observe(state, observation, policy)
    initial = StateTransition(state=state)
    if _day_key(observation.now_ns) > state.day.day_key:
        initial = release_daily_latch(
            state,
            now_ns=observation.now_ns,
            nav=state.ledger.nav,
            policy=policy,
            opening_equity=observation.day_opening_equity,
        )
    state = _consume_outcomes(initial.state, observation.outcomes)
    state = _consume_realized(state, observation.realized_results)
    state = _pending_working(state, fresh=not observation.estimated)
    conditions = _conditions(state, observation, policy) | _loss_conditions(
        state, observation, policy
    )
    if _outage_condition(state, observation, policy):
        conditions.add(TripKind.DATA_OUTAGE)
    trips = tuple(
        trip.model_copy(
            update={
                "condition_holds": trip.kind in conditions,
                "clean_since_ns": None
                if trip.kind in conditions
                else (
                    trip.clean_since_ns if trip.clean_since_ns is not None else observation.now_ns
                ),
            }
        )
        if trip.source is TripSource.ENGINE
        else trip
        for trip in state.trips
    )
    state = _updated(state, trips=trips)
    result = initial.model_copy(update={"state": state})
    for kind in sorted(conditions, key=lambda item: item.value):
        flatten = kind is TripKind.DRAWDOWN and policy.flatten_drawdown
        if observation.estimated and flatten:
            continue
        result = _combine(
            result,
            _engage(
                result.state,
                kind=kind,
                source=TripSource.ENGINE,
                now_ns=observation.now_ns,
                flatten=flatten,
            ),
        )
    state = result.state
    if state.scope.kind is ScopeKind.VENUE and state.day.loss(state.ledger.nav) >= Fraction(
        min(state.working.daily_loss, policy.daily_loss_fraction)
    ):
        result = _combine(result, _latch_daily(state, observation.now_ns))
    return _automatic_resumes(result, observation, policy)


def _outage_condition(state: RiskState, obs: RiskObservation, policy: RiskPolicy) -> bool:
    episodes = _fault_count(state, frozenset({FaultKind.OUTAGE_EPISODE}), obs.now_ns - DAY_NS)
    duration = (
        state.outage_started_ns is not None
        and obs.positions_open
        and obs.now_ns - state.outage_started_ns >= policy.data_outage_trip_s * NS_PER_S
    )
    return duration or episodes >= policy.data_outage_trip_episodes


def _latch_daily(state: RiskState, now_ns: int) -> StateTransition:
    if state.day.latched:
        return StateTransition(state=state)
    result = _engage(state, kind=TripKind.DAILY_LOSS, source=TripSource.ENGINE, now_ns=now_ns)
    return result.model_copy(
        update={"state": _updated(result.state, day=state.day.model_copy(update={"latched": True}))}
    )


def release_daily_latch(
    state: RiskState,
    *,
    now_ns: int,
    nav: Rational,
    policy: RiskPolicy,
    opening_equity: Decimal | None = None,
) -> StateTransition:
    """Only a strictly later corrected-clock UTC day clears the engine's daily latch."""
    key = _day_key(now_ns)
    if now_ns < state.last_observed_ns:
        raise StateError("daily release cannot precede the latest corrected observation")
    if key <= state.day.day_key:
        return StateTransition(state=state)
    daily = state.trip(TripKind.DAILY_LOSS)
    trips = tuple(trip for trip in state.trips if daily is None or trip.trip_id != daily.trip_id)
    # A late current mark cannot prove the value at midnight. The source supplies its
    # verified day opening, adjusted for today's flows; unknown remains UNRESTORED.
    day = DayLedger(day_key=key, start_nav=nav, start_equity=opening_equity)
    working = state.working
    if daily is not None or working.daily_pending is not None:
        working = working.model_copy(update={"daily_loss": DAILY_STEPS[0], "daily_pending": None})
    changes: dict[str, object] = {
        "day": day,
        "working": working,
        "trips": trips,
        "last_observed_ns": now_ns,
    }
    if opening_equity is None:
        changes["status"] = StateStatus.UNRESTORED
    events: tuple[RiskEvent, ...] = ()
    if daily is not None:
        changes.update(
            resume_remaining=policy.resume_trades, resume_multiplier=policy.resume_multiplier
        )
        events = (
            _release_event(
                state, daily, ResumeActor.SYSTEM, "UTC day boundary", ReleaseCause.DAY_BOUNDARY
            ),
        )
    return StateTransition(
        state=_updated(state, **changes),
        events=events,
        notices=("Daily latch released",) if daily else (),
    )


def _release_event(
    state: RiskState, trip: Trip, actor: ResumeActor, reason: str, cause: ReleaseCause
) -> KillSwitchReleased:
    return KillSwitchReleased(
        event_kind=EventKind.KILL_SWITCH_RELEASED,
        book=state.book,
        trip_id=trip.trip_id,
        cause=cause,
        scope=_scope_text(trip.scope),
        source=trip.source.value,
        actor=actor.value,
        reason=reason,
    )


def _human_evidence(state: RiskState, trip: Trip, facts: ResumeFacts) -> str:
    if facts.guard is None:
        raise ResumeRefusedError("a human-only trip requires the safe-box record")
    kind = _HUMAN_KIND[trip.kind]
    for record in facts.guard.human_resumes:
        if record.kind is not kind:
            continue
        if record.resume_id in state.consumed_resumes and not any(
            use.resume_id == record.resume_id and trip.trip_id in use.trip_ids
            for use in state.resume_authorizations
        ):
            continue
        if not trip.started_ns <= record.at_ns <= facts.now_ns:
            continue
        if set(trip.scope.venues) <= set(record.scope):
            return record.resume_id
    raise ResumeRefusedError("no matching unconsumed safe-box resume in this scope")


def _authorize_resume(state: RiskState, resume_id: str, facts: ResumeFacts) -> RiskState:
    if resume_id in state.consumed_resumes:
        return state
    if facts.guard is None:
        raise ResumeRefusedError("the authorization must come from the safe box")
    record = next(item for item in facts.guard.human_resumes if item.resume_id == resume_id)
    trip_ids = tuple(
        trip.trip_id
        for trip in state.trips
        if _HUMAN_KIND.get(trip.kind) is record.kind
        and trip.started_ns <= record.at_ns
        and set(trip.scope.venues) <= set(record.scope)
    )
    return _updated(
        state,
        consumed_resumes=(*state.consumed_resumes, resume_id),
        resume_authorizations=(
            *state.resume_authorizations,
            ResumeAuthorization(resume_id=resume_id, trip_ids=trip_ids),
        ),
    )


def _check_resume(trip: Trip, actor: ResumeActor, facts: ResumeFacts, policy: RiskPolicy) -> None:
    if trip.source is TripSource.GUARD:
        raise ResumeRefusedError("core cannot clear a GUARD-source trip")
    if (
        facts.now_ns < trip.started_ns
        or not facts.reconciled
        or facts.brain_delay
        or not facts.clock_usable
    ):
        raise ResumeRefusedError(
            "resume needs corrected time, clean reconciliation and no brain delay"
        )
    if trip.kind in _HUMAN_ONLY:
        if actor is not ResumeActor.HUMAN_SAFEBOX:
            raise ResumeRefusedError("only HUMAN_SAFEBOX may release a human-only stop")
        if facts.condition_holds and trip.kind is not TripKind.TOTAL_LOSS:
            raise ResumeRefusedError("the trip condition still holds")
        return
    if trip.kind is TripKind.DAILY_LOSS:
        raise ResumeRefusedError("the daily latch waits for the next UTC day")
    own_checks = {
        TripKind.ENGINE_FAULT: facts.engine_restart_checked,
        TripKind.RECON_UNRESOLVED: facts.reconciliation_corrected,
        TripKind.LIQUIDATION: facts.liquidation_reviewed,
    }
    if trip.kind in own_checks:
        if facts.condition_holds or not own_checks[trip.kind]:
            raise ResumeRefusedError("automatic recovery needs its completed own checks")
        return
    wait, since = _resume_wait(trip, facts, policy)
    if actor is ResumeActor.SYSTEM and facts.now_ns - since < wait * NS_PER_S:
        raise ResumeRefusedError("the full cooldown has not elapsed")
    if trip.kind is TripKind.LOSS_VELOCITY and facts.condition_holds:
        raise ResumeRefusedError("the loss-velocity condition still holds")


def _resume_wait(trip: Trip, facts: ResumeFacts, policy: RiskPolicy) -> tuple[int, int]:
    if trip.kind is TripKind.DRAWDOWN:
        if not facts.positions_flat:
            if facts.condition_holds:
                raise ResumeRefusedError("drawdown still blocks new entries")
            return 0, facts.now_ns
        wait = policy.drawdown_cool_s
        if trip.flat_since_ns is None:
            raise ResumeRefusedError("drawdown resume needs a continuously flat reconciled book")
        since = trip.flat_since_ns
    elif trip.kind in _LOSS_TRIPS:
        wait = policy.loss_cool_s
        since = trip.started_ns
    else:
        if facts.condition_holds or trip.condition_holds or trip.clean_since_ns is None:
            raise ResumeRefusedError("the transient trip must be continuously clean")
        wait = policy.transient_cool_s
        since = trip.clean_since_ns
    return wait, since


def resume(
    state: RiskState,
    actor: ResumeActor,
    trip_id: str,
    reason: str,
    facts: ResumeFacts,
    *,
    policy: RiskPolicy | None = None,
) -> StateTransition:
    """Release one trip; returned audit events precede state/command effects (KS-03)."""
    if not reason.strip():
        raise ResumeRefusedError("a resume needs its audited reason")
    trip = next((item for item in state.trips if item.trip_id == trip_id), None)
    if trip is None:
        raise ResumeRefusedError("unknown trip")
    if facts.now_ns < state.last_observed_ns:
        raise ResumeRefusedError("resume cannot precede the latest corrected observation")
    policy = policy or RiskPolicy()
    _check_resume(trip, actor, facts, policy)
    if trip.kind is TripKind.DRAWDOWN and (state.equity_estimated or state.ledger.estimated):
        raise ResumeRefusedError("drawdown rebase needs fresh marked equity")
    if trip.kind in _HUMAN_ONLY:
        state = _authorize_resume(state, _human_evidence(state, trip, facts), facts)
    ledger = state.ledger
    if trip.kind is TripKind.DRAWDOWN and facts.positions_flat:
        ledger = ledger.rebase()
    if trip.kind is TripKind.TOTAL_LOSS:
        ledger = ledger.rebase_total()
    if state.equity_estimated:
        working = state.working.model_copy(
            update={
                "risk_per_trade": Decimal(".005"),
                "fast": Decimal(".02")
                if trip.scope.kind is ScopeKind.AGGREGATE
                else state.working.fast,
            }
        )
    else:
        working = reset_working(
            state.working, ledger, state.day, reset_fast=trip.scope.kind is ScopeKind.AGGREGATE
        )
    state = _updated(
        state,
        ledger=ledger,
        working=working,
        trips=tuple(item for item in state.trips if item.trip_id != trip.trip_id),
        resume_remaining=policy.resume_trades,
        resume_multiplier=policy.resume_multiplier,
        consecutive_losses=0 if trip.kind in _LOSS_TRIPS else state.consecutive_losses,
        malformed_streak=0 if trip.kind is TripKind.AI_FAULT else state.malformed_streak,
        last_observed_ns=facts.now_ns,
        working_reset_pending=state.working_reset_pending or state.equity_estimated,
    )
    cause = (
        ReleaseCause.SYSTEM_COOLDOWN if actor is ResumeActor.SYSTEM else ReleaseCause.USER_RESUME
    )
    return StateTransition(
        state=state,
        events=(_release_event(state, trip, actor, reason, cause),),
        notices=(f"Resumed {trip.kind.value}: {_scope_text(trip.scope)}",),
    )


def to_record(
    state: RiskState, *, at_utc_ns: int, prev_hash: str = GENESIS_HASH
) -> RiskStateRecord:
    return RiskStateRecord(
        record_kind=RecordKind.RISK_STATE,
        prev_hash=prev_hash,
        at_utc_ns=at_utc_ns,
        book=state.book,
        state=plain_object(state),
    ).sealed()


def from_record(record: RiskStateRecord) -> RiskState:
    """Verified restore; the caller maps any failure to ENGINE_FAULT (D-01, KS-02)."""
    record.verify()
    try:
        state = RiskState.model_validate(record.state)
    except ValueError as exc:
        raise RecordIntegrityError("the saved risk state is unreadable") from exc
    if state.book is not record.book:
        raise RecordIntegrityError("the saved state names another book")
    baseline_missing = state.ledger.total_hwm_nav is None or state.day.start_equity is None
    status = (
        StateStatus.UNRESTORED
        if baseline_missing or state.status is StateStatus.UNRESTORED
        else StateStatus.RESTORED
    )
    return _updated(state, status=status)


def establish_restored(
    state: RiskState, *, ledger: NavLedger, day: DayLedger, now_ns: int, reconciled: bool
) -> StateTransition:
    """Phase 5 supplies a verified history/baseline and a clean reconciliation, never a checksum
    of an UNRESTORED placeholder. Existing counters, trips and idempotency history survive.
    """
    if (
        not reconciled
        or now_ns < state.last_observed_ns
        or day.day_key != _day_key(now_ns)
        or ledger.total_hwm_nav is None
        or day.start_equity is None
    ):
        raise StateError("a restored baseline needs clean current reconciliation and its UTC day")
    return StateTransition(
        state=_updated(
            state,
            ledger=ledger,
            day=day,
            status=StateStatus.RESTORED,
            last_observed_ns=now_ns,
        )
    )


def restore_state(record: RiskStateRecord, *, fallback: RiskState, now_ns: int) -> StateTransition:
    """Fail closed with ENGINE_FAULT when a supplied saved state is unreadable.

    A state saved on an earlier UTC day than ``now_ns`` comes back UNRESTORED: the outage spans
    00:00, so today's day-start NAV is not known (a loss after 00:00 would otherwise vanish into
    the first observation's baseline) until Phase 5 rebuilds it from the income history and
    ``establish_restored`` supplies today's day ledger (H5-08, D-01)."""
    try:
        restored = from_record(record)
        if restored.book is not fallback.book or restored.scope != fallback.scope:
            raise RecordIntegrityError("a state belongs to another book or scope")
        if restored.last_observed_ns > now_ns:
            raise RecordIntegrityError("a saved risk state cannot come from the future")
        if restored.day.day_key < _day_key(now_ns):
            restored = _updated(restored, status=StateStatus.UNRESTORED)
    except (ValueError, TypeError):
        return _engage(
            fallback, kind=TripKind.ENGINE_FAULT, source=TripSource.ENGINE, now_ns=now_ns
        )
    return StateTransition(state=restored)


def transition_records(
    transition: StateTransition, *, at_utc_ns: int, prev_hash: str = GENESIS_HASH
) -> tuple[RiskEventRecord | RiskStateRecord, ...]:
    """The audit-first chain a repository must append atomically (KS-03)."""
    records: list[RiskEventRecord | RiskStateRecord] = []
    previous = prev_hash
    for event in transition.events:
        record = RiskEventRecord(
            record_kind=RecordKind.RISK_EVENT,
            prev_hash=previous,
            at_utc_ns=at_utc_ns,
            event=event,
        ).sealed()
        records.append(record)
        previous = record.record_hash
    records.append(to_record(transition.state, at_utc_ns=at_utc_ns, prev_hash=previous))
    return tuple(records)


_DISAGREEMENT_CODES: Final = frozenset(
    {
        GuardCode.ALLOWLIST,
        GuardCode.ENVELOPE_MISMATCH,
        GuardCode.FORM,
        GuardCode.ISOLATED_ONLY,
        GuardCode.STOP_SIDE,
        GuardCode.NO_BRAIN_AUTHORITY,
        GuardCode.AUTHORITY_UNATTESTED,
        GuardCode.AUTHORITY_VETOED,
        GuardCode.RISK_PER_TRADE,
        GuardCode.LEVERAGE,
        GuardCode.LIQUIDATION_BUFFER,
        GuardCode.PROTECTION_FLOOR,
        GuardCode.SETTING,
        GuardCode.CANCEL_UNKNOWN,
    }
)


def record_guard_refusal(
    state: RiskState,
    code: GuardCode,
    *,
    approved: bool,
    event_id: str,
    now_ns: int,
    policy: RiskPolicy | None = None,
) -> StateTransition:
    """Count only approved-write categorical inconsistencies (A8 R8, cited-snapshot kinds).

    Classification is the guard's signed answer, never a reclassification against a newer view.
    HEADROOM_* observations are retained for the separate headroom detector, never disagreement.
    """
    policy = policy or RiskPolicy()
    if state.scope.kind is not ScopeKind.VENUE or now_ns < state.last_observed_ns or not event_id:
        raise StateError("a guard refusal needs its venue, event id and corrected time")
    if not approved or event_id in state.incident_ids:
        return StateTransition(state=state)
    state = _updated(state, incident_ids=(*state.incident_ids, event_id), last_observed_ns=now_ns)
    if code.value.startswith("GUARD.HEADROOM_"):
        return StateTransition(
            state=_updated(state, headroom_refusals=(*state.headroom_refusals, now_ns))
        )
    if kind_of(code) is RefusalKind.RACE or code not in _DISAGREEMENT_CODES:
        return StateTransition(state=state)
    existing = state.trip(TripKind.GUARD_DISAGREE)
    if existing is not None:
        trips = tuple(
            trip.model_copy(update={"condition_holds": True, "clean_since_ns": None})
            if trip.trip_id == existing.trip_id
            else trip
            for trip in state.trips
        )
        return StateTransition(state=_updated(state, trips=trips))
    times = tuple(at for at in state.guard_disagreements if at >= now_ns - DAY_NS)
    state = _updated(state, guard_disagreements=(*times, now_ns))
    result = _engage(state, kind=TripKind.GUARD_DISAGREE, source=TripSource.ENGINE, now_ns=now_ns)
    if len(result.state.guard_disagreements) >= DISAGREEMENT_LIMIT:
        result = _combine(
            result,
            _engage(
                result.state, kind=TripKind.ENGINE_FAULT, source=TripSource.ENGINE, now_ns=now_ns
            ),
        )
    return result


def _guard_latches(state: RiskState, facts: GuardFacts) -> dict[TripKind, RiskScope]:
    active: dict[TripKind, RiskScope] = {}
    if state.scope.venue is not None:
        venue = facts.venues.get(state.scope.venue)
        if venue is None:
            raise StateError("guard facts omit this venue")
        if venue.daily_latch:
            active[TripKind.DAILY_LOSS] = state.scope
        if venue.drawdown_rest_until_ns is not None:
            active[TripKind.DRAWDOWN] = state.scope
        if venue.fast_latch:
            active[TripKind.FAST_LOSS] = state.scope
        if venue.total_latch:
            active[TripKind.TOTAL_LOSS] = state.scope
    global_latches = {
        TripKind.SBOX_UNSTABLE: facts.sbox_unstable,
    }
    active.update((kind, RiskScope.aggregate()) for kind, holds in global_latches.items() if holds)
    return active


def mirror_guard(
    state: RiskState, facts: GuardFacts, *, now_ns: int, policy: RiskPolicy | None = None
) -> StateTransition:
    """Mirror LIVE guard latches. PAPER and twins must not consume LIVE latches (A8 R10)."""
    if state.book is not RiskBook.LIVE:
        raise StateError("LIVE guard latches cannot be mirrored into another book")
    policy = policy or RiskPolicy()
    if facts.as_of_ns > now_ns or now_ns < state.last_observed_ns:
        raise StateError("guard facts and corrected observation time must not be from the future")
    fingerprint = content_hash({"guard_wire": encode(facts).decode("ascii")})
    if state.last_guard_seq is not None:
        if facts.facts_seq < state.last_guard_seq or (
            state.last_guard_as_of_ns is not None and facts.as_of_ns < state.last_guard_as_of_ns
        ):
            raise StateError("guard facts cannot go backwards")
        if facts.facts_seq == state.last_guard_seq:
            if fingerprint != state.last_guard_sha256:
                raise StateError("a guard sequence cannot name different facts")
            return StateTransition(state=state)
    state = _updated(
        state,
        last_guard_seq=facts.facts_seq,
        last_guard_as_of_ns=facts.as_of_ns,
        last_guard_sha256=fingerprint,
        last_observed_ns=now_ns,
    )
    active = _guard_latches(state, facts)
    result = StateTransition(state=state)
    for kind, scope in active.items():
        result = _combine(
            result,
            _engage(
                result.state,
                kind=kind,
                source=TripSource.GUARD,
                now_ns=now_ns,
                scope=scope,
                flatten=False,
            ),
        )
    for trip in result.state.trips:
        if trip.source is not TripSource.GUARD or trip.kind in active:
            continue
        result = _combine(result, _clear_guard(result.state, trip, facts, now_ns, policy))
    return result


def _clear_guard(
    state: RiskState, trip: Trip, facts: GuardFacts, now_ns: int, policy: RiskPolicy
) -> StateTransition:
    if trip.kind is TripKind.TOTAL_LOSS:
        evidence = ResumeFacts(
            now_ns=now_ns,
            condition_holds=False,
            reconciled=True,
            guard=facts,
        )
        try:
            resume_id = _human_evidence(state, trip, evidence)
            if state.equity_estimated:
                return StateTransition(state=state)
            ledger = state.ledger.rebase_total()
        except ResumeRefusedError:
            return StateTransition(state=state)
        state = _authorize_resume(state, resume_id, evidence)
        state = _updated(state, ledger=ledger)
    return StateTransition(
        state=_updated(
            state,
            trips=tuple(item for item in state.trips if item.trip_id != trip.trip_id),
            resume_remaining=policy.resume_trades,
            resume_multiplier=policy.resume_multiplier,
        ),
        events=(
            _release_event(
                state, trip, ResumeActor.SYSTEM, "Guard facts cleared", ReleaseCause.GUARD_CLEARED
            ),
        ),
        notices=(f"Guard latch cleared: {trip.kind.value}",),
    )
