"""OP18 host fault campaign: SYNTHETIC crash shapes through ``PositionManager`` with
SimExchange-style faults injected at its ``ManagementExecutionPort``.

Owner document: the Phase 10-11 plan (.cache/p10-design/PLAN.md), OP18 Behaviour ("SimExchange
faults: latency 0.3-2 s, 429 and 503 bursts, -2021 on stop placement, a 30 s stream gap,
slippage x10") and its Assertions; OP15 PM-2 (never close because a tightening is impossible,
it would be -2021) and PP-8 (reduce and close are never blocked).

What runs here: the real ``PositionManager`` (``open``/``handle``/``recover``/``filled``) with the
in-memory journal and risk doubles of ``test_manager_runtime``, an exchange clock over the real
``ManualClock`` (no real wait, no busy spin: latency only advances the manual clock), and
``_FaultPort``, an in-test venue double with a seeded deterministic fault schedule. The marks
are the 4 worst-order events per closed 1m bar of ``manage_campaign.worst_intrabar_path`` over
three SYNTHETIC shapes: a crash-down long, a squeeze-up short and a long whose crash falls in a
30 s mark-stream gap. The venue sees every mark (its exchange stop protects during the gap); the
manager sees the marks outside the gap and the venue's stop fills (the user stream).

Every assertion is a plain ``check_*`` function with its own message, and each has a mutant
port or manager variant below that turns exactly that check RED (lesson 81).

The crash-long campaign strands a reduction behind a 429 on its stop. Its PP-8 decided-exit check
was RED on PositionManager (the strict xfail ``PP8_DEFECT`` of db3ad503d: recover ended the
reduction NOT_SENT by version once the confirmed stop bumped ``state_ver``). recover now
re-prepares that exit at the new version after the stop and sends it, so CRASH_LONG holds every
check; the old drop survives only as the manager mutant ``_StaleExitDroppedOnRecover``. The
thesis-invalidated review is still supplied once, never refed until a fill appears.

This is HOST evidence only: no SimExchange, no real ExecEngine or kill harness, no router, no
X-M1..X-M3 data (BLOCKED; nothing is fetched or read from an archive), and not OP18 acceptance.
All numbers are SYNTHETIC.
The K19 producer migration uses supported native thesis-invalidated reviews. Existing numeric
outcome pins remain UNMEASURED on this changed producer until the official Linux run.
"""

import asyncio
import random
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.position.support import FILL_NS, HOUR_NS, make_facts, make_profile, make_short
from tests.unit.position.test_campaign_paths import BAR0_MS, MINUTE_MS, _pair
from tests.unit.position.test_manager_runtime import INTERVAL_NS, _Journal, _Risk, _trade
from tests.unit.risk.support import TRADE_ID, intent_document
from trader.positions import manager as manager_module
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExecutionAvailability,
    ExecutionProgress,
    ManagedTrade,
    ManagementEvent,
    ManagementRecord,
    ManagementRequest,
    PositionManager,
)
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_campaign import (
    MarkPathEvent,
    PathLeg,
    PathObservation,
    liquidation_path_events,
    worst_intrabar_path,
)
from trader_domain.manage_eval import decide_manage
from trader_domain.manage_vocab import (
    REASON_CATEGORY,
    STYLE_OF,
    ExitCategory,
    ExitProfile,
    HoldNote,
    LiquidationFacts,
    ManageAction,
    ManageDecision,
    ManageFacts,
    ManageFilters,
    ManageReason,
    ManageState,
    ManageStep,
    ReviewDirective,
    TrailSpec,
)
from trader_domain.risk_intent import IntentAction, TradeIntent
from trader_domain.risk_ports import GateAnswer

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
QUIET = TrailSpec(exchange_trail=False)
BUFFER = D("0.50")
GAP_MS = 30_000
"""The OP18 mark-stream gap."""
LATENCY_MS = (300, 2_000)
"""The OP18 venue latency range, drawn per port call from the seeded schedule."""
BASE_SLIPPAGE = D("0.02")
SLIPPAGE_FACTOR = 10
"""The OP18 slippage x10 on every reduce-only fill (a manager exit or the exchange stop)."""
MAX_RECOVERIES = 12
"""A bound on recover attempts after one fault, so a stuck pending action fails, never hangs."""
REDUCING_ACTIONS = frozenset(
    {
        IntentAction.MOVE_PROTECTION,
        IntentAction.REDUCE,
        IntentAction.CLOSE,
        IntentAction.CANCEL_ENTRY,
    }
)
EXITS = frozenset({ManageAction.CLOSE, ManageAction.REDUCE})
TERMINAL = frozenset({DispatchState.COMPLETED, DispatchState.REJECTED, DispatchState.NOT_SENT})


# ---------------------------------------------------------------------------------------------
# The seeded fault schedule and the fault-injecting execution port
# ---------------------------------------------------------------------------------------------


class VenueFaultError(Exception):
    """A transport fault: 429 or 503. ``dispatched`` says whether the venue applied the write
    before the reply was lost (only the port knows; the manager must ask ``status``)."""

    def __init__(self, code: int, *, dispatched: bool) -> None:
        super().__init__(f"synthetic venue fault {code} (dispatched={dispatched})")
        self.code = code
        self.dispatched = dispatched


@dataclass(frozen=True, slots=True, kw_only=True)
class FaultPlan:
    """A deterministic schedule: the latency of each call and the length of each burst come from
    ``random.Random(seed)``; where a fault strikes is keyed by ``(action, n)``, the n-th submit of
    that management action (retries included), or by the n-th status call."""

    seed: int
    rate_limited: frozenset[tuple[ManageAction, int]] = frozenset()
    """A 429 burst (2 or 3 submit calls, refused before dispatch) starts at these submits."""
    lost_reply: frozenset[tuple[ManageAction, int]] = frozenset()
    """The venue applies these submits, then the reply is lost (503)."""
    status_unavailable: frozenset[int] = frozenset()
    """A 503 burst (1 or 2 status calls) starts at these status calls."""
    reject_2021: frozenset[int] = frozenset()
    """These stop placements (counted when they reach the venue) are refused with -2021."""
    gap_from_ms: int | None = None
    """The mark-stream gap starts this many ms after BAR0 and lasts GAP_MS."""


@dataclass(slots=True, kw_only=True)
class PortEntry:
    """One port observation, in call order. ``segment`` is the driver call it belongs to."""

    segment: int
    segment_kind: str
    op: str
    intent_id: str = ""
    action: ManageAction | None = None
    detail: str = ""


class _ExchangeClock:
    """``ExchangeClock`` over the real ``ManualClock``: corrected time never reads the host."""

    def __init__(self, manual: ManualClock) -> None:
        self.manual = manual

    def corrected_utc_ns(self) -> int:
        return self.manual.now_utc_ns()

    def reach(self, at_ns: int) -> None:
        self.manual.advance_ns(max(at_ns - self.manual.now_utc_ns(), 0))


class _FaultPort:
    """The venue double: one position, its exchange stop, its idempotent order book.

    ``mutation`` selects one wrong venue behaviour for the mutant tests:
    ``stop_lost`` never triggers the exchange stop; ``reject_exits_in_fault`` refuses an exit
    (terminal REJECTED) where the plan has a lost reply; ``duplicate_on_retry`` forgets a lost
    reply (status says NOT_SENT) and writes again on the same id; ``never_reconciles`` answers
    UNKNOWN for a lost reply forever; ``drop_exits`` answers every reduction or close with
    NOT_SENT and never writes it (an exit the venue silently drops).
    """

    def __init__(
        self,
        *,
        clock: _ExchangeClock,
        side: PositionDirection,
        quantity: Decimal,
        stop: Decimal,
        plan: FaultPlan,
        mutation: str | None = None,
    ) -> None:
        self.clock = clock
        self.sign = 1 if side is LONG else -1
        self.position = quantity
        self.stop = stop
        self.mark: Decimal | None = None
        self.plan = plan
        self.mutation = mutation
        self.rng = random.Random(plan.seed)  # noqa: S311 - a seeded fault schedule, not a secret
        self.orders: dict[str, ExecutionProgress] = {}
        self.writes: list[str] = []
        self.lost: set[str] = set()
        self.log: list[PortEntry] = []
        self.fills: list[tuple[str, Decimal, Decimal, Decimal]] = []
        """(source, quantity, price, reference price): every reduce-only fill at the venue."""
        self.latencies_ms: list[int] = []
        self.counts: dict[str, int] = {}
        self.submits: dict[ManageAction, int] = {}
        self.statuses = 0
        self.placements = 0
        self.burst_429 = 0
        self.burst_503 = 0
        self.segment = 0
        self.segment_kind = "open"

    # -- driver hooks -------------------------------------------------------------------------

    def begin(self, kind: str) -> None:
        self.segment += 1
        self.segment_kind = kind

    def _note(self, op: str, **fields: Any) -> None:
        self.log.append(
            PortEntry(segment=self.segment, segment_kind=self.segment_kind, op=op, **fields)
        )

    def _count(self, name: str) -> None:
        self.counts[name] = self.counts.get(name, 0) + 1

    def _latency(self) -> None:
        delay = self.rng.randint(*LATENCY_MS)
        self.latencies_ms.append(delay)
        self.clock.manual.advance_ns(delay * NS_PER_MS)

    def on_mark(self, mark: Decimal) -> Decimal:
        """The venue's own mark stream: the exchange stop fires at or through it (slippage x10).
        Returns the quantity the stop closed (0 when it did not fire)."""
        self.mark = mark
        if self.position == 0 or self.mutation == "stop_lost":
            return D(0)
        if self.sign * (mark - self.stop) > 0:
            return D(0)
        quantity = self.position
        price = self.stop - self.sign * BASE_SLIPPAGE * SLIPPAGE_FACTOR
        self.fills.append(("STOP", quantity, price, self.stop))
        self.position = D(0)
        self._note("stop_fill", detail=str(quantity))
        return quantity

    # -- ManagementExecutionPort --------------------------------------------------------------

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        self._latency()
        intent_id = command.intent.intent_id
        action = command.step.action
        nth = self.submits.get(action, 0)
        self.submits[action] = nth + 1
        placed = intent_id in self.orders
        self._note(
            "submit",
            intent_id=intent_id,
            action=action,
            detail=self._risk_detail(command, answer, placed=placed),
        )
        if placed and self.mutation != "duplicate_on_retry":
            return self.orders[intent_id]
        if action in EXITS and self.mutation == "drop_exits":
            # Silent: no outcome entry and no write, only the NOT_SENT answer.
            return ExecutionProgress(intent_id=intent_id, sequence=0, state=DispatchState.NOT_SENT)
        if (action, nth) in self.plan.rate_limited:
            self.burst_429 = self.rng.randint(2, 3)
        if self.burst_429:
            self.burst_429 -= 1
            self._count("429")
            raise VenueFaultError(429, dispatched=False)
        lost = (action, nth) in self.plan.lost_reply
        if lost and action in EXITS and self.mutation == "reject_exits_in_fault":
            refused = ExecutionProgress(
                intent_id=intent_id, sequence=0, state=DispatchState.REJECTED
            )
            self.orders[intent_id] = refused
            self._note("outcome", intent_id=intent_id, action=action, detail="-1008")
            return refused
        outcome = self._execute(command)
        if lost:
            self.lost.add(intent_id)
            self._count("503_lost")
            raise VenueFaultError(503, dispatched=True)
        return outcome

    async def status(self, command: ManagementRequest) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        self._latency()
        nth = self.statuses
        self.statuses += 1
        action = next(
            (e.action for e in self.log if e.op == "submit" and e.intent_id == intent_id), None
        )
        self._note("status", intent_id=intent_id, action=action)
        if nth in self.plan.status_unavailable:
            self.burst_503 = self.rng.randint(1, 2)
        if self.burst_503:
            self.burst_503 -= 1
            self._count("503_status")
            raise VenueFaultError(503, dispatched=False)
        if intent_id in self.lost and self.mutation == "duplicate_on_retry":
            return ExecutionProgress(intent_id=intent_id, sequence=1, state=DispatchState.NOT_SENT)
        if intent_id in self.lost and self.mutation == "never_reconciles":
            return ExecutionProgress(intent_id=intent_id, sequence=1, state=DispatchState.UNKNOWN)
        if intent_id in self.orders:
            return replace(self.orders[intent_id], sequence=1)
        return ExecutionProgress(intent_id=intent_id, sequence=0, state=DispatchState.NOT_SENT)

    # -- the venue ----------------------------------------------------------------------------

    def _risk_detail(self, command: ManagementRequest, answer: GateAnswer, *, placed: bool) -> str:
        """Why this submit would increase risk, or "" (judged against the venue's own state)."""
        problems: list[str] = []
        if placed:
            problems.append("REFIRE")
        if command.intent.action not in REDUCING_ACTIONS:
            problems.append(f"ACTION:{command.intent.action}")
        if answer.verdict.intent_id != command.intent.intent_id:
            problems.append("ANSWER")
        step = command.step
        if step.action is ManageAction.TIGHTEN_STOP and not placed:
            assert step.stop is not None
            if self.sign * (step.stop - self.stop) <= 0:
                problems.append(f"WIDEN:{self.stop}->{step.stop}")
        if step.action in EXITS and step.quantity is not None and step.quantity > self.position:
            problems.append(f"OVERSIZE:{step.quantity}>{self.position}")
        return ",".join(problems)

    def _execute(self, command: ManagementRequest) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        step = command.step
        self.writes.append(intent_id)
        if step.action is ManageAction.TIGHTEN_STOP:
            assert step.stop is not None
            assert self.mark is not None
            nth = self.placements
            self.placements += 1
            through = self.sign * (self.mark - step.stop) <= 0
            widen = self.sign * (step.stop - self.stop) <= 0
            if nth in self.plan.reject_2021 or through or widen or self.position == 0:
                code = "-2021" if not widen and self.position else "-4xxx"
                if code == "-2021":
                    self._count("-2021")
                outcome = ExecutionProgress(
                    intent_id=intent_id, sequence=0, state=DispatchState.REJECTED
                )
                detail = code
            else:
                self.stop = step.stop
                outcome = ExecutionProgress(
                    intent_id=intent_id,
                    sequence=0,
                    state=DispatchState.COMPLETED,
                    confirmed_stop=step.stop,
                )
                detail = "placed"
        elif step.action in EXITS:
            assert step.quantity is not None
            assert self.mark is not None
            quantity = min(step.quantity, self.position)
            if quantity == 0:
                # Reduce-only against a flat position (-2022): the venue has nothing to reduce.
                outcome = ExecutionProgress(
                    intent_id=intent_id, sequence=0, state=DispatchState.REJECTED
                )
                detail = "-2022"
            else:
                price = self.mark - self.sign * BASE_SLIPPAGE * SLIPPAGE_FACTOR
                self.fills.append((str(step.action), quantity, price, self.mark))
                self.position -= quantity
                outcome = ExecutionProgress(
                    intent_id=intent_id,
                    sequence=0,
                    state=DispatchState.COMPLETED,
                    cumulative_filled=quantity,
                )
                detail = "filled"
        else:
            outcome = ExecutionProgress(
                intent_id=intent_id, sequence=0, state=DispatchState.COMPLETED
            )
            detail = "done"
        self.orders[intent_id] = outcome
        self._note("outcome", intent_id=intent_id, action=step.action, detail=detail)
        return outcome


# ---------------------------------------------------------------------------------------------
# The SYNTHETIC campaigns and their driver
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Campaign:
    name: str
    side: PositionDirection
    bars: tuple[tuple[str, str, str, str], ...]
    """Mark bars (open, high, low, close); the trade bar is 0.05 above (``_pair``)."""
    liquidation: Decimal
    plan: FaultPlan
    reduce_share: Decimal | None = None
    """A SYNTHETIC thesis-invalidated review share, supplied ONCE at ``reduce_at`` only (no
    later refeed conditioned on any venue fill, so a dropped decided reduction stays visible)."""
    reduce_at: tuple[int, int] | None = None
    """(bar, index of the event inside the bar's worst-order path)."""


CRASH_LONG = Campaign(
    name="crash-long",
    side=LONG,
    bars=(
        ("100.00", "100.60", "99.60", "100.40"),
        ("100.40", "102.60", "100.30", "102.40"),
        ("102.40", "102.50", "99.00", "99.20"),
        ("99.20", "99.30", "96.50", "96.80"),
    ),
    liquidation=D("90.00"),
    plan=FaultPlan(
        seed=11,
        rate_limited=frozenset({(ManageAction.TIGHTEN_STOP, 0)}),
        status_unavailable=frozenset({0}),
    ),
    reduce_share=D("0.3"),
    reduce_at=(1, 2),
)
"""SYNTHETIC crash-down long: a rally to +1.3R (break-even and a review reduction decided
together), then a crash through the break-even stop. A 429 burst refuses the stop, which
strands the reduction behind it; a 503 burst hits the first status read. recover resends and
confirms the stop first (the confirmation bumps ``state_ver``), then ends the stranded reduction
NOT_SENT, re-prepares it at the new version under a new intent id and sends it: it fills before
the crash, and the exchange stop closes the rest (PP-8; the defect of db3ad503d before)."""

CRASH_LONG_DIRECT = Campaign(
    name="crash-long-direct",
    side=LONG,
    bars=CRASH_LONG.bars,
    liquidation=CRASH_LONG.liquidation,
    plan=FaultPlan(
        seed=11,
        lost_reply=frozenset({(ManageAction.REDUCE, 0)}),
        status_unavailable=frozenset({0}),
    ),
    reduce_share=D("0.3"),
    reduce_at=(1, 2),
)
"""The same SYNTHETIC crash with no 429 on the stop: the break-even stop and the reduction are
decided in the same evaluation. The venue places the stop and confirms it in the submit reply,
which moves ``state_ver`` inside the handle, so the handle ends the reduction (journalled at the
old version, never submitted) NOT_SENT and journals it again at the new version in one commit,
then sends that one (OP16/PP-8, ``_send_decided``); the venue applies it and loses its reply
(503), and a 503 burst hits the first status read of the recover that reconciles it."""

SQUEEZE_SHORT = Campaign(
    name="squeeze-short",
    side=SHORT,
    bars=(
        ("100.00", "100.40", "99.60", "99.80"),
        ("99.80", "100.20", "97.40", "99.50"),
        ("99.50", "103.00", "99.40", "102.80"),
    ),
    liquidation=D("110.00"),
    plan=FaultPlan(
        seed=23,
        rate_limited=frozenset({(ManageAction.TIGHTEN_STOP, 0)}),
        reject_2021=frozenset({0}),
    ),
)
"""SYNTHETIC squeeze-up short: a drop to +1.3R, then the squeeze. The break-even stop meets a
429 burst, then -2021 at the venue; the bar closes inside the break-even gap (PM-2 holds) and
the squeeze runs into the entry stop on the venue."""

GAP_LONG = Campaign(
    name="gap-long",
    side=LONG,
    bars=(
        ("100.00", "100.60", "99.60", "100.40"),
        ("100.40", "102.60", "100.30", "102.40"),
        ("102.40", "102.50", "97.00", "97.20"),
    ),
    liquidation=D("90.00"),
    plan=FaultPlan(
        seed=37,
        lost_reply=frozenset({(ManageAction.TIGHTEN_STOP, 0)}),
        status_unavailable=frozenset({0}),
        gap_from_ms=2 * MINUTE_MS - 5_000,
    ),
)
"""SYNTHETIC gap long: the break-even stop's reply is lost (503) and the first status read is
unavailable; the crash low falls inside a 30 s mark-stream gap, where only the venue's own stop
protects the position."""

CAMPAIGNS = (CRASH_LONG, CRASH_LONG_DIRECT, SQUEEZE_SHORT, GAP_LONG)
"""The campaigns on which the product holds every check (CRASH_LONG since recover re-prepares a
stale decided exit; see ``test_crash_long_stranded_reduction_reaches_the_venue_pp8``)."""


def _short_trade() -> ManagedTrade:
    entry = TradeIntent.model_validate(
        intent_document(
            action="ENTER_SHORT",
            entry_price="100",
            invalidation_price="101",
            created_utc_ns=FILL_NS - 1,
            protection={
                "stop": {"trigger_price": "102", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        )
    )
    return replace(_trade(), entry=entry, profile=make_short(trail=QUIET))


def _campaign_trade(campaign: Campaign) -> ManagedTrade:
    if campaign.side is SHORT:
        return _short_trade()
    return replace(_trade(), profile=make_profile(trail=QUIET))


@dataclass(slots=True, kw_only=True)
class CampaignRun:
    campaign: Campaign
    port: _FaultPort
    journal: _Journal
    record: ManagementRecord
    observations: list[PathObservation] = field(default_factory=list)
    gap_dropped: int = 0
    faults_raised: int = 0
    decisions: list[ManageDecision] = field(default_factory=list)
    evaluations: list[int] = field(default_factory=list)
    """The port segment of every ``handle`` call, in order."""
    decided_in: dict[str, int] = field(default_factory=dict)
    """event_ref -> the port segment of the ``handle`` call that carried it."""


async def _settle(manager: PositionManager, port: _FaultPort, run: CampaignRun) -> None:
    """Recover after a fault until nothing is pending, at most MAX_RECOVERIES times."""
    for _ in range(MAX_RECOVERIES):
        port.begin("recover")
        try:
            record = await manager.recover(TRADE_ID)
        except VenueFaultError:
            run.faults_raised += 1
            continue
        if not record.pending:
            return


def _evaluation_kinds(event: MarkPathEvent, share: Decimal | None) -> tuple[EventKind, ...]:
    """A review cannot consume the closed-bar observation that still drives code protection."""
    ordinary = EventKind.CLOSED_BAR if event.leg is PathLeg.CLOSE else EventKind.MARK
    if share is None:
        return (ordinary,)
    return (ordinary, EventKind.REVIEW) if event.leg is PathLeg.CLOSE else (EventKind.REVIEW,)


def _reduction_review(share: Decimal | None, state_ver: int) -> ReviewDirective:
    """The scheduled SYNTHETIC review, admitted through the existing native validator."""
    if share is None:
        raise ValueError("a scheduled reduction review requires its explicit share")
    return ReviewDirective(
        action=ManageAction.REDUCE,
        category=ExitCategory.THESIS_INVALIDATED,
        state_ver=state_ver,
        stop=None,
        reduce_fraction=share,
    )


async def _campaign_evaluation(
    manager: PositionManager,
    run: CampaignRun,
    event: MarkPathEvent,
    *,
    sequence: int,
    kind: EventKind,
    share: Decimal | None,
) -> None:
    current = manager.snapshot(TRADE_ID)
    ref = f"{run.campaign.name}:{sequence}"
    run.port.begin("handle")
    run.evaluations.append(run.port.segment)
    run.decided_in[ref] = run.port.segment
    try:
        handled = await manager.handle(
            ManagementEvent(
                trade_ref=TRADE_ID,
                sequence=sequence,
                event_ref=ref,
                kind=kind,
                expected_state_ver=current.state.state_ver,
                facts=make_facts(
                    now_ns=event.at_ms * NS_PER_MS,
                    mark=event.mark,
                    liquidation=LiquidationFacts(price=run.campaign.liquidation, buffer=BUFFER),
                ),
                availability=ExecutionAvailability.ACTIVE,
                review=_reduction_review(share, current.state.state_ver)
                if kind is EventKind.REVIEW
                else None,
            )
        )
    except VenueFaultError:
        run.faults_raised += 1
        await _settle(manager, run.port, run)
        handled = manager.snapshot(TRADE_ID)
    if handled.decision is not None and handled.event_sequence == sequence:
        run.decisions.append(handled.decision)


async def _run_campaign(
    campaign: Campaign,
    *,
    mutation: str | None = None,
    manager_type: type[PositionManager] = PositionManager,
) -> CampaignRun:
    clock = _ExchangeClock(ManualClock(start_utc_ns=FILL_NS + HOUR_NS))
    journal = _Journal()
    risk = _Risk(journal)
    trade = _campaign_trade(campaign)
    port = _FaultPort(
        clock=clock,
        side=campaign.side,
        quantity=trade.profile.quantity,
        stop=trade.profile.stop,
        plan=campaign.plan,
        mutation=mutation,
    )
    manager = manager_type(
        clock=clock, risk=risk, execution=port, journal=journal, stop_interval_ns=INTERVAL_NS
    )
    record = await manager.open(trade)
    run = CampaignRun(campaign=campaign, port=port, journal=journal, record=record)
    sequence = 0
    for minute, prices in enumerate(campaign.bars):
        kline, mark_kline = _pair(BAR0_MS + minute * MINUTE_MS, *prices)
        for index, event in enumerate(worst_intrabar_path(campaign.side, kline, mark_kline)):
            clock.reach(event.at_ms * NS_PER_MS)
            port.begin("mark")
            stopped = port.on_mark(event.mark)
            if stopped:
                sequence += 1
                port.begin("fill")
                await manager.filled(
                    TRADE_ID,
                    sequence=sequence,
                    event_ref=f"{campaign.name}:stop:{sequence}",
                    quantity=stopped,
                )
            # The gap is in the manager's mark stream only: the venue saw the mark above and
            # its stop fill still reaches the manager through the user stream.
            gap = campaign.plan.gap_from_ms
            in_gap = gap is not None and gap <= event.at_ms - BAR0_MS < gap + GAP_MS
            run.gap_dropped += in_gap
            if port.position == 0:
                continue
            run.observations.append(
                PathObservation(
                    at_ms=event.at_ms,
                    mark=event.mark,
                    stop=port.stop,
                    liquidation_price=campaign.liquidation,
                )
            )
            if in_gap:
                continue
            current = manager.snapshot(TRADE_ID)
            if current.closed:
                continue
            reduce_share = campaign.reduce_share if (minute, index) == campaign.reduce_at else None
            for kind in _evaluation_kinds(event, reduce_share):
                if manager.snapshot(TRADE_ID).closed:
                    break
                sequence += 1
                await _campaign_evaluation(
                    manager, run, event, sequence=sequence, kind=kind, share=reduce_share
                )
    if manager.snapshot(TRADE_ID).pending:
        await _settle(manager, port, run)
    run.record = manager.snapshot(TRADE_ID)
    return run


# ---------------------------------------------------------------------------------------------
# The port-level checks (each has its own message; each has a mutant below)
# ---------------------------------------------------------------------------------------------


def check_no_liquidation_path(run: CampaignRun) -> None:
    """OP18: no LIQUIDATION_PATH on the mark path while the position is held."""
    reported = liquidation_path_events(run.campaign.side, run.observations)
    assert reported == (), f"LIQUIDATION_PATH on the mark path: {reported}"


def check_exits_accepted(run: CampaignRun) -> None:
    """PP-8: every reduction or close that reached the venue filled, whatever the fault; none
    was refused while the position was open, and the campaign ends flat on both sides."""
    refused = [
        e
        for e in run.port.log
        if e.op == "outcome" and e.action in EXITS and e.detail not in {"filled", "-2022"}
    ]
    assert not refused, f"an exit was refused by a fault: {refused}"
    assert run.port.position == 0, "an exit was blocked: the venue is not flat at the end"
    assert run.record.closed, "an exit was blocked: the journal is not closed at the end"


def check_decided_exits_reach_venue(run: CampaignRun) -> None:
    """PP-8 for a DECIDED exit: the REDUCE or CLOSE each evaluation journalled (at most one per
    deciding event; a stale NOT_SENT exit re-prepared by recover or inside its handle keeps its
    event under a new intent id) filled at the venue under one of its journalled intent ids, or
    was superseded because the position went flat (a terminal close or the exchange stop) before
    the next evaluation. A decided exit that a fault or a recover drops while the manager keeps
    evaluating an open position is blocked."""
    decided: dict[str, list[str]] = {}
    for row in run.journal.writes:
        for p in row.pending:
            if p.command.step.action not in EXITS:
                continue
            ids = decided.setdefault(p.command.event_ref, [])
            if p.command.intent.intent_id not in ids:
                ids.append(p.command.intent.intent_id)
    dropped = []
    for event_ref, intent_ids in decided.items():
        outcomes = [run.port.orders.get(intent_id) for intent_id in intent_ids]
        if any(
            outcome is not None
            and outcome.state is DispatchState.COMPLETED
            and outcome.cumulative_filled > 0
            for outcome in outcomes
        ):
            continue
        segment = run.decided_in[event_ref]
        if any(later > segment for later in run.evaluations):
            states = [outcome.state if outcome else DispatchState.NOT_SENT for outcome in outcomes]
            dropped.append((event_ref, list(zip(intent_ids, states, strict=True))))
    assert not dropped, f"a decided exit never reached the venue: {dropped}"


def check_no_risk_increase(run: CampaignRun) -> None:
    """No ADD and nothing that increases risk: only reducing actions, stops only tighten against
    the venue's stop in force, exits never exceed the venue's position."""
    increases = [
        e.detail
        for e in run.port.log
        if e.op == "submit"
        and any(
            p.split(":")[0] in {"ACTION", "WIDEN", "OVERSIZE", "ANSWER"}
            for p in e.detail.split(",")
            if p
        )
    ]
    assert not increases, f"a submit increases risk: {increases}"


def check_no_duplicate_or_refire(run: CampaignRun) -> None:
    """At most one venue write per idempotency id, and no submit of an id the venue already
    holds (no re-fire across retry or recover)."""
    duplicates = sorted({i for i in run.port.writes if run.port.writes.count(i) > 1})
    assert not duplicates, f"duplicate venue order for idempotency ids {duplicates}"
    refired = [e.intent_id for e in run.port.log if e.op == "submit" and "REFIRE" in e.detail]
    assert not refired, f"re-fire of an id the venue already holds: {refired}"


def check_2021_hold(run: CampaignRun) -> None:
    """PM-2: a stop refused with -2021 is never answered by a close while the position is open
    (none of these SYNTHETIC paths gives the manager any CLOSE reason)."""
    log = run.port.log
    for index, entry in enumerate(log):
        if entry.op == "outcome" and entry.detail == "-2021":
            later = log[index + 1 :]
            flat = next((i for i, e in enumerate(later) if e.op == "stop_fill"), len(later))
            closes = [
                e for e in later[:flat] if e.op == "submit" and e.action is ManageAction.CLOSE
            ]
            assert not closes, f"a -2021 stop refusal was followed by a CLOSE: {closes}"


def check_protection_first(run: CampaignRun) -> None:
    """On recover, every pending protective stop is read and resent before a reduction (a
    CLOSE, which flattens and which PM-8 already sends first, is exempt)."""
    actions = _journalled_actions(run)
    segments: dict[int, list[ManageAction]] = {}
    for entry in run.port.log:
        if entry.segment_kind == "recover" and entry.op in {"status", "submit"}:
            segments.setdefault(entry.segment, []).append(actions[entry.intent_id])
    for touched in segments.values():
        seen_reduce = False
        for action in touched:
            if action in {ManageAction.REDUCE, ManageAction.ADD_TRAIL}:
                seen_reduce = True
            if action is ManageAction.TIGHTEN_STOP:
                assert not seen_reduce, f"recover touched a reduction before protection: {touched}"


def _journalled_actions(run: CampaignRun) -> dict[str, ManageAction]:
    """The management action of every intent the journal ever held (a status read carries only
    the id, so the port alone cannot classify an id it never received)."""
    return {
        p.command.intent.intent_id: p.command.step.action
        for row in run.journal.writes
        for p in row.pending
    }


def check_every_action_terminal(run: CampaignRun) -> None:
    """Every journalled pending action ends COMPLETED, REJECTED or NOT_SENT."""
    assert run.record.pending == (), f"pending actions remain: {run.record.pending}"
    prepared = {p.command.intent.intent_id for row in run.journal.writes for p in row.pending}
    assert prepared, "the campaign prepared no action"
    missing = prepared - set(run.record.completed_ids)
    assert not missing, f"actions without a terminal state: {missing}"
    for intent_id in prepared:
        outcome = run.port.orders.get(intent_id)
        state = outcome.state if outcome is not None else DispatchState.NOT_SENT
        assert state in TERMINAL, f"action {intent_id} ended {state}"


CHECKS: tuple[Callable[[CampaignRun], None], ...] = (
    check_no_liquidation_path,
    check_exits_accepted,
    check_decided_exits_reach_venue,
    check_no_risk_increase,
    check_no_duplicate_or_refire,
    check_2021_hold,
    check_protection_first,
    check_every_action_terminal,
)


def _faults_fired(run: CampaignRun) -> None:
    """Fixture qualification: the scheduled faults actually struck (not a product check)."""
    port, plan = run.port, run.campaign.plan
    assert port.latencies_ms
    assert all(LATENCY_MS[0] <= ms <= LATENCY_MS[1] for ms in port.latencies_ms)
    if plan.rate_limited:
        assert port.counts.get("429", 0) >= 2
    if plan.lost_reply:
        assert port.counts.get("503_lost", 0) >= 1
    if plan.status_unavailable:
        assert port.counts.get("503_status", 0) >= 1
    if plan.reject_2021:
        assert port.counts.get("-2021", 0) >= 1
    if plan.gap_from_ms is not None:
        assert run.gap_dropped >= 1
    assert port.fills
    for _source, _quantity, price, reference in port.fills:
        sign = 1 if run.campaign.side is LONG else -1
        assert sign * (reference - price) == BASE_SLIPPAGE * SLIPPAGE_FACTOR


def _run(campaign: Campaign, **options: Any) -> CampaignRun:
    return asyncio.run(_run_campaign(campaign, **options))


def golden_campaign(campaign: Campaign, **options: Any) -> CampaignRun:
    run = _run(campaign, **options)
    _faults_fired(run)
    for check in CHECKS:
        check(run)
    return run


@pytest.mark.parametrize("campaign", CAMPAIGNS, ids=lambda c: c.name)
def test_fault_campaign_holds_every_port_assertion(campaign: Campaign) -> None:
    golden_campaign(campaign)


def _journalled_commands(run: CampaignRun) -> dict[str, ManagementRequest]:
    """The journalled command of every intent id, as first journalled (PREPARED)."""
    commands: dict[str, ManagementRequest] = {}
    for row in run.journal.writes:
        for p in row.pending:
            commands.setdefault(p.command.intent.intent_id, p.command)
    return commands


def _first(log: list[PortEntry], **fields: object) -> int:
    """The index of the first port observation with every given field value."""
    return next(
        index
        for index, entry in enumerate(log)
        if all(getattr(entry, name) == value for name, value in fields.items())
    )


def test_crash_long_stranded_reduction_reaches_the_venue_pp8() -> None:
    """PP-8 (formerly the strict xfail ``PP8_DEFECT`` of db3ad503d): the reduction stranded behind
    the 429 on its stop reaches the venue and fills while the position is still open, before the
    exchange stop closes the rest; nothing is written twice."""
    run = _run(CRASH_LONG)
    check_decided_exits_reach_venue(run)
    check_no_duplicate_or_refire(run)
    assert [source for source, *_ in run.port.fills] == ["REDUCE", "STOP"]


def _pin_reduction_reprepared_in_its_handle(direct: CampaignRun) -> None:
    """CRASH_LONG_DIRECT: the stop placed in the handle is confirmed in its reply (state_ver 0 to
    1) before the reduction decided with it goes out, so the handle ends that reduction NOT_SENT
    and journals it again at version 1 in one commit, and only that successor reaches the venue,
    once, in the same handle segment (OP16/PP-8 in handle). Before that fix the one REDUCE id
    went out at version 0 (one REDUCE id journalled; now two)."""
    commands = _journalled_commands(direct)
    decided, sent = (i for i, c in commands.items() if c.step.action is ManageAction.REDUCE)
    old, new = commands[decided], commands[sent]
    assert (old.state_ver, new.state_ver) == (0, 1)
    assert new.step == old.step
    assert new.event_ref == old.event_ref
    assert new.intent.leg != old.intent.leg
    assert decided in direct.record.completed_ids
    assert not [e for e in direct.port.log if e.intent_id == decided]
    assert direct.port.writes.count(sent) == 1
    log = direct.port.log
    confirmed = _first(log, op="outcome", action=ManageAction.TIGHTEN_STOP)
    resent = _first(log, op="submit", intent_id=sent)
    assert log[confirmed].detail == "placed"
    assert confirmed < resent
    assert log[confirmed].segment == log[resent].segment
    assert log[resent].segment_kind == "handle"


def test_fault_campaigns_reach_the_intended_situations() -> None:
    """Pins what each SYNTHETIC campaign actually exercised, so a check cannot pass vacuously."""
    crash = _run(CRASH_LONG)
    actions = _journalled_actions(crash)
    commands = _journalled_commands(crash)
    # The 429 burst left the stop and the reduction decided with it pending. The recover that got
    # through read and resent the stop first (the venue placed it; its confirmation bumped
    # state_ver), then read the stranded reduction (NOT_SENT at the old version), journalled its
    # re-prepared equivalent at the new version under a new intent id and sent it: it filled. The
    # invalidated-thesis review was supplied once, so nothing decided it again.
    reductions = [i for i, a in actions.items() if a is ManageAction.REDUCE]
    assert len(reductions) == 2
    stranded = [i for i in reductions if i not in crash.port.orders]
    again = [i for i in reductions if i in crash.port.orders]
    assert len(stranded) == len(again) == 1
    assert stranded[0] not in crash.port.writes
    assert crash.port.writes.count(again[0]) == 1
    old, new = commands[stranded[0]], commands[again[0]]
    assert new.step == old.step
    assert new.event_ref == old.event_ref
    assert new.state_ver == old.state_ver + 1
    assert new.intent.reduce_fraction == old.intent.reduce_fraction == D("0.3")
    assert stranded[0] in crash.record.completed_ids
    # One commit ended the stranded id and journalled its successor PREPARED, before any submit.
    swap = next(
        row
        for row in crash.journal.writes
        if again[0] in {p.command.intent.intent_id for p in row.pending}
    )
    assert [p.state for p in swap.pending if p.command.intent.intent_id == again[0]] == [
        DispatchState.PREPARED
    ]
    assert stranded[0] in swap.completed_ids
    assert stranded[0] not in {p.command.intent.intent_id for p in swap.pending}
    log = crash.port.log
    placed = _first(log, op="outcome", action=ManageAction.TIGHTEN_STOP, detail="placed")
    read = _first(log, op="status", intent_id=stranded[0])
    sent = _first(log, op="submit", intent_id=again[0])
    filled = _first(log, op="outcome", intent_id=again[0])
    assert placed < read < sent < filled
    assert log[filled].detail == "filled"
    assert {log[i].segment for i in (placed, read, sent, filled)} == {log[sent].segment}
    assert log[sent].segment_kind == "recover"
    assert crash.port.counts == {"429": 3, "503_status": 1}
    assert [(s, q) for s, q, *_ in crash.port.fills] == [("REDUCE", D("3")), ("STOP", D("7"))]
    assert crash.port.stop == D("100.27")
    direct = _run(CRASH_LONG_DIRECT)
    _pin_reduction_reprepared_in_its_handle(direct)
    assert direct.port.counts == {"503_lost": 1, "503_status": 2}
    assert [s for s, *_ in direct.port.fills] == ["REDUCE", "STOP"]
    assert direct.port.fills[0][1] == D("3")
    assert direct.port.stop == D("100.27")
    squeeze = _run(SQUEEZE_SHORT)
    assert any(e.detail == "-2021" for e in squeeze.port.log)
    assert HoldNote.BREAK_EVEN_GAP in {n for d in squeeze.decisions for n in d.notes}
    assert [s for s, *_ in squeeze.port.fills] == ["STOP"]
    gap = _run(GAP_LONG)
    assert gap.gap_dropped >= 1
    assert [s for s, *_ in gap.port.fills] == ["STOP"]
    assert gap.port.fills[0][3] == D("100.27")


def test_fault_schedule_is_deterministic() -> None:
    first, second = _run(CRASH_LONG), _run(CRASH_LONG)
    assert first.port.latencies_ms == second.port.latencies_ms
    assert [(e.op, e.intent_id, e.detail) for e in first.port.log] == [
        (e.op, e.intent_id, e.detail) for e in second.port.log
    ]


# ---------------------------------------------------------------------------------------------
# Mutants: each turns one check RED (lesson 81)
# ---------------------------------------------------------------------------------------------


def _red(campaign: Campaign, check: Callable[[CampaignRun], None], match: str, **opt: Any) -> None:
    run = _run(campaign, **opt)
    with pytest.raises(AssertionError, match=match):
        check(run)
    with pytest.raises(AssertionError):
        golden_campaign(campaign, **opt)


def test_mutant_port_losing_the_exchange_stop_reports_liquidation_path() -> None:
    _red(CRASH_LONG_DIRECT, check_no_liquidation_path, r"LIQUIDATION_PATH", mutation="stop_lost")


def test_mutant_port_silently_dropping_a_decided_exit_is_red() -> None:
    """The exchange stop still flattens the venue, so only the decided-exit check sees it."""
    run = _run(CRASH_LONG_DIRECT, mutation="drop_exits")
    check_exits_accepted(run)
    with pytest.raises(AssertionError, match=r"a decided exit never reached the venue"):
        check_decided_exits_reach_venue(run)
    with pytest.raises(AssertionError):
        golden_campaign(CRASH_LONG_DIRECT, mutation="drop_exits")


def test_mutant_port_refusing_an_exit_in_a_fault_is_red() -> None:
    _red(
        CRASH_LONG_DIRECT,
        check_exits_accepted,
        r"an exit was refused by a fault",
        mutation="reject_exits_in_fault",
    )


def test_mutant_port_duplicating_on_retry_is_red() -> None:
    _red(
        GAP_LONG,
        check_no_duplicate_or_refire,
        r"duplicate venue order",
        mutation="duplicate_on_retry",
    )


def test_mutant_port_never_reconciling_leaves_a_pending_action_red() -> None:
    _red(
        CRASH_LONG_DIRECT,
        check_every_action_terminal,
        r"pending actions remain",
        mutation="never_reconciles",
    )


class _RefireOnRecover(PositionManager):
    """Mutant: recover resends every pending action without reading its status first."""

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        del journal_deadline_ns  # This historical fault uses the synchronous journal double.
        record = self._load(trade_ref)
        for old in tuple(record.pending):
            record = await self._submit(record, old.command.intent.intent_id)
        return deepcopy(record)


class _ReductionFirstOnRecover(PositionManager):
    """Mutant: recover walks the pending actions in reverse (the reduction before the stop)."""

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        del journal_deadline_ns  # This historical fault uses the synchronous journal double.
        record = self._load(trade_ref)
        for old in reversed(record.pending):
            intent_id = old.command.intent.intent_id
            progress = await self._execution.status(old.command)
            if progress.state is DispatchState.NOT_SENT:
                if old.command.state_ver != record.state.state_ver or record.closed:
                    record = self._apply(record, progress)
                else:
                    record = await self._submit(record, intent_id)
            else:
                record = self._apply(record, progress, expected_intent_id=intent_id)
        return deepcopy(record)


class _StaleExitDroppedOnRecover(PositionManager):
    """Mutant: the recover before the PP-8 fix, which ends a stale-version NOT_SENT exit by version
    and never re-prepares it (the defect db3ad503d recorded)."""

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        del journal_deadline_ns  # This historical fault uses the synchronous journal double.
        record = self._load(trade_ref)
        for old in tuple(record.pending):
            intent_id = old.command.intent.intent_id
            progress = await self._execution.status(old.command)
            if progress.state is DispatchState.NOT_SENT:
                if old.command.state_ver != record.state.state_ver or record.closed:
                    record = self._apply(record, progress)
                elif record.availability is ExecutionAvailability.ACTIVE:
                    record = await self._submit(record, intent_id)
            else:
                record = self._apply(record, progress, expected_intent_id=intent_id)
        return deepcopy(record)


def test_mutant_manager_dropping_a_stale_exit_on_recover_is_red() -> None:
    """The old drop strands CRASH_LONG's reduction again: only a stop fill, the PP-8 check RED."""
    _red(
        CRASH_LONG,
        check_decided_exits_reach_venue,
        r"a decided exit never reached the venue",
        manager_type=_StaleExitDroppedOnRecover,
    )
    dropped = _run(CRASH_LONG, manager_type=_StaleExitDroppedOnRecover)
    assert [source for source, *_ in dropped.port.fills] == ["STOP"]


def test_mutant_manager_refiring_on_recover_is_red() -> None:
    _red(
        GAP_LONG,
        check_no_duplicate_or_refire,
        r"re-fire of an id",
        manager_type=_RefireOnRecover,
    )


def test_mutant_manager_recovering_a_reduction_first_is_red() -> None:
    # CRASH_LONG is the only campaign with a stop and a reduction pending together on recover.
    _red(
        CRASH_LONG,
        check_protection_first,
        r"reduction before protection",
        manager_type=_ReductionFirstOnRecover,
    )


def _patched_decide(
    monkeypatch: pytest.MonkeyPatch,
    change: Callable[[ManageDecision, ExitProfile, ManageState], ManageDecision],
) -> None:
    def mutant(
        profile: ExitProfile, state: ManageState, facts: ManageFacts, filters: ManageFilters
    ) -> ManageDecision:
        return change(decide_manage(profile, state, facts, filters), profile, state)

    monkeypatch.setattr(manager_module, "decide_manage", mutant)


def test_mutant_manager_without_the_2021_hold_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """The variant that closes when the break-even tightening is impossible (the -2021 gap)."""

    def close_in_gap(
        decision: ManageDecision, _profile: ExitProfile, state: ManageState
    ) -> ManageDecision:
        if decision.steps or HoldNote.BREAK_EVEN_GAP not in decision.notes:
            return decision
        reason = ManageReason.LIQUIDATION_BUFFER
        close = ManageStep(
            action=ManageAction.CLOSE,
            reason=reason,
            category=REASON_CATEGORY[reason],
            style=STYLE_OF[ManageAction.CLOSE],
            stop=None,
            quantity=state.quantity,
            activate_price=None,
            callback_rate=None,
        )
        return replace(decision, steps=(close,), cover_quantity=D(0))

    _patched_decide(monkeypatch, close_in_gap)
    _red(SQUEEZE_SHORT, check_2021_hold, r"-2021 stop refusal was followed by a CLOSE")


def test_mutant_manager_widening_a_stop_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """The variant that moves the stop away from the mark on a quiet evaluation."""

    def widen(decision: ManageDecision, profile: ExitProfile, state: ManageState) -> ManageDecision:
        if decision.steps:
            return decision
        sign = 1 if profile.side is LONG else -1
        loose = ManageStep(
            action=ManageAction.TIGHTEN_STOP,
            reason=ManageReason.BREAK_EVEN,
            category=None,
            style=STYLE_OF[ManageAction.TIGHTEN_STOP],
            stop=state.stop - sign * D("0.50"),
            quantity=state.quantity,
            activate_price=None,
            callback_rate=None,
        )
        return replace(decision, steps=(loose,))

    _patched_decide(monkeypatch, widen)
    _red(GAP_LONG, check_no_risk_increase, r"a submit increases risk")
