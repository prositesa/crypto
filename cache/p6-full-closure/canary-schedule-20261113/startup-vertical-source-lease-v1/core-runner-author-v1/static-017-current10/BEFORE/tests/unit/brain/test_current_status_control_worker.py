"""Original Runner session/pump with labelled synthetic Core/STATUS transport DATA.

No typed result proves native peer, Root terminal, sealed output or official CLI
execution. Actual production client keeps those guards; these test arbitration.
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import test_control_worker as data
from tests.unit.brain.test_invocation_session import hello, session
from tests.unit.brain.test_runner import PINNED
from tests.unit.brain.test_wire import ACCOUNT, SESSION, TREE
from trader_domain.brain_wire import (
    AccountStatusCheckV1,
    AccountStatusCheckV2,
    AccountStatusReportV1,
    AccountStatusReportV2,
    BrainReason,
    LinkFrame,
    LinkVerb,
)
from trader_domain.brain_specs import StatusParser
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_harness.supervisor import account_control as client
from trader_harness.supervisor import attest_client
from trader_harness.supervisor import control_worker as worker_module

if TYPE_CHECKING:
    from collections.abc import Awaitable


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
    monkeypatch: pytest.MonkeyPatch, clock_fault: bool,
) -> None:
    async def run() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        unsupported = replace(PINNED, tree_sha256=TREE, status_argv=None, status_parser=StatusParser.NONE)
        native = client.AccountStatusClient(hello(), unsupported, clock, frame_timeout_ms=1000, cancel_timeout_ms=1000)
        primary = LookupError("synthetic original report Clock failure")
        connections: list[str] = []
        async def connection(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
            connections.append(path)
            raise AssertionError("unsupported capability cannot connect")
        def failed() -> int:
            raise primary
        with monkeypatch.context() as changed:
            changed.setattr(os, "geteuid", lambda: 1131)  # Labelled role DATA, no native UID acceptance.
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
