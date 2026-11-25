"""Supplied unqualified history knowledge facts over one original read pipeline.

These fakes deliberately establish no native transport or shared-clock authority. Numeric
samples are facts; future native ownership/UTC/current/prediction are separate prerequisites.
"""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, fields, replace
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from typing import Any

import pytest

from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse, RateLimitHeaders
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.budget import Ticket, WeightBudget
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.adapters.binance.market_endpoints import COIN_M_FUNDING_HISTORY
from trader.adapters.binance.parse_market_rest import parse_coin_m_funding_history
from trader.adapters.binance.settings import BinanceReadSettings
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.funding_history import (
    FundingHistoryObservation,
    FundingHistoryPage,
    FundingHistoryRequest,
)
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.outcomes import ExchangeReadError

PATH = "/dapi/v1/fundingRate"
SYMBOL = "BTCUSD_PERP"
BODY = b'[ {"fundingRate":"-1.2500", "fundingTime":0, "symbol":"BTCUSD_PERP"} ]'


def run[T](call: Awaitable[T]) -> T:
    """A fresh loop per mechanical fake scenario."""

    async def wrapper() -> T:
        return await call

    return asyncio.run(wrapper())


class NoUtcClock(ManualClock):
    """A deterministic fake coordinate; only monotonic access is permitted."""

    def now_utc_ns(self) -> int:
        """Fail if an observed path tries to invent UTC."""
        raise AssertionError("unexpected UTC access")

    def now_utc(self) -> datetime:
        """Fail if an observed path tries datetime conversion."""
        raise AssertionError("unexpected UTC access")


class Recorder:
    """A direct scripted transport, without an actual transport provenance claim."""

    def __init__(self, replies: list[HttpResponse]) -> None:
        """Keep one sequence and request list, with an optional concurrent handler."""
        self.replies = replies
        self.requests: list[HttpRequest] = []
        self.handler: Callable[[HttpRequest], Awaitable[HttpResponse]] | None = None

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        """Return exactly one scripted reply for one real pipeline send."""
        assert deadlines.total_ms > 0
        self.requests.append(request)
        return await self.handler(request) if self.handler is not None else self.replies.pop(0)

    async def aclose(self) -> None:
        """The fake owns no connection."""


@dataclass
class Rig:
    """One original pipeline and budgets, fed only by an explicitly fake transport."""

    client: BinanceMarketClient
    read: ReadClient
    transport: Recorder
    clock: NoUtcClock
    budgets: Mapping[HostKind, WeightBudget]


def reply(
    body: bytes = BODY,
    *,
    mono: int | None = 10,
    status: int = 200,
    headers: tuple[tuple[str, str], ...] = (),
) -> HttpResponse:
    """A supplied response; None remains unknown and is never late-stamped."""
    return HttpResponse(
        status=status,
        reason="SYNTHETIC",
        http_version="HTTP/1.1",
        headers=headers,
        body=body,
        elapsed_ms=0,
        body_available_mono_ns=mono,
    )


def rig(*replies: HttpResponse) -> Rig:
    """Build original clients without admin/source-family/current-UTC integration."""
    clock = NoUtcClock(start_utc_ns=0, start_monotonic_ns=100)
    settings = BinanceReadSettings(
        futures_origin="https://futures.example.invalid",
        coin_m_origin="https://coinm.example.invalid",
        sync_clock_on_connect=False,
    )
    budgets = default_budgets(settings, clock)
    transport = Recorder(list(replies))
    read = ReadClient(
        settings=settings,
        transport=transport,
        budgets=budgets,
        signer=None,
        on_clock_refused=lambda: None,
    )

    def no_exchange_now() -> Any:
        raise AssertionError("unexpected corrected UTC access")

    client = BinanceMarketClient(read, budgets=budgets, clock=clock, exchange_now=no_exchange_now)
    return Rig(client, read, transport, clock, budgets)


def observation(**changes: Any) -> FundingHistoryObservation:
    """Pure manually supplied DTO; this construction is not an owner capability."""
    request = FundingHistoryRequest(venue=ContractVenue.COIN_M, symbol=SYMBOL, limit=3)
    values: dict[str, Any] = {
        "page": FundingHistoryPage(request=request, rows=()),
        "body_available_mono_ns": -5,
        "page_accepted_mono_ns": -4,
        "body_sha256": "a" * 64,
    }
    values.update(changes)
    return FundingHistoryObservation(**values)


def test_supplied_dto_has_only_facts_and_safe_repr() -> None:
    value = observation()
    assert [field.name for field in fields(value)] == [
        "page",
        "body_available_mono_ns",
        "page_accepted_mono_ns",
        "body_sha256",
    ]
    assert repr(value) == "FundingHistoryObservation()"
    assert value.body_available_mono_ns == -5
    assert not hasattr(value, "native")
    assert not hasattr(value, "as_of_utc_ns")


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("page", object()),
        ("body_available_mono_ns", True),
        ("page_accepted_mono_ns", 1.0),
        ("page_accepted_mono_ns", "1"),
        ("body_available_mono_ns", 0),
        ("body_sha256", b"a" * 64),
        ("body_sha256", "A" * 64),
        ("body_sha256", "a" * 63),
        ("body_sha256", "a" * 65),
        ("body_sha256", "g" * 64),
    ],
)
def test_dto_refuses_foreign_reversed_and_bad_digest_facts(name: str, bad: object) -> None:
    with pytest.raises(ValueError, match=r"^history observation"):
        observation(**{name: bad})


def test_one_get_original_weight_query_cap_and_raw_body_binding() -> None:
    instance = rig(reply())
    result = run(
        instance.client.fetch_coin_m_funding_history_observed(
            symbol=SYMBOL,
            limit=3,
            start_ms=0,
            end_ms=2,
        )
    )
    assert result.page.rows[0].funding_rate.as_tuple() == Decimal("-1.2500").as_tuple()
    assert result.page.rows[0].funding_time_ms == 0
    assert result.body_available_mono_ns == 10
    assert result.page_accepted_mono_ns == 100
    assert result.body_sha256 == sha256(BODY).hexdigest()
    assert result.body_sha256 != sha256(BODY.replace(b" ", b"")).hexdigest()
    (request,) = instance.transport.requests
    assert request.path == PATH
    assert request.query == (
        ("symbol", SYMBOL),
        ("limit", "3"),
        ("startTime", "0"),
        ("endTime", "2"),
    )
    assert request.headers == ()
    assert request.max_response_bytes == 4 * 1024 * 1024
    assert instance.budgets[HostKind.COIN_M].snapshot().own_in_window == 1
    assert not hasattr(result, "body")
    assert not hasattr(result, "request")


def test_page_sample_follows_the_complete_original_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    instance = rig(reply())
    original = parse_coin_m_funding_history
    parsed: list[FundingHistoryPage] = []

    def parse(payload: object, *, request: FundingHistoryRequest) -> FundingHistoryPage:
        page = original(payload, request=request)
        instance.clock.advance_ns(7)
        parsed.append(page)
        return page

    monkeypatch.setattr("trader.adapters.binance.market_client.parse_coin_m_funding_history", parse)
    result = run(instance.client.fetch_coin_m_funding_history_observed(symbol=SYMBOL, limit=3))
    assert parsed == [result.page]
    assert result.page is parsed[0]
    assert result.page_accepted_mono_ns == 107
    assert result.body_available_mono_ns == 10


def test_interpretation_budget_mutation_cannot_change_decoder_hash_binding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offered = reply()
    instance = rig(offered)
    budget = instance.budgets[HostKind.COIN_M]
    original = budget.record_response
    mutations: list[str] = []

    def record(ticket: Ticket, headers: RateLimitHeaders, *, weight_header_reliable: bool) -> None:
        object.__setattr__(offered, "body", b"[]")
        mutations.append("body changed")
        original(ticket, headers, weight_header_reliable=weight_header_reliable)

    monkeypatch.setattr(budget, "record_response", record)
    result = run(instance.client.fetch_coin_m_funding_history_observed(symbol=SYMBOL, limit=3))
    assert mutations == ["body changed"]
    assert offered.body == b"[]"
    assert len(result.page.rows) == 1
    assert result.body_sha256 == sha256(BODY).hexdigest()
    assert result.body_sha256 != sha256(offered.body).hexdigest()


@pytest.mark.parametrize(
    ("status", "fault"), [(418, MarketRestFault.BANNED), (429, MarketRestFault.THROTTLED)]
)
def test_missing_metadata_cannot_hide_status_budget_or_header_effects(
    status: int,
    fault: MarketRestFault,
) -> None:
    instance = rig(
        reply(
            b"unreadable",
            mono=None,
            status=status,
            headers=(("Retry-After", "2"), ("X-MBX-USED-WEIGHT-1M", "41")),
        )
    )
    with pytest.raises(MarketRestError) as caught:
        run(instance.client.fetch_coin_m_funding_history_observed(symbol=SYMBOL, limit=3))
    assert caught.value.fault is fault
    snapshot = instance.budgets[HostKind.COIN_M].snapshot()
    assert snapshot.observed_used == 41
    assert snapshot.own_in_window == 1
    assert (
        snapshot.banned_until_mono_ns if status == 418 else snapshot.throttled_until_mono_ns
    ) is not None
    assert len(instance.transport.requests) == 1


@pytest.mark.parametrize("bad", [None, True, 1.0, "1", 200])
def test_missing_invalid_or_reversed_sample_refuses_without_restamp_or_retry(bad: object) -> None:
    offered = reply()
    object.__setattr__(offered, "body_available_mono_ns", bad)
    instance = rig(offered)
    with pytest.raises(MarketRestError) as caught:
        run(instance.client.fetch_coin_m_funding_history_observed(symbol=SYMBOL, limit=3))
    assert caught.value.fault is MarketRestFault.UNREADABLE
    assert len(instance.transport.requests) == 1
    assert instance.budgets[HostKind.COIN_M].snapshot().own_in_window == 1


def test_legacy_unknown_response_still_supports_old_history_fetch() -> None:
    instance = rig(reply(mono=None))
    page = run(instance.client.fetch_coin_m_funding_history(symbol=SYMBOL, limit=3))
    assert len(page.rows) == 1
    assert [field.name for field in fields(page)] == ["request", "rows"]


def test_unsigned_observed_path_refuses_signed_row_before_send_or_charge() -> None:
    instance = rig()
    signed = replace(COIN_M_FUNDING_HISTORY, signed=True)
    with pytest.raises(ExchangeReadError, match="observed_read_must_be_unsigned"):
        run(instance.read.get_observed(signed))
    assert instance.transport.requests == []
    assert instance.budgets[HostKind.COIN_M].snapshot().own_in_window == 0


def test_original_send_and_interpret_are_called_once(monkeypatch: pytest.MonkeyPatch) -> None:
    instance = rig(reply())
    calls: list[str] = []
    original_send, original_interpret = instance.read._send, instance.read._interpret

    async def send(*args: Any, **kwargs: Any) -> HttpResponse:
        calls.append("send")
        return await original_send(*args, **kwargs)

    def interpret(*args: Any, **kwargs: Any) -> object:
        calls.append("interpret")
        return original_interpret(*args, **kwargs)

    monkeypatch.setattr(instance.read, "_send", send)
    monkeypatch.setattr(instance.read, "_interpret", interpret)
    result = run(instance.client.fetch_coin_m_funding_history_observed(symbol=SYMBOL, limit=3))
    assert calls == ["send", "interpret"]
    assert len(result.page.rows) == 1
    assert len(instance.transport.requests) == 1


def test_interleaved_calls_retain_their_own_request_body_and_page() -> None:
    instance = rig()
    body_a = BODY
    body_b = BODY.replace(b'"fundingTime":0', b'"fundingTime":2')

    async def scenario() -> tuple[FundingHistoryObservation, FundingHistoryObservation]:
        first = asyncio.Event()
        release = asyncio.Event()

        async def answer(request: HttpRequest) -> HttpResponse:
            query = dict(request.query)
            if query["startTime"] == "0":
                first.set()
                await release.wait()
                return reply(body_a, mono=10)
            release.set()
            return reply(body_b, mono=20)

        instance.transport.handler = answer
        task = asyncio.create_task(
            instance.client.fetch_coin_m_funding_history_observed(
                symbol=SYMBOL,
                limit=3,
                start_ms=0,
                end_ms=0,
            )
        )
        await first.wait()
        second = await instance.client.fetch_coin_m_funding_history_observed(
            symbol=SYMBOL,
            limit=3,
            start_ms=2,
            end_ms=2,
        )
        return await task, second

    a, b = run(scenario())
    assert len(instance.transport.requests) == 2
    assert a.page.request.start_ms == a.page.rows[0].funding_time_ms == 0
    assert b.page.request.start_ms == b.page.rows[0].funding_time_ms == 2
    assert (a.body_sha256, b.body_sha256) == (
        sha256(body_a).hexdigest(),
        sha256(body_b).hexdigest(),
    )
    assert (a.body_available_mono_ns, b.body_available_mono_ns) == (10, 20)


def test_private_carrier_does_not_retain_request_response_body_or_headers() -> None:
    instance = rig(reply())
    value = run(instance.read.get_observed(COIN_M_FUNDING_HISTORY, (("symbol", SYMBOL),)))
    assert [field.name for field in fields(value)] == [
        "payload",
        "body_available_mono_ns",
        "body_sha256",
    ]
    assert repr(value) == "_ObservedJson()"
    assert not hasattr(value, "body")
    assert not hasattr(value, "headers")
    assert not hasattr(value, "request")
    assert not hasattr(value, "target")


@pytest.mark.parametrize("body", [b"[]", b'[{"symbol":"BTCUSD_PERP"}]'])
def test_page_clock_read_occurs_only_after_successful_full_parse(
    monkeypatch: pytest.MonkeyPatch,
    body: bytes,
) -> None:
    instance = rig(reply(body))
    finished: list[str] = []
    page_reads: list[int] = []
    original_clock = instance.clock.monotonic_ns

    def parse(payload: object, *, request: FundingHistoryRequest) -> FundingHistoryPage:
        result = parse_coin_m_funding_history(payload, request=request)
        finished.append("accepted")
        return result

    def mono() -> int:
        value = original_clock()
        if finished:
            page_reads.append(value)
        return value

    monkeypatch.setattr("trader.adapters.binance.market_client.parse_coin_m_funding_history", parse)
    monkeypatch.setattr(instance.clock, "monotonic_ns", mono)
    if body == b"[]":
        result = run(instance.client.fetch_coin_m_funding_history_observed(symbol=SYMBOL, limit=3))
        assert result.page.rows == ()
        assert finished == ["accepted"]
        assert page_reads == [result.page_accepted_mono_ns]
    else:
        with pytest.raises(MarketRestError) as caught:
            run(instance.client.fetch_coin_m_funding_history_observed(symbol=SYMBOL, limit=3))
        assert caught.value.fault is MarketRestFault.UNREADABLE
        assert finished == []
        assert page_reads == []
