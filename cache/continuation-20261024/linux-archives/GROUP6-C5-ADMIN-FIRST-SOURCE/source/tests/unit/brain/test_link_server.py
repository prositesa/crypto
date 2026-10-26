"""B7 real AF_UNIX mechanics; substituted peer stamps test policy, not actual brn provisioning."""

import asyncio
import os
import socket
import stat
from contextlib import suppress
from pathlib import Path

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.pack_builders import ACCOUNT
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import TREE, hello, owner
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import RUNNER_UID_OF, RuntimeRefusedError
from trader.sys.service import server as native
from trader_domain.brain_records import SecurityEventKind, SecurityEventRecord
from trader_domain.brain_wire import (
    FRAME_HEADER_BYTES,
    MAX_FRAME_BYTES,
    FrameError,
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
    encode_frame,
    frame_length,
)
from trader_domain.clock import NS_PER_S, ManualClock


async def read_frame(reader: asyncio.StreamReader) -> bytes:
    async with asyncio.timeout(1):
        header = await reader.readexactly(FRAME_HEADER_BYTES)
        return header + await reader.readexactly(frame_length(header))


async def closed(reader: asyncio.StreamReader) -> None:
    try:
        async with asyncio.timeout(1):
            assert await reader.read() == b""
    except ConnectionResetError:
        pass


def directories(tmp_path: Path) -> tuple[Path, Path]:
    endpoint = tmp_path / "endpoint"
    endpoint.mkdir(mode=0o710)
    journal = tmp_path / "journal"
    journal.mkdir(mode=0o700)
    return endpoint / "brain.sock", journal


def test_native_wrong_uid_is_refused_before_hello_and_cleanup_is_owned(tmp_path: Path) -> None:
    async def run() -> None:
        path, directory = directories(tmp_path)
        clock = ManualClock(old.AT_NS)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock)
            listener = native.BrainServer(runtime, path=path, socket_gid=os.getegid())
            await listener.start()
            try:
                assert stat.S_IMODE(path.stat().st_mode) == 0o660
                reader, writer = await asyncio.open_unix_connection(path)
                assert native._brain_peer(writer)[1] == os.geteuid()
                assert os.geteuid() not in RUNNER_UID_OF.values()
                await closed(reader)
                writer.close()
                with suppress(ConnectionResetError):
                    await writer.wait_closed()
                rows = [e.record for e in journal.replay() if type(e.record) is SecurityEventRecord]
                assert any(
                    r.event is SecurityEventKind.PEER_REFUSED and r.peer_uid == os.geteuid()
                    for r in rows
                )
            finally:
                await listener.close()
            assert not path.exists()

    asyncio.run(run())


def test_exact_hello_echo_duplicate_uid_and_application_status_on_separate_socket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        path, directory = directories(tmp_path)
        clock = ManualClock(old.AT_NS)
        # Policy-only seam: real bytes/lifetime, no claim kernel supplied UID1131.
        monkeypatch.setattr(native, "_brain_peer", lambda _writer: (0, 1131, 77, 1, 2))
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock)
            listener = native.BrainServer(runtime, path=path, socket_gid=os.getegid())
            await listener.start()
            try:
                reader, writer = await asyncio.open_unix_connection(path)
                raw = encode_frame(LinkFrame(LinkVerb.HELLO, hello()))
                writer.write(raw)
                await writer.drain()
                assert await read_frame(reader) == raw
                extra, extra_writer = await asyncio.open_unix_connection(path)
                extra_writer.write(raw)
                await extra_writer.drain()
                await closed(extra)
                extra_writer.close()
                with suppress(ConnectionResetError):
                    await extra_writer.wait_closed()
                report = ProviderStatusReport(
                    provider_id=P,
                    account_id=ACCOUNT,
                    installed=True,
                    cli_version="2.1.292",
                    tree_sha256=TREE,
                    version_ok=True,
                    signed_in=None,
                    auth_method=None,
                    reason=None,
                    observed_utc_ns=clock.now_utc_ns(),
                )
                writer.write(encode_frame(LinkFrame(LinkVerb.STATUS_REPORT, report)))
                await writer.drain()
                # A forbidden second HELLO is not accepted as status or health.
                writer.write(raw)
                await writer.drain()
                await closed(reader)
                writer.close()
                with suppress(ConnectionResetError):
                    await writer.wait_closed()
                assert any(
                    type(e.record) is SecurityEventRecord
                    and e.record.event is SecurityEventKind.FRAME_REFUSED
                    for e in journal.replay()
                )
            finally:
                await listener.close()

    asyncio.run(run())


@pytest.mark.parametrize("size", [0, MAX_FRAME_BYTES + 1])
def test_oversized_or_empty_header_refused_before_body(tmp_path: Path, size: int) -> None:
    async def run() -> None:
        path, directory = directories(tmp_path)
        clock = ManualClock(old.AT_NS)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            listener = native.BrainServer(owner(journal, clock), path=path, socket_gid=os.getegid())
            reader = asyncio.StreamReader()
            reader.feed_data(size.to_bytes(4, "big"))
            with pytest.raises(FrameError):
                await listener._brain_frame(reader, handshake=True)

    asyncio.run(run())


def test_partial_handshake_times_out_and_rate_boundary_is_monotonic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        path, directory = directories(tmp_path)
        clock = ManualClock(old.AT_NS)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            listener = native.BrainServer(owner(journal, clock), path=path, socket_gid=os.getegid())
            listener.seconds = 0.01
            reader = asyncio.StreamReader()
            reader.feed_data(b"\x00")
            with pytest.raises(TimeoutError):
                await listener._brain_frame(reader, handshake=True)
            a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                _, writer = await asyncio.open_unix_connection(sock=b)
                stamp = native._brain_peer(writer)
                channel = native._BrainChannel(listener, writer, stamp)
                for _ in range(10):
                    channel.take()
                with pytest.raises(RuntimeRefusedError, match="FRAME_RATE_EXCEEDED"):
                    channel.take()
                clock.advance_ns(NS_PER_S)
                channel.take()
                monkeypatch.setattr(clock, "monotonic_ns", lambda: -1)
                with pytest.raises(RuntimeRefusedError, match="BRAIN_CLOCK_REFUSED"):
                    channel.take()
                writer.close()
                await writer.wait_closed()
            finally:
                a.close()
                b.close()

    asyncio.run(run())


def test_parent_mode_and_foreign_replacement_are_not_relaxed(tmp_path: Path) -> None:
    async def run() -> None:
        path, directory = directories(tmp_path)
        clock = ManualClock(old.AT_NS)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            listener = native.BrainServer(owner(journal, clock), path=path, socket_gid=os.getegid())
            path.parent.chmod(0o750)
            with pytest.raises(ValueError, match="parent0710"):
                await listener.start()
            path.parent.chmod(0o710)
            await listener.start()
            path.unlink()
            path.write_bytes(b"foreign replacement")
            await listener.close()
            assert path.read_bytes() == b"foreign replacement"

    asyncio.run(run())
