"""Actual replay bars feed the production Stage A and Stage B kernels.

The large synthetic case fills the existing bounded thirty-day ring; no method
minimum is lowered and no statistical or financial provenance is claimed.
"""

from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal

from tests.unit.lab import make_candle
from tests.unit.lab.test_backtest_runner import sample, shell
from tests.unit.lab.test_recorded_job import decode, packet
from trader_domain.candles import CandleKind, Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.lab_spec import TimeWindow
from trader_domain.replay_events import BarClosed, CandleData, event_order_key
from trader_domain.replay_facts import MAX_BAR_CAPACITY
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import decide, derive_inputs
from trader_domain.risk_stats import BarClock, CoinSeries
from trader_lab.job import execute_recorded_job
from trader_lab.runner import (
    AddressedCase,
    KernelOperands,
    ReplayStatisticsReference,
    ReplayStatisticsRequest,
    RunnerBinding,
)

D = Decimal


def request(operands: KernelOperands) -> ReplayStatisticsRequest:
    instrument = operands.inputs.instruments[0]
    assert operands.policy is not None
    return ReplayStatisticsRequest(
        references=(
            ReplayStatisticsReference(
                coin=instrument.base_asset,
                key=instrument.key,
                family=instrument.family,
                underlying=instrument.underlying_type,
            ),
        ),
        instrument_references=(),
        hourly_count=operands.policy.method.min_1h_bars,
        # The thirty-day minute ring starts inside a day, so only its 29 whole
        # days are requested. Production vol/CVaR retain their full method gates.
        daily_count=MAX_BAR_CAPACITY // Timeframe.D1.one_minute_bars - 1,
        decision_count=20,
        uncertainty_ms=0,
    )


def test_real_replay_bars_drive_the_same_production_statistics_and_risk_kernels() -> None:
    assert MAX_BAR_CAPACITY == 43_200  # Original thirty-day one-minute replay allocation.
    job, event, operands = sample()
    stats = request(operands)
    last_close_ms = event.available_ns // NS_PER_MS
    last_close_ms -= last_close_ms % Timeframe.M1.milliseconds
    start_ms = last_close_ms - MAX_BAR_CAPACITY * Timeframe.M1.milliseconds
    job = job.model_copy(
        update={
            "experiment": job.experiment.model_copy(
                update={
                    "window": TimeWindow(
                        start_ns=start_ms * NS_PER_MS, end_ns=job.experiment.window.end_ns
                    ),
                }
            )
        }
    )
    operands = replace(
        operands,
        statistics=stats,
        execution=replace(
            operands.execution, now_mono_ns=event.available_ns - job.experiment.window.start_ns
        ),
    )

    def bars() -> Iterator[BarClosed]:
        for index in range(MAX_BAR_CAPACITY):
            opened = start_ms + index * Timeframe.M1.milliseconds
            price = event.price + D(index % 101) / 100 - D(index // 1440) / 10
            candle = replace(
                make_candle(),
                symbol=event.key.symbol,
                open_time_ms=opened,
                close_time_ms=opened + Timeframe.M1.milliseconds - 1,
                open=price,
                high=price + 1,
                low=price - 1,
                close=price + D("0.5"),
            )
            yield BarClosed(
                exchange_ns=candle.close_time_ms * NS_PER_MS,
                available_ns=(candle.close_time_ms + 1) * NS_PER_MS,
                key=event.key,
                family=event.family,
                epoch_id=event.epoch_id,
                source_ref="synthetic complete minute history",
                seq=index,
                candle=CandleData.from_candle(candle),
            )

    runner = shell(job, operands, bar_capacity=MAX_BAR_CAPACITY)
    result = runner.replay((bars(), (event,)), (AddressedCase(event_order_key(event), operands),))
    now = event.available_ns
    reference = stats.references[0]
    market = operands.inputs.market(reference.key)
    assert market is not None
    original = CoinSeries(
        coin=reference.coin,
        key=reference.key,
        family=reference.family,
        underlying=reference.underlying,
        bars_1h=runner.facts.closed_candles(
            reference.key, CandleKind.TRADE, Timeframe.H1, stats.hourly_count, now
        ),
        bars_1d=runner.facts.closed_candles(
            reference.key, CandleKind.TRADE, Timeframe.D1, stats.daily_count, now
        ),
        completeness_1h=market.series,
    )
    assert operands.policy is not None
    expected = derive_inputs(
        (original,),
        decision_bars={
            reference.key: runner.facts.closed_candles(
                reference.key,
                CandleKind.TRADE,
                Timeframe.H1,
                stats.decision_count,
                now,
            )
        },
        timeframe=Timeframe.H1,
        clock=BarClock(now // NS_PER_MS, 0),
        method=operands.policy.method,
        instrument_references={},
    )
    trace = result.cases[0].statistics
    assert trace is not None
    assert trace.error_code is None
    assert trace.derived_hash == expected.derived_hash
    assert operands.derived is not None
    assert trace.derived_hash != operands.derived.derived_hash
    assert result.cases[0].answer == decide(
        operands.intent,
        operands.inputs,
        operands.limits,
        operands.state,
        expected,
        operands.policy,
    )
    assert RunnerBinding.REPLAY_STATISTICS not in result.remaining_bindings
    assert RunnerBinding.FINANCIAL_UPDATES in result.remaining_bindings


def test_missing_replay_bars_never_fall_back_to_original_supplied_good_statistics() -> None:
    job, event, operands = sample()
    stats = request(operands).model_copy(update={"hourly_count": 1, "daily_count": 1})
    operands = replace(operands, statistics=stats)
    result = shell(job, operands, bar_capacity=Timeframe.D1.one_minute_bars).replay(
        ((event,),), (AddressedCase(event_order_key(event), operands),)
    )
    assert result.cases[0].statistics is not None
    assert result.cases[0].statistics.error_code is RiskCode.STATS_UNAVAILABLE
    assert RiskCode.STATS_UNAVAILABLE in result.cases[0].answer.verdict.reason_codes
    assert result.cases[0].answer.approval is None


def test_recorded_statistics_recipe_uses_actual_empty_replay_and_visible_refusal() -> None:
    value, operands = packet()
    stats = request(operands).model_copy(update={"hourly_count": 1, "daily_count": 1})
    value = value.model_copy(
        update={
            "cases": (
                value.cases[0].model_copy(
                    update={
                        "statistics_wire": stats.canonical_bytes().decode("ascii"),
                    }
                ),
            )
        }
    )
    result = execute_recorded_job(
        decode(value), shell(value.job, operands, bar_capacity=Timeframe.D1.one_minute_bars)
    )
    assert result.replay.cases[0].statistics is not None
    assert result.replay.cases[0].statistics.error_code is RiskCode.STATS_UNAVAILABLE
    assert result.replay.cases[0].answer.approval is None
