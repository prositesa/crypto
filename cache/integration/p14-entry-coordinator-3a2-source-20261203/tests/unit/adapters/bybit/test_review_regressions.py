"""Adversarial Bybit inputs missing from the saved MV7 reviewer campaign.

Cases are synthetic modifications of captured public answers, or exact injected-clock
boundaries. No venue is contacted. RV numbers refer to the saved rv-MV7/results.json.
"""

import asyncio
import copy
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.adapters.bybit.support import (
    START_UTC_NS,
    captured,
    compact,
    envelope,
    fault,
    payload,
    response,
    rig,
    ws_messages,
)
from trader.adapters.base.transport import (
    FaultPhase,
    FaultReason,
    HttpRequest,
    HttpResponse,
    RequestRefusedError,
)
from trader.adapters.base.transport.constants import MAX_DEADLINE_MS
from trader.adapters.bybit.budget import (
    IP_BAN_S,
    BudgetRefusal,
    Lane,
    RefusalReason,
    RequestBudget,
)
from trader.adapters.bybit.client import BybitReadClient
from trader.adapters.bybit.endpoints import (
    ORDERBOOK,
    SERVER_TIME,
    TICKERS,
    BybitCategory,
    OpenInterestInterval,
    ReadEndpoint,
    ResponseCap,
)
from trader.adapters.bybit.market_client import BybitMarketClient
from trader.adapters.bybit.outcomes import classify_bybit_read
from trader.adapters.bybit.parse_instruments import (
    ExclusionReason,
    admission,
    parse_instruments_page,
)
from trader.adapters.bybit.parse_market import (
    FundingRequest,
    KlineKind,
    KlineRequest,
    OpenInterestRequest,
    RecentTradeRequest,
    parse_funding_history,
    parse_kline_page,
    parse_open_interest,
    parse_recent_trades,
    parse_risk_limit,
    parse_tickers,
)
from trader.adapters.bybit.parsing import ParseFailure
from trader.adapters.bybit.settings import BybitReadSettings
from trader.adapters.bybit.stream_codec import (
    BybitTickerEvent,
    BybitTickerMerger,
    decode_frame,
)
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MalformedFrame, MarketRestError, MarketRestFault
from trader_domain.outcomes import OutcomeClass

LINEAR = BybitCategory.LINEAR
TIME_PATH = SERVER_TIME.path


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (10000, OutcomeClass.RETRYABLE_FAILURE),
        (10017, OutcomeClass.REJECTED),
        (10018, OutcomeClass.RATE_LIMITED),
        (10429, OutcomeClass.RATE_LIMITED),
    ],
)
def test_unsaved_doc_codes_keep_their_failure_class(code: int, expected: OutcomeClass) -> None:
    """RV02/03/03b/03c: provenance alone cannot pin what a response does."""
    answer = classify_bybit_read(http_status=200, ret_code=code)
    assert answer.outcome_class is expected
    assert not answer.data_trustworthy


@pytest.mark.parametrize("code", [0, 10001, 10017, 10018])
def test_429_overrides_even_a_success_or_rejection_ret_code(code: int) -> None:
    """RV27: HTTP status still holds the lane when a body supplies a competing code."""
    answer = classify_bybit_read(http_status=429, ret_code=code)
    assert answer.outcome_class is OutcomeClass.RATE_LIMITED
    assert not answer.data_trustworthy


@pytest.mark.parametrize(("status", "code"), [(429, 0), (200, 10018), (200, 10429)])
def test_each_rate_response_stops_the_next_send_until_exact_expiry(status: int, code: int) -> None:
    """RV01/02/03: check the effect on the next call, as well as the first error."""
    case = rig()
    case.transport.queue(TIME_PATH, response(envelope({}, ret_code=code), status=status))
    case.transport.on(TIME_PATH, captured("time.json"))

    async def call() -> None:
        with pytest.raises(MarketRestError) as first:
            await case.client.fetch_server_time()
        assert first.value.fault is MarketRestFault.THROTTLED
        case.clock.advance_ns(5 * NS_PER_S - 1)
        with pytest.raises(MarketRestError) as blocked:
            await case.client.fetch_server_time()
        assert blocked.value.fault is MarketRestFault.THROTTLED
        assert blocked.value.retry_after_ns == 1
        assert len(case.transport.requests) == 1
        case.clock.advance_ns(1)
        await case.client.fetch_server_time()
        assert len(case.transport.requests) == 2

    asyncio.run(call())


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (200, MarketRestFault.REJECTED),
        (403, MarketRestFault.BANNED),
        (429, MarketRestFault.THROTTLED),
    ],
)
def test_an_ip_ban_stops_another_client_and_origin_on_the_shared_pool(
    status: int, expected: MarketRestFault
) -> None:
    """Plan U-5 conservative branch: 10009 retains REGION/REJECTED and also stops the IP pool."""
    case = rig()
    other_settings = BybitReadSettings(rest_origin="https://alternate.example.invalid")
    other = BybitMarketClient(
        BybitReadClient(settings=other_settings, transport=case.transport, budget=case.budget),
        clock=case.clock,
    )
    case.transport.queue(TIME_PATH, response(envelope({}, ret_code=10009), status=status))
    case.transport.on(TIME_PATH, captured("time.json"))

    async def call() -> None:
        with pytest.raises(MarketRestError) as first:
            await case.client.fetch_server_time()
        assert first.value.fault is expected
        if status == 200:
            assert first.value.exchange_code == 10009
        assert case.budget.snapshot().ip_bans == 1
        case.clock.advance_ns(IP_BAN_S * NS_PER_S - 1)
        with pytest.raises(MarketRestError) as blocked:
            await other.fetch_server_time()
        assert blocked.value.fault is MarketRestFault.BANNED
        assert blocked.value.retry_after_ns == 1
        assert len(case.transport.requests) == 1
        case.clock.advance_ns(1)
        await other.fetch_server_time()
        assert len(case.transport.requests) == 2
        assert case.transport.requests[-1].origin == other_settings.rest_origin

    asyncio.run(call())


@pytest.mark.parametrize("status", [403, 429])
def test_an_overlong_retry_after_is_ignored_without_hiding_the_status_stop(status: int) -> None:
    """RV44: an unbounded decimal header must not dictate an enormous wait."""
    case = rig()
    case.transport.on(
        TIME_PATH, response(b"not JSON", status=status, headers=(("Retry-After", "9" * 10),))
    )
    with pytest.raises(MarketRestError) as caught:
        asyncio.run(case.client.fetch_server_time())
    seconds = IP_BAN_S if status == 403 else 5
    assert caught.value.retry_after_ns == seconds * NS_PER_S
    assert caught.value.asked_wait_s is None
    assert case.used() == 1


def test_a_locally_refused_transport_request_refunds_the_pool() -> None:
    """RV26: a seam refusal has no wire effect and must not leak a reservation."""
    case = rig()

    def refuse(_request: HttpRequest) -> HttpResponse:
        raise RequestRefusedError("SYNTHETIC local refusal")

    case.transport.on(TIME_PATH, refuse)
    with pytest.raises(MarketRestError) as caught:
        asyncio.run(case.client.fetch_server_time())
    assert caught.value.fault is MarketRestFault.REJECTED
    assert case.used() == 0


def test_a_malformed_transport_response_is_unreadable_and_stays_charged() -> None:
    """RV40: a protocol response failure is distinct from an unreachable server."""
    case = rig()
    case.transport.on(TIME_PATH, fault(FaultPhase.READ, FaultReason.MALFORMED_RESPONSE))
    with pytest.raises(MarketRestError) as caught:
        asyncio.run(case.client.fetch_server_time())
    assert caught.value.fault is MarketRestFault.UNREADABLE
    assert case.used() == 1


@pytest.mark.parametrize(
    ("endpoint", "params", "expected"),
    [
        (SERVER_TIME, (), 99),
        (ORDERBOOK, (("category", "linear"), ("symbol", "BTCUSDT"), ("limit", "1")), 99),
        (TICKERS, (("category", "linear"),), 233),
    ],
)
def test_the_request_uses_the_cap_of_its_actual_table_row(
    endpoint: ReadEndpoint, params: tuple[tuple[str, str], ...], expected: int
) -> None:
    """RV11/11b/30: prove the wire request, with non-default configured caps."""
    case = rig(max_response_bytes=99, bulk_max_response_bytes=233)
    case.transport.on(endpoint.path, response(envelope({})))
    asyncio.run(case.read_client.get(endpoint, params))
    assert case.transport.requests[0].max_response_bytes == expected


@pytest.mark.parametrize("field", ["connect_ms", "write_ms", "read_ms", "total_ms"])
def test_a_deadline_above_the_transport_limit_fails_at_configuration(field: str) -> None:
    overrides: dict[str, Any] = {field: MAX_DEADLINE_MS + 1}
    with pytest.raises(ValidationError):
        BybitReadSettings(**overrides)
    limits = BybitReadSettings(
        connect_ms=MAX_DEADLINE_MS,
        write_ms=MAX_DEADLINE_MS,
        read_ms=MAX_DEADLINE_MS,
        total_ms=MAX_DEADLINE_MS,
    )
    assert limits.deadlines().model_dump() == {
        "connect_ms": MAX_DEADLINE_MS,
        "write_ms": MAX_DEADLINE_MS,
        "read_ms": MAX_DEADLINE_MS,
        "total_ms": MAX_DEADLINE_MS,
    }


@pytest.mark.parametrize("path", ["/v4/market/time", "/v6/market/time"])
def test_an_endpoint_cannot_be_of_another_api_version(path: str) -> None:
    """RV29."""
    with pytest.raises(ValueError, match="V5 path"):
        ReadEndpoint("other", path, frozenset(), frozenset(), ResponseCap.TIME, "SYNTHETIC")


def test_an_endpoint_cannot_require_an_unlisted_parameter() -> None:
    """RV28."""
    with pytest.raises(ValueError, match="required parameter"):
        ReadEndpoint(
            "other", TIME_PATH, frozenset(), frozenset({"extra"}), ResponseCap.TIME, "SYNTHETIC"
        )


@pytest.mark.parametrize(("frame", "interval"), [(Timeframe.H1, "60"), (Timeframe.M15, "15")])
def test_hour_and_quarter_hour_requests_use_their_exact_venue_intervals(
    frame: Timeframe, interval: str
) -> None:
    """RV09/10: an invertible interval table can still request the wrong bars."""
    case = rig()
    case.transport.on(
        "/v5/market/kline",
        response(envelope({"category": "linear", "symbol": "BTCUSDT", "list": []})),
    )
    asyncio.run(case.client.fetch_klines("BTCUSDT", frame, 1))
    assert case.queries()[0]["interval"] == interval


def test_a_later_shorter_throttle_does_not_shorten_the_existing_hold() -> None:
    """RV12: two responses may complete in a different order from their requests."""
    case = rig()
    case.budget.record_throttle(100)
    case.clock.advance_ns(10 * NS_PER_S)
    case.budget.record_throttle(1)
    case.clock.advance_ns(90 * NS_PER_S - 1)
    with pytest.raises(BudgetRefusal) as blocked:
        case.budget.admit(Lane.DATA)
    assert blocked.value.retry_after_ns == 1
    case.clock.advance_ns(1)
    case.budget.admit(Lane.DATA)


def test_share_spending_is_shared_across_clients_and_mapped_to_budget_refused() -> None:
    """RV13 and the one-IP-pool contract across origins."""
    case = rig(ip_requests_per_window=2, product_share=0.5)
    other = BybitMarketClient(
        BybitReadClient(
            settings=BybitReadSettings(rest_origin="https://alternate.example.invalid"),
            transport=case.transport,
            budget=case.budget,
        ),
        clock=case.clock,
    )
    case.transport.on(TIME_PATH, captured("time.json"))
    asyncio.run(case.client.fetch_server_time())
    with pytest.raises(MarketRestError) as caught:
        asyncio.run(other.fetch_server_time())
    assert caught.value.fault is MarketRestFault.BUDGET_REFUSED
    assert caught.value.retry_after_ns == 5 * NS_PER_S
    assert len(case.transport.requests) == 1


def test_pool_relief_counts_the_oldest_protect_request_too() -> None:
    """RV38: all requests share the full pool, even when DATA has unused product share."""
    clock = ManualClock(start_utc_ns=START_UTC_NS)
    budget = RequestBudget(clock, requests_per_window=3, product_share=1.0)
    budget.admit(Lane.PROTECT)
    clock.advance_ns(NS_PER_S)
    budget.admit(Lane.DATA)
    budget.admit(Lane.PROTECT)
    with pytest.raises(BudgetRefusal) as blocked:
        budget.admit(Lane.DATA)
    assert (blocked.value.reason, blocked.value.retry_after_ns) == (
        RefusalReason.POOL_FULL,
        4 * NS_PER_S,
    )
    clock.advance_ns(4 * NS_PER_S)
    budget.admit(Lane.DATA)


def test_a_throttle_expiring_before_error_translation_does_not_leak_a_ticket() -> None:
    """RV39: time can advance between recording a hold and reporting the error."""

    class ExpiringClock(ManualClock):
        reads = 0

        def monotonic_ns(self) -> int:
            self.reads += 1
            if self.reads == 3:
                self.advance_ns(5 * NS_PER_S)
            return super().monotonic_ns()

    case = rig()
    clock = ExpiringClock(start_utc_ns=START_UTC_NS)
    budget = RequestBudget(clock)
    client = BybitMarketClient(
        BybitReadClient(settings=case.settings, transport=case.transport, budget=budget),
        clock=clock,
    )
    case.transport.on(TIME_PATH, response(envelope({}, ret_code=10006)))
    with pytest.raises(MarketRestError) as caught:
        asyncio.run(client.fetch_server_time())
    assert caught.value.fault is MarketRestFault.THROTTLED
    assert budget.snapshot().used_in_window == 0
    assert len(case.transport.requests) == 1


@pytest.mark.parametrize(("field", "value"), [("ip_ban_s", 900), ("ip_window_s", 10)])
def test_nondefault_budget_durations_reach_the_injected_budget(field: str, value: int) -> None:
    """RV31/31b: configuration is not merely accepted; its duration changes admission."""
    case = rig(**{field: value})
    if field == "ip_ban_s":
        case.budget.record_ip_ban(None)
        case.clock.advance_ns(900 * NS_PER_S - 1)
        with pytest.raises(BudgetRefusal):
            case.budget.admit(Lane.PROTECT)
        case.clock.advance_ns(1)
        case.budget.admit(Lane.PROTECT)
    else:
        assert case.budget.snapshot().window_s == 10
        for _ in range(300):
            case.budget.admit(Lane.DATA)
        case.clock.advance_ns(10 * NS_PER_S - 1)
        with pytest.raises(BudgetRefusal):
            case.budget.admit(Lane.DATA)
        case.clock.advance_ns(1)
        case.budget.admit(Lane.DATA)


def test_zero_instrument_page_limit_is_refused_before_send_or_charge() -> None:
    """RV41."""
    case = rig()
    with pytest.raises(MarketRestError) as caught:
        asyncio.run(case.client.fetch_instruments_page(limit=0))
    assert caught.value.fault is MarketRestFault.REJECTED
    assert case.transport.requests == []
    assert case.used() == 0


@pytest.mark.parametrize(
    ("name", "symbol_key"),
    [
        ("ws_tickers_btcusdt.json", "symbol"),
        ("ws_public_trade_btcusdt.json", "s"),
        ("ws_all_liquidation.json", "s"),
    ],
)
def test_each_nonbook_stream_rejects_a_row_of_another_symbol(name: str, symbol_key: str) -> None:
    """RV04/05/06."""
    message = copy.deepcopy(ws_messages(name)[0])
    row = message["data"] if isinstance(message["data"], dict) else message["data"][0]
    row[symbol_key] = "WRONGUSDT"
    event = decode_frame(compact(message))
    assert isinstance(event, MalformedFrame)
    assert event.stream == message["topic"]
    assert "wrong_symbol" in event.reason


def test_a_kline_stream_rejects_an_end_outside_the_topic_interval() -> None:
    """RV07."""
    message = copy.deepcopy(ws_messages("ws_kline_1_btcusdt.json")[0])
    message["data"][0]["end"] += 1
    event = decode_frame(compact(message))
    assert isinstance(event, MalformedFrame)
    assert "not_the_interval_end" in event.reason


def test_a_new_ticker_snapshot_drops_values_omitted_from_the_new_snapshot() -> None:
    """RV08: a snapshot is a replacement, unlike a delta."""
    merger = BybitTickerMerger()
    message = copy.deepcopy(ws_messages("ws_tickers_btcusdt.json")[0])
    first = decode_frame(compact(message))
    assert isinstance(first, BybitTickerEvent)
    before = merger.apply(first)
    assert before is not None
    assert before.mark_price is not None
    message["data"] = {"symbol": "BTCUSDT", "lastPrice": "123"}
    new = decode_frame(compact(message))
    assert isinstance(new, BybitTickerEvent)
    after = merger.apply(new)
    assert after is not None
    assert after.last_price == Decimal(123)
    assert after.mark_price is None
    assert after.funding_rate is None


def test_a_ticker_frame_of_unknown_type_is_malformed_not_a_delta() -> None:
    """RV34."""
    message = copy.deepcopy(ws_messages("ws_tickers_btcusdt.json")[0])
    message["type"] = "patch"
    assert isinstance(decode_frame(compact(message)), MalformedFrame)


def _page(kind: str, answer: Any, *, limit: int = 200) -> object:
    if kind == "funding":
        return parse_funding_history(answer, request=FundingRequest(LINEAR, "BTCUSDT", limit))
    if kind == "open_interest":
        return parse_open_interest(
            answer, request=OpenInterestRequest(LINEAR, "BTCUSDT", OpenInterestInterval.MIN5, limit)
        )
    if kind == "trades":
        return parse_recent_trades(answer, request=RecentTradeRequest(LINEAR, "BTCUSDT", limit))
    return parse_kline_page(
        answer,
        request=KlineRequest(KlineKind.TRADE, LINEAR, "BTCUSDT", Timeframe.M1, limit),
        fetched_utc_ns=START_UTC_NS,
    )


PAGES = [
    ("funding", "funding_history_btcusdt_l10.json"),
    ("open_interest", "open_interest_btcusdt_5min_l5.json"),
    ("trades", "recent_trade_btcusdt_l20.json"),
    ("klines", "kline_btcusdt_1m_l10.json"),
]


@pytest.mark.parametrize(("kind", "name"), PAGES)
def test_each_history_page_rejects_a_wrong_category(kind: str, name: str) -> None:
    """RV33 and sibling category boundaries."""
    answer = copy.deepcopy(payload(name))
    answer["result"]["category"] = "spot"
    with pytest.raises(ParseFailure, match="wrong_category"):
        _page(kind, answer)


@pytest.mark.parametrize(("kind", "name"), PAGES)
def test_history_row_count_never_exceeds_the_requested_limit(kind: str, name: str) -> None:
    """RV20/21 and the same strict boundary of open-interest and kline reads."""
    with pytest.raises(ParseFailure, match="more_rows_than_asked"):
        _page(kind, payload(name), limit=1)


@pytest.mark.parametrize(("kind", "name"), PAGES)
def test_history_reversed_in_venue_order_is_rejected_whole(kind: str, name: str) -> None:
    """RV15/17/19: silently reordering data would conceal upstream corruption."""
    answer = copy.deepcopy(payload(name))
    answer["result"]["list"].reverse()
    with pytest.raises(ParseFailure, match="not_newest_first"):
        _page(kind, answer)


@pytest.mark.parametrize(("kind", "name"), PAGES)
def test_history_of_another_symbol_is_rejected_whole(kind: str, name: str) -> None:
    """RV16/18 and sibling symbol boundaries."""
    answer = copy.deepcopy(payload(name))
    if kind in {"funding", "trades"}:
        answer["result"]["list"][0]["symbol"] = "ETHUSDT"
    else:
        answer["result"]["symbol"] = "ETHUSDT"
    with pytest.raises(ParseFailure, match="wrong_symbol"):
        _page(kind, answer)


def test_equal_kline_starts_are_duplicate_data_not_an_ordered_page() -> None:
    """RV49."""
    answer = copy.deepcopy(payload("kline_btcusdt_1m_l10.json"))
    answer["result"]["list"][1] = copy.deepcopy(answer["result"]["list"][0])
    with pytest.raises(ParseFailure, match="not_newest_first"):
        _page("klines", answer)


def test_bulk_tickers_reject_a_wrong_category_and_duplicate_symbols() -> None:
    """RV14/50."""
    wrong = copy.deepcopy(payload("tickers_linear_btcusdt.json"))
    wrong["result"]["category"] = "spot"
    with pytest.raises(ParseFailure, match="wrong_category"):
        parse_tickers(wrong, category=LINEAR, fetched_utc_ns=START_UTC_NS)
    duplicated = copy.deepcopy(payload("tickers_linear_btcusdt.json"))
    duplicated["result"]["list"] *= 2
    with pytest.raises(ParseFailure, match="duplicate_symbol"):
        parse_tickers(duplicated, category=LINEAR, fetched_utc_ns=START_UTC_NS)


def test_daily_ticker_high_and_low_are_not_interchanged() -> None:
    """RV46 (the saved probe's label says bid/ask; the actual edit swaps daily high/low)."""
    answer = copy.deepcopy(payload("tickers_linear_btcusdt.json"))
    row = answer["result"]["list"][0]
    row["highPrice24h"], row["lowPrice24h"] = "120", "80"
    ticker = parse_tickers(answer, category=LINEAR, fetched_utc_ns=START_UTC_NS).tickers[0]
    assert (ticker.high_price_24h, ticker.low_price_24h) == (Decimal(120), Decimal(80))


@pytest.mark.parametrize("change", ["settle", "contract", "nonascii", "empty_display"])
def test_instrument_admission_and_display_name_boundaries(change: str) -> None:
    """RV22/23/48 plus the plan's non-ASCII named-refusal requirement."""
    answer = copy.deepcopy(payload("instruments_linear_all_selected.json"))
    row = next(row for row in answer["result"]["list"] if row["symbol"] == "BTCUSDT")
    answer["result"]["list"] = [row]
    if change == "settle":
        row["settleCoin"] = "USDC"
        expected = ExclusionReason.NOT_USDT
    elif change == "contract":
        row["contractType"] = "NotYetKnown"
        expected = ExclusionReason.UNKNOWN_CONTRACT_TYPE
    elif change == "nonascii":
        row["symbol"] = "币USDT"
        expected = ExclusionReason.NON_ASCII_SYMBOL
    else:
        row["displayName"] = ""
        expected = None
    result = parse_instruments_page(answer, category=LINEAR, as_of_utc_ns=START_UTC_NS)
    if expected is not None:
        assert admission(row, LINEAR) is expected
        assert result.instruments == ()
        assert result.skipped_symbols == ()
        assert [(item.symbol, item.reason) for item in result.excluded] == [
            (row["symbol"], expected)
        ]
    else:
        assert result.instruments[0].display_name == "BTCUSDT"


@pytest.mark.parametrize("change", ["empty", "below_one"])
def test_a_risk_limit_table_needs_a_tier_and_at_least_one_times_leverage(change: str) -> None:
    """RV25/43: refuse the partial table rather than inventing leverage or tiers."""
    answer = copy.deepcopy(payload("risk_limit_btcusdt.json"))
    if change == "empty":
        answer["result"]["list"] = []
        reason = "no_tier"
    else:
        answer["result"]["list"][0]["maxLeverage"] = "0.99"
        reason = "below_one"
    with pytest.raises(ParseFailure, match=reason):
        parse_risk_limit(
            answer,
            category=LINEAR,
            symbol="BTCUSDT",
            segment=ContractVenue.BYBIT_LINEAR,
            as_of_utc_ns=START_UTC_NS,
        )
