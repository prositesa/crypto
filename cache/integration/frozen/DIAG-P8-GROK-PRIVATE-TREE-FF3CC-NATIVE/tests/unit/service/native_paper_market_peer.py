"""One real controllable peer for post-ACK PAPER market crossings."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_order_records as actor_cases

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from tests.unit.binance_read.fake_exchange import Recorded, Reply
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.service.test_native_paper_read_data import _Active
    from tests.unit.service.test_native_paper_system_journal import _ActualSettingChain


@dataclass(slots=True)
class _CrossingPeer:
    original: dict[str, tuple[tuple[str, str], ...]] | None = None
    crossed: dict[str, tuple[tuple[str, str], ...]] | None = None
    first_depth: dict[str, int] | None = None
    observed: dict[str, object] | None = None

    def bind(self, book: actor_cases._DeclaredNativeBook) -> None:
        assert self.original is None
        self.original = {
            side: tuple(
                (price, quantity)
                for price, quantity in cast("list[list[str]]", book.snapshot[side])
            )
            for side in ("bids", "asks")
        }

    def arm(self, limit: Decimal, tick: Decimal) -> tuple[Decimal, Decimal]:
        assert self.original is not None
        assert self.crossed is None
        shift = limit - tick - Decimal(self.original["asks"][0][0])
        self.crossed = {
            side: tuple((format(Decimal(price) + shift, "f"), quantity) for price, quantity in rows)
            for side, rows in self.original.items()
        }
        return Decimal(self.crossed["bids"][0][0]), Decimal(self.crossed["asks"][0][0])

    def frame(self, name: str, wire: str | None) -> str | None:
        crossed = self.crossed
        if (
            crossed is None
            or wire is None
            or name not in {"!bookTicker", "btcusdt@bookTicker", "btcusdt@depth@100ms"}
        ):
            return wire
        document = json.loads(wire)
        data = document["data"]
        if name.endswith("@depth@100ms"):
            assert self.original is not None
            for field, side in (("b", "bids"), ("a", "asks")):
                current = dict(crossed[side])
                removed = [
                    (price, "0") for price, _quantity in self.original[side] if price not in current
                ]
                data[field] = [*removed, *crossed[side]]
            if self.first_depth is None:
                self.first_depth = {field: data[field] for field in ("U", "u", "pu", "E", "T")}
        else:
            data.update(
                b=crossed["bids"][0][0],
                B=crossed["bids"][0][1],
                a=crossed["asks"][0][0],
                A=crossed["asks"][0][1],
            )
        # Existing peer U/u/pu and callback E/T are passed through unchanged.
        return json.dumps(document)

    def snapshot(self, request: Recorded, reply: Reply) -> Reply:
        crossed = self.crossed
        if (
            crossed is None
            or request.path != "/fapi/v1/depth"
            or request.query["symbol"] != "BTCUSDT"
        ):
            return reply
        document = json.loads(reply.body)
        document.update(crossed)
        return replace(reply, body=json.dumps(document).encode("ascii"))


@pytest.fixture
def crossing_peer(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> Iterator[_CrossingPeer]:
    peer = _CrossingPeer()
    current_stream = peer
    frames, depth = actor_cases._declared_native_frame, actor_cases._declared_native_depth_route

    def frame_factory(
        active: _Active,
        books: dict[tuple[str, int], actor_cases._DeclaredNativeBook],
        original: Callable[[str, int, int], str | None],
    ) -> Callable[[str, int, int], str | None]:
        stream = current_stream
        stream.bind(books["BTCUSDT", 1])
        actual = frames(active, books, original)
        return lambda name, now, counter: stream.frame(name, actual(name, now, counter))

    def depth_factory(
        initial: InitialInputs,
        books: dict[tuple[str, int], actor_cases._DeclaredNativeBook],
        tags: dict[str, int],
    ) -> Callable[[Recorded], Reply]:
        nonlocal current_stream
        if current_stream.original is not None:
            # Each stream gets its own binding and update IDs. The external
            # exchange continues to quote the last crossed levels after reopen.
            current_stream = _CrossingPeer(crossed=current_stream.crossed)
        stream = current_stream
        actual = depth(initial, books, tags)
        return lambda request: stream.snapshot(request, actual(request))

    monkeypatch.setattr(actor_cases, "_declared_native_frame", frame_factory)
    monkeypatch.setattr(actor_cases, "_declared_native_depth_route", depth_factory)
    yield peer
    if peer.observed is not None:
        with capfd.disabled():
            print("PEER-CROSS-DIAG " + json.dumps(peer.observed, sort_keys=True))  # noqa: T201 -- Temporary real external sequence evidence, removed with the forwarding observer.


async def _cross_for_next_market(actual: _ActualSettingChain, peer: _CrossingPeer) -> None:
    primary = actual.original.plans._owned().venue._saved
    assert primary is not None
    assert primary.transition.operation == "SUBMIT_ORDER"
    assert not primary.transition.fills
    (engine,) = primary.transition.state.engines
    (order,) = engine.orders
    assert order.status.value == "NEW"
    limit = order.request.price
    assert limit is not None
    hub, symbol = actual.original.reads.hub, actual.original.intent.instrument_key.symbol
    before = hub.view.book(symbol, 1)
    assert before is not None
    assert before.asks[0][0] > limit
    bid, ask = peer.arm(limit, engine.profile.price_tick)
    assert bid < ask < limit
    clock = actual.original.active.case.paper.owner.clock
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    while True:
        current = hub.view.book(symbol, 1)
        if (
            current is not None
            and current.last_update_id > before.last_update_id
            and current.bids[0][0] == bid
            and current.asks[0][0] == ask
        ):
            break
        assert clock.monotonic_ns() < deadline, "the real peer crossing was not published"
        await asyncio.sleep(0.01)
    assert peer.first_depth is not None
    assert peer.first_depth["pu"] < peer.first_depth["U"] <= peer.first_depth["u"]
    assert current.last_update_id >= peer.first_depth["u"]
    peer.observed = {
        "bid": str(bid),
        "ask": str(ask),
        "limit": str(limit),
        "previous_update_id": before.last_update_id,
        "current_update_id": current.last_update_id,
        "first_depth": peer.first_depth,
    }
