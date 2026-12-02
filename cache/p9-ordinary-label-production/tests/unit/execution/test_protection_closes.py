"""P5 E12 closes, escalation and serialization over SimExchange and the real ExecEngine.

The venue's request log and the journal are the oracle. Review findings of the E12 audit:
- a close that never executed (refused locally, rejected, accepted but never on the book) is
  followed by the NEXT attempt, bounded, until flat; a categorical refusal is never retried;
- one whole-position close of a trade is in flight at a time, whatever role asks;
- the desk serializes each trade (two concurrent callers never send two closes or two stops);
- an unreadable position past the deadline still gets a reduce-only MARKET close (ledger);
- escalation on -2021/-4142, EXPIRED while open and a TRIGGERING stall;
- the deadline is the first fill plus protect.verify_deadline_ms, checked at every (re)place;
- non-Binance native rows count as cover only when FORM_VALID;
- the system path refuses a non-reducing placement, an origin mismatch, PRIMARY and skew.
Mutants named after each test are the review's: P02 (no in-flight guard), P06 (no deadline
check before a placement), P08 (non-Binance rows count without FORM_VALID), P09 (REFUSE
ignored when an approval is handed in), E01 (non-reducing system placement), E02 (no clock
refusal on the system path).
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, cast

import pytest

from tests.unit.execution.e12_support import (
    KEYS,
    TRADE_ID,
    E12Rig,
    LaggingAlgoReads,
    SuspendingReads,
    filled_rig,
)
from tests.unit.risk.test_protection_approval import _approval, _fields
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.execution.engine import ExecEngineError
from trader.execution.guard import Guard
from trader.execution.protection import (
    CloseRole,
    LoosenPolicy,
    ProtectionDesk,
    ProtectionStatus,
    close_request,
)
from trader.execution.system import SystemStatus
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import AlgoStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.guard_wire import GateOrigin, GuardCode
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import EventKind, KillSwitchEngaged
from trader_domain.venue_protection import ProtectionForm
from trader_domain.venues import BINANCE_SEGMENTS

D = Decimal
STOP = D("81518.60")
CLOSES = (DispatchPurpose.EMERGENCY, DispatchPurpose.KILL_FLATTEN, DispatchPurpose.LIQ_REDUCE)


def protect(rig: E12Rig) -> ProtectionStatus:
    return asyncio.run(rig.desk.protect(rig.binding, rig.fills))


def tick(rig: E12Rig) -> None:
    asyncio.run(rig.desk.tick())


def close_rows(rig: E12Rig) -> list[tuple[DispatchPurpose, int, int]]:
    return [(r.key.purpose, r.key.attempt, r.key.slice) for r in rig.rows(*CLOSES)]


def gate_refused(code: GuardCode, operation: str) -> Fault:
    return Fault(FaultKind.GATE_REFUSED, operation, 0, code)


# --- finding 1: a close that never executed is retried, bounded ---------------------------------
def test_close_refused_locally_is_followed_by_the_next_attempt_until_flat() -> None:
    """Probe R7: the stop is never placed (GATE_DOWN), the deadline passes and GATE_DOWN hits
    the close twice (the attempt and its one immediate retry): the close is owed, not CLOSING,
    and the next tick sends attempt 2, which flattens the trade."""
    rig = filled_rig()
    rig.faults(
        *((FaultKind.GATE_DOWN, "submit_algo"),) * 20,
        (FaultKind.GATE_DOWN, "submit_order"),
        (FaultKind.GATE_DOWN, "submit_order"),
    )
    protect(rig)
    rig.advance_ms(KEYS.verify_deadline_ms + 1)
    tick(rig)
    cover = rig.desk.cover(TRADE_ID)
    assert cover.status is not ProtectionStatus.CLOSING
    assert cover.close_owed is CloseRole.EMERGENCY
    assert rig.position().signed_quantity != 0
    assert "PROTECTION_CLOSE_RETRY" in cover.incidents
    tick(rig)
    assert rig.position().signed_quantity == 0
    assert cover.status is ProtectionStatus.FLAT
    assert close_rows(rig) == [(DispatchPurpose.EMERGENCY, n, 0) for n in range(3)]
    assert len([c for c in rig.executed("submit_order") if c and c.startswith("emg")]) == 1
    tick(rig)
    assert len(close_rows(rig)) == 3


def test_close_rejected_by_the_exchange_is_retried_once_at_once() -> None:
    """Probe R7b: the facade answers (400, -1001) to the close; the immediate retry flattens."""
    rig = filled_rig(facade=True)
    protect(rig)
    assert rig.facade is not None
    rig.facade.answers["submit_order"] = (400, -1001)
    status = asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY))
    assert status is ProtectionStatus.FLAT
    assert rig.position().signed_quantity == 0
    assert close_rows(rig) == [(DispatchPurpose.EMERGENCY, 0, 0), (DispatchPurpose.EMERGENCY, 1, 0)]


def test_categorical_refusal_of_a_close_is_never_retried() -> None:
    rig = filled_rig()
    protect(rig)
    rig.venue.faults = FaultScript((gate_refused(GuardCode.FORM, "submit_order"),))
    status = asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY))
    cover = rig.desk.cover(TRADE_ID)
    assert status is not ProtectionStatus.CLOSING
    assert cover.close_refused is True
    assert RiskCode.GATE_REFUSED in cover.alarms
    asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.KILL))
    tick(rig)
    assert close_rows(rig) == [(DispatchPurpose.EMERGENCY, 0, 0)]


def test_guard_rate_refusal_of_a_close_is_retried_once() -> None:
    rig = filled_rig()
    protect(rig)
    rig.venue.faults = FaultScript((gate_refused(GuardCode.RATE, "submit_order"),))
    assert asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.BREACH)) is ProtectionStatus.FLAT
    assert close_rows(rig) == [(DispatchPurpose.EMERGENCY, 0, 2), (DispatchPurpose.EMERGENCY, 1, 2)]


def test_accepted_close_never_on_the_book_is_resent_after_the_settle_window() -> None:
    """The close is accepted but never reaches the book (the venue keeps no order): CLOSING;
    once the settle window passes and the query says the order does not exist while the
    position stays open, the next attempt goes out (P02 and finding 1)."""
    rig = filled_rig(facade=True)
    protect(rig)
    assert rig.facade is not None
    rig.facade.noop.add("submit_order")
    assert asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY)) is (
        ProtectionStatus.CLOSING
    )
    tick(rig)
    assert close_rows(rig) == [(DispatchPurpose.EMERGENCY, 0, 0)]
    rig.facade.noop.discard("submit_order")
    rig.advance_ms(KEYS.settle_window_ms)
    tick(rig)
    assert rig.position().signed_quantity == 0
    assert rig.desk.cover(TRADE_ID).status is ProtectionStatus.FLAT
    assert close_rows(rig) == [(DispatchPurpose.EMERGENCY, 0, 0), (DispatchPurpose.EMERGENCY, 1, 0)]


# --- finding 2: one whole-position close in flight per trade -------------------------------------
def test_kill_breach_backstop_and_reduce_never_add_a_close_while_one_is_in_flight() -> None:
    """Probe R1 (P02): the EMERGENCY close is accepted but not filled (CLOSING); KILL, BREACH
    and BACKSTOP only verify it, LIQ_REDUCE is refused and the KillCommand enqueues no KILL."""
    rig = filled_rig(facade=True)
    protect(rig)
    assert rig.facade is not None
    rig.facade.noop.add("submit_order")
    asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY))
    desk = rig.desk
    for role in (CloseRole.KILL, CloseRole.BREACH, CloseRole.BACKSTOP, CloseRole.EMERGENCY):
        assert asyncio.run(desk.emergency(TRADE_ID, role)) is ProtectionStatus.CLOSING
    asyncio.run(desk.emergency(TRADE_ID, CloseRole.LIQ_REDUCE, fraction=D("0.5")))
    assert "PROTECTION_REDUCE_WHILE_CLOSING" in desk.cover(TRADE_ID).incidents
    guard = Guard(clock=rig.clock, desk=desk, writer=rig.engine, keys=rig.keys)
    event = KillSwitchEngaged(
        event_kind=EventKind.KILL_SWITCH_ENGAGED,
        book=RiskBook.SIMULATION,
        trip_id="trip-e12-inflight",
        reason_codes=(RiskCode.KILL_SWITCH_ACTIVE,),
        flatten=True,
        source="GUARD",
    )
    assert guard.kill_command(event, ()) == ()
    asyncio.run(guard.run_due())
    assert close_rows(rig) == [(DispatchPurpose.EMERGENCY, 0, 0)]
    assert rig.position().signed_quantity != 0


# --- finding 3: per-trade serialization -----------------------------------------------------------
def test_two_concurrent_emergency_calls_send_one_close() -> None:
    """Probe R2': reads suspend like real I/O; two gathered calls journal and send one close."""
    rig = filled_rig()
    rig.with_reads(SuspendingReads(rig.venue))
    protect(rig)

    async def both() -> None:
        await asyncio.gather(
            rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY),
            rig.desk.emergency(TRADE_ID, CloseRole.KILL),
        )

    asyncio.run(both())
    assert rig.position().signed_quantity == 0
    assert len(close_rows(rig)) == 1


def test_two_concurrent_protect_calls_place_one_stop() -> None:
    rig = filled_rig()
    rig.with_reads(SuspendingReads(rig.venue))

    async def both() -> None:
        await asyncio.gather(
            rig.desk.protect(rig.binding, rig.fills), rig.desk.protect(rig.binding, rig.fills)
        )

    asyncio.run(both())
    assert len(rig.calls("submit_algo")) == 1
    assert rig.desk.cover(TRADE_ID).status is ProtectionStatus.VERIFIED


# --- finding 7: an unreadable position past the deadline still closes -----------------------------
def test_unreadable_position_past_the_deadline_closes_the_ledger_quantity_reduce_only() -> None:
    """Probe R6: positionRisk answers 503; past the deadline the trade's open quantity is
    closed reduce-only (it cannot open or flip) with UNKNOWN_POSITION_STATE raised."""
    rig = filled_rig()
    rig.faults(*((FaultKind.REFUSE_503, "positions"),) * 3)
    assert protect(rig) is ProtectionStatus.UNKNOWN
    assert rig.calls("submit_algo") == []
    rig.advance_ms(KEYS.verify_deadline_ms + 1)
    tick(rig)
    cover = rig.desk.cover(TRADE_ID)
    (close,) = rig.rows(DispatchPurpose.EMERGENCY)
    assert close.reduce_only is True
    assert close.safety_exit is True
    assert close.quantity == cover.trade.open_quantity
    assert RiskCode.UNKNOWN_POSITION_STATE in cover.alarms
    assert rig.position().signed_quantity == 0
    tick(rig)
    assert cover.status is ProtectionStatus.FLAT
    assert len(rig.rows(DispatchPurpose.EMERGENCY)) == 1


def test_unreadable_position_never_reduces_by_a_fraction() -> None:
    rig = filled_rig()
    protect(rig)
    rig.faults((FaultKind.REFUSE_503, "positions"))
    asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.LIQ_REDUCE, fraction=D("0.5")))
    assert rig.rows(DispatchPurpose.LIQ_REDUCE) == []


# --- escalation (EXECUTION 9.4) -------------------------------------------------------------------
@pytest.mark.parametrize("code", [-2021, -4142])
def test_stop_that_would_trigger_immediately_escalates_to_the_close(code: int) -> None:
    rig = filled_rig(facade=True)
    assert rig.facade is not None
    rig.facade.answers["submit_algo"] = (400, code)
    status = protect(rig)
    assert status is ProtectionStatus.FLAT
    assert rig.position().signed_quantity == 0
    assert [r.key.purpose for r in rig.rows(*CLOSES)] == [DispatchPurpose.EMERGENCY]
    assert RiskCode.MISSING_PROTECTION in rig.desk.cover(TRADE_ID).alarms


def _set_algo(rig: E12Rig, status: AlgoStatus) -> None:
    """The venue moves our working stop to ``status`` (the core leaves non-NEW rows alone);
    the next capture emits its ALGO_UPDATE."""
    core = rig.venue.cores[rig.binding.trade.key]
    (identity,) = [i for i, row in core.algos.items() if row.status is AlgoStatus.NEW]
    rig.advance_ms(1)
    core.algos[identity] = replace(
        core.algos[identity], status=status, updated_ns=rig.clock.now_utc_ns()
    )
    rig.advance_ms(1)


def _stream(rig: E12Rig) -> None:
    async def run() -> None:
        async for event in rig.venue.events():
            if getattr(event, "kind", None) == "ALGO_UPDATE":
                await rig.desk.on_algo_event(TRADE_ID, event)  # type: ignore[arg-type]

    asyncio.run(run())


def test_expired_while_open_inside_the_deadline_is_replaced() -> None:
    rig = filled_rig()
    protect(rig)
    _set_algo(rig, AlgoStatus.EXPIRED)
    _stream(rig)
    cover = rig.desk.cover(TRADE_ID)
    assert RiskCode.MISSING_PROTECTION in cover.alarms
    assert len(rig.executed("submit_algo")) == 2
    assert cover.status is ProtectionStatus.VERIFIED
    assert rig.rows(*CLOSES) == []


def test_expired_while_open_after_the_deadline_is_closed() -> None:
    rig = filled_rig()
    protect(rig)
    rig.advance_ms(KEYS.verify_deadline_ms + 1)
    _set_algo(rig, AlgoStatus.EXPIRED)
    _stream(rig)
    assert rig.position().signed_quantity == 0
    assert [r.key.purpose for r in rig.rows(*CLOSES)] == [DispatchPurpose.EMERGENCY]


def test_triggering_stall_escalates_to_the_close() -> None:
    """TRIGGERING with no progress for protect.trigger_stall_ms: the tick's query sees the
    stall and the machine closes reduce-only (M5-34's stall half)."""
    rig = filled_rig()
    protect(rig)
    _set_algo(rig, AlgoStatus.TRIGGERING)
    _stream(rig)
    assert rig.rows(*CLOSES) == []
    rig.advance_ms(KEYS.trigger_stall_ms + 1)
    tick(rig)
    assert rig.position().signed_quantity == 0
    assert [r.key.purpose for r in rig.rows(*CLOSES)] == [DispatchPurpose.EMERGENCY]


def test_triggering_inside_the_stall_window_is_only_queried() -> None:
    rig = filled_rig()
    protect(rig)
    _set_algo(rig, AlgoStatus.TRIGGERING)
    _stream(rig)
    rig.advance_ms(KEYS.trigger_stall_ms // 2)
    tick(rig)
    assert rig.rows(*CLOSES) == []
    assert rig.position().signed_quantity != 0


# --- the deadline (C-02, P06) ---------------------------------------------------------------------
def test_deadline_reached_at_the_moment_of_placement_closes_instead() -> None:
    """P06: the first fill's deadline is reached exactly when the stop would be placed."""
    rig = filled_rig()
    rig.advance_ms(KEYS.verify_deadline_ms)
    assert protect(rig) is ProtectionStatus.FLAT
    assert rig.calls("submit_algo") == []
    assert [r.key.purpose for r in rig.rows(*CLOSES)] == [DispatchPurpose.EMERGENCY]


def test_deadline_reached_at_the_moment_of_a_replacement_closes_instead() -> None:
    rig = filled_rig()
    rig.faults(*((FaultKind.GATE_DOWN, "submit_algo"),) * 4)
    protect(rig)
    assert rig.executed("submit_algo") == []
    rig.advance_ms(KEYS.verify_deadline_ms)
    tick(rig)
    assert rig.executed("submit_algo") == []
    assert rig.position().signed_quantity == 0
    assert [r.key.purpose for r in rig.rows(*CLOSES)] == [DispatchPurpose.EMERGENCY]


def test_a_later_deadline_in_the_trade_record_is_pulled_back_to_first_fill_plus_keys() -> None:
    rig = filled_rig()
    trade = rig.binding.trade
    assert trade.first_fill_mono_ns is not None
    late = replace(trade, protection_deadline_mono_ns=trade.protection_deadline_mono_ns + 10**10)
    rig.binding = replace(rig.binding, trade=late)
    protect(rig)
    cover = rig.desk.cover(TRADE_ID)
    expected = trade.first_fill_mono_ns + KEYS.verify_deadline_ms * 1_000_000
    assert cover.deadline_mono_ns == expected
    assert cover.trade.protection_deadline_mono_ns == expected
    assert "PROTECTION_DEADLINE_BOUND" in cover.incidents


# --- non-Binance native cover (P08) ---------------------------------------------------------------
class _Forms:
    def __init__(self, form: ProtectionForm | None) -> None:
        self.value = form

    def form(self, row: object) -> object:
        del row
        return None if self.value is None else SimpleNamespace(form=self.value)


@pytest.mark.parametrize(
    ("form", "kept"),
    [(None, False), (ProtectionForm.FORM_VALID, True)]
    + [(form, False) for form in ProtectionForm if form is not ProtectionForm.FORM_VALID],
)
def test_non_binance_native_rows_count_only_when_form_valid(
    form: ProtectionForm | None, kept: bool
) -> None:
    rig = filled_rig()
    desk = ProtectionDesk(
        clock=rig.clock,
        writer=rig.engine,
        reads=rig.venue,
        keys=rig.keys,
        forms=None if form is None else cast("Any", _Forms(form)),
    )
    venue = next(v for v in ContractVenue if v not in BINANCE_SEGMENTS)
    cover = cast(
        "Any", SimpleNamespace(trade=SimpleNamespace(scope=SimpleNamespace(segment=venue)))
    )
    row = cast("Any", object())
    assert desk._native_cover(cover, (row,)) == ((row,) if kept else ())
    binance = cast(
        "Any",
        SimpleNamespace(trade=SimpleNamespace(scope=SimpleNamespace(segment=ContractVenue.USD_M))),
    )
    assert desk._native_cover(binance, (row,)) == (row,)


# --- loosening under REFUSE (P09) -----------------------------------------------------------------
SEALED_TRADE = "trd_E12" + "0" * 22 + "1"
LOOSER = STOP - D(100)


def _sealed_rig(policy: LoosenPolicy) -> tuple[E12Rig, Any]:
    """A protected trade whose id an ApprovedProtectionIntent can name, and the sealed approval
    of the full Risk chain for the looser stop ``LOOSER`` of exactly that trade."""
    rig = filled_rig(keys=replace(KEYS, loosen_policy=policy))
    trade = replace(rig.binding.trade, trade_id=SEALED_TRADE)
    rig.binding = replace(rig.binding, trade=trade)
    asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    stop = trade.stop.model_copy(update={"trigger_price": LOOSER})
    provenance = _fields()["provenance"]
    approval = _approval(
        trade_ref=SEALED_TRADE,
        book=trade.scope.book,
        family=trade.family,
        stop=stop,
        provenance=provenance.model_copy(update={"declared_stop": LOOSER}),
    )
    approval.verify()
    return rig, approval


def test_a_matching_sealed_approval_loosens_the_stop_when_the_risk_chain_decides() -> None:
    """The control of P09: the same approval is valid for this trade and applies."""
    rig, approval = _sealed_rig(LoosenPolicy.RISK_ENGINE_DECIDES)
    outcome = asyncio.run(
        rig.desk.move_stop(
            SEALED_TRADE, LOOSER, mark=D("82760.00"), approval=approval, coexistence=True
        )
    )
    assert outcome.applied is True, outcome
    assert rig.desk.cover(SEALED_TRADE).trade.stop.trigger_price == LOOSER
    assert len(rig.executed("submit_algo")) == 2


def test_refuse_policy_refuses_a_looser_stop_even_with_a_matching_sealed_approval() -> None:
    """P09: under REFUSE a valid, matching approval changes nothing; nothing is sent."""
    rig, approval = _sealed_rig(LoosenPolicy.REFUSE)
    outcome = asyncio.run(
        rig.desk.move_stop(
            SEALED_TRADE, LOOSER, mark=D("82760.00"), approval=approval, coexistence=True
        )
    )
    assert outcome.applied is False
    assert outcome.code is RiskCode.STOP_LOOSENING_REFUSED
    assert len(rig.calls("submit_algo")) == 1
    assert rig.calls("cancel_algo") == []
    assert rig.desk.cover(SEALED_TRADE).trade.stop.trigger_price == STOP


# --- finding 4: moves ----------------------------------------------------------------------------
def test_move_without_coexistence_needs_replace_stop_and_touches_nothing() -> None:
    rig = filled_rig()
    protect(rig)
    outcome = asyncio.run(rig.desk.move_stop(TRADE_ID, STOP + D(5), mark=D("82760.00")))
    assert outcome.applied is False
    assert outcome.reason == "PROTECTION_MOVE_NEEDS_REPLACE_STOP"
    assert len(rig.calls("submit_algo")) == 1
    assert rig.calls("cancel_algo") == []
    assert rig.desk.cover(TRADE_ID).trade.stop.trigger_price == STOP


def test_move_after_the_first_deadline_with_a_lagging_read_never_closes_a_healthy_trade() -> None:
    """Probe R5: a tighter move 6 s after the first fill and one lagging openAlgoOrders read.
    The deadline is re-armed on ADJUST to now + protect.replace.max_gap_ms, the lagging read
    is verified again, the move applies and nothing is closed."""
    rig = filled_rig()
    reads = LaggingAlgoReads(rig.venue)
    rig.with_reads(reads)
    protect(rig)
    rig.advance_ms(6000)
    old = rig.desk.cover(TRADE_ID).algo
    assert old is not None
    trigger = STOP + D(5)
    reads.keep = old.client_id
    reads.lag = 1
    started = rig.clock.monotonic_ns()
    outcome = asyncio.run(
        rig.desk.move_stop(TRADE_ID, trigger, mark=D("82760.00"), coexistence=True)
    )
    assert reads.lag == 0  # the lagging read happened
    cover = rig.desk.cover(TRADE_ID)
    assert outcome.applied is True, outcome
    assert rig.rows(*CLOSES) == []
    assert rig.position().signed_quantity != 0
    assert cover.trade.stop.trigger_price == trigger
    assert cover.trade.protection_deadline_mono_ns >= started + KEYS.replace_max_gap_ms * 10**6
    working = [
        row
        for row in rig.venue.cores[rig.binding.trade.key].algos.values()
        if row.status is AlgoStatus.NEW
    ]
    assert [row.request.trigger_price for row in working] == [trigger]


def test_failed_new_stop_of_a_coexistence_move_keeps_the_old_stop_and_closes_nothing() -> None:
    rig = filled_rig()
    protect(rig)
    rig.faults(*((FaultKind.GATE_DOWN, "submit_algo"),) * 10)
    outcome = asyncio.run(
        rig.desk.move_stop(TRADE_ID, STOP + D(5), mark=D("82760.00"), coexistence=True)
    )
    cover = rig.desk.cover(TRADE_ID)
    assert outcome.applied is False
    assert outcome.reason == "PROTECTION_MOVE_NOT_APPLIED"
    assert outcome.code is None
    assert cover.status is ProtectionStatus.VERIFIED
    assert cover.trade.stop.trigger_price == STOP
    assert cover.retry_pending is False
    assert rig.rows(*CLOSES) == []
    assert rig.position().signed_quantity != 0
    assert rig.calls("cancel_algo") == []
    tick(rig)
    assert rig.rows(*CLOSES) == []


def test_every_cancel_of_a_move_leaves_a_working_cover_at_or_tighter_than_the_stop() -> None:
    """G14 (3): a plain cancel of a cover stop is RISK_INCREASING unless cover remains. Each
    cancel the moves send finds another own working stop at or tighter than the trade's stop
    already on the venue (the guard's protection floor holds at every cancel)."""
    rig = filled_rig(facade=True)
    protect(rig)
    assert rig.facade is not None
    facade = rig.facade
    seen: list[list[Decimal]] = []
    original = facade.cancel_algo

    async def watched(token: object, request: Any, *, deadline_ns: int) -> object:
        core = rig.venue.cores[rig.binding.trade.key]
        seen.append(
            [
                row.request.trigger_price
                for row in core.algos.values()
                if row.status is AlgoStatus.NEW
                and row.request.client_id != request.client_id
                and row.request.trigger_price is not None
            ]
        )
        return await original(token, request, deadline_ns=deadline_ns)

    facade.cancel_algo = watched  # type: ignore[method-assign]
    for step in range(1, 4):
        trigger = STOP + D(step * 10)
        outcome = asyncio.run(
            rig.desk.move_stop(TRADE_ID, trigger, mark=D("82760.00"), coexistence=True)
        )
        assert outcome.applied is True, outcome
        assert seen[-1]
        assert min(seen[-1]) >= trigger
    assert len(seen) == 3


# --- the system path refuses what is not a protective write (E01, E02) ----------------------------
def _close(rig: E12Rig) -> Any:
    return close_request(rig.binding, CloseRole.EMERGENCY, D("0.030"), long=True, attempt=0)


def _submit(rig: E12Rig, request: Any, **changes: object) -> Any:
    arguments: dict[str, Any] = {
        "family": rig.binding.trade.family,
        "envelope": request.envelope,
        "origin": GateOrigin.SYSTEM,
        "trade_id": TRADE_ID,
        "safety_exit": True,
        "deadline_ns": rig.clock.monotonic_ns() + 10**9,
    }
    arguments.update(changes)
    return asyncio.run(rig.engine.submit_system(request, **arguments))


def test_system_path_refuses_a_non_reducing_placement() -> None:
    """E01."""
    rig = filled_rig()
    request = _close(rig).model_copy(update={"reduce_only": False})
    with pytest.raises(ExecEngineError, match="EXEC_SYSTEM_RISK_INCREASE_REFUSED"):
        _submit(rig, request)
    assert rig.rows(*CLOSES) == []


def test_system_path_refuses_an_origin_mismatch_and_a_primary_purpose() -> None:
    rig = filled_rig()
    request = _close(rig)
    with pytest.raises(ExecEngineError, match="EXEC_SYSTEM_RISK_INCREASE_REFUSED"):
        _submit(rig, request, origin=GateOrigin.AI)
    primary = request.model_copy(
        update={"dispatch_key": DispatchKey(rig.binding.intent_id, DispatchPurpose.PRIMARY, 0, 0)}
    )
    with pytest.raises(ExecEngineError, match="EXEC_SYSTEM_PRIMARY_REFUSED"):
        _submit(rig, primary)
    assert rig.rows(*CLOSES) == []
    assert [c for c in rig.calls("submit_order") if c and c.startswith("emg")] == []


def test_system_path_refuses_clock_uncertainty_beyond_the_bound() -> None:
    """E02: the K3 clock refusal holds on the system path too: no row, nothing sent."""
    rig = filled_rig()
    rig.sim.uncertainty.value = 10**12
    report = _submit(rig, _close(rig))
    assert report.status is SystemStatus.REFUSED
    assert report.code is RiskCode.CLOCK_SKEW
    assert rig.rows(*CLOSES) == []
    rig.sim.uncertainty.value = None
    assert _submit(rig, _close(rig)).status is SystemStatus.REFUSED


# --- the deadline campaign (C-02) -----------------------------------------------------------------
@pytest.mark.parametrize("failures", [0, 1, 2, 3, 5, 9, 20])
def test_deadline_campaign_stop_inside_the_deadline_or_one_close_at_it(failures: int) -> None:
    """The stop's placement fails ``failures`` times, ticking every 500 ms through and past
    the deadline: either one stop is placed inside the deadline and nothing is closed, or no
    stop is ever placed and exactly one reduce-only close flattens the trade at the deadline."""
    rig = filled_rig()
    rig.faults(*((FaultKind.GATE_DOWN, "submit_algo"),) * failures)
    protect(rig)
    deadline = rig.desk.cover(TRADE_ID).deadline_mono_ns
    for _ in range(14):
        rig.advance_ms(500)
        tick(rig)
    placed = rig.executed("submit_algo")
    closes = rig.rows(DispatchPurpose.EMERGENCY)
    cover = rig.desk.cover(TRADE_ID)
    assert len(placed) <= 1
    assert cover.trade.protection_deadline_mono_ns == deadline
    if placed:
        assert closes == []
        assert cover.status is ProtectionStatus.VERIFIED
        assert rig.position().signed_quantity != 0
    else:
        assert len(closes) == 1
        assert closes[0].reduce_only is True
        assert cover.status is ProtectionStatus.FLAT
        assert rig.position().signed_quantity == 0
