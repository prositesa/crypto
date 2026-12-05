"""The COIN-M reads (BX-ACC-01, BX-DC-13): ``/dapi/v1/openOrders`` and ``/dapi/v1/positionRisk``.

Position mode is shared between USD-M and COIN-M and so are the IP weight pool and the order pool
(binance.md fact 9), which is why the preflight reads the COIN-M side. This file proves what is
specific to that read: the two endpoint rows, the parsers (hedge-mode rows, malformed answers), the
requests on the wire (host, order, signature), ONE weight pool for both hosts, every refusal, the
host allow-list and GET-only rules including the new host, and that no secret reaches a text.

The bodies are SYNTHETIC (``fixtures.coin_m_position_row`` and ``coin_m_order_row``, keys after
Binance's own connector models). No agent has a key: no answer of the real COIN-M host was ever
seen, so these tests prove the code against the documented shape and nothing about the exchange.
"""

import asyncio
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, cast

import pytest
from pydantic import ValidationError

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.fake_exchange import Fault, Reply, error_reply, json_reply
from tests.unit.binance_read.rig import (
    API_KEY,
    COIN_M_ORDERS_PATH,
    COIN_M_POSITION_PATH,
    COIN_M_SIGNED_PATHS,
    SCRIPTED_COIN_M_ORIGIN,
    SCRIPTED_ORIGIN,
    LoopbackRig,
    ScriptedRig,
    run_loopback,
    scripted_rig,
)
from tests.unit.binance_read.scripted import fault, header_names, query_of, response
from tests.unit.binance_read.test_outcome_classes import FAULT_CASES, HTTP_CASES
from tests.unit.binance_read.test_secret_hygiene import (
    exception_texts,
    leaks,
    private_key_forms,
    signatures_seen,
)
from trader.adapters.base import (
    COIN_M_METHODS,
    CoinMSource,
    ExchangeAdapter,
    ReadOnlyAdapterView,
    public_surface,
)
from trader.adapters.base.transport import (
    FaultPhase,
    HttpMethod,
    HttpRequest,
    HttpResponse,
    PatternScrubber,
    RequestRefusedError,
    TransportSettings,
)
from trader.adapters.base.transport.wire import prepare_request
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings
from trader.adapters.binance.endpoints import (
    COIN_M_OPEN_ORDERS,
    COIN_M_POSITION_RISK,
    READ_ENDPOINTS,
    EvidenceTag,
    HostKind,
)
from trader.adapters.binance.parse_coin_m import parse_coin_m_orders, parse_coin_m_positions
from trader.adapters.binance.parsing import ParseContext, ParseFailure, decode_json
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import CoinMHoldings, PositionSide
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

AS_OF_NS = fixtures.SYNTHETIC_TIME_MS * NS_PER_MS
CANARY = "CANARY-7f3a9c1e5b2d4086"
COIN_M_WEIGHT = 40 + 5
"""openOrders without a symbol (40) and positionRisk (5, measured)."""
PRODUCTION_COIN_M = "https://dapi.binance.com"
PRODUCTION_FUTURES = "https://fapi.binance.com"


def decoded(body: object) -> object:
    """``body`` as the adapter sees it: encoded as JSON and decoded with Decimal numbers."""
    return decode_json(fixtures.encode(body))


def positions_of(body: object) -> Any:
    """Parse a ``positionRisk`` body the way the adapter does."""
    return parse_coin_m_positions(decoded(body), ParseContext(as_of_utc_ns=AS_OF_NS))


def orders_of(body: object) -> Any:
    """Parse an ``openOrders`` body the way the adapter does."""
    return parse_coin_m_orders(decoded(body), ParseContext(as_of_utc_ns=AS_OF_NS))


async def primed(rig: ScriptedRig, **overrides: Any) -> BinanceAdapter:
    """An adapter with a usable clock offset and an empty request log."""
    adapter = rig.adapter(**overrides)
    await adapter.server_time_offset()
    rig.transport.requests.clear()
    return adapter


def script(
    rig: ScriptedRig, orders: Sequence[object] = (), positions: Sequence[object] | None = None
) -> None:
    """Script both COIN-M paths (default: no order and one flat row)."""
    rig.transport.on(COIN_M_ORDERS_PATH, response(list(orders)))
    rig.transport.on(
        COIN_M_POSITION_PATH,
        response([fixtures.coin_m_position_row()] if positions is None else positions),
    )


def weight(adapter: BinanceAdapter) -> int:
    """The weight charged to the pool in the current window, as the COIN-M host sees it."""
    return adapter.budget_snapshots()[HostKind.COIN_M].own_in_window


# --- the endpoint rows --------------------------------------------------------------------------


def test_the_rows_are_signed_gets_on_the_coin_m_host_with_the_documented_weights() -> None:
    assert COIN_M_POSITION_RISK.path == COIN_M_POSITION_PATH == "/dapi/v1/positionRisk"
    assert COIN_M_OPEN_ORDERS.path == COIN_M_ORDERS_PATH == "/dapi/v1/openOrders"
    for row in (COIN_M_POSITION_RISK, COIN_M_OPEN_ORDERS):
        assert row.host is HostKind.COIN_M
        assert row.signed
        assert row.weight_header_reliable
        assert READ_ENDPOINTS[row.name] is row
        assert "dapi.binance.com" not in row.source  # a host is configuration, never in a row
    assert COIN_M_POSITION_RISK.weight(symbol_given=False) == 5  # measured, not the 1 of the docs
    assert COIN_M_OPEN_ORDERS.weight(symbol_given=True) == 1
    assert COIN_M_OPEN_ORDERS.weight(symbol_given=False) == 40
    for path in COIN_M_SIGNED_PATHS:  # typed again in the fixtures, independently of the table
        assert fixtures.DOCUMENTED_WEIGHTS[path] in {(5, 5), (1, 40)}
    assert fixtures.DOCUMENTED_WEIGHTS[COIN_M_ORDERS_PATH] == (1, 40)
    assert fixtures.DOCUMENTED_WEIGHTS[COIN_M_POSITION_PATH] == (5, 5)


def test_the_evidence_is_stated_the_way_it_was_found() -> None:
    """positionRisk: read in the connector (CONN). openOrders: an omitted symbol is implied (RV)."""
    assert COIN_M_POSITION_RISK.evidence is EvidenceTag.CONNECTOR
    assert COIN_M_OPEN_ORDERS.evidence is EvidenceTag.REQUIRES_VERIFICATION
    assert "implied, not stated" in COIN_M_OPEN_ORDERS.source


def test_only_the_two_coin_m_rows_live_on_the_coin_m_host_and_they_are_the_dapi_paths() -> None:
    on_host = sorted(e.path for e in READ_ENDPOINTS.values() if e.host is HostKind.COIN_M)
    assert on_host == sorted(COIN_M_SIGNED_PATHS)
    assert {e.path for e in READ_ENDPOINTS.values() if e.path.startswith("/dapi/")} == set(on_host)


def test_the_coin_m_read_is_an_extra_of_the_adapter_not_of_the_venue_neutral_protocol() -> None:
    """COIN-M is a Binance product: the optional ``CoinMSource``, not an ``ExchangeAdapter``."""
    assert COIN_M_METHODS == ("coin_m_holdings",)
    adapter = scripted_rig().adapter()
    assert isinstance(adapter, CoinMSource)
    assert "coin_m_holdings" in public_surface(BinanceAdapter)


# --- the parsers --------------------------------------------------------------------------------


def test_a_flat_account_is_zero_rows_and_no_order_or_not_a_single_row() -> None:
    flat = [fixtures.coin_m_position_row(), fixtures.coin_m_position_row("ETHUSD_PERP")]
    parsed = positions_of(flat)
    assert [(p.symbol, p.position_side, p.position_amount) for p in parsed] == [
        ("BTCUSD_PERP", PositionSide.BOTH, Decimal(0)),
        ("ETHUSD_PERP", PositionSide.BOTH, Decimal(0)),
    ]
    assert not any(p.is_open for p in parsed)
    assert positions_of([]) == ()
    assert orders_of([]) == ()


@pytest.mark.parametrize("zero", ["0", "0.0", "0.00000000", "-0", "+0", "0E-8", ".0"])
def test_every_way_the_exchange_may_write_zero_is_a_flat_row(zero: str) -> None:
    (row,) = positions_of([fixtures.coin_m_position_row(amount=zero)])
    assert row.position_amount == 0
    assert not row.is_open


@pytest.mark.parametrize("amount", ["3", "-3", "0.0000001", "1E-8", "-0.5", "100000"])
def test_any_other_quantity_is_a_position(amount: str) -> None:
    (row,) = positions_of([fixtures.coin_m_position_row(amount=amount)])
    assert row.position_amount == Decimal(amount)
    assert row.is_open


def test_a_quantity_that_arrives_as_a_json_number_is_still_a_decimal() -> None:
    rows = [
        fixtures.coin_m_position_row(amount=2),
        fixtures.coin_m_position_row("ETHUSD_PERP", amount=1.5),
    ]
    first, second = positions_of(rows)
    assert (first.position_amount, second.position_amount) == (Decimal(2), Decimal("1.5"))
    assert type(first.position_amount) is Decimal
    assert type(second.position_amount) is Decimal


def test_a_one_way_account_has_both_rows_only() -> None:
    rows = [
        fixtures.coin_m_position_row("BTCUSD_PERP", "-4", "BOTH"),
        fixtures.coin_m_position_row("ETHUSD_PERP", "0", "BOTH"),
    ]
    holdings = CoinMHoldings(positions=positions_of(rows), working_orders=(), as_of_utc_ns=AS_OF_NS)
    assert [p.symbol for p in holdings.held_positions] == ["BTCUSD_PERP"]
    assert not holdings.is_flat


def test_hedge_mode_rows_are_judged_one_by_one_by_their_own_quantity() -> None:
    """BOTH, LONG and SHORT rows per symbol (the page): flat BOTH and LONG do not hide the SHORT."""
    rows = [
        fixtures.coin_m_position_row("BTCUSD_PERP", "0", "BOTH"),
        fixtures.coin_m_position_row("BTCUSD_PERP", "0", "LONG"),
        fixtures.coin_m_position_row("BTCUSD_PERP", "-2", "SHORT"),
        fixtures.coin_m_position_row("ETHUSD_PERP", "0", "BOTH"),
        fixtures.coin_m_position_row("ETHUSD_PERP", "0", "LONG"),
        fixtures.coin_m_position_row("ETHUSD_PERP", "0", "SHORT"),
    ]
    holdings = CoinMHoldings(positions=positions_of(rows), working_orders=(), as_of_utc_ns=AS_OF_NS)
    assert len(holdings.positions) == 6
    (held,) = holdings.held_positions
    assert (held.symbol, held.position_side, held.position_amount) == (
        "BTCUSD_PERP",
        PositionSide.SHORT,
        Decimal(-2),
    )
    assert not holdings.is_flat


def test_a_hedge_mode_account_with_every_row_flat_is_flat() -> None:
    rows = [
        fixtures.coin_m_position_row(symbol, "0", side)
        for symbol in ("BTCUSD_PERP", "ETHUSD_260925")
        for side in ("BOTH", "LONG", "SHORT")
    ]
    holdings = CoinMHoldings(positions=positions_of(rows), working_orders=(), as_of_utc_ns=AS_OF_NS)
    assert holdings.held_positions == ()
    assert holdings.is_flat


def test_a_repeated_row_cannot_hide_a_position() -> None:
    rows = [
        fixtures.coin_m_position_row("BTCUSD_PERP", "0"),
        fixtures.coin_m_position_row("BTCUSD_PERP", "1"),
    ]
    parsed = positions_of(rows)  # not refused: every row with a quantity counts
    assert [p.is_open for p in parsed] == [False, True]


def test_an_order_row_is_a_working_order_whatever_its_other_fields_say() -> None:
    rows = [
        fixtures.coin_m_order_row("BTCUSD_PERP", 3001),
        fixtures.coin_m_order_row("BTCUSD_PERP", 3002, status="FILLED", executedQty="1"),
        fixtures.coin_m_order_row("ETHUSD_PERP", 3003, type="STOP_MARKET", reduceOnly=True),
    ]
    parsed = orders_of(rows)
    assert [(o.symbol, o.order_id) for o in parsed] == [
        ("BTCUSD_PERP", 3001),
        ("BTCUSD_PERP", 3002),
        ("ETHUSD_PERP", 3003),
    ]


def test_an_order_id_is_optional_information_but_the_symbol_is_not() -> None:
    row = fixtures.coin_m_order_row()
    del row["orderId"]
    (parsed,) = orders_of([row])
    assert parsed.order_id is None
    assert parsed.symbol == "BTCUSD_PERP"


def test_fields_this_code_does_not_know_are_tolerated_and_a_new_side_value_is_noted() -> None:
    ctx = ParseContext(as_of_utc_ns=AS_OF_NS)
    row = fixtures.coin_m_position_row("BTCUSD_PERP", "5", "SIDEWAYS", brandNew={"a": [1]})
    (parsed,) = parse_coin_m_positions(decoded([row]), ctx)
    assert parsed.position_side is PositionSide.UNKNOWN
    assert parsed.is_open  # the quantity decides, not the side
    assert [(item.field, item.value) for item in ctx.unknown] == [
        ("coinM.positionSide", "SIDEWAYS")
    ]


POSITION_MALFORMED: list[tuple[str, Any]] = [
    ("an object", {}),
    ("an error body", {"code": -2015, "msg": "x"}),
    ("text", "[]"),
    ("null", None),
    ("a number", 5),
    ("a row that is null", [None]),
    ("a row that is a number", [5]),
    ("a row that is text", ["BTCUSD_PERP"]),
    ("a row that is a list", [[]]),
    ("an empty row", [{}]),
    ("no quantity", [{"symbol": "BTCUSD_PERP", "positionSide": "BOTH"}]),
    ("no symbol", [{"positionAmt": "1", "positionSide": "BOTH"}]),
    ("a null quantity", [fixtures.coin_m_position_row(positionAmt=None)]),
    ("an empty quantity", [fixtures.coin_m_position_row(amount="")]),
    ("a quantity that is a word", [fixtures.coin_m_position_row(amount="many")]),
    ("a quantity with a comma", [fixtures.coin_m_position_row(amount="1,5")]),
    ("a quantity NaN", [fixtures.coin_m_position_row(amount="NaN")]),
    ("a quantity Infinity", [fixtures.coin_m_position_row(amount="Infinity")]),
    ("a quantity that is true", [fixtures.coin_m_position_row(amount=True)]),
    ("a quantity that is a list", [fixtures.coin_m_position_row(amount=[1])]),
    ("a quantity of fifty digits", [fixtures.coin_m_position_row(amount="1" * 50)]),
    ("a lower-case symbol", [fixtures.coin_m_position_row("btcusd_perp", "1")]),
    ("an empty symbol", [fixtures.coin_m_position_row("", "1")]),
    ("a symbol with a space", [fixtures.coin_m_position_row("BTC USD", "1")]),
    ("a numeric symbol", [{**fixtures.coin_m_position_row(), "symbol": 7}]),
    ("a numeric side", [fixtures.coin_m_position_row(side=3)]),
    (
        "one bad row among good ones",
        [
            fixtures.coin_m_position_row("BTCUSD_PERP", "0"),
            fixtures.coin_m_position_row("ETHUSD_PERP", amount="x"),
        ],
    ),
]


@pytest.mark.parametrize(
    "raw", [case[1] for case in POSITION_MALFORMED], ids=[case[0] for case in POSITION_MALFORMED]
)
def test_a_position_answer_of_another_shape_is_a_parse_failure_never_a_flat_account(
    raw: Any,
) -> None:
    with pytest.raises(ParseFailure):
        positions_of(raw)


ORDER_MALFORMED: list[tuple[str, Any]] = [
    ("an object", {}),
    ("an error body", {"code": -2015, "msg": "x"}),
    ("text", "[]"),
    ("null", None),
    ("a number", 0),
    ("a row that is null", [None]),
    ("a row that is a number", [1]),
    ("a row that is text", ["x"]),
    ("an empty row", [{}]),
    ("no symbol", [{"orderId": 5}]),
    ("an empty symbol", [fixtures.coin_m_order_row("")]),
    ("a lower-case symbol", [fixtures.coin_m_order_row("btcusd_perp")]),
    ("a numeric symbol", [{**fixtures.coin_m_order_row(), "symbol": 1}]),
    ("an order id that is text", [fixtures.coin_m_order_row(orderId="abc")]),
    ("an order id of zero", [fixtures.coin_m_order_row(orderId=0)]),
    ("an order id that is true", [fixtures.coin_m_order_row(orderId=True)]),
    ("one bad row among good ones", [fixtures.coin_m_order_row(), {"symbol": ""}]),
]


@pytest.mark.parametrize(
    "raw", [case[1] for case in ORDER_MALFORMED], ids=[case[0] for case in ORDER_MALFORMED]
)
def test_an_order_answer_of_another_shape_is_a_parse_failure_never_no_orders(raw: Any) -> None:
    with pytest.raises(ParseFailure):
        orders_of(raw)


def test_a_parse_failure_names_a_place_and_never_a_value() -> None:
    with pytest.raises(ParseFailure) as raised:
        positions_of([fixtures.coin_m_position_row(amount=CANARY)])
    text = f"{raised.value} {raised.value.location} {raised.value.reason}"
    assert CANARY not in text
    assert "coinMPositionRisk[0]" in text


# --- the request on the wire --------------------------------------------------------------------


def test_the_read_is_two_signed_gets_on_the_coin_m_host_orders_first_without_a_symbol() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        script(rig)
        holdings = await adapter.coin_m_holdings()
        assert holdings.is_flat
        assert rig.transport.paths() == [COIN_M_ORDERS_PATH, COIN_M_POSITION_PATH]
        for request in rig.transport.requests:
            assert isinstance(request, HttpRequest)
            assert request.origin == SCRIPTED_COIN_M_ORIGIN
            assert request.origin != SCRIPTED_ORIGIN
            assert request.method is HttpMethod.GET
            assert [name for name, _ in request.query] == ["recvWindow", "timestamp", "signature"]
            assert "x-mbx-apikey" in header_names(request)
            assert query_of(request)["recvWindow"] == "5000"
        assert holdings.as_of_utc_ns > 0

    asyncio.run(scenario())


def test_the_signed_timestamp_is_the_corrected_exchange_time_on_the_coin_m_host_too() -> None:
    async def scenario() -> None:
        rig = scripted_rig(server_offset_ms=250)
        adapter = await primed(rig)
        script(rig)
        await adapter.coin_m_holdings()
        sent_times = rig.transport.sent_at_utc_ns[-2:]  # the log of the clock probes stays
        for request, sent_ns in zip(rig.transport.requests, sent_times, strict=True):
            sent_ms = sent_ns // NS_PER_MS
            assert abs(int(query_of(request)["timestamp"]) - (sent_ms + 250)) <= 15

    asyncio.run(scenario())


def test_the_two_answers_become_one_holdings_value() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        script(
            rig,
            orders=[fixtures.coin_m_order_row("ETHUSD_PERP", 7)],
            positions=[
                fixtures.coin_m_position_row("BTCUSD_PERP", "0", "LONG"),
                fixtures.coin_m_position_row("BTCUSD_PERP", "-3", "SHORT"),
            ],
        )
        holdings = await adapter.coin_m_holdings()
        assert [(o.symbol, o.order_id) for o in holdings.working_orders] == [("ETHUSD_PERP", 7)]
        assert [(p.symbol, p.position_side) for p in holdings.held_positions] == [
            ("BTCUSD_PERP", PositionSide.SHORT)
        ]
        assert not holdings.is_flat
        assert adapter.read_diagnostics()["coin_m_holdings"] == ()

    asyncio.run(scenario())


def test_a_side_value_nobody_knows_is_a_diagnostic_of_this_read() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        script(rig, positions=[fixtures.coin_m_position_row(side="SIDEWAYS")])
        await adapter.coin_m_holdings()
        notes = adapter.read_diagnostics()["coin_m_holdings"]
        assert [(n.field, n.value) for n in notes] == [("coinM.positionSide", "SIDEWAYS")]

    asyncio.run(scenario())


# --- one weight pool for both hosts -------------------------------------------------------------


def test_the_read_costs_forty_five_and_both_hosts_show_the_same_pool() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        script(rig)
        before = weight(adapter)  # the clock probes of the priming are in the window already
        await adapter.coin_m_holdings()
        snapshots = adapter.budget_snapshots()
        assert snapshots[HostKind.COIN_M].own_in_window - before == COIN_M_WEIGHT
        assert snapshots[HostKind.FUTURES].own_in_window - before == COIN_M_WEIGHT  # same window
        assert snapshots[HostKind.COIN_M] == snapshots[HostKind.FUTURES]
        assert snapshots[HostKind.SPOT].own_in_window == 0  # the spot host has its own pool

    asyncio.run(scenario())


def test_a_futures_read_and_a_coin_m_read_are_charged_to_the_same_window() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        script(rig)
        rig.transport.on("/fapi/v1/accountConfig", response(fixtures.account_config_body()))
        before = weight(adapter)
        await adapter.account_config()  # 5 on the futures host
        await adapter.coin_m_holdings()  # 45 on the COIN-M host
        await adapter.account_config()  # 5 on the futures host
        assert weight(adapter) - before == 5 + COIN_M_WEIGHT + 5
        snapshots = adapter.budget_snapshots()
        assert snapshots[HostKind.FUTURES].own_in_window == weight(adapter)

    asyncio.run(scenario())


def test_futures_weight_spent_first_makes_the_coin_m_read_hit_the_shared_cap() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        # the cap of the non-PROTECT lanes is 100 x 0.5 = 50 for BOTH hosts together
        adapter = await primed(rig, ip_weight_limit_per_minute=100, ip_weight_fraction=0.5)
        script(rig)
        rig.transport.on("/fapi/v1/positionSide/dual", response({"dualSidePosition": False}))
        await adapter.position_mode()  # 30 on the futures host (plus the 3 clock probes)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.coin_m_holdings()  # 40 more would make 73 > 50
        assert raised.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert raised.value.outcome.rule == "local:weight_cap"
        assert raised.value.operation == "coin_m_open_orders"
        assert rig.transport.paths() == ["/fapi/v1/positionSide/dual"]  # nothing went to dapi

    asyncio.run(scenario())


def test_coin_m_weight_spent_first_makes_the_next_futures_read_hit_the_shared_cap() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig, ip_weight_limit_per_minute=100, ip_weight_fraction=0.5)
        script(rig)
        rig.transport.on("/fapi/v1/positionSide/dual", response({"dualSidePosition": False}))
        await adapter.coin_m_holdings()  # 45 of the 50 (plus the 3 clock probes)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.position_mode()  # 30 more: 78 > 50
        assert raised.value.outcome.rule == "local:weight_cap"
        assert rig.transport.paths() == [COIN_M_ORDERS_PATH, COIN_M_POSITION_PATH]

    asyncio.run(scenario())


def test_the_used_weight_counter_of_the_coin_m_host_is_the_counter_of_the_pool() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        header = "X-MBX-USED-WEIGHT-1M"
        rig.transport.on(COIN_M_ORDERS_PATH, response([], headers=((header, "700"),)))
        rig.transport.on(
            COIN_M_POSITION_PATH,
            response([fixtures.coin_m_position_row()], headers=((header, "701"),)),
        )
        await adapter.coin_m_holdings()
        snapshots = adapter.budget_snapshots()
        assert snapshots[HostKind.FUTURES].observed_used == 701
        assert snapshots[HostKind.COIN_M].observed_used == 701
        assert snapshots[HostKind.SPOT].observed_used is None

    asyncio.run(scenario())


def test_a_429_from_the_coin_m_host_blocks_the_futures_reads_locally() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            COIN_M_ORDERS_PATH,
            response(fixtures.error_body(-1003), status=429, headers=(("Retry-After", "30"),)),
        )
        with pytest.raises(ExchangeReadError) as first:
            await adapter.coin_m_holdings()
        assert first.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert first.value.outcome.retry_after_s == 30
        sent = len(rig.transport.requests)
        with pytest.raises(ExchangeReadError) as second:
            await adapter.account_config()  # a futures read, refused before it is sent
        assert second.value.outcome.rule == "local:throttle_active"
        assert len(rig.transport.requests) == sent
        assert adapter.budget_snapshots()[HostKind.FUTURES].throttled_until_mono_ns is not None

    asyncio.run(scenario())


def test_a_418_from_the_coin_m_host_bans_every_host() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            COIN_M_ORDERS_PATH,
            response(fixtures.error_body(-1003), status=418, headers=(("Retry-After", "300"),)),
        )
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.coin_m_holdings()
        assert raised.value.outcome.stop_all_requests
        snapshots = adapter.budget_snapshots()
        for host in HostKind:
            assert snapshots[host].banned_until_mono_ns is not None, host

    asyncio.run(scenario())


def test_a_418_from_the_futures_host_bans_the_coin_m_host_too() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            "/fapi/v1/accountConfig",
            response(fixtures.error_body(-1003), status=418, headers=(("Retry-After", "300"),)),
        )
        with pytest.raises(ExchangeReadError):
            await adapter.account_config()
        script(rig)
        sent = len(rig.transport.requests)
        with pytest.raises(ExchangeReadError) as refused:
            await adapter.coin_m_holdings()
        assert refused.value.outcome.rule == "local:ban_active"
        assert len(rig.transport.requests) == sent

    asyncio.run(scenario())


def test_a_connect_fault_gives_the_weight_back_and_the_second_call_is_not_made() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        before = weight(adapter)
        rig.transport.on(COIN_M_ORDERS_PATH, fault(FaultPhase.CONNECT))
        with pytest.raises(ExchangeReadError):
            await adapter.coin_m_holdings()
        assert weight(adapter) == before
        assert rig.transport.paths() == [COIN_M_ORDERS_PATH]

    asyncio.run(scenario())


# --- every outcome class, for both calls --------------------------------------------------------


def read_error(first: Any, second: Any = None) -> ExchangeReadError:
    """Run the COIN-M read with the given answers and return the error it raises."""

    async def scenario() -> ExchangeReadError:
        rig = scripted_rig()
        adapter = await primed(rig)
        script(rig)
        rig.transport.on(COIN_M_ORDERS_PATH, first)
        if second is not None:
            rig.transport.on(COIN_M_POSITION_PATH, second)
        try:
            await adapter.coin_m_holdings()
        except ExchangeReadError as error:
            return error
        raise AssertionError("the read returned data")

    return asyncio.run(scenario())


@pytest.mark.parametrize(
    ("answer", "expected"),
    [(case[1], case[2]) for case in HTTP_CASES],
    ids=[case[0] for case in HTTP_CASES],
)
def test_every_http_answer_has_the_documented_class_for_the_orders_call(
    answer: HttpResponse, expected: OutcomeClass
) -> None:
    error = read_error(answer)
    assert error.outcome.outcome_class is expected
    assert not error.outcome.data_trustworthy
    assert error.operation == "coin_m_open_orders"


@pytest.mark.parametrize(
    ("answer", "expected"),
    [(case[1], case[2]) for case in HTTP_CASES],
    ids=[case[0] for case in HTTP_CASES],
)
def test_every_http_answer_has_the_documented_class_for_the_positions_call_too(
    answer: HttpResponse, expected: OutcomeClass
) -> None:
    error = read_error(response([]), answer)
    assert error.outcome.outcome_class is expected
    assert error.operation == "coin_m_position_risk"  # and the orders it did read are not returned


@pytest.mark.parametrize(("phase", "reason", "expected"), FAULT_CASES)
def test_a_transport_fault_is_classed_by_the_phase_it_reached_for_this_read_too(
    phase: FaultPhase, reason: Any, expected: OutcomeClass
) -> None:
    assert read_error(fault(phase, reason)).outcome.outcome_class is expected


@pytest.mark.parametrize("code", [-1002, -1022, -2014, -2015])
def test_a_key_refusal_stops_after_the_first_call_and_keeps_the_clock_samples(code: int) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        script(rig)
        rig.transport.on(COIN_M_ORDERS_PATH, response(fixtures.error_body(code), status=401))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.coin_m_holdings()
        outcome = raised.value.outcome
        assert (outcome.outcome_class, outcome.exchange_code) == (OutcomeClass.AUTH_OR_CLOCK, code)
        assert outcome.http_status == 401
        assert rig.transport.paths() == [COIN_M_ORDERS_PATH]  # 40 spent, not 45
        assert adapter.clock_estimate().usable_for_signing

    asyncio.run(scenario())


@pytest.mark.parametrize("status", [401, 403])
def test_an_http_refusal_without_a_code_is_never_data(status: int) -> None:
    error = read_error(response(b"", status=status))
    assert error.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert error.outcome.http_status == status
    assert not error.outcome.data_trustworthy


@pytest.mark.parametrize("code", [-1021, -5028])
def test_a_clock_refusal_drops_the_offset_for_both_hosts(code: int) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        script(rig)
        rig.transport.on(COIN_M_ORDERS_PATH, response(fixtures.error_body(code), status=400))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.coin_m_holdings()
        assert raised.value.outcome.clock_resync_required
        assert not adapter.clock_estimate().usable_for_signing
        sent = len(rig.transport.requests)
        with pytest.raises(ExchangeReadError) as refused:
            await adapter.account_config()  # the futures host is refused locally as well
        assert refused.value.outcome.rule == "local:signing_refused"
        assert len(rig.transport.requests) == sent

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "answer",
    [
        response({"code": 200, "msg": "success"}),
        response({"orders": []}),
        response({}),
        response("[]"),
        response(b""),
        response(b"<html>maintenance</html>"),
    ],
)
def test_an_answer_of_another_shape_is_an_indeterminate_error_never_no_orders(
    answer: HttpResponse,
) -> None:
    error = read_error(answer)
    assert error.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert not error.outcome.data_trustworthy


def test_a_parse_failure_in_either_answer_fails_the_whole_read() -> None:
    bad_orders = read_error(response([{"orderId": 1}]))  # no symbol
    assert bad_orders.operation == "coin_m_holdings"
    assert bad_orders.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert bad_orders.outcome.http_status == 200
    assert bad_orders.outcome.rule == "parse:symbol:missing"
    bad_positions = read_error(response([]), response([fixtures.coin_m_position_row(amount="x")]))
    assert bad_positions.operation == "coin_m_holdings"
    assert bad_positions.outcome.rule.startswith("parse:coinMPositionRisk[0]")


def test_an_error_text_never_holds_the_body_of_the_answer() -> None:
    error = read_error(response({"code": -9999, "msg": CANARY}, status=400))
    assert CANARY not in f"{error!s} {error!r} {error.outcome!r}"
    shape = read_error(response([{"symbol": "BTCUSD_PERP", "orderId": CANARY}]))
    assert CANARY not in f"{shape!s} {shape!r} {shape.outcome!r}"


# --- refusals made here, before anything is sent ------------------------------------------------


def test_without_a_coin_m_origin_the_read_fails_locally_and_sends_nothing() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig, coin_m_origin=None)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.coin_m_holdings()
        outcome = raised.value.outcome
        assert outcome.outcome_class is OutcomeClass.REJECTED
        assert outcome.rule == "local:coin_m_origin_not_configured"
        assert outcome.http_status is None
        assert rig.transport.requests == []

    asyncio.run(scenario())


def test_without_a_signing_key_or_an_offset_nothing_is_sent() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        public = rig.adapter(signed=False)
        with pytest.raises(ExchangeReadError) as no_key:
            await public.coin_m_holdings()
        assert no_key.value.outcome.rule == "local:no_signing_key"
        unprimed = rig.adapter()  # a key, but no clock round yet
        with pytest.raises(ExchangeReadError) as no_offset:
            await unprimed.coin_m_holdings()
        assert no_offset.value.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        assert no_offset.value.outcome.rule == "local:signing_refused"
        assert [p for p in rig.transport.paths() if p.startswith("/dapi/")] == []

    asyncio.run(scenario())


def test_a_closed_adapter_reads_nothing() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        await adapter.close()
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.coin_m_holdings()
        assert raised.value.outcome.rule == "local:adapter_closed"
        assert rig.transport.requests == []

    asyncio.run(scenario())


def test_the_read_only_view_delegates_the_read() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        script(rig)
        view = ReadOnlyAdapterView(adapter)
        assert isinstance(view, CoinMSource)
        assert (await view.coin_m_holdings()).is_flat
        assert rig.transport.paths() == [COIN_M_ORDERS_PATH, COIN_M_POSITION_PATH]

    asyncio.run(scenario())


def test_the_read_only_view_of_an_adapter_without_the_read_refuses_and_never_says_flat() -> None:
    async def scenario() -> None:
        view = ReadOnlyAdapterView(cast("ExchangeAdapter", object()))  # has no COIN-M read
        with pytest.raises(ExchangeReadError) as raised:
            await view.coin_m_holdings()
        outcome = raised.value.outcome
        assert outcome.outcome_class is OutcomeClass.REJECTED
        assert outcome.rule == "local:coin_m_read_not_supported"
        assert not outcome.data_trustworthy

    asyncio.run(scenario())


# --- the host allow-list and GET-only, with the new host ---------------------------------------


def production_settings() -> BinanceReadSettings:
    """The settings of the real exchange hosts (the origins only: nothing connects)."""
    return BinanceReadSettings(
        futures_origin=PRODUCTION_FUTURES,
        spot_origin="https://api.binance.com",
        coin_m_origin=PRODUCTION_COIN_M,
    )


def test_the_coin_m_origin_is_an_allowed_origin_of_the_transport_when_configured() -> None:
    settings = production_settings()
    assert PRODUCTION_COIN_M in settings.origins()
    assert settings.origins() == {
        PRODUCTION_FUTURES,
        "https://api.binance.com",
        PRODUCTION_COIN_M,
    }
    allowed = settings.transport_settings()
    prepared = prepare_request(
        HttpRequest(origin=PRODUCTION_COIN_M, path=COIN_M_ORDERS_PATH), allowed
    )
    assert (prepared.scheme, prepared.host, prepared.port) == ("https", "dapi.binance.com", 443)
    assert prepared.description == f"GET {PRODUCTION_COIN_M}{COIN_M_ORDERS_PATH} params=[]"


def test_without_a_coin_m_origin_the_transport_refuses_the_coin_m_host() -> None:
    plain = BinanceReadSettings(futures_origin=PRODUCTION_FUTURES)
    assert plain.coin_m_origin is None
    assert PRODUCTION_COIN_M not in plain.origins()
    with pytest.raises(RequestRefusedError, match="allowed"):
        prepare_request(
            HttpRequest(origin=PRODUCTION_COIN_M, path=COIN_M_ORDERS_PATH),
            plain.transport_settings(),
        )


@pytest.mark.parametrize(
    "origin",
    [
        "https://dapi.binance.com.evil.example",
        "https://evildapi.binance.com",
        "https://dapi.binance.com:8443",
        "http://dapi.binance.com",
        "https://dapi1.binance.com",
        "https://api.binance.com",
    ],
)
def test_a_lookalike_of_the_coin_m_host_is_refused(origin: str) -> None:
    only_coin_m = TransportSettings(
        allowed_origins=frozenset({PRODUCTION_COIN_M}),
        max_response_bytes=1_000,
        max_concurrent_requests=2,
    )
    with pytest.raises(RequestRefusedError):
        prepare_request(HttpRequest(origin=origin, path=COIN_M_ORDERS_PATH), only_coin_m)


def test_a_coin_m_origin_is_normalised_like_the_other_origins() -> None:
    settings = BinanceReadSettings(
        futures_origin=PRODUCTION_FUTURES, coin_m_origin="HTTPS://DAPI.Binance.COM:443/"
    )
    assert settings.coin_m_origin == PRODUCTION_COIN_M
    for bad in ("ftp://dapi.binance.com", "https://user:pw@dapi.binance.com", "dapi.binance.com"):
        with pytest.raises(ValidationError):
            BinanceReadSettings(futures_origin=PRODUCTION_FUTURES, coin_m_origin=bad)


def test_a_dapi_request_cannot_carry_any_method_but_get() -> None:
    assert [member.value for member in HttpMethod] == ["GET"]
    for method in ("POST", "PUT", "DELETE", "PATCH"):
        with pytest.raises(ValidationError):
            HttpRequest(
                origin=PRODUCTION_COIN_M,
                path=COIN_M_ORDERS_PATH,
                method=method,  # type: ignore[arg-type]
            )
    assert "body" not in HttpRequest.model_fields


def test_over_sockets_only_get_reaches_the_coin_m_host_and_it_stays_the_only_host_asked() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        futures_before = len(rig.futures.requests)
        await adapter.coin_m_holdings()
        assert rig.coin_m.methods_seen() == {"GET"}
        assert [r.path for r in rig.coin_m.requests] == [COIN_M_ORDERS_PATH, COIN_M_POSITION_PATH]
        assert len(rig.futures.requests) == futures_before  # nothing of the read went to fapi
        assert rig.spot.requests == []

    run_loopback(scenario)


# --- over real sockets: the fake COIN-M host verifies the signature -----------------------------


def test_over_sockets_the_signature_verifies_on_the_coin_m_host_with_the_same_key() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.coin_m.respond(COIN_M_ORDERS_PATH, [fixtures.coin_m_order_row()], signed=True)
        rig.coin_m.respond(
            COIN_M_POSITION_PATH,
            [fixtures.coin_m_position_row("BTCUSD_PERP", "7", "BOTH")],
            signed=True,
        )
        adapter = rig.adapter()
        await adapter.server_time_offset()
        holdings = await adapter.coin_m_holdings()
        assert not holdings.is_flat
        assert holdings.held_positions[0].position_amount == Decimal(7)
        for path in COIN_M_SIGNED_PATHS:
            (request,) = rig.coin_m.requests_for(path)
            assert request.headers["x-mbx-apikey"] == API_KEY
            assert list(request.query) == ["recvWindow", "timestamp", "signature"]
        # The fake answered 200 only because the signature verified with the PUBLIC key.
        assert signatures_seen(rig.coin_m.requests)

    run_loopback(scenario)


def test_over_sockets_a_bad_key_on_the_coin_m_host_is_refused_with_the_documented_code() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.coin_m.api_key = "SOME-OTHER-KEY"
        adapter = rig.adapter()
        await adapter.server_time_offset()
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.coin_m_holdings()
        assert raised.value.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        assert raised.value.outcome.exchange_code == -2015
        assert len(rig.coin_m.requests) == 1

    run_loopback(scenario)


def test_over_sockets_the_pool_adopts_the_counter_the_coin_m_fake_counted() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        await adapter.coin_m_holdings()
        assert rig.coin_m.used_weight == COIN_M_WEIGHT  # the fake counts by the documented table
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        assert snapshot.observed_used == COIN_M_WEIGHT
        assert snapshot.missing_weight_headers == 0
        assert snapshot.own_in_window == rig.futures.used_weight + COIN_M_WEIGHT

    run_loopback(scenario)


# --- the scrubber on the COIN-M host ------------------------------------------------------------

DAPI_LINE = (
    "GET https://dapi.binance.com/dapi/v1/openOrders?recvWindow=5000&timestamp=1791563702511"
    "&signature=Zm9vYmFyYmF6cXV4MTIzNDU2Nzg5MGFiY2RlZmdoaWprbG1ub3BxcnN0dXZ3eHl6QUJDREVG"
)


def test_the_scrubber_hides_the_signature_and_the_key_of_a_dapi_request() -> None:
    scrubber = PatternScrubber(secrets=(API_KEY,))
    line = f"{DAPI_LINE} X-MBX-APIKEY: {API_KEY} echo {API_KEY}"
    scrubbed = scrubber.scrub(line)
    assert "Zm9vYmFy" not in scrubbed
    assert API_KEY not in scrubbed
    assert "signature=***" in scrubbed
    assert "/dapi/v1/openOrders" in scrubbed  # what is useful to read stays


def test_a_dapi_request_describes_itself_by_parameter_names_only() -> None:
    request = HttpRequest(
        origin=PRODUCTION_COIN_M,
        path=COIN_M_POSITION_PATH,
        query=(("recvWindow", "5000"), ("timestamp", "1"), ("signature", "SECRETSIGNATURE0123")),
    )
    for text in (request.describe(), repr(request), str(request)):
        assert "SECRETSIGNATURE0123" not in text
    assert request.describe() == (
        f"GET {PRODUCTION_COIN_M}{COIN_M_POSITION_PATH} params=[recvWindow,timestamp,signature]"
    )


COIN_M_FAILURES: list[tuple[str, Reply | None]] = [
    (COIN_M_ORDERS_PATH, error_reply(401, -2015, f"bad key {API_KEY}")),
    (COIN_M_ORDERS_PATH, error_reply(400, -1022, "bad signature")),
    (COIN_M_ORDERS_PATH, Reply(status=503, body=b"Unknown error, retry.")),
    (COIN_M_ORDERS_PATH, Reply(body=b"<html>" + API_KEY.encode() + b"</html>")),
    (COIN_M_POSITION_PATH, Reply(body=b'[{"symbol": "' + API_KEY.encode() + b'"}]')),
    (COIN_M_ORDERS_PATH, Reply(fault=Fault.RESET)),
    (COIN_M_POSITION_PATH, Reply(fault=Fault.TRUNCATE)),
    (COIN_M_POSITION_PATH, None),  # a hostile host that echoes the whole request
    (COIN_M_ORDERS_PATH, error_reply(429, -1003, "slow down")),
]


def test_no_canary_appears_anywhere_across_the_coin_m_read_and_its_failures(
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def scenario(rig: LoopbackRig) -> tuple[list[str], list[str]]:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        texts: list[str] = [repr(adapter), repr(await adapter.coin_m_holdings())]
        for path, reply in COIN_M_FAILURES:
            rig.coin_m.respond(COIN_M_ORDERS_PATH, [], signed=True)
            rig.coin_m.respond(COIN_M_POSITION_PATH, [fixtures.coin_m_position_row()], signed=True)
            if reply is None:
                rig.coin_m.route(
                    path,
                    lambda request: error_reply(
                        400,
                        -9999,
                        f"echo {request.raw_query} key={request.headers.get('x-mbx-apikey')}",
                    ),
                )
            else:
                rig.coin_m.fail(path, reply)
            fresh = rig.adapter()  # a throttle of the case before must not hide the next one
            await fresh.server_time_offset()
            with pytest.raises(ExchangeReadError) as raised:
                await fresh.coin_m_holdings()
            texts.extend(exception_texts(raised.value))
            texts.append(repr(raised.value.outcome))
        canaries = [
            API_KEY,
            *signatures_seen(rig.coin_m.requests, rig.futures.requests),
            *private_key_forms(rig),
        ]
        return texts, canaries

    texts, canaries = run_loopback(scenario)
    captured = capsys.readouterr()
    texts += [captured.out, captured.err]
    assert len(canaries) > 20
    assert leaks(texts, canaries) == []
    assert len(texts) > 20


def test_the_hostile_echo_of_a_dapi_request_really_carried_the_canaries() -> None:
    """The check above means something: the host did receive the key and the signature."""

    async def scenario(rig: LoopbackRig) -> None:
        rig.coin_m.route(
            COIN_M_ORDERS_PATH,
            lambda request: json_reply(
                {"code": -9999, "msg": f"{request.raw_query} {request.headers}"}, status=400
            ),
        )
        adapter = rig.adapter()
        await adapter.server_time_offset()
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.coin_m_holdings()
        (request,) = rig.coin_m.requests_for(COIN_M_ORDERS_PATH)
        canaries = [API_KEY, *signatures_seen([request]), *private_key_forms(rig)]
        assert leaks(exception_texts(raised.value), canaries) == []
        assert leaks([request.raw_query, str(request.headers)], canaries) != []

    run_loopback(scenario)
