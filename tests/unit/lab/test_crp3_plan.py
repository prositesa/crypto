"""Actual CRP3 catalogue -> raw replay setup -> original prepare/evaluate source controls.

Source pins, provenance and feature publications are explicit synthetic test DATA.
No fixture proves real registration, data quality, financial admission or runtime closure.
"""

from dataclasses import dataclass, replace
from decimal import Decimal, localcontext

import pytest

from tests.unit.lab import FAMILY, KEY, make_candle, make_filters
from tests.unit.plans.test_catalogue import registration
from tests.unit.risk.engine_support import registered_for
from tests.unit.risk.support import make_intent
from tests.unit.trigger.support.bridge import PASSING_COST
from trader.plans.catalogue import crp3_catalogue_genesis, crp3_registrations, rule_definition
from trader_domain.brain_pack import RegimeBucket
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.crp3_plan import Crp3Setup, compose_crp3_plan
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import AdaptationSet, CellKey, ParamSpec, RuleVersion
from trader_domain.plan_eval import (
    INITIAL_STATE,
    AdaptCell,
    CellState,
    CoverageFacts,
    Decision,
    DecisionKind,
    GuardName,
    GuardUpdate,
    LastTrade,
    PlanContext,
    SkipCode,
    StateUpdate,
    Tri,
    TriggerEvent,
    TriggerParams,
    TriggerTape,
    VirtualRuleAuthority,
    evaluate,
    run_plans,
)
from trader_domain.plan_intent import PlanAuthority
from trader_domain.plan_params import KAPPA
from trader_domain.plan_records import RuleEvidence, RuleRecord
from trader_domain.plan_vocab import RULE_PLAN_MAX_LIFE_MS, BarFrame, PredicateKind, PredicateOp
from trader_domain.replay_events import (
    AggTradePrint,
    BarClosed,
    CandleData,
    FilterSnapshot,
    ReplayEvent,
)
from trader_domain.replay_facts import LookAheadError, ReplayMarketFacts
from trader_domain.replay_merge import ReplayClock, ReplayLoop
from trader_domain.risk_intent import AuthorityKind, RiskBook
from trader_domain.rule_materialize import prepare_rule
from trader_domain.rule_specs import (
    ARM_BARS,
    CLV_MIN,
    CRP3_LINEAGE,
    EXIT_LOOKBACK,
    HOLD_MAX_BARS,
    K_F,
    M_V,
    STOP_ATR,
)
from trader_domain.scan_features import ATR_WINDOW_BARS
from trader_domain.strategy_definition import CodeRuleDefinition, CodeSourcePin

# Independent product-contract pins for the original fixture operands.
assert (STOP_ATR, HOLD_MAX_BARS, CLV_MIN) == ("s_atr", "hold_max_bars", "clv_min")

HOURS = 61
MINUTES = HOURS * Timeframe.H1.one_minute_bars
FEATURE_FLAGS = {
    ARM_BARS: True,
    STOP_ATR: False,
    HOLD_MAX_BARS: False,
    K_F: True,
    M_V: False,
    CLV_MIN: True,
    EXIT_LOOKBACK: False,
    KAPPA: False,
}


@dataclass(frozen=True, slots=True)
class ComposerCase:
    definition: CodeRuleDefinition
    version: RuleVersion
    registrations: tuple[ParamSpec, ...]
    adaptation: AdaptationSet
    clock: ReplayClock
    facts: ReplayMarketFacts
    events: tuple[ReplayEvent, ...]


def composer_case(
    *,
    close: Decimal = Decimal("101.55"),
    last_volume: Decimal = Decimal(2),
    filters: bool = True,
    hold_last: bool = False,
    warm: bool = True,
    timeframe: Timeframe = Timeframe.H1,
) -> ComposerCase:
    cell = CellKey(
        lineage_id=CRP3_LINEAGE,
        family=FAMILY,
        regime_bucket=RegimeBucket.UP_NORMAL,
    )
    (version,), specs, adaptation = crp3_catalogue_genesis(
        **registration(
            frequency_proxy=FEATURE_FLAGS,
            supported_regimes=(RegimeBucket.UP_NORMAL,),
            regime_policy={cell: Decimal("0.5")},
        )
    )
    assert specs == crp3_registrations(frequency_proxy=FEATURE_FLAGS)
    definition = rule_definition(
        version,
        specs,
        strategy_id="synthetic_crp3_strategy",
        major=1,
        minor=0,
        source_pins=(CodeSourcePin(path="src/trader_domain/rule_specs.py", sha256="a" * 64),),
        n=20,
        timeframe=timeframe,
        side=PositionDirection.LONG,
    )
    events: list[ReplayEvent] = []
    if filters:
        events.append(
            FilterSnapshot(
                exchange_ns=0,
                available_ns=0,
                key=KEY,
                family=FAMILY,
                epoch_id="synthetic-original-epoch",
                source_ref="synthetic-original-filter-snapshot",
                seq=0,
                filters=make_filters(),
            )
        )
    for index in range(MINUTES):
        opening = index * Timeframe.M1.milliseconds
        final = index == MINUTES - 1
        quote = last_volume if index >= MINUTES - Timeframe.H1.one_minute_bars else Decimal(1)
        candle = replace(
            make_candle(),
            open_time_ms=opening,
            close_time_ms=opening + Timeframe.M1.milliseconds - 1,
            high=Decimal(103) if final else Decimal(101),
            low=Decimal(99),
            close=close if final else Decimal(100),
            volume=quote / Decimal(100),
            quote_volume=quote,
            taker_buy_volume=quote / Decimal(200),
            taker_buy_quote_volume=quote / Decimal(2),
        )
        events.append(
            BarClosed(
                exchange_ns=candle.close_time_ms * NS_PER_MS,
                available_ns=(candle.close_time_ms + 1) * NS_PER_MS,
                key=KEY,
                family=FAMILY,
                epoch_id="synthetic-original-epoch",
                source_ref="synthetic-original-closed-minute-bars",
                seq=index + 1,
                candle=CandleData.from_candle(candle),
            )
        )
    clock = ReplayClock(0)
    facts = ReplayMarketFacts(
        clock, bar_capacity=(ATR_WINDOW_BARS + 1) * Timeframe.H1.one_minute_bars
    )
    prefix = events[:-1] if hold_last else events
    if warm:
        for event in ReplayLoop((prefix,), clock):
            facts.ingest(event)
    return ComposerCase(definition, version, specs, adaptation, clock, facts, tuple(events))


def compose(case: ComposerCase, *, valid_until_ms: int | None = None) -> Crp3Setup:
    return compose_crp3_plan(
        case.definition,
        case.version,
        key=KEY,
        facts=case.facts,
        clock=case.clock,
        origin_id="synthetic-original-core-setup-identity",
        cell=case.adaptation.cells[0].cell,
        family="CRYPTO",
        cluster="L1",
        valid_until_ms=(
            case.clock.now_utc_ns() // NS_PER_MS + 2 * RULE_PLAN_MAX_LIFE_MS
            if valid_until_ms is None
            else valid_until_ms
        ),
        params=TriggerParams(),
    )


def prepare(case: ComposerCase, setup: Crp3Setup) -> RuleRecord:
    assert setup.request is not None
    result = prepare_rule(
        setup.request,
        manifest=case.adaptation,
        now_exch_ms=case.clock.now_utc_ns() // NS_PER_MS,
        registrations=case.registrations,
        existing=None,
        records=(),
        max_records=1,
    )
    assert isinstance(result.result, RuleRecord)
    assert result.stored == result.result
    return result.result


def actual_cross(
    case: ComposerCase,
    record: RuleRecord,
    *,
    btc_state: str | None = "NORMAL",
    quality: bool = True,
) -> tuple[Decision, ...]:
    """Explicit synthetic features and native trade clocks through original kernels."""
    plan = record.admitted
    created = plan.spec.created_at_ms
    reference = "arm_" + "0" * 26
    template = make_intent(
        book="BACKTEST",
        authority_kind="LAB_ASSUMED_ARMED",
        authority_ref=reference,
        decision_id=reference,
        authority_valid_until_utc_ns=plan.spec.valid_until_ms * NS_PER_MS,
    )
    assert template.authority_scope is not None
    authority = PlanAuthority(
        reference=reference,
        registered=registered_for(template),
        scope=template.authority_scope,
        coverage=None,
    )
    assert record.adapt_set_id is not None
    context = PlanContext(
        cell=AdaptCell(CellState.ON, record.adapt_set_id),
        cost=PASSING_COST,
        coverage=CoverageFacts((), frozenset({CRP3_LINEAGE}), "CRYPTO", "L1"),
        virtual_rule_authority=VirtualRuleAuthority(
            book=RiskBook.BACKTEST,
            kind=AuthorityKind.LAB_ASSUMED_ARMED,
            authority=authority,
            key=KEY,
            family=FAMILY,
        ),
    )
    guards = (
        ("GLOBAL", GuardName.DATA_OK),
        (KEY.symbol, GuardName.DATA_OK),
        (KEY.symbol, GuardName.EXEC_OK),
        (KEY.symbol, GuardName.FLAT),
        (KEY.symbol, GuardName.LIQ_OK),
        (KEY.symbol, GuardName.TF_OK),
    )
    features: list[TriggerEvent] = [
        GuardUpdate(
            index,
            created,
            created,
            scope,
            guard,
            holds=quality if scope == "GLOBAL" and guard is GuardName.DATA_OK else True,
        )
        for index, (scope, guard) in enumerate(guards)
    ]
    features.append(
        StateUpdate(
            len(features),
            created,
            created,
            KEY.symbol,
            PredicateKind.REGIME_IS,
            BarFrame.NONE,
            "TREND_UP",
        )
    )
    if btc_state is not None:
        features.append(
            StateUpdate(
                len(features),
                created,
                created,
                "GLOBAL",
                PredicateKind.BTC_SHOCK,
                BarFrame.NONE,
                btc_state,
            )
        )
    crossing = plan.spec.trigger_all[0].value
    tick = Decimal(make_filters().tick_size)
    raw = tuple(
        AggTradePrint(
            exchange_ns=(created + offset + 1) * NS_PER_MS,
            available_ns=(created + offset + 1) * NS_PER_MS,
            key=KEY,
            family=FAMILY,
            epoch_id="synthetic-original-epoch",
            source_ref="synthetic-original-crossing-trades",
            seq=MINUTES + offset + 1,
            trade_id=f"synthetic-original-crossing-{offset}",
            price=price,
            quantity=Decimal(1),
            buyer_maker=False,
        )
        for offset, price in enumerate((crossing - tick, crossing + tick))
    )
    tape = TriggerTape()
    for feature in features:
        tape.ingest(feature)
    state = INITIAL_STATE
    rows: list[Decision] = []
    projections: list[TriggerEvent] = list(features)
    for native in ReplayLoop((raw,), case.clock):
        assert isinstance(native, AggTradePrint)
        case.facts.ingest(native)
        event = LastTrade(
            len(projections),
            native.exchange_ns // NS_PER_MS,
            native.available_ns // NS_PER_MS,
            KEY.symbol,
            native.price,
        )
        tape.ingest(event)
        projections.append(event)
        result = evaluate(plan, state, tape, event, context)
        state = result.state
        rows.extend(result.decisions)
    assert tuple(rows) == run_plans((plan,), projections, {plan.plan_id: context})
    assert case.clock.now_utc_ns() == raw[-1].available_ns
    return tuple(rows)


def test_actual_catalogue_setup_prepares_and_fires_only_on_later_original_crossing() -> None:
    case = composer_case()
    setup = compose(case)
    assert setup.channel is setup.volume is setup.clv is Tri.TRUE
    assert setup.request is not None
    assert setup.candle is not None
    assert len(case.registrations) == len(FEATURE_FLAGS) == 8
    assert "n" not in {item.name for item in case.registrations}
    assert setup.request.registrations == case.definition.param_specs
    assert setup.request.version == case.version
    plan = setup.request.plan
    assert setup.available_ns == case.events[-1].available_ns
    assert plan.created_at_ms == plan.activated_at_ms == setup.available_ns // NS_PER_MS
    assert plan.trigger_all[0].op is PredicateOp.CROSS_UP
    assert plan.trigger_all[0].value == Decimal("103.01")
    assert {item.ref for item in plan.trigger_any} == {"EXPANSION", "TREND_UP"}
    record = prepare(case, setup)
    assert record.authority is None
    assert record.evidence is RuleEvidence.HYPOTHETICAL
    rows = actual_cross(case, record)
    assert tuple(row.kind for row in rows) == (DecisionKind.FIRE,)
    assert rows[0].authority is None
    assert rows[0].adapt_set_id == case.adaptation.adapt_set_id


@pytest.mark.parametrize(
    ("close", "volume", "channel", "volume_result"),
    [
        (Decimal("101.45"), Decimal(2), Tri.FALSE, Tri.TRUE),
        (Decimal("101.55"), Decimal(1), Tri.TRUE, Tri.FALSE),
    ],
)
def test_setup_uses_original_margin_and_volume_clauses_before_creating_any_request(
    close: Decimal, volume: Decimal, channel: Tri, volume_result: Tri
) -> None:
    case = composer_case(close=close, last_volume=volume)
    setup = compose(case)
    assert setup.channel is channel
    assert setup.volume is volume_result
    assert setup.clv is Tri.TRUE
    assert setup.request is None


def test_missing_actual_filters_remain_unknown_without_an_assumed_tick() -> None:
    case = composer_case(filters=False)
    setup = compose(case)
    assert case.facts.filters(KEY) is None
    assert setup.channel is setup.volume is setup.clv is Tri.UNKNOWN
    assert setup.request is None


def test_unavailable_last_bar_does_not_change_prefix_before_original_publication() -> None:
    case = composer_case(hold_last=True)
    original_ns = case.clock.now_utc_ns()
    before = compose(case)
    assert before.request is None
    assert before.channel is Tri.FALSE
    assert before.volume is Tri.UNKNOWN
    final = case.events[-1]
    assert isinstance(final, BarClosed)
    held = case.facts.held(KEY, final.candle.kind)
    with pytest.raises(LookAheadError):
        case.facts.ingest(final)
    assert case.clock.now_utc_ns() == original_ns
    assert case.facts.held(KEY, final.candle.kind) == held
    assert compose(case) == before
    for event in ReplayLoop(((final,),), case.clock):
        case.facts.ingest(event)
    after = compose(case)
    assert after.request is not None
    assert after.available_ns == case.events[-1].available_ns
    assert before.request is None
    assert before.available_ns is not None
    assert before.available_ns < after.available_ns


def test_late_actual_filter_publication_sets_creation_without_rewriting_its_capture_time() -> None:
    case = composer_case(filters=False)
    published_ns = case.clock.now_utc_ns() + 5 * NS_PER_MS
    snapshot = FilterSnapshot(
        exchange_ns=0,
        available_ns=published_ns,
        key=KEY,
        family=FAMILY,
        epoch_id="synthetic-original-epoch",
        source_ref="synthetic-original-late-filters",
        seq=MINUTES + 1,
        filters=make_filters(),
    )
    assert compose(case).request is None
    for event in ReplayLoop(((snapshot,),), case.clock):
        case.facts.ingest(event)
    setup = compose(case)
    assert setup.request is not None
    assert setup.available_ns == published_ns
    assert setup.request.plan.created_at_ms == published_ns // NS_PER_MS
    actual = case.facts.filters(KEY)
    assert actual is not None
    assert actual.snapshot.exchange_ns == 0
    assert actual.snapshot.available_ns == published_ns


def test_registered_arm_bars_and_original_deadline_bound_the_same_plan_lifetime() -> None:
    case = composer_case(timeframe=Timeframe.M15)
    setup = compose(case)
    assert setup.request is not None
    plan = setup.request.plan
    arm_bars = next(item.value for item in case.version.params if item.name == ARM_BARS)
    assert plan.valid_until_ms == plan.created_at_ms + int(arm_bars) * Timeframe.M15.milliseconds
    earlier = plan.created_at_ms + Timeframe.M1.milliseconds
    shortened = compose(case, valid_until_ms=earlier)
    assert shortened.request is not None
    assert shortened.request.plan.valid_until_ms == earlier
    case.clock.advance_to(earlier * NS_PER_MS)
    expired = compose(case, valid_until_ms=earlier)
    assert expired.request is None
    assert setup.request.plan.valid_until_ms == plan.valid_until_ms


@pytest.mark.parametrize("btc_state", [None, "SHOCK_DOWN"])
def test_missing_or_against_btc_publication_does_not_become_a_true_setup_guard(
    btc_state: str | None,
) -> None:
    case = composer_case()
    setup = compose(case)
    rows = actual_cross(case, prepare(case, setup), btc_state=btc_state)
    assert not any(row.kind is DecisionKind.FIRE for row in rows)


def test_completed_setup_does_not_bypass_the_original_quality_guard() -> None:
    case = composer_case()
    setup = compose(case)
    rows = actual_cross(case, prepare(case, setup), quality=False)
    assert tuple(row.kind for row in rows) == (DecisionKind.SKIP,)
    assert rows[0].code == SkipCode.G1_DATA.value


def test_exact_setup_price_tick_does_not_depend_on_the_callers_decimal_context() -> None:
    case = composer_case()
    original = compose(case)
    with localcontext() as context:
        context.prec = 2
        repeated = compose(case)
    assert repeated == original
    assert repeated.request is not None
    assert repeated.request.plan.trigger_all[0].value == Decimal("103.01")
