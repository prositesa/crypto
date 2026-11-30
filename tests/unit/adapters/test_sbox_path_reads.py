"""Scoped venue reads share the real authenticated SI5 read connection lifetime."""

import asyncio
from collections.abc import Mapping

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.adapters.base.gate_read import ReadRequest
from trader.adapters.base.sbox_verbs import (
    LinkFailureError,
    LinkPhase,
    SboxGateReader,
    VerbRefusedError,
    read_request_body,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.venues import VenueId
from trader_safebox.venues import build_read
from trader_safebox.wire import Venue


class ReadLink:
    def __init__(self, *, foreign_reply: bool = False) -> None:
        self.body = b""
        self.closed = False
        self.foreign_reply = foreign_reply

    async def send(self, body: bytes) -> None:
        self.body = body

    async def receive(self) -> bytes:
        outer = loads_strict(self.body)
        assert isinstance(outer, dict)
        assert isinstance(outer["payload"], dict)
        request_id = "foreign" if self.foreign_reply else outer["payload"]["request_id"]
        return canonical_bytes(
            {
                "v": 1,
                "verb": "gate.read",
                "payload": {
                    "request_id": request_id,
                    "outcome": "SENT",
                    "sent": {"body": "{}", "status": 200, "sign_ts": 1, "rate_headers": {}},
                    "refusal": None,
                    "not_ready": None,
                    "fault_phase": None,
                },
            }
        )

    async def close(self) -> None:
        self.closed = True


class ReadOpener:
    def __init__(self, link: ReadLink) -> None:
        self.link = link
        self.deadlines: list[int] = []

    async def open(self, *, deadline_ns: int) -> ReadLink:
        self.deadlines.append(deadline_ns)
        return self.link


@pytest.mark.parametrize(
    ("venue", "segment", "path", "params"),
    [
        (VenueId.BINANCE, "USD_M", "/fapi/v1/income", {"limit": "10"}),
        (VenueId.BYBIT, "BYBIT_LINEAR", "/v5/account/transaction-log", {"currency": "USDC"}),
        (VenueId.OKX, "OKX_SWAP", "/api/v5/account/bills-archive", {"limit": "25"}),
        (VenueId.KRAKEN, "KRAKEN_PF", "/api/history/v3/account-log", {"count": "25"}),
    ],
)
def test_scoped_requests_use_the_existing_safebox_allowlist_and_connection(
    venue: VenueId, segment: str, path: str, params: Mapping[str, str]
) -> None:
    async def scenario() -> None:
        clock = ManualClock(start_utc_ns=1_000_000_000, start_monotonic_ns=1_000)
        link = ReadLink()
        opener = ReadOpener(link)
        reader = SboxGateReader(opener, clock)
        request = ReadRequest("scope.1", venue, segment, path, params)
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        result = await reader.read(request, deadline_ns=deadline)
        assert result.request_id == request.request_id
        assert result.sent is not None
        outer = loads_strict(link.body)
        assert isinstance(outer, dict)
        assert outer["payload"] == {
            "request_id": request.request_id,
            "venue": venue.value,
            "segment": segment,
            "path": path,
            "params": dict(params),
        }
        # This is the actual server-side request builder, not a second URL/signer.
        built = build_read(Venue(venue.value), segment, path, params)
        assert built.method == "GET"
        assert opener.deadlines == [deadline]
        assert link.closed
        assert reader.connections == 0

    asyncio.run(scenario())


def test_cursor_and_multi_asset_values_remain_query_values() -> None:
    request = ReadRequest(
        "scope.2",
        VenueId.BYBIT,
        "BYBIT_LINEAR",
        "/v5/account/wallet-balance",
        {"coin": "USDT,USDC", "cursor": "abc+/=opaque"},
    )
    outer = loads_strict(read_request_body(request))
    assert isinstance(outer, dict)
    assert isinstance(outer["payload"], dict)
    assert outer["payload"]["params"] == dict(request.params)
    named = ReadRequest("scope.3", VenueId.BYBIT, "BYBIT_LINEAR", "BY-READ-KEY", {})
    outer = loads_strict(read_request_body(named))
    assert isinstance(outer, dict)
    assert isinstance(outer["payload"], dict)
    assert outer["payload"]["read_id"] == "BY-READ-KEY"
    assert "path" not in outer["payload"]


@pytest.mark.parametrize(
    "path", ["/v5/../order/create", "/v5/account?x=1", "//other/x", "/v5/%2f/x"]
)
def test_invalid_path_is_refused_before_connect(path: str) -> None:
    async def scenario() -> None:
        clock = ManualClock(start_utc_ns=1_000_000_000, start_monotonic_ns=1_000)
        opener = ReadOpener(ReadLink())
        reader = SboxGateReader(opener, clock)
        with pytest.raises(VerbRefusedError, match="SBOX_READ_REFUSED"):
            await reader.read(
                ReadRequest("scope.4", VenueId.BYBIT, "BYBIT_LINEAR", path, {}),
                deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
            )
        assert not opener.deadlines
        assert reader.connections == 0

    asyncio.run(scenario())


def test_foreign_reply_closes_and_releases_the_shared_read_slot() -> None:
    async def scenario() -> None:
        clock = ManualClock(start_utc_ns=1_000_000_000, start_monotonic_ns=1_000)
        link = ReadLink(foreign_reply=True)
        reader = SboxGateReader(ReadOpener(link), clock)
        with pytest.raises(LinkFailureError) as caught:
            await reader.read(
                ReadRequest("scope.5", VenueId.OKX, "OKX_SWAP", "/api/v5/account/bills", {}),
                deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
            )
        assert (caught.value.phase, caught.value.reason) == (LinkPhase.READ, "PROTOCOL")
        assert link.closed
        assert reader.connections == 0

    asyncio.run(scenario())
