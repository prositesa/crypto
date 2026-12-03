"""Same STATUS executor/slots on real owned pipes, stream EOF and sealed output.

Account/approved-code ports and the Root grant are declared DATA, matching the
retained V1 fixtures. Actual kernel pipe/socket/terminal decoding and cleanup are
untouched; no native Root/CLI/SIGNEDIN or phase acceptance is claimed.
"""

from __future__ import annotations

import asyncio
import errno
import json
import os
import socket
import sys
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.attestd.status_reply_v2 import decode_status_reply_v2
from tests.safebox.attestd.test_account_status_operation import (
    AccountsData,
    IdentityData,
    NoAttestsData,
    NoCallsData,
)
from tests.safebox.attestd.test_account_status_protocol import request as signin_request
from tests.safebox.attestd.test_current_status_context import binding_data, context_data
from tests.safebox.attestd.test_execution import Pipes
from tests.safebox.attestd.test_helper_client import frame, terminal
from tests.safebox.attestd.test_helper_terminal_eof import _seen_terminal
from tests.safebox.attestd.test_slots import profiles
from tests.safebox.attestd.test_status_core_custody import custody_data
from tests.safebox.attestd.test_status_current_release import release_data
from tests.unit.service import canary_status_fixture as startup_fixture
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Genuine publisher files, native UID/mount leaves explicitly DATA.
from tests.unit.service.test_brain_current_status import (
    current_denial_query,
    install_forward_then_raise,
    observe_forward_failure,
    retire_current_from_native,
    startup_data,
)
from tests.unit.service.test_brain_installation import _projection
from trader_domain.brain_wire import BrainReason
from trader_domain.clock import ManualClock
from trader_safebox.attestd import accounts as context_owner
from trader_safebox.attestd import helper_client as transport
from trader_safebox.attestd.identity import ContextIdentity
from trader_safebox.attestd.output import read_sealed
from trader_safebox.attestd.server import AttestServer
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.status_core_rpc import StatusCoreRpc
from trader_safebox.attestd.status_current_release import StatusCurrentRelease
from trader_safebox.attestd.status_current_wire import CurrentStatusDeniedError
from trader_safebox.attestd.status_execution import HelperStatusExecution, StatusCodeIdentity
from trader_safebox.attestd.status_identity_rpc import StatusIdentityRpc
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV2,
    StatusBindingV2,
    StatusNotStartedError,
    StatusOutputV2,
    StatusRefused,
    StatusRefusedV2,
    _object,
    encode_status_reply_v2,
    validate_status_binding_v2,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterator

    from tests.unit.service.test_brain_current_status import StartupData
    from trader_safebox.attestd.runtime import ReleaseIdentity
    from trader_safebox.attestd.spawn_profile import LaunchProfile
    from trader_safebox.vault.clock import Clock


class CurrentAccountsData(AccountsData):
    def __init__(self, pipes: Pipes, permit: Path) -> None:
        super().__init__(pipes)
        self.permit = permit
        self.raw = b"CURRENT-PERMIT-DATA"
        permit.write_bytes(self.raw)
        self.current = binding_data(
            profiles().for_peer(1133),
            context_data(self.clock.monotonic_ns()),
            self.clock.monotonic_ns(),
        )

    def _check(self, profile: LaunchProfile, selected: AccountStatusRequestV2) -> StatusBindingV2:
        validate_status_binding_v2(self.current, profile, selected)
        if not self.permit.is_file() or self.permit.read_bytes() != self.raw:
            raise transport.HelperHeldError("DATA current permit retired")
        return self.current

    async def for_current_status(
        self, profile: LaunchProfile, selected: AccountStatusRequestV2
    ) -> StatusBindingV2:
        self.events.append("current-refresh")
        return self._check(profile, selected)

    async def revalidate_current_status(
        self, binding: StatusBindingV2, profile: LaunchProfile
    ) -> StatusBindingV2:
        self.events.append("current-cached")
        assert binding == self.current
        return self._check(profile, binding.request)


class CurrentIdentityData(IdentityData):
    def __init__(self, code: Path) -> None:
        self.path = code
        code.write_bytes(b"CODE-MEASUREMENT-DATA")

    async def current_v2(
        self, profile: LaunchProfile, selected: AccountStatusRequestV2
    ) -> StatusCodeIdentity:
        selected.__post_init__()
        if not self.path.is_file():
            raise transport.HelperHeldError("DATA current code retired")
        assert profile.tree_sha256 is not None
        return StatusCodeIdentity(
            profile.provider, profile.runner_uid, profile.version, profile.tree_sha256
        )

    async def revalidate_v2(
        self, code: StatusCodeIdentity, profile: LaunchProfile, selected: AccountStatusRequestV2
    ) -> None:
        assert await self.current_v2(profile, selected) == code
        code.check(profile)


class CurrentRig:
    def __init__(self, path: Path) -> None:
        self.pipes = Pipes()
        self.table = profiles()
        self.profile = self.table.for_peer(1133)
        self.slots = SlotPool(self.table)
        self.accounts = CurrentAccountsData(self.pipes, path / "permit-DATA")
        self.identity = CurrentIdentityData(path / "code-DATA")
        self.service = HelperStatusExecution(
            self.table,
            self.slots,
            self.pipes.helper,
            self.pipes.clock,
            accounts=self.accounts,
            identity=self.identity,
        )
        self.granted = asyncio.Event()
        self.requests: list[dict[str, object]] = []

    @property
    def check(self) -> AccountStatusRequestV2:
        return self.accounts.current.request

    async def grant(
        self,
        data: bytes,
        kind: transport.HandoffKind,
        duration: int,
        revalidate: Callable[[], Awaitable[None]] | None = None,
    ) -> transport.HelperSession:
        assert kind is transport.HandoffKind.CALL
        assert duration > 0
        assert revalidate is not None
        await revalidate()  # Actual production no-write fence; only Root authentication is DATA.
        packet = json.loads(data)
        assert packet == {
            "helper_version": 2,
            "helper_mode": "CALL",
            "kind": "STATUS",
            "provider": self.profile.provider,
            "account_id": self.check.account_id,
            "context_ref": "status/codex_cli.json",
            "context_sha256": self.check.context_sha256,
            "timeout_ms": duration,
            "system": "",
            "prompt": "",
            "schema_id": "",
            "schema": "",
        }
        self.requests.append(packet)
        self.granted.set()
        return self.pipes.session

    def close(self) -> None:
        self.pipes.close()


@pytest.mark.parametrize("cancelled", [False, True])
def test_current_output_waits_real_terminal_eof_and_shared_v1_v2_provider_slot(  # noqa: PLR0915 -- One actual owned lifetime includes cross-family slot witnesses before EOF.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cancelled: bool
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Keep each causal witness inside the same owned lifetime.
        rig = CurrentRig(tmp_path)
        cancel, release = asyncio.Event(), asyncio.Event()
        monkeypatch.setattr(rig.pipes.helper, "_start", rig.grant)
        seen = _seen_terminal(monkeypatch)

        async def peer() -> None:
            assert await asyncio.to_thread(rig.pipes.read_input) == b""
            if cancelled:
                cancel.set()
                assert await asyncio.get_running_loop().sock_recv(rig.pipes.right, 1) == b"C"
            os.write(rig.pipes.all[5], b"Logged in using ChatGPT\n")
            os.close(rig.pipes.all[3])
            os.close(rig.pipes.all[5])
            await asyncio.get_running_loop().sock_sendall(
                rig.pipes.right,
                frame(
                    terminal(
                        status=15 if cancelled else 0, reason="CANCELLED" if cancelled else "EXITED"
                    )
                ),
            )
            await release.wait()
            rig.pipes.right.shutdown(socket.SHUT_WR)

        native = asyncio.create_task(peer())
        work = asyncio.create_task(rig.service.execute(rig.profile, rig.check, cancel))
        result = None
        try:
            async with asyncio.timeout(1):
                await seen.wait()
            assert len(rig.requests) == 1
            assert rig.slots.snapshot().total == 1
            assert not work.done()
            assert not bool(rig.pipes.session._complete)
            legacy = await rig.service.execute(rig.profile, signin_request(), asyncio.Event())
            duplicate = await rig.service.execute(rig.profile, rig.check, asyncio.Event())
            assert type(legacy.metadata) is StatusRefused
            assert legacy.metadata.code == "SLOT_BUSY"
            assert type(duplicate.metadata) is StatusRefusedV2
            assert duplicate.metadata.code == "SLOT_BUSY"
            legacy.close()
            duplicate.close()
            release.set()
            result = await work
            assert type(result.metadata) is StatusOutputV2
            assert result.metadata.request == rig.check
            assert result.descriptor is not None
            stdout, stderr = read_sealed(
                result.descriptor, result.metadata.stdout_bytes, result.metadata.stderr_bytes
            )
            assert stdout == b""
            assert stderr == b"Logged in using ChatGPT\n"
            assert result.metadata.output_stop == ("CANCELLED" if cancelled else None)
            assert rig.slots.snapshot().total == 0
            assert not rig.service._debts
            assert bool(rig.pipes.session._complete)
            with pytest.raises(OSError, match="Bad file descriptor"):
                os.write(result.descriptor, b"x")
        finally:
            release.set()
            await asyncio.gather(native, work, return_exceptions=True)
            if result is not None:
                result.close()
            rig.close()

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["known-no-start", "unknown-start", "failed-cleanup", "open-eof"])
def test_current_family_keeps_original_debt_until_actual_confirmed_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        rig = CurrentRig(tmp_path)
        rig.pipes.helper.frame_timeout_ms = 50
        rig.pipes.helper.cleanup_timeout_ms = 50

        async def start(
            data: bytes,
            kind: transport.HandoffKind,
            duration: int,
            revalidate: Callable[[], Awaitable[None]] | None = None,
        ) -> transport.HelperSession:
            if fault == "known-no-start":
                raise StatusNotStartedError("DATA known before any credential request")
            if fault == "unknown-start":
                raise transport.HelperHeldError("DATA uncertain request delivery")
            return await rig.grant(data, kind, duration, revalidate)

        monkeypatch.setattr(rig.pipes.helper, "_start", start)

        async def peer() -> None:
            if fault in {"known-no-start", "unknown-start"}:
                return
            assert await asyncio.to_thread(rig.pipes.read_input) == b""
            os.close(rig.pipes.all[3])
            os.close(rig.pipes.all[5])
            packet = terminal()
            if fault == "failed-cleanup":
                packet = {
                    "type": "helper.failure",
                    "version": 1,
                    "code": "CLEANUP_FAILED",
                    "cleanup": "FAILED",
                    "wait_status": 0,
                    "peak_rss_bytes": 1,
                }
            await asyncio.get_running_loop().sock_sendall(rig.pipes.right, frame(packet))
            if fault != "open-eof":
                rig.pipes.right.shutdown(socket.SHUT_WR)

        native = asyncio.create_task(peer())
        try:
            if fault == "known-no-start":
                result = await rig.service.execute(rig.profile, rig.check, asyncio.Event())
                assert type(result.metadata) is StatusRefusedV2
                assert result.metadata.code == "ACCOUNT_METADATA_REFUSED"
                assert result.descriptor is None
                result.close()
                assert rig.slots.snapshot().total == 0
                assert not rig.service._debts
                assert not rig.pipes.helper._held
            else:
                with pytest.raises(transport.HelperError):
                    await rig.service.execute(rig.profile, rig.check, asyncio.Event())
                assert rig.slots.snapshot().total == 1
                assert rig.service._debts[rig.profile.provider].provider == rig.profile.provider
                assert rig.pipes.helper._held
                other = rig.slots.acquire("claude_cli")
                assert rig.slots.snapshot().total == 2
                rig.slots.release(other)
                assert rig.slots.snapshot().total == 1
        finally:
            await asyncio.gather(native, return_exceptions=True)
            rig.close()

    asyncio.run(run())


@pytest.mark.parametrize("lost", ["permit", "code"])
def test_current_clean_success_rechecks_original_permit_and_code_after_native_retirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lost: str
) -> None:
    async def run() -> None:
        rig = CurrentRig(tmp_path)
        monkeypatch.setattr(rig.pipes.helper, "_start", rig.grant)
        seen, release = _seen_terminal(monkeypatch), asyncio.Event()

        async def peer() -> None:
            assert await asyncio.to_thread(rig.pipes.read_input) == b""
            os.close(rig.pipes.all[3])
            os.close(rig.pipes.all[5])
            await asyncio.get_running_loop().sock_sendall(rig.pipes.right, frame(terminal()))
            await release.wait()
            rig.pipes.right.shutdown(socket.SHUT_WR)

        native = asyncio.create_task(peer())
        work = asyncio.create_task(rig.service.execute(rig.profile, rig.check, asyncio.Event()))
        try:
            async with asyncio.timeout(1):
                await seen.wait()
            (rig.accounts.permit if lost == "permit" else rig.identity.path).unlink()
            release.set()
            with pytest.raises(transport.HelperHeldError):
                await work
            assert rig.pipes.session._complete
            assert rig.slots.snapshot().total == 0
            assert not rig.service._debts
            assert len(rig.requests) == 1
        finally:
            release.set()
            await asyncio.gather(native, work, return_exceptions=True)
            rig.close()

    asyncio.run(run())


def test_current_local_expiry_is_known_no_start_and_absent_owner_never_sends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        rig = CurrentRig(tmp_path)
        monkeypatch.setattr(rig.pipes.helper, "_start", rig.grant)
        try:
            rig.service.identity = None
            with pytest.raises(transport.HelperHeldError):
                await rig.service.execute(rig.profile, rig.check, asyncio.Event())
            assert rig.slots.snapshot().total == 0
            rig.service.identity = rig.identity
            rig.accounts.current = replace(
                rig.accounts.current, expires_mono_ns=rig.accounts.current.issued_mono_ns + 1
            )
            result = await rig.service.execute(rig.profile, rig.check, asyncio.Event())
            assert type(result.metadata) is StatusRefusedV2
            assert result.metadata.code == "ACCOUNT_METADATA_REFUSED"
            result.close()
            assert not rig.requests
            assert rig.slots.snapshot().total == 0
            assert not rig.service._debts
        finally:
            rig.close()

    asyncio.run(run())


def test_current_changed_postconnect_permit_sends_zero_actual_socket_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        rig = CurrentRig(tmp_path)
        left, right = socket.socketpair()
        left.setblocking(False)  # noqa: FBT003 -- Real nonblocking tester socket.
        right.setblocking(False)  # noqa: FBT003 -- Real nonblocking tester socket.

        async def connect_data(_deadline: int) -> socket.socket:
            # Explicit pre-authenticated Root-connect DATA seam. SO_PEERCRED and
            # the original _grant/_start/pending-map/send fence are untouched.
            rig.accounts.permit.unlink()
            return left

        monkeypatch.setattr(rig.pipes.helper, "_connect", connect_data)
        try:
            result = await rig.service.execute(rig.profile, rig.check, asyncio.Event())
            assert type(result.metadata) is StatusRefusedV2
            assert result.metadata.code == "ACCOUNT_METADATA_REFUSED"
            assert result.descriptor is None
            result.close()
            async with asyncio.timeout(1):
                assert await asyncio.get_running_loop().sock_recv(right, 1) == b""
            assert left.fileno() == -1
            assert not rig.pipes.helper._held
            assert not rig.pipes.helper._pending_starts
            assert not rig.service._debts
            assert rig.slots.snapshot().total == 0
        finally:
            left.close()
            right.close()
            rig.close()

    asyncio.run(run())


@pytest.mark.parametrize("lost", ["permit", "code"])
def test_current_actual_clean_cancel_keeps_deny_only_result_after_proof_revocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lost: str
) -> None:
    async def run() -> None:
        rig, cancel = CurrentRig(tmp_path), asyncio.Event()
        monkeypatch.setattr(rig.pipes.helper, "_start", rig.grant)

        async def peer() -> None:
            assert await asyncio.to_thread(rig.pipes.read_input) == b""
            (rig.accounts.permit if lost == "permit" else rig.identity.path).unlink()
            cancel.set()
            assert await asyncio.get_running_loop().sock_recv(rig.pipes.right, 1) == b"C"
            os.close(rig.pipes.all[3])
            os.close(rig.pipes.all[5])
            await asyncio.get_running_loop().sock_sendall(
                rig.pipes.right, frame(terminal(status=15, reason="CANCELLED"))
            )
            rig.pipes.right.shutdown(socket.SHUT_WR)

        native = asyncio.create_task(peer())
        result = None
        try:
            result = await rig.service.execute(rig.profile, rig.check, cancel)
            assert type(result.metadata) is StatusOutputV2
            assert result.metadata.output_stop == "CANCELLED"
            assert result.metadata.terminal.reason == "CANCELLED"
            assert rig.pipes.session._complete
            assert rig.slots.snapshot().total == 0
            assert not rig.service._debts
            assert len(rig.requests) == 1
        finally:
            await asyncio.gather(native, return_exceptions=True)
            if result is not None:
                result.close()
            rig.close()

    asyncio.run(run())


def test_current_unknown_preflight_primary_propagates_without_start_or_debt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        rig = CurrentRig(tmp_path)
        primary = RuntimeError("DATA native measurement owner failed")

        async def failed(*_args: object) -> StatusBindingV2:
            raise primary

        monkeypatch.setattr(rig.accounts, "for_current_status", failed)
        monkeypatch.setattr(rig.pipes.helper, "_start", rig.grant)
        try:
            with pytest.raises(RuntimeError) as caught:
                await rig.service.execute(rig.profile, rig.check, asyncio.Event())
            assert caught.value is primary
            assert not rig.requests
            assert not rig.service._debts
            assert rig.slots.snapshot().total == 0
        finally:
            rig.close()

    asyncio.run(run())


@pytest.mark.parametrize("control", ["none", "cancel", "disconnect", "duplicate", "invalid"])
def test_current_server_uses_exact_v2_output_and_original_owned_control_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, control: str
) -> None:
    async def run() -> None:
        rig = CurrentRig(tmp_path)
        monkeypatch.setattr(rig.pipes.helper, "_start", rig.grant)
        server = AttestServer(
            rig.table,
            rig.slots,
            execution=NoCallsData(),
            attestation=NoAttestsData(),
            frame_timeout_ms=1000,
            status=rig.service,
        )
        reader = asyncio.StreamReader()
        sent: list[StatusOutputV2] = []
        descriptors: list[int] = []

        async def send(
            _writer: asyncio.StreamWriter, reply: tuple[bytes, int | None], _timeout_ms: int
        ) -> None:
            metadata = decode_status_reply_v2(reply[0])
            assert type(metadata) is StatusOutputV2
            assert "session_id" not in json.loads(reply[0])
            assert metadata.request == rig.check
            assert reply[1] is not None
            assert read_sealed(reply[1], metadata.stdout_bytes, metadata.stderr_bytes) == (b"", b"")
            sent.append(metadata)
            descriptors.append(reply[1])

        monkeypatch.setattr(server, "_send", send)  # Post-auth internal handler DATA seam only.

        async def peer() -> None:
            assert await asyncio.to_thread(rig.pipes.read_input) == b""
            if control != "none":
                if control == "disconnect":
                    reader.feed_eof()
                else:
                    reader.feed_data({"cancel": b"C", "duplicate": b"CC", "invalid": b"X"}[control])
                assert await asyncio.get_running_loop().sock_recv(rig.pipes.right, 1) == b"C"
            os.close(rig.pipes.all[3])
            os.close(rig.pipes.all[5])
            await asyncio.get_running_loop().sock_sendall(
                rig.pipes.right,
                frame(
                    terminal(
                        status=0 if control == "none" else 15,
                        reason="EXITED" if control == "none" else "CANCELLED",
                    )
                ),
            )
            rig.pipes.right.shutdown(socket.SHUT_WR)

        native = asyncio.create_task(peer())
        try:
            await server._status_connection(
                reader, cast("asyncio.StreamWriter", object()), rig.profile, rig.check
            )
            assert len(sent) == (1 if control in {"none", "cancel"} else 0)
            if sent:
                assert sent[0].output_stop == (None if control == "none" else "CANCELLED")
            assert rig.slots.snapshot().total == 0
            assert not rig.service._debts
            for descriptor in descriptors:
                with pytest.raises(OSError, match="Bad file descriptor"):
                    os.fstat(descriptor)
        finally:
            await asyncio.gather(native, return_exceptions=True)
            rig.close()

    asyncio.run(run())


def align_startup_release_data(
    patch: pytest.MonkeyPatch,
) -> tuple[ReleaseIdentity, dict[str, object]]:
    """Prepare release/Profile DATA before the original native accepted baseline.

    This is no approval, mount or native identity proof. Both original guarded
    codecs consume the same initial bytes; no accepted history is replaced.
    """
    release, selected, _approval, _row = release_data(patch)
    table = replace(
        release.profiles,
        profiles=tuple(
            replace(profile, tree_sha256=startup_fixture.TREE)
            if profile.provider == startup_fixture.P.value
            else profile
            for profile in release.profiles.profiles
        ),
    )
    projection = _projection()
    initial_release = cast("dict[str, object]", projection["release"])
    release = replace(release, profiles=table, sequence=cast("int", initial_release["seq"]))
    selected[0] = release
    profile = table.for_peer(1133)
    original = next(
        row
        for row in cast("list[dict[str, object]]", projection["observations"])
        if row["provider_id"] == startup_fixture.P.value
    )
    assert profile.version == original["cli_version"]
    actual = _object(StatusCurrentRelease(release.path).current(profile))
    return release, actual


class StartupNativePipes:
    """Actual single-owner descriptors on the SAME declared fixture Clock."""

    def __init__(self, clock: Clock) -> None:
        descriptors = (*os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC))
        self.input, self.stdout, self.stderr = descriptors[0], descriptors[3], descriptors[5]
        self._fixture_fds = {self.input, self.stdout, self.stderr}
        self.left, self.right = socket.socketpair()
        self.left.setblocking(False)  # noqa: FBT003 -- Real tester stream.
        self.right.setblocking(False)  # noqa: FBT003 -- Real tester stream.
        self.helper = transport.HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        self._handoff: tuple[int, ...] = (descriptors[1], descriptors[2], descriptors[4])
        self.native: transport.HelperSession | None = None
        self._input_retired = False

    def grant_session(self, duration: int) -> transport.HelperSession:
        assert self.native is None
        assert not self._input_retired
        assert len(self._handoff) == 3
        self.native = transport.HelperSession(self.helper, self.left, self._handoff, duration)
        self._handoff = ()
        return self.native

    @property
    def session(self) -> transport.HelperSession:
        assert self.native is not None
        return self.native

    def read_input(self) -> bytes:
        chunks = []
        try:
            while data := os.read(self.input, 65536):
                chunks.append(data)
            # Fixture-only EOF cannot impersonate an admitted Root child.
            assert self.native is not None
            return b"".join(chunks)
        finally:
            os.close(self.input)
            self._fixture_fds.remove(self.input)

    async def finish_peer(self, peer: asyncio.Task[None], *, primary: BaseException | None) -> None:
        """Retire the fixture writer and join its reader; prove no native cleanup."""
        try:
            if self.native is None and not self._input_retired:
                assert len(self._handoff) == 3
                descriptor = self._handoff[0]
                self._handoff = self._handoff[1:]
                self._input_retired = True
                os.close(descriptor)
        except BaseException:
            if primary is None:
                raise
            primary.add_note("native fixture peer cleanup failed")
            raise primary from None
        finally:
            pending = primary if primary is not None else sys.exception()
            try:
                await asyncio.gather(peer, return_exceptions=True)
            except BaseException:
                if pending is None:
                    raise
                pending.add_note("native fixture peer join failed")
                raise pending from None

    def close_writers(self) -> None:
        for descriptor in (self.stdout, self.stderr):
            os.close(descriptor)
            self._fixture_fds.remove(descriptor)

    def close(self) -> None:
        transport._close(tuple(self._fixture_fds))
        self._fixture_fds.clear()
        transport._close(self._handoff)
        self._handoff = ()
        if self.native is not None and self.native._owned:
            transport._close(self.native.take_descriptors())
        self.left.close()
        self.right.close()
        self.helper.close_identity()


class StartupNativeStatus:
    """Actual SafeBox owners; only native ancestry/approval/Root grant are DATA."""

    def __init__(
        self,
        value: StartupData,
        release: ReleaseIdentity,
        selected: AccountStatusRequestV2,
        patch: pytest.MonkeyPatch,
    ) -> None:
        self.value, self.check = value, selected
        self.pipes = StartupNativePipes(value.clock)
        self.table = release.profiles
        self.profile = self.table.for_peer(1133)
        self.slots = SlotPool(self.table)
        self.accounts = context_owner.AccountBindings(
            value.clock, self.table, identity=self.pipes.helper
        )
        self.channel = StatusCoreRpc(value.clock, timeout_ms=1000)
        self.identity = StatusIdentityRpc(release.path, self.accounts, self.channel)
        self.service = HelperStatusExecution(
            self.table,
            self.slots,
            self.pipes.helper,
            value.clock,
            accounts=self.accounts,
            identity=self.identity,
        )
        self.granted = asyncio.Event()
        self.requests: list[dict[str, object]] = []
        self.replies: list[str] = []
        patch.setattr(self.accounts, "for_current_status", self.permit_data)
        patch.setattr(self.accounts, "revalidate_current_status", self.cached_data)
        patch.setattr(self.pipes.helper, "_start", self.grant_data)

    async def permit_data(
        self, profile: LaunchProfile, selected: AccountStatusRequestV2
    ) -> StatusBindingV2:
        assert profile == self.profile
        assert selected == self.check
        # Genuine published public fixture bytes; native custody leaf is DATA.
        raw = self.value.path.read_bytes()
        row = _object(raw[:-1])
        stamp = self.value.clock.monotonic_ns()
        return context_owner._decode_current_status(
            raw,
            profile,
            selected,
            ContextIdentity(cast("str", row["boot_id"]), cast("str", row["time_namespace"]), stamp),
            stamp,
        )

    async def cached_data(
        self, binding: StatusBindingV2, profile: LaunchProfile
    ) -> StatusBindingV2:
        current = await self.permit_data(profile, binding.request)
        assert current == binding
        return current

    async def grant_data(
        self,
        data: bytes,
        kind: transport.HandoffKind,
        duration: int,
        revalidate: Callable[[], Awaitable[None]] | None = None,
    ) -> transport.HelperSession:
        assert kind is transport.HandoffKind.CALL
        assert 0 < duration <= transport._MAX_TIMEOUT_MS
        assert revalidate is not None
        await revalidate()  # Only authenticated Root grant is DATA; original helper fences run.
        packet = json.loads(data)
        assert packet == {
            "helper_version": 2,
            "helper_mode": "CALL",
            "kind": "STATUS",
            "provider": self.profile.provider,
            "account_id": self.check.account_id,
            "context_ref": "status/codex_cli.json",
            "context_sha256": self.check.context_sha256,
            "timeout_ms": duration,
            "system": "",
            "prompt": "",
            "schema_id": "",
            "schema": "",
        }
        session = self.pipes.grant_session(duration)
        self.requests.append(packet)
        self.granted.set()
        return session

    async def serve(self, listener: socket.socket, query: Callable[[bytes], bytes]) -> None:
        loop = asyncio.get_running_loop()
        while True:
            peer, _ = await loop.sock_accept(listener)
            with peer:
                deadline = self.value.clock.monotonic_ns() + 1_000_000_000
                size = int.from_bytes(
                    await transport._read_exact(peer, 4, deadline, self.value.clock), "big"
                )
                body = await transport._read_exact(peer, size, deadline, self.value.clock)
                assert await loop.sock_recv(peer, 1) == b""
                reply = query(
                    body
                )  # Actual original Core query/owned classifier, never a forged denial.
                self.replies.append(cast("str", _object(reply[4:])["format"]))
                if self.replies[-1] == "brain.status-current.denied.v2" and self.requests:
                    assert self.pipes.session._complete
                    assert self.pipes.session.connection.fileno() == -1
                await loop.sock_sendall(peer, reply)

    def observe_rpc_failure(self, rpc: asyncio.Task[None], primary: BaseException) -> None:
        """Attach only bounded fixture state to the exact original failure."""
        try:
            done, cancelled = rpc.done(), rpc.cancelled()
            error = rpc.exception() if done and not cancelled else None
            frames = [
                {
                    "file": frame.f_code.co_filename,
                    "function": frame.f_code.co_name,
                    "line": frame.f_lineno,
                }
                for frame in rpc.get_stack(limit=8)
            ]
            formats = {"brain.status-current.reply.v2", "brain.status-current.denied.v2"}
            observation = {
                "rpc_done": done,
                "rpc_cancelled": cancelled,
                "rpc_frames_kind": "traceback" if error is not None else "stack",
                "rpc_frames": frames,
                "rpc_exception_type": (
                    f"{type(error).__module__}.{type(error).__qualname__}"
                    if error is not None
                    else None
                ),
                "requests_count": len(self.requests),
                "root_granted": self.granted.is_set(),
                "native_present": self.pipes.native is not None,
                "reply_formats": [
                    value if value in formats else "unrecognized-format"
                    for value in self.replies[-8:]
                ],
            }
            primary.add_note(
                "native fixture RPC observation: " + json.dumps(observation, sort_keys=True)
            )
        except BaseException as secondary:
            primary.add_note("native fixture RPC observation failed")
            if secondary is primary:
                raise
            raise primary from None

    def close(self) -> None:
        self.pipes.close()


@contextmanager
def startup_native_listener(path: Path, patch: pytest.MonkeyPatch) -> Iterator[socket.socket]:
    custody_data(path, patch)  # Expected roles/RO ancestry DATA; native path/peer/FD remain real.
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(f"/proc/self/fd/{descriptor}/status-current.sock")
            (path / "status-current.sock").chmod(0o660)
            listener.listen(5)
            listener.setblocking(False)  # noqa: FBT003 -- Actual nonblocking owned listener.
            yield listener
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("cause", ["revoke", "forward-then-raise"])
def test_actual_core_denial_after_native_cleanup_retires_only_original_current_debt(  # noqa: PLR0915 -- One causal owner/pipe/RPC lifetime records original accounting before all readiness oracles.
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, cause: str
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Preserve actual ordering and cleanup of the same admitted work.
        release, initial_release = align_startup_release_data(monkeypatch)
        async with startup_data(
            tmp_path, owned_status_files, monkeypatch, initial_release_data=initial_release
        ) as value:
            started, eof = asyncio.Event(), asyncio.Event()
            primary = (
                install_forward_then_raise(value, monkeypatch, started)
                if cause == "forward-then-raise"
                else None
            )
            check = await value.check()
            rig = StartupNativeStatus(
                value,
                release,
                AccountStatusRequestV2(check.account_id, check.operation_id, check.context_sha256),
                monkeypatch,
            )
            cancel, seen = asyncio.Event(), _seen_terminal(monkeypatch)
            with startup_native_listener(tmp_path, monkeypatch) as listener:
                rpc = asyncio.create_task(
                    rig.serve(listener, lambda raw: current_denial_query(value, raw))
                )

                async def peer() -> None:
                    assert await asyncio.to_thread(rig.pipes.read_input) == b""
                    # Observe the original admitted helper's actual stdin EOF.
                    started.set()
                    if primary is not None:
                        await observe_forward_failure(value, primary)
                    else:
                        value.runtime.revoke_current_statuses(
                            value.session.provider_id, value.account
                        )
                    os.write(rig.pipes.stderr, b"Logged in using ChatGPT\n")
                    rig.pipes.close_writers()
                    await asyncio.get_running_loop().sock_sendall(
                        rig.pipes.right, frame(terminal())
                    )
                    await eof.wait()
                    rig.pipes.right.shutdown(socket.SHUT_WR)

                native = asyncio.create_task(peer())
                work = asyncio.create_task(rig.service.execute(rig.profile, rig.check, cancel))
                result = None
                try:
                    async with asyncio.timeout(2):
                        await seen.wait()
                    row = value.runtime._current_status_exchanges[check.operation_id]
                    assert row.phase.value == ("UNKNOWN" if primary is not None else "CANCELLING")
                    assert check.operation_id in value.runtime._current_status_pending
                    assert value.path.is_file()
                    assert rig.slots.snapshot().total == 1
                    assert not bool(rig.pipes.session._complete)
                    assert not work.done()
                    assert not cancel.is_set()
                    assert len(rig.requests) == 1
                    assert len(rig.replies) == 2
                    eof.set()
                    async with asyncio.timeout(2):
                        result = await work
                    assert type(result.metadata) is StatusOutputV2
                    assert result.metadata.terminal.reason == "EXITED"
                    assert result.metadata.terminal.wait_status == 0
                    assert result.metadata.output_stop == "CANCELLED"
                    assert result.metadata.request == rig.check
                    assert cancel.is_set()
                    assert bool(rig.pipes.session._complete)
                    assert rig.pipes.session.connection.fileno() == -1
                    assert rig.slots.snapshot().total == 0
                    assert not rig.service._debts
                    assert result.descriptor is not None
                    stdout, stderr = read_sealed(
                        result.descriptor,
                        result.metadata.stdout_bytes,
                        result.metadata.stderr_bytes,
                    )
                    assert stdout == b""
                    assert stderr == b"Logged in using ChatGPT\n"
                    encoded = encode_status_reply_v2(result.metadata)
                    report = retire_current_from_native(value, check, encoded, stdout, stderr)
                    assert report.signed_in is None
                    assert report.reason is not None
                    assert report.reason is BrainReason.CLI_ERROR
                    assert not value.runtime._current_status_pending
                    assert not value.runtime._current_status_exchanges
                    assert not value.path.exists()
                    assert not value.runtime._status_completed
                    assert not value.runtime._canaries
                    assert not value.runtime._signins
                    assert not any(
                        type(entry.record).__name__ in {"AiCallRecord", "AiDispatchRecord"}
                        for entry in value.journal.replay()
                    )
                    assert rig.replies == [
                        "brain.status-current.reply.v2",
                        "brain.status-current.reply.v2",
                        "brain.status-current.denied.v2",
                    ]
                    assert len(rig.requests) == 1
                finally:
                    eof.set()
                    try:
                        await rig.pipes.finish_peer(native, primary=sys.exception())
                    finally:
                        await asyncio.gather(work, return_exceptions=True)
                        rpc.cancel()
                        await asyncio.gather(rpc, return_exceptions=True)
                        if result is not None:
                            result.close()
                        rig.close()

    asyncio.run(run())


def test_actual_core_preflight_denial_cancels_eligibility_without_root_launch(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        release, initial_release = align_startup_release_data(monkeypatch)
        async with startup_data(
            tmp_path, owned_status_files, monkeypatch, initial_release_data=initial_release
        ) as value:
            check = await value.check()
            value.runtime.revoke_current_statuses(value.session.provider_id, value.account)
            rig = StartupNativeStatus(
                value,
                release,
                AccountStatusRequestV2(check.account_id, check.operation_id, check.context_sha256),
                monkeypatch,
            )
            cancel = asyncio.Event()
            with startup_native_listener(tmp_path, monkeypatch) as listener:
                rpc = asyncio.create_task(
                    rig.serve(listener, lambda raw: current_denial_query(value, raw))
                )
                result = None
                try:
                    result = await rig.service.execute(rig.profile, rig.check, cancel)
                    assert type(result.metadata) is StatusRefusedV2
                    assert result.metadata.code == "CANCELLED"
                    assert result.descriptor is None
                    assert cancel.is_set()
                    assert not rig.requests
                    assert rig.pipes.native is None
                    assert rig.slots.snapshot().total == 0
                    assert not rig.service._debts
                    report = retire_current_from_native(
                        value, check, encode_status_reply_v2(result.metadata), b"", b""
                    )
                    assert report.signed_in is None
                    assert report.version_ok is None
                    assert report.auth_method is None
                    assert report.reason is BrainReason.CLI_ERROR
                    assert not value.runtime._current_status_pending
                    assert not value.runtime._current_status_exchanges
                    assert not value.runtime._status_completed
                    assert not value.runtime._canaries
                    assert rig.replies == ["brain.status-current.denied.v2"]
                finally:
                    rpc.cancel()
                    await asyncio.gather(rpc, return_exceptions=True)
                    if result is not None:
                        result.close()
                    rig.close()

    asyncio.run(run())


@pytest.mark.parametrize("native_failure", ["open-eof", "failed-cleanup"])
def test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, native_failure: str
) -> None:
    async def run() -> None:
        release, initial_release = align_startup_release_data(monkeypatch)
        async with startup_data(
            tmp_path,
            owned_status_files,
            monkeypatch,
            cleanup_debt=True,
            initial_release_data=initial_release,
        ) as value:
            check = await value.check()
            rig = StartupNativeStatus(
                value,
                release,
                AccountStatusRequestV2(check.account_id, check.operation_id, check.context_sha256),
                monkeypatch,
            )
            rig.pipes.helper.cleanup_timeout_ms = 50
            cancel = asyncio.Event()
            with startup_native_listener(tmp_path, monkeypatch) as listener:
                rpc = asyncio.create_task(
                    rig.serve(listener, lambda raw: current_denial_query(value, raw))
                )

                async def peer() -> None:
                    assert await asyncio.to_thread(rig.pipes.read_input) == b""
                    value.runtime.revoke_current_statuses(value.session.provider_id, value.account)
                    rig.pipes.close_writers()
                    packet = (
                        terminal()
                        if native_failure == "open-eof"
                        else {
                            "type": "helper.failure",
                            "version": 1,
                            "code": "CLEANUP_FAILED",
                            "cleanup": "FAILED",
                            "wait_status": 0,
                            "peak_rss_bytes": 1,
                        }
                    )
                    await asyncio.get_running_loop().sock_sendall(rig.pipes.right, frame(packet))
                    if native_failure != "open-eof":
                        rig.pipes.right.shutdown(socket.SHUT_WR)

                native = asyncio.create_task(peer())
                try:
                    with pytest.raises(transport.HelperError) as caught:
                        await rig.service.execute(rig.profile, rig.check, cancel)
                    assert rig.granted.is_set()
                    assert type(rig.pipes.native) is transport.HelperSession
                    assert len(rig.requests) == 1
                    assert type(caught.value) is not CurrentStatusDeniedError
                    assert not cancel.is_set()
                    assert rig.slots.snapshot().total == 1
                    assert rig.service._debts[rig.profile.provider].provider == rig.profile.provider
                    assert rig.pipes.helper._held
                    assert check.operation_id in value.runtime._current_status_pending
                    assert check.operation_id in value.runtime._current_status_exchanges
                    assert not value.runtime._status_completed
                    assert not value.runtime._canaries
                    assert rig.replies == [
                        "brain.status-current.reply.v2",
                        "brain.status-current.reply.v2",
                    ]
                except BaseException as primary:
                    rig.observe_rpc_failure(rpc, primary)
                    raise
                finally:
                    try:
                        await rig.pipes.finish_peer(native, primary=sys.exception())
                    finally:
                        rpc.cancel()
                        await asyncio.gather(rpc, return_exceptions=True)
                        rig.close()

    asyncio.run(run())


class PregrantPipeFailure:
    """One real-pipe control's resources; it supplies no Root session or cleanup."""

    def __init__(self, pipes: StartupNativePipes) -> None:
        self.pipes = pipes
        self.writer = pipes._handoff[0]
        self.writer_identity = os.fstat(self.writer)
        self.original_close = os.close
        self.loop = asyncio.get_running_loop()
        self.started = asyncio.Event()
        self.advanced = False
        self.close_failed = False
        self.primary = RuntimeError("original pregrant fixture failure")
        self.cleanup = RuntimeError("owned fixture close failure")
        self.reader = asyncio.create_task(asyncio.to_thread(self.read_actual_input))
        self.native = asyncio.create_task(self.peer())

    def close_then_fail(self, descriptor: int) -> None:
        self.original_close(descriptor)
        if descriptor == self.writer and not self.close_failed:
            self.close_failed = True
            raise self.cleanup

    def read_actual_input(self) -> bytes:
        self.loop.call_soon_threadsafe(self.started.set)
        return self.pipes.read_input()

    async def peer(self) -> None:
        await asyncio.shield(self.reader)
        self.advanced = True

    def retire_original_writer(self) -> None:
        """Independent bounded safety cleanup, even when the control fails."""
        try:
            current = os.fstat(self.writer)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
        else:
            assert (current.st_dev, current.st_ino, current.st_mode) == (
                self.writer_identity.st_dev,
                self.writer_identity.st_ino,
                self.writer_identity.st_mode,
            )
            self.original_close(self.writer)
            self.pipes._handoff = tuple(fd for fd in self.pipes._handoff if fd != self.writer)
            self.pipes._input_retired = True

    @staticmethod
    def descriptor_count() -> int:
        return len(tuple(Path("/proc/self/fd").iterdir()))

    async def fail_before_grant(self) -> None:
        try:
            raise self.primary
        finally:
            await self.pipes.finish_peer(self.native, primary=sys.exception())

    async def close(self) -> None:
        try:
            self.retire_original_writer()
        finally:
            try:
                await asyncio.gather(self.reader, self.native, return_exceptions=True)
            finally:
                self.pipes.close()


def test_pregrant_fixture_failure_preserves_primary_and_joins_actual_pipe_reader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        before_fds = await asyncio.to_thread(PregrantPipeFailure.descriptor_count)
        pipes = StartupNativePipes(ManualClock(0))
        rig = PregrantPipeFailure(pipes)
        monkeypatch.setattr(os, "close", rig.close_then_fail)
        try:
            async with asyncio.timeout(2):
                await rig.started.wait()
                with pytest.raises(RuntimeError) as caught:
                    await rig.fail_before_grant()
            assert caught.value is rig.primary
            assert rig.primary.__notes__ == ["native fixture peer cleanup failed"]
            assert rig.close_failed
            assert rig.reader.done()
            assert not rig.reader.cancelled()
            assert type(rig.reader.exception()) is AssertionError
            assert rig.native.done()
            assert not rig.native.cancelled()
            assert type(rig.native.exception()) is AssertionError
            assert not rig.advanced
            assert pipes.native is None
            assert pipes._input_retired
            with pytest.raises(AssertionError):
                pipes.grant_session(1000)
        finally:
            await rig.close()
        assert await asyncio.to_thread(PregrantPipeFailure.descriptor_count) == before_fds

    asyncio.run(run())
