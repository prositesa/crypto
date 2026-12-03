"""Original public PAPER/stream codecs produce protocol DATA for browser controls.

This fixture is not a Store financial producer, runtime scope inventory or an
accepted connection policy. It runs only in the Linux browser-contract check.
"""

# ruff: noqa: INP001 -- Standalone Linux codec fixture; not an import package.

import sys

from trader_domain import paper_account_read as paper
from trader_domain import portal_paper_wire as wire
from trader_domain import portal_stream as stream
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

FINAL_SEQUENCE = 67


def event(frame: stream.StreamFrame, epoch: str = "paperA") -> str:
    payload = stream.encode_frame(frame).decode("ascii")
    return f"id: {stream.event_id(epoch, frame.seq)}\ndata: {payload}\n\n"


def request(query: wire.PaperAccountQueryV2) -> wire.PaperAccountRequestV2:
    return wire.PaperAccountRequestV2(
        v=2, request_id="browser-paper-fixture", verb="account.snapshot", book="PAPER", query=query
    )


def source(sequence: int) -> paper.PaperAccountSourceRef:
    return paper.PaperAccountSourceRef(
        sequence, f"{sequence:064x}", "STATE", sequence, "a" * 64, "b" * 64, 1, "c" * 64
    )


def main() -> None:
    scope = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
    scopes_query = wire.PaperScopesQueryV2(kind="SCOPES")
    scopes = wire.make_paper_account_reply(
        request(scopes_query),
        canonical_bytes(
            {
                "schema": "paper.account.scopes.v1",
                "book": "PAPER",
                "scopes": [scope.model_dump(mode="json")],
            }
        ),
        cut_sha256=None,
    )
    cut = paper.PaperAccountReadCut(
        "BINANCE",
        "USD_M",
        67,
        1,
        "d" * 64,
        10**30,
        source(67),
        source(67),
        coverage_complete=True,
        audit_database="paper.db",
        audit_sequence=67,
        audit_sha256="e" * 64,
    )
    cut_sha = paper.paper_account_cut_sha256(cut)
    unknown = paper.PaperAmountView(None, "UNKNOWN")
    pages: list[str] = []
    after = 0
    for through in (22, 44, 67):
        query = wire.PaperPageQueryV2(
            kind="PAGE",
            scope=scope,
            after_sequence=after,
            limit=64,
            expected_cut_sha256=None if after == 0 else cut_sha,
        )
        fills = tuple(
            paper.PaperFillView(
                "BTCUSDT",
                f"trade-{4 if sequence == FINAL_SEQUENCE else sequence}",
                f"order-{sequence}",
                None,
                "BUY",
                "BASE",
                unknown,
                unknown,
                unknown,
                None,
                unknown,
                None,
                1 if sequence == FINAL_SEQUENCE else 10**25 + sequence,
                gap_replay=False,
                source=source(sequence),
            )
            for sequence in range(after + 1, through + 1)
        )
        page = paper.PaperAccountFrame(
            cut=cut,
            initialized=True,
            after_sequence=after,
            next_sequence=through,
            has_more=through != FINAL_SEQUENCE,
            balances=(),
            positions=(),
            orders=(),
            fills=fills,
            results=(),
            source_bytes=0,
            source_budget_basis="ORIGINAL_REPLAY_PAYLOAD_PREFIX",
        )
        reply = wire.make_paper_account_reply(
            request(query), canonical_bytes(page.payload()), cut_sha256=cut_sha
        )
        pages.append(canonical_bytes(reply.model_dump(mode="json")).decode("ascii"))
        after = through
    changed_query = wire.PaperPageQueryV2(
        kind="PAGE", scope=scope, after_sequence=22, limit=64, expected_cut_sha256=cut_sha
    )
    changed = wire.PaperAccountRefusedV2(
        v=2,
        request_id="browser-paper-fixture",
        verb="refused",
        book="PAPER",
        query_sha256=request(changed_query).query_sha256(),
        code="CURSOR_CHANGED",
    )
    metadata = (
        ("book", "PAPER"),
        ("venue_id", "BINANCE"),
        ("segment", "USD_M"),
        ("generation", 0),
    )
    dirty = (*metadata[:3], ("generation", 1))
    foreign = (
        ("book", "PAPER"),
        ("venue_id", "BYBIT"),
        ("segment", "BYBIT_LINEAR"),
        ("generation", 0),
    )
    frames = {
        "hello": event(
            stream.HelloFrame(
                v=1,
                kind="hello",
                topic=stream.StreamTopic.STREAM,
                seq=1,
                as_of_ms=0,
                epoch="paperA",
                topics=(stream.StreamTopic.ACCOUNT,),
            )
        ),
        "snapshot": event(
            stream.SnapshotFrame(
                v=1,
                kind="snapshot",
                topic=stream.StreamTopic.ACCOUNT,
                seq=2,
                as_of_ms=0,
                rows=(metadata,),
            )
        ),
        "dirty": event(
            stream.DeltaFrame(
                v=1,
                kind="delta",
                topic=stream.StreamTopic.ACCOUNT,
                seq=3,
                as_of_ms=0,
                rows=(dirty,),
            )
        ),
        "heartbeat": event(
            stream.HeartbeatFrame(
                v=1, kind="heartbeat", topic=stream.StreamTopic.STREAM, seq=4, as_of_ms=0
            )
        ),
        "foreign": event(
            stream.SnapshotFrame(
                v=1,
                kind="snapshot",
                topic=stream.StreamTopic.ACCOUNT,
                seq=2,
                as_of_ms=0,
                rows=(foreign,),
            )
        ),
        "unknown_field": event(
            stream.SnapshotFrame(
                v=1,
                kind="snapshot",
                topic=stream.StreamTopic.ACCOUNT,
                seq=2,
                as_of_ms=0,
                rows=((*metadata, ("unknown", "data")),),
            )
        ),
        "restart_hello": event(
            stream.HelloFrame(
                v=1,
                kind="hello",
                topic=stream.StreamTopic.STREAM,
                seq=1,
                as_of_ms=0,
                epoch="paperB",
                topics=(stream.StreamTopic.ACCOUNT,),
            ),
            "paperB",
        ),
        "restart_snapshot": event(
            stream.SnapshotFrame(
                v=1,
                kind="snapshot",
                topic=stream.StreamTopic.ACCOUNT,
                seq=2,
                as_of_ms=0,
                rows=(metadata,),
            ),
            "paperB",
        ),
        "resync": event(
            stream.ResyncFrame(
                v=1,
                kind="resync",
                topic=stream.StreamTopic.ACCOUNT,
                seq=3,
                as_of_ms=0,
                reason=stream.ResyncReason.SOURCE_RESTARTED,
            )
        ),
    }
    sys.stdout.buffer.write(
        canonical_bytes(
            {
                "scopes": canonical_bytes(scopes.model_dump(mode="json")).decode("ascii"),
                "pages": pages,
                "cut_sha256": cut_sha,
                "frames": frames,
                "changed": canonical_bytes(changed.model_dump(mode="json")).decode("ascii"),
            }
        )
    )


if __name__ == "__main__":
    main()
