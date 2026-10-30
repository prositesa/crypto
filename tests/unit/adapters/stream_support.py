"""MV19 test support: an in-memory sbox stream connection for one venue's user stream.

The same loopback shape as E9's Binance test (tests/unit/adapters/binance/test_user_stream.py):
core's real ``StreamHub`` reads canonical stream.attach items from a fake link that plays sbox's
relay (ATTACHED, FRAME with a sequence number, GAP, a dropped connection).
"""

import asyncio
from collections import deque
from collections.abc import AsyncIterator

from trader.adapters.base.sbox_verbs import STREAM_VERB, StreamHub
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import UserEvent
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId, venue_of

CLOCK = ManualClock(1_790_000_000_000_000_000)


def scope(segment: ContractVenue) -> VenueScope:
    return VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment)


def item(payload: dict[str, object]) -> bytes:
    return canonical_bytes({"payload": payload, "v": 1, "verb": STREAM_VERB})


class VenueLink:
    """sbox's end of core's stream connection, relaying one venue."""

    def __init__(self, venue: VenueId) -> None:
        self.venue = venue
        self.sent: list[bytes] = []
        self.inbox: asyncio.Queue[bytes | BaseException] = asyncio.Queue()
        self.closed = False
        self.seq = 0
        self.push({"attached": venue.value})

    def push(self, payload: dict[str, object]) -> None:
        self.inbox.put_nowait(item(payload))

    def frame(self, text: str) -> None:
        self.seq += 1
        self.push({"frame": text, "seq": self.seq, "venue": self.venue.value})

    def gap(self) -> None:
        self.seq += 1
        self.push({"gap": self.venue.value, "seq": self.seq})

    def drop(self) -> None:
        self.inbox.put_nowait(ConnectionResetError())

    async def send(self, body: bytes) -> None:
        if self.closed:
            raise OSError("closed")
        self.sent.append(body)

    async def receive(self) -> bytes:
        got = await self.inbox.get()
        if isinstance(got, BaseException):
            raise got
        return got

    async def close(self) -> None:
        self.closed = True


class LinkOpener:
    def __init__(self, *links: VenueLink) -> None:
        self.links = deque(links)
        self.opened: list[VenueLink] = []

    async def open(self, *, deadline_ns: int) -> VenueLink:
        del deadline_ns
        link = self.links.popleft()
        self.opened.append(link)
        return link


async def no_sleep(_: float) -> None:
    await asyncio.sleep(0)


def hub_of(opener: object, *, silence_s: float = 5.0, ping_s: float = 1.0) -> StreamHub:
    return StreamHub(
        opener,  # type: ignore[arg-type]
        CLOCK,
        silence_s=silence_s,
        ping_s=ping_s,
        sleep=no_sleep,
    )


async def next_event(events: AsyncIterator[UserEvent], wait_s: float = 2.0) -> UserEvent:
    async with asyncio.timeout(wait_s):
        return await anext(events)
