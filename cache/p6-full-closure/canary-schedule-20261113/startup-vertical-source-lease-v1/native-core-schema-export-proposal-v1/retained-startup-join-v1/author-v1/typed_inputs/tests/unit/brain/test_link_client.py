"""B6 core-link DATA, native UNIX denial/framing and bounded cleanup controls.

Ordinary Linux tests do NOT fake core uid1001 or manufacture an acknowledged
client. A separate ROOT-controlled uid1001/server +runner fixture must exercise
the authenticated positive route; these tests carry no router/CLI/attest claim.
"""

import asyncio
import errno
import inspect
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.unit.brain.test_wire import call_request
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_wire import (
    LINK_VERBS_TO_RUNNER,
    FrameError,
    FrameFault,
    LinkFrame,
    LinkVerb,
    RunnerHello,
    decode_frame,
    encode_frame,
)
from trader_harness.supervisor.link import (
    BrainLinkClient,
    LinkRefusedError,
    _check_hello_echo,
    _close_writer,
    _FrameRate,
    _read_frame,
)


class FixtureClock:
    def __init__(self) -> None:
        self.value = 0

    def now_utc_ns(self) -> int:
        return 0

    def now_utc(self) -> datetime:
        return datetime(1970, 1, 1, tzinfo=UTC)

    def monotonic_ns(self) -> int:
        return self.value


def hello() -> RunnerHello:
    # Synthetic protocol metadata only, not a measured vendor release pin.
    return RunnerHello(
        provider_id=ProviderId.GROK_CLI,
        cli_version="1.0.52",
        tree_sha256="a" * 64,
        start_nonce="0123456789abcdef0123456789abcdef",
    )


def test_pure_exact_echo_cannot_acknowledge_a_client() -> None:
    raw = encode_frame(LinkFrame(LinkVerb.HELLO, hello()))
    client = BrainLinkClient(hello(), FixtureClock(), frame_timeout_ms=100)
    _check_hello_echo(raw, raw)
    assert not client.acknowledged


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider_id", ProviderId.CLAUDE_CLI),
        ("cli_version", "1.0.53"),
        ("tree_sha256", "b" * 64),
        ("start_nonce", "fedcba9876543210fedcba9876543210"),
    ],
)
def test_echo_requires_every_original_hello_coordinate(field: str, value: object) -> None:
    original = hello()
    changed = original.model_copy(update={field: value})
    raw = encode_frame(LinkFrame(LinkVerb.HELLO, changed))
    expected = encode_frame(LinkFrame(LinkVerb.HELLO, original))
    with pytest.raises(LinkRefusedError, match="hello echo differs"):
        _check_hello_echo(raw, expected)


def test_a_native_application_request_is_not_a_hello_ack() -> None:
    raw = encode_frame(LinkFrame(LinkVerb.CALL_REQUEST, call_request()))
    expected = encode_frame(LinkFrame(LinkVerb.HELLO, hello()))
    with pytest.raises(FrameError) as caught:
        _check_hello_echo(raw, expected)
    assert caught.value.fault is FrameFault.UNKNOWN_VERB


def test_a_late_hello_remains_forbidden_by_the_application_direction() -> None:
    raw = encode_frame(LinkFrame(LinkVerb.HELLO, hello()))
    _check_hello_echo(raw, raw)  # DATA-only handshake phase.
    with pytest.raises(FrameError) as caught:
        decode_frame(raw, accept=LINK_VERBS_TO_RUNNER)
    assert caught.value.fault is FrameFault.UNKNOWN_VERB


def test_constructor_exposes_no_peer_or_ack_authority_injection() -> None:
    assert tuple(inspect.signature(BrainLinkClient).parameters) == (
        "hello",
        "clock",
        "frame_timeout_ms",
        "endpoint",
    )


@pytest.mark.parametrize("milliseconds", [0, -1, True, 10**1000])
def test_invalid_explicit_timeout_is_refused_without_io(milliseconds: int) -> None:
    with pytest.raises(LinkRefusedError):
        BrainLinkClient(hello(), FixtureClock(), frame_timeout_ms=milliseconds)


def test_a_relative_endpoint_is_not_accepted() -> None:
    with pytest.raises(LinkRefusedError, match="absolute UNIX endpoint required"):
        BrainLinkClient(hello(), FixtureClock(), frame_timeout_ms=100, endpoint=Path("sock"))


def test_missing_timeout_stays_held_and_does_not_retry() -> None:
    async def run() -> None:
        client = BrainLinkClient(hello(), FixtureClock())
        with pytest.raises(LinkRefusedError, match="trusted frame timeout unavailable"):
            await client.connect()
        with pytest.raises(LinkRefusedError, match="core link already used"):
            await client.connect()
        assert not client.acknowledged
        await client.aclose()

    asyncio.run(run())


def test_send_receive_and_close_cannot_donate_a_pre_ack_call() -> None:
    async def run() -> None:
        client = BrainLinkClient(hello(), FixtureClock(), frame_timeout_ms=100)
        with pytest.raises(LinkRefusedError, match="hello not acknowledged"):
            await client.receive()
        with pytest.raises(LinkRefusedError, match="hello not acknowledged"):
            await client.send(LinkFrame(LinkVerb.HELLO, hello()))
        await client.aclose()
        await client.aclose()
        with pytest.raises(LinkRefusedError, match="core link already used"):
            await client.connect()
        assert not client.acknowledged

    asyncio.run(run())


def test_real_wrong_uid_core_receives_zero_hello_and_only_one_connection(tmp_path: Path) -> None:
    async def run() -> None:
        # The official ordinary gate is uid1000. No fake peer credentials here.
        assert os.geteuid() != 1001
        received: list[bytes] = []
        done: asyncio.Future[None] = asyncio.get_running_loop().create_future()

        async def accept(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                received.append(await asyncio.wait_for(reader.read(1), 2))
            finally:
                writer.close()
                await asyncio.wait_for(writer.wait_closed(), 1)
                done.set_result(None)

        path = tmp_path / "b"
        server = await asyncio.start_unix_server(accept, path=str(path))
        async with server:
            client = BrainLinkClient(hello(), FixtureClock(), frame_timeout_ms=100, endpoint=path)
            with pytest.raises(LinkRefusedError, match="core link unavailable") as caught:
                await client.connect()
            assert "fixture" not in str(caught.value)
            with pytest.raises(LinkRefusedError, match="core link already used"):
                await client.connect()
            await asyncio.wait_for(done, 2)
            assert received == [b""]
            assert not client.acknowledged
            await client.aclose()

    asyncio.run(run())


@asynccontextmanager
async def raw_unix_stream(
    path: Path,
    data: bytes,
    *,
    hold: bool = False,
) -> AsyncIterator[tuple[asyncio.StreamReader, asyncio.StreamWriter]]:
    """Actual UNIX bytes for untrusted framing/cleanup, NEVER authenticated client state."""
    release = asyncio.Event()
    sent: asyncio.Future[None] = asyncio.get_running_loop().create_future()
    done: asyncio.Future[None] = asyncio.get_running_loop().create_future()

    async def accept(_reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            writer.write(data)
            await writer.drain()
            sent.set_result(None)
            if hold:
                await release.wait()
        finally:
            writer.close()
            with suppress(ConnectionError):
                await asyncio.wait_for(writer.wait_closed(), 1)
            done.set_result(None)

    server = await asyncio.start_unix_server(accept, path=str(path))
    reader, writer = await asyncio.open_unix_connection(str(path))
    native_wait_closed = writer.wait_closed
    try:
        await asyncio.wait_for(sent, 2)
        yield reader, writer
    finally:
        release.set()
        writer.close()
        with suppress(ConnectionError):
            await asyncio.wait_for(native_wait_closed(), 1)
        server.close()
        await server.wait_closed()
        await asyncio.wait_for(done, 2)


def test_actual_unix_framing_keeps_hello_data_untrusted(tmp_path: Path) -> None:
    async def run() -> None:
        raw = encode_frame(LinkFrame(LinkVerb.HELLO, hello()))
        async with raw_unix_stream(tmp_path / "b", raw) as (reader, _writer):
            got = await _read_frame(reader, 1)
            assert got == raw
            _check_hello_echo(got, raw)
            client = BrainLinkClient(hello(), FixtureClock(), frame_timeout_ms=100)
            assert not client.acknowledged

    asyncio.run(run())


@pytest.mark.parametrize(
    ("data", "partial"),
    [(b"", b""), (b"\x00\x01", b"\x00\x01"), (b"\x00\x00\x00\x03{", b"{")],
    ids=["eof", "partial-header", "partial-body"],
)
def test_actual_unix_eof_and_truncation_never_make_a_frame(
    tmp_path: Path,
    data: bytes,
    partial: bytes,
) -> None:
    async def run() -> None:
        async with raw_unix_stream(tmp_path / "b", data) as (reader, _writer):
            with pytest.raises(asyncio.IncompleteReadError) as caught:
                await _read_frame(reader, 1)
            assert caught.value.partial == partial

    asyncio.run(run())


def test_native_frame_cap_is_checked_before_waiting_for_an_oversized_body(tmp_path: Path) -> None:
    async def run() -> None:
        # 524289 bytes, one above the primary512KiB. Body is never sent.
        async with raw_unix_stream(tmp_path / "b", b"\x00\x08\x00\x01", hold=True) as (
            reader,
            _writer,
        ):
            with pytest.raises(FrameError) as caught:
                await _read_frame(reader, 1)
            assert caught.value.fault is FrameFault.TOO_LARGE

    asyncio.run(run())


@pytest.mark.parametrize("data", [b"\x00", b"\x00\x00\x00\x03{"], ids=["header", "body"])
def test_actual_partial_frame_has_one_bounded_deadline(tmp_path: Path, data: bytes) -> None:
    async def run() -> None:
        async with raw_unix_stream(tmp_path / "b", data, hold=True) as (reader, _writer):
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(_read_frame(reader, 0.02), 1)

    asyncio.run(run())


def test_native_read_cancellation_is_not_converted_to_a_frame(tmp_path: Path) -> None:
    async def run() -> None:
        async with raw_unix_stream(tmp_path / "b", b"", hold=True) as (reader, _writer):
            task = asyncio.create_task(_read_frame(reader, 1))
            await asyncio.sleep(0)  # Scheduling only, not a wall-clock probe.
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(run())


@pytest.mark.parametrize("cancel", [False, True], ids=["timeout", "cancel"])
def test_bounded_close_aborts_actual_transport_and_closes_the_fd(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cancel: bool,
) -> None:
    async def run() -> None:
        async with raw_unix_stream(tmp_path / "b", b"", hold=True) as (_reader, writer):
            entered = asyncio.Event()
            never = asyncio.Event()
            aborts: list[None] = []
            transport = writer.transport
            native_abort = transport.abort
            descriptor = writer.get_extra_info("socket").fileno()

            async def hung_waiter() -> None:
                entered.set()
                await never.wait()

            def abort() -> None:
                aborts.append(None)
                native_abort()

            monkeypatch.setattr(writer, "wait_closed", hung_waiter)
            monkeypatch.setattr(transport, "abort", abort)
            task = asyncio.create_task(_close_writer(writer, 0.02))
            await asyncio.wait_for(entered.wait(), 1)
            if cancel:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                await asyncio.wait_for(task, 1)
            assert aborts == [None]
            await asyncio.sleep(0)  # Let native abort release its socket.
            with pytest.raises(OSError, match="Bad file descriptor") as caught:
                os.fstat(descriptor)
            assert caught.value.errno == errno.EBADF

    asyncio.run(run())


def test_frame_rate_enforces_ten_per_rolling_second_without_sleep_or_retry() -> None:
    clock = FixtureClock()
    rate = _FrameRate(clock)
    for _ in range(10):
        rate.take()
    with pytest.raises(LinkRefusedError, match="link frame rate exceeded"):
        rate.take()
    clock.value = 999_999_999
    with pytest.raises(LinkRefusedError, match="link frame rate exceeded"):
        rate.take()
    clock.value = 1_000_000_000
    rate.take()


def test_backwards_clock_refuses_a_frame() -> None:
    clock = FixtureClock()
    rate = _FrameRate(clock)
    clock.value = 2
    rate.take()
    clock.value = 1
    with pytest.raises(LinkRefusedError, match="invalid monotonic reading"):
        rate.take()


def test_bool_clock_is_not_a_monotonic_measurement() -> None:
    clock = FixtureClock()
    clock.value = True
    with pytest.raises(LinkRefusedError, match="invalid monotonic reading"):
        _FrameRate(clock).take()


def test_an_invalid_constructed_hello_is_refused_without_echoing_its_value() -> None:
    poisoned = hello().model_copy(update={"tree_sha256": "CANARY-invalid-tree"})
    with pytest.raises(LinkRefusedError, match="invalid native hello") as caught:
        BrainLinkClient(poisoned, FixtureClock(), frame_timeout_ms=100)
    assert "CANARY" not in str(caught.value)
    assert not caught.value.__cause__


def test_actual_unix_idle_before_first_byte_does_not_spend_the_frame_deadline(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        # Framing DATA only: no authenticated uid1001 peer or acknowledged client.
        raw = encode_frame(LinkFrame(LinkVerb.CALL_REQUEST, call_request()))
        frame_seconds = 0.25
        idle_seconds = 1.0
        release = asyncio.Event()
        reading = asyncio.Event()
        done: asyncio.Future[None] = asyncio.get_running_loop().create_future()

        async def accept(_reader: asyncio.StreamReader, peer: asyncio.StreamWriter) -> None:
            try:
                await release.wait()
                peer.write(raw)
                await peer.drain()
            finally:
                peer.close()
                with suppress(ConnectionError):
                    await asyncio.wait_for(peer.wait_closed(), 1)
                done.set_result(None)

        path = tmp_path / "idle"
        server = await asyncio.start_unix_server(accept, path=str(path))
        reader, writer = await asyncio.open_unix_connection(str(path))

        async def read_started() -> bytes:
            reading.set()
            return await _read_frame(reader, frame_seconds)

        task = asyncio.create_task(read_started())
        try:
            await asyncio.wait_for(reading.wait(), 2)
            # A fixed real silence exceeds the explicit frame budget fourfold.
            # There is no partial prefix until this interval has elapsed.
            await asyncio.sleep(idle_seconds)
            release.set()
            received = await asyncio.wait_for(task, 2)
            assert received == raw
            frame = decode_frame(received, accept=LINK_VERBS_TO_RUNNER)
            assert frame == LinkFrame(LinkVerb.CALL_REQUEST, call_request())
        finally:
            release.set()
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            writer.close()
            with suppress(ConnectionError):
                await asyncio.wait_for(writer.wait_closed(), 1)
            server.close()
            await server.wait_closed()
            await asyncio.wait_for(done, 2)

    asyncio.run(run())
