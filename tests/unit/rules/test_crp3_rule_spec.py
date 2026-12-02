"""The selected crp3 channel/margin clause uses real candles and the exact public ATRr."""

from collections import deque
from dataclasses import replace
from decimal import Context, Decimal, localcontext
from fractions import Fraction

import pytest

from tests.unit.learn.test_adapt import (
    cell as learn_cell,
)
from tests.unit.learn.test_adapt import (
    changed,
)
from tests.unit.learn.test_adapt import (
    manifest as learn_manifest,
)
from tests.unit.learn.test_adapt import (
    proposal as learn_proposal,
)
from tests.unit.learn.test_adapt import (
    version as learn_version,
)
from tests.unit.scanner.support import candle
from tests.unit.trigger.support.plans import SYMBOL, T0, pred
from tests.unit.trigger.support.plans import spec as plan_spec
from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import (
    AdaptationSet,
    CellBinding,
    ChampionBinding,
    ParamChange,
    ParamValue,
    RuleState,
    RuleVersion,
    apply_change,
)
from trader_domain.learn_vocab import Direction, LearnLayer
from trader_domain.plan_eval import (
    INITIAL_STATE,
    AdaptCell,
    BarUpdate,
    CellState,
    CoverageFacts,
    LastTrade,
    PlanContext,
    Tri,
    TriggerTape,
    evaluate,
)
from trader_domain.plan_vocab import (
    AdmittedPlan,
    BarFrame,
    PlanOrigin,
    PlanSpec,
    PredicateKind,
    PredicateOp,
    PredicateUnit,
    PriceSource,
    admit_plan,
)
from trader_domain.rule_specs import (
    CRP3_LINEAGE,
    Crp3RuleSpec,
    crp3_clv_min_spec,
    crp3_k_f_spec,
    crp3_m_v_spec,
    crp3_n_x_spec,
)
from trader_domain.scan_features import bar_primitives, donchian_break
from trader_domain.scan_vocab import DonchianToken

D = Decimal
PRIOR = 60
TF = Timeframe.H1
TICK = D("0.01")


def version(*, n: str = "20", k_f: str = "0.25") -> RuleVersion:
    return changed(
        learn_version(),
        lineage_id=CRP3_LINEAGE,
        params=(ParamValue(name="k_f", value=D(k_f)), ParamValue(name="n", value=D(n))),
    )


def plan(selected: RuleVersion) -> PlanSpec:
    return replace(
        plan_spec(origin=PlanOrigin.RULE),
        rv=selected.rule_version_id,
        lineage_id=selected.lineage_id,
    )


def rule(selected: RuleVersion, *, timeframe: Timeframe = TF) -> Crp3RuleSpec:
    return Crp3RuleSpec(
        plan=plan(selected),
        version=selected,
        registration=crp3_k_f_spec(frequency_proxy=False),
        timeframe=timeframe,
        tick=TICK,
    )


def bars(close: str = "101.55", *, prior: int = PRIOR, timeframe: Timeframe = TF) -> list[Candle]:
    # Explicit SYNTHETIC bar coordinates. Every prior true range is2, so ATRr is exactly2.
    # This fixture adds no runtime timer or market-data default.
    result = [
        candle(SYMBOL, timeframe, index * timeframe.milliseconds, ("100", "101", "99", "100"))
        for index in range(prior)
    ]
    result.append(
        candle(SYMBOL, timeframe, prior * timeframe.milliseconds, ("100", "103", "99", close))
    )
    return result


def manifest(current: RuleVersion) -> AdaptationSet:
    return changed(
        learn_manifest(),
        champions=(
            ChampionBinding(lineage_id=current.lineage_id, rule_version_id=current.rule_version_id),
        ),
        cells=(
            CellBinding(
                cell=changed(learn_cell(), lineage_id=current.lineage_id),
                state=RuleState.ACTIVE,
                m_state=D(1),
                m_regime=D(1),
            ),
        ),
    )


@pytest.mark.parametrize("frequency_proxy", [False, True])
def test_k_f_registration_is_the_approved_numeric_table(frequency_proxy: bool) -> None:
    registered = crp3_k_f_spec(frequency_proxy=frequency_proxy)
    assert (
        registered.name,
        registered.lo,
        registered.hi,
        registered.grid_step,
        registered.default,
        registered.direction_when_raised,
    ) == ("k_f", D(0), D("0.5"), D("0.05"), D("0.25"), Direction.TIGHTEN)
    assert registered.frequency_proxy is frequency_proxy


def test_s5_up_does_not_replace_the_own_margin_condition() -> None:
    data = bars("101.4")
    moment = data[-1].open_time_ms
    assert donchian_break(data, TF, moment) is DonchianToken.UP
    # Literal: prior high101 + 0.25 * prior ATR2 =101.5 >101.4.
    assert rule(version()).evaluate_closed_bar(data, moment) is Tri.FALSE


@pytest.mark.parametrize("n", ["10", "20", "30", "55"])
def test_each_approved_n_is_a_real_channel_choice(n: str) -> None:
    data = bars("102")
    assert rule(version(n=n)).evaluate_closed_bar(data, data[-1].open_time_ms) is Tri.TRUE


def test_n55_reads_the_older_channel_high_even_when_s5_is_up() -> None:
    data = bars("102")
    # Index20 belongs to the first35 of the55 prior bars, outside S5's last20.
    data[20] = replace(data[20], high=D(110))
    moment = data[-1].open_time_ms
    assert donchian_break(data, TF, moment) is DonchianToken.UP
    # k_f0 isolates the approved55-bar channel: 102 <=110, regardless of the ATR.
    assert rule(version(n="55", k_f="0")).evaluate_closed_bar(data, moment) is Tri.FALSE


def test_equality_at_the_exact_margin_is_false() -> None:
    data = bars("101.5")
    assert rule(version()).evaluate_closed_bar(data, data[-1].open_time_ms) is Tri.FALSE


def test_a_permitted_actual_learning_step_changes_this_rule_condition() -> None:
    parent = version()
    current = manifest(parent)
    registered = crp3_k_f_spec(frequency_proxy=True)
    payload = ParamChange(
        rule_version_id=parent.rule_version_id,
        new_rule_version_id="rv_" + "1" * 26,
        new_version_label="v1.1",
        name="k_f",
        old=D("0.25"),
        new=D("0.30"),
        predicted_frequency_before=D(10),
        predicted_frequency_after=D(10),
    )
    proposal = learn_proposal(
        payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN, before_hash=current.digest()
    )
    candidate = apply_change(current, proposal, specs=(registered,), versions=(parent,))
    child = candidate.new_rule_version
    assert child is not None
    data = bars("101.55")
    moment = data[-1].open_time_ms
    # Parent threshold101.5 <101.55 <child threshold101.6; n remains20.
    assert rule(parent).evaluate_closed_bar(data, moment) is Tri.TRUE
    assert rule(child).evaluate_closed_bar(data, moment) is Tri.FALSE
    assert child.parent_rule_version_id == parent.rule_version_id
    assert child.lineage_id == CRP3_LINEAGE


@pytest.mark.parametrize(
    ("close", "expected"),
    [
        ("102.5178571428571428571428571428571428571", Tri.FALSE),
        ("102.5178571428571428571428571428571428572", Tri.TRUE),
    ],
)
def test_recurring_margin_is_compared_exactly_without_decimal_context_rounding(
    close: str, expected: Tri
) -> None:
    data = bars(close)
    data[-2] = replace(data[-2], high=D(102))
    selected = rule(version())
    # Literal: the last prior span changes2 to3, so ATRr=(13*2+3)/14=29/14.
    # Prior high102 + (1/4)*(29/14) =5741/56, a recurring rational boundary.
    assert (Fraction(close) > Fraction(5741, 56)) is (expected is Tri.TRUE)
    with localcontext(Context(prec=2)):
        assert selected.evaluate_closed_bar(data, data[-1].open_time_ms) is expected


@pytest.mark.parametrize("n", ["10", "55"])
def test_n_does_not_reseed_or_shorten_the_public_atr_supplier(n: str) -> None:
    data = bars("101.51")
    data[0] = replace(data[0], high=D(115), low=D(85))
    # First14 spans:30 then thirteen2s, seed4. Forty-six following spans2 leave
    # ATRr=2+2*(13/14)^46; index0 is outside even the55-bar channel (high101).
    boundary = 101 + Fraction(1, 4) * (2 + 2 * Fraction(13, 14) ** 46)
    assert Fraction("101.5") < Fraction("101.51") < boundary
    assert rule(version(n=n)).evaluate_closed_bar(data, data[-1].open_time_ms) is Tri.FALSE


def test_zero_reference_atr_adds_no_unrequested_positive_atr_guard() -> None:
    data = [
        candle(SYMBOL, TF, index * TF.milliseconds, ("100", "100", "100", "100"))
        for index in range(PRIOR)
    ]
    data.append(candle(SYMBOL, TF, PRIOR * TF.milliseconds, ("100", "101", "100", "101")))
    assert rule(version()).evaluate_closed_bar(data, data[-1].open_time_ms) is Tri.TRUE


@pytest.mark.parametrize("n", ["11", "15", "25", "54", "20.5"])
def test_unlisted_n_values_do_not_gain_an_invented_uniform_grid(n: str) -> None:
    with pytest.raises(ValueError, match="one of 10, 20, 30 or 55"):
        rule(version(n=n))


@pytest.mark.parametrize("k_f", ["-0.05", "0.55", "0.26"])
def test_k_f_bounds_and_grid_use_the_shared_spec(k_f: str) -> None:
    with pytest.raises(ValueError, match="bounds or grid"):
        rule(version(k_f=k_f))


@pytest.mark.parametrize("missing", ["n", "k_f"])
def test_both_selected_version_values_are_required(missing: str) -> None:
    selected = version()
    selected = changed(
        selected, params=tuple(item for item in selected.params if item.name != missing)
    )
    with pytest.raises(ValueError, match="explicit n and k_f"):
        rule(selected)


@pytest.mark.parametrize(
    "changes",
    [
        {"lo": D("-0.05")},
        {"hi": D("0.55")},
        {"grid_step": D("0.025")},
        {"default": D("0.30")},
        {"direction_when_raised": Direction.LOOSEN},
    ],
)
def test_a_different_k_f_registration_is_not_the_human_approved_table(
    changes: dict[str, object],
) -> None:
    selected = version()
    with pytest.raises(ValueError, match="approved bounds, grid, default and direction"):
        Crp3RuleSpec(
            plan=plan(selected),
            version=selected,
            registration=changed(crp3_k_f_spec(frequency_proxy=False), **changes),
            timeframe=TF,
            tick=TICK,
        )


def test_version_and_lineage_must_match_and_the_short_mirror_is_separate() -> None:
    selected = version()
    original = plan(selected)
    for wrong in (
        changed(selected, rule_version_id="rv_" + "1" * 26),
        changed(selected, lineage_id="another_rule"),
    ):
        with pytest.raises(ValueError, match="rule version and lineage"):
            Crp3RuleSpec(
                plan=original,
                version=wrong,
                registration=crp3_k_f_spec(frequency_proxy=False),
                timeframe=TF,
                tick=TICK,
            )
    with pytest.raises(ValueError, match="LONG rule"):
        Crp3RuleSpec(
            plan=replace(original, side=PositionDirection.SHORT),
            version=selected,
            registration=crp3_k_f_spec(frequency_proxy=False),
            timeframe=TF,
            tick=TICK,
        )


@pytest.mark.parametrize("timeframe", [Timeframe.M15, Timeframe.H1, Timeframe.H4])
def test_the_declared_named_setup_frames_use_their_own_candles(timeframe: Timeframe) -> None:
    data = bars(timeframe=timeframe)
    assert (
        rule(version(), timeframe=timeframe).evaluate_closed_bar(data, data[-1].open_time_ms)
        is Tri.TRUE
    )


def test_other_plan_predicates_may_use_another_timeframe() -> None:
    selected = version()
    original = plan(selected)
    volume = pred(
        PredicateKind.VOLUME_RATIO,
        PredicateOp.GE,
        "1.5",
        PredicateUnit.RATIO,
        tf=BarFrame.H4,
        window_s=Timeframe.H4.milliseconds // 1000,
    )
    selected_rule = Crp3RuleSpec(
        plan=replace(original, trigger_all=(*original.trigger_all, volume)),
        version=selected,
        registration=crp3_k_f_spec(frequency_proxy=False),
        timeframe=TF,
        tick=TICK,
    )
    data = bars()
    assert selected_rule.evaluate_closed_bar(data, data[-1].open_time_ms) is Tri.TRUE


def test_missing_forming_wrong_frame_symbol_kind_and_gap_are_unknown() -> None:
    data = bars()
    moment = data[-1].open_time_ms
    alternatives = (
        data[:-1],
        [*data[:-1], replace(data[-1], closed=False)],
        bars(timeframe=Timeframe.H4),
        [replace(item, symbol="BTCUSDT") for item in data],
        [replace(item, kind=CandleKind.MARK) for item in data],
        [*data[:-2], data[-1]],
    )
    selected = rule(version())
    for unknown in alternatives:
        assert selected.evaluate_closed_bar(unknown, moment) is Tri.UNKNOWN
    assert selected.evaluate_closed_bar([], moment) is Tri.UNKNOWN


def test_a_gap_in_the_long_channel_is_unknown_even_with_available_recent_atr() -> None:
    data = bars()
    del data[20]
    assert rule(version(n="55")).evaluate_closed_bar(data, data[-1].open_time_ms) is Tri.UNKNOWN


@pytest.mark.parametrize("prior", [0, 5, 13, 20])
def test_existing_atr_supplier_unavailability_stays_unknown(prior: int) -> None:
    data = bars(prior=prior)
    assert rule(version(n="10")).evaluate_closed_bar(data, data[-1].open_time_ms) is Tri.UNKNOWN


def test_future_values_do_not_enter_either_reference_and_deques_are_supported() -> None:
    data = bars()
    moment = data[-1].open_time_ms
    selected = rule(version())
    expected = selected.evaluate_closed_bar(data, moment)
    future = candle(SYMBOL, TF, moment + TF.milliseconds, ("100", "1000", "1", "999"))
    assert selected.evaluate_closed_bar([*data, future], moment) is expected
    assert selected.evaluate_closed_bar(deque([*data, future]), moment) is expected


def test_unsorted_and_duplicate_inputs_keep_the_existing_supplier_refusal() -> None:
    data = bars()
    moment = data[-1].open_time_ms
    for malformed in ([*data, data[-1]], [*data[:-2], data[-1], data[-2]]):
        with pytest.raises(ValueError, match="strictly ascending"):
            rule(version()).evaluate_closed_bar(malformed, moment)


def volume_version(m_v: str) -> RuleVersion:
    selected = version()
    return changed(
        selected,
        params=tuple(
            sorted(
                (*selected.params, ParamValue(name="m_v", value=D(m_v))),
                key=lambda item: item.name,
            )
        ),
    )


def volume_value(selected: Crp3RuleSpec, quote_volume: str) -> Tri:
    volume = selected.volume_predicate(crp3_m_v_spec(frequency_proxy=False))
    price = pred(
        PredicateKind.PRICE_CROSS,
        PredicateOp.CROSS_UP,
        "100",
        PredicateUnit.PRICE,
        source=PriceSource.LAST,
    )
    admitted = admit_plan(replace(selected.plan, trigger_all=(price, volume)))
    assert isinstance(admitted, AdmittedPlan)
    tape = TriggerTape()
    frame = BarFrame(selected.timeframe.value)
    # SYNTHETIC: 31 volumes of1000 and29 of9000 make the prior60 median1000,
    # while their mean is14600/3. The final bar is excluded from that baseline.
    volumes = (D(1000),) * 31 + (D(9000),) * 29 + (D(quote_volume),)
    for index, amount in enumerate(volumes):
        close_ms = T0 + (index - 60) * frame.milliseconds
        tape.ingest(
            BarUpdate(
                seq=index + 1,
                exch_ms=close_ms + 1,
                receipt_ms=close_ms + 1,
                symbol=selected.plan.symbol,
                frame=frame,
                open_ms=close_ms - frame.milliseconds + 1,
                close_ms=close_ms,
                quote_volume=amount,
                taker_buy_quote=D(0),
                closed=True,
            )
        )
    tape.ingest(LastTrade(62, T0, T0 + 1, selected.plan.symbol, D(99)))
    event = LastTrade(63, T0 + 1, T0 + 1, selected.plan.symbol, D(101))
    tape.ingest(event)
    # Observe the actual trigger value without manufacturing entry/arming readiness.
    context = PlanContext(
        cell=AdaptCell(CellState.OFF, "ads_volume_fixture"),
        cost=None,
        coverage=CoverageFacts((), frozenset(), "UNKNOWN", "UNKNOWN"),
    )
    result = evaluate(admitted, INITIAL_STATE, tape, event, context)
    assert result.state.previous is not None
    return result.state.previous


@pytest.mark.parametrize("frequency_proxy", [False, True])
def test_crp3_volume_registration_is_the_approved_numeric_table(frequency_proxy: bool) -> None:
    registered = crp3_m_v_spec(frequency_proxy=frequency_proxy)
    assert (
        registered.name,
        registered.lo,
        registered.hi,
        registered.grid_step,
        registered.default,
        registered.direction_when_raised,
    ) == ("m_v", D(1), D(3), D("0.25"), D("1.5"), Direction.TIGHTEN)
    assert registered.frequency_proxy is frequency_proxy


@pytest.mark.parametrize("timeframe", [Timeframe.M15, Timeframe.H1, Timeframe.H4])
@pytest.mark.parametrize(
    ("quote_volume", "expected"),
    [("1499", Tri.FALSE), ("1500", Tri.TRUE), ("1501", Tri.TRUE)],
)
def test_crp3_volume_uses_the_declared_bar_and_prior_median_in_the_real_evaluator(
    timeframe: Timeframe, quote_volume: str, expected: Tri
) -> None:
    selected = rule(volume_version("1.5"), timeframe=timeframe)
    # The literal median threshold is1500; using the mean would refuse even1501.
    assert Fraction(1501) / Fraction(14600, 3) < Fraction(3, 2)
    assert volume_value(selected, quote_volume) is expected


def test_crp3_volume_a_permitted_learning_step_changes_the_actual_v1_condition() -> None:
    parent = volume_version("1.5")
    current = manifest(parent)
    registered = crp3_m_v_spec(frequency_proxy=True)
    payload = ParamChange(
        rule_version_id=parent.rule_version_id,
        new_rule_version_id="rv_" + "1" * 26,
        new_version_label="v1.1",
        name="m_v",
        old=D("1.5"),
        new=D("1.75"),
        predicted_frequency_before=D(10),
        predicted_frequency_after=D(10),
    )
    proposal = learn_proposal(
        payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN, before_hash=current.digest()
    )
    candidate = apply_change(current, proposal, specs=(registered,), versions=(parent,))
    child = candidate.new_rule_version
    assert child is not None
    # The same1600 bar exceeds1500 but not1750; k_f and n remain unchanged.
    assert volume_value(rule(parent), "1600") is Tri.TRUE
    assert volume_value(rule(child), "1600") is Tri.FALSE
    assert child.parent_rule_version_id == parent.rule_version_id
    assert child.lineage_id == parent.lineage_id


@pytest.mark.parametrize("m_v", ["0.75", "3.25", "1.6"])
def test_crp3_volume_selected_bounds_and_grid_use_the_shared_spec(m_v: str) -> None:
    with pytest.raises(ValueError, match="bounds or grid"):
        rule(volume_version(m_v)).volume_predicate(crp3_m_v_spec(frequency_proxy=False))


def test_crp3_volume_requires_its_selected_value_only_when_requested() -> None:
    selected = rule(version())
    with pytest.raises(ValueError, match="explicit m_v"):
        selected.volume_predicate(crp3_m_v_spec(frequency_proxy=False))


@pytest.mark.parametrize(
    "changes",
    [
        {"lo": D("0.75")},
        {"hi": D("3.25")},
        {"grid_step": D("0.125")},
        {"default": D("1.75")},
        {"direction_when_raised": Direction.LOOSEN},
    ],
)
def test_crp3_volume_a_different_registration_is_not_the_approved_table(
    changes: dict[str, object],
) -> None:
    registered = changed(crp3_m_v_spec(frequency_proxy=False), **changes)
    with pytest.raises(ValueError, match="approved bounds, grid, default and direction"):
        rule(volume_version("1.5")).volume_predicate(registered)


def clv_version(clv_min: str) -> RuleVersion:
    selected = version()
    return changed(
        selected,
        params=tuple(
            sorted(
                (*selected.params, ParamValue(name="clv_min", value=D(clv_min))),
                key=lambda item: item.name,
            )
        ),
    )


def clv_bars(
    close: str = "104.95", *, prior: int = PRIOR, timeframe: Timeframe = TF
) -> list[Candle]:
    # Synthetic prior TR=10, prior close=102. The evaluated raw CLV uses only [103,106].
    result = [
        candle(SYMBOL, timeframe, index * timeframe.milliseconds, ("102", "107", "97", "102"))
        for index in range(prior)
    ]
    result.append(
        candle(SYMBOL, timeframe, prior * timeframe.milliseconds, ("103.01", "106", "103", close))
    )
    return result


@pytest.mark.parametrize("frequency_proxy", [False, True])
def test_crp3_clv_registration_is_the_approved_numeric_table(frequency_proxy: bool) -> None:
    registered = crp3_clv_min_spec(frequency_proxy=frequency_proxy)
    assert (
        registered.name,
        registered.lo,
        registered.hi,
        registered.grid_step,
        registered.default,
        registered.direction_when_raised,
        registered.frequency_proxy,
    ) == ("clv_min", D("0.4"), D("0.8"), D("0.1"), D("0.6"), Direction.TIGHTEN, frequency_proxy)


@pytest.mark.parametrize("timeframe", [Timeframe.M15, Timeframe.H1, Timeframe.H4])
@pytest.mark.parametrize(
    ("clv_min", "close", "expected"),
    [
        ("0.4", "104.19", Tri.FALSE),
        ("0.4", "104.20", Tri.TRUE),
        ("0.4", "104.21", Tri.TRUE),
        ("0.6", "104.79", Tri.FALSE),
        ("0.6", "104.80", Tri.TRUE),
        ("0.6", "104.81", Tri.TRUE),
        ("0.8", "105.39", Tri.FALSE),
        ("0.8", "105.40", Tri.TRUE),
        ("0.8", "105.41", Tri.TRUE),
    ],
)
def test_crp3_clv_selected_threshold_is_inclusive_on_each_setup_frame(
    timeframe: Timeframe, clv_min: str, close: str, expected: Tri
) -> None:
    data = clv_bars(close, timeframe=timeframe)
    selected = rule(clv_version(clv_min), timeframe=timeframe)
    assert (
        selected.evaluate_clv(
            data,
            data[-1].open_time_ms,
            registration=crp3_clv_min_spec(frequency_proxy=False),
        )
        is expected
    )


def test_crp3_clv_uses_raw_two_thirds_not_gap_adjusted_three_quarters() -> None:
    data = clv_bars("105")
    moment = data[-1].open_time_ms
    primitives = bar_primitives(data, TF, moment, tick=TICK)
    assert primitives.ranges is not None
    assert primitives.ranges.clv == Fraction(2, 3)
    assert primitives.ranges.close_location == Fraction(3, 4)
    assert Fraction(2, 3) < Fraction(7, 10) < Fraction(3, 4)
    assert (
        rule(clv_version("0.7")).evaluate_clv(
            data, moment, registration=crp3_clv_min_spec(frequency_proxy=False)
        )
        is Tri.FALSE
    )


def test_crp3_clv_zero_range_is_unknown_even_when_clv_tr_exists() -> None:
    data = clv_bars()
    moment = data[-1].open_time_ms
    data[-1] = candle(SYMBOL, TF, moment, ("103.01",) * 4)
    primitives = bar_primitives(data, TF, moment, tick=TICK)
    assert primitives.ranges is not None
    assert primitives.ranges.clv is None
    assert primitives.ranges.clv_tr == Fraction(1)
    assert (
        rule(clv_version("0.6")).evaluate_clv(
            data, moment, registration=crp3_clv_min_spec(frequency_proxy=False)
        )
        is Tri.UNKNOWN
    )


def test_crp3_clv_a_permitted_learning_step_changes_the_same_raw_condition() -> None:
    parent = clv_version("0.6")
    current = manifest(parent)
    registered = crp3_clv_min_spec(frequency_proxy=True)
    payload = ParamChange(
        rule_version_id=parent.rule_version_id,
        new_rule_version_id="rv_" + "1" * 26,
        new_version_label="v1.1",
        name="clv_min",
        old=D("0.6"),
        new=D("0.7"),
        predicted_frequency_before=D(10),
        predicted_frequency_after=D(10),
    )
    proposal = learn_proposal(
        payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN, before_hash=current.digest()
    )
    candidate = apply_change(current, proposal, specs=(registered,), versions=(parent,))
    child = candidate.new_rule_version
    assert child is not None
    data = clv_bars()
    moment = data[-1].open_time_ms
    primitives = bar_primitives(data, TF, moment, tick=TICK)
    assert primitives.ranges is not None
    assert primitives.ranges.clv == Fraction(13, 20)
    assert rule(parent).evaluate_clv(data, moment, registration=registered) is Tri.TRUE
    assert rule(child).evaluate_clv(data, moment, registration=registered) is Tri.FALSE
    assert child.parent_rule_version_id == parent.rule_version_id
    assert child.lineage_id == parent.lineage_id


def test_crp3_clv_future_bars_do_not_change_the_selected_bar() -> None:
    data = clv_bars()
    moment = data[-1].open_time_ms
    selected = rule(clv_version("0.6"))
    registered = crp3_clv_min_spec(frequency_proxy=False)
    assert selected.evaluate_clv(data, moment, registration=registered) is Tri.TRUE
    future = candle(SYMBOL, TF, moment + TF.milliseconds, ("110", "120", "90", "119"))
    assert selected.evaluate_clv([*data, future], moment, registration=registered) is Tri.TRUE
    assert (
        selected.evaluate_clv(deque([*data, future]), moment, registration=registered) is Tri.TRUE
    )


@pytest.mark.parametrize("fault", ["missing", "forming", "symbol", "frame", "kind", "gap", "empty"])
def test_crp3_clv_unavailable_or_foreign_setup_data_is_unknown(fault: str) -> None:
    data = clv_bars()
    moment = data[-1].open_time_ms
    alternatives = {
        "missing": data[:-1],
        "forming": [*data[:-1], replace(data[-1], closed=False)],
        "symbol": [replace(item, symbol="BTCUSDT") for item in data],
        "frame": clv_bars(timeframe=Timeframe.H4),
        "kind": [replace(item, kind=CandleKind.MARK) for item in data],
        "gap": [*data[:-2], data[-1]],
        "empty": [],
    }
    assert (
        rule(clv_version("0.6")).evaluate_clv(
            alternatives[fault],
            moment,
            registration=crp3_clv_min_spec(frequency_proxy=False),
        )
        is Tri.UNKNOWN
    )


def test_crp3_clv_supplier_availability_is_not_a_new_fifty_bar_entry_gate() -> None:
    data = clv_bars(prior=21)
    moment = data[-1].open_time_ms
    primitives = bar_primitives(data, TF, moment, tick=TICK)
    assert not primitives.clean_for_entries
    assert (
        rule(clv_version("0.6")).evaluate_clv(
            data, moment, registration=crp3_clv_min_spec(frequency_proxy=False)
        )
        is Tri.TRUE
    )


@pytest.mark.parametrize("clv_min", ["0.3", "0.9", "0.65"])
def test_crp3_clv_selected_bounds_and_grid_use_the_shared_spec(clv_min: str) -> None:
    selected = rule(clv_version(clv_min))
    data = bars()
    assert selected.evaluate_closed_bar(data, data[-1].open_time_ms) is Tri.TRUE
    with pytest.raises(ValueError, match="bounds or grid"):
        selected.evaluate_clv(
            data,
            data[-1].open_time_ms,
            registration=crp3_clv_min_spec(frequency_proxy=False),
        )


def test_crp3_clv_requires_its_selected_value_only_when_requested() -> None:
    selected = rule(version())
    data = bars()
    assert selected.evaluate_closed_bar(data, data[-1].open_time_ms) is Tri.TRUE
    with pytest.raises(ValueError, match="explicit clv_min"):
        selected.evaluate_clv(
            data,
            data[-1].open_time_ms,
            registration=crp3_clv_min_spec(frequency_proxy=False),
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "another_threshold"},
        {"lo": D("0.3")},
        {"hi": D("0.9")},
        {"grid_step": D("0.05")},
        {"default": D("0.7")},
        {"direction_when_raised": Direction.LOOSEN},
    ],
)
def test_crp3_clv_a_different_registration_is_not_the_approved_table(
    changes: dict[str, object],
) -> None:
    data = clv_bars()
    registered = changed(crp3_clv_min_spec(frequency_proxy=False), **changes)
    with pytest.raises(ValueError, match="approved bounds, grid, default and direction"):
        rule(clv_version("0.6")).evaluate_clv(data, data[-1].open_time_ms, registration=registered)


def exit_version(n_x: str) -> RuleVersion:
    selected = version()
    return changed(
        selected,
        params=tuple(
            sorted(
                (*selected.params, ParamValue(name="n_x", value=D(n_x))),
                key=lambda item: item.name,
            )
        ),
    )


def exit_bars(close: str = "99.99", *, prior: int = 20, timeframe: Timeframe = TF) -> list[Candle]:
    # Synthetic prior lows are100. The evaluated low98 must never enter their minimum.
    result = [
        candle(SYMBOL, timeframe, index * timeframe.milliseconds, ("102", "103", "100", "102"))
        for index in range(prior)
    ]
    result.append(
        candle(SYMBOL, timeframe, prior * timeframe.milliseconds, ("100", "101", "98", close))
    )
    return result


@pytest.mark.parametrize("frequency_proxy", [False, True])
def test_crp3_exit_registration_is_the_approved_numeric_table(frequency_proxy: bool) -> None:
    registered = crp3_n_x_spec(frequency_proxy=frequency_proxy)
    assert (
        registered.name,
        registered.lo,
        registered.hi,
        registered.grid_step,
        registered.default,
        registered.direction_when_raised,
        registered.frequency_proxy,
    ) == ("n_x", D(5), D(20), D(5), D(10), Direction.LOOSEN, frequency_proxy)


@pytest.mark.parametrize("timeframe", [Timeframe.M15, Timeframe.H1, Timeframe.H4])
@pytest.mark.parametrize("n_x", [5, 10, 15, 20])
@pytest.mark.parametrize(
    ("close", "expected"),
    [("99.99", Tri.TRUE), ("100", Tri.FALSE), ("100.01", Tri.FALSE)],
)
def test_crp3_exit_strict_boundary_uses_only_its_required_window(
    timeframe: Timeframe, n_x: int, close: str, expected: Tri
) -> None:
    # Exactly n_x predecessors: the5-bar exit is usable with6 bars, without ATR/warm-up.
    data = exit_bars(close, prior=n_x, timeframe=timeframe)
    assert (
        rule(exit_version(str(n_x)), timeframe=timeframe).evaluate_channel_exit(
            data,
            data[-1].open_time_ms,
            registration=crp3_n_x_spec(frequency_proxy=False),
        )
        is expected
    )


def test_crp3_exit_five_and_ten_read_different_prior_extremes_on_the_same_bar() -> None:
    data = exit_bars(prior=10)
    data[0] = candle(SYMBOL, TF, 0, ("99", "103", "98", "102"))
    moment = data[-1].open_time_ms
    registered = crp3_n_x_spec(frequency_proxy=False)
    assert (
        rule(exit_version("5")).evaluate_channel_exit(data, moment, registration=registered)
        is Tri.TRUE
    )
    assert (
        rule(exit_version("10")).evaluate_channel_exit(data, moment, registration=registered)
        is Tri.FALSE
    )


@pytest.mark.parametrize("fault", ["gap", "symbol", "frame", "kind", "forming"])
def test_crp3_exit_old_data_outside_the_selected_window_is_not_a_gate(fault: str) -> None:
    data = exit_bars(prior=11)
    moment = data[-1].open_time_ms
    if fault == "gap":
        del data[1]
    elif fault == "symbol":
        data[0] = replace(data[0], symbol="BTCUSDT")
    elif fault == "frame":
        data[0] = candle(SYMBOL, Timeframe.M15, 0, ("102", "103", "100", "102"))
    elif fault == "kind":
        data[0] = replace(data[0], kind=CandleKind.MARK)
    else:
        data[0] = replace(data[0], closed=False)
    assert (
        rule(exit_version("5")).evaluate_channel_exit(
            data, moment, registration=crp3_n_x_spec(frequency_proxy=False)
        )
        is Tri.TRUE
    )


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "short",
        "empty",
        "gap",
        "evaluated_symbol",
        "prior_symbol",
        "all_foreign_symbols",
        "evaluated_frame",
        "prior_frame",
        "evaluated_kind",
        "prior_kind",
        "evaluated_forming",
        "prior_forming",
    ],
)
def test_crp3_exit_unavailable_or_foreign_required_data_is_unknown(fault: str) -> None:
    data = exit_bars(prior=10)
    moment = data[-1].open_time_ms
    if fault == "missing":
        data = data[:-1]
    elif fault == "short":
        data = data[-5:]
    elif fault == "empty":
        data = []
    elif fault == "gap":
        del data[-3]
    elif fault == "all_foreign_symbols":
        data = [replace(item, symbol="BTCUSDT") for item in data]
    else:
        index = -1 if fault.startswith("evaluated_") else -2
        if fault.endswith("symbol"):
            data[index] = replace(data[index], symbol="BTCUSDT")
        elif fault.endswith("frame"):
            original = data[index]
            data[index] = candle(
                SYMBOL,
                Timeframe.M15,
                original.open_time_ms,
                (
                    str(original.open),
                    str(original.high),
                    str(original.low),
                    str(original.close),
                ),
            )
        elif fault.endswith("kind"):
            data[index] = replace(data[index], kind=CandleKind.MARK)
        else:
            data[index] = replace(data[index], closed=False)
    assert (
        rule(exit_version("5")).evaluate_channel_exit(
            data, moment, registration=crp3_n_x_spec(frequency_proxy=False)
        )
        is Tri.UNKNOWN
    )


def test_crp3_exit_future_lows_and_prices_never_enter_the_comparison() -> None:
    data = exit_bars(prior=5)
    moment = data[-1].open_time_ms
    future = candle(SYMBOL, TF, moment + TF.milliseconds, ("100", "1000", "1", "999"))
    selected = rule(exit_version("5"))
    registered = crp3_n_x_spec(frequency_proxy=False)
    assert selected.evaluate_channel_exit(data, moment, registration=registered) is Tri.TRUE
    assert (
        selected.evaluate_channel_exit([*data, future], moment, registration=registered) is Tri.TRUE
    )
    assert (
        selected.evaluate_channel_exit(deque([*data, future]), moment, registration=registered)
        is Tri.TRUE
    )


@pytest.mark.parametrize("fault", ["duplicate", "reordered", "future_reordered"])
def test_crp3_exit_malformed_opening_order_is_refused(fault: str) -> None:
    data = exit_bars(prior=5)
    moment = data[-1].open_time_ms
    if fault == "duplicate":
        data.append(data[-1])
    elif fault == "reordered":
        data[-1], data[-2] = data[-2], data[-1]
    else:
        future = candle(SYMBOL, TF, moment + TF.milliseconds, ("100", "1000", "1", "999"))
        data = [*data[:-1], future, data[-1]]
    with pytest.raises(ValueError, match="strictly ascending"):
        rule(exit_version("5")).evaluate_channel_exit(
            data, moment, registration=crp3_n_x_spec(frequency_proxy=False)
        )


def test_crp3_exit_plain_coordinate_and_candle_elements_are_required() -> None:
    data = exit_bars(prior=5)
    selected = rule(exit_version("5"))
    registered = crp3_n_x_spec(frequency_proxy=False)
    with pytest.raises(ValueError, match="evaluated_open_ms must be an int"):
        selected.evaluate_channel_exit(data, evaluated_open_ms=True, registration=registered)
    with pytest.raises(TypeError, match="Candle values"):
        selected.evaluate_channel_exit(
            [None],  # type: ignore[list-item]
            data[-1].open_time_ms,
            registration=registered,
        )


@pytest.mark.parametrize("n_x", ["4", "25", "7.5"])
def test_crp3_exit_selected_bounds_and_grid_use_the_shared_spec(n_x: str) -> None:
    selected = rule(exit_version(n_x))
    data = bars()
    assert selected.evaluate_closed_bar(data, data[-1].open_time_ms) is Tri.TRUE
    with pytest.raises(ValueError, match="bounds or grid"):
        selected.evaluate_channel_exit(
            data,
            data[-1].open_time_ms,
            registration=crp3_n_x_spec(frequency_proxy=False),
        )


def test_crp3_exit_requires_its_selected_value_only_when_requested() -> None:
    selected = rule(version())
    data = bars()
    assert selected.evaluate_closed_bar(data, data[-1].open_time_ms) is Tri.TRUE
    with pytest.raises(ValueError, match="explicit n_x"):
        selected.evaluate_channel_exit(
            data,
            data[-1].open_time_ms,
            registration=crp3_n_x_spec(frequency_proxy=False),
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "another_exit"},
        {"lo": D(0)},
        {"hi": D(25)},
        {"grid_step": D("2.5")},
        {"default": D(15)},
        {"direction_when_raised": Direction.TIGHTEN},
    ],
)
def test_crp3_exit_a_different_registration_is_not_the_approved_table(
    changes: dict[str, object],
) -> None:
    data = exit_bars(prior=5)
    registered = changed(crp3_n_x_spec(frequency_proxy=False), **changes)
    with pytest.raises(ValueError, match="approved bounds, grid, default and direction"):
        rule(exit_version("5")).evaluate_channel_exit(
            data, data[-1].open_time_ms, registration=registered
        )
