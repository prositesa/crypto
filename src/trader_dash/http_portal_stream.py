"""The one portal multiplex stream, initially carrying PAPER invalidations only.

Financial values arrive through the separately bounded original snapshot READ.
Native heartbeat and local transport epochs never claim financial freshness.
The original HTTP stream owner retains pairing checks, disconnect tasks, physical
native-channel cleanup and failed-retirement reservations without another client.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Final
from urllib.parse import parse_qsl

from trader_dash.http_market_stream import HTTPMarketStream, _stream_headers
from trader_domain import portal_stream as stream
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from starlette.types import Receive, Send

PATH: Final = "/api/v1/stream"
_NS_PER_MS: Final = 1_000_000


def portal_stream_scope(query: bytes) -> VenueScope:
    """An explicit selected coordinate; no default account or source permission."""
    if type(query) is not bytes or not 0 < len(query) <= MAX_FRAME_BYTES:
        raise ValueError("PORTAL_MULTIPLEX_QUERY_REFUSED")
    pairs = parse_qsl(
        query.decode("ascii"),
        keep_blank_values=True,
        strict_parsing=True,
        encoding="utf-8",
        errors="strict",
        max_num_fields=3,
    )
    fields = dict(pairs)
    if (
        len(fields) != len(pairs)
        or fields.keys() != {"topics", "paper_venue_id", "paper_segment"}
        or fields["topics"] != "account"
    ):
        raise ValueError("PORTAL_MULTIPLEX_QUERY_REFUSED")
    return VenueScope(
        book=RiskBook.PAPER,
        venue_id=VenueId(fields["paper_venue_id"]),
        segment=ContractVenue(fields["paper_segment"]),
    )


def _sse(frame: stream.StreamFrame, epoch: str) -> bytes:
    return (
        b"id: "
        + stream.event_id(epoch, frame.seq).encode("ascii")
        + b"\ndata: "
        + stream.encode_frame(frame)
        + b"\n\n"
    )


class HTTPPortalStream(HTTPMarketStream):
    """Same actual paired stream lifetime; no new timers or stream pool."""

    async def run_paper(
        self,
        scope: VenueScope,
        receive: Receive,
        send: Send,
        *,
        last_event_id: str | None,
    ) -> None:
        # Reuse the actual disconnect/revocation watcher and retained close path.
        await self._run(  # noqa: SLF001 -- Exact subclass of the original physical HTTP stream owner.
            lambda: self._relay_paper(scope, send, last_event_id=last_event_id), receive, send
        )

    async def _relay_paper(
        self, scope: VenueScope, send: Send, *, last_event_id: str | None
    ) -> None:
        self._check()
        channel = self._channel = self._client.subscribe_paper(scope)
        await self._wait(asyncio.create_task(channel.__aenter__()))
        acknowledgement = channel.acknowledgement
        epoch = acknowledgement.request_id
        # All resumes use a new native subscription and a fresh snapshot, never replayed deltas.
        stream.resume_plan(last_event_id, epoch, 0)
        await self._wait(
            asyncio.create_task(
                self._deliver(
                    send,
                    {"type": "http.response.start", "status": 200, "headers": _stream_headers()},
                )
            )
        )
        first_ms = acknowledgement.as_of_utc_ns // _NS_PER_MS
        hello = stream.HelloFrame(
            v=1, kind="hello", topic=stream.StreamTopic.STREAM, seq=0,
            as_of_ms=first_ms, epoch=epoch, topics=(stream.StreamTopic.ACCOUNT,),
        )
        snapshot = stream.SnapshotFrame(
            v=1, kind="snapshot", topic=stream.StreamTopic.ACCOUNT, seq=1,
            as_of_ms=first_ms, rows=acknowledgement.rows,
        )
        for first_frame in (hello, snapshot):
            await self._emit_paper(first_frame, epoch, send)
        sequence = 2
        while True:
            update = await self._wait(asyncio.create_task(channel.next()))
            self._check()
            frame: stream.StreamFrame
            if update.rows:
                frame = stream.DeltaFrame(
                    v=1, kind="delta", topic=stream.StreamTopic.ACCOUNT, seq=sequence,
                    as_of_ms=update.as_of_utc_ns // _NS_PER_MS, rows=update.rows,
                )
            else:
                frame = stream.HeartbeatFrame(
                    v=1, kind="heartbeat", topic=stream.StreamTopic.STREAM, seq=sequence,
                    as_of_ms=update.as_of_utc_ns // _NS_PER_MS,
                )
            await self._emit_paper(frame, epoch, send)
            sequence += 1

    async def _emit_paper(self, frame: stream.StreamFrame, epoch: str, send: Send) -> None:
        await self._wait(
            asyncio.create_task(
                self._deliver(
                    send,
                    {"type": "http.response.body", "body": _sse(frame, epoch), "more_body": True},
                )
            )
        )
