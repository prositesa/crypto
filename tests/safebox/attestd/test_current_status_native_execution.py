"""Same STATUS executor/slots on real owned pipes, stream EOF and sealed output.

Account/approved-code ports and the Root grant are declared DATA, matching the
retained V1 fixtures. Actual kernel pipe/socket/terminal decoding and cleanup are
untouched; no native Root/CLI/SIGNEDIN or phase acceptance is claimed.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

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
from trader_safebox.attestd import helper_client as transport
from trader_safebox.attestd.output import read_sealed
from trader_safebox.attestd.server import AttestServer
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.status_execution import HelperStatusExecution, StatusCodeIdentity
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV2,
    StatusBindingV2,
    StatusNotStartedError,
    StatusOutputV2,
    StatusRefused,
    StatusRefusedV2,
    decode_status_reply_v2,
    validate_status_binding_v2,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

    from trader_safebox.attestd.spawn_profile import LaunchProfile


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
