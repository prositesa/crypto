"""Actual catalogue/kernels over readonly fixture ports; no Replay engine or financial grant.

The fixture envelopes serve original Candle and InstrumentSpec objects. Source
pins and timestamps here are declared DATA, not native registration evidence.
P12 separately checks the same Protocol against its original published DTOs.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from tests.unit.plans.test_catalogue import registration
from trader.plans.catalogue import crp3_catalogue_genesis, rule_definition
from trader_domain.brain_pack import RegimeBucket
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.crp3_plan import Crp3Setup, compose_crp3_plan
from trader_domain.exchange_models import InstrumentSpec, PositionDirection
from trader_domain.learn_adapt import AdaptationSet, CellKey, ParamSpec, RuleVersion
from trader_domain.plan_eval import ClosedBar, Tri, TriggerParams, closed_bar_condition
from trader_domain.plan_vocab import RULE_PLAN_MAX_LIFE_MS
from trader_domain.risk_intent import RiskBook
from trader_domain.rule_specs import CRP3_LINEAGE, K_F, M_V, Crp3RuleSpec
from trader_domain.scan_features import ATR_WINDOW_BARS
from trader_domain.strategy_definition import CodeRuleDefinition, CodeSourcePin
from trader_domain.venues import InstrumentKey

KEY = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
FAMILY = ContractFamily.CRYPTO_PERPETUAL


@dataclass(frozen=True, slots=True)
class Publication:
    candle: Candle
    available_ns: int


@dataclass(frozen=True, slots=True)
class FilterPublication:
    filters: InstrumentSpec
    available_ns: int


@dataclass(frozen=True, slots=True)
class FilterRead:
    snapshot: FilterPublication


class Facts:
    def __init__(self, rows: tuple[Publication, ...], lookup: FilterRead | None) -> None:
        self.rows = rows
        self.lookup = lookup
        self.calls: list[tuple[InstrumentKey, CandleKind, Timeframe, int, int]] = []

    def stamped_candles(
        self, key: InstrumentKey, kind: CandleKind, timeframe: Timeframe, count: int, until_ns: int
    ) -> Sequence[Publication]:
        self.calls.append((key, kind, timeframe, count, until_ns))
        return self.rows[-count:]

    def filters(self, key: InstrumentKey) -> FilterRead | None:
        assert key == KEY
        return self.lookup


@dataclass(frozen=True, slots=True)
class Case:
    definition: CodeRuleDefinition
    version: RuleVersion
    registrations: tuple[ParamSpec, ...]
    manifest: AdaptationSet
    clock: ManualClock
    facts: Facts

    @property
    def cell(self) -> CellKey:
        return self.manifest.cells[0].cell


def case(*, close: str = "101.55", high: str = "103", last_volume: str = "2") -> Case:
    cell = CellKey(lineage_id=CRP3_LINEAGE, family=FAMILY, regime_bucket=RegimeBucket.UP_NORMAL)
    (version,), specs, manifest = crp3_catalogue_genesis(
        **registration(
            supported_regimes=(RegimeBucket.UP_NORMAL,), regime_policy={cell: Decimal("0.5")}
        )
    )
    definition = rule_definition(
        version,
        specs,
        strategy_id="fixture_original_catalogue",
        major=1,
        minor=0,
        source_pins=(CodeSourcePin(path="src/trader_domain/rule_specs.py", sha256="a" * 64),),
        n=20,
        timeframe=Timeframe.H1,
        side=PositionDirection.LONG,
    )
    bars: list[Publication] = []
    for index in range(ATR_WINDOW_BARS + 1):
        opening = index * Timeframe.H1.milliseconds
        final = index == ATR_WINDOW_BARS
        quote = Decimal(last_volume) if final else Decimal(1)
        candle = Candle(
            symbol=KEY.symbol,
            timeframe=Timeframe.H1,
            kind=CandleKind.TRADE,
            source=CandleSource.STREAM,
            open_time_ms=opening,
            close_time_ms=opening + Timeframe.H1.milliseconds - 1,
            open=Decimal(100),
            high=Decimal(high) if final else Decimal(101),
            low=Decimal(99),
            close=Decimal(close) if final else Decimal(100),
            volume=quote / Decimal(100),
            quote_volume=quote,
            trades=1,
            taker_buy_volume=quote / Decimal(200),
            taker_buy_quote_volume=quote / Decimal(2),
            closed=True,
        )
        bars.append(Publication(candle, (candle.close_time_ms + 1) * NS_PER_MS))
    filters = InstrumentSpec.model_validate(
        {
            "symbol": KEY.symbol,
            "contract_type": "PERPETUAL",
            "status": "TRADING",
            "base_asset": "ETH",
            "quote_asset": "USDT",
            "margin_asset": "USDT",
            "price_precision": 2,
            "quantity_precision": 3,
            "tick_size": "0.01",
            "min_price": "0",
            "max_price": "1000000",
            "step_size": "0.001",
            "min_quantity": "0.001",
            "max_quantity": "1000",
            "market_step_size": "0.001",
            "market_min_quantity": "0.001",
            "market_max_quantity": "1000",
            "min_notional": "5",
        }
    )
    return Case(
        definition,
        version,
        specs,
        manifest,
        ManualClock(bars[-1].available_ns),
        Facts(tuple(bars), FilterRead(FilterPublication(filters, 0))),
    )


def compose(value: Case, *, book: RiskBook = RiskBook.PAPER) -> Crp3Setup:
    return compose_crp3_plan(
        value.definition,
        value.version,
        key=KEY,
        facts=value.facts,
        clock=value.clock,
        origin_id="original-setup-reference",
        cell=value.cell,
        family="CRYPTO",
        cluster="L1",
        valid_until_ms=value.clock.now_utc_ns() // NS_PER_MS + RULE_PLAN_MAX_LIFE_MS,
        params=TriggerParams(),
        book=book,
    )


def test_actual_paper_request_and_legacy_default_share_the_original_three_kernels() -> None:
    value = case()
    paper = compose(value)
    legacy = compose_crp3_plan(
        value.definition,
        value.version,
        key=KEY,
        facts=value.facts,
        clock=value.clock,
        origin_id="original-setup-reference",
        cell=value.cell,
        family="CRYPTO",
        cluster="L1",
        valid_until_ms=value.clock.now_utc_ns() // NS_PER_MS + RULE_PLAN_MAX_LIFE_MS,
        params=TriggerParams(),
    )
    assert paper.channel is paper.volume is paper.clv is Tri.TRUE
    assert paper.request is not None
    assert legacy.request is not None
    assert paper.request.book is RiskBook.PAPER
    assert legacy.request.book is RiskBook.BACKTEST
    assert paper.request.plan == legacy.request.plan
    assert paper.request.cell == value.cell
    assert paper.request.plan.created_at_ms == value.facts.rows[-1].available_ns // NS_PER_MS
    assert paper.request.plan.trigger_all[0].value == Decimal("103.01")


@pytest.mark.parametrize(
    ("close", "high", "volume", "failed"),
    [
        ("101.49", "103", "2", "channel"),
        ("101.55", "103", "1", "volume"),
        ("102", "110", "2", "clv"),
    ],
)
def test_actual_false_clause_produces_no_request(
    close: str, high: str, volume: str, failed: str
) -> None:
    result = compose(case(close=close, high=high, last_volume=volume))
    assert getattr(result, failed) is Tri.FALSE
    assert result.request is None


def test_missing_filters_and_future_actual_availability_remain_unknown() -> None:
    value = case()
    original = value.facts.rows[-1]
    lookup = value.facts.lookup
    assert lookup is not None
    value.facts.lookup = None
    assert compose(value).request is None
    value.facts.lookup = lookup
    value.facts.rows = (
        *value.facts.rows[:-1],
        replace(original, available_ns=original.available_ns + 1),
    )
    future = compose(value)
    assert future.channel is future.volume is future.clv is Tri.UNKNOWN
    assert future.request is None
    assert future.available_ns == original.available_ns + 1


def test_late_filter_availability_sets_original_creation_without_restamping_candle() -> None:
    value = case()
    lookup = value.facts.lookup
    assert lookup is not None
    candle_available = value.facts.rows[-1].available_ns
    filter_available = candle_available + NS_PER_MS
    value.facts.lookup = replace(
        lookup, snapshot=replace(lookup.snapshot, available_ns=filter_available)
    )
    assert compose(value).request is None
    value.clock.advance_ns(NS_PER_MS)
    actual = compose(value)
    assert actual.request is not None
    assert actual.available_ns == filter_available
    assert actual.request.plan.created_at_ms == filter_available // NS_PER_MS
    assert value.facts.rows[-1].available_ns == candle_available


def test_public_original_volume_kernel_excludes_future_closes() -> None:
    value = case()
    setup = compose(value)
    assert setup.request is not None
    registrations = {item.name: item for item in value.registrations}
    rule = Crp3RuleSpec(
        plan=setup.request.plan,
        version=value.version,
        registration=registrations[K_F],
        timeframe=value.definition.timeframe,
        tick=Decimal("0.01"),
    )
    predicate = rule.volume_predicate(registrations[M_V])
    bars = tuple(
        ClosedBar(
            row.candle.open_time_ms,
            row.candle.close_time_ms,
            Fraction(row.candle.quote_volume),
            Fraction(row.candle.taker_buy_quote_volume),
        )
        for row in value.facts.rows
    )
    now = value.clock.now_utc_ns() // NS_PER_MS
    future = ClosedBar(now + 1, now + Timeframe.H1.milliseconds, Fraction(0), Fraction(0))
    assert (
        closed_bar_condition(predicate, bars, now, bar_grace_ms=TriggerParams().bar_grace_ms)
        is Tri.TRUE
    )
    assert (
        closed_bar_condition(
            predicate, (*bars, future), now, bar_grace_ms=TriggerParams().bar_grace_ms
        )
        is Tri.TRUE
    )


def test_tick_addition_keeps_original_exact_context() -> None:
    value = case()
    with localcontext() as context:
        context.prec = 2
        result = compose(value)
    assert result.request is not None
    assert result.request.plan.trigger_all[0].value == Decimal("103.01")


def test_late_rest_prior_operand_defers_setup_until_all_actual_inputs_are_available() -> None:
    value = case()
    latest = value.facts.rows[-1]
    prior = value.facts.rows[-2]
    late_at = latest.available_ns + NS_PER_MS
    late_prior = replace(
        prior, candle=replace(prior.candle, source=CandleSource.REST), available_ns=late_at
    )
    value.facts.rows = (*value.facts.rows[:-2], late_prior, latest)
    waiting = compose(value)
    assert waiting.channel is waiting.volume is waiting.clv is Tri.UNKNOWN
    assert waiting.request is None
    assert waiting.available_ns == late_at
    value.clock.advance_ns(NS_PER_MS)
    ready = compose(value)
    assert ready.channel is ready.volume is ready.clv is Tri.TRUE
    assert ready.request is not None
    assert ready.available_ns == late_at
    assert ready.request.plan.created_at_ms == late_at // NS_PER_MS
    assert ready.request.plan.activated_at_ms == late_at // NS_PER_MS
    assert ready.request.plan.activated_at_ms > latest.available_ns // NS_PER_MS
    assert value.facts.rows[-1] == latest
    assert value.facts.rows[-2].available_ns == late_at
    assert value.facts.rows[-2].candle.source is CandleSource.REST
