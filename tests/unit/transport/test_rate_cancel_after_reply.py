"""Cancellation after a framed reply cannot erase the original native reply.

The test uses a local synthetic peer and deliberately bypasses authentication at the
framing seam. It proves no actual peer identity, signer, venue order, or financial effect.
"""

from __future__ import annotations

import asyncio
import hashlib
import struct
import weakref
from queue import Queue
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_trade_face import PIN, declared, expected_order, rig
from tests.unit.execution.test_venue_models import order
from tests.unit.transport.test_sbox_client import ProfileData, _admission
from trader.adapters.base import sbox_client
from trader.adapters.base.face_context import RegistryInput
from trader.adapters.base.gate_face import NativeGateData
from trader.adapters.base.sbox_client import (
    ChannelLimits,
    ChannelProfile,
    ImagePeerPin,
    PeerMode,
    SignedVenueClient,
)
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, SentAnswer, WriteRequest, encode
from trader_domain.linear_write import frame_sha256

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.exec_ids import DispatchKey


@pytest.mark.parametrize("native_slot", [True, False], ids=["native-slot", "direct"])
def test_cancel_after_decoded_sent_retains_native_reply_and_retirement_debt(  # noqa: C901, PLR0915 -- One owned cancellation and connection lifecycle.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, native_slot: bool
) -> None:
    async def exercise() -> None:  # noqa: PLR0915 -- Keep the peer and reply owner in one lifecycle.
        done = asyncio.Event()
        closing = asyncio.Event()
        release = asyncio.Event()
        original_open = asyncio.open_unix_connection
        owned_writers: list[asyncio.StreamWriter] = []
        retirements: list[HeldRetirement] = []
        received: list[bytes] = []
        failures: list[BaseException] = []
        proposed = order(envelope=declared())
        parts = rig(proposed, expected_order())
        clock = ManualClock(0)
        limits = ChannelLimits(100, 1000, 65536)
        profile = ProfileData(ChannelProfile(ImagePeerPin(PeerMode.UID, 1010), limits))
        client = SignedVenueClient(
            clock,
            profile_source=profile,
            live_lock=_admission(),
            on_retirement_failure=failures.append,
        )
        face = BinanceTradeFace(
            proposed.scope,
            clock,
            rows=WRITE_TABLE,
            gate=client,
            registry=RegistryInput(parts.registry, PIN),
            contexts=parts.contexts,
            rates=parts.rates,
        )
        native = NativeGateData(client, clock)
        signed_slot: Queue[tuple[object, DispatchKey, str, int, str]] = Queue(maxsize=1)
        signed_owner = object()
        if native_slot:
            native.bind_signed_channel(signed_slot, signed_owner)
            face.bind_native_data(native)
        assert parts.contexts.value is not None
        request_id = parts.contexts.value.request_id
        original_sent = GateOutcome(
            request_id=request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(status=200, rate_headers={}, body="{}", sign_ts=1),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )
        reply = canonical_bytes(
            {"v": 1, "verb": "gate.write", "payload": loads_strict(encode(original_sent))}
        )

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                length = struct.unpack("!I", await reader.readexactly(4))[0]
                received.append(await reader.readexactly(length))
                writer.write(struct.pack("!I", len(reply)) + reply)
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()
                done.set()

        class HeldRetirement:
            def __init__(self, writer: asyncio.StreamWriter) -> None:
                self.writer = writer
                self.close_calls = self.wait_calls = 0
                self.finished = False
                self.wait_task: weakref.ReferenceType[asyncio.Task[object]] | None = None

            def write(self, data: bytes) -> None:
                self.writer.write(data)

            async def drain(self) -> None:
                await self.writer.drain()

            def close(self) -> None:
                self.close_calls += 1
                self.writer.close()

            async def wait_closed(self) -> None:
                self.wait_calls += 1
                current = asyncio.current_task()
                assert current is not None
                self.wait_task = weakref.ref(current)
                del current
                closing.set()
                await release.wait()
                await self.writer.wait_closed()
                self.finished = True

        async def open_with_held_retirement(
            path: str,
        ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
            reader, writer = await original_open(path)
            owned_writers.append(writer)
            retirement = HeldRetirement(writer)
            retirements.append(retirement)
            return reader, cast("asyncio.StreamWriter", retirement)

        path = tmp_path / "synthetic-cancel-after-reply.sock"
        listener = await asyncio.start_unix_server(server, path=str(path))
        monkeypatch.setattr(sbox_client, "_SOCKET_PATH", str(path))
        monkeypatch.setattr(asyncio, "open_unix_connection", open_with_held_retirement)
        # The actual SO_PEERCRED test is separate; this is only the framed outcome boundary.
        monkeypatch.setattr(SignedVenueClient, "_check_peer", lambda *_args: None)
        owner_close: asyncio.Task[None] | None = None
        task = asyncio.create_task(
            face.submit_order(parts.token, proposed, deadline_ns=1_000_000_000)
        )
        try:
            await asyncio.wait_for(closing.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            # Entering close means the actual _roundtrip already decoded the complete response.
            assert len(received) == len(owned_writers) == len(retirements) == 1
            retirement = retirements[0]
            assert retirement.wait_task is not None
            original_close = retirement.wait_task()
            assert original_close is not None
            task.cancel()
            with pytest.raises(asyncio.CancelledError) as cancellation:
                await task
            # Observer cancellation leaves the original close pending, not failed.
            assert retirement.wait_task() is original_close
            assert original_close in client._retirements
            finished_before = retirement.finished
            assert not finished_before
            assert retirement.close_calls == retirement.wait_calls == 1
            ready_before_owner_close = client.release_ready
            assert not ready_before_owner_close
            assert client.retirement_failure is None
            assert failures == []
            owner_close = asyncio.create_task(client.close())
            turned = asyncio.Event()
            asyncio.get_running_loop().call_soon(turned.set)
            await turned.wait()
            assert not owner_close.done()
            ready_while_waiting = client.release_ready
            assert not ready_while_waiting
            assert original_close in client._retirements
            assert isinstance(cancellation.value, asyncio.CancelledError)
            if native_slot:
                retained = native.take(proposed.dispatch_key)
                assert retained is not None
                wire, outcome = retained
                assert type(wire) is WriteRequest
                assert wire.request_id == request_id
                assert outcome == original_sent
                assert original_sent.sent is not None
                assert signed_slot.get_nowait() == (
                    signed_owner,
                    proposed.dispatch_key,
                    frame_sha256(wire),
                    original_sent.sent.sign_ts,
                    hashlib.sha256(encode(original_sent)).hexdigest(),
                )
            assert signed_slot.empty()
            assert len(parts.rates.settled) == 1
            assert parts.rates.settled[0][1] == original_sent
            assert parts.rates.released == []
            settled = tuple(parts.rates.settled)
            release.set()
            await asyncio.wait_for(asyncio.shield(owner_close), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert retirement.wait_task() is original_close
            assert retirement.finished
            assert retirement.close_calls == retirement.wait_calls == 1
            assert client.release_ready
            assert client.retirement_failure is None
            assert failures == []
            assert len(received) == len(owned_writers) == len(retirements) == 1
            assert tuple(parts.rates.settled) == settled
            assert parts.rates.released == []
            assert signed_slot.empty()
        finally:
            release.set()
            if not task.done():
                task.cancel()
            try:
                await asyncio.gather(task, return_exceptions=True)
                if owner_close is None:
                    owner_close = asyncio.create_task(client.close())
                await asyncio.wait_for(
                    asyncio.shield(owner_close), FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                )
                await asyncio.wait_for(done.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            finally:
                listener.close()
                await listener.wait_closed()

    asyncio.run(exercise())
