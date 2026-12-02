"""Public native snapshot/restart and original market lineage, without new authority."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.paper import order, profile, rig
from tests.unit.sim import NOW, frame
from trader.adapters.paper.state import capture_engine
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.market_quality import DataState, GlobalState, VerdictStatus, entry_gate_open
from trader_domain.venue_core import VenueCore
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoStatus,
    AlgoType,
    OrderStatus,
    RespType,
    StpMode,
    WorkingType,
)


def test_public_snapshot_is_detached_complete_and_restores_consumed_budget() -> None:
    p = profile()
    clock = ManualClock(NOW)
    core = VenueCore(
        p, clock, wallet=Decimal(100000), isolated_collateral=Decimal(10000), leverage=10
    )
    core.observe(frame(asks=(("101", "1"),)))
    first = core.accept(order(p))
    assert first.executed_quantity == 1
    original = core.export_state()
    restored = VenueCore.restore_snapshot(
        original,
        clock,
        initial_wallet=Decimal(100000),
        initial_collateral=Decimal(10000),
        initial_leverage=10,
    )
    assert restored.export_state() == original
    assert restored.profile is not core.profile
    assert restored.orders[first.order_id].request is not core.orders[first.order_id].request
    with pytest.raises(ValueError, match="budget"):
        replace(original, budget=())
    clock.advance_ns(1)
    restored.observe_mark(
        frame(sequence=2, now=clock.now_utc_ns(), mark="100.1", asks=(("101", "1"),))
    )
    second = restored.accept(order(p, serial=2))
    assert second.executed_quantity == 0
    assert second.status is OrderStatus.EXPIRED
    assert core.export_state() == original
    clock.advance_ns(1)
    restored.observe(frame(sequence=3, now=clock.now_utc_ns(), asks=(("101", "1"),)))
    assert restored.accept(order(p, serial=3)).executed_quantity == 1


def test_market_refuses_changed_bytes_under_same_book_identity(tmp_path: Path) -> None:
    with rig(tmp_path / "paper") as r:
        clock = r.market.capture_clock()
        core = VenueCore(
            r.settings.profiles[0],
            clock,
            wallet=Decimal(100000),
            isolated_collateral=Decimal(10000),
            leverage=10,
        )

        initial = capture_engine(
            core, book_update_id=None, mark_event_ms=None, captured_utc_ns=clock.now_utc_ns()
        )
        first = r.market.observation(core.profile, initial, clock, max_age_ns=10**12)
        core.observe(first.frame)
        prior = capture_engine(
            core,
            book_update_id=first.book_update_id,
            mark_event_ms=first.mark_event_ms,
            captured_utc_ns=clock.now_utc_ns(),
        )
        r.inputs.asks = ((Decimal(102), Decimal(1)),)
        with pytest.raises(ValueError, match="same book identity changed"):
            r.market.observation(core.profile, prior, clock, max_age_ns=10**12)


def test_snapshot_refuses_future_serial_malformed_native_time_and_detaches_models() -> None:
    p = profile()
    clock = ManualClock(NOW)
    core = VenueCore(
        p, clock, wallet=Decimal(100000), isolated_collateral=Decimal(10000), leverage=10
    )
    core.observe(frame())
    row = core.accept(order(p))
    original = core.export_state()
    future_id = f"SIM-{p.key.text}-2"
    future_fill = replace(row.fills[0], order_id=future_id)
    future_order = replace(row, order_id=future_id, fills=(future_fill,))
    with pytest.raises(ValueError, match="serial"):
        replace(original, orders=(future_order,), fills=(future_fill,))
    bad_fill = replace(row.fills[0], utc_ns=True)
    bad_order = replace(row, fills=(bad_fill,))
    with pytest.raises(ValueError, match="native nonnegative"):
        replace(original, orders=(bad_order,), fills=(bad_fill,))
    detached = core.export_state()
    object.__setattr__(detached.orders[0].request, "quantity", Decimal(999))
    assert core.orders[row.order_id].request.quantity == 1
    assert core.export_state() == original


def test_mark_only_public_observation_runs_actual_liquidation_without_new_book() -> None:
    p = profile()
    clock = ManualClock(NOW)
    core = VenueCore(p, clock, wallet=Decimal(100000), isolated_collateral=Decimal(20), leverage=10)
    first = frame(asks=(("100", "1"),))
    core.observe(first)
    assert core.accept(order(p)).executed_quantity == 1
    clock.advance_ns(1)
    core.observe_mark(replace(first, sequence=2, utc_ns=clock.now_utc_ns(), mark_price=Decimal(70)))
    assert core.quantity == 0
    assert len(core.fills) == 2
    assert core.fills[-1].liquidation
    assert core.fills[-1].liquidation_reason == "SYNTHETIC_COMPUTED_BOUNDARY"
    assert core.export_state().budget[0][2] == 0


def test_native_income_malformed_time_or_type_is_refused_before_restore() -> None:
    p = profile()
    clock = ManualClock(NOW)
    core = VenueCore(
        p, clock, wallet=Decimal(100000), isolated_collateral=Decimal(10000), leverage=10
    )
    core.observe(frame())
    core.accept(order(p))
    core.funding("funding-native-1", Decimal("0.001"), utc_ns=NOW)
    state = core.export_state()
    with pytest.raises(ValueError, match="native nonnegative"):
        replace(state, income=(replace(state.income[0], utc_ns=True),))
    with pytest.raises(ValueError, match="identity/type"):
        replace(state, income=(replace(state.income[0], income_type="UNKNOWN"),))
    assert core.export_state() == state


def test_mark_only_observation_triggers_real_conditional_on_unchanged_book() -> None:
    p = profile()
    clock = ManualClock(NOW)
    core = VenueCore(
        p, clock, wallet=Decimal(100000), isolated_collateral=Decimal(10000), leverage=10
    )
    original = frame(bids=(("90", "100"),), asks=(("100", "1"),))
    core.observe(original)
    assert core.accept(order(p)).executed_quantity == 1
    key = DispatchKey("ti_" + "0" * 25 + "2", DispatchPurpose.PROTECT_STOP, 0, 0)
    stop = AlgoRequest(
        scope=p.capabilities.scope,
        key=p.key,
        dispatch_key=key,
        envelope=None,
        client_id=client_id(key, ClientIdRole.STP, BookLetter.PAPER, p.key.segment, 0),
        side=Side.SELL,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        algo_type=AlgoType.STOP_MARKET,
        quantity=None,
        trigger_price=Decimal(91),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=False,
        close_position=True,
        price_protect=False,
        callback_rate=None,
        activation_price=None,
    )
    conditional = core.conditional(stop)
    assert conditional.status is AlgoStatus.NEW
    clock.advance_ns(1)
    core.observe_mark(
        replace(original, sequence=2, utc_ns=clock.now_utc_ns(), mark_price=Decimal(90))
    )
    assert core.algos[conditional.algo_id].status is AlgoStatus.TRIGGERED
    assert core.algos[conditional.algo_id].child_order_id is not None
    assert core.quantity == 0
    assert len(core.fills) == 2
    assert not core.fills[-1].liquidation


def test_funding_bankruptcy_snapshot_restores_exact_native_close_identity() -> None:
    p = profile()
    clock = ManualClock(NOW)
    core = VenueCore(p, clock, wallet=Decimal(11), isolated_collateral=Decimal(11), leverage=10)
    core.observe(frame())
    assert core.accept(order(p, side=Side.SELL)).executed_quantity == 1
    income = core.funding("paper-snapshot-bankruptcy", Decimal(-2), utc_ns=NOW)
    assert income.amount == -200
    state = core.export_state()
    assert state.wallet < 0
    assert state.quantity == 0
    closing = state.orders[-1]
    expected = f"autoclose-PAPER-funding-bankruptcy-UNCALIBRATED-{p.key.text}-2"
    assert closing.order_id == expected
    assert state.fills[-1].liquidation_reason == "SYNTHETIC_FUNDING_BANKRUPTCY"
    restored = VenueCore.restore_snapshot(
        state,
        clock,
        initial_wallet=Decimal(11),
        initial_collateral=Decimal(11),
        initial_leverage=10,
    )
    assert restored.export_state() == state
    forged = f"LIQ-{p.key.text}-2"
    bad_fill = replace(state.fills[-1], order_id=forged)
    bad_order = replace(closing, order_id=forged, fills=(bad_fill,))
    with pytest.raises(ValueError, match="namespace"):
        replace(state, orders=(*state.orders[:-1], bad_order), fills=(*state.fills[:-1], bad_fill))


@pytest.mark.parametrize(
    ("global_state", "age_ns", "error"),
    [
        pytest.param(GlobalState.DEGRADED, 0, None, id="warn-open"),
        pytest.param(GlobalState.NO_TRADE, 0, "Phase3 market verdict", id="warn-closed"),
        pytest.param(GlobalState.DEGRADED, 4_000_000_001, "publication is stale", id="warn-stale"),
    ],
)
def test_market_warn_requires_open_gate_and_fresh_real_publications(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    global_state: GlobalState,
    age_ns: int,
    error: str | None,
) -> None:
    with rig(tmp_path / "paper") as r:
        p = r.settings.profiles[0]
        # Declared quality DATA uses the original SymbolVerdict and entry-gate rule:
        # an otherwise FRESH symbol receives the global LAGGING floor.
        verdict = replace(
            r.inputs.verdict(p.key.symbol),
            state=DataState.LAGGING,
            own_state=DataState.FRESH,
            gate_open=entry_gate_open(DataState.LAGGING, global_state),
        )
        assert verdict.status is VerdictStatus.WARN
        monkeypatch.setattr(r.inputs, "verdict", lambda _symbol: verdict)
        r.clock.advance_ns(age_ns)
        clock = r.market.capture_clock()
        core = VenueCore(
            p, clock, wallet=Decimal(100000), isolated_collateral=Decimal(10000), leverage=10
        )
        initial = capture_engine(
            core, book_update_id=None, mark_event_ms=None, captured_utc_ns=clock.now_utc_ns()
        )
        if error is not None:
            with pytest.raises(ValueError, match=error):
                r.market.observation(p, initial, clock, max_age_ns=4_000_000_000)
        else:
            observation = r.market.observation(p, initial, clock, max_age_ns=4_000_000_000)
            assert observation.book_update_id == r.inputs.book_id
            assert observation.frame.mark_price == r.inputs.mark
