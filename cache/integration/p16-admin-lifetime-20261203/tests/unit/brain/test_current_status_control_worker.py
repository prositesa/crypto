"""Original Runner session/pump with labelled synthetic Core/STATUS transport DATA.

No typed result proves native peer, Root terminal, sealed output or official CLI
execution. Actual production client keeps those guards; these test arbitration.
"""

from __future__ import annotations

import array
import asyncio
import errno
import hashlib
import json
import os
import socket
import sys
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import test_control_worker as data
from tests.unit.brain.cli_fixtures import load
from tests.unit.brain.fakecli import fixture_path
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing bounded Unix-path fixture; no production endpoint ownership.
from tests.unit.brain.test_invocation_session import hello, session
from tests.unit.brain.test_runner import PINNED
from tests.unit.brain.test_wire import ACCOUNT, SESSION, TREE
from trader_domain.brain_specs import StatusParser
from trader_domain.brain_wire import (
    AccountStatusCheckV1,
    AccountStatusCheckV2,
    AccountStatusReportV1,
    AccountStatusReportV2,
    BrainReason,
    LinkFrame,
    LinkVerb,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_harness.supervisor import account_control as client
from trader_harness.supervisor import attest_client
from trader_harness.supervisor import control_worker as worker_module
from trader_safebox.attestd.helper_client import TerminalReceipt
from trader_safebox.attestd.output import seal_output
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV2,
    StatusOutputV2,
    decode_status_request_v2,
    encode_status_reply_v2,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable
    from pathlib import Path

    from trader_harness.supervisor.invocation import InvocationSession


class StatusData:
    def __init__(self) -> None:
        self.entered, self.release, self.finished = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )
        self.checks: list[AccountStatusCheckV2] = []
        self.failure: BaseException | None = None
        self.changes: dict[str, object] = {}

    async def check(self, _check: AccountStatusCheckV1) -> AccountStatusReportV1:
        raise AssertionError("current STATUS must never enter the SID family")

    async def check_current(self, check: AccountStatusCheckV2) -> AccountStatusReportV2:
        self.checks.append(check)
        self.entered.set()
        try:
            await self.release.wait()
            if self.failure is not None:
                raise self.failure
            fields: dict[str, object] = {
                "operation_version": 2,
                "operation_id": check.operation_id,
                "context_sha256": check.context_sha256,
                "provider_id": hello().provider_id,
                "account_id": check.account_id,
                "installed": True,
                "cli_version": hello().cli_version,
                "tree_sha256": hello().tree_sha256,
                "version_ok": True,
                "signed_in": True,
                "auth_method": "oauth",
                "reason": None,
                "observed_utc_ns": 1_700_000_000_000_000_000,
            }
            return AccountStatusReportV2.model_validate({**fields, **self.changes}, strict=True)
        finally:
            self.finished.set()


def check(index: int = 0) -> AccountStatusCheckV2:
    return AccountStatusCheckV2(
        operation_version=2,
        account_id=ACCOUNT,
        operation_id=f"{index:064x}",
        context_sha256="b" * 64,
    )


def frame(value: AccountStatusCheckV2 | None = None) -> LinkFrame:
    return LinkFrame(LinkVerb.ACCOUNT_CHECK, check() if value is None else value)


def rig(
    patch: pytest.MonkeyPatch,
) -> tuple[worker_module.ControlWorker, data.SyntheticCore, StatusData]:
    native, core, status = session(), data.SyntheticCore(), StatusData()
    patch.setattr(native, "next_control", core.next_control)
    patch.setattr(native, "send_control", core.send_control)
    patch.setattr(native, "aclose", core.aclose)
    worker = worker_module.ControlWorker(
        native,
        replace(PINNED, tree_sha256=TREE),
        frame_timeout_ms=1000,
        cancel_timeout_ms=1000,
        transport=data.SyntheticTransport(),
        status_transport=status,
    )
    return worker, core, status


def run_unit(operation: Awaitable[None]) -> None:
    async def bounded() -> None:
        async with asyncio.timeout(4):
            await operation

    asyncio.run(bounded())


def test_original_pump_delivers_current_family_once_without_a_signin_pair(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        worker, core, status = rig(monkeypatch)
        task = asyncio.create_task(worker.run())
        core.incoming.put_nowait(frame())
        await status.entered.wait()
        assert worker._pair is None
        assert not core.sent
        assert len(status.checks) == 1
        assert status.checks[0] == check()
        status.release.set()
        result = await core.next()
        assert result.verb is LinkVerb.STATUS_REPORT
        assert type(result.body) is AccountStatusReportV2
        assert result.body.operation_id == check().operation_id
        assert "session_id" not in AccountStatusReportV2.model_fields
        worker.request_stop()
        await task
        assert worker._current_status is None
        assert not worker._status_debt
        assert core.closed.is_set()
        assert len(core.sent) == 1

    run_unit(run())


def test_seen_operation_is_reserved_before_transport_await_and_duplicate_never_restarts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        worker, core, status = rig(monkeypatch)
        await worker._dispatch(frame())
        original = worker._current_status
        assert original is not None
        assert check().operation_id in worker._current_seen
        await worker._dispatch(frame())
        assert worker._current_status is original
        await status.entered.wait()
        status.release.set()
        await original.task
        await worker._advance_current_status()
        await worker._dispatch(frame())
        assert len(status.checks) == 1
        assert len(core.sent) == 1
        assert worker.last_refusal == "current_status_busy_or_unconfirmed"
        await worker.aclose()

    run_unit(run())


@pytest.mark.parametrize("changed", ["operation", "context", "account", "version", "tree"])
def test_wrong_result_keeps_shared_debt_and_never_sends_a_core_success(
    monkeypatch: pytest.MonkeyPatch,
    changed: str,
) -> None:
    async def run() -> None:
        worker, core, status = rig(monkeypatch)
        updates: dict[str, dict[str, object]] = {
            "operation": {"operation_id": "e" * 64},
            "context": {"context_sha256": "e" * 64},
            "account": {"account_id": "acc_" + "0" * 26},
            "version": {"cli_version": "999.0.0"},
            "tree": {"tree_sha256": "e" * 64},
        }
        status.changes = updates[changed]
        await worker._dispatch(frame())
        row = worker._current_status
        assert row is not None
        status.release.set()
        await row.task
        with pytest.raises(worker_module.ControlWorkerError, match="correlation_refused"):
            await worker._advance_current_status()
        assert worker._status_debt
        assert worker._current_status is row
        assert not core.sent
        await worker._dispatch(frame(check(1)))
        assert len(status.checks) == 1
        with pytest.raises(worker_module.ControlWorkerError, match="cleanup_unconfirmed"):
            await worker.aclose()
        assert worker._current_status is row
        assert not worker._closed
        assert core.closed.is_set()

    run_unit(run())


def test_eof_or_cancelled_transport_is_not_a_cleanup_ack(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        worker, core, status = rig(monkeypatch)
        await worker._dispatch(frame())
        await status.entered.wait()
        row = worker._current_status
        assert row is not None
        with pytest.raises(worker_module.ControlWorkerError, match="cleanup_unconfirmed"):
            await worker.aclose()
        assert row.task.cancelled()
        assert worker._current_status is row
        assert worker._status_debt
        assert not worker._closed
        assert not core.sent
        assert core.closed.is_set()
        assert status.finished.is_set()

    run_unit(run())


def test_current_transport_error_holds_shared_debt_and_original_run_primary_escapes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        worker, core, status = rig(monkeypatch)
        primary = LookupError("synthetic unexpected STATUS failure")
        status.failure = primary
        task = asyncio.create_task(worker.run())
        core.incoming.put_nowait(frame())
        await status.entered.wait()
        status.release.set()
        with pytest.raises(LookupError) as raised:
            await task
        assert raised.value is primary
        assert not core.sent
        assert worker._status_debt
        assert worker._current_status is not None
        assert not worker._closed
        assert any(
            note == "CURRENT_STATUS_RUN_CLOSE_SECONDARY:ControlWorkerError"
            for note in getattr(primary, "__notes__", ())
        )

    run_unit(run())


@pytest.mark.parametrize("reason", [None, BrainReason.NOT_SIGNED_IN])
def test_negative_native_result_is_forwarded_as_data_without_ready_or_new_sid(
    monkeypatch: pytest.MonkeyPatch,
    reason: BrainReason | None,
) -> None:
    async def run() -> None:
        worker, core, status = rig(monkeypatch)
        status.changes = {"signed_in": False, "auth_method": None, "reason": reason}
        await worker._dispatch(frame())
        row = worker._current_status
        assert row is not None
        status.release.set()
        await row.task
        await worker._advance_current_status()
        result = await core.next()
        assert type(result.body) is AccountStatusReportV2
        assert result.body.signed_in is False
        assert worker._pair is None
        assert not worker._status_debt
        await worker.aclose()

    run_unit(run())


def test_independent_runner_current_codec_is_string_two_and_never_contains_a_sid() -> None:
    encoded = client.encode_current_status(check())
    assert encoded == canonical_bytes(
        {
            "type": "account.status",
            "version": "2",
            "account_id": ACCOUNT,
            "operation_id": "0" * 64,
            "context_sha256": "b" * 64,
        }
    )
    assert b"session_id" not in encoded
    reply = canonical_bytes(
        {
            "type": "account.status.refused",
            "version": "2",
            "provider_id": hello().provider_id.value,
            "runner_uid": 1131,
            "account_id": ACCOUNT,
            "operation_id": "0" * 64,
            "context_sha256": "b" * 64,
            "code": "PROFILE_HELD",
        }
    )
    assert client.decode_current_status(reply, check(), hello())["code"] == "PROFILE_HELD"


@pytest.mark.parametrize(
    "changed",
    ["version", "native_bool_uid", "unknown", "sid", "operation", "duplicate", "overflow"],
)
def test_independent_current_response_codec_rejects_mixed_and_uncorrelated_bytes(
    changed: str,
) -> None:
    value: dict[str, object] = {
        "type": "account.status.refused",
        "version": "2",
        "provider_id": hello().provider_id.value,
        "runner_uid": 1131,
        "account_id": ACCOUNT,
        "operation_id": "0" * 64,
        "context_sha256": "b" * 64,
        "code": "PROFILE_HELD",
    }
    if changed == "version":
        value["version"] = "1"
    elif changed == "native_bool_uid":
        value["runner_uid"] = True
    elif changed == "unknown":
        value["future"] = None
    elif changed == "sid":
        value["session_id"] = SESSION
    elif changed == "operation":
        value["operation_id"] = "f" * 64
    raw = canonical_bytes(value)
    if changed == "duplicate":
        raw = raw.replace(b'"version":', b'"version":"2","version":')
    elif changed == "overflow":
        raw = b"x" * 8193
    with pytest.raises(client.AccountControlError):
        client.decode_current_status(raw, check(), hello())


@pytest.mark.parametrize("main_failure", ["unexpected", "normalized"])
@pytest.mark.parametrize("cleanup_failure", [False, True])
def test_actual_v2_exchange_keeps_primary_and_joins_original_cleanup_before_secondary(
    monkeypatch: pytest.MonkeyPatch,
    main_failure: str,
    cleanup_failure: bool,
) -> None:
    async def run() -> None:
        native = client.AccountStatusClient(
            hello(),
            replace(PINNED, tree_sha256=TREE),
            ManualClock(1_700_000_000_000_000_000),
            frame_timeout_ms=1000,
            cancel_timeout_ms=1000,
        )
        primary: BaseException = (
            LookupError("unexpected exchange DATA")
            if main_failure == "unexpected"
            else OSError("normalized exchange DATA")
        )
        secondary = RuntimeError("cleanup DATA secondary")
        seen: list[str] = []
        original_cleanup = attest_client._close_exchange

        async def connection(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
            assert path == "/run/brain/attestd.sock"
            seen.append("connect")
            raise primary

        async def cleanup(
            writer: asyncio.StreamWriter | None, descriptors: list[int], seconds: float
        ) -> None:
            assert writer is None
            assert descriptors == []
            await original_cleanup(writer, descriptors, seconds)
            seen.append("original-cleanup")
            if cleanup_failure:
                raise secondary

        with monkeypatch.context() as changed:
            # Explicit initial native-leaf DATA profile solely to reach the real
            # exchange/cleanup code. This proves no UID/peer/CLI/Root acceptance.
            changed.setattr(os, "geteuid", lambda: 1131)
            changed.setattr(asyncio, "open_unix_connection", connection)
            changed.setattr(attest_client, "_close_exchange", cleanup)
            with pytest.raises((LookupError, client.AccountControlError)) as raised:
                await native.check_current(check())
        assert seen == ["connect", "original-cleanup"]
        if main_failure == "unexpected":
            assert raised.value is primary
        else:
            assert type(raised.value) is client.AccountControlError
        assert raised.value.__cause__ is (secondary if cleanup_failure else None)

    run_unit(run())


@pytest.mark.parametrize("clock_fault", [False, True])
def test_known_unsupported_v2_status_is_no_start_before_transport_and_never_masks_clock_fault(
    monkeypatch: pytest.MonkeyPatch,
    clock_fault: bool,
) -> None:
    async def run() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        unsupported = replace(
            PINNED, tree_sha256=TREE, status_argv=None, status_parser=StatusParser.NONE
        )
        native = client.AccountStatusClient(
            hello(), unsupported, clock, frame_timeout_ms=1000, cancel_timeout_ms=1000
        )
        primary = LookupError("synthetic original report Clock failure")
        connections: list[str] = []

        async def connection(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
            connections.append(path)
            raise AssertionError("unsupported capability cannot connect")

        def failed() -> int:
            raise primary

        with monkeypatch.context() as changed:
            changed.setattr(
                os, "geteuid", lambda: 1131
            )  # Labelled role DATA, no native UID acceptance.
            changed.setattr(asyncio, "open_unix_connection", connection)
            if clock_fault:
                changed.setattr(clock, "now_utc_ns", failed)
                with pytest.raises(LookupError) as raised:
                    await native.check_current(check())
                assert raised.value is primary
            else:
                report = await native.check_current(check())
                assert type(report) is AccountStatusReportV2
                assert report.operation_id == check().operation_id
                assert report.context_sha256 == check().context_sha256
                assert report.signed_in is None
                assert report.auth_method is None
                assert report.reason is BrainReason.CLI_ERROR
            assert connections == []

    run_unit(run())


async def _native_status_fixture_output() -> tuple[bytes, bytes, TerminalReceipt]:
    """Real synthetic child/pipe EOF/exit; captured corpus is not real sign-in."""
    output = load(fixture_path(hello().provider_id, "K01")).stdout.encode("utf-8")
    script = (
        "import os,sys,resource,json;"
        "os.write(1,bytes.fromhex(sys.argv[1]));"
        "os.write(2,json.dumps({'rss':"
        "resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024}).encode())"
    )
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-c",
        script,
        output.hex(),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        async with asyncio.timeout(2):
            stdout, stderr = await process.communicate()
        assert process.returncode == 0
        assert process.stdout is not None
        assert process.stderr is not None
        assert process.stdout.at_eof()
        assert process.stderr.at_eof()
        peak = json.loads(stderr)["rss"]
        assert type(peak) is int
        return stdout, stderr, TerminalReceipt("EXITED", 0, peak, 0, None)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


async def _status_socket_exact(peer: socket.socket, count: int) -> bytes:
    result = bytearray()
    while len(result) < count:
        part = await asyncio.get_running_loop().sock_recv(peer, count - len(result))
        assert part
        result.extend(part)
    return bytes(result)


async def _native_current_status_peer(
    listener: socket.socket,
    observed: list[AccountStatusRequestV2],
) -> None:
    loop = asyncio.get_running_loop()
    peer, _address = await loop.sock_accept(listener)
    try:
        async with asyncio.timeout(3):
            size = int.from_bytes(await _status_socket_exact(peer, 4), "big")
            assert 0 < size <= 8192
            raw = await _status_socket_exact(peer, size)
            request = decode_status_request_v2(raw)
            assert b"session_id" not in raw
            observed.append(request)
            stdout, stderr, terminal = await _native_status_fixture_output()
            body = encode_status_reply_v2(
                StatusOutputV2(
                    hello().provider_id.value,
                    1131,
                    request,
                    hello().cli_version,
                    TREE,
                    terminal,
                    None,
                    len(stdout),
                    len(stderr),
                    hashlib.sha256(stdout).hexdigest(),
                    hashlib.sha256(stderr).hexdigest(),
                )
            )
            descriptor = seal_output(stdout, stderr)
            try:
                encoded = len(body).to_bytes(4, "big") + body
                sent = peer.sendmsg(
                    [encoded],
                    [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [descriptor]))],
                )
                await loop.sock_sendall(peer, encoded[sent:])
                peer.shutdown(socket.SHUT_WR)
                assert await loop.sock_recv(peer, 1) == b""
            finally:
                os.close(descriptor)
    finally:
        peer.close()


async def _native_v2_client_case(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    *,
    failed_cleanup: bool,
) -> None:
    path = tmp_path / "current-native.sock"
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(path))
    listener.listen(1)
    listener.setblocking(False)  # noqa: FBT003 -- Real bounded native Unix fixture.
    observed: list[AccountStatusRequestV2] = []
    peer = asyncio.create_task(_native_current_status_peer(listener, observed))
    native_session, core = session(), data.SyntheticCore()
    native = client.AccountStatusClient(
        hello(),
        replace(PINNED, tree_sha256=TREE),
        native_session._clock,
        frame_timeout_ms=1000,
        cancel_timeout_ms=1000,
    )
    original_open, original_close = asyncio.open_unix_connection, attest_client._close_exchange
    actual_uid = os.geteuid()
    closed: list[int] = []
    failure = OSError("synthetic failure after actual native V2 cleanup")

    async def connect(endpoint: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        assert endpoint == "/run/brain/attestd.sock"
        return await original_open(str(path))

    async def close(
        writer: asyncio.StreamWriter | None, descriptors: list[int], seconds: float
    ) -> None:
        retained = tuple(descriptors)
        await original_close(writer, descriptors, seconds)
        closed.extend(retained)
        assert writer is not None
        assert writer.is_closing()
        if failed_cleanup:
            raise failure

    try:
        with patch.context() as role_data:
            # Native credentials/address/FDs are really measured. Only expected
            # role/path and the Runner UID leaf are declared tester DATA; this
            # is not UID1120/1131, approved release or real sign-in acceptance.
            role_data.setattr(os, "geteuid", lambda: 1131)
            role_data.setattr(attest_client, "_ATTESTD_UID", actual_uid)
            role_data.setattr(attest_client, "_ATTESTD_PATH", path)
            role_data.setattr(asyncio, "open_unix_connection", connect)
            role_data.setattr(attest_client, "_close_exchange", close)
            if failed_cleanup:
                with pytest.raises(OSError, match="after actual native V2 cleanup") as raised:
                    await native.check_current(check())
                assert raised.value is failure
            else:
                await _native_current_worker(native_session, core, native, role_data)
            await peer
        assert observed == [
            AccountStatusRequestV2(ACCOUNT, check().operation_id, check().context_sha256)
        ]
        assert len(closed) == 1
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as retired:
            os.fstat(closed[0])
        assert retired.value.errno == errno.EBADF
    finally:
        listener.close()
        peer.cancel()
        await asyncio.gather(peer, return_exceptions=True)


async def _native_current_worker(
    native_session: InvocationSession,
    core: data.SyntheticCore,
    native: client.AccountStatusClient,
    patch: pytest.MonkeyPatch,
) -> None:
    patch.setattr(native_session, "next_control", core.next_control)
    patch.setattr(native_session, "send_control", core.send_control)
    patch.setattr(native_session, "aclose", core.aclose)
    signin = data.SyntheticTransport()
    worker = worker_module.ControlWorker(
        native_session,
        replace(PINNED, tree_sha256=TREE),
        frame_timeout_ms=1000,
        cancel_timeout_ms=1000,
        transport=signin,
        status_transport=native,
    )
    task = asyncio.create_task(worker.run())
    try:
        core.incoming.put_nowait(frame())
        result = await core.next()
        assert type(result.body) is AccountStatusReportV2
        assert result.body.signed_in is True
        assert result.body.auth_method == "claude.ai"
        assert result.body.reason is None
        assert "session_id" not in AccountStatusReportV2.model_fields
        assert worker._pair is None
        assert worker._current_status is None
        assert not worker._status_debt
        assert signin.accounts == []
        assert len(core.sent) == 1
    finally:
        worker.request_stop()
        await task


def test_original_native_unix_v2_client_returns_positive_after_sealed_output_eof_and_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_unit(_native_v2_client_case(tmp_path, monkeypatch, failed_cleanup=False))


def test_original_native_unix_v2_client_cleanup_failure_cannot_return_its_positive_parse(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_unit(_native_v2_client_case(tmp_path, monkeypatch, failed_cleanup=True))


def test_current_status_control_worker_pins_its_subject_constants() -> None:
    assert BrainReason.NOT_SIGNED_IN.value == "PROV.NOT_SIGNED_IN"
