"""FN1 decoded request/native-peer adapter over the actual candle-read service."""

import asyncio
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_portal_market_wire import market_request
from tests.unit.marketdata.test_candles_read import KEY, MINUTE, WAIT_NS, request, world
from trader.admin.api.portal_reads import PortalReadApi, PortalReadDispatcher
from trader.marketdata.candle_store import ExchangeNow
from trader.marketdata.candles_read import CandleReadBinding, CandleReadService
from trader_domain.admin_wire import (
    AccountEquitySeriesRequest,
    MarketWatchRequest,
    PortalReadReply,
    PortalRefusalCode,
    PortalRefusedReply,
    PortalRequest,
    decode_portal_reply,
    decode_portal_request,
    encode_portal_reply,
    encode_portal_request,
)
from trader_domain.clock import ManualClock
from trader_domain.market_ports import MarketRest, MarketRestError, MarketRestFault
from trader_domain.portal_market_wire import (
    MarketCandlesRefusedV2,
    MarketCandlesReplyV2,
    MarketCandlesRequestV2,
    MarketCandlesResponseV2,
    decode_market_reply,
    decode_market_request,
    encode_market_reply,
    encode_market_request,
)
from trader_domain.portal_rows import validate_reply
from trader_domain.venues import ContractVenue, InstrumentKey


def test_original_portal_codecs_carry_only_the_validated_read_reply() -> None:
    w = world()
    held = w.history(MINUTE, 2 * MINUTE)
    api = PortalReadApi(w.service)
    decoded = decode_portal_request(encode_portal_request(request()))

    async def run() -> None:
        reply = await api.handle(1002, decoded, instrument=KEY, deadline_ns=w.deadline)
        assert isinstance(reply, PortalReadReply)
        validate_reply(reply)
        assert reply.verb == "market.candles"
        assert reply.request_id == "chart-1"
        assert reply.as_of_utc_ns == w.clock.now_utc_ns()
        assert dict(reply.rows[0]) == held[0].to_record()
        assert dict(reply.rows[1]) == held[1].to_record()
        assert decode_portal_reply(encode_portal_reply(reply)) == reply
        assert w.rest.calls == []

    asyncio.run(run())


@pytest.mark.parametrize("uid", [0, 1000, 1001, 1003, -1, True])
def test_candle_peer_matrix_refuses_before_reading_any_source(uid: int) -> None:
    w = world()
    api = PortalReadApi(w.service)

    async def run() -> None:
        reply = await api.handle(uid, request(), instrument=KEY, deadline_ns=w.deadline)
        assert isinstance(reply, PortalRefusedReply)
        assert reply.code is PortalRefusalCode.PEER_REFUSED
        assert w.rest.calls == []

    asyncio.run(run())


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("account", PortalRefusalCode.UNAVAILABLE),
        ("lease", PortalRefusalCode.BAD_REQUEST),
    ],
)
def test_missing_account_and_lease_producers_are_never_invented(
    kind: str, expected: PortalRefusalCode
) -> None:
    w = world()
    api = PortalReadApi(w.service)
    query: PortalRequest = (
        AccountEquitySeriesRequest(v=1, request_id="unsupported", verb="account.equity_series")
        if kind == "account"
        else MarketWatchRequest(
            v=1, request_id="unsupported", verb="market.watch", symbol="BTCUSDT"
        )
    )

    async def run() -> None:
        reply = await api.handle(1002, query, instrument=KEY, deadline_ns=w.deadline)
        assert isinstance(reply, PortalRefusedReply)
        assert reply.code is expected
        assert w.rest.calls == []

    asyncio.run(run())


def test_selected_instrument_is_required_and_reference_mismatch_is_bad_request() -> None:
    w = world()
    api = PortalReadApi(w.service)

    async def run() -> None:
        missing = await api.handle(1002, request(), instrument=None, deadline_ns=w.deadline)
        wrong = await api.handle(
            1002, request(symbol="ETHUSDT"), instrument=KEY, deadline_ns=w.deadline
        )
        assert isinstance(missing, PortalRefusedReply)
        assert missing.code is PortalRefusalCode.UNAVAILABLE
        assert isinstance(wrong, PortalRefusedReply)
        assert wrong.code is PortalRefusalCode.BAD_REQUEST
        assert w.rest.calls == []

    asyncio.run(run())


@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        (MarketRestFault.BUDGET_REFUSED, PortalRefusalCode.RATE_CAPPED),
        (MarketRestFault.TIMEOUT, PortalRefusalCode.UNAVAILABLE),
        (MarketRestFault.UNREADABLE, PortalRefusalCode.UNAVAILABLE),
    ],
)
def test_original_rest_failures_are_fixed_refusals_without_raw_payload_text(
    fault: MarketRestFault, expected: PortalRefusalCode
) -> None:
    w = world()
    w.rest.error = MarketRestError(fault, "upstream diagnostic text")
    api = PortalReadApi(w.service)

    async def run() -> None:
        reply = await api.handle(1002, request(), instrument=KEY, deadline_ns=w.deadline)
        assert isinstance(reply, PortalRefusedReply)
        assert reply.code is expected
        assert b"upstream diagnostic text" not in encode_portal_reply(reply)
        assert len(w.rest.calls) == 1

    asyncio.run(run())


def test_expired_deadline_is_unavailable_without_a_fetch() -> None:
    w = world()

    async def run() -> None:
        reply = await PortalReadApi(w.service).handle(
            1002, request(), instrument=KEY, deadline_ns=w.clock.monotonic_ns()
        )
        assert isinstance(reply, PortalRefusedReply)
        assert reply.code is PortalRefusalCode.UNAVAILABLE
        assert w.rest.calls == []

    asyncio.run(run())


def test_full_rows_that_exceed_the_original_frame_limit_are_explicitly_refused() -> None:
    w = world()
    w.exchange.current = ExchangeNow(1001 * MINUTE, 0)

    async def run() -> None:
        reply = await PortalReadApi(w.service).handle(
            1002,
            request(before=1000 * MINUTE, limit=1000),
            instrument=KEY,
            deadline_ns=w.deadline,
        )
        assert isinstance(reply, PortalRefusedReply)
        assert reply.code is PortalRefusalCode.LIMIT
        assert decode_portal_reply(encode_portal_reply(reply)) == reply
        assert len(w.rest.calls) == 1

    asyncio.run(run())


def test_cancellation_and_unexpected_source_errors_remain_visible() -> None:
    w = world()
    api = PortalReadApi(w.service)

    async def run() -> None:
        w.rest.block = asyncio.Event()
        task = asyncio.create_task(
            api.handle(1002, request(), instrument=KEY, deadline_ns=w.deadline)
        )
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await w.rest.started.get()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        w.rest.block = None
        w.rest.error = RuntimeError("original source bug")
        with pytest.raises(RuntimeError, match="original source bug"):
            await api.handle(1002, request(), instrument=KEY, deadline_ns=w.deadline)
        assert w.service.cached_pages == 0

    asyncio.run(run())


@pytest.mark.parametrize(
    "key",
    [
        InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP"),
        InstrumentKey(ContractVenue.KRAKEN_PF, "PF_XBTUSD"),
    ],
)
def test_v2_uses_the_original_native_binding_without_client_reference_translation(
    key: InstrumentKey,
) -> None:
    w = world(key=key, reference="BTCUSDT")
    owner = PortalReadDispatcher(w.service, request_wait_ns=WAIT_NS)
    query = decode_market_request(encode_market_request(market_request(key)))

    async def run() -> None:
        reply = await owner.handle_market_v2(1002, query)
        assert isinstance(reply, MarketCandlesReplyV2)
        assert reply.instrument == key
        assert reply.tf == query.tf
        assert reply.before_ms == query.before_ms
        assert reply.limit == query.limit
        assert dict(reply.rows[0])["symbol"] == key.symbol
        assert w.rest.calls == [(key.segment, key.symbol, "1m", 2, 3 * MINUTE - 1)]
        assert decode_market_reply(encode_market_reply(reply)) == reply

    asyncio.run(run())


def test_v2_same_symbol_different_venues_keeps_distinct_original_sources_and_cached_pages() -> None:
    first = world()
    other = world(key=InstrumentKey(ContractVenue.BYBIT_LINEAR, KEY.symbol))
    other.rest.price = "200"
    service = CandleReadService(
        first.clock,
        (
            CandleReadBinding(
                KEY, "BTCUSDT", first.store, cast("MarketRest", first.rest), first.exchange.read
            ),
            CandleReadBinding(
                other.instrument,
                "BTCUSDT",
                other.store,
                cast("MarketRest", other.rest),
                other.exchange.read,
            ),
        ),
    )
    owner = PortalReadDispatcher(service, request_wait_ns=WAIT_NS)

    async def run() -> None:
        for _ in range(2):
            a = await owner.handle_market_v2(1002, market_request(KEY))
            b = await owner.handle_market_v2(1002, market_request(other.instrument))
            assert isinstance(a, MarketCandlesReplyV2)
            assert isinstance(b, MarketCandlesReplyV2)
            assert a.instrument != b.instrument
            assert dict(a.rows[0])["close"] == "100"
            assert dict(b.rows[0])["close"] == "200"
        assert len(first.rest.calls) == len(other.rest.calls) == 1
        assert service.cached_pages == 2

    asyncio.run(run())


@pytest.mark.parametrize("uid", [0, 1000, 1001, 1003, -1, True])
def test_v2_native_peer_table_still_refuses_before_source_io(uid: int) -> None:
    w = world()
    owner = PortalReadDispatcher(w.service, request_wait_ns=WAIT_NS)

    async def run() -> None:
        reply = await owner.handle_market_v2(uid, market_request())
        assert isinstance(reply, MarketCandlesRefusedV2)
        assert reply.code is PortalRefusalCode.PEER_REFUSED
        assert w.rest.calls == []

    asyncio.run(run())


def test_v2_does_not_invent_a_binding_or_reset_the_admitted_deadline() -> None:
    w = world()
    owner = PortalReadDispatcher(w.service, request_wait_ns=WAIT_NS)

    async def run() -> None:
        missing = await owner.handle_market_v2(
            1002, market_request(InstrumentKey(ContractVenue.USD_M, "ETHUSDT"))
        )
        assert isinstance(missing, MarketCandlesRefusedV2)
        assert missing.code is PortalRefusalCode.UNAVAILABLE
        assert w.rest.calls == []
        w.rest.on_return = lambda: w.clock.advance_ns(WAIT_NS)
        late = await owner.handle_market_v2(1002, market_request())
        assert isinstance(late, MarketCandlesRefusedV2)
        assert late.code is PortalRefusalCode.UNAVAILABLE
        assert len(w.rest.calls) == 1
        assert w.service.cached_pages == 1

    asyncio.run(run())


@pytest.mark.parametrize("budget", [0, -1, True, 2**63])
def test_v2_dispatcher_requires_a_finite_native_owner_budget(budget: int) -> None:
    with pytest.raises(ValueError, match="server request budget"):
        PortalReadDispatcher(world().service, request_wait_ns=budget)


class CostedPortalReadApi(PortalReadApi):
    """Real API plus fixture-only cost after original row projection/encoding completes."""

    def __init__(
        self,
        candles: CandleReadService,
        clock: ManualClock,
        *,
        elapsed_ns: int,
        finished_ns: int | None = None,
    ) -> None:
        super().__init__(candles)
        self.clock, self.elapsed_ns, self.finished_ns = clock, elapsed_ns, finished_ns
        self.genuine_reply: MarketCandlesResponseV2 | None = None
        self.deadlines: list[int] = []

    async def handle_market_v2(
        self, uid: int, request: MarketCandlesRequestV2, *, deadline_ns: int
    ) -> MarketCandlesResponseV2:
        reply = await super().handle_market_v2(uid, request, deadline_ns=deadline_ns)
        self.genuine_reply = reply
        self.deadlines.append(deadline_ns)
        self.clock.advance_ns(self.elapsed_ns)
        if self.finished_ns is not None:
            self.clock._monotonic_ns = self.finished_ns
        return reply


@pytest.mark.parametrize("elapsed_ns", [WAIT_NS - 1, WAIT_NS])
def test_v2_dispatcher_checks_original_deadline_after_genuine_api_projection(
    elapsed_ns: int,
) -> None:
    w = world()
    admitted = w.clock.monotonic_ns()
    owner = PortalReadDispatcher(w.service, request_wait_ns=WAIT_NS)
    api = CostedPortalReadApi(w.service, w.clock, elapsed_ns=elapsed_ns)
    owner._api = api
    query = market_request()

    async def run() -> None:
        reply = await owner.handle_market_v2(1002, query)
        assert isinstance(api.genuine_reply, MarketCandlesReplyV2)
        assert len(api.genuine_reply.rows) == query.limit
        assert api.deadlines == [admitted + WAIT_NS]
        assert w.clock.monotonic_ns() == admitted + elapsed_ns
        assert len(w.rest.calls) == 1
        assert w.service.cached_pages == 1
        if elapsed_ns == WAIT_NS:
            assert isinstance(reply, MarketCandlesRefusedV2)
            assert reply.code is PortalRefusalCode.UNAVAILABLE
            assert reply.request_id == query.request_id
        else:
            assert reply is api.genuine_reply
            assert decode_market_reply(encode_market_reply(reply)) == reply

    asyncio.run(run())


@pytest.mark.parametrize("finished_ns", [-1, True, 2**63])
def test_v2_dispatcher_refuses_invalid_native_completion_clock_after_real_api_reply(
    finished_ns: int,
) -> None:
    w = world()
    owner = PortalReadDispatcher(w.service, request_wait_ns=WAIT_NS)
    api = CostedPortalReadApi(w.service, w.clock, elapsed_ns=0, finished_ns=finished_ns)
    owner._api = api

    async def run() -> None:
        reply = await owner.handle_market_v2(1002, market_request())
        assert isinstance(api.genuine_reply, MarketCandlesReplyV2)
        assert isinstance(reply, MarketCandlesRefusedV2)
        assert reply.code is PortalRefusalCode.UNAVAILABLE
        assert len(api.deadlines) == len(w.rest.calls) == w.service.cached_pages == 1

    asyncio.run(run())


def test_v2_dispatcher_refuses_completion_before_the_original_admission() -> None:
    w = world()
    admitted = w.clock.monotonic_ns()
    owner = PortalReadDispatcher(w.service, request_wait_ns=WAIT_NS)
    api = CostedPortalReadApi(w.service, w.clock, elapsed_ns=0, finished_ns=admitted - 1)
    owner._api = api

    async def run() -> None:
        reply = await owner.handle_market_v2(1002, market_request())
        assert isinstance(api.genuine_reply, MarketCandlesReplyV2)
        assert isinstance(reply, MarketCandlesRefusedV2)
        assert reply.code is PortalRefusalCode.UNAVAILABLE
        assert api.deadlines == [admitted + WAIT_NS]
        assert len(w.rest.calls) == w.service.cached_pages == 1

    asyncio.run(run())


def test_original_clock_admission_deadline_must_fit_native_nanoseconds() -> None:
    w = world()
    largest = 2**63 - 1
    w.clock._monotonic_ns = largest - WAIT_NS
    assert w.service.deadline_after(WAIT_NS) == largest
    w.clock.advance_ns(1)
    with pytest.raises(ValueError, match="admission deadline must fit native"):
        w.service.deadline_after(WAIT_NS)
