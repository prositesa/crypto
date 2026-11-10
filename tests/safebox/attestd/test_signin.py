"""R7 custody, state and detector parity using fakes only; no provider/account is opened."""

import asyncio
import os
import sys
from dataclasses import astuple, replace
from pathlib import Path
from typing import cast

import pytest

from tests.safebox.attestd.test_slots import profiles
from tests.unit.brain.test_login_corpus import PATHS, load_cell
from trader_domain.brain_cli import extract_login as original_login
from trader_domain.brain_specs import SPECS
from trader_safebox.attestd import signin
from trader_safebox.attestd.signin import (
    FINAL_RELAY_STATES,
    RING_BYTES,
    OwnedPty,
    PeerIdentity,
    RawRing,
    RelayEvent,
    RelayReason,
    RelayState,
    SignInError,
    SignInProcess,
    SignInRelay,
    code_bytes,
    extract_login,
)
from trader_safebox.attestd.slots import SlotBusyError, SlotPool
from trader_safebox.attestd.spawn_profile import (
    LaunchProfile,
    LoginKind,
    LoginRow,
    ProfileHeldError,
)

PEER = PeerIdentity(1131, 101)
CHALLENGE = b"https://claude.ai/oauth/authorize?challenge=fake\r\nPaste code here if prompted > "
TEST_CODE = "abcdefgh1234"
ATTEMPTS = 3
PTY_CHUNK = 4096
TIME_SCALE = 10_000_000


class FakeProcess:
    """No subprocess; queue inputs and writes are private test custody observations."""

    def __init__(self) -> None:
        self.output: asyncio.Queue[bytes] = asyncio.Queue()
        self.writes: list[bytes] = []
        self.closed = asyncio.Event()
        self.waiting = asyncio.Event()
        self.exit_code = 0
        self.receipt: asyncio.Event | None = None
        self.cleanup: asyncio.Event | None = None
        self.cleanup_error = False

    async def read(self, limit: int) -> bytes:
        assert limit == PTY_CHUNK
        return await self.output.get()

    async def write(self, data: bytes) -> None:
        self.writes.append(data)

    async def wait(self) -> int:
        self.waiting.set()
        if self.receipt is not None:
            await self.receipt.wait()
        return self.exit_code

    async def close(self) -> None:
        if self.cleanup is not None:
            await self.cleanup.wait()
        self.closed.set()
        if self.cleanup_error:
            raise OSError("synthetic cleanup failure")


class FakePort:
    def __init__(self, process: SignInProcess) -> None:
        self.process = process
        self.starts: list[tuple[LaunchProfile, str]] = []

    async def start(self, profile: LaunchProfile, account_id: str) -> SignInProcess:
        self.starts.append((profile, account_id))
        return self.process


def relay_fixture() -> tuple[SignInRelay, FakeProcess, SlotPool, LaunchProfile]:
    table = profiles()
    pool = SlotPool(table)
    process = FakeProcess()
    return SignInRelay(pool, FakePort(process)), process, pool, table.for_peer(PEER.uid)


async def event_until(
    relay: SignInRelay, profile: LaunchProfile, sid: str, state: RelayState
) -> RelayEvent:
    async with asyncio.timeout(2):
        while True:
            event = await relay.next_event(profile, sid, peer=PEER)
            if event.state is state:
                return event


@pytest.mark.parametrize("path", PATHS, ids=lambda path: f"{path.parents[1].name}/{path.stem}")
def test_safe_box_detectors_equal_the_complete_existing_login_corpus(path: Path) -> None:
    cell = load_cell(path)
    spec = SPECS[cell.provider]
    profile = next(item for item in profiles().profiles if item.provider == cell.provider.value)
    assert profile.login is not None
    safe = extract_login(cell.screen(), profile.login)
    oracle = original_login(cell.screen(), spec)
    assert astuple(safe) == astuple(oracle)


@pytest.mark.parametrize(
    "invalid",
    [
        "",
        "a" * 7,
        "a" * 2049,
        "a bcd1234",
        "abcdefgh\n",
        "abcdefgh\r",
        "abcdefgh\x1b",
        "كود12345678",
    ],
)
def test_input_has_the_hard_code_grammar_even_if_the_profile_regex_is_widened(invalid: str) -> None:
    row = cast("LoginRow", profiles().profiles[0].login)
    with pytest.raises(SignInError, match="invalid sign-in code"):
        code_bytes(invalid, replace(row, code_regex=".*"))


@pytest.mark.parametrize("size", [8, 2048])
def test_code_boundaries_write_only_ascii_and_one_carriage_return(size: int) -> None:
    row = cast("LoginRow", profiles().profiles[0].login)
    assert code_bytes("a" * size, row) == b"a" * size + b"\r"
    with pytest.raises(SignInError):
        code_bytes("a" * size, replace(row, code_regex="(?!)"))


def test_raw_ring_is_bounded_and_zeroes_every_allocated_byte() -> None:
    ring = RawRing()
    for _ in range(RING_BYTES // PTY_CHUNK + 1):
        ring.append(b"a" * PTY_CHUNK)
    assert len(ring.text()) == RING_BYTES
    assert len(ring._data) == RING_BYTES
    ring.clear()
    assert ring.text() == ""
    assert not any(ring._data)
    with pytest.raises(SignInError):
        ring.append(b"x" * (PTY_CHUNK + 1))


def test_clean_login_holds_the_call_lease_through_helper_receipt_and_cleanup() -> None:
    async def scenario() -> None:
        relay, process, pool, profile = relay_fixture()
        process.receipt, process.cleanup = asyncio.Event(), asyncio.Event()
        sid = await relay.start(profile, "account1", peer=PEER)
        process.output.put_nowait(CHALLENGE)
        challenge = await event_until(relay, profile, sid, RelayState.WAITING_USER)
        assert challenge.needs_paste
        assert challenge.url == "https://claude.ai/oauth/authorize?challenge=fake"
        assert challenge.user_code is None
        assert relay.active(profile.provider)
        with pytest.raises(SlotBusyError):
            pool.acquire(profile.provider)
        with pytest.raises(SlotBusyError):
            await relay.start(profile, "account2", peer=PEER)
        ack = await relay.code(profile, sid, TEST_CODE, peer=PEER)
        assert ack.state is RelayState.CODE_SUBMITTED
        assert process.writes == [TEST_CODE.encode("ascii") + b"\r"]
        process.output.put_nowait(b"Login successful\r\n")
        process.output.put_nowait(b"")
        await process.waiting.wait()
        assert pool.snapshot().total == 1  # EOF and a success line are not the helper receipt.
        process.receipt.set()
        await asyncio.sleep(0)
        assert pool.snapshot().total == 1
        process.cleanup.set()
        final = await event_until(relay, profile, sid, RelayState.VERIFYING)
        assert final.url is None
        assert final.user_code is None
        assert not final.needs_paste
        assert final.reason is None
        assert pool.snapshot().total == 0
        assert not relay.active(profile.provider)
        assert process.closed.is_set()
        assert not any(relay._sessions[sid].ring._data)
        await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("output", "reason"),
    [
        (b"Password: ", RelayReason.PASSWORD_PROMPT_REFUSED),
        ("كلمة المرور: ".encode(), RelayReason.PASSWORD_PROMPT_REFUSED),
        ("كلمة السر: ".encode(), RelayReason.PASSWORD_PROMPT_REFUSED),
        (b"https://evil.example/auth\r\n", RelayReason.URL_HOST_REFUSED),
        (
            b"\x1b]8;;https://evil.example/\x07https://claude.ai/\x1b]8;;\x07\r\n",
            RelayReason.URL_HOST_REFUSED,
        ),
        (("s" + "k-" + "abcdEFGH1234").encode(), RelayReason.TOKEN_SHAPED_REFUSED),
        (("aB1" * 16).encode(), RelayReason.TOKEN_SHAPED_REFUSED),
    ],
)
def test_dangerous_output_is_never_forwarded_and_always_cancels_and_zeroes(
    output: bytes, reason: RelayReason
) -> None:
    async def scenario() -> None:
        relay, process, pool, profile = relay_fixture()
        sid = await relay.start(profile, "account1", peer=PEER)
        process.output.put_nowait(output)
        event = await event_until(relay, profile, sid, RelayState.FAILED)
        assert event.reason is reason
        assert event.url is None
        assert event.user_code is None
        assert process.closed.is_set()
        assert not process.writes
        assert pool.snapshot().total == 0
        assert not any(relay._sessions[sid].ring._data)
        assert output.decode(errors="replace") not in repr(event)
        await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


def test_password_split_between_reads_is_still_refused() -> None:
    async def scenario() -> None:
        relay, process, _, profile = relay_fixture()
        sid = await relay.start(profile, "account1", peer=PEER)
        for part in (b"Enter pass", b"word: "):
            process.output.put_nowait(part)
        event = await event_until(relay, profile, sid, RelayState.FAILED)
        assert event.reason is RelayReason.PASSWORD_PROMPT_REFUSED
        await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


def test_a_url_split_between_reads_is_never_relayed_as_a_partial_url() -> None:
    async def scenario() -> None:
        relay, process, _, profile = relay_fixture()
        sid = await relay.start(profile, "account1", peer=PEER)
        for byte in CHALLENGE:
            process.output.put_nowait(bytes([byte]))
        event = await event_until(relay, profile, sid, RelayState.WAITING_USER)
        assert event.url == "https://claude.ai/oauth/authorize?challenge=fake"
        await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


@pytest.mark.parametrize("wrong", [PeerIdentity(1131, 102), PeerIdentity(1132, 101)])
def test_only_the_same_kernel_process_can_control_or_observe_the_session(
    wrong: PeerIdentity,
) -> None:
    async def scenario() -> None:
        relay, process, _, profile = relay_fixture()
        sid = await relay.start(profile, "account1", peer=PEER)
        process.output.put_nowait(CHALLENGE)
        await event_until(relay, profile, sid, RelayState.WAITING_USER)
        for action in (
            relay.code(profile, sid, TEST_CODE, peer=wrong),
            relay.cancel(profile, sid, peer=wrong),
            relay.next_event(profile, sid, peer=wrong),
        ):
            with pytest.raises(SignInError, match="unknown sign-in session"):
                await action
        assert not process.writes
        await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


def test_cancel_before_task_start_does_not_leak_a_slot() -> None:
    async def scenario() -> None:
        relay, _, pool, profile = relay_fixture()
        sid = await relay.start(profile, "account1", peer=PEER)
        event = await relay.cancel(profile, sid, peer=PEER)
        assert event.state is RelayState.CANCELLED
        assert pool.snapshot().total == 0
        await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


def test_code_is_admitted_only_after_a_new_pinned_prompt_and_at_most_three_times() -> None:
    async def scenario() -> None:
        relay, process, _, profile = relay_fixture()
        sid = await relay.start(profile, "account1", peer=PEER)
        with pytest.raises(SignInError, match="not awaiting code"):
            await relay.code(profile, sid, TEST_CODE, peer=PEER)
        for _ in range(ATTEMPTS):
            process.output.put_nowait(CHALLENGE)
            await event_until(relay, profile, sid, RelayState.WAITING_USER)
            await relay.code(profile, sid, TEST_CODE, peer=PEER)
            with pytest.raises(SignInError, match="not awaiting code"):
                await relay.code(profile, sid, TEST_CODE, peer=PEER)
        process.output.put_nowait(CHALLENGE)
        await event_until(relay, profile, sid, RelayState.WAITING_USER)
        with pytest.raises(SignInError, match="attempts exhausted"):
            await relay.code(profile, sid, TEST_CODE, peer=PEER)
        final = await event_until(relay, profile, sid, RelayState.FAILED)
        assert final.reason is RelayReason.ATTEMPTS_EXHAUSTED
        assert process.writes == [TEST_CODE.encode() + b"\r"] * ATTEMPTS
        assert process.closed.is_set()
        await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


@pytest.mark.parametrize("output", [b"", b"Unknown menu, choose a credential: "])
def test_a_clean_unknown_process_end_never_claims_login_or_readiness(output: bytes) -> None:
    async def scenario() -> None:
        relay, process, _, profile = relay_fixture()
        sid = await relay.start(profile, "account1", peer=PEER)
        if output:
            process.output.put_nowait(output)
        process.output.put_nowait(b"")
        event = await event_until(relay, profile, sid, RelayState.FAILED)
        assert event.reason is RelayReason.UNEXPECTED_PROMPT
        await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


def test_failed_official_login_cannot_become_verifying_even_after_success_text() -> None:
    async def scenario() -> None:
        relay, process, _, profile = relay_fixture()
        process.exit_code = 1
        sid = await relay.start(profile, "account1", peer=PEER)
        process.output.put_nowait(b"Login successful\r\n")
        process.output.put_nowait(b"")
        event = await event_until(relay, profile, sid, RelayState.FAILED)
        assert event.reason is RelayReason.CLI_ERROR
        await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


def test_cleanup_failure_keeps_the_provider_lease_held() -> None:
    async def scenario() -> None:
        relay, process, pool, profile = relay_fixture()
        process.cleanup_error = True
        sid = await relay.start(profile, "account1", peer=PEER)
        process.output.put_nowait(b"Password: ")
        event = await event_until(relay, profile, sid, RelayState.FAILED)
        assert event.reason is RelayReason.CLEANUP_REFUSED
        assert pool.snapshot().total == 1
        assert relay.active(profile.provider)
        await relay.forget(profile, sid, peer=PEER)
        assert pool.snapshot().total == 1
        assert relay.active(profile.provider)

    asyncio.run(scenario())


@pytest.mark.parametrize("ceiling", ["idle", "ttl"])
def test_deadlines_cancel_and_zero_without_relaxing_the_pinned_profile(
    ceiling: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        relay, process, pool, profile = relay_fixture()
        assert profile.login is not None
        assert (profile.login.ttl_ms, profile.login.idle_ms) == (900_000, 600_000)
        monkeypatch.setattr(signin, "_MILLISECONDS", TIME_SCALE)
        sid = await relay.start(profile, "account1", peer=PEER)

        async def keep_output() -> None:
            while True:
                process.output.put_nowait(b".\r\n")
                await asyncio.sleep(0.01)

        ticker = asyncio.create_task(keep_output()) if ceiling == "ttl" else None
        try:
            event = await event_until(relay, profile, sid, RelayState.EXPIRED)
            assert event.reason is (RelayReason.TTL if ceiling == "ttl" else RelayReason.IDLE)
            assert process.closed.is_set()
            assert pool.snapshot().total == 0
            assert not any(relay._sessions[sid].ring._data)
        finally:
            if ticker is not None:
                ticker.cancel()
                await asyncio.gather(ticker, return_exceptions=True)
            await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


@pytest.mark.parametrize("profile_index", [1, 2, 3])
def test_uncaptured_or_empty_login_rows_hold_before_any_helper_start(profile_index: int) -> None:
    async def scenario() -> None:
        table = profiles()
        pool = SlotPool(table)
        port = FakePort(FakeProcess())
        relay = SignInRelay(pool, port)
        profile = table.profiles[profile_index]
        with pytest.raises(ProfileHeldError):
            await relay.start(profile, "account1", peer=PeerIdentity(profile.runner_uid, 101))
        assert not port.starts
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


def test_device_login_relay_exposes_only_the_frozen_code_and_admits_no_pasted_input() -> None:
    async def scenario() -> None:
        relay, process, _, profile = relay_fixture()
        row = cast("LoginRow", profile.login)
        profile = replace(
            profile,
            login=replace(
                row,
                kind=LoginKind.DEVICE_CODE,
                code_regex=r"\b[A-Z]{4}-[0-9]{4}\b",
                paste_prompts=(),
            ),
        )
        sid = await relay.start(profile, "account1", peer=PEER)
        process.output.put_nowait(b"https://claude.ai/device\r\nCode: ABCD-1234\r\n")
        event = await event_until(relay, profile, sid, RelayState.WAITING_USER)
        assert event.user_code == "ABCD-1234"
        assert not event.needs_paste
        with pytest.raises(SignInError):
            await relay.code(profile, sid, TEST_CODE, peer=PEER)
        assert not process.writes
        await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


def test_a_device_code_is_not_exposed_until_its_complete_line_arrives() -> None:
    async def scenario() -> None:
        relay, process, _, profile = relay_fixture()
        row = cast("LoginRow", profile.login)
        profile = replace(
            profile,
            login=replace(
                row,
                kind=LoginKind.DEVICE_CODE,
                code_regex=r"\b[A-Z]{4}-[0-9]{4}\b",
                paste_prompts=(),
            ),
        )
        sid = await relay.start(profile, "account1", peer=PEER)
        await event_until(relay, profile, sid, RelayState.STARTING)
        process.output.put_nowait(b"https://claude.ai/device\r\nCode: ABCD-1234")
        # The read is delivered and scanned; the unterminated tail cannot publish a code.
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert relay._sessions[sid].events.empty()
        process.output.put_nowait(b"\r\n")
        event = await event_until(relay, profile, sid, RelayState.WAITING_USER)
        assert event.user_code == "ABCD-1234"
        await relay.forget(profile, sid, peer=PEER)

    asyncio.run(scenario())


def test_only_the_trusted_fixed_menu_sequence_is_written_before_the_code() -> None:
    async def scenario() -> None:
        relay, process, _, profile = relay_fixture()
        row = cast("LoginRow", profile.login)
        profile = replace(profile, login=replace(row, menu_keys=("1", "\r")))
        sid = await relay.start(profile, "account1", peer=PEER)
        process.output.put_nowait(CHALLENGE)
        await event_until(relay, profile, sid, RelayState.WAITING_USER)
        assert process.writes == [b"1", b"\r"]
        await relay.code(profile, sid, TEST_CODE, peer=PEER)
        assert process.writes == [b"1", b"\r", TEST_CODE.encode() + b"\r"]
        await relay.forget(profile, sid, peer=PEER)
        with pytest.raises(ProfileHeldError, match="menu is not supported"):
            await relay.start(
                replace(profile, login=replace(row, menu_keys=("arbitrary command\n",))),
                "account1",
                peer=PEER,
            )

    asyncio.run(scenario())


@pytest.mark.skipif(sys.platform != "linux", reason="native PTY descriptor custody")
def test_actual_fake_pty_master_never_crosses_the_relay_boundary() -> None:
    async def scenario() -> None:
        master, slave = os.openpty()
        cleanup = asyncio.Event()

        async def wait() -> int:
            return 0

        async def close() -> None:
            cleanup.set()

        process = OwnedPty(master, wait=wait, cleanup=close)
        table = profiles()
        pool = SlotPool(table)
        profile = table.for_peer(PEER.uid)
        relay = SignInRelay(pool, FakePort(process))
        sid = await relay.start(profile, "account1", peer=PEER)
        try:
            os.write(slave, CHALLENGE)
            event = await event_until(relay, profile, sid, RelayState.WAITING_USER)
            assert event.needs_paste
            await relay.code(profile, sid, TEST_CODE, peer=PEER)
            # The slave line discipline translates CR to newline; the fake process sees
            # only the code and that one terminator, never a prompt/argv/menu override.
            received = os.read(slave, PTY_CHUNK)
            assert received == TEST_CODE.encode() + b"\n"
            await relay.forget(profile, sid, peer=PEER)
            assert cleanup.is_set()
            assert pool.snapshot().total == 0
            with pytest.raises(OSError, match="Bad file descriptor"):
                os.fstat(master)
        finally:
            os.close(slave)

    asyncio.run(scenario())


def test_final_relay_vocabulary_cannot_claim_done_ok() -> None:
    assert "DONE_OK" not in {state.value for state in RelayState}
    assert RelayState.VERIFYING in FINAL_RELAY_STATES


class ReceiptBoundProcess(FakeProcess):
    """Cleanup that, like the IMAGE session close, cannot be confirmed once interrupted.

    helper_client.HelperSession.cancel_and_wait answers any cancellation that reaches it by
    holding the shared HelperClient and raising a closed ValueError (HelperHeldError).
    A chatty process keeps printing harmless lines, so only the TTL can end it.
    """

    def __init__(self, *, chatty: bool) -> None:
        super().__init__()
        self.chatty = chatty
        self.gate = asyncio.Event()
        self.cleanup = self.gate
        self.cleanup_started = asyncio.Event()
        self.held = False

    async def read(self, limit: int) -> bytes:
        if not self.chatty:
            return await super().read(limit)
        assert limit == PTY_CHUNK
        await asyncio.sleep(0.01)
        return b".\r\n"

    async def close(self) -> None:
        self.cleanup_started.set()
        try:
            await super().close()
        except asyncio.CancelledError:
            self.held = True
            raise ValueError("IMAGE cleanup unconfirmed") from None


@pytest.mark.parametrize("control", ["cancel", "forget"])
@pytest.mark.parametrize(
    ("ending", "state", "reason"),
    [
        ("refusal", RelayState.FAILED, RelayReason.PASSWORD_PROMPT_REFUSED),
        ("idle", RelayState.EXPIRED, RelayReason.IDLE),
        ("ttl", RelayState.EXPIRED, RelayReason.TTL),
    ],
)
def test_a_control_after_the_relay_ended_on_its_own_never_interrupts_its_cleanup(
    ending: str,
    state: RelayState,
    reason: RelayReason,
    control: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review confirmed[2]: a cancel/disconnect during the relay's OWN post-terminal cleanup
    waits for the same receipt; it never cancels that cleanup, latches the helper or leaks
    the provider lease."""

    async def scenario() -> None:
        if ending != "refusal":
            monkeypatch.setattr(signin, "_MILLISECONDS", TIME_SCALE)
        table = profiles()
        pool = SlotPool(table)
        process = ReceiptBoundProcess(chatty=ending == "ttl")
        relay = SignInRelay(pool, FakePort(process))
        profile = table.for_peer(PEER.uid)
        sid = await relay.start(profile, "account1", peer=PEER)
        if ending == "refusal":
            process.output.put_nowait(b"Password: ")
        async with asyncio.timeout(2):
            await process.cleanup_started.wait()
        # The relay ended on its own; no final event is out yet and the lease is held while
        # its own cleanup awaits the helper receipt.
        item = relay._sessions[sid]
        assert item.state not in FINAL_RELAY_STATES
        assert relay.active(profile.provider)
        assert pool.snapshot().total == 1

        async def control_now() -> RelayEvent | None:
            if control == "cancel":
                return await relay.cancel(profile, sid, peer=PEER)
            await relay.forget(profile, sid, peer=PEER)  # the start socket disconnected
            return None

        waiter = asyncio.create_task(control_now())
        for _ in range(5):
            await asyncio.sleep(  # guard-ok: 5 turns; cleanup held
                0
            )
        assert not process.held
        assert not waiter.done()  # it waits for the SAME cleanup receipt
        process.gate.set()
        async with asyncio.timeout(2):
            result = await waiter
        assert not process.held
        assert process.closed.is_set()
        final = item.last_event
        assert final is not None
        assert (final.state, final.reason) == (state, reason)
        assert result == (final if control == "cancel" else None)
        assert pool.snapshot().total == 0
        assert not relay.active(profile.provider)
        assert not any(item.ring._data)
        if control == "cancel":
            await relay.forget(profile, sid, peer=PEER)
        assert sid not in relay._sessions

    asyncio.run(scenario())


@pytest.mark.parametrize("control", ["cancel", "forget"])
@pytest.mark.parametrize(
    ("ending", "state", "reason"),
    [
        ("refusal", RelayState.FAILED, RelayReason.PASSWORD_PROMPT_REFUSED),
        ("control", RelayState.CANCELLED, RelayReason.CANCELLED),
    ],
)
def test_a_cancelled_control_waiter_never_forwards_its_cancellation_into_the_cleanup(
    ending: str, state: RelayState, reason: RelayReason, control: str
) -> None:
    """Review of confirmed[2]: a shutdown cancels every connection task, also a control or
    disconnect handler that waits for the relay's cleanup. That cancellation never reaches the
    cleanup (``asyncio.gather`` forwarded it): no hold, the lease is released and the session
    forgotten once the receipt arrives, and only then does the handler end cancelled."""

    async def scenario() -> None:
        table = profiles()
        pool = SlotPool(table)
        process = ReceiptBoundProcess(chatty=False)
        relay = SignInRelay(pool, FakePort(process))
        profile = table.for_peer(PEER.uid)
        sid = await relay.start(profile, "account1", peer=PEER)
        process.output.put_nowait(CHALLENGE)
        await event_until(relay, profile, sid, RelayState.WAITING_USER)
        item = relay._sessions[sid]
        if ending == "refusal":
            process.output.put_nowait(b"Password: ")
            async with asyncio.timeout(2):
                await process.cleanup_started.wait()

        async def control_now() -> None:
            if control == "cancel":
                await relay.cancel(profile, sid, peer=PEER)
            else:
                await relay.forget(profile, sid, peer=PEER)  # the start socket disconnected

        handler = asyncio.create_task(control_now())
        async with asyncio.timeout(2):
            await process.cleanup_started.wait()  # "control": this handler's cancel began it
        for _ in range(5):
            await asyncio.sleep(  # guard-ok: 5 turns; cleanup held
                0
            )
        assert not handler.done()
        handler.cancel()  # what _OwnedServer.close_connections does to every connection task
        for _ in range(5):
            await asyncio.sleep(  # guard-ok: 5 turns; cleanup held
                0
            )
        assert not process.held
        assert not handler.done()  # a cancelled handler still waits for the SAME receipt
        assert pool.snapshot().total == 1
        process.gate.set()
        async with asyncio.timeout(2):
            with pytest.raises(asyncio.CancelledError):
                await handler
        assert not process.held
        assert process.closed.is_set()
        final = item.last_event
        assert final is not None
        assert (final.state, final.reason) == (state, reason)
        assert pool.snapshot().total == 0
        assert not relay.active(profile.provider)
        assert not any(item.ring._data)
        if control == "cancel":
            await relay.forget(profile, sid, peer=PEER)
        assert sid not in relay._sessions

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("ending", "state", "reason"),
    [
        ("refusal", RelayState.FAILED, RelayReason.PASSWORD_PROMPT_REFUSED),
        ("idle", RelayState.EXPIRED, RelayReason.IDLE),
    ],
)
def test_a_code_during_the_relays_own_cleanup_is_refused_and_never_reaches_the_pty(
    ending: str, state: RelayState, reason: RelayReason, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of confirmed[2]: the final event follows the cleanup receipt, so the state still
    reads WAITING_USER while the relay's own cleanup runs. A code then is refused as after a
    final state: nothing reaches a prompt the relay refused or expired, no CODE_SUBMITTED."""

    async def scenario() -> None:
        if ending == "idle":
            monkeypatch.setattr(signin, "_MILLISECONDS", TIME_SCALE)
        table = profiles()
        pool = SlotPool(table)
        process = ReceiptBoundProcess(chatty=False)
        relay = SignInRelay(pool, FakePort(process))
        profile = table.for_peer(PEER.uid)
        sid = await relay.start(profile, "account1", peer=PEER)
        process.output.put_nowait(CHALLENGE)
        challenge = await event_until(relay, profile, sid, RelayState.WAITING_USER)
        assert challenge.needs_paste
        if ending == "refusal":
            process.output.put_nowait(b"Password: ")
        async with asyncio.timeout(2):
            await process.cleanup_started.wait()
        item = relay._sessions[sid]
        assert item.state is RelayState.WAITING_USER
        assert item.waiting
        with pytest.raises(SignInError, match="not awaiting code"):
            await relay.code(profile, sid, TEST_CODE, peer=PEER)
        assert not process.writes
        assert item.attempts == 0
        assert item.last_event == challenge
        assert not process.held
        process.gate.set()
        async with asyncio.timeout(2):
            final = await relay.next_event(profile, sid, peer=PEER)
        assert (final.state, final.reason) == (state, reason)
        assert not process.writes
        assert pool.snapshot().total == 0
        assert not relay.active(profile.provider)
        await relay.forget(profile, sid, peer=PEER)
        assert sid not in relay._sessions

    asyncio.run(scenario())
