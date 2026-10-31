"""One COIN-M known-wire history projection over the original scripted read pipeline.

The three public historical rows below are copied from capture 22_fundingRate_perp.json,
SHA256 59a1c5cdc80443a96b91b66973a9182a7a973a054fbc47f97b90420ff2a37a51.
The delivery [] capture is 4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945.
No exchange request, current funding role, semantic completeness or native authority is implied.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import fields
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.binance_market.rest_support import scripted_market
from tests.unit.binance_read.scripted import fault, response
from trader.adapters.base.transport import FaultPhase, FaultReason
from trader.adapters.binance.budget import Lane
from trader.adapters.binance.endpoints import HostKind, ReadEndpoint
from trader.adapters.binance.market_endpoints import COIN_M_FUNDING_HISTORY
from trader.adapters.binance.parse_market_rest import parse_coin_m_funding_history
from trader.adapters.binance.parsing import ParseFailure
from trader_domain.contract_family import ContractVenue
from trader_domain.funding_history import FundingHistoryRequest
from trader_domain.market_models import MAX_INT64
from trader_domain.market_ports import MarketRestError, MarketRestFault

PATH = "/dapi/v1/fundingRate"
SYMBOL = "BTCUSD_PERP"
CAPTURE = (
    {
        "symbol": SYMBOL,
        "fundingTime": 1791561600000,
        "fundingRate": "0.00005887",
        "markPrice": "82775.80494847",
        "rateType": "Regular",
    },
    {
        "symbol": SYMBOL,
        "fundingTime": 1791590400002,
        "fundingRate": "0.00001003",
        "markPrice": "82521.60000000",
        "rateType": "Regular",
    },
    {
        "symbol": SYMBOL,
        "fundingTime": 1791619200001,
        "fundingRate": "0.00008187",
        "markPrice": "82689.15028817",
        "rateType": "Regular",
    },
)


def run[T](call: Callable[[], Awaitable[T]]) -> T:
    """One public read inside a fresh event loop."""

    async def main() -> T:
        return await call()

    return asyncio.run(main())


def request(**changes: Any) -> FundingHistoryRequest:
    """A valid request, independent of the parser's output."""
    values: dict[str, Any] = {"venue": ContractVenue.COIN_M, "symbol": SYMBOL, "limit": 3}
    values.update(changes)
    return FundingHistoryRequest(**values)


def wire(**changes: Any) -> dict[str, Any]:
    """A single synthetic known row, without the optional fields."""
    values: dict[str, Any] = {"symbol": SYMBOL, "fundingTime": 0, "fundingRate": "-1.2500"}
    values.update(changes)
    return values


def test_pinned_public_capture_and_delivery_empty_are_factual_only() -> None:
    expected_request = request()
    page = parse_coin_m_funding_history(list(CAPTURE), request=expected_request)
    assert page.request is expected_request
    assert [row.funding_time_ms for row in page.rows] == [
        1791561600000,
        1791590400002,
        1791619200001,
    ]
    assert [row.funding_rate for row in page.rows] == [
        Decimal("0.00005887"),
        Decimal("0.00001003"),
        Decimal("0.00008187"),
    ]
    assert [row.mark_price for row in page.rows] == [
        Decimal("82775.80494847"),
        Decimal("82521.60000000"),
        Decimal("82689.15028817"),
    ]
    assert [row.rate_type for row in page.rows] == ["Regular"] * 3
    assert all(row.venue is ContractVenue.COIN_M and row.symbol == SYMBOL for row in page.rows)
    assert parse_coin_m_funding_history([], request=request(symbol="BTCUSD_261225")).rows == ()
    assert [field.name for field in fields(page)] == ["request", "rows"]


def test_order_duplicates_signed_scale_and_detachment_are_retained() -> None:
    offered = [wire(fundingTime=2), wire(fundingTime=1, rateType="Unknown"), wire(fundingTime=2)]
    page = parse_coin_m_funding_history(offered, request=request())
    offered[0]["fundingRate"] = "0"
    offered.clear()
    assert [row.funding_time_ms for row in page.rows] == [2, 1, 2]
    assert [row.rate_type for row in page.rows] == [None, "Unknown", None]
    assert [row.funding_rate.as_tuple() for row in page.rows] == [Decimal("-1.2500").as_tuple()] * 3
    assert page.rows[0] == page.rows[2]


@pytest.mark.parametrize("text", ["", " Regular ", "FutureType 币", "x" * 128])
def test_rate_type_is_opaque_and_empty_text_is_not_absence(text: str) -> None:
    page = parse_coin_m_funding_history([wire(rateType=text)], request=request())
    assert page.rows[0].rate_type == text
    assert parse_coin_m_funding_history([wire()], request=request()).rows[0].rate_type is None


@pytest.mark.parametrize("key", ["symbol", "fundingTime", "fundingRate"])
def test_required_field_absence_fails_the_whole_page(key: str) -> None:
    bad = wire()
    del bad[key]
    with pytest.raises(ParseFailure):
        parse_coin_m_funding_history([wire(), bad], request=request())


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("fundingRate", None),
        ("fundingRate", ""),
        ("fundingRate", 1),
        ("fundingRate", 1.0),
        ("fundingRate", True),
        ("fundingRate", Decimal(1)),
        ("fundingRate", "NaN"),
        ("fundingRate", "1E-3"),
        ("fundingRate", "+1"),
        ("fundingRate", " 1"),
        ("fundingRate", "\u0661"),
        ("fundingRate", "1E31"),
        ("fundingRate", "1" * 41),
        ("fundingRate", "0." + "0" * 31 + "1"),
        ("markPrice", None),
        ("markPrice", ""),
        ("markPrice", "-1"),
        ("markPrice", 0),
        ("rateType", None),
        ("rateType", 1),
        ("rateType", "x" * 129),
        ("symbol", None),
        ("symbol", "OTHER"),
        ("symbol", "btcUSD"),
        ("fundingTime", True),
        ("fundingTime", "0"),
        ("fundingTime", -1),
        ("fundingTime", MAX_INT64 + 1),
    ],
)
def test_bad_known_values_refuse_without_skipping_or_coercion(key: str, bad: object) -> None:
    with pytest.raises(ParseFailure):
        parse_coin_m_funding_history([wire(), wire(**{key: bad})], request=request())


def test_wire_price_zero_and_signed_zero_keep_their_exact_scale() -> None:
    result = parse_coin_m_funding_history(
        [wire(markPrice="0.00", fundingRate="-0.000")], request=request()
    )
    assert result.rows[0].mark_price == Decimal(0)
    assert result.rows[0].mark_price is not None
    assert result.rows[0].mark_price.as_tuple() == Decimal("0.00").as_tuple()
    assert result.rows[0].funding_rate.as_tuple() == Decimal("-0.000").as_tuple()


@pytest.mark.parametrize("body", [{}, (), None, "[]", [None], [[]]])
def test_body_and_rows_require_exact_plain_containers(body: object) -> None:
    with pytest.raises(ParseFailure):
        parse_coin_m_funding_history(body, request=request())


def test_oversize_body_is_refused_before_any_offered_row_access() -> None:
    class Donor:
        def __getattribute__(self, name: str) -> Any:
            raise AssertionError("row inspected before count")

    offered = [Donor(), Donor()]
    with pytest.raises(
        ParseFailure, match=r"^funding_history:response\?exceeds\?requested\?limit$"
    ):
        parse_coin_m_funding_history(offered, request=request(limit=1))


def test_native_key_scan_precedes_lookup_hash_or_equality() -> None:
    calls: list[str] = []

    class Key:
        def __hash__(self) -> int:
            calls.append("hash")
            return hash("symbol")

        def __eq__(self, other: object) -> bool:
            calls.append("eq")
            raise AssertionError("key compared")

    key = Key()
    offered = {key: "OFFERED_SECRET_TEXT"}
    calls.clear()  # Construction hashes the key; parsing must not.
    with pytest.raises(
        ParseFailure, match=r"^funding_history\.row:expected\?native\?text\?keys$"
    ) as caught:
        parse_coin_m_funding_history([offered], request=request())
    assert calls == []
    assert "OFFERED_SECRET_TEXT" not in str(caught.value)


def test_unknown_values_are_not_read_or_evaluated_after_native_key_scan() -> None:
    calls: list[str] = []

    class Donor:
        def __getattribute__(self, name: str) -> Any:
            calls.append(name)
            raise AssertionError("unknown value accessed")

        def __repr__(self) -> str:
            calls.append("repr")
            raise AssertionError

        def __iter__(self) -> Any:
            calls.append("iter")
            raise AssertionError

        def __hash__(self) -> int:
            calls.append("hash")
            raise AssertionError

        def __eq__(self, other: object) -> bool:
            calls.append("eq")
            raise AssertionError

    held = Donor()
    page = parse_coin_m_funding_history([wire(futureField=held)], request=request())
    assert page.rows[0].funding_rate == Decimal("-1.2500")
    assert calls == []
    assert type(held) is Donor  # Retain ownership through the no-callback assertion.


def test_native_subclasses_are_refused_before_their_protocols() -> None:
    calls: list[str] = []

    class Rows(list[object]):
        def __len__(self) -> int:
            calls.append("list")
            raise AssertionError

    class Row(dict[str, object]):
        def __iter__(self) -> Any:
            calls.append("dict")
            raise AssertionError

    class Text(str):
        __slots__ = ()

        def __len__(self) -> int:
            calls.append("text")
            raise AssertionError

    with pytest.raises(ParseFailure):
        parse_coin_m_funding_history(Rows(), request=request())
    with pytest.raises(ParseFailure):
        parse_coin_m_funding_history([Row()], request=request())
    with pytest.raises(ParseFailure, match=r"^funding_history\.row:expected\?native\?text\?keys$"):
        parse_coin_m_funding_history([{Text("symbol"): SYMBOL}], request=request())
    for change in ({"fundingRate": Text("1")}, {"rateType": Text("X")}, {"symbol": Text(SYMBOL)}):
        with pytest.raises(ParseFailure):
            parse_coin_m_funding_history([wire(**change)], request=request())
    assert calls == []


@pytest.mark.parametrize("time", [1, 2])
def test_inclusive_window_edges_and_outside_refusal(time: int) -> None:
    value = request(start_ms=1, end_ms=2)
    assert (
        parse_coin_m_funding_history([wire(fundingTime=time)], request=value)
        .rows[0]
        .funding_time_ms
        == time
    )
    with pytest.raises(ParseFailure, match=r"^funding_history:rows\?differ\?from\?request$"):
        parse_coin_m_funding_history([wire(fundingTime=3)], request=value)


@pytest.mark.parametrize("limit", [1, 1000])
def test_requested_limit_accepts_exactly_that_many_rows(limit: int) -> None:
    rows = [wire()] * limit
    result = parse_coin_m_funding_history(rows, request=request(limit=limit))
    assert len(result.rows) == limit
    with pytest.raises(
        ParseFailure, match=r"^funding_history:response\?exceeds\?requested\?limit$"
    ):
        parse_coin_m_funding_history([*rows, wire()], request=request(limit=limit))


def test_public_client_uses_exact_endpoint_single_get_and_original_shared_weight(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = scripted_market()
    rig.scripted.on(PATH, response(list(CAPTURE)))
    original = rig.client._get
    seen: list[ReadEndpoint] = []

    async def capture(endpoint: ReadEndpoint, params: tuple[tuple[str, str], ...] = ()) -> object:
        seen.append(endpoint)
        return await original(endpoint, params)

    monkeypatch.setattr(rig.client, "_get", capture)
    result = run(lambda: rig.client.fetch_coin_m_funding_history(symbol=SYMBOL, limit=3))
    assert seen == [COIN_M_FUNDING_HISTORY]
    assert seen[0] is COIN_M_FUNDING_HISTORY
    assert len(result.rows) == 3
    assert rig.used() == 1
    assert rig.budgets[HostKind.COIN_M] is rig.budgets[HostKind.FUTURES]
    assert len(rig.scripted.requests) == 1
    actual = rig.scripted.requests[0]
    assert actual.origin == rig.settings.coin_m_origin
    assert actual.path == PATH
    assert actual.query == (("symbol", SYMBOL), ("limit", "3"))
    assert actual.headers == ()


@pytest.mark.parametrize(
    ("start", "end", "extra"),
    [
        (None, None, ()),
        (0, 0, (("startTime", "0"), ("endTime", "0"))),
        (None, MAX_INT64, (("endTime", str(MAX_INT64)),)),
    ],
)
def test_optional_query_params_omit_none_and_keep_zero_in_fixed_order(
    start: int | None, end: int | None, extra: tuple[tuple[str, str], ...]
) -> None:
    rig = scripted_market()
    rig.scripted.on(PATH, response([]))
    run(
        lambda: rig.client.fetch_coin_m_funding_history(
            symbol=SYMBOL, limit=1, start_ms=start, end_ms=end
        )
    )
    assert rig.scripted.requests[0].query == (("symbol", SYMBOL), ("limit", "1"), *extra)


@pytest.mark.parametrize("cap", [1024, 8192])
def test_original_configured_ordinary_cap_is_forwarded(cap: int) -> None:
    rig = scripted_market(max_response_bytes=cap)
    rig.scripted.on(PATH, response([]))
    run(lambda: rig.client.fetch_coin_m_funding_history(symbol=SYMBOL, limit=1))
    assert rig.scripted.requests[0].max_response_bytes == cap


@pytest.mark.parametrize(
    "changes",
    [
        {"limit": 0},
        {"limit": 1001},
        {"limit": True},
        {"limit": 1.0},
        {"symbol": "A&B"},
        {"symbol": "btc"},
        {"start_ms": True},
        {"start_ms": 2, "end_ms": 1},
    ],
)
def test_bad_request_is_rejected_before_transport_or_budget(changes: dict[str, Any]) -> None:
    rig = scripted_market()
    values: dict[str, Any] = {"symbol": SYMBOL, "limit": 1}
    values.update(changes)
    with pytest.raises(MarketRestError) as caught:
        run(lambda: rig.client.fetch_coin_m_funding_history(**values))
    assert caught.value.fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []
    assert rig.used() == 0


def test_no_observation_or_exchange_clock_is_queried(monkeypatch: pytest.MonkeyPatch) -> None:
    rig = scripted_market()
    rig.scripted.on(PATH, response([]))
    calls: list[str] = []

    class ObservationClock:
        def now_utc_ns(self) -> int:
            calls.append("utc")
            raise AssertionError

        def now_monotonic_ns(self) -> int:
            calls.append("mono")
            raise AssertionError

    def exchange() -> Any:
        calls.append("exchange")
        raise AssertionError

    # ReadClient, transport and budget keep their original independent ManualClock.
    monkeypatch.setattr(rig.client, "_clock", ObservationClock())
    monkeypatch.setattr(rig.client, "_exchange_now", exchange)
    assert run(lambda: rig.client.fetch_coin_m_funding_history(symbol=SYMBOL, limit=1)).rows == ()
    assert calls == []
    assert rig.used() == 1


@pytest.mark.parametrize(
    ("status", "expected"), [(429, MarketRestFault.THROTTLED), (418, MarketRestFault.BANNED)]
)
def test_original_rate_failure_is_charged_and_shared_without_retry(
    status: int, expected: MarketRestFault
) -> None:
    rig = scripted_market()
    rig.scripted.on(PATH, response({}, status=status, headers=[("Retry-After", "7")]))
    with pytest.raises(MarketRestError) as first:
        run(lambda: rig.client.fetch_coin_m_funding_history(symbol=SYMBOL, limit=1))
    assert first.value.fault is expected
    assert first.value.asked_wait_s == 7
    assert rig.used() == 1
    with pytest.raises(MarketRestError) as second:
        run(rig.client.fetch_server_time)
    assert second.value.fault is expected
    assert second.value.http_status is None
    assert len(rig.scripted.requests) == 1


def test_existing_shared_budget_refusal_sends_nothing() -> None:
    rig = scripted_market()
    cap = rig.budgets[HostKind.FUTURES].snapshot().cap_non_protect
    assert cap is not None
    rig.budgets[HostKind.FUTURES].admit(Lane.DATA, cap)
    with pytest.raises(MarketRestError) as caught:
        run(lambda: rig.client.fetch_coin_m_funding_history(symbol=SYMBOL, limit=1))
    assert caught.value.fault is MarketRestFault.BUDGET_REFUSED
    assert rig.used() == cap
    assert rig.scripted.requests == []


@pytest.mark.parametrize(
    ("phase", "reason", "charged", "expected"),
    [
        (FaultPhase.CONNECT, FaultReason.CONNECTION_REFUSED, 0, MarketRestFault.UNREACHABLE),
        (FaultPhase.READ, FaultReason.DEADLINE_EXPIRED, 1, MarketRestFault.TIMEOUT),
    ],
)
def test_original_transport_fault_and_connect_refund_without_retry(
    phase: FaultPhase, reason: FaultReason, charged: int, expected: MarketRestFault
) -> None:
    rig = scripted_market()
    rig.scripted.on(PATH, fault(phase, reason))
    with pytest.raises(MarketRestError) as caught:
        run(lambda: rig.client.fetch_coin_m_funding_history(symbol=SYMBOL, limit=1))
    assert caught.value.fault is expected
    assert rig.used() == charged
    assert len(rig.scripted.requests) == 1


def test_bad_known_row_fails_whole_response_with_fixed_diagnostics_and_no_retry() -> None:
    rig = scripted_market()
    rig.scripted.on(PATH, response([wire(), wire(rateType="OFFERED_MARKER" * 20)]))
    with pytest.raises(MarketRestError) as caught:
        run(lambda: rig.client.fetch_coin_m_funding_history(symbol=SYMBOL, limit=3))
    assert caught.value.fault is MarketRestFault.UNREADABLE
    assert rig.used() == 1
    assert len(rig.scripted.requests) == 1
    diagnostics = rig.client.diagnostics()
    assert diagnostics.unreadable_answers == 1
    assert diagnostics.rejected_rows == 0
    assert diagnostics.faults[MarketRestFault.UNREADABLE] == 1
    assert all("OFFERED_MARKER" not in sample for sample in diagnostics.samples)
    assert "OFFERED_MARKER" not in str(caught.value)


def test_local_refusal_never_echoes_the_offered_invalid_symbol() -> None:
    rig = scripted_market()
    with pytest.raises(MarketRestError) as caught:
        run(lambda: rig.client.fetch_coin_m_funding_history(symbol="OFFERED_MARKER&", limit=1))
    assert caught.value.fault is MarketRestFault.REJECTED
    assert "OFFERED_MARKER" not in str(caught.value)
    assert all("OFFERED_MARKER" not in sample for sample in rig.client.diagnostics().samples)
    assert rig.used() == 0
    assert rig.scripted.requests == []


def test_transport_response_cap_failure_is_unreadable_and_not_retried() -> None:
    rig = scripted_market()
    rig.scripted.on(PATH, fault(FaultPhase.READ, FaultReason.RESPONSE_TOO_LARGE))
    with pytest.raises(MarketRestError) as caught:
        run(lambda: rig.client.fetch_coin_m_funding_history(symbol=SYMBOL, limit=1))
    assert caught.value.fault is MarketRestFault.UNREADABLE
    assert len(rig.scripted.requests) == 1
    assert rig.used() == 1


@pytest.mark.parametrize("symbol", ["币USD_PERP", "A" * 64])
def test_public_client_keeps_original_unicode_query_alphabet(symbol: str) -> None:
    rig = scripted_market()
    rig.scripted.on(PATH, response([]))
    page = run(lambda: rig.client.fetch_coin_m_funding_history(symbol=symbol, limit=1))
    assert page.request.symbol == symbol
    assert rig.queries() == [{"symbol": symbol, "limit": "1"}]
    assert len(rig.scripted.requests) == 1
