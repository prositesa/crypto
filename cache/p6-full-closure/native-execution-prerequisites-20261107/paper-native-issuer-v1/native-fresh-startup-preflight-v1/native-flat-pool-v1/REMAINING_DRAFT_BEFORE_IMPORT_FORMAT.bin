"""Ignored causal preparation only: genuine original Core, explicit synthetic DATA.

These controls are NOT RUN and are not healthy Source/funding/GR1 proof. They
belong in the already leased new test_native_allocation module after Root's
frozen b431 turn; no original test or product body changes are proposed.
"""

from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.paper import order
from tests.unit.sim import frame
from tests.unit.sim.test_native_allocation import native_core
from trader.adapters.paper.state import capture_engine, restore_engine
from trader_domain.exchange_models import Side

D = Decimal


def test_native_funding_debit_is_once_and_preserves_executed_principal() -> None:
    engine, clock = native_core()
    engine.select_native_leverage(10)
    engine.observe(frame())
    engine.accept(order(engine.profile))
    assert engine.native_allocation is not None
    assert engine.native_allocation.principal == D("10.1")
    income = engine.funding("NATIVE-FUNDING-ONCE-DATA", D("0.001"), utc_ns=clock.now_utc_ns())
    assert income.amount == D("-0.1")
    assert engine.wallet == D("9999.8495")
    assert engine.collateral == D("10.0")
    assert engine.native_allocation.principal == D("10.1")
    before = engine.export_state()
    with pytest.raises(ValueError, match="twice"):
        engine.funding("NATIVE-FUNDING-ONCE-DATA", D("0.001"), utc_ns=clock.now_utc_ns())
    assert engine.export_state() == before


def test_native_computed_liquidation_releases_principal_and_retains_exact_costs() -> None:
    engine, clock = native_core()
    engine.select_native_leverage(10)
    engine.observe(frame())
    engine.accept(order(engine.profile))
    boundary = engine.liquidation_price()
    assert boundary is not None
    # Independent original table equation: (entry101 - posted10.1)/(1-.01).
    assert abs(Fraction(boundary) - Fraction(1010, 11)) < Fraction(1, 10**390)
    clock.advance_ns(1)
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), mark="90", contract="90"))
    closing = engine.fills[-1]
    assert closing.liquidation
    assert closing.liquidation_reason == "SYNTHETIC_COMPUTED_BOUNDARY"
    assert closing.liquidation_price_source == "COMPUTED_BOUNDARY"
    assert closing.price == boundary
    assert closing.quantity == 1
    assert engine.native_allocation is not None
    assert engine.native_allocation.principal == engine.quantity == 0
    # The scalar price has the existing 400-digit boundary precision.
    assert abs(Fraction(closing.commission) - Fraction(boundary) / 80) < Fraction(1, 10**390)
    assert abs(
        Fraction(engine.wallet)
        - (
            Fraction(10000)
            + Fraction(closing.realized_pnl)
            - Fraction(closing.commission)
            - Fraction(505, 10000)
        )
    ) < Fraction(1, 10**390)
    assert engine.collateral <= 0  # No credited margin or silently erased debt.
    engine.export_state()  # Actual native allocation/flat snapshot invariant.


@pytest.mark.parametrize("gap_replay", [False, True])
def test_native_funding_bankruptcy_preserves_debt_and_real_gap_flag(gap_replay: bool) -> None:
    engine, clock = native_core()
    engine.select_native_leverage(10)
    engine.observe(frame())
    engine.accept(order(engine.profile, side=Side.SELL))
    income = engine.funding(
        "NATIVE-BANKRUPTCY-DATA",
        D(-2),
        utc_ns=clock.now_utc_ns(),
        gap_replay=gap_replay,
    )
    assert income.amount == -200
    closing = engine.fills[-1]
    assert closing.liquidation
    assert closing.liquidation_reason == "SYNTHETIC_FUNDING_BANKRUPTCY"
    assert closing.liquidation_price_source == "INJECTED_OBSERVED_MARK"
    assert closing.gap_replay is gap_replay
    assert closing.price == 100
    assert closing.realized_pnl == -1
    assert closing.commission == D("1.25")
    assert engine.wallet == D("9797.7005")
    assert engine.collateral == D("-192.35")
    assert engine.native_allocation is not None
    assert engine.native_allocation.principal == engine.quantity == 0
    assert engine.native_allocation.selected_leverage == 10
    snapshot = engine.export_state()
    with pytest.raises(ValueError, match="twice"):
        engine.funding(
            "NATIVE-BANKRUPTCY-DATA", D(-2), utc_ns=clock.now_utc_ns(), gap_replay=gap_replay
        )
    assert engine.export_state() == snapshot
    record = capture_engine(
        engine,
        book_update_id=1,
        mark_event_ms=None,
        captured_utc_ns=clock.now_utc_ns(),
    )
    restored = restore_engine(
        record,
        clock,
        engine.profile,
        initial_wallet=D(10000),
        initial_collateral=D(0),
        initial_leverage=1,
    )
    assert restored.export_state() == snapshot


def test_native_funding_record_failure_restores_allocation_before_same_id_retry() -> None:
    engine, clock = native_core()
    engine.select_native_leverage(10)
    engine.observe(frame())
    engine.accept(order(engine.profile, side=Side.SELL))
    before = engine.export_state()
    def caller_records_then_fails() -> None:
        with engine.funding_transaction():
            engine.funding(
                "NATIVE-ROLLBACK-DATA",
                D(-2),
                utc_ns=clock.now_utc_ns(),
                gap_replay=True,
            )
            assert engine.native_allocation is not None
            assert engine.native_allocation.principal == 0
            raise RuntimeError("actual caller recording failure")

    with pytest.raises(RuntimeError, match=r"^actual caller recording failure$"):
        caller_records_then_fails()
    assert engine.export_state() == before
    assert (
        engine.funding(
            "NATIVE-ROLLBACK-DATA",
            D(-2),
            utc_ns=clock.now_utc_ns(),
            gap_replay=True,
        ).amount
        == -200
    )
    assert engine.native_allocation is not None
    assert engine.native_allocation.principal == engine.quantity == 0
    assert engine.wallet == D("9797.7005")
