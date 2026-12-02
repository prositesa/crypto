"""A real local frame checks the original rate reservation before any byte."""

from __future__ import annotations

import asyncio
import inspect
import struct
from dataclasses import replace
from typing import TYPE_CHECKING, Any, cast

import pytest

import trader.adapters.base.sbox_client as client_module
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_trade_face import declared
from tests.unit.transport.test_sbox_client import _reply, _request
from trader.adapters.base.sbox_client import (
    ChannelFailureError,
    ChannelLimits,
    ChannelPhase,
    ClientRefusedError,
    ImagePeerPin,
    PeerMode,
    SignedVenueClient,
    request_frame,
)
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.trade_endpoints import row_for
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.sys.service.trade_rates import GovernorRateSource
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GateEffect, GateOutcome, GateOutcomeKind, SentAnswer, encode
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("lowered", [False, True])
def test_rate_change_after_connection_before_frame_uses_the_original_ticket(  # noqa: PLR0915 -- One connection and ticket lifecycle.
    tmp_path: Path, lowered: bool
) -> None:
    """This enters at the framing seam; it does not assert peer authentication."""

    async def exercise() -> None:  # noqa: PLR0915 -- Keep the physical frame and policy change in one lifetime.
        clock = ManualClock(0)
        governor = RateGovernor(
            {VenueId.BINANCE: VenueRatePolicy(100, 1.0, 2, 0.5)}, clock, WeightBudget
        )
        rates = GovernorRateSource(governor)
        row = row_for(ContractVenue.USD_M, WriteOperation.ORDER_NEW)
        deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        permit = await rates.acquire(row, effect=GateEffect.RISK_INCREASING, deadline_ns=deadline)
        assert permit is not None
        wire = replace(
            _request(),
            endpoint_id=row.endpoint_id,
            segment=ContractVenue.USD_M.value,
            intent_id="SYNTHETIC_RATE_INTENT",
            envelope=declared(),
        )
        data, request_id = request_frame(wire)
        connected, proceed, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()
        received: list[bytes] = []

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                received.append(await reader.read(4))
                if received[-1]:
                    length = struct.unpack("!I", received[-1])[0]
                    assert await reader.readexactly(length) == data
                    reply = _reply()
                    writer.write(struct.pack("!I", len(reply)) + reply)
                    await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()
                finished.set()

        path = tmp_path / "rate.sock"
        listener = await asyncio.start_unix_server(server, path=str(path))

        async def send() -> None:
            reader, writer = await asyncio.open_unix_connection(str(path))
            connected.set()
            try:
                await proceed.wait()
                make_guard = getattr(rates, "send_permit", None)
                scope = VenueScope(
                    book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
                )
                guard = make_guard(permit, wire, scope=scope) if callable(make_guard) else None
                client = SignedVenueClient(clock, profile_source=None, live_lock=None)
                kwargs: dict[str, Any] = {"send_by_ns": deadline}
                if "before_send" in inspect.signature(client._roundtrip).parameters:
                    kwargs["before_send"] = guard
                call = client._roundtrip(
                    reader,
                    writer,
                    data,
                    request_id,
                    ChannelLimits(100, 1000, 65536),
                    deadline,
                    **kwargs,
                )
                if lowered:
                    with pytest.raises(ClientRefusedError):
                        await call
                else:
                    assert (await call).outcome is GateOutcomeKind.REFUSED
            finally:
                writer.close()
                await writer.wait_closed()

        task = asyncio.create_task(send())
        try:
            await asyncio.wait_for(connected.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            if lowered:
                governor.adopt_policy(VenueId.BINANCE, VenueRatePolicy(100, 1.0, 1, 0.5))
            proceed.set()
            await task
        finally:
            proceed.set()
            await asyncio.gather(task, return_exceptions=True)
            await asyncio.wait_for(finished.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            listener.close()
            await listener.wait_closed()
            print("P6_RATE_FRAME_HEADER_BYTES", len(received[0]) if received else 0)  # noqa: T201 -- Actual framing evidence without payloads.
            if received and received[0]:
                rates.settle(permit, None)
            else:
                rates.release(permit)
        assert received == ([b""] if lowered else [struct.pack("!I", len(data))])
        assert governor.snapshot(VenueId.BINANCE).open_tickets == 0

    asyncio.run(exercise())


@pytest.mark.parametrize("failure", [OSError("close failed"), TimeoutError("close timed out")])
def test_frame_cleanup_error_remains_visible(failure: Exception) -> None:
    """A fault-injected local writer only; this makes no peer or delivery claim."""

    class FailingClose:
        def close(self) -> None:
            pass

        async def wait_closed(self) -> None:
            raise failure

    with pytest.raises(type(failure)):
        asyncio.run(
            SignedVenueClient._close(
                cast("asyncio.StreamWriter", FailingClose()), ChannelLimits(100, 1000, 65536)
            )
        )


@pytest.mark.parametrize("cancelled", [False, True])
def test_wrong_peer_and_retirement_failure_are_both_observable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cancelled: bool
) -> None:
    """Real peer refusal and an injected close fault remain independent."""

    async def exercise() -> None:
        done = asyncio.Event()
        received: list[bytes] = []
        failure = (
            asyncio.CancelledError("close cancelled")
            if cancelled
            else OSError("original close failure")
        )
        original_open = asyncio.open_unix_connection

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                received.append(await reader.read())
            finally:
                writer.close()
                await writer.wait_closed()
                done.set()

        class WriterWithFailedRetirement:
            def __init__(self, original: asyncio.StreamWriter) -> None:
                self.original = original

            def get_extra_info(self, name: str) -> object:
                return self.original.get_extra_info(name)

            def close(self) -> None:
                self.original.close()

            async def wait_closed(self) -> None:
                await self.original.wait_closed()
                raise failure

        async def open_with_fault(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
            reader, writer = await original_open(path)
            return reader, cast("asyncio.StreamWriter", WriterWithFailedRetirement(writer))

        path = tmp_path / "retirement.sock"
        listener = await asyncio.start_unix_server(server, path=str(path))
        monkeypatch.setattr(client_module, "_SOCKET_PATH", str(path))
        monkeypatch.setattr(asyncio, "open_unix_connection", open_with_fault)
        failures: list[BaseException] = []
        client = SignedVenueClient(
            ManualClock(0),
            profile_source=None,
            live_lock=None,
            on_retirement_failure=failures.append,
        )
        data, request_id = request_frame(_request())
        deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        try:
            expected = asyncio.CancelledError if cancelled else ClientRefusedError
            with pytest.raises(expected) as captured:
                await client._exchange(
                    data,
                    request_id,
                    ImagePeerPin(PeerMode.UID, 1010),
                    ChannelLimits(100, 1000, 65536),
                    deadline,
                    send_by_ns=deadline,
                )
            if cancelled:
                assert isinstance(captured.value.__context__, ClientRefusedError)
            else:
                assert "PEER_REFUSED" in str(captured.value)
            await asyncio.wait_for(done.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert received == [b""]
            assert client.retirement_failure is failure
            assert failures == [failure]
            with pytest.raises(ClientRefusedError, match="RETIREMENT_UNCONFIRMED"):
                await client.write(_request(), send_by_ns=deadline, deadline_ns=deadline)
        finally:
            listener.close()
            await listener.wait_closed()

    asyncio.run(exercise())


@pytest.mark.parametrize("reply_sent", [False, True])
def test_framing_result_and_retirement_error_are_independent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reply_sent: bool
) -> None:
    """Real local frames only: the peer check is deliberately outside this component witness."""

    async def exercise() -> None:
        received: list[bytes] = []
        done = asyncio.Event()
        failure = OSError("original close fault")
        failures: list[BaseException] = []
        original_open = asyncio.open_unix_connection
        data, request_id = request_frame(_request())
        sent = GateOutcome(
            request_id=request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(status=200, rate_headers={}, body="{}", sign_ts=1),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )
        reply = canonical_bytes(
            {"v": 1, "verb": "gate.write", "payload": loads_strict(encode(sent))}
        )

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                size = struct.unpack("!I", await reader.readexactly(4))[0]
                received.append(await reader.readexactly(size))
                if reply_sent:
                    writer.write(struct.pack("!I", len(reply)) + reply)
                    await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()
                done.set()

        class WriterWithFailedRetirement:
            def __init__(self, original: asyncio.StreamWriter) -> None:
                self.original = original

            def write(self, data: bytes) -> None:
                self.original.write(data)

            async def drain(self) -> None:
                await self.original.drain()

            def close(self) -> None:
                self.original.close()

            async def wait_closed(self) -> None:
                await self.original.wait_closed()
                raise failure

        async def open_with_fault(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
            reader, writer = await original_open(path)
            return reader, cast("asyncio.StreamWriter", WriterWithFailedRetirement(writer))

        path = tmp_path / "result-retirement.sock"
        listener = await asyncio.start_unix_server(server, path=str(path))
        monkeypatch.setattr(client_module, "_SOCKET_PATH", str(path))
        monkeypatch.setattr(asyncio, "open_unix_connection", open_with_fault)
        # This isolates framed outcome preservation; the real kernel peer check has separate tests.
        monkeypatch.setattr(SignedVenueClient, "_check_peer", lambda *_args: None)
        client = SignedVenueClient(
            ManualClock(0),
            profile_source=None,
            live_lock=None,
            on_retirement_failure=failures.append,
        )
        deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        async def exchange() -> GateOutcome:
            return await client._exchange(
                data,
                request_id,
                ImagePeerPin(PeerMode.UID, 1010),
                ChannelLimits(100, 1000, 65536),
                deadline,
                send_by_ns=deadline,
            )

        try:
            if reply_sent:
                assert await exchange() == sent
            else:
                with pytest.raises(ChannelFailureError) as captured:
                    await exchange()
                assert captured.value.phase is ChannelPhase.READ
                assert captured.value.may_have_reached_gate
            await asyncio.wait_for(done.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert received == [data]
            assert failures == [failure]
            assert client.retirement_failure is failure
        finally:
            listener.close()
            await listener.wait_closed()

    asyncio.run(exercise())


def test_already_connected_frame_stays_unsent_after_retirement_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second connection is already open when the first fails retirement."""

    async def exercise() -> None:
        received: list[bytes] = []
        both_closed = asyncio.Event()
        original_open = asyncio.open_unix_connection

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                received.append(await reader.read())
            finally:
                writer.close()
                await writer.wait_closed()
                if len(received) == 2:
                    both_closed.set()

        class FailedRetirement:
            def __init__(self, writer: asyncio.StreamWriter) -> None:
                self.writer = writer

            def get_extra_info(self, name: str) -> object:
                return self.writer.get_extra_info(name)

            def close(self) -> None:
                self.writer.close()

            async def wait_closed(self) -> None:
                await self.writer.wait_closed()
                raise OSError("first connection failed retirement")

        async def open_with_fault(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
            reader, writer = await original_open(path)
            return reader, cast("asyncio.StreamWriter", FailedRetirement(writer))

        path = tmp_path / "concurrent-retirement.sock"
        listener = await asyncio.start_unix_server(server, path=str(path))
        _, pending = await original_open(str(path))
        monkeypatch.setattr(client_module, "_SOCKET_PATH", str(path))
        monkeypatch.setattr(asyncio, "open_unix_connection", open_with_fault)
        client = SignedVenueClient(ManualClock(0), profile_source=None, live_lock=None)
        data, request_id = request_frame(_request())
        deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        limits = ChannelLimits(100, 1000, 65536)
        try:
            with pytest.raises(ClientRefusedError, match="PEER_REFUSED"):
                await client._exchange(
                    data,
                    request_id,
                    ImagePeerPin(PeerMode.UID, 1010),
                    limits,
                    deadline,
                    send_by_ns=deadline,
                )
            assert isinstance(client.retirement_failure, OSError)
            with pytest.raises(ClientRefusedError, match="RETIREMENT_UNCONFIRMED"):
                await client._send(pending, data, limits, deadline)
        finally:
            pending.close()
            await pending.wait_closed()
            await asyncio.wait_for(both_closed.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            listener.close()
            await listener.wait_closed()
        assert received == [b"", b""]

    asyncio.run(exercise())
