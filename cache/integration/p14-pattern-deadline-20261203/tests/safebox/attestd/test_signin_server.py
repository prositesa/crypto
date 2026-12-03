"""R7 authenticated routing via an explicit synthetic identity seam, never auth evidence."""

import asyncio
from typing import cast

import pytest

from tests.safebox.attestd.test_server import Backend, Sink, request
from tests.safebox.attestd.test_signin import CHALLENGE, PEER, TEST_CODE, FakePort, FakeProcess
from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd.protocol import (
    SignInCancel,
    SignInCode,
    SignInStart,
    decode_relay,
    encode_call,
    encode_signin,
)
from trader_safebox.attestd.reply import PreSpawnCode, decode_prespawn
from trader_safebox.attestd.server import AttestServer, ServiceRefusedError
from trader_safebox.attestd.signin import (
    PeerIdentity,
    RelayEvent,
    RelayState,
    SignInError,
    SignInRelay,
)
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.spawn_profile import ProfileError


class ReplyWriter:
    def __init__(self) -> None:
        self.frames: asyncio.Queue[bytes] = asyncio.Queue()

    def write(self, frame: bytes) -> None:
        size = int.from_bytes(frame[:4], "big")
        assert len(frame[4:]) == size
        self.frames.put_nowait(frame[4:])

    async def drain(self) -> None:
        await asyncio.sleep(0)

    async def event(self, state: RelayState) -> RelayEvent:
        async with asyncio.timeout(2):
            while True:
                event = decode_relay(await self.frames.get())
                if event.state is state:
                    return event


def reader_for(payload: bytes) -> asyncio.StreamReader:
    reader = asyncio.StreamReader()
    reader.feed_data(len(payload).to_bytes(4, "big") + payload)
    return reader


def fixture() -> tuple[AttestServer, FakeProcess, SlotPool, list[str]]:
    table = profiles()
    pool = SlotPool(table)
    process = FakeProcess()
    relay = SignInRelay(pool, FakePort(process))
    events: list[str] = []
    server = AttestServer(
        table,
        pool,
        execution=Backend(events),
        attestation=Sink(events),
        frame_timeout_ms=1000,
        signin=relay,
    )
    return server, process, pool, events


async def admitted(
    server: AttestServer,
    reader: asyncio.StreamReader,
    writer: ReplyWriter,
    *,
    identity: PeerIdentity = PEER,
) -> None:
    # Explicit internal unit seam. Production always obtains both numbers via SO_PEERCRED.
    await server._authenticated(
        reader, cast("asyncio.StreamWriter", writer), identity.uid, identity
    )


def test_start_stream_and_separate_controls_share_one_authenticated_process_session() -> None:
    async def scenario() -> None:
        server, process, pool, events = fixture()
        start = reader_for(encode_signin(SignInStart("account1")))
        stream = ReplyWriter()
        task = asyncio.create_task(admitted(server, start, stream))
        first = await stream.event(RelayState.STARTING)
        process.output.put_nowait(CHALLENGE)
        challenge = await stream.event(RelayState.WAITING_USER)
        assert challenge.session_id == first.session_id
        control = ReplyWriter()
        await admitted(
            server, reader_for(encode_signin(SignInCode(first.session_id, TEST_CODE))), control
        )
        assert (await control.event(RelayState.CODE_SUBMITTED)).session_id == first.session_id
        assert process.writes == [TEST_CODE.encode() + b"\r"]
        process.output.put_nowait(b"Login successful\r\n")
        process.output.put_nowait(b"")
        final = await stream.event(RelayState.VERIFYING)
        await task
        assert final.url is None
        assert final.user_code is None
        assert not events  # No model call or attest frame is smuggled through login.
        assert pool.snapshot().total == 0
        assert process.closed.is_set()

    asyncio.run(scenario())


def test_calls_and_second_signin_are_refused_while_the_provider_owns_the_pty() -> None:
    async def scenario() -> None:
        server, process, pool, events = fixture()
        start = reader_for(encode_signin(SignInStart("account1")))
        stream = ReplyWriter()
        task = asyncio.create_task(admitted(server, start, stream))
        await stream.event(RelayState.STARTING)
        profile = profiles().for_peer(PEER.uid)
        call_writer = ReplyWriter()
        await admitted(server, reader_for(encode_call(request(profile))), call_writer)
        call_fault = decode_prespawn(await call_writer.frames.get())
        assert call_fault.code is PreSpawnCode.SIGN_IN_IN_PROGRESS
        second = ReplyWriter()
        await admitted(server, reader_for(encode_signin(SignInStart("account2"))), second)
        assert decode_prespawn(await second.frames.get()).code is PreSpawnCode.SLOT_BUSY
        assert not events
        assert pool.snapshot().total == 1
        start.feed_eof()
        with pytest.raises(ServiceRefusedError, match="disconnected"):
            await task
        assert process.closed.is_set()
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("identity", [PeerIdentity(1131, 102), PeerIdentity(1132, 101)])
def test_other_kernel_pid_or_provider_cannot_reuse_an_observed_session_nonce(
    identity: PeerIdentity,
) -> None:
    async def scenario() -> None:
        server, process, _, _ = fixture()
        start = reader_for(encode_signin(SignInStart("account1")))
        stream = ReplyWriter()
        task = asyncio.create_task(admitted(server, start, stream))
        sid = (await stream.event(RelayState.STARTING)).session_id
        process.output.put_nowait(CHALLENGE)
        await stream.event(RelayState.WAITING_USER)
        writer = ReplyWriter()
        for value in (SignInCode(sid, TEST_CODE), SignInCancel(sid)):
            with pytest.raises(SignInError, match="unknown sign-in session"):
                await admitted(server, reader_for(encode_signin(value)), writer, identity=identity)
        assert writer.frames.empty()
        assert not process.writes
        start.feed_eof()
        with pytest.raises(ServiceRefusedError, match="disconnected"):
            await task

    asyncio.run(scenario())


def test_signin_never_accepts_an_unlisted_peer_or_a_uid_without_kernel_process_identity() -> None:
    async def scenario() -> None:
        server, process, pool, _ = fixture()
        writer = ReplyWriter()
        raw = encode_signin(SignInStart("account1"))
        with pytest.raises(ServiceRefusedError, match="process identity"):
            await server._authenticated(
                reader_for(raw), cast("asyncio.StreamWriter", writer), PEER.uid
            )
        with pytest.raises(ProfileError, match="unknown runner peer"):
            await admitted(server, reader_for(raw), writer, identity=PeerIdentity(1000, 101))
        assert writer.frames.empty()
        assert not process.writes
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


def test_cancel_socket_waits_for_cleanup_and_stream_reports_a_closed_final_event() -> None:
    async def scenario() -> None:
        server, process, pool, _ = fixture()
        process.cleanup = asyncio.Event()
        start = reader_for(encode_signin(SignInStart("account1")))
        stream = ReplyWriter()
        task = asyncio.create_task(admitted(server, start, stream))
        sid = (await stream.event(RelayState.STARTING)).session_id
        control = ReplyWriter()
        cancel = asyncio.create_task(
            admitted(server, reader_for(encode_signin(SignInCancel(sid))), control)
        )
        await asyncio.sleep(0)
        assert pool.snapshot().total == 1
        assert control.frames.empty()
        process.cleanup.set()
        await cancel
        assert (await control.event(RelayState.CANCELLED)).session_id == sid
        assert (await stream.event(RelayState.CANCELLED)).session_id == sid
        await task
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


def test_relay_cannot_be_composed_with_a_separate_capacity_pool() -> None:
    table = profiles()
    with pytest.raises(ServiceRefusedError, match="pools differ"):
        AttestServer(
            table, SlotPool(table), signin=SignInRelay(SlotPool(table), FakePort(FakeProcess()))
        )
