"""Guard receipt age is taken from actual frames on the original native stream."""

import asyncio
import json
from pathlib import Path

import pytest

from tests.safebox.guard.support import rig as guard_rig
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.service.test_binance_capabilities import _native_parts, _publish_data
from trader.adapters.base.sbox_verbs import HubSignal, StreamHub, StreamItem
from trader.config.keys import RISK_GUARD_FACTS_MAX_AGE_MS
from trader.sys.service.guard_stream import NativeGuardFacts
from trader.sys.service.native_binance_stage import NativeBinanceStage
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue
from trader_safebox.wire import Venue


class GuardLink:
    """Wire transport only; publications come from the existing Guard producer."""

    def __init__(self) -> None:
        self.inbox: asyncio.Queue[bytes] = asyncio.Queue()

    async def send(self, body: bytes) -> None:
        request = json.loads(body)
        if request["verb"] == "guard.facts":
            self.inbox.put_nowait(
                canonical_bytes({"v": 1, "verb": "guard.facts", "payload": {"subscribed": True}})
            )

    async def receive(self) -> bytes:
        return await self.inbox.get()

    async def close(self) -> None:
        pass

    def publish(self, raw: bytes, digest: str) -> None:
        self.inbox.put_nowait(
            canonical_bytes(
                {
                    "v": 1,
                    "verb": "guard.facts",
                    "payload": {"facts": json.loads(raw), "sha256": digest},
                }
            )
        )


class Opener:
    def __init__(self, link: GuardLink) -> None:
        self.link = link

    async def open(self, *, deadline_ns: int) -> GuardLink:
        assert deadline_ns > 0
        return self.link


def test_stale_actual_guard_frame_can_be_reobserved_without_deadline_renewal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with handoff_rig(directory) as current:
        _publish_data(monkeypatch)

        async def scenario() -> None:
            async with _native_parts(tmp_path / "market", current) as (capabilities, clock):
                bundle, source, hub = capabilities._bundle, capabilities._source, capabilities._hub
                metadata = capabilities._registry
                settings = metadata.source._settings
                assert await hub._universe.read_once(ContractVenue.COIN_M)
                link = GuardLink()
                stream_hub = StreamHub(Opener(link), clock)
                guard = NativeGuardFacts(stream_hub)
                listener = stream_hub.subscribe_guard()
                guard.start()
                failures: list[BaseException] = []
                owner = NativeBinanceStage(
                    settings,
                    current.runtime,
                    bundle,
                    source,
                    hub,
                    guard,
                    metadata,
                    scope=capabilities._scope,
                    on_failure=failures.append,
                )
                producer = guard_rig(Venue.BINANCE)
                try:
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        assert await listener.get() == HubSignal(opened=True)
                        producer.clock.now_ns = bundle.exchange_time.corrected_utc_ns()
                        first = producer.publish()
                        link.publish(first.raw, first.sha256)
                        assert isinstance(await listener.get(), StreamItem)
                        _, first_receipt = guard.facts_with_receipt()
                        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                        clock.advance_ns(settings.get(RISK_GUARD_FACTS_MAX_AGE_MS) * 1_000_000 + 1)
                        assert await owner.prepare(deadline_ns=deadline) is None
                        assert owner.status == "GUARD_UNKNOWN"
                        assert owner.seed is owner.streams is None
                        producer.clock.now_ns = bundle.exchange_time.corrected_utc_ns()
                        second = producer.publish()
                        link.publish(second.raw, second.sha256)
                        assert isinstance(await listener.get(), StreamItem)
                        _, second_receipt = guard.facts_with_receipt()
                        assert second_receipt > first_receipt
                        assert second.facts.facts_seq > first.facts.facts_seq
                        assert await owner.prepare(deadline_ns=deadline) is not None
                        assert owner._deadline_ns == deadline
                finally:
                    await owner.close()
                    await guard.close()
                    listener.close()
                    await stream_hub.reap()
                assert not failures
                assert owner.release_ready
                assert stream_hub.release_ready

        asyncio.run(scenario())
