"""A staged native stream must feed its real Recon before S4 can succeed."""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_user_stream import (
    ATTRIBUTION,
    BTC_UM,
    MemoryLink,
    MemoryOpener,
    item,
    order_frame,
)
from tests.unit.recon.e13_support import recon_rig
from trader.adapters.base.sbox_verbs import StreamHub, VerbRefusedError, decode_relay_item
from trader.adapters.binance.user_stream import BinanceUserStream
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import OrderEvent, StreamState
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.adapters.base.user_stream import FrameVerdict


class ScopedMemoryLink(MemoryLink):
    """The scripted transport supplies a session snapshot for component tests."""

    session_liveness_allowed = True

    async def send(self, body: bytes) -> None:
        await super().send(body)
        payload = json.loads(body)["payload"]
        if set(payload) == {"venue", "scoped_frames"}:
            self.push({"scoped": payload["venue"]})
        elif set(payload) == {"venue", "segment"}:
            self.seq += 1
            self.push(
                {
                    "venue": payload["venue"],
                    "segment": payload["segment"],
                    "state": "LIVE",
                    "generation": 1,
                    "seq": self.seq,
                }
            )

    def frame(self, text: str) -> None:
        self.seq += 1
        self.push(
            {
                "frame": text,
                "seq": self.seq,
                "venue": "BINANCE",
                "segment": "USD_M",
                "generation": 1,
            }
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"segment": "BYBIT_LINEAR"},
        {"state": "OTHER"},
        {"state": []},
        {"state": "UNKNOWN", "generation": 1},
        {"generation": 0},
        {"generation": True},
        {"seq": 0},
        {"extra": True},
    ],
)
def test_scoped_session_wire_refuses_ambiguous_or_foreign_values(
    changes: dict[str, object],
) -> None:
    payload: dict[str, object] = {
        "venue": "BINANCE",
        "segment": "USD_M",
        "state": "LIVE",
        "generation": 1,
        "seq": 1,
    }
    payload.update(changes)
    with pytest.raises(VerbRefusedError):
        decode_relay_item(item(payload))


def test_native_s4_stream_feeds_the_actual_recon_after_epoch_release(  # noqa: PLR0915 -- Trace one real lifecycle.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Recon is the existing P5 actor. Only the SafeBox transport is scripted.
    rig = recon_rig(protect=False, entry_seed="flat")

    async def scenario() -> None:  # noqa: PLR0915 -- One native stream lifetime.
        # Imported here so the measured missing native producer is an individual RED.
        from trader.sys.service.native_venue_stream import NativeVenueStreams  # noqa: PLC0415 -- Missing producer is measured as the actual test failure.

        link = ScopedMemoryLink()
        hub = StreamHub(MemoryOpener(link), rig.clock)
        scope = VenueScope(
            book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        user = BinanceUserStream(scope, hub=hub, clock=rig.clock, attribution=ATTRIBUTION)
        # NativeReconRuntime passes this exact stream in the real Recon constructor.
        rig.recon._streams = {ContractVenue.USD_M: user}
        received, decoded = asyncio.Event(), asyncio.Event()
        lost, reopened = asyncio.Event(), asyncio.Event()
        original_event, original_decode = rig.recon.on_event, user.decode_scoped

        def observe_event(event: object) -> None:
            original_event(event)
            if isinstance(event, OrderEvent):
                received.set()
            elif isinstance(event, StreamState):
                if not event.connected:
                    lost.set()
                elif lost.is_set():
                    reopened.set()

        def observe_decode(
            text: str, *, received_mono_ns: int, received_utc_ns: int
        ) -> FrameVerdict:
            result = original_decode(
                text, received_mono_ns=received_mono_ns, received_utc_ns=received_utc_ns
            )
            decoded.set()
            return result

        monkeypatch.setattr(rig.recon, "on_event", observe_event)
        monkeypatch.setattr(user, "decode_scoped", observe_decode)
        failures: list[BaseException] = []
        owner = NativeVenueStreams({scope: user}, on_failure=failures.append)
        owner.bind(scope, rig.recon)
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                assert await owner.open()
                epoch = user.epoch
                assert rig.recon._gap_epochs[ContractVenue.USD_M] == epoch
                link.frame(order_frame(1))
                await decoded.wait()
                assert BTC_UM not in rig.recon._quick_keys
                assert not received.is_set()
                full = await rig.recon.full("TEST", boot=True)
                assert full is not None
                assert full.consistent
                assert rig.recon.release_streams() == (ContractVenue.USD_M,)
                await received.wait()
                assert BTC_UM in rig.recon._quick_keys
                link.gap()
                await lost.wait()
                await reopened.wait()
                assert ContractVenue.USD_M in rig.recon._stale
                assert user.epoch > epoch
                assert not user.release(epoch)
                assert rig.recon._gap_epochs[ContractVenue.USD_M] == user.epoch
        finally:
            await owner.close()
            await hub.reap()
        assert owner.release_ready
        assert hub.release_ready
        assert failures == []

    asyncio.run(scenario())


def test_cancelled_s4_retires_the_stream_consumer_without_owning_the_relay() -> None:
    from trader.sys.service.native_venue_stream import NativeVenueStreams  # noqa: PLC0415 -- The causal producer is under measurement.

    rig = recon_rig(protect=False, entry_seed="flat")

    async def scenario() -> None:
        arrived, resume = asyncio.Event(), asyncio.Event()

        class WaitingOpener:
            async def open(self, *, deadline_ns: int) -> MemoryLink:
                del deadline_ns
                arrived.set()
                await resume.wait()
                return MemoryLink()

        hub = StreamHub(WaitingOpener(), rig.clock)
        scope = VenueScope(
            book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        user = BinanceUserStream(scope, hub=hub, clock=rig.clock, attribution=ATTRIBUTION)
        rig.recon._streams = {ContractVenue.USD_M: user}
        failures: list[BaseException] = []
        owner = NativeVenueStreams({scope: user}, on_failure=failures.append)
        owner.bind(scope, rig.recon)
        task = asyncio.create_task(owner.open())
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await arrived.wait()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert owner.release_ready
                assert not hub.closed
                assert user.closed
        finally:
            resume.set()
            await hub.reap()
        assert hub.release_ready
        assert failures == []

    asyncio.run(scenario())


def test_s4_cannot_accept_opened_after_the_relay_already_reported_a_gap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from trader.sys.service.native_venue_stream import NativeVenueStreams  # noqa: PLC0415 -- Causal race witness.

    rig = recon_rig(protect=False, entry_seed="flat")

    async def scenario() -> None:
        link = ScopedMemoryLink()
        hub = StreamHub(MemoryOpener(link), rig.clock)
        scope = VenueScope(
            book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        user = BinanceUserStream(scope, hub=hub, clock=rig.clock, attribution=ATTRIBUTION)
        rig.recon._streams = {ContractVenue.USD_M: user}
        original = rig.recon.on_event
        first_revision: list[int] = []

        def inject_real_relay_gap(event: object) -> None:
            original(event)
            if isinstance(event, StreamState) and event.connected and not first_revision:
                assert user._subscription is not None
                first_revision.append(user._subscription.revision)
                link.gap()

        monkeypatch.setattr(rig.recon, "on_event", inject_real_relay_gap)
        failures: list[BaseException] = []
        owner = NativeVenueStreams({scope: user}, on_failure=failures.append)
        owner.bind(scope, rig.recon)
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                assert await owner.open()
                assert user._subscription is not None
                assert first_revision
                assert user._subscription.revision > first_revision[0]
                assert user.delivery_current(user.delivery_token)
                assert rig.recon._gap_epochs[ContractVenue.USD_M] == user.epoch
        finally:
            await owner.close()
            await hub.reap()

    asyncio.run(scenario())


def test_real_stream_consumer_failure_reaches_the_runtime_owner_and_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from trader.sys.service.native_venue_stream import NativeVenueStreams  # noqa: PLC0415 -- Causal consumer test.

    rig = recon_rig(protect=False, entry_seed="flat")

    async def scenario() -> None:
        link = ScopedMemoryLink()
        hub = StreamHub(MemoryOpener(link), rig.clock)
        scope = VenueScope(
            book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        user = BinanceUserStream(scope, hub=hub, clock=rig.clock, attribution=ATTRIBUTION)
        rig.recon._streams = {ContractVenue.USD_M: user}
        original = rig.recon.on_event
        failure = RuntimeError("actual Recon event handling failed")
        observed: list[BaseException] = []
        arrived = asyncio.Event()

        def failed_event(event: object) -> None:
            if isinstance(event, OrderEvent):
                raise failure
            original(event)

        def failed_runtime(error: BaseException) -> None:
            observed.append(error)
            arrived.set()

        monkeypatch.setattr(rig.recon, "on_event", failed_event)
        owner = NativeVenueStreams({scope: user}, on_failure=failed_runtime)
        owner.bind(scope, rig.recon)
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                assert await owner.open()
                assert user.release(user.epoch)
                link.frame(order_frame(1))
                await arrived.wait()
                assert observed == [failure]
                assert observed[0] is failure
                assert ContractVenue.USD_M in rig.recon._stale
                with pytest.raises(ExceptionGroup) as retirement:
                    await owner.close()
                assert failure in retirement.value.exceptions
                assert not owner.release_ready
        finally:
            await hub.reap()
        assert hub.release_ready

    asyncio.run(scenario())


@pytest.mark.parametrize("bad_frame", [False, True])
def test_scoped_gap_remains_stale_until_the_new_session_snapshot_arrives(  # noqa: PLR0915 -- One held snapshot lifetime.
    monkeypatch: pytest.MonkeyPatch, *, bad_frame: bool
) -> None:
    from trader.sys.service.native_venue_stream import NativeVenueStreams  # noqa: PLC0415 -- Original stream owner.

    rig = recon_rig(protect=False, entry_seed="flat")

    async def scenario() -> None:
        requested, release, reopened = asyncio.Event(), asyncio.Event(), asyncio.Event()

        class HeldSnapshotLink(ScopedMemoryLink):
            def __init__(self) -> None:
                super().__init__()
                self.scope_requests = 0

            async def send(self, body: bytes) -> None:
                payload = json.loads(body)["payload"]
                if set(payload) == {"venue", "segment"}:
                    self.scope_requests += 1
                    if self.scope_requests == 2:
                        requested.set()
                        await release.wait()
                await super().send(body)

        link = HeldSnapshotLink()
        hub = StreamHub(MemoryOpener(link), rig.clock)
        scope = VenueScope(
            book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        user = BinanceUserStream(scope, hub=hub, clock=rig.clock, attribution=ATTRIBUTION)
        rig.recon._streams = {ContractVenue.USD_M: user}
        original = rig.recon.on_event
        saw_gap = False
        premature: list[StreamState] = []

        def observe(event: object) -> None:
            nonlocal saw_gap
            original(event)
            if isinstance(event, StreamState) and not event.connected:
                saw_gap = True
            elif isinstance(event, StreamState) and event.connected and saw_gap:
                if not release.is_set():
                    premature.append(event)
                reopened.set()

        monkeypatch.setattr(rig.recon, "on_event", observe)
        failures: list[BaseException] = []
        owner = NativeVenueStreams({scope: user}, on_failure=failures.append)
        owner.bind(scope, rig.recon)
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                assert await owner.open()
                if bad_frame:
                    link.frame("not json")
                else:
                    link.gap()
                await requested.wait()
                assert saw_gap
                assert ContractVenue.USD_M in rig.recon._stale
                assert rig.recon.release_streams() == ()
                assert ContractVenue.USD_M in rig.recon._stale
                assert premature == []
                release.set()
                await reopened.wait()
                assert premature == []
                assert failures == []
        finally:
            release.set()
            await owner.close()
            await hub.reap()
        assert owner.release_ready
        assert hub.release_ready

    asyncio.run(scenario())
