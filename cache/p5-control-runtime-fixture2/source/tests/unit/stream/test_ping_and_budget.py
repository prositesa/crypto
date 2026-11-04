"""The PING schedule and the per-connection budgets of the venue dialects (MV5; Kraken KR4).

Numbers come from the plan and the venue documents, written as literals (the stream seam's bound
tests use literals on purpose so that a changed constant does not move its test with it): Bybit
pings every 20 s and keeps the args of one connection (the JSON list of its topics) at 18,000 of
the 21,000 characters it allows; OKX pings after 25 s of silence (the server cuts at 30 s) and
allows 480 subscribe, unsubscribe and login requests per connection and hour. Kraken (KR4) pings
at the WebSocket protocol level every 30 s by default (it closes a connection that sent no ping for
60 s) and allows 100 requests per connection and second and 100 connections.
"""

import json
from collections.abc import Iterable
from typing import Any

import pytest

from trader_domain import stream_seam as seam
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.stream_seam import (
    PING_RULES,
    SUBSCRIBE_BUDGET_RULES,
    BudgetKind,
    BudgetRule,
    ControlDialect,
    ControlMethod,
    PingRule,
    PingTrigger,
    StreamControl,
    SubscribeBudget,
    next_ping_due_ns,
)

BINANCE = ControlDialect.BINANCE
BYBIT = ControlDialect.BYBIT
OKX = ControlDialect.OKX
KRAKEN = ControlDialect.KRAKEN
START_UTC_NS = 1_792_105_641_915 * NS_PER_MS
CONNECTED = 50 * NS_PER_S


def test_the_venue_numbers_are_the_documented_ones() -> None:
    assert seam.BYBIT_MAX_ARGS_CHARS_PER_CONNECTION == 21_000
    assert seam.BYBIT_ARGS_CHARS_CEILING == 18_000
    assert seam.OKX_MAX_REQUEST_BYTES == 64 * 1024
    assert seam.OKX_MAX_REQUESTS_PER_HOUR == 480
    assert seam.OKX_SERVER_IDLE_CUT_MS == 30_000
    assert seam.BYBIT_PING_INTERVAL_MS == 20_000
    assert seam.OKX_IDLE_PING_MS == 25_000
    assert (seam.MIN_PING_INTERVAL_MS, seam.MAX_PING_INTERVAL_MS) == (1_000, 60_000)
    assert seam.BYBIT_ARGS_CHARS_CEILING < seam.BYBIT_MAX_ARGS_CHARS_PER_CONNECTION
    assert seam.OKX_IDLE_PING_MS < seam.OKX_SERVER_IDLE_CUT_MS
    assert seam.KRAKEN_MAX_REQUESTS_PER_SECOND == 100
    assert seam.KRAKEN_MAX_CONNECTIONS == 100
    assert seam.KRAKEN_SERVER_PING_LIMIT_MS == 60_000
    assert seam.KRAKEN_PING_INTERVAL_MS == 30_000
    # mutation K4-2: no Kraken ping interval, default or configured, may reach the venue's 60 s;
    # a configured one keeps a margin of 10 s (review of KR4)
    assert seam.KRAKEN_PING_MARGIN_MS == 10_000
    assert seam.MAX_KRAKEN_PING_INTERVAL_MS == 50_000
    assert seam.KRAKEN_PING_INTERVAL_MS <= seam.MAX_KRAKEN_PING_INTERVAL_MS
    assert seam.MAX_KRAKEN_PING_INTERVAL_MS < seam.KRAKEN_SERVER_PING_LIMIT_MS
    assert seam.MAX_PING_INTERVAL_MS <= seam.KRAKEN_SERVER_PING_LIMIT_MS


# --- the ping rule ------------------------------------------------------------------------------


def test_each_dialect_has_its_ping_rule() -> None:
    assert dict(PING_RULES) == {
        BINANCE: PingRule(PingTrigger.NONE, None),
        BYBIT: PingRule(PingTrigger.EVERY, 20_000),
        OKX: PingRule(PingTrigger.IDLE, 25_000),
        KRAKEN: PingRule(PingTrigger.PROTOCOL, 30_000),
    }
    assert set(PING_RULES) == set(ControlDialect)


@pytest.mark.parametrize(
    ("trigger", "interval"),
    [
        (PingTrigger.NONE, 20_000),
        (PingTrigger.EVERY, None),
        (PingTrigger.EVERY, 999),
        (PingTrigger.IDLE, 60_001),
        (PingTrigger.IDLE, True),
        (PingTrigger.IDLE, 25_000.0),
        (PingTrigger.PROTOCOL, None),
        (PingTrigger.PROTOCOL, 60_001),  # mutation K4-2: above the 60 s of Kraken
        (PingTrigger.PROTOCOL, 999),
        ("EVERY", 20_000),
    ],
)
def test_a_ping_rule_refuses_an_interval_that_does_not_fit(trigger: Any, interval: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        PingRule(trigger, interval)


@pytest.mark.parametrize("interval", [1_000, 60_000])
def test_a_ping_interval_at_the_bounds_is_accepted(interval: int) -> None:
    assert PingRule(PingTrigger.EVERY, interval).interval_ms == interval


def due(dialect: ControlDialect, ping_ms: int | None, frame_ms: int | None) -> int | None:
    """The due time for a last PING and a last frame given in ms after the connection."""

    def at(milliseconds: int | None) -> int | None:
        return None if milliseconds is None else CONNECTED + milliseconds * NS_PER_MS

    return next_ping_due_ns(
        dialect,
        connected_mono_ns=CONNECTED,
        last_ping_mono_ns=at(ping_ms),
        last_frame_mono_ns=at(frame_ms),
    )


def test_binance_is_never_pinged_by_the_client() -> None:
    assert due(BINANCE, None, None) is None
    assert due(BINANCE, 5_000, 7_000) is None


def test_bybit_pings_every_20_seconds_whatever_arrived() -> None:
    assert due(BYBIT, None, None) == CONNECTED + 20 * NS_PER_S
    assert due(BYBIT, None, 19_500) == CONNECTED + 20 * NS_PER_S  # data does not delay it
    assert due(BYBIT, 20_000, 39_000) == CONNECTED + 40 * NS_PER_S


def test_okx_pings_after_25_seconds_without_a_frame() -> None:
    assert due(OKX, None, None) == CONNECTED + 25 * NS_PER_S
    assert due(OKX, None, 10_000) == CONNECTED + 35 * NS_PER_S  # a frame moves the ping on
    assert due(OKX, 25_000, None) == CONNECTED + 50 * NS_PER_S  # a silent line: once per 25 s
    assert due(OKX, 25_000, 25_200) == CONNECTED + 50_200 * NS_PER_MS  # the pong is a frame


@pytest.mark.parametrize(
    "fields",
    [
        {"dialect": "OKX"},
        {"connected_mono_ns": -1},
        {"connected_mono_ns": 1.0},
        {"last_ping_mono_ns": -5},
        {"last_frame_mono_ns": True},
    ],
)
def test_the_ping_schedule_refuses_bad_inputs(fields: dict[str, Any]) -> None:
    values: dict[str, Any] = {
        "dialect": OKX,
        "connected_mono_ns": CONNECTED,
        "last_ping_mono_ns": None,
        "last_frame_mono_ns": None,
    }
    values.update(fields)
    dialect = values.pop("dialect")
    with pytest.raises((TypeError, ValueError)):
        next_ping_due_ns(dialect, **values)


# --- the Bybit budget ---------------------------------------------------------------------------


def bybit(*topics: str, method: ControlMethod = ControlMethod.SUBSCRIBE) -> StreamControl:
    return StreamControl(method, topics, 1, BYBIT)


def budget(dialect: ControlDialect) -> tuple[SubscribeBudget, ManualClock]:
    clock = ManualClock(START_UTC_NS, start_monotonic_ns=CONNECTED)
    return SubscribeBudget(dialect, clock), clock


def json_list(names: Iterable[str]) -> str:
    """The compact JSON list of ``names``: the args text that the venue could count."""
    return json.dumps(list(names), ensure_ascii=False, separators=(",", ":"))


def topics_for_json_list(total: int, prefix: str) -> tuple[str, ...]:
    """Distinct topics whose JSON list is exactly ``total`` characters: a topic of n characters
    adds n + 3 (two quotes and a comma), and the brackets add one more than the comma that the
    last topic does not have."""
    names: list[str] = []
    remaining = total - 1
    while remaining > 0:
        size = min(100, remaining)
        stem = f"{prefix}{len(names)}."
        names.append(stem + "x" * (size - 3 - len(stem)))
        remaining -= size
    assert len(json_list(names)) == total
    return tuple(names)


def fill(meter: SubscribeBudget, names: tuple[str, ...]) -> None:
    for start in range(0, len(names), 50):
        assert meter.try_acquire(bybit(*names[start : start + 50]))


def test_each_budgeted_dialect_has_its_own_rule_and_binance_has_none() -> None:
    assert dict(SUBSCRIBE_BUDGET_RULES) == {
        BYBIT: BudgetRule(BudgetKind.ARGS_CHARS, 18_000),
        OKX: BudgetRule(BudgetKind.REQUESTS_PER_HOUR, 480),
        KRAKEN: BudgetRule(BudgetKind.REQUESTS_PER_SECOND, 100),
    }
    assert BINANCE not in SUBSCRIBE_BUDGET_RULES
    for dialect, rule in SUBSCRIBE_BUDGET_RULES.items():
        assert budget(dialect)[0].rule is rule


@pytest.mark.parametrize(
    ("kind", "limit"),
    [
        ("ARGS_CHARS", 18_000),
        (BudgetKind.ARGS_CHARS, 0),
        (BudgetKind.REQUESTS_PER_HOUR, 480.0),
        (BudgetKind.REQUESTS_PER_HOUR, True),
    ],
)
def test_a_budget_rule_refuses_a_kind_or_limit_that_is_not_one(kind: Any, limit: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        BudgetRule(kind, limit)


def test_bybit_args_up_to_18000_characters_are_admitted_and_one_more_is_refused() -> None:
    meter, _ = budget(BYBIT)
    names = topics_for_json_list(18_000, "t")
    fill(meter, names)
    assert meter.args_chars == 18_000
    assert meter.try_acquire(bybit("y")) is False  # "y" would add 4: ,"y"
    assert meter.args_chars == 18_000  # a refusal records nothing
    assert meter.try_acquire(bybit(names[0]))  # a topic already held costs nothing


def test_the_bybit_budget_counts_the_json_list_of_the_topics_held() -> None:
    """The args text as the venue receives it: quotes, commas and brackets count too."""
    meter, _ = budget(BYBIT)
    assert meter.args_chars == 0
    assert meter.try_acquire(bybit("tickers.BTCUSDT"))
    assert meter.args_chars == len('["tickers.BTCUSDT"]') == 19
    assert meter.try_acquire(bybit("tickers.ETHUSDT", "orderbook.1.BTCUSDT"))
    held = ("tickers.BTCUSDT", "tickers.ETHUSDT", "orderbook.1.BTCUSDT")
    assert meter.args_chars == len(json_list(held)) == 59
    assert meter.try_acquire(bybit(*held, method=ControlMethod.UNSUBSCRIBE))
    assert meter.args_chars == 0


def test_many_short_bybit_topics_never_take_the_json_list_past_18000() -> None:
    """Review of MV5: 18,000 characters of 14-character topics are 1,285 topics, whose JSON
    list (21,846 characters) would pass the venue's 21,000. Counted as JSON, 1,058 topics fit."""
    meter, _ = budget(BYBIT)
    names = tuple(f"tickers.{index:04d}OP" for index in range(1_300))
    assert {len(name) for name in names} == {14}
    admitted = [name for name in names if meter.try_acquire(bybit(name))]
    assert len(admitted) == 1_058  # 1 + 17 x 1,058 = 17,987; one more is 18,004
    assert meter.args_chars == len(json_list(admitted)) == 17_987
    old_rule = names[:1_285]  # 1,285 x 14 = 17,990 topic characters
    assert len(json_list(old_rule)) == 21_846
    assert len(json_list(old_rule)) > seam.BYBIT_MAX_ARGS_CHARS_PER_CONNECTION


def test_a_bybit_unsubscribe_gives_its_characters_back() -> None:
    meter, _ = budget(BYBIT)
    names = topics_for_json_list(18_000, "t")
    fill(meter, names)
    assert meter.try_acquire(bybit(names[0], "never.held", method=ControlMethod.UNSUBSCRIBE))
    assert meter.args_chars == 17_900
    assert meter.try_acquire(bybit("z" * 97))
    assert meter.args_chars == 18_000
    assert meter.try_acquire(bybit("w")) is False


def test_a_bybit_frame_counts_a_repeated_topic_once() -> None:
    meter, _ = budget(BYBIT)
    assert meter.try_acquire(bybit("tickers.BTCUSDT", "tickers.BTCUSDT"))
    assert meter.args_chars == len('["tickers.BTCUSDT"]')


def test_a_ping_is_free() -> None:
    for dialect in (BYBIT, OKX):
        meter, _ = budget(dialect)
        for _ in range(1_000):
            assert meter.try_acquire(StreamControl(ControlMethod.PING, (), 1, dialect))
        assert meter.args_chars == 0


# --- the OKX budget -----------------------------------------------------------------------------


def okx(method: ControlMethod = ControlMethod.SUBSCRIBE) -> StreamControl:
    return StreamControl(method, ("tickers:BTC-USDT-SWAP",), 1, OKX)


def test_okx_admits_480_requests_an_hour_and_refuses_the_481st() -> None:
    meter, clock = budget(OKX)
    for index in range(480):
        method = ControlMethod.SUBSCRIBE if index % 2 else ControlMethod.UNSUBSCRIBE
        assert meter.try_acquire(okx(method))
        clock.advance_ns(NS_PER_S)
    assert meter.try_acquire(okx()) is False
    # the first request was at 0 s; it stops counting at exactly 3600 s
    clock.advance_ns((3_600 - 480) * NS_PER_S - 1)
    assert meter.try_acquire(okx()) is False
    clock.advance_ns(1)
    assert meter.try_acquire(okx())
    assert meter.try_acquire(okx()) is False


def test_a_refused_okx_request_does_not_extend_the_window() -> None:
    meter, clock = budget(OKX)
    for _ in range(480):
        assert meter.try_acquire(okx())
    for _ in range(10):
        clock.advance_ns(60 * NS_PER_S)
        assert meter.try_acquire(okx()) is False
    clock.advance_ns(3_000 * NS_PER_S)
    assert sum(meter.try_acquire(okx()) for _ in range(500)) == 480


# --- refusals -----------------------------------------------------------------------------------


@pytest.mark.parametrize("dialect", [BINANCE, "BYBIT", "OKX", "KRAKEN", None])
def test_there_is_no_budget_for_binance_or_for_a_text(dialect: Any) -> None:
    with pytest.raises(ValueError, match="BYBIT, OKX, KRAKEN dialects only"):
        SubscribeBudget(dialect, ManualClock(START_UTC_NS))


def test_a_budget_refuses_a_control_of_another_dialect() -> None:
    meter, _ = budget(BYBIT)
    with pytest.raises(ValueError, match="dialect"):
        meter.try_acquire(okx())
    with pytest.raises(ValueError, match="dialect"):
        meter.try_acquire(StreamControl(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1))
    with pytest.raises(ValueError, match="dialect"):
        meter.try_acquire("tickers.BTCUSDT")  # type: ignore[arg-type]
