"""Original CRP3 setup/bar kernels with explicit synthetic economic policy DATA.

The P10 catalogue, setup composer, native replay bars and channel-exit evaluator
are exercised directly. The sizing, initial-entry anchor, fill reference and
protection choices are synthetic caller inputs, not registry or trading authority.
No intent, order, risk approval or financial execution is produced by these tests.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.lab import FAMILY, KEY, make_candle
from tests.unit.lab.test_crp3_plan import compose, composer_case
from trader.plans.catalogue import rule_definition
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.crp3_economics import (
    Crp3EconomicsUnavailableError,
    build_crp3_economics,
)
from trader_domain.learn_adapt import ParamValue, RuleVersion
from trader_domain.plan_eval import Tri
from trader_domain.replay_events import BarClosed, CandleData
from trader_domain.replay_facts import ReplayMarketFacts
from trader_domain.replay_merge import ReplayLoop
from trader_domain.risk_intent import (
    SizingBasis,
    SizingSpec,
    TakeProfitSpec,
    TrailingSpec,
    WorkingType,
)

if TYPE_CHECKING:
    from tests.unit.lab.test_crp3_plan import ComposerCase
    from trader_domain.crp3_economics import Crp3Economics
    from trader_domain.crp3_plan import Crp3Setup


def selected_case(case: ComposerCase, **parameters: Decimal) -> ComposerCase:
    """Construct another full native version, then run the original definition producer."""
    assert parameters.keys() <= {item.name for item in case.version.params}
    version = RuleVersion.model_validate(
        case.version.model_dump()
        | {
            "params": tuple(
                ParamValue(name=item.name, value=parameters.get(item.name, item.value))
                for item in case.version.params
            )
        }
    )
    original = case.definition
    definition = rule_definition(
        version,
        case.registrations,
        strategy_id=original.strategy_id,
        major=original.major,
        minor=original.minor,
        source_pins=original.source_pins,
        n=20,
        timeframe=original.timeframe,
        side=original.side,
    )
    return replace(case, version=version, definition=definition)


def economics(
    case: ComposerCase,
    *,
    setup: Crp3Setup | None = None,
    entry_anchor: Decimal = Decimal("103.02"),
    tick: Decimal = Decimal("0.01"),
    facts: ReplayMarketFacts | None = None,
) -> Crp3Economics:
    """Every production operand is explicit, including absent optional protection."""
    return build_crp3_economics(
        compose(case) if setup is None else setup,
        facts=case.facts if facts is None else facts,
        clock=case.clock,
        entry_anchor=entry_anchor,
        tick=tick,
        sizing=SizingSpec.model_validate({"basis": SizingBasis.RISK_FRACTION, "value": "0.001"}),
        stop_working_type=WorkingType.MARK_PRICE,
        take_profits=(
            TakeProfitSpec.model_validate({"trigger_price": "110", "fraction_of_position": "0.25"}),
        ),
        trailing=TrailingSpec.model_validate({"activation_price": "105", "callback_rate": "0.01"}),
        policy_source_ref="synthetic:explicit-crp3-economic-policy",
    )


def append_frame(
    case: ComposerCase,
    *,
    low: Decimal,
    high: Decimal,
    close: Decimal,
) -> None:
    """Feed new native one-minute captures through the original merge and facts owner."""
    opening = case.clock.now_utc_ns() // NS_PER_MS
    frame = case.definition.timeframe
    assert opening % frame.milliseconds == 0
    events = tuple(
        BarClosed(
            exchange_ns=(opening + (index + 1) * Timeframe.M1.milliseconds - 1) * NS_PER_MS,
            available_ns=(opening + (index + 1) * Timeframe.M1.milliseconds) * NS_PER_MS,
            key=KEY,
            family=FAMILY,
            epoch_id="synthetic-original-epoch",
            source_ref="synthetic:new-original-minute-captures",
            seq=index,
            candle=CandleData.from_candle(
                replace(
                    make_candle(),
                    open_time_ms=opening + index * Timeframe.M1.milliseconds,
                    close_time_ms=opening + (index + 1) * Timeframe.M1.milliseconds - 1,
                    high=high,
                    low=low,
                    close=close,
                )
            ),
        )
        for index in range(frame.one_minute_bars)
    )
    for event in ReplayLoop((events,), case.clock):
        case.facts.ingest(event)


def test_same_original_setup_atr_and_explicit_core_anchor_supply_native_protection() -> None:
    case = composer_case()
    setup = compose(case)
    assert setup.request is not None
    supplied = economics(case, setup=setup)
    assert supplied.atr_ref == Fraction(2)
    assert supplied.entry_anchor == Decimal("103.02")
    assert supplied.tick == Decimal("0.01")
    assert supplied.protection.stop is not None
    assert supplied.protection.stop.model_dump(mode="json")["trigger_price"] == "99.02"
    assert supplied.protection.stop.working_type is WorkingType.MARK_PRICE
    assert supplied.sizing == SizingSpec.model_validate(
        {"basis": SizingBasis.RISK_FRACTION, "value": "0.001"}
    )
    assert supplied.protection.take_profits == (
        TakeProfitSpec.model_validate({"trigger_price": "110", "fraction_of_position": "0.25"}),
    )
    assert supplied.protection.trailing == TrailingSpec.model_validate(
        {"activation_price": "105", "callback_rate": "0.01"}
    )
    assert supplied.policy_source_ref == "synthetic:explicit-crp3-economic-policy"
    moved = economics(case, setup=setup, entry_anchor=Decimal("104.03"))
    assert moved.protection.stop is not None
    assert moved.protection.stop.model_dump(mode="json")["trigger_price"] == "100.03"
    fields = supplied.economic_fields()
    assert set(fields) == {"sizing", "protection"}
    assert fields == {
        "sizing": supplied.sizing.model_dump(mode="json"),
        "protection": supplied.protection.model_dump(mode="json"),
    }
    fields.clear()
    assert set(supplied.economic_fields()) == {"sizing", "protection"}


@pytest.mark.parametrize(
    ("s_atr", "expected"),
    [(Decimal("1.5"), "100.02"), (Decimal("2.5"), "98.02"), (Decimal(3), "97.02")],
)
def test_actual_selected_stop_multiplier_changes_the_full_definition_result(
    s_atr: Decimal, expected: str
) -> None:
    case = selected_case(composer_case(), s_atr=s_atr)
    setup = compose(case)
    assert setup.request is not None
    assert setup.request.version == case.version
    assert len(case.version.params) == 9
    result = economics(case, setup=setup)
    assert result.protection.stop is not None
    assert result.protection.stop.model_dump(mode="json")["trigger_price"] == expected


def test_arm_window_retains_the_actual_selected_plan_expiry_and_original_deadline() -> None:
    case = selected_case(composer_case(timeframe=Timeframe.M15), arm_bars=Decimal(3))
    setup = compose(case)
    assert setup.request is not None
    original = economics(case, setup=setup)
    assert original.arm_bars == 3
    assert original.arm_until_ns == setup.request.plan.valid_until_ms * NS_PER_MS
    assert original.arm_until_ns == (setup.request.plan.created_at_ms + 2_700_000) * NS_PER_MS
    shortened = compose(case, valid_until_ms=setup.request.plan.created_at_ms + 60_000)
    assert shortened.request is not None
    clipped = economics(case, setup=shortened)
    assert clipped.arm_bars == 3
    assert clipped.arm_until_ns == (setup.request.plan.created_at_ms + 60_000) * NS_PER_MS


def test_later_native_prices_do_not_change_the_same_original_setup_atr() -> None:
    case = composer_case(timeframe=Timeframe.M15)
    setup = compose(case)
    before = economics(case, setup=setup)
    append_frame(case, low=Decimal(90), high=Decimal(110), close=Decimal(100))
    after = economics(case, setup=setup)
    assert before.atr_ref == after.atr_ref == Fraction(2)
    assert before.protection == after.protection
    assert before.arm_until_ns == after.arm_until_ns


def test_channel_exit_uses_actual_selected_n_x_on_the_same_new_closed_bars() -> None:
    base = composer_case()
    selected = selected_case(base, n_x=Decimal(5))
    narrow = economics(selected)
    wide = economics(base)
    filled_ns = base.clock.now_utc_ns() + 1
    append_frame(base, low=Decimal(98), high=Decimal(101), close=Decimal(100))
    for _ in range(5):
        append_frame(base, low=Decimal(99), high=Decimal(101), close=Decimal(100))
    append_frame(base, low=Decimal(98), high=Decimal(101), close=Decimal("98.5"))
    short_window = narrow.exit_condition.observe(
        facts=base.facts,
        clock=base.clock,
        initial_fill_ref="synthetic:original-entry-fill",
        initial_fill_ns=filled_ns,
    )
    long_window = wide.exit_condition.observe(
        facts=base.facts,
        clock=base.clock,
        initial_fill_ref="synthetic:original-entry-fill",
        initial_fill_ns=filled_ns,
    )
    assert short_window.channel is Tri.TRUE
    assert long_window.channel is Tri.FALSE
    assert short_window.evaluated_open_ms == long_window.evaluated_open_ms
    assert short_window.bar_available_ns == base.clock.now_utc_ns()
    assert short_window.initial_fill_ref == "synthetic:original-entry-fill"
    assert short_window.initial_fill_ns == filled_ns
    assert not short_window.time_reached


def test_timed_exit_counts_selected_bars_from_original_fill_not_setup_or_job_start() -> None:
    case = selected_case(composer_case(timeframe=Timeframe.M15), hold_max_bars=Decimal(20))
    result = economics(case)
    filled_ns = case.clock.now_utc_ns() + 7
    expected = filled_ns + 18_000_000_000_000
    case.clock.advance_to(expected - 1)
    before = result.exit_condition.observe(
        facts=case.facts,
        clock=case.clock,
        initial_fill_ref="synthetic:original-timed-fill",
        initial_fill_ns=filled_ns,
    )
    assert before.time_exit_ns == expected
    assert not before.time_reached
    case.clock.advance_to(expected)
    reached = result.exit_condition.observe(
        facts=case.facts,
        clock=case.clock,
        initial_fill_ref="synthetic:original-timed-fill",
        initial_fill_ns=filled_ns,
    )
    assert reached.time_exit_ns == expected
    assert reached.time_reached
    assert reached.evaluated_at_ns == expected
    assert reached.initial_fill_ns == filled_ns


def test_unavailable_setup_or_missing_original_atr_cannot_supply_protection() -> None:
    false_case = composer_case(close=Decimal(100))
    failed = compose(false_case)
    assert failed.request is None
    with pytest.raises(Crp3EconomicsUnavailableError):
        economics(false_case, setup=failed)
    case = composer_case()
    original = compose(case)
    empty = ReplayMarketFacts(case.clock, bar_capacity=10_000)
    with pytest.raises(Crp3EconomicsUnavailableError):
        economics(case, setup=original, facts=empty)


@pytest.mark.parametrize(
    ("entry_anchor", "tick", "reason"),
    [
        (Decimal(1), Decimal("0.01"), "exact positive Fraction"),
        (Decimal("103.02"), Decimal(200), "LONG stop remains strictly below"),
    ],
)
def test_nonpositive_or_rounded_nonprotective_long_stop_is_refused(
    entry_anchor: Decimal, tick: Decimal, reason: str
) -> None:
    case = composer_case()
    with pytest.raises(ValueError, match=reason):
        economics(case, entry_anchor=entry_anchor, tick=tick)


def test_future_fill_and_unrepresentable_original_fill_expiry_are_refused() -> None:
    case = composer_case()
    result = economics(case)
    with pytest.raises(ValueError, match="original initial fill is available"):
        result.exit_condition.observe(
            facts=case.facts,
            clock=case.clock,
            initial_fill_ref="synthetic:future-fill",
            initial_fill_ns=case.clock.now_utc_ns() + 1,
        )
    case.clock.advance_to(9_223_372_036_854_775_807)
    with pytest.raises(ValidationError, match="less than or equal"):
        result.exit_condition.observe(
            facts=case.facts,
            clock=case.clock,
            initial_fill_ref="synthetic:overflowing-fill-expiry",
            initial_fill_ns=9_223_372_036_854_775_806,
        )
