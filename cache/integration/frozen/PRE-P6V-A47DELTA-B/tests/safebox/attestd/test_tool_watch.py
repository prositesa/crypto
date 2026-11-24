"""NEW B13/AMD6 kernel controls; local pipes are not CLI/SF1/S09 evidence.

Real read/write pipe endpoints and UNIX socketpair cancellation are used without
accounts, subprocesses, child identity changes, deadlines or a provider backend.
ROOT runs this new file later through the unchanged native Linux gate.
"""

import asyncio
import os
import socket
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import replace
from pathlib import Path
from typing import Final, cast

import pytest

from trader_safebox.attestd import tool_watch
from trader_safebox.attestd.tool_watch import (
    Framing,
    GrokToolWatch,
    Observation,
    StopReason,
    WatchLimits,
    watch_owned_pipe,
)

LIMITS: Final = WatchLimits(4096, 1024, 16, 7)
NONBLOCKING: Final = False


def observe(data: bytes, framing: Framing = Framing.OBJECT) -> Observation:
    watcher = GrokToolWatch(framing, LIMITS)
    result = watcher.feed(data)
    return result if result is not None else watcher.finish()


@pytest.mark.parametrize("kind", [b"tool_call", b"tool_call_update"])
@pytest.mark.parametrize("framing", list(Framing))
def test_doc_top_level_discriminators_are_latched(kind: bytes, framing: Framing) -> None:
    watcher = GrokToolWatch(framing, LIMITS)
    result = watcher.feed(b'{"type":"' + kind + b'","arguments":"opaque"}')
    assert result is not None
    assert result.reason is StopReason.TOOL_EVENT
    assert result.records == 1
    assert watcher.feed(b'{"type":"result","answer":"late clean"}') is result
    assert watcher.finish() is result
    assert result.records == 1


@pytest.mark.parametrize(
    "data",
    [
        b'{"type":"result","message":"tool_call"}',
        b'{"type":"result","nested":{"type":"tool_call"}}',
        b'{"text":"quoted \\"type\\":\\"tool_call_update\\""}',
        b'{"type":"tool_call_text"}',
        b'{"type":"TOOL_CALL"}',
        b'{"type":"result","array":[{"type":"tool_call_update"}]}',
        b'{"type":"result","escaped":"} ] \\" \\\\ {"}',
    ],
)
def test_nested_quoted_or_nearby_text_is_not_a_tool_event(data: bytes) -> None:
    result = observe(data)
    assert result.reason is StopReason.NO_TOOL_OBSERVED
    assert result.records == 1


def test_split_multibyte_utf8_and_escaped_type_are_decoded_on_complete_object() -> None:
    watcher = GrokToolWatch(Framing.OBJECT, LIMITS)
    data = '{"text":"مرحبا","type":"tool_\\u0063all"}'.encode()
    for value in data[:-1]:
        assert watcher.feed(bytes([value])) is None
    result = watcher.feed(data[-1:])
    assert result is not None
    assert result.reason is StopReason.TOOL_EVENT
    assert result.bytes_read == len(data)


def test_json_lines_requires_newline_and_latches_later_tool_record() -> None:
    watcher = GrokToolWatch(Framing.JSON_LINES, LIMITS)
    assert watcher.feed(b'{"type":"message"}') is None
    assert watcher.feed(b'\r\n{ "type": "tool_call_update" }') is not None
    result = watcher.finish()
    assert result.reason is StopReason.TOOL_EVENT
    assert result.records == 2


def test_json_lines_clean_records_survive_chunk_and_line_boundaries() -> None:
    watcher = GrokToolWatch(Framing.JSON_LINES, LIMITS)
    assert watcher.feed(b' \n{\n"type":"message"\n}\r') is None
    assert watcher.feed(b'\n{"type":"result"}\n') is None
    result = watcher.finish()
    assert result.reason is StopReason.NO_TOOL_OBSERVED
    assert result.records == 2


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"  \n",
        b"[]",
        b'"tool_call"',
        b'{"type":1}',
        b'{"type":null}',
        b'{"type":{}}',
        b'{"type":"tool_call","type":"result"}',
        b'{"nested":{"x":0,"x":1}}',
        b'{"x":NaN}',
        b'{"x":Infinity}',
        b'{"x":-Infinity}',
        b'{"x":"\xff"}',
        b'{"x":"\x00"}',
        b'{"x":[1}}',
        b'{"x":"unfinished}',
        b'{"x":',
        b"{}junk",
        b"\xef\xbb\xbf{}",
    ],
)
def test_malformed_output_fails_closed_without_claiming_a_tool(data: bytes) -> None:
    result = observe(data)
    assert result.reason is StopReason.INVALID_OUTPUT


@pytest.mark.parametrize("framing", list(Framing))
def test_adjacent_objects_without_a_line_separator_are_refused(framing: Framing) -> None:
    assert observe(b"{} {}", framing).reason is StopReason.INVALID_OUTPUT


def test_single_object_does_not_silently_accept_a_second_line() -> None:
    assert observe(b"{}\n{}", Framing.OBJECT).reason is StopReason.INVALID_OUTPUT


@pytest.mark.parametrize("value", [0, -1, True, 1.0])
@pytest.mark.parametrize(
    "field", ["max_stdout_bytes", "max_frame_bytes", "max_json_depth", "read_chunk_bytes"]
)
def test_limits_are_explicit_plain_positive_integers(field: str, value: object) -> None:
    with pytest.raises(ValueError, match=r"^invalid watch limits$"):
        replace(LIMITS, **{field: cast("int", value)})


def test_wrong_framing_and_mutable_feed_fail_closed() -> None:
    with pytest.raises(ValueError, match=r"^invalid watch configuration$"):
        GrokToolWatch(cast("Framing", "json"), LIMITS)
    watcher = GrokToolWatch(Framing.OBJECT, LIMITS)
    assert watcher.feed(cast("bytes", bytearray(b"{}"))) == Observation(
        StopReason.INVALID_OUTPUT, 0, 0
    )


def test_total_and_frame_cap_boundaries_are_independent() -> None:
    exact = b'{"x":0}'
    limits = WatchLimits(len(exact), len(exact), 1, 1)
    watcher = GrokToolWatch(Framing.OBJECT, limits)
    assert watcher.feed(exact) is None
    assert watcher.finish().reason is StopReason.NO_TOOL_OBSERVED
    total = GrokToolWatch(Framing.OBJECT, limits)
    result = total.feed(exact + b" ")
    assert result is not None
    assert result.reason is StopReason.OUTPUT_LIMIT
    frame = GrokToolWatch(Framing.OBJECT, replace(limits, max_stdout_bytes=100))
    result = frame.feed(b'{"x":00}')
    assert result is not None
    assert result.reason is StopReason.OUTPUT_LIMIT


def test_depth_limit_precedes_recursive_json_decoding() -> None:
    watcher = GrokToolWatch(Framing.OBJECT, replace(LIMITS, max_json_depth=2))
    result = watcher.feed(b'{"a":[{"type":"tool_call"}]}')
    assert result is not None
    assert result.reason is StopReason.INVALID_OUTPUT
    assert result.records == 0
    assert observe(b'{"a":[]}').reason is StopReason.NO_TOOL_OBSERVED


def test_breach_does_not_wait_for_eof_or_a_line_terminator() -> None:
    watcher = GrokToolWatch(Framing.JSON_LINES, LIMITS)
    result = watcher.feed(b'{"type":"tool_call"}')
    assert result is not None
    assert result.reason is StopReason.TOOL_EVENT


def test_safe_observations_do_not_echo_tool_body_or_malformed_canaries() -> None:
    canary = b"opaque-canary-no-output"
    for data in (b'{"type":"tool_call","arguments":"' + canary + b'"}', canary):
        result = observe(data)
        assert canary.decode() not in repr(result)
        assert set(result.__dataclass_fields__) == {"reason", "bytes_read", "records"}


@contextmanager
def descriptors() -> Iterator[tuple[int, int, socket.socket, socket.socket]]:
    read_fd, write_fd = os.pipe()
    control, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        yield read_fd, write_fd, control, peer
    finally:
        for descriptor in (read_fd, write_fd):
            with suppress(OSError):
                os.close(descriptor)
        control.close()
        peer.close()


async def peer_eof(peer: socket.socket) -> bytes:
    peer.setblocking(NONBLOCKING)
    return await asyncio.get_running_loop().sock_recv(peer, 1)


@pytest.mark.parametrize("kind", [b"tool_call", b"tool_call_update"])
def test_real_pipe_bytes_trigger_actual_control_eof_once(
    kind: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    original = tool_watch._request_eof

    def recorded(control: socket.socket) -> bool:
        calls.append(control.fileno())
        return original(control)

    monkeypatch.setattr(tool_watch, "_request_eof", recorded)

    async def run() -> None:
        with descriptors() as (read_fd, write_fd, control, peer):
            task = asyncio.create_task(
                watch_owned_pipe(
                    read_fd,
                    control,
                    framing=Framing.JSON_LINES,
                    limits=replace(LIMITS, read_chunk_bytes=1),
                )
            )
            data = b'{"text":"\xe2\x82\xac","type":"' + kind + b'"}\n'
            os.write(write_fd, data + b'{"type":"result","answer":"late clean"}')
            result = await task
            assert result.observation.reason is StopReason.TOOL_EVENT
            assert result.observation.records == 1
            assert result.control_eof_requested
            assert not result.control_close_failed
            assert not result.stdout_close_failed
            assert await peer_eof(peer) == b""
            assert control.fileno() == -1
            with pytest.raises(OSError, match=r"\[Errno 9\]"):
                os.fstat(read_fd)
            assert len(calls) == 1

    asyncio.run(run())


def test_clean_real_pipe_eof_leaves_borrowed_control_usable() -> None:
    async def run() -> None:
        with descriptors() as (read_fd, write_fd, control, peer):
            os.write(write_fd, b'{"nested":{"type":"tool_call"},"text":"clean"}')
            os.close(write_fd)
            result = await watch_owned_pipe(read_fd, control, framing=Framing.OBJECT, limits=LIMITS)
            assert result.observation.reason is StopReason.NO_TOOL_OBSERVED
            assert not result.control_eof_requested
            assert control.fileno() >= 0
            control.sendall(b"x")
            assert peer.recv(1) == b"x"
            with pytest.raises(OSError, match=r"\[Errno 9\]"):
                os.fstat(read_fd)

    asyncio.run(run())


@pytest.mark.parametrize("data", [b'{"type":null}', b'{"x":"\xff"}', b"x" * 33])
def test_real_pipe_malformed_and_limit_refusals_cancel(data: bytes) -> None:
    async def run() -> None:
        with descriptors() as (read_fd, write_fd, control, peer):
            os.write(write_fd, data)
            result = await watch_owned_pipe(
                read_fd,
                control,
                framing=Framing.OBJECT,
                limits=replace(LIMITS, max_stdout_bytes=32, read_chunk_bytes=64),
            )
            assert result.observation.reason in {StopReason.INVALID_OUTPUT, StopReason.OUTPUT_LIMIT}
            assert result.control_eof_requested
            assert await peer_eof(peer) == b""

    asyncio.run(run())


def test_cancel_while_waiting_removes_reader_closes_owned_fd_and_requests_eof() -> None:
    async def run() -> None:
        with descriptors() as (read_fd, _write_fd, control, peer):
            started = asyncio.Event()

            async def wait() -> None:
                started.set()
                await watch_owned_pipe(read_fd, control, framing=Framing.OBJECT, limits=LIMITS)

            task = asyncio.create_task(wait())
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert await peer_eof(peer) == b""
            with pytest.raises(OSError, match=r"\[Errno 9\]"):
                os.fstat(read_fd)

    asyncio.run(run())


def descriptor_count() -> int:
    return len(tuple(Path("/proc/self/fd").iterdir()))


def test_no_descriptor_leak_across_clean_and_refused_real_pipes() -> None:
    async def run() -> None:
        before = descriptor_count()
        for data in (b"{}", b'{"type":"tool_call"}', b'{"bad":'):
            with descriptors() as (read_fd, write_fd, control, _peer):
                os.write(write_fd, data)
                os.close(write_fd)
                result = await watch_owned_pipe(
                    read_fd, control, framing=Framing.OBJECT, limits=LIMITS
                )
                assert result.observation.reason in {
                    StopReason.NO_TOOL_OBSERVED,
                    StopReason.TOOL_EVENT,
                    StopReason.INVALID_OUTPUT,
                }
        assert descriptor_count() == before

    asyncio.run(run())


def test_tool_completed_within_budget_is_not_hidden_by_a_late_overrun() -> None:
    event = b'{"type":"tool_call"}'
    watcher = GrokToolWatch(Framing.OBJECT, replace(LIMITS, max_stdout_bytes=len(event)))
    result = watcher.feed(event + b"late")
    assert result is not None
    assert result.reason is StopReason.TOOL_EVENT
    assert result.bytes_read == len(event) + len(b"late")
    assert watcher.feed(b"{}") is result


def test_real_write_end_is_refused_and_transferred_fd_is_released() -> None:
    async def run() -> None:
        with descriptors() as (_read_fd, write_fd, control, peer):
            with pytest.raises(ValueError, match=r"^owned stdout is not a read pipe$"):
                await watch_owned_pipe(write_fd, control, framing=Framing.OBJECT, limits=LIMITS)
            assert await peer_eof(peer) == b""
            with pytest.raises(OSError, match=r"\[Errno 9\]"):
                os.fstat(write_fd)

    asyncio.run(run())


def test_invalid_transfer_shape_is_rejected_before_any_descriptor_is_taken() -> None:
    async def run() -> None:
        with descriptors() as (read_fd, _write_fd, control, peer):
            invalid_descriptor: object = True
            with pytest.raises(ValueError, match=r"^invalid transferred descriptors$"):
                await watch_owned_pipe(
                    cast("int", invalid_descriptor), control, framing=Framing.OBJECT, limits=LIMITS
                )
            assert os.fstat(read_fd).st_ino > 0
            control.sendall(b"x")
            assert peer.recv(1) == b"x"

    asyncio.run(run())
