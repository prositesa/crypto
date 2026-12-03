"""Concrete adapter coordination on REAL pipes/PTYs and synthetic IMAGE receipt peers.

The explicit grant seam bypasses root authentication ONLY in these UID1000 unit
fixtures. No provider, actual root/UID acceptance, account binding authority,
sbox charter receiver or phase acceptance is claimed by these synthetic peers.
"""

from __future__ import annotations

import asyncio
import fcntl
import hashlib
import json
import os
import select
import signal
import socket
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_helper_client import frame, terminal
from tests.safebox.attestd.test_slots import profiles
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox import wire
from trader_safebox.attestd import execution as owner
from trader_safebox.attestd import helper_client as transport
from trader_safebox.attestd.protocol import BoundCall, CallBody, CallRunV2, bind_call, encode_call
from trader_safebox.attestd.render import RenderedPrompt, render_prompt
from trader_safebox.attestd.reply import OutputStop, PreSpawnCode
from trader_safebox.attestd.server import ExecutedCall, PreSpawnRefusal
from trader_safebox.attestd.signin import SignInError
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader_safebox.attestd.spawn_profile import LaunchProfile

CHARTER = b"SYNTHETIC stored charter; not a production sbox response"
ACCOUNT = "acc_" + "0" * 26
CALL = "cal_" + "1" * 26
EPISODE = "epi_" + "2" * 26
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def bound(provider: str = "codex_cli") -> BoundCall:
    peer, model = {"codex_cli": (1133, "gpt-test"), "agy_cli": (1132, "gemini-test")}[provider]
    body = CallBody("ROLE", "user prompt", "brain.decision.v1", '{"type":"object"}')
    value = CallRunV2(
        CALL,
        EPISODE,
        wire.CallKind.FINAL,
        "FINAL",
        model,
        body,
        hashlib.sha256(CHARTER).hexdigest(),
    )
    return bind_call(value, peer_uid=peer, profiles=profiles())


def synthetic_binding(
    profile: LaunchProfile, *, call: BoundCall | None = None
) -> owner.AccountBinding:
    """Core-shaped DATA only: no journal, native identity, mount or HOME authority.

    Recompute the raw6 hash from this exact call, including any body mutation.
    The separate full-request and journal hashes are declared synthetic values.
    """
    context: dict[str, object] = {
        "format": "brain.account-login-context.v1"
        if call is None
        else "brain.account-call-context.v1",
        "provider_id": profile.provider,
        "runner_uid": profile.runner_uid,
        "account_id": ACCOUNT,
        "boot_id": "12345678-1234-1234-1234-123456789abc",
        "time_namespace": "time:[12345]",
        "issued_mono_ns": 999,
        "expires_mono_ns": 1100,
        "start_nonce": "a" * 32,
    }
    reference = f"login/{profile.provider}.json"
    if call is None:
        context.update(
            {
                "core_signin_session_id": "sgn_" + "3" * 26,
                "account_add_record_hash": "b" * 64,
                "signin_admin_record_hash": "c" * 64,
            }
        )
    else:
        digest = hashlib.sha256(encode_call(call.request)).hexdigest()
        context.update(
            {
                "call_id": call.request.call_id,
                "call_payload_sha256": digest,
                "kind": call.request.kind.value,
                "model": call.request.model,
                "episode_id": call.request.episode_id,
                "request_sha256": "d" * 64,
                "dispatch_record_hash": "e" * 64,
                "invocation_record_hash": "f" * 64,
            }
        )
        reference = f"calls/{call.request.call_id}.{digest}.json"
    data = (
        json.dumps(context, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")
    return owner.AccountBinding(
        ACCOUNT,
        profile.provider,
        profile.cli_uid,
        f"/home/ai/{profile.provider.removesuffix('_cli')}/accounts/{ACCOUNT}/home",
        reference,
        hashlib.sha256(data).hexdigest(),
    )


class Charter:
    async def charter_core(self) -> bytes:
        return CHARTER


class Pipes:
    def __init__(self) -> None:
        self.all = (*os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC))
        os.set_blocking(self.all[0], False)
        self.left, self.right = socket.socketpair()
        self.left.settimeout(0.0)
        self.right.settimeout(0.0)
        self.clock = SystemClock()
        self.helper = transport.HelperClient(
            self.clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000
        )
        self.session = transport.HelperSession(
            self.helper, self.left, (self.all[1], self.all[2], self.all[4]), 1000
        )
        self.input = b""
        self.input_read = asyncio.Event()
        self.input_waiting = asyncio.Event()
        self.ready = asyncio.Event()
        self.release = asyncio.Event()

    async def grant(
        self,
        call: BoundCall,
        rendered: RenderedPrompt | None,
        binding: owner.AccountBinding | None = None,
        *,
        accounts: owner.AccountBindingPort | None = None,
    ) -> transport.HelperSession:
        # Reuse the ACTUAL request validator. Only the native root grant is synthetic.
        assert isinstance(accounts, Accounts)
        assert binding == await accounts.for_call(call)
        packet = json.loads(transport._request(call, rendered, binding))
        assert packet["provider"] == call.profile.provider
        assert set(packet) == {
            "helper_mode",
            "provider",
            "kind",
            "model",
            "system",
            "prompt",
            "schema_id",
            "schema",
            "helper_version",
            "account_id",
            "context_ref",
            "context_sha256",
        }
        assert packet["helper_version"] == 2
        assert binding is not None
        assert packet["account_id"] == binding.account_id
        assert packet["context_ref"] == binding.context_ref
        assert packet["context_sha256"] == binding.context_sha256
        return self.session

    def read_input(self) -> bytes:
        """Keep the synchronous fixture API bounded for existing external callers."""
        chunks: list[bytes] = []
        deadline = self.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        while True:
            remaining = deadline - self.clock.monotonic_ns()
            if remaining <= 0 or not select.select([self.all[0]], [], [], remaining / 1e9)[0]:
                raise TimeoutError("fixture stdin writer did not reach EOF")
            try:
                data = os.read(self.all[0], 65536)
            except BlockingIOError:
                continue
            if not data:
                return b"".join(chunks)
            chunks.append(data)
            self.input = b"".join(chunks)

    async def read_input_async(self) -> bytes:
        """Cancellable real-FD reads; no executor thread can outlive its peer task."""
        loop = asyncio.get_running_loop()
        chunks: list[bytes] = []
        async with asyncio.timeout(WAIT_S):
            while True:
                readable: asyncio.Future[None] = loop.create_future()

                def ready(held: asyncio.Future[None] = readable) -> None:
                    if not held.done():
                        held.set_result(None)

                loop.add_reader(self.all[0], ready)
                self.input_waiting.set()
                try:
                    await readable
                finally:
                    loop.remove_reader(self.all[0])
                try:
                    data = os.read(self.all[0], 65536)
                except BlockingIOError:
                    continue
                if not data:
                    return b"".join(chunks)
                chunks.append(data)
                self.input = b"".join(chunks)
                self.input_read.set()

    async def peer(self, mode: str) -> None:
        async with asyncio.timeout(WAIT_S):
            await self._peer(mode)

    async def _peer(self, mode: str) -> None:
        self.input = await self.read_input_async()
        if mode == "prompt":
            os.write(self.all[5], b"Authentication required. Please visit the URL to log in:")
        else:
            os.write(self.all[3], b"actual owned stdout")
            os.write(self.all[5], b"actual owned stderr")
        if mode in {"prompt", "cancel"}:
            self.ready.set()
            assert await asyncio.get_running_loop().sock_recv(self.right, 1) == b"C"
        os.close(self.all[3])
        os.close(self.all[5])
        if mode == "eof":
            self.ready.set()
            await self.release.wait()
        if mode == "cleanup_failed":
            packet = {
                "type": "helper.failure",
                "version": 1,
                "code": "CLEANUP_FAILED",
                "cleanup": "FAILED",
                "wait_status": 0,
                "peak_rss_bytes": 1,
            }
        else:
            packet = terminal(
                status=signal.SIGTERM if mode in {"prompt", "cancel"} else 7 << 8,
                reason="CANCELLED" if mode in {"prompt", "cancel"} else "EXITED",
            )
        await asyncio.get_running_loop().sock_sendall(self.right, frame(packet))
        self.right.shutdown(socket.SHUT_WR)

    def close(self) -> None:
        transport._close(self.all)
        self.left.close()
        self.right.close()


@pytest.fixture
def pipes() -> Iterator[Pipes]:
    value = Pipes()
    try:
        yield value
    finally:
        value.close()


def test_missing_charter_producer_holds_before_any_helper_request(
    pipes: Pipes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipes.helper, "start_call", pipes.grant)
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=None, accounts=Accounts()
    )
    with pytest.raises(transport.HelperHeldError, match=r"charter\.get producer unavailable"):
        asyncio.run(execution.execute(bound()))
    assert pipes.session._owned


def test_actual_render_stdin_owned_pipes_and_real_receipt_are_returned(
    pipes: Pipes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipes.helper, "start_call", pipes.grant)
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=Charter(), accounts=Accounts()
    )

    async def run() -> ExecutedCall | PreSpawnRefusal:
        peer = asyncio.create_task(pipes.peer("normal"))
        try:
            async with asyncio.timeout(WAIT_S):
                result = await execution.execute(bound())
                await peer
                return result
        finally:
            peer.cancel()
            await asyncio.gather(peer, return_exceptions=True)

    result = asyncio.run(run())
    assert isinstance(result, ExecutedCall)
    assert result.rendered == render_prompt(bound(), CHARTER.decode("ascii"))
    assert result.rendered is not None
    assert pipes.input == result.rendered.prompt
    assert result.drained.stdout == b"actual owned stdout"
    assert result.drained.stderr == b"actual owned stderr"
    assert (result.exit_code, result.signal, result.stop) == (7, None, None)
    assert result.t_start_ns <= result.t_end_ns


def test_live_prompt_cancels_before_eof_and_retains_actual_stop(
    pipes: Pipes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipes.helper, "start_call", pipes.grant)
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=Charter(), accounts=Accounts()
    )

    async def run() -> ExecutedCall | PreSpawnRefusal:
        peer = asyncio.create_task(pipes.peer("prompt"))
        try:
            async with asyncio.timeout(WAIT_S):
                result = await execution.execute(bound("agy_cli"))
                await peer
                return result
        finally:
            peer.cancel()
            await asyncio.gather(peer, return_exceptions=True)

    result = asyncio.run(run())
    assert isinstance(result, ExecutedCall)
    assert result.drained.stop is OutputStop.SIGN_IN_PROMPT
    assert result.signal == signal.SIGTERM
    assert pipes.input == b""  # Actual ARGV profile; no invented stdin input.


def test_cancellation_waits_for_helper_cleanup_before_propagating(
    pipes: Pipes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipes.helper, "start_call", pipes.grant)
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=Charter(), accounts=Accounts()
    )

    async def run() -> None:
        peer = asyncio.create_task(pipes.peer("cancel"))
        task = asyncio.create_task(execution.execute(bound()))
        try:
            async with asyncio.timeout(WAIT_S):
                await pipes.ready.wait()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                await peer
                assert pipes.session._complete
                assert pipes.left.fileno() == -1
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            peer.cancel()
            await asyncio.gather(peer, return_exceptions=True)

    asyncio.run(run())


def test_pipe_eof_is_not_a_terminal_receipt(pipes: Pipes, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pipes.helper, "start_call", pipes.grant)
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=Charter(), accounts=Accounts()
    )

    async def run() -> None:
        peer = asyncio.create_task(pipes.peer("eof"))
        task = asyncio.create_task(execution.execute(bound()))
        try:
            async with asyncio.timeout(WAIT_S):
                await pipes.ready.wait()
                assert not task.done()
                assert not pipes.session._complete
                pipes.release.set()
                assert isinstance(await task, ExecutedCall)
                await peer
        finally:
            pipes.release.set()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            peer.cancel()
            await asyncio.gather(peer, return_exceptions=True)

    asyncio.run(run())


def test_cleanup_failure_returns_no_output_and_holds_further_calls(
    pipes: Pipes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipes.helper, "start_call", pipes.grant)
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=Charter(), accounts=Accounts()
    )

    async def run() -> None:
        peer = asyncio.create_task(pipes.peer("cleanup_failed"))
        try:
            async with asyncio.timeout(WAIT_S):
                with pytest.raises(transport.HelperError):
                    await execution.execute(bound())
                await peer
                assert pipes.helper._held
        finally:
            peer.cancel()
            await asyncio.gather(peer, return_exceptions=True)

    asyncio.run(run())


def test_held_before_stdin_cancels_the_actual_pending_reader(pipes: Pipes) -> None:
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=None, accounts=Accounts()
    )

    async def run() -> None:
        task = asyncio.create_task(pipes.peer("normal"))
        try:
            async with asyncio.timeout(WAIT_S):
                await pipes.input_waiting.wait()
                assert not task.done()
                with pytest.raises(
                    transport.HelperHeldError, match=r"charter\.get producer unavailable"
                ):
                    await execution.execute(bound())
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        assert task.cancelled()
        assert pipes.input == b""
        assert pipes.session._owned

    asyncio.run(run())


def test_peer_cancel_before_stdin_eof_retains_actual_partial_input(pipes: Pipes) -> None:
    async def run() -> None:
        task = asyncio.create_task(pipes.peer("normal"))
        try:
            async with asyncio.timeout(WAIT_S):
                os.write(pipes.all[1], b"actual partial input")
                await pipes.input_read.wait()
                assert pipes.input == b"actual partial input"
                assert not task.done()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            assert pipes.input == b"actual partial input"
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("code", ["NOT_SIGNED_IN", "ACCOUNT_METADATA_REFUSED", "PROFILE_HELD"])
def test_only_typed_complete_admission_refusal_becomes_prespawn_code(
    pipes: Pipes, monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    async def refuse(
        call: BoundCall,
        rendered: RenderedPrompt | None,
        binding: owner.AccountBinding | None = None,
        *,
        accounts: owner.AccountBindingPort | None = None,
    ) -> transport.HelperSession:
        assert isinstance(accounts, Accounts)
        assert binding == await accounts.for_call(call)
        del rendered
        raise transport.HelperRefusalError(code, "COMPLETE")

    monkeypatch.setattr(pipes.helper, "start_call", refuse)
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=Charter(), accounts=Accounts()
    )
    assert asyncio.run(execution.execute(bound())) == PreSpawnRefusal(PreSpawnCode(code))


class Accounts:
    """Synthetic account DATA seam; never a protected Core/Root producer."""

    def __init__(self, binding: owner.AccountBinding | None = None) -> None:
        self.value = binding
        self.seen: list[str] = []

    async def bind(self, profile: LaunchProfile, account_id: str) -> owner.AccountBinding:
        self.seen.append(account_id)
        return self.value if self.value is not None else synthetic_binding(profile)

    async def for_call(self, call: BoundCall) -> owner.AccountBinding:
        return self.value if self.value is not None else synthetic_binding(call.profile, call=call)

    async def revalidate(
        self,
        binding: owner.AccountBinding,
        profile: LaunchProfile,
        *,
        call: BoundCall | None = None,
    ) -> owner.AccountBinding:
        expected = self.value if self.value is not None else synthetic_binding(profile, call=call)
        assert binding == expected
        return expected


def test_missing_account_binding_holds_before_login_request(pipes: Pipes) -> None:
    port = owner.HelperSignInPort(pipes.helper, accounts=None)
    with pytest.raises(transport.HelperHeldError, match="account binding producer unavailable"):
        asyncio.run(port.start(profiles().for_peer(1131), "account-one"))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("account_id", "different-account"),
        ("provider", "codex_cli"),
        ("cli_uid", 1103),
        ("cli_uid", True),
        ("home", "/home/ai/codex"),
    ],
)
def test_account_label_and_actual_selected_home_cannot_be_ignored(
    pipes: Pipes, field: str, value: object
) -> None:
    profile = profiles().for_peer(1131)
    binding = synthetic_binding(profile)
    # The real typed guard accepts the base BEFORE the sole parameterized mutation.
    transport.validate_account_binding(binding, profile)
    object.__setattr__(binding, field, value)
    accounts = Accounts(binding)
    port = owner.HelperSignInPort(pipes.helper, accounts=accounts)
    with pytest.raises(transport.HelperHeldError, match="authenticated account context refused"):
        asyncio.run(port.start(profile, ACCOUNT))
    assert accounts.seen == [ACCOUNT]


@pytest.mark.parametrize("signalled", [False, True])
def test_bound_signin_owns_pty_and_wait_requires_normal_raw_exit(
    pipes: Pipes, monkeypatch: pytest.MonkeyPatch, signalled: bool
) -> None:
    master, slave = os.openpty()
    session = transport.HelperSession(pipes.helper, pipes.left, (master,), 1000)

    async def login(
        profile: LaunchProfile,
        binding: owner.AccountBinding | None = None,
        *,
        accounts: owner.AccountBindingPort | None = None,
    ) -> transport.HelperSession:
        assert profile.provider == "claude_cli"
        assert isinstance(accounts, Accounts)
        assert binding == synthetic_binding(profile)
        return session

    monkeypatch.setattr(pipes.helper, "start_login", login)
    accounts = Accounts(synthetic_binding(profiles().for_peer(1131)))
    port = owner.HelperSignInPort(pipes.helper, accounts=accounts)

    async def run() -> None:
        process = await port.start(profiles().for_peer(1131), ACCOUNT)
        os.write(slave, b"challenge")
        assert await process.read(64) == b"challenge"
        await process.write(b"CODE\n")
        assert os.read(slave, 64) == b"CODE\n"
        pipes.right.sendall(frame(terminal(status=signal.SIGTERM if signalled else 0)))
        pipes.right.shutdown(socket.SHUT_WR)
        if signalled:
            with pytest.raises(SignInError, match="did not exit normally"):
                await process.wait()
        else:
            assert await process.wait() == 0
        await process.close()

    try:
        asyncio.run(run())
    finally:
        transport._close((master, slave))


@pytest.mark.parametrize(
    ("status", "reason", "complete"),
    [
        (7 << 8, "EXITED", False),
        (int(signal.SIGTERM), "EXITED", False),
        (0, "TIMEOUT", False),
        (0, "EXITED", False),
        (0, "EXITED", True),
    ],
)
def test_real_early_stdin_close_retains_failures_but_never_accepts_incomplete_success(
    pipes: Pipes,
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    reason: str,
    complete: bool,
) -> None:
    monkeypatch.setattr(pipes.helper, "start_call", pipes.grant)
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=Charter(), accounts=Accounts()
    )
    call = bound()
    # A real bounded pipe, not a mocked os.write: prompt cannot fit in its buffer.
    capacity = fcntl.fcntl(pipes.all[1], fcntl.F_SETPIPE_SZ, 4096)
    call = replace(
        call,
        request=replace(call.request, body=replace(call.request.body, user_text="x" * (96 * 1024))),
    )
    assert len(render_prompt(call, CHARTER.decode()).prompt) > capacity
    stdout = b"actual terminal refusal stdout"
    stderr = b"actual terminal authentication/argument refusal stderr"

    async def peer() -> None:
        if complete:
            pipes.input = await pipes.read_input_async()
        else:
            os.close(pipes.all[0])
        os.write(pipes.all[3], stdout)
        os.write(pipes.all[5], stderr)
        os.close(pipes.all[3])
        os.close(pipes.all[5])
        await asyncio.get_running_loop().sock_sendall(
            pipes.right, frame(terminal(status=status, reason=reason))
        )
        pipes.right.shutdown(socket.SHUT_WR)

    async def scenario() -> None:
        task = asyncio.create_task(peer())
        try:
            if not complete and status == 0 and reason == "EXITED":
                with pytest.raises(transport.HelperHeldError, match="complete input"):
                    await execution.execute(call)
            else:
                result = await execution.execute(call)
                assert isinstance(result, ExecutedCall)
                assert result.drained.stdout == stdout
                assert result.drained.stderr == stderr
                assert result.stop == (OutputStop.TIMEOUT if reason == "TIMEOUT" else None)
                if reason == "EXITED" and status == 7 << 8:
                    assert (result.exit_code, result.signal) == (7, None)
                elif status == int(signal.SIGTERM):
                    assert (result.exit_code, result.signal) == (None, int(signal.SIGTERM))
                else:
                    assert result.exit_code == 0
                if complete:
                    assert pipes.input == render_prompt(call, CHARTER.decode()).prompt
            await task
            assert pipes.session.connection.fileno() == -1
            assert not pipes.helper._held
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())
