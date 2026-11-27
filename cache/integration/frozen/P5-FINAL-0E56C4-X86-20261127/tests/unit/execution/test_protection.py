"""P5 E12 protection over SimExchange and the real ExecEngine system path (RC-FT06..FT10).

The venue is the E10 SimExchange with its FakeBinance faults; its request log is the oracle:
one stop per placement decision, never a second blind stop, never a duplicate close. Every
write is ExecEngine.submit_system (one stored row, one TX2 claim, one native write).

E12 mutation catalogue (ADOPTED payloads; the P5 plan names M5-28..M5-40 and M5-64..M5-67
without payloads): each test below names the mutants it kills.
- M5-28 the stop is placed before the first fill or not at all;
- M5-29 the stop uses CONTRACT_PRICE or priceProtect true;
- M5-30 a second blind stop after an indeterminate or repeated protect;
- M5-31 a failed store read is MISSING (a duplicate stop) instead of UNKNOWN (RC-FT10);
- M5-32 no reduce-only close at the deadline when the stop is never verified (RC-FT07);
- M5-33 a vanished stop is not re-placed inside the deadline (RC-FT08);
- M5-34 an algo REJECTED at trigger or a TRIGGERING stall is not closed (RC-FT09);
- M5-35 a grown position keeps the short quantity cover (RC-FT06);
- M5-36 the backstop closes without the hold, or despite ALGO_UPDATE progress;
- M5-37 a looser stop is applied under REFUSE;
- M5-38 a move leaves no stop (a plain cancel of the only cover, or the old stop canceled
  before the new one verifies);
- M5-39 the emergency close is not reduce-only or not a safety exit;
- M5-40 a close or cancel touches a foreign order;
- M5-64 take-profit not reduce-only (or not GTC LIMIT under REDUCE_ONLY_LIMIT);
- M5-65 trailing callbackRate outside 0.1..10 is sent;
- M5-66 a whole-position refusal (-4137/-4138) is not followed by the quantity cover;
- M5-67 the deadline moves with an acknowledgement or fallback.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from typing import Any, cast

import pytest

from tests.unit.execution.e11_support import sim_entry
from tests.unit.execution.e12_support import KEYS, TRADE_ID, E12Rig, filled_rig
from tests.unit.execution.test_protection_closes import LOOSER, SEALED_TRADE
from tests.unit.risk.test_protection_approval import _approval, _fields
from trader.adapters.sim.scripts import FaultKind
from trader.execution import protection as protection_module
from trader.execution.protection import (
    CALLBACK_RATE_MAX,
    PINNED_PRICE_PROTECT,
    PINNED_WORKING_TYPE,
    CloseRole,
    Cover,
    LoosenPolicy,
    ProtectionDesk,
    ProtectionError,
    ProtectionStatus,
    TakeProfitKind,
    stop_breached,
    take_profit_request,
    trailing_request,
)
from trader.execution.system import SystemStatus
from trader.sys.service import paper_protection_records as records_module
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import AlgoStatus
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_machine import (
    AlgoState,
    TradeAction,
    TradeCommandEvidence,
    TradeEffectKind,
    TradeEvidence,
    TradeRecord,
    TradeState,
    trade_step,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import WorkingType
from trader_domain.venue_models import AlgoRequest, CapabilityStatus, OrderRequest

D = Decimal
STOP = D("81518.60")


def protect(rig: E12Rig) -> ProtectionStatus:
    return asyncio.run(rig.desk.protect(rig.binding, rig.fills))


def params(rig: E12Rig, purpose: DispatchPurpose) -> list[dict[str, object]]:
    """The stored canonical gate params of every row of this purpose (the journal's truth)."""
    rows = []
    for key, record in rig.sink.journal.records.items():
        if key.purpose is purpose:
            body = loads_strict(record.canonical_request)
            assert type(body) is dict
            rows.append(body["params"])
    return rows


def test_first_fill_places_one_pinned_whole_position_stop_and_verifies() -> None:
    """M5-28, M5-29: STOP_MARKET, MARK_PRICE, priceProtect false, closePosition (C-22)."""
    rig = filled_rig()
    assert rig.calls("submit_algo") == []
    status = protect(rig)
    assert status is ProtectionStatus.VERIFIED
    assert len(rig.executed("submit_algo")) == 1
    cover = rig.desk.cover(TRADE_ID)
    assert cover.trade.state is TradeState.OPEN_PROTECTED
    assert cover.trade.protection_verified_mono_ns is not None
    assert cover.algo is not None
    assert cover.algo.state is AlgoState.ACKED
    (stop,) = params(rig, DispatchPurpose.PROTECT_STOP)
    assert stop["type"] == "STOP_MARKET"
    assert stop["workingType"] == "MARK_PRICE"
    assert stop["priceProtect"] == "FALSE"
    assert stop["closePosition"] == "true"
    assert "quantity" not in stop
    assert stop["side"] == "SELL"
    assert D(str(stop["triggerPrice"])) == STOP
    assert PINNED_WORKING_TYPE is WorkingType.MARK_PRICE
    assert PINNED_PRICE_PROTECT is False


def test_repeat_protect_verifies_and_never_sends_a_second_blind_stop() -> None:
    """M5-30."""
    rig = filled_rig()
    protect(rig)
    assert protect(rig) is ProtectionStatus.VERIFIED
    assert protect(rig) is ProtectionStatus.VERIFIED
    assert len(rig.calls("submit_algo")) == 1


def test_rc_ft10_algo_store_failure_is_unknown_and_places_no_duplicate_stop() -> None:
    """M5-31: openAlgoOrders fails, positionRisk succeeds: UNKNOWN, not MISSING."""
    rig = filled_rig()
    protect(rig)
    rig.faults((FaultKind.REFUSE_503, "working_algos"))
    status = asyncio.run(rig.desk.verify(TRADE_ID))
    assert status is ProtectionStatus.UNKNOWN
    assert len(rig.calls("submit_algo")) == 1
    assert rig.calls("submit_order") == rig.calls("submit_order")[:1]  # the entry only
    assert asyncio.run(rig.desk.verify(TRADE_ID)) is ProtectionStatus.VERIFIED


def test_rc_ft07_stop_never_placed_closes_reduce_only_at_the_deadline() -> None:
    """M5-32, M5-39, M5-67: the gate stays down for the stop; re-placed inside the deadline,
    then the reduce-only MARKET close (a safety exit) at the original deadline; flat."""
    rig = filled_rig()
    rig.faults(*((FaultKind.GATE_DOWN, "submit_algo"),) * 20)
    status = protect(rig)
    assert status is ProtectionStatus.MISSING
    deadline = rig.desk.cover(TRADE_ID).trade.protection_deadline_mono_ns
    assert rig.executed("submit_algo") == []
    sent_before = len(rig.calls("submit_algo"))
    assert 1 <= sent_before <= 2
    rig.advance_ms(1000)
    asyncio.run(rig.desk.tick())
    assert rig.desk.cover(TRADE_ID).trade.protection_deadline_mono_ns == deadline
    assert rig.executed("submit_order")[1:] == []
    rig.advance_ms(KEYS.verify_deadline_ms)
    asyncio.run(rig.desk.tick())
    closes = [
        record
        for key, record in rig.sink.journal.records.items()
        if key.purpose is DispatchPurpose.EMERGENCY
    ]
    assert len(closes) == 1
    assert closes[0].reduce_only is True
    assert closes[0].safety_exit is True
    assert closes[0].client_id is not None
    assert closes[0].client_id.startswith("emg")
    assert rig.position().signed_quantity == 0
    assert rig.desk.cover(TRADE_ID).status is ProtectionStatus.FLAT
    asyncio.run(rig.desk.tick())
    assert len([c for c in rig.calls("submit_order") if c and c.startswith("emg")]) == 1


def test_rc_ft08_vanished_stop_is_replaced_inside_the_deadline() -> None:
    """M5-33: the exchange silently removes the algo stop; the poll finds it, it is re-placed."""
    rig = filled_rig()
    protect(rig)
    core = rig.venue.cores[rig.binding.trade.key]
    (algo_id,) = [identity for identity, row in core.algos.items() if row.status is AlgoStatus.NEW]
    core.cancel_conditional(algo_id)
    status = asyncio.run(rig.desk.verify(TRADE_ID))
    assert status is ProtectionStatus.VERIFIED
    assert len(rig.executed("submit_algo")) == 2
    assert RiskCode.MISSING_PROTECTION in rig.desk.cover(TRADE_ID).alarms
    assert rig.position().signed_quantity != 0


def test_vanished_stop_after_the_deadline_closes_instead() -> None:
    """The trade machine's rule: unprotected after the original deadline is closed at once."""
    rig = filled_rig()
    protect(rig)
    rig.advance_ms(KEYS.verify_deadline_ms + 1)
    core = rig.venue.cores[rig.binding.trade.key]
    (algo_id,) = [identity for identity, row in core.algos.items() if row.status is AlgoStatus.NEW]
    core.cancel_conditional(algo_id)
    status = asyncio.run(rig.desk.verify(TRADE_ID))
    assert status is ProtectionStatus.FLAT
    assert len(rig.executed("submit_algo")) == 1
    assert rig.position().signed_quantity == 0


def test_rc_ft09_algo_rejected_at_trigger_is_closed_reduce_only() -> None:
    """M5-34: FakeBinance ALGO_REJECT: accepted, then REJECTED when the mark crosses it."""
    rig = filled_rig()
    rig.faults((FaultKind.ALGO_REJECT, "submit_algo"))
    assert protect(rig) is ProtectionStatus.VERIFIED
    rig.advance_ms(10)
    rig.mark("81500.00")
    core = rig.venue.cores[rig.binding.trade.key]
    assert [row.status for row in core.algos.values()] == [AlgoStatus.REJECTED]
    assert rig.position().signed_quantity != 0

    async def stream() -> None:
        async for event in rig.venue.events():
            if getattr(event, "kind", None) == "ALGO_UPDATE":
                await rig.desk.on_algo_event(TRADE_ID, event)  # type: ignore[arg-type]

    asyncio.run(stream())
    if rig.desk.cover(TRADE_ID).status is not ProtectionStatus.FLAT:
        asyncio.run(rig.desk.verify(TRADE_ID))
    assert rig.position().signed_quantity == 0
    assert rig.desk.cover(TRADE_ID).status is ProtectionStatus.FLAT
    emergency = [c for c in rig.executed("submit_order") if c and c.startswith("emg")]
    assert len(emergency) == 1


def test_rc_ft06_grown_position_resizes_the_quantity_cover_inside_the_deadline() -> None:
    """M5-35, M5-66: QUANTITY cover (the whole-position form refused, C-22); the position
    grows after the stop is placed (a second fill of the trade); the join sees the short cover
    and resizes it inside the deadline; the old stop is canceled by its own id afterwards."""
    rig = filled_rig()
    caps = rig.binding.capabilities.model_copy(
        update={"close_position_stop": CapabilityStatus.REFUSED}
    )
    rig.binding = replace(rig.binding, capabilities=caps)
    assert protect(rig) is ProtectionStatus.VERIFIED
    (first,) = params(rig, DispatchPurpose.PROTECT_STOP)
    assert (first["reduceOnly"], D(str(first["quantity"]))) == ("true", D("0.030"))
    assert "closePosition" not in first
    second, _, _ = sim_entry(1)
    report = rig.sim.submit(rig.engine, second)
    assert report.client_id is not None
    late = asyncio.run(
        rig.venue.fills_since(
            rig.binding.trade.key, 0, until_ms=None, deadline_ns=rig.clock.monotonic_ns() + 1
        )
    )
    assert late.snapshot is not None
    grown = tuple(fill for fill in late.snapshot if fill.client_id == report.client_id)
    assert grown
    cover = rig.desk.cover(TRADE_ID)
    # The second fill belongs to this trade (an add leg's id joins it, as ADJUST does).
    cover.trade = replace(
        cover.trade, entry_client_ids=(*cover.trade.entry_client_ids, report.client_id)
    )
    status = asyncio.run(rig.desk.on_fills(TRADE_ID, grown))
    assert status is ProtectionStatus.VERIFIED
    stops = params(rig, DispatchPurpose.PROTECT_STOP)
    assert len(stops) == 2
    assert D(str(stops[-1]["quantity"])) == D("0.060")
    assert stops[-1]["reduceOnly"] == "true"
    assert len(rig.executed("cancel_algo")) == 1
    working = [
        row
        for row in rig.venue.cores[rig.binding.trade.key].algos.values()
        if row.status is AlgoStatus.NEW
    ]
    assert [row.request.quantity for row in working] == [D("0.060")]


def test_backstop_needs_the_hold_and_no_algo_progress() -> None:
    """M5-36."""
    rig = filled_rig()
    protect(rig)
    desk = rig.desk
    below = STOP - D(1)
    assert asyncio.run(desk.observe_mark(TRADE_ID, below)) is ProtectionStatus.VERIFIED
    rig.advance_ms(KEYS.breach_hold_s * 1000 - 1)
    assert asyncio.run(desk.observe_mark(TRADE_ID, below)) is ProtectionStatus.VERIFIED
    assert [c for c in rig.calls("submit_order") if c and c.startswith("bkp")] == []
    # The mark recovers: the hold restarts.
    assert asyncio.run(desk.observe_mark(TRADE_ID, STOP + D(10))) is ProtectionStatus.VERIFIED
    asyncio.run(desk.observe_mark(TRADE_ID, below))
    rig.advance_ms(KEYS.breach_hold_s * 1000)
    status = asyncio.run(desk.observe_mark(TRADE_ID, below))
    assert status is ProtectionStatus.FLAT
    backstops = [c for c in rig.executed("submit_order") if c and c.startswith("bkp")]
    assert len(backstops) == 1
    assert rig.position().signed_quantity == 0


def test_backstop_waits_while_the_stop_reports_progress() -> None:
    rig = filled_rig()
    protect(rig)
    desk = rig.desk
    below = STOP - D(1)
    asyncio.run(desk.observe_mark(TRADE_ID, below))
    rig.advance_ms(1000)
    desk.cover(TRADE_ID).last_algo_progress_mono_ns = rig.clock.monotonic_ns()
    rig.advance_ms(KEYS.breach_hold_s * 1000)
    assert asyncio.run(desk.observe_mark(TRADE_ID, below)) is ProtectionStatus.VERIFIED
    assert [c for c in rig.calls("submit_order") if c and c.startswith("bkp")] == []


def test_stop_breach_side() -> None:
    assert stop_breached(long=True, trigger=D(100), mark=D(100))
    assert not stop_breached(long=True, trigger=D(100), mark=D("100.01"))
    assert stop_breached(long=False, trigger=D(100), mark=D(100))
    assert not stop_breached(long=False, trigger=D(100), mark=D("99.99"))


def test_looser_stop_is_refused_under_refuse_and_nothing_is_sent() -> None:
    """M5-37 (EX-50)."""
    rig = filled_rig()
    protect(rig)
    outcome = asyncio.run(rig.desk.move_stop(TRADE_ID, STOP - D(100), mark=D("82760.00")))
    assert outcome.applied is False
    assert outcome.code is RiskCode.STOP_LOOSENING_REFUSED
    assert len(rig.calls("submit_algo")) == 1
    assert rig.calls("cancel_algo") == []


def test_looser_stop_without_approval_is_refused_even_when_risk_decides() -> None:
    keys = replace(KEYS, loosen_policy=LoosenPolicy.RISK_ENGINE_DECIDES)
    rig = filled_rig(keys=keys)
    protect(rig)
    outcome = asyncio.run(rig.desk.move_stop(TRADE_ID, STOP - D(100), mark=D("82760.00")))
    assert outcome.code is RiskCode.STOP_LOOSENING_REFUSED


def test_crossed_stop_move_is_refused() -> None:
    rig = filled_rig()
    protect(rig)
    outcome = asyncio.run(rig.desk.move_stop(TRADE_ID, D("82770.00"), mark=D("82760.00")))
    assert outcome.code is RiskCode.STOP_ALREADY_CROSSED
    assert len(rig.calls("submit_algo")) == 1


def test_replace_campaign_tighter_stops_are_placed_verified_then_the_old_canceled() -> None:
    """M5-38 (si-design E12): every move places the new stop, verifies it, then cancels the old
    by id; the cover never has a gap and one stop works after each move. Without coexistence a
    move needs gate.replace_stop and changes nothing (test_protection_closes)."""
    rig = filled_rig()
    protect(rig)
    old = rig.desk.cover(TRADE_ID).algo
    assert old is not None
    for step in range(1, 4):
        trigger = STOP + D(step * 10)
        outcome = asyncio.run(
            rig.desk.move_stop(TRADE_ID, trigger, mark=D("82760.00"), coexistence=True)
        )
        assert outcome.applied is True, outcome
        assert rig.desk.cover(TRADE_ID).trade.stop.trigger_price == trigger
    working = [
        row
        for row in rig.venue.cores[rig.binding.trade.key].algos.values()
        if row.status is AlgoStatus.NEW
    ]
    assert len(working) == 1
    assert working[0].request.trigger_price == STOP + D(30)
    assert len(rig.executed("submit_algo")) == 4
    assert len(rig.executed("cancel_algo")) == 3


def test_tighter_stop_with_coexistence_has_no_gap_and_cancels_the_old_after_verify() -> None:
    rig = filled_rig()
    protect(rig)
    outcome = asyncio.run(
        rig.desk.move_stop(TRADE_ID, STOP + D(5), mark=D("82760.00"), coexistence=True)
    )
    assert outcome.applied is True
    log = [call.operation for call in rig.venue.log if call.executed]
    assert log[-2:] == ["submit_algo", "cancel_algo"]


def test_take_profit_is_reduce_only_gtc_limit_or_reduce_only_algo() -> None:
    """M5-64."""
    rig = filled_rig()
    protect(rig)
    report = asyncio.run(
        rig.desk.add_take_profit(TRADE_ID, price=D("84000.00"), quantity=D("0.030"))
    )
    assert report.status is SystemStatus.RECORDED
    (tp,) = params(rig, DispatchPurpose.PROTECT_TP)
    assert (tp["type"], tp["timeInForce"], tp["reduceOnly"]) == ("LIMIT", "GTC", "true")
    algo = take_profit_request(
        rig.binding,
        TakeProfitKind.TAKE_PROFIT_MARKET,
        price=D("84000.00"),
        quantity=D("0.030"),
        long=True,
        attempt=1,
    )
    assert isinstance(algo, AlgoRequest)
    assert algo.reduce_only is True
    assert algo.working_type is WorkingType.MARK_PRICE
    limit = take_profit_request(
        rig.binding,
        TakeProfitKind.REDUCE_ONLY_LIMIT,
        price=D("84000.00"),
        quantity=D("0.030"),
        long=True,
        attempt=1,
    )
    assert isinstance(limit, OrderRequest)
    assert limit.reduce_only is True


@pytest.mark.parametrize("rate", [D("0.09"), D("10.01"), D(0)])
def test_trailing_callback_rate_outside_the_documented_range_is_refused(rate: Decimal) -> None:
    """M5-65."""
    rig = filled_rig()
    with pytest.raises(ProtectionError):
        trailing_request(
            rig.binding,
            activation_price=D("84000.00"),
            callback_rate=rate,
            quantity=D("0.030"),
            long=True,
            attempt=0,
        )


def test_trailing_is_additive_and_explicit() -> None:
    rig = filled_rig()
    protect(rig)
    report = asyncio.run(
        rig.desk.add_trailing(
            TRADE_ID,
            activation_price=D("84000.00"),
            callback_rate=CALLBACK_RATE_MAX,
            quantity=D("0.030"),
        )
    )
    assert report.status is SystemStatus.RECORDED
    (trail,) = params(rig, DispatchPurpose.PROTECT_TRAIL)
    assert trail["type"] == "TRAILING_STOP_MARKET"
    assert D(str(trail["callbackRate"])) == CALLBACK_RATE_MAX
    assert D(str(trail["activatePrice"])) == D("84000.00")
    assert trail["reduceOnly"] == "true"
    assert len(params(rig, DispatchPurpose.PROTECT_STOP)) == 1


def test_flat_cancels_only_our_own_leftovers_by_client_id() -> None:
    """M5-40: the emergency close goes flat; our stop and take-profit are canceled by id."""
    rig = filled_rig()
    protect(rig)
    asyncio.run(rig.desk.add_take_profit(TRADE_ID, price=D("84000.00"), quantity=D("0.030")))
    status = asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY))
    assert status is ProtectionStatus.FLAT
    canceled = rig.executed("cancel_algo") + rig.executed("cancel_order")
    mine = {rig.desk.cover(TRADE_ID).algo.client_id}  # type: ignore[union-attr]
    mine.update(client for _, client in rig.desk.cover(TRADE_ID).extras)
    assert set(canceled) <= mine
    assert len(canceled) >= 1


def test_liq_reduce_reduces_by_the_fraction_rounded_down() -> None:
    rig = filled_rig()
    protect(rig)
    before = rig.position().signed_quantity
    asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.LIQ_REDUCE, fraction=D("0.5")))
    after = rig.position().signed_quantity
    assert after == before - D("0.015")
    (record,) = [
        record
        for key, record in rig.sink.journal.records.items()
        if key.purpose is DispatchPurpose.LIQ_REDUCE
    ]
    assert record.reduce_only is True
    assert record.client_id is not None
    assert record.client_id.startswith("lqr")


def test_protection_keys_refuse_out_of_range_values() -> None:
    for name, value in (
        ("verify_deadline_ms", 0),
        ("liq_reduce_fraction", D("1.5")),
        ("liq_reduce_fraction", D(0)),
        ("backstop_enabled", 1),
        ("loosen_policy", "REFUSE"),
    ):
        with pytest.raises(ProtectionError):
            replace(KEYS, **cast("dict[str, Any]", {name: value}))


def test_desk_refuses_a_foreign_key_table() -> None:
    rig = filled_rig()
    with pytest.raises(ProtectionError):
        ProtectionDesk(clock=rig.clock, writer=rig.engine, reads=rig.venue, keys=object())  # type: ignore[arg-type]


def test_checkpoint_data_port_observes_actual_cover_before_any_system_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DATA ordering only; this recorder proves no native Store/adoption authority."""
    rig = filled_rig()
    seen: list[tuple[str, int, bool]] = []
    states: list[tuple[ProtectionStatus, int]] = []
    canonical_images: list[bool] = []
    own_json_parses = 0
    cover_adapter = records_module._COVER
    original_json = cover_adapter.validate_json

    def counted_json(data: str | bytes | bytearray, **kwargs: Any) -> Cover:
        nonlocal own_json_parses
        own_json_parses += 1
        return original_json(data, **kwargs)

    monkeypatch.setattr(cover_adapter, "validate_json", counted_json)

    class Recorder:
        async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
            assert desk is rig.desk
            cover = desk.cover(trade_id)
            seen.append((trade_id, len(rig.executed("submit_algo")), cover.algo is not None))
            states.append((cover.status, cover.depth))
            raw = records_module.cover_bytes(cover)
            canonical_images.append(
                raw == canonical_bytes(loads_strict(cover_adapter.dump_json(cover)))
            )

    rig.desk._bind_native_checkpoint(Recorder())
    assert protect(rig) is ProtectionStatus.VERIFIED
    assert seen[0] == (TRADE_ID, 0, False)
    assert (TRADE_ID, 0, True) in seen
    assert seen[-1][1] == 1
    assert len(rig.executed("submit_algo")) == 1
    assert states == [
        (ProtectionStatus.PENDING, 0),
        (ProtectionStatus.PENDING, 1),
        (ProtectionStatus.VERIFIED, 1),
        (ProtectionStatus.VERIFIED, 0),
    ]
    assert len(canonical_images) == len(states), canonical_images
    assert all(canonical_images), canonical_images
    assert own_json_parses == 0


def test_failed_checkpoint_keeps_original_error_and_refuses_before_system_write() -> None:
    """No failure/late retry may turn the DATA port into restored custody."""
    rig = filled_rig()
    failure = RuntimeError("DECLARED_DATA_CHECKPOINT_FAILURE")
    calls = 0

    class FailingRecorder:
        async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
            nonlocal calls
            assert desk is rig.desk
            assert trade_id == TRADE_ID
            calls += 1
            if desk.cover(trade_id).algo is not None:
                raise failure

    rig.desk._bind_native_checkpoint(FailingRecorder())
    with pytest.raises(RuntimeError) as caught:
        protect(rig)
    assert caught.value is failure
    assert calls == 2
    assert rig.executed("submit_algo") == []
    assert rig.desk.cover(TRADE_ID).status is ProtectionStatus.PENDING
    with pytest.raises(ProtectionError, match="PROTECTION_CHECKPOINT_BINDING_REFUSED"):
        rig.desk._bind_native_checkpoint(FailingRecorder())
    assert rig.executed("submit_algo") == []


@pytest.mark.parametrize("widening", [False, True])
def test_adjustment_data_port_retains_the_actual_command_before_cover_or_venue_change(
    widening: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Original E12 path and DATA recorder; native receipt/replay custody is separate."""
    rig = filled_rig(keys=replace(KEYS, loosen_policy=LoosenPolicy.RISK_ENGINE_DECIDES))
    rig.binding = replace(rig.binding, trade=replace(rig.binding.trade, trade_id=SEALED_TRADE))
    original = trade_step
    actual: list[tuple[TradeRecord, TradeCommandEvidence, TradeRecord]] = []
    retained: list[tuple[TradeRecord, TradeCommandEvidence, TradeRecord, int]] = []

    def observed_step(
        record: TradeRecord, evidence: TradeEvidence
    ) -> tuple[TradeRecord, tuple[TradeEffectKind, ...]]:
        result = original(record, evidence)
        if isinstance(evidence, TradeCommandEvidence) and evidence.action is TradeAction.ADJUST:
            actual.append((record, evidence, result[0]))
        return result

    class Recorder:
        async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
            assert desk is rig.desk
            assert trade_id == SEALED_TRADE

        async def checkpoint_adjustment(
            self,
            desk: ProtectionDesk,
            before: TradeRecord,
            evidence: TradeCommandEvidence,
            moved: TradeRecord,
            *,
            deadline_ns: int,
        ) -> None:
            assert desk is rig.desk
            assert before is desk.cover(SEALED_TRADE).trade
            assert actual[-1][0] is before
            assert actual[-1][1] is evidence
            assert actual[-1][2] is moved
            assert len(rig.executed("submit_algo")) == 1
            assert rig.executed("cancel_algo") == []
            assert desk.cover(SEALED_TRADE).binding is rig.binding
            assert deadline_ns == (
                rig.clock.monotonic_ns() + rig.keys.replace_max_gap_ms * 1_000_000
            )
            retained.append((before, evidence, moved, deadline_ns))

    rig.desk._bind_native_checkpoint(Recorder())
    assert protect(rig) is ProtectionStatus.VERIFIED
    trigger = LOOSER if widening else STOP + D(5)
    approval = None
    if widening:
        approval = _approval(
            trade_ref=SEALED_TRADE,
            book=rig.binding.trade.scope.book,
            family=rig.binding.trade.family,
            stop=rig.binding.trade.stop.model_copy(update={"trigger_price": trigger}),
            provenance=_fields()["provenance"].model_copy(update={"declared_stop": trigger}),
        )
    monkeypatch.setattr(protection_module, "trade_step", observed_step)
    outcome = asyncio.run(
        rig.desk.move_stop(
            SEALED_TRADE, trigger, mark=D("82760.00"), approval=approval, coexistence=True
        )
    )
    assert outcome.applied
    assert len(retained) == 1
    _before, command, moved, deadline = retained[0]
    assert command.protection_approval is approval
    cover = rig.desk.cover(SEALED_TRADE)
    assert cover.trade.stop == moved.stop
    assert cover.deadline_mono_ns == deadline
    assert cover.trade.stop.trigger_price == trigger
    assert len(rig.executed("submit_algo")) == 2
    assert len(rig.executed("cancel_algo")) == 1


@pytest.mark.parametrize("fault_kind", ["missing", "error", "cancel"])
def test_adjustment_checkpoint_unknown_never_changes_cover_or_sends_and_keeps_debt(
    fault_kind: str,
) -> None:
    rig = filled_rig()
    failure: BaseException = (
        RuntimeError("DECLARED_DATA_ADJUSTMENT_FAILURE")
        if fault_kind == "error"
        else asyncio.CancelledError("DECLARED_DATA_ADJUSTMENT_CANCELLATION")
    )
    calls: list[TradeCommandEvidence] = []

    class CheckpointOnly:
        async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
            assert desk is rig.desk
            assert trade_id == TRADE_ID

    class Failing(CheckpointOnly):
        async def checkpoint_adjustment(
            self,
            desk: ProtectionDesk,
            before: TradeRecord,
            evidence: TradeCommandEvidence,
            moved: TradeRecord,
            *,
            deadline_ns: int,
        ) -> None:
            assert desk is rig.desk
            assert before is desk.cover(TRADE_ID).trade
            assert moved.stop != before.stop
            assert deadline_ns > rig.clock.monotonic_ns()
            calls.append(evidence)
            raise failure

    rig.desk._bind_native_checkpoint(CheckpointOnly() if fault_kind == "missing" else Failing())
    assert protect(rig) is ProtectionStatus.VERIFIED
    cover = rig.desk.cover(TRADE_ID)
    before = cover.trade, cover.binding, cover.deadline_mono_ns, cover.algo
    expected = ProtectionError if fault_kind == "missing" else type(failure)
    with pytest.raises(expected) as caught:
        asyncio.run(rig.desk.move_stop(TRADE_ID, STOP + D(5), mark=D("82760.00"), coexistence=True))
    if fault_kind == "missing":
        assert str(caught.value) == "PROTECTION_ADJUSTMENT_CHECKPOINT_REQUIRED"
    else:
        assert caught.value is failure
    assert (cover.trade, cover.binding, cover.deadline_mono_ns, cover.algo) == before
    assert len(rig.executed("submit_algo")) == 1
    assert rig.executed("cancel_algo") == []
    assert len(calls) == (0 if fault_kind == "missing" else 1)
    with pytest.raises(ProtectionError, match="PROTECTION_CHECKPOINT_UNCONFIRMED"):
        asyncio.run(rig.desk.move_stop(TRADE_ID, STOP + D(5), mark=D("82760.00"), coexistence=True))
    assert len(calls) == (0 if fault_kind == "missing" else 1)
    assert (cover.trade, cover.binding, cover.deadline_mono_ns, cover.algo) == before


def test_adjustment_checkpoint_wait_does_not_renew_the_original_replacement_window() -> None:
    """Manual time is deliberate window DATA, not a real-clock latency claim."""
    rig = filled_rig()
    retained: list[int] = []

    class Delayed:
        async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
            assert desk is rig.desk
            assert trade_id == TRADE_ID

        async def checkpoint_adjustment(
            self,
            desk: ProtectionDesk,
            before: TradeRecord,
            evidence: TradeCommandEvidence,
            moved: TradeRecord,
            *,
            deadline_ns: int,
        ) -> None:
            assert desk is rig.desk
            assert before is desk.cover(TRADE_ID).trade
            assert moved.stop != before.stop
            assert evidence.action is TradeAction.ADJUST
            retained.append(deadline_ns)
            rig.advance_ms(rig.keys.replace_max_gap_ms + 1)

    rig.desk._bind_native_checkpoint(Delayed())
    assert protect(rig) is ProtectionStatus.VERIFIED
    started = rig.clock.monotonic_ns()
    asyncio.run(rig.desk.move_stop(TRADE_ID, STOP + D(5), mark=D("82760.00"), coexistence=True))
    assert retained == [started + rig.keys.replace_max_gap_ms * 1_000_000]
    assert rig.desk.cover(TRADE_ID).deadline_mono_ns == retained[0]
    assert rig.clock.monotonic_ns() > retained[0]


class _CheckpointDataCrash(BaseException):
    """Declared MODEL crash; never a native Store/Source custody witness."""


def _checkpoint_data_failure(fault_kind: str) -> BaseException:
    failures: dict[str, BaseException] = {
        "error": RuntimeError("MODEL_CHECKPOINT_ERROR"),
        "cancel": asyncio.CancelledError("MODEL_CHECKPOINT_CANCEL"),
        "exit": SystemExit("MODEL_CHECKPOINT_EXIT"),
        "interrupt": KeyboardInterrupt("MODEL_CHECKPOINT_INTERRUPT"),
        "crash": _CheckpointDataCrash("MODEL_CHECKPOINT_CRASH"),
        "group": BaseExceptionGroup(
            "MODEL_CHECKPOINT_GROUP",
            [
                _CheckpointDataCrash("MODEL_GROUP_CRASH"),
                asyncio.CancelledError("MODEL_GROUP_CANCEL"),
            ],
        ),
    }
    return failures[fault_kind]


@pytest.mark.parametrize("fault_kind", ["error", "cancel", "exit", "interrupt", "crash", "group"])
def test_first_checkpoint_model_failure_preserves_identity_and_sticky_debt(fault_kind: str) -> None:
    """The original public protection path; these DATA faults grant no native custody."""
    rig = filled_rig()
    before_orders = tuple(rig.executed("submit_order"))
    failure = _checkpoint_data_failure(fault_kind)
    tasks: list[asyncio.Task[Any] | None] = []

    class Recorder:
        async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
            assert desk is rig.desk
            assert trade_id == TRADE_ID
            tasks.append(asyncio.current_task())
            raise failure

    rig.desk._bind_native_checkpoint(Recorder())

    async def run() -> None:
        caller = asyncio.current_task()
        assert caller is not None
        # Fatal subclasses are consumed inside this coroutine, before asyncio sees them.
        with pytest.raises(type(failure)) as caught:
            await rig.desk.protect(rig.binding, rig.fills)
        assert caught.value is failure
        assert tasks == [caller]
        assert rig.desk._checkpoint_failed
        assert rig.executed("submit_algo") == []
        assert tuple(rig.executed("submit_order")) == before_orders
        assert rig.executed("cancel_algo") == []
        cover = rig.desk.cover(TRADE_ID)
        assert cover.status is ProtectionStatus.PENDING
        assert cover.algo is None
        with pytest.raises(ProtectionError, match="PROTECTION_CHECKPOINT_UNCONFIRMED"):
            await rig.desk._checkpoint(cover)
        assert tasks == [caller]
        assert rig.executed("submit_algo") == []
        assert tuple(rig.executed("submit_order")) == before_orders
        assert rig.executed("cancel_algo") == []

    asyncio.run(run())


@pytest.mark.parametrize("fault_kind", ["error", "cancel", "exit", "interrupt", "crash", "group"])
def test_adjustment_checkpoint_model_failure_preserves_cover_and_sticky_debt(
    fault_kind: str,
) -> None:
    """Original successful protection then ADJUST; MODEL port failures precede venue changes."""
    rig = filled_rig()
    before_orders = tuple(rig.executed("submit_order"))
    failure = _checkpoint_data_failure(fault_kind)
    calls: list[tuple[asyncio.Task[Any] | None, TradeCommandEvidence]] = []

    class Recorder:
        async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
            assert desk is rig.desk
            assert trade_id == TRADE_ID

        async def checkpoint_adjustment(
            self,
            desk: ProtectionDesk,
            before: TradeRecord,
            evidence: TradeCommandEvidence,
            moved: TradeRecord,
            *,
            deadline_ns: int,
        ) -> None:
            assert desk is rig.desk
            assert before is desk.cover(TRADE_ID).trade
            assert moved.stop != before.stop
            assert deadline_ns == rig.clock.monotonic_ns() + rig.keys.replace_max_gap_ms * 1_000_000
            calls.append((asyncio.current_task(), evidence))
            raise failure

    rig.desk._bind_native_checkpoint(Recorder())

    async def run() -> None:
        caller = asyncio.current_task()
        assert caller is not None
        assert await rig.desk.protect(rig.binding, rig.fills) is ProtectionStatus.VERIFIED
        cover = rig.desk.cover(TRADE_ID)
        before = cover.trade, cover.binding, cover.deadline_mono_ns, cover.algo
        with pytest.raises(type(failure)) as caught:
            await rig.desk.move_stop(TRADE_ID, STOP + D(5), mark=D("82760.00"), coexistence=True)
        assert caught.value is failure
        assert len(calls) == 1
        assert calls[0][0] is caller
        assert calls[0][1].action is TradeAction.ADJUST
        assert rig.desk._checkpoint_failed
        assert (cover.trade, cover.binding, cover.deadline_mono_ns, cover.algo) == before
        assert len(rig.executed("submit_algo")) == 1
        assert rig.executed("cancel_algo") == []
        assert tuple(rig.executed("submit_order")) == before_orders
        with pytest.raises(ProtectionError, match="PROTECTION_CHECKPOINT_UNCONFIRMED"):
            await rig.desk.move_stop(TRADE_ID, STOP + D(5), mark=D("82760.00"), coexistence=True)
        assert len(calls) == 1
        assert (cover.trade, cover.binding, cover.deadline_mono_ns, cover.algo) == before
        assert len(rig.executed("submit_algo")) == 1
        assert rig.executed("cancel_algo") == []
        assert tuple(rig.executed("submit_order")) == before_orders

    asyncio.run(run())


def test_successful_inflight_checkpoint_cannot_clear_another_model_failure() -> None:
    """Concurrent original checkpoint calls retain shared debt; this is DATA flow only."""
    rig = filled_rig()
    before_orders = tuple(rig.executed("submit_order"))
    failure = RuntimeError("MODEL_CONCURRENT_CHECKPOINT_FAILURE")
    enabled = False
    entered, release = asyncio.Event(), asyncio.Event()
    tasks: list[asyncio.Task[Any] | None] = []

    class Recorder:
        async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
            assert desk is rig.desk
            assert trade_id == TRADE_ID
            if not enabled:
                return
            tasks.append(asyncio.current_task())
            if len(tasks) == 1:
                entered.set()
                await release.wait()
                return
            assert len(tasks) == 2
            raise failure

    rig.desk._bind_native_checkpoint(Recorder())

    async def run() -> None:
        nonlocal enabled
        caller = asyncio.current_task()
        assert caller is not None
        assert await rig.desk.protect(rig.binding, rig.fills) is ProtectionStatus.VERIFIED
        cover = rig.desk.cover(TRADE_ID)
        before = cover.trade, cover.binding, cover.deadline_mono_ns, cover.algo
        enabled = True
        successful = asyncio.create_task(rig.desk._checkpoint(cover))
        try:
            await asyncio.wait_for(entered.wait(), timeout=1)
            with pytest.raises(RuntimeError) as caught:
                await rig.desk._checkpoint(cover)
            assert caught.value is failure
            assert rig.desk._checkpoint_failed
        finally:
            release.set()
            completed = await asyncio.gather(successful, return_exceptions=True)
        assert len(completed) == 1
        assert completed[0] is None
        assert successful.done()
        assert tasks == [successful, caller]
        assert rig.desk._checkpoint_failed
        with pytest.raises(ProtectionError, match="PROTECTION_CHECKPOINT_UNCONFIRMED"):
            await rig.desk._checkpoint(cover)
        assert tasks == [successful, caller]
        assert (cover.trade, cover.binding, cover.deadline_mono_ns, cover.algo) == before
        assert len(rig.executed("submit_algo")) == 1
        assert rig.executed("cancel_algo") == []
        assert tuple(rig.executed("submit_order")) == before_orders

    asyncio.run(run())
