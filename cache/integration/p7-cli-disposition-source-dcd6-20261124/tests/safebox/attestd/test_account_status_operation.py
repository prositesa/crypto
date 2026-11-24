"""Owned STATUS FD/seal/cancel mechanics with declared DATA grant/identity ports.

Actual tester socket/pipe metadata is untouched. DATA grant bypasses real Root
connect deliberately: no native Root/authentication/installed-code/HELLO/CLI proof
is claimed by these tests, and the real production default identity remains absent.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_account_status_protocol import BOOT, request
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
    AccountStatusRequestV1,
    StatusBinding,
    StatusBindingPort,
    StatusNotStartedError,
    StatusOutput,
    StatusRefused,
    decode_status_reply,
    validate_status_binding,
)

if TYPE_CHECKING:
    from pathlib import Path
    from typing import Never

    from trader_safebox import wire
    from trader_safebox.attestd.protocol import BoundCall
    from trader_safebox.attestd.spawn_profile import LaunchProfile


class NoCallsData:
    async def execute(self, _call: BoundCall) -> Never:
        raise AssertionError("STATUS must not call the legacy answer backend")


class NoAttestsData:
    async def submit(self, _frame: wire.AttestFrame) -> Never:
        raise AssertionError("STATUS must not create an attestation")


class AccountsData:
    def __init__(self, pipes: Pipes) -> None:
        self.clock = pipes.clock
        self.events: list[str] = []
        now = self.clock.monotonic_ns()
        self.binding = StatusBinding(
            "codex_cli",
            1133,
            1103,
            request(),
            now,
            now + 1_000_000_000,
            BOOT,
            "kernel-global",
            "c" * 32,
        )

    async def for_status(
        self,
        profile: LaunchProfile,
        account_id: str,
        core_signin_session_id: str,
        operation_id: str,
        context_sha256: str,
    ) -> StatusBinding:
        self.events.append("refresh")
        assert (account_id, core_signin_session_id, operation_id, context_sha256) == (
            self.binding.request.account_id,
            self.binding.request.session_id,
            self.binding.request.operation_id,
            self.binding.request.context_sha256,
        )
        validate_status_binding(self.binding, profile, self.binding.request)
        return self.binding

    async def revalidate_status(
        self, binding: StatusBinding, profile: LaunchProfile
    ) -> StatusBinding:
        self.events.append("cached")
        validate_status_binding(binding, profile, binding.request)
        assert binding == self.binding
        return binding


class IdentityData:
    async def current(
        self, profile: LaunchProfile, selected: AccountStatusRequestV1
    ) -> StatusCodeIdentity:
        assert selected == request()
        assert profile.tree_sha256 is not None
        return StatusCodeIdentity(
            profile.provider, profile.runner_uid, profile.version, profile.tree_sha256
        )

    async def revalidate(
        self, value: StatusCodeIdentity, profile: LaunchProfile, selected: AccountStatusRequestV1
    ) -> None:
        assert selected == request()
        value.check(profile)


class FileAccountsData(AccountsData):
    def __init__(self, pipes: Pipes, path: Path) -> None:
        super().__init__(pipes)
        self.path = path

    async def revalidate_status(
        self, binding: StatusBinding, profile: LaunchProfile
    ) -> StatusBinding:
        if not self.path.is_file():
            raise transport.HelperHeldError("DATA permit retired")
        return await super().revalidate_status(binding, profile)


class FileIdentityData(IdentityData):
    def __init__(self, path: Path) -> None:
        self.path = path

    async def revalidate(
        self, value: StatusCodeIdentity, profile: LaunchProfile, selected: AccountStatusRequestV1
    ) -> None:
        if not self.path.is_file():
            raise transport.HelperHeldError("DATA current code missing")
        await super().revalidate(value, profile, selected)


class Rig:
    def __init__(self) -> None:
        self.pipes = Pipes()
        self.table = profiles()
        self.profile = self.table.for_peer(1133)
        self.slots = SlotPool(self.table)
        self.accounts = AccountsData(self.pipes)
        self.service = HelperStatusExecution(
            self.table,
            self.slots,
            self.pipes.helper,
            self.pipes.clock,
            accounts=self.accounts,
            identity=IdentityData(),
        )
        self.granted = asyncio.Event()

    async def grant(
        self,
        profile: LaunchProfile,
        selected: AccountStatusRequestV1,
        binding: StatusBinding,
        *,
        accounts: StatusBindingPort,
    ) -> transport.HelperSession:
        assert profile == self.profile
        assert accounts is self.accounts
        validate_status_binding(binding, profile, selected)
        self.granted.set()
        return self.pipes.session

    def close(self) -> None:
        self.pipes.close()


def test_missing_current_measurement_holds_before_credential_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        rig = Rig()
        monkeypatch.setattr(rig.pipes.helper, "start_status", rig.grant)
        rig.service.identity = None
        try:
            with pytest.raises(transport.HelperHeldError):
                await rig.service.execute(rig.profile, request(), asyncio.Event())
            assert not rig.granted.is_set()
            assert rig.slots.snapshot().total == 0
        finally:
            rig.close()

    asyncio.run(run())


def test_exact_model_free_helper_shape_refreshes_then_revalidates_cached(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        rig = Rig()
        captured: list[dict[str, object]] = []

        async def start(
            data: bytes, kind: transport.HandoffKind, duration: int, revalidate: object = None
        ) -> transport.HelperSession:
            assert kind is transport.HandoffKind.CALL
            assert 0 < duration <= 1000
            assert callable(revalidate)
            rig.accounts.events.append("postconnect-DATA-ordering")
            await revalidate()
            captured.append(json.loads(data))
            return rig.pipes.session

        monkeypatch.setattr(rig.pipes.helper, "_start", start)
        try:
            result = await rig.pipes.helper.start_status(
                rig.profile, request(), rig.accounts.binding, accounts=rig.accounts
            )
            assert result is rig.pipes.session
            assert rig.accounts.events == ["refresh", "postconnect-DATA-ordering", "cached"]
            assert len(captured) == 1
            assert set(captured[0]) == {
                "helper_mode",
                "provider",
                "kind",
                "system",
                "prompt",
                "schema_id",
                "schema",
                "timeout_ms",
                "helper_version",
                "account_id",
                "context_ref",
                "context_sha256",
            }
            assert captured[0]["kind"] == "STATUS"
            assert "model" not in captured[0]
            assert captured[0]["context_ref"] == "status/codex_cli.json"
        finally:
            rig.close()

    asyncio.run(run())


@pytest.mark.parametrize("cancelled", [False, True])
def test_real_terminal_plus_eof_and_owned_pipes_precede_output_and_slot_release(
    monkeypatch: pytest.MonkeyPatch, cancelled: bool
) -> None:
    async def run() -> None:
        rig = Rig()
        cancel = asyncio.Event()
        release = asyncio.Event()
        monkeypatch.setattr(rig.pipes.helper, "start_status", rig.grant)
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
        work = asyncio.create_task(rig.service.execute(rig.profile, request(), cancel))
        result = None
        try:
            async with asyncio.timeout(1):
                await seen.wait()
            assert rig.slots.snapshot().total == 1
            assert not work.done()
            assert not rig.pipes.session._complete
            release.set()
            result = await work
            assert isinstance(result.metadata, StatusOutput)
            assert result.descriptor is not None
            stdout, stderr = read_sealed(
                result.descriptor, result.metadata.stdout_bytes, result.metadata.stderr_bytes
            )
            assert stdout == b""
            assert stderr == b"Logged in using ChatGPT\n"
            assert result.metadata.output_stop == ("CANCELLED" if cancelled else None)
            assert rig.slots.snapshot().total == 0
            with pytest.raises(OSError, match="Bad file descriptor"):
                os.write(result.descriptor, b"x")
        finally:
            release.set()
            await asyncio.gather(native, work, return_exceptions=True)
            if result is not None:
                result.close()
            rig.close()

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["unknown-start", "failed-cleanup", "open-eof"])
def test_unknown_root_work_keeps_the_exact_shared_provider_lease(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        rig = Rig()
        rig.pipes.helper.frame_timeout_ms = 50
        rig.pipes.helper.cleanup_timeout_ms = 50

        async def grant(
            profile: LaunchProfile,
            selected: AccountStatusRequestV1,
            binding: StatusBinding,
            *,
            accounts: StatusBindingPort,
        ) -> transport.HelperSession:
            if fault == "unknown-start":
                raise transport.HelperHeldError("DATA uncertain credential start")
            return await rig.grant(profile, selected, binding, accounts=accounts)

        monkeypatch.setattr(rig.pipes.helper, "start_status", grant)

        async def peer() -> None:
            if fault == "unknown-start":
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
            with pytest.raises(transport.HelperError):
                await rig.service.execute(rig.profile, request(), asyncio.Event())
            assert rig.slots.snapshot().total == 1
            assert "codex_cli" in rig.service._debts
            other = rig.slots.acquire("claude_cli")
            assert rig.slots.snapshot().total == 2
            rig.slots.release(other)
            assert rig.slots.snapshot().total == 1
            assert rig.pipes.helper._held
        finally:
            await asyncio.gather(native, return_exceptions=True)
            rig.close()

    asyncio.run(run())


def test_known_local_no_start_refusal_releases_only_its_own_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        rig = Rig()

        async def refused(
            profile: LaunchProfile,
            selected: AccountStatusRequestV1,
            binding: StatusBinding,
            *,
            accounts: StatusBindingPort,
        ) -> transport.HelperSession:
            assert profile == rig.profile
            assert selected == request()
            assert binding == rig.accounts.binding
            assert accounts is rig.accounts
            raise StatusNotStartedError("DATA known local preflight path")

        monkeypatch.setattr(rig.pipes.helper, "start_status", refused)
        try:
            result = await rig.service.execute(rig.profile, request(), asyncio.Event())
            assert isinstance(result.metadata, StatusRefused)
            assert result.descriptor is None
            assert result.metadata.code == "ACCOUNT_METADATA_REFUSED"
            assert rig.slots.snapshot().total == 0
            assert not rig.pipes.helper._held
        finally:
            rig.close()

    asyncio.run(run())


def test_mismatched_actual_code_observation_holds_before_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Foreign(IdentityData):
        async def current(
            self, profile: LaunchProfile, selected: AccountStatusRequestV1
        ) -> StatusCodeIdentity:
            return replace(await super().current(profile, selected), tree_sha256="f" * 64)

    async def run() -> None:
        rig = Rig()
        rig.service.identity = Foreign()
        monkeypatch.setattr(rig.pipes.helper, "start_status", rig.grant)
        try:
            with pytest.raises(transport.HelperHeldError):
                await rig.service.execute(rig.profile, request(), asyncio.Event())
            assert not rig.granted.is_set()
            assert rig.slots.snapshot().total == 0
        finally:
            rig.close()

    asyncio.run(run())


def retirement_rig(tmp_path: Path) -> tuple[Rig, Path, Path]:
    rig = Rig()
    permit = tmp_path / "public-status-permit-DATA"
    permit.write_bytes(b"current-public-context-DATA")
    codefile = tmp_path / "current-code-DATA"
    codefile.write_bytes(b"observed-code-DATA")

    rig.accounts = FileAccountsData(rig.pipes, permit)
    rig.service.accounts = rig.accounts
    rig.service.identity = FileIdentityData(codefile)
    return rig, permit, codefile


@pytest.mark.parametrize(
    "mode", ["cancelled", "racy-exited", "identity-loss", "failed-cleanup", "unknown-eof"]
)
def test_retired_permit_only_allows_real_cleaned_deny_output(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    mode: str,
) -> None:
    async def run() -> None:
        rig, permit, codefile = retirement_rig(tmp_path)
        rig.pipes.helper.frame_timeout_ms = 50
        rig.pipes.helper.cleanup_timeout_ms = 50
        monkeypatch.setattr(rig.pipes.helper, "start_status", rig.grant)
        cancel = asyncio.Event()

        async def peer() -> None:
            assert await asyncio.to_thread(rig.pipes.read_input) == b""
            if mode != "identity-loss":
                cancel.set()
                assert await asyncio.get_running_loop().sock_recv(rig.pipes.right, 1) == b"C"
                permit.unlink()  # Actual deletion; no fake native UID/stat/mount fact.
            else:
                codefile.unlink()
            os.close(rig.pipes.all[3])
            os.close(rig.pipes.all[5])
            packet = terminal(
                status=15 if mode == "cancelled" else 0,
                reason="CANCELLED" if mode == "cancelled" else "EXITED",
            )
            if mode == "failed-cleanup":
                packet = {
                    "type": "helper.failure",
                    "version": 1,
                    "code": "CLEANUP_FAILED",
                    "cleanup": "FAILED",
                    "wait_status": 0,
                    "peak_rss_bytes": 1,
                }
            await asyncio.get_running_loop().sock_sendall(rig.pipes.right, frame(packet))
            if mode != "unknown-eof":
                rig.pipes.right.shutdown(socket.SHUT_WR)

        native = asyncio.create_task(peer())
        result = None
        try:
            if mode in {"cancelled", "racy-exited"}:
                result = await rig.service.execute(rig.profile, request(), cancel)
                assert isinstance(result.metadata, StatusOutput)
                assert result.metadata.output_stop == "CANCELLED"
                assert result.metadata.terminal.reason == (
                    "CANCELLED" if mode == "cancelled" else "EXITED"
                )
                assert result.metadata.terminal.wait_status == (15 if mode == "cancelled" else 0)
                assert result.metadata.request == request()
                assert rig.slots.snapshot().total == 0
            else:
                with pytest.raises(transport.HelperError):
                    await rig.service.execute(rig.profile, request(), cancel)
                assert rig.slots.snapshot().total == (0 if mode == "identity-loss" else 1)
        finally:
            await asyncio.gather(native, return_exceptions=True)
            if result is not None:
                result.close()
            rig.close()

    asyncio.run(run())


def test_status_busy_refusal_never_returns_another_operations_shared_lease(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        rig = Rig()
        monkeypatch.setattr(rig.pipes.helper, "start_status", rig.grant)
        existing = rig.slots.acquire(rig.profile.provider)
        try:
            result = await rig.service.execute(rig.profile, request(), asyncio.Event())
            assert isinstance(result.metadata, StatusRefused)
            assert result.metadata.code == "SLOT_BUSY"
            assert not rig.granted.is_set()
            assert rig.slots.snapshot().total == 1
            assert result.descriptor is None
        finally:
            rig.slots.release(existing)
            rig.close()

    asyncio.run(run())


@pytest.mark.parametrize("control", ["none", "cancel", "duplicate", "invalid", "disconnect"])
def test_actual_status_handler_sends_one_output_or_cleans_without_reply(
    monkeypatch: pytest.MonkeyPatch,
    control: str,
) -> None:
    async def run() -> None:
        rig = Rig()
        monkeypatch.setattr(rig.pipes.helper, "start_status", rig.grant)
        server = AttestServer(
            rig.table,
            rig.slots,
            execution=NoCallsData(),
            attestation=NoAttestsData(),
            frame_timeout_ms=1000,
            status=rig.service,
        )
        # Internal post-auth handler DATA boundary. No peer UID/syscall is faked;
        # the native handle_connection/Root authentication proofs remain separate.
        reader = asyncio.StreamReader()
        sent: list[StatusOutput | StatusRefused] = []
        passed: list[int] = []

        async def send(
            _writer: asyncio.StreamWriter, reply: tuple[bytes, int | None], _timeout_ms: int
        ) -> None:
            decoded = decode_status_reply(reply[0])
            sent.append(decoded)
            assert isinstance(decoded, StatusOutput)
            assert reply[1] is not None
            passed.append(reply[1])
            stdout, stderr = read_sealed(reply[1], decoded.stdout_bytes, decoded.stderr_bytes)
            assert stdout == b""
            assert stderr == b""

        monkeypatch.setattr(server, "_send", send)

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
            await server._status_connection(reader, object(), rig.profile, request())  # type: ignore[arg-type]  # Explicit DATA send boundary, not socket authentication.
            assert len(sent) == (1 if control in {"none", "cancel"} else 0)
            if sent:
                assert isinstance(sent[0], StatusOutput)
                assert sent[0].output_stop == (None if control == "none" else "CANCELLED")
            assert rig.slots.snapshot().total == 0
            for descriptor in passed:
                with pytest.raises(OSError, match="Bad file descriptor"):
                    os.fstat(descriptor)
        finally:
            await asyncio.gather(native, return_exceptions=True)
            rig.close()

    asyncio.run(run())
