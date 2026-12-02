"""The exit profile fixed at entry (Phase 10-11 plan OP15 "ExitProfile per trade, fixed at entry",
PM-4, PM-5 and the OP16 keys): ``manage_entry.entry_exit_profile`` built from a parsed
``brain.decision.v1`` and the ACTUAL first fill.

* goldens for a long and a short, field by field, with the fill (not the planned entry) as P_e;
* every refusal is a value, each beside a healthy control one step away (its mutant);
* the policy defaults equal the position tests' ``make_profile()`` where they overlap;
* ``decide_manage`` on the built profile at the fill instant HOLDs (no step), and the same
  profile past its hard time stop does not.

The decisions are the brain tests' parsed answers (BTCUSDT, SYNTHETIC numbers). A refusal that a
validated DecisionV1 cannot carry is reached with ``model_copy(update=...)``, which skips the
model's own validator exactly as a decision that bypassed it would.
"""

import json
from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.brain.discussion_builders import ruling
from tests.unit.position.support import FILL_NS, make_facts, make_filters, make_profile
from trader_domain.brain_outputs import DecisionV1, DecisionV2, Horizon, Stop, TakeProfit
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import ParamValue
from trader_domain.manage_entry import NS_PER_MIN, EntryRefusal, entry_exit_profile
from trader_domain.manage_eval import decide_manage, start_state, tp_ladder, trail_placed
from trader_domain.manage_params import (
    KEY_BE_R,
    KEY_FUNDING_TAU_S,
    KEY_TRAIL_ACTIVATE_R,
    KEY_TRAIL_M,
    default_values,
    session_policy,
)
from trader_domain.manage_vocab import (
    BreakEvenSpec,
    ExitProfile,
    FundingPolicy,
    ManageAction,
    TimeStopSpec,
    TpKind,
    TpTarget,
    TrailSpec,
)

LONG_FILL = Decimal("66950.5")
"""Inside the long's zone 66800..67000 and not its planned price 66900."""
SHORT_FILL = Decimal("67150.25")
"""Inside the short's zone 67000..67200 and not its planned price 67100."""
QUANTITY = Decimal("0.500")


def build(
    decision: DecisionV1,
    *,
    price: Decimal = LONG_FILL,
    side: PositionDirection = PositionDirection.LONG,
    values: tuple[ParamValue, ...] | None = None,
    expiry_close_ns: int | None = None,
    tradfi_session: bool = False,
    exchange_trail: bool = True,
) -> ExitProfile | EntryRefusal:
    """The subject with the default management values."""
    return entry_exit_profile(
        decision,
        fill_price=price,
        fill_quantity=QUANTITY,
        fill_side=side,
        values=default_values() if values is None else values,
        expiry_close_ns=expiry_close_ns,
        tradfi_session=tradfi_session,
        exchange_trail=exchange_trail,
    )


def long_decision(**update: object) -> DecisionV1:
    """The parsed ENTER_LONG (stop 66000, TPs 68000 x60 and 69000 x40, hold 240 min)."""
    return ruling("ENTER_LONG").model_copy(update=update)


def short_decision(**update: object) -> DecisionV1:
    """The parsed ENTER_SHORT (stop 68000, TPs 66000 x60 and 65000 x40, hold 240 min)."""
    return ruling("ENTER_SHORT").model_copy(update=update)


def profile_of(result: ExitProfile | EntryRefusal) -> ExitProfile:
    assert isinstance(result, ExitProfile), result
    return result


def with_value(key: str, value: str) -> tuple[ParamValue, ...]:
    return tuple(
        ParamValue(name=item.name, value=Decimal(value)) if item.name == key else item
        for item in default_values()
    )


def tps(*rows: tuple[str, int]) -> tuple[TakeProfit, ...]:
    return tuple(TakeProfit(price=price, fraction_pct=pct) for price, pct in rows)


@pytest.mark.parametrize("direction", ["LONG", "SHORT"])
def test_native_v2_profile_retains_the_original_horizon_and_actual_fill(direction: str) -> None:
    """Validated schema DATA only; no journal/authority/provider credit is claimed."""
    original = long_decision() if direction == "LONG" else short_decision()
    document = original.model_dump(mode="json")
    document.update(
        schema_id="brain.decision.v2",
        book="PAPER",
        authority={
            "kind": "PLAN",
            "symbols": ["BTCUSDT"],
            "families": [],
            "excluded_symbols": [],
            "exclude_venues": [],
            "sides": [direction],
            "size_factor": "0.4",
            "valid_until_utc_ms": 1_800_000_000_000,
        },
    )
    decision = DecisionV2.model_validate_json(json.dumps(document), strict=True)
    side = PositionDirection.LONG if direction == "LONG" else PositionDirection.SHORT
    price = LONG_FILL if direction == "LONG" else SHORT_FILL
    result = entry_exit_profile(
        decision,
        fill_price=price,
        fill_quantity=QUANTITY,
        fill_side=side,
        values=default_values(),
    )
    assert result == build(original, price=price, side=side)
    assert isinstance(result, ExitProfile)
    assert result.entry_price == price
    assert result.time_stop.hard_hold_ns == 240 * NS_PER_MIN


# --- goldens --------------------------------------------------------------------------------


def _expected(
    side: PositionDirection, entry: Decimal, stop: str, levels: tuple[str, str]
) -> ExitProfile:
    return ExitProfile(
        side=side,
        entry_price=entry,
        stop=Decimal(stop),
        quantity=QUANTITY,
        take_profits=(
            TpTarget(kind=TpKind.LEVEL, value=Decimal(levels[0]), fraction=Decimal("0.6")),
            TpTarget(kind=TpKind.LEVEL, value=Decimal(levels[1]), fraction=Decimal("0.4")),
        ),
        break_even=BreakEvenSpec(trigger_r=Decimal("1.0")),
        trail=TrailSpec(start_r=Decimal("1.5"), atr_multiple=Decimal(3), exchange_trail=True),
        time_stop=TimeStopSpec(
            hard_hold_ns=240 * 60 * 1_000_000_000,
            soft_fraction=Decimal("0.5"),
            soft_mfe_r=Decimal("0.5"),
            expiry_close_ns=None,
        ),
        funding=FundingPolicy(
            lead_s=600, close_fraction=Decimal("0.10"), hard_fraction=Decimal("0.25")
        ),
        session=None,
    )


def test_long_golden_uses_the_actual_fill() -> None:
    decision = long_decision()
    profile = profile_of(build(decision))
    assert profile == _expected(PositionDirection.LONG, LONG_FILL, "66000", ("68000", "69000"))
    assert profile.entry_price != Decimal(decision.entry.price)


def test_short_golden_uses_the_actual_fill() -> None:
    decision = short_decision()
    profile = profile_of(build(decision, price=SHORT_FILL, side=PositionDirection.SHORT))
    assert profile == _expected(PositionDirection.SHORT, SHORT_FILL, "68000", ("66000", "65000"))
    assert profile.entry_price != Decimal(decision.entry.price)


def test_the_golden_turns_red_on_a_planned_entry_price() -> None:
    """Mutant of the golden: the planned price instead of the fill gives another profile."""
    planned = profile_of(build(long_decision(), price=Decimal(66900)))
    assert planned != _expected(PositionDirection.LONG, LONG_FILL, "66000", ("68000", "69000"))


def test_the_ladder_quantities_stay_with_tp_ladder() -> None:
    profile = profile_of(build(long_decision()))
    slices = tp_ladder(profile, make_filters(), atr=Decimal("1.5"), quantity=QUANTITY, filled=0)
    assert [item.quantity for item in slices] == [Decimal("0.3"), Decimal("0.2")]
    assert [item.through for item in slices] == [1, 2]
    assert all(
        item.price < target.value for item, target in zip(slices, profile.take_profits, strict=True)
    )


# --- refusals, each beside its healthy mutant -------------------------------------------------


def test_a_no_trade_decision_is_not_an_entry() -> None:
    assert build(ruling("NO_TRADE")) is EntryRefusal.NOT_AN_ENTRY
    assert isinstance(build(ruling("ENTER_LONG")), ExitProfile)


def test_a_non_trading_side_is_refused() -> None:
    assert build(long_decision(), side=PositionDirection.FLAT) is EntryRefusal.SIDE_NOT_TRADING
    assert isinstance(build(long_decision(), side=PositionDirection.LONG), ExitProfile)


def test_a_side_other_than_the_decisions_is_refused() -> None:
    assert build(long_decision(), side=PositionDirection.SHORT) is EntryRefusal.SIDE_MISMATCH
    short = short_decision()
    assert build(short, price=SHORT_FILL, side=PositionDirection.LONG) is EntryRefusal.SIDE_MISMATCH


def test_a_missing_stop_price_is_refused() -> None:
    missing = long_decision(
        stop=Stop(price="", working_type=ruling("ENTER_LONG").stop.working_type)
    )
    assert build(missing) is EntryRefusal.PRICE_MISSING


@pytest.mark.parametrize("fill", ["66000", "65999.99", "65000"])
def test_a_long_stop_at_or_through_the_fill_is_refused(fill: str) -> None:
    assert build(long_decision(), price=Decimal(fill)) is EntryRefusal.STOP_WRONG_SIDE
    assert isinstance(build(long_decision(), price=Decimal("66000.01")), ExitProfile)


@pytest.mark.parametrize("fill", ["68000", "68000.01", "69500"])
def test_a_short_stop_at_or_through_the_fill_is_refused(fill: str) -> None:
    decision = short_decision()
    refused = build(decision, price=Decimal(fill), side=PositionDirection.SHORT)
    assert refused is EntryRefusal.STOP_WRONG_SIDE
    healthy = build(decision, price=Decimal("67999.99"), side=PositionDirection.SHORT)
    assert isinstance(healthy, ExitProfile)


def test_more_than_three_take_profits_are_refused() -> None:
    four = tps(("68000", 25), ("68500", 25), ("69000", 25), ("69500", 25))
    assert build(long_decision(take_profits=four)) is EntryRefusal.TOO_MANY_TAKE_PROFITS
    three = tps(("68000", 34), ("68500", 33), ("69000", 33))
    assert len(profile_of(build(long_decision(take_profits=three))).take_profits) == 3


def test_fractions_above_one_are_refused() -> None:
    over = tps(("68000", 60), ("69000", 41))
    assert build(long_decision(take_profits=over)) is EntryRefusal.FRACTIONS_ABOVE_ONE
    exact = tps(("68000", 60), ("69000", 40))
    assert isinstance(build(long_decision(take_profits=exact)), ExitProfile)


@pytest.mark.parametrize("fill", ["68000", "68500"])
def test_a_long_take_profit_at_or_behind_the_fill_is_refused(fill: str) -> None:
    """A fill that reached the first target leaves it on the wrong side."""
    assert build(long_decision(), price=Decimal(fill)) is EntryRefusal.TP_WRONG_SIDE
    assert isinstance(build(long_decision(), price=Decimal("67999.99")), ExitProfile)


def test_a_short_take_profit_at_or_above_the_fill_is_refused() -> None:
    decision = short_decision()
    refused = build(decision, price=Decimal(66000), side=PositionDirection.SHORT)
    assert refused is EntryRefusal.TP_WRONG_SIDE
    healthy = build(decision, price=Decimal("66000.01"), side=PositionDirection.SHORT)
    assert isinstance(healthy, ExitProfile)


def test_a_take_profit_below_the_fill_of_a_long_is_refused() -> None:
    wrong = tps(("66500", 60), ("69000", 40))
    assert build(long_decision(take_profits=wrong)) is EntryRefusal.TP_WRONG_SIDE


def test_an_unordered_ladder_is_refused() -> None:
    swapped = tps(("69000", 60), ("68000", 40))
    assert build(long_decision(take_profits=swapped)) is EntryRefusal.TP_NOT_ORDERED
    repeated = tps(("68000", 60), ("68000", 40))
    assert build(long_decision(take_profits=repeated)) is EntryRefusal.TP_NOT_ORDERED
    ordered = tps(("68000", 60), ("69000", 40))
    assert isinstance(build(long_decision(take_profits=ordered)), ExitProfile)


@pytest.mark.parametrize("minutes", [0, -15])
def test_a_hold_not_above_zero_is_refused(minutes: int) -> None:
    timeframe = ruling("ENTER_LONG").horizon.timeframe
    zero = Horizon.model_construct(timeframe=timeframe, max_hold_min=minutes)
    assert build(long_decision(horizon=zero)) is EntryRefusal.HOLD_NOT_POSITIVE
    one = Horizon.model_construct(timeframe=timeframe, max_hold_min=1)
    assert profile_of(build(long_decision(horizon=one))).time_stop.hard_hold_ns == NS_PER_MIN


# --- malformed inputs raise -------------------------------------------------------------------


def test_malformed_inputs_raise() -> None:
    with pytest.raises(TypeError, match="DecisionV1"):
        entry_exit_profile(
            object(),  # type: ignore[arg-type]
            fill_price=LONG_FILL,
            fill_quantity=QUANTITY,
            fill_side=PositionDirection.LONG,
            values=default_values(),
        )
    with pytest.raises(TypeError, match="fill price"):
        build(long_decision(), price=66950.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="fill price"):
        build(long_decision(), price=Decimal(0))
    with pytest.raises(ValueError, match="ParamSpec grid or bounds"):
        build(long_decision(), values=with_value(KEY_BE_R, "2.5"))
    with pytest.raises(TypeError, match="fill side"):
        build(long_decision(), side="LONG")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="expiry close"):
        build(long_decision(), expiry_close_ns=True)


# --- the management values and the overlap with make_profile ------------------------------------


def test_the_defaults_equal_make_profile_where_they_overlap() -> None:
    built = profile_of(build(long_decision()))
    standard = make_profile()
    assert built.break_even == standard.break_even
    assert built.trail == standard.trail
    assert built.funding == standard.funding
    assert built.session is standard.session is None
    assert replace(built.time_stop, hard_hold_ns=standard.time_stop.hard_hold_ns) == (
        standard.time_stop
    )


@pytest.mark.parametrize(
    ("key", "value", "field"),
    [
        (KEY_BE_R, "1.5", "break_even"),
        (KEY_TRAIL_ACTIVATE_R, "2.0", "trail"),
        (KEY_TRAIL_M, "2.5", "trail"),
        (KEY_FUNDING_TAU_S, "900", "funding"),
    ],
)
def test_each_tunable_reaches_the_profile(key: str, value: str, field: str) -> None:
    default = profile_of(build(long_decision()))
    changed = profile_of(build(long_decision(), values=with_value(key, value)))
    assert getattr(changed, field) != getattr(default, field)


def test_removed_cluster_auto_reduce_value_is_refused_at_entry() -> None:
    values = (*default_values(), ParamValue(name="manage.cluster.auto_reduce", value=Decimal(1)))
    with pytest.raises(ValueError, match="exactly the declared keys in sorted order"):
        build(long_decision(), values=values)


def test_expiry_and_tradfi_session_are_carried() -> None:
    expiry = FILL_NS + 3600 * 1_000_000_000
    profile = profile_of(build(long_decision(), expiry_close_ns=expiry, tradfi_session=True))
    assert profile.time_stop.expiry_close_ns == expiry
    assert profile.session == session_policy()


# --- decide_manage at the fill instant ----------------------------------------------------------


@pytest.mark.parametrize(
    ("decision", "price", "side"),
    [
        (ruling("ENTER_LONG"), LONG_FILL, PositionDirection.LONG),
        (ruling("ENTER_SHORT"), SHORT_FILL, PositionDirection.SHORT),
    ],
)
def test_decide_manage_holds_at_the_fill_instant(
    decision: DecisionV1, price: Decimal, side: PositionDirection
) -> None:
    """Measured reading of ``manage_eval._protection_rules``: until the one exchange trailing
    order is placed, the code's only step is ADD_TRAIL with its activation at the trailing start
    (not reached at the fill); no stop move and no exit. Once it is placed, or with
    ``exchange_trail`` false, the fill instant is HOLD. Past the hard time stop it is not."""
    filters = make_filters()
    at_fill = make_facts(now_ns=FILL_NS, mark=price)
    profile = profile_of(build(decision, price=price, side=side))
    state = start_state(profile, fill_ns=FILL_NS)
    first = decide_manage(profile, state, at_fill, filters)
    assert [step.action for step in first.steps] == [ManageAction.ADD_TRAIL]
    assert first.steps[0].activate_price is not None
    assert first.stop_after == profile.stop
    placed = trail_placed(state)
    held = decide_manage(profile, placed, at_fill, filters)
    assert held.steps == ()
    assert held.stop_after == profile.stop
    assert held.cover_quantity == QUANTITY
    no_trail = profile_of(build(decision, price=price, side=side, exchange_trail=False))
    assert (
        decide_manage(no_trail, start_state(no_trail, fill_ns=FILL_NS), at_fill, filters).steps
        == ()
    )
    late = make_facts(now_ns=placed.hard_deadline_ns, mark=price)
    assert decide_manage(profile, placed, late, filters).steps != ()


def test_entry_hold_unit_and_funding_key_match_the_contract() -> None:
    assert NS_PER_MIN == 60_000_000_000
    assert KEY_FUNDING_TAU_S == "manage.funding.tau_s"
