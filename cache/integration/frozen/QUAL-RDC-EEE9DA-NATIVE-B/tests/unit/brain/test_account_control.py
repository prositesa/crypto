"""Synthetic lifecycle DATA, exact paired ABI, real sealed bytes and native denial.

Injected reports/queues never prove uid1120, Root execution or authentication.
No credential, real CLI, paid model or production endpoint is used by these tests.
"""

from __future__ import annotations

import asyncio
import dataclasses
import errno
import hashlib
import json
import os
import socket
from typing import cast

import pytest

from tests.unit.brain.test_control_worker import (
    OTHER_CORE,
    SyntheticCore,
    SyntheticTransport,
    has_pair,
    relay,
    rig,
    run_unit,
    start,
)
from tests.unit.brain.test_invocation_session import session
from tests.unit.brain.test_runner import PINNED
from tests.unit.brain.test_wire import ACCOUNT, SESSION, TREE
from trader_domain.brain_wire import (
    AccountStatusCheckV1,
    AccountStatusReportV1,
    BrainReason,
    LinkFrame,
    LinkVerb,
    SignInEvent,
    SignInState,
    SignOut,
)
from trader_harness.supervisor import account_control as status
from trader_harness.supervisor import attest_client
from trader_harness.supervisor import control_worker as owner
from trader_harness.supervisor.attest_output import AttestOutputError
from trader_safebox.attestd.output import seal_output
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    decode_status_reply,
    decode_status_request,
    encode_status_reply,
    encode_status_request,
)


def check() -> AccountStatusCheckV1:
    return AccountStatusCheckV1(
        operation_version=1,
        account_id=ACCOUNT,
        session_id=SESSION,
        operation_id="1" * 64,
        context_sha256="2" * 64,
    )


def output(**changed: object) -> bytes:
    hello = session()._hello
    row: dict[str, object] = {
        "type": "account.status.output",
        "version": "1",
        "provider_id": hello.provider_id.value,
        "runner_uid": 1131,
        "account_id": ACCOUNT,
        "session_id": SESSION,
        "operation_id": "1" * 64,
        "context_sha256": "2" * 64,
        "cli_version": hello.cli_version,
        "tree_sha256": TREE,
        "terminal": {
            "type": "helper.exit",
            "version": 1,
            "reason": "EXITED",
            "wait_status": 0,
            "peak_rss_bytes": 42,
            "cleanup": "COMPLETE",
        },
        "output_stop": None,
        "stdout_bytes": 0,
        "stderr_bytes": 0,
        "stdout_sha256": hashlib.sha256(b"").hexdigest(),
        "stderr_sha256": hashlib.sha256(b"").hexdigest(),
    }
    row.update(changed)
    return json.dumps(row, sort_keys=True, separators=(",", ":")).encode("ascii")


def report(**changed: object) -> AccountStatusReportV1:
    values = {
        "operation_version": 1,
        "account_id": ACCOUNT,
        "session_id": SESSION,
        "operation_id": "1" * 64,
        "context_sha256": "2" * 64,
        "provider_id": session()._hello.provider_id,
        "installed": True,
        "cli_version": session()._hello.cli_version,
        "tree_sha256": TREE,
        "version_ok": True,
        "signed_in": True,
        "auth_method": "claude.ai",
        "reason": None,
        "observed_utc_ns": session()._clock.now_utc_ns(),
    }
    values.update(changed)
    return AccountStatusReportV1.model_validate(values, strict=True)


class SyntheticStatus:
    """Unit DATA only; no kernel peer or Root cleanup claim."""

    def __init__(self, value: AccountStatusReportV1) -> None:
        self.value = value
        self.entered, self.release, self.cancelled = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )
        self.release.set()
        self.calls: list[AccountStatusCheckV1] = []

    async def check(self, value: AccountStatusCheckV1) -> AccountStatusReportV1:
        self.calls.append(value)
        self.entered.set()
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.cancelled.set()
            raise
        return self.value


def paired(
    monkeypatch: pytest.MonkeyPatch,
    port: SyntheticStatus,
) -> tuple[owner.ControlWorker, SyntheticCore, SyntheticTransport]:
    worker, core, transport = rig(monkeypatch)
    worker._status_transport = port
    return worker, core, transport


async def verifying(
    worker: owner.ControlWorker,
    core: SyntheticCore,
    transport: SyntheticTransport,
) -> None:
    await worker._dispatch(start())
    await transport.entered.wait()
    assert worker._pair is not None
    await worker._pair.opening
    await worker._advance()
    assert worker._pair.event is not None
    await worker._pair.event
    await worker._advance()
    assert type((await core.next()).body) is SignInEvent
    transport.connection.events.put_nowait(
        owner.RelayEvent(
            transport.connection.session_id,
            SignInState.VERIFYING,
        )
    )
    assert worker._pair is not None
    assert worker._pair.event is not None
    await worker._pair.event
    await worker._advance()
    assert relay(await core.next()).state is SignInState.VERIFYING


@pytest.mark.parametrize("verb", [LinkVerb.ACCOUNT_CHECK, LinkVerb.SIGNOUT])
def test_valid_account_control_never_closes_unrelated_runner_session(
    verb: LinkVerb,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        running = asyncio.create_task(worker.run())
        observed: asyncio.Task[LinkFrame] | None = None
        try:
            body = check() if verb is LinkVerb.ACCOUNT_CHECK else SignOut(account_id=ACCOUNT)
            core.incoming.put_nowait(LinkFrame(verb, body))
            core.incoming.put_nowait(start())
            observed = asyncio.create_task(core.next())
            done, _ = await asyncio.wait({running, observed}, return_when=asyncio.FIRST_COMPLETED)
            if running in done:
                await running  # OLD source's genuine unsupported-control exception is preserved.
            event = relay(await observed)
            assert event.state is SignInState.STARTING
            assert not running.done()
            assert not core.closed.is_set()
            assert transport.accounts == [ACCOUNT]
            assert worker.last_refusal == (
                "status_operation_refused"
                if verb is LinkVerb.ACCOUNT_CHECK
                else "logout_producer_held"
            )
        finally:
            if observed is not None and not observed.done():
                observed.cancel()
                await asyncio.gather(observed, return_exceptions=True)
            await worker.shutdown()

    run_unit(exercise())


def test_status_request_matches_existing_independent_safebox_format_exactly() -> None:
    expected = AccountStatusRequestV1(ACCOUNT, SESSION, "1" * 64, "2" * 64)
    raw = status.encode_status(check())
    assert raw == encode_status_request(expected)
    assert decode_status_request(raw) == expected
    assert b'"version":"1"' in raw
    assert b"operation_version" not in raw


@pytest.mark.parametrize(
    "changed",
    [
        {"runner_uid": True},
        {"runner_uid": 1132},
        {"session_id": OTHER_CORE},
        {"operation_id": "3" * 64},
        {"context_sha256": "3" * 64},
        {"tree_sha256": "4" * 64},
        {"cli_version": "other"},
        {"version": 1},
        {"extra": "x"},
        {"stdout_bytes": True},
        {"stdout_bytes": 4 * 1024 * 1024 + 1},
        {"stderr_bytes": 256 * 1024 + 1},
        {"stdout_sha256": "G" * 64},
        {"output_stop": "SUCCESS"},
        {
            "terminal": {
                "type": "helper.exit",
                "version": 1,
                "reason": "EXITED",
                "wait_status": 0,
                "peak_rss_bytes": 42,
                "cleanup": "FAILED",
            }
        },
    ],
)
def test_status_identity_terminal_and_bounds_never_accept_unbound_data(
    changed: dict[str, object],
) -> None:
    with pytest.raises(status.AccountControlError):
        status.decode_status(output(**changed), check(), session()._hello)


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"[]",
        b"{}",
        b"x" * 8193,
        output() + b"\n",
        output().replace(b'"version":"1"', b'"version":"1","version":"1"'),
    ],
)
def test_status_noncanonical_and_duplicate_frames_are_rejected(raw: bytes) -> None:
    with pytest.raises(status.AccountControlError):
        status.decode_status(raw, check(), session()._hello)


@pytest.mark.parametrize("damage", ["none", "hash", "size", "absent", "extra"])
def test_real_sealed_output_is_exact_and_no_metadata_hash_can_replace_its_bytes(
    damage: str,
) -> None:
    stdout, stderr = b"unit-status", b"unit-error"
    descriptor = seal_output(stdout, stderr)
    try:
        raw = output(
            stdout_bytes=len(stdout),
            stderr_bytes=len(stderr),
            stdout_sha256=hashlib.sha256(stdout).hexdigest(),
            stderr_sha256=hashlib.sha256(stderr).hexdigest(),
        )
        row = status.decode_status(raw, check(), session()._hello)
        if damage == "hash":
            row["stdout_sha256"] = "0" * 64
        elif damage == "size":
            row["stdout_bytes"] = len(stdout) + 1
        descriptors = [] if damage == "absent" else [descriptor]
        if damage == "extra":
            descriptors.append(descriptor)
        if damage == "none":
            assert status.read_output(row, descriptors) == (stdout, stderr)
        else:
            with pytest.raises((status.AccountControlError, AttestOutputError)):
                status.read_output(row, descriptors)
        # This DATA helper borrows the descriptor. The authenticated exchange's
        # finally owns its unconditional close, never a decoder or result caller.
        assert os.fstat(descriptor).st_size == len(stdout) + len(stderr)
    finally:
        os.close(descriptor)


def test_native_status_client_refuses_actual_foreign_runner_uid_before_connect() -> None:
    native = session()
    # No getuid/geteuid monkeypatch: this case claims real native denial only.
    assert os.geteuid() != 1131  # Native gate runs as its actual root test owner.
    client = status.AccountStatusClient(
        native._hello,
        dataclasses.replace(PINNED, tree_sha256=TREE),
        native._clock,
        frame_timeout_ms=1000,
        cancel_timeout_ms=1000,
    )
    with pytest.raises(status.AccountControlError, match="native_runner_uid"):
        asyncio.run(client.check(check()))


@pytest.mark.parametrize("positive", [False, True])
def test_synthetic_paired_status_projects_report_before_terminal_event_only_after_result(
    positive: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        value = report() if positive else report(signed_in=None, reason=BrainReason.CLI_ERROR)
        port = SyntheticStatus(value)
        port.release.clear()
        worker, core, transport = paired(monkeypatch, port)
        try:
            await verifying(worker, core, transport)
            await worker._dispatch(LinkFrame(LinkVerb.ACCOUNT_CHECK, check()))
            await port.entered.wait()
            assert len(core.sent) == 2
            await worker._dispatch(LinkFrame(LinkVerb.ACCOUNT_CHECK, check()))
            assert len(port.calls) == 1
            assert worker.last_refusal == "status_operation_refused"
            port.release.set()
            assert worker._pair is not None
            assert worker._pair.status is not None
            await worker._pair.status
            await worker._advance()
            sent = core.sent[2:]
            assert [frame.verb for frame in sent] == [LinkVerb.STATUS_REPORT, LinkVerb.SIGNIN_EVENT]
            assert sent[0].body == value
            assert relay(sent[1]).state is (SignInState.DONE_OK if positive else SignInState.FAILED)
            assert not has_pair(worker)
            assert not core.closed.is_set()
        finally:
            await worker.aclose()

    run_unit(exercise())


def test_wrong_operation_report_cannot_become_core_status_or_done(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        port = SyntheticStatus(report(operation_id="3" * 64))
        worker, core, transport = paired(monkeypatch, port)
        try:
            await verifying(worker, core, transport)
            await worker._dispatch(LinkFrame(LinkVerb.ACCOUNT_CHECK, check()))
            await port.entered.wait()
            assert worker._pair is not None
            assert worker._pair.status is not None
            await worker._pair.status
            await worker._advance()
            assert len(core.sent) == 2
            assert worker.last_refusal == "status_result_refused"
            assert worker._status_debt
        finally:
            await worker.aclose()

    run_unit(exercise())


def test_signout_cancels_only_matching_account_and_never_reports_credential_logout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        port = SyntheticStatus(report())
        port.release.clear()
        worker, core, transport = paired(monkeypatch, port)
        try:
            await verifying(worker, core, transport)
            await worker._dispatch(LinkFrame(LinkVerb.ACCOUNT_CHECK, check()))
            await port.entered.wait()
            await worker._dispatch(
                LinkFrame(
                    LinkVerb.SIGNOUT,
                    SignOut(account_id="acc_" + "0" * 26),
                )
            )
            assert not port.cancelled.is_set()
            assert worker._pair is not None
            await worker._dispatch(LinkFrame(LinkVerb.SIGNOUT, SignOut(account_id=ACCOUNT)))
            assert port.cancelled.is_set()
            assert worker._status_debt
            assert not has_pair(worker)
            assert len(core.sent) == 2
            assert not core.closed.is_set()
            assert worker.last_refusal in {"status_cleanup_unconfirmed", "logout_producer_held"}
            await worker._dispatch(start(session_id=OTHER_CORE))
            assert transport.accounts == [ACCOUNT]
            assert worker.last_refusal == "status_cleanup_unconfirmed"
            port.release.set()
            await worker._advance()
            assert len(core.sent) == 2
        finally:
            await worker.aclose()

    run_unit(exercise())


def test_status_reply_known_format_matches_existing_safebox_codec_without_auth_claim() -> None:
    raw = output()
    safe = decode_status_reply(raw)
    assert encode_status_reply(safe) == raw
    decoded = status.decode_status(raw, check(), session()._hello)
    assert decoded["operation_id"] == safe.request.operation_id
    assert decoded["context_sha256"] == safe.request.context_sha256
    assert decoded["runner_uid"] == safe.runner_uid


def test_late_status_after_cancel_retains_ownership_and_never_publishes_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class LateStatus(SyntheticStatus):
        async def check(self, value: AccountStatusCheckV1) -> AccountStatusReportV1:
            self.calls.append(value)
            self.entered.set()
            while not self.release.is_set():
                try:
                    await self.release.wait()
                except asyncio.CancelledError:
                    self.cancelled.set()  # Unit fault: deliberately ignore local cancellation.
            return self.value

    async def exercise() -> None:
        port = LateStatus(report())
        port.release.clear()
        worker, core, transport = paired(monkeypatch, port)
        worker._cancel_s = 0.01  # Explicit unit cleanup budget, no production bound changes.
        retained: asyncio.Task[AccountStatusReportV1] | None = None
        try:
            await verifying(worker, core, transport)
            await worker._dispatch(LinkFrame(LinkVerb.ACCOUNT_CHECK, check()))
            await port.entered.wait()
            assert worker._pair is not None
            retained = worker._pair.status
            assert retained is not None
            await worker._dispatch(LinkFrame(LinkVerb.SIGNOUT, SignOut(account_id=ACCOUNT)))
            assert port.cancelled.is_set()
            assert worker._status_debt
            assert worker.last_refusal == "logout_cleanup_unconfirmed"
            assert worker._pair.status is retained
            assert not retained.done()
            assert not core.closed.is_set()
            assert len(core.sent) == 2
            port.release.set()
            await retained
            await worker._advance()
            assert len(core.sent) == 2
            assert worker._status_debt
        finally:
            port.release.set()
            if retained is not None:
                await retained
            await worker.aclose()

    run_unit(exercise())


@pytest.mark.parametrize("fault", ["none", "oversize", "extra"])
def test_real_ancillary_receiver_enforces_status_frame_bound_and_closes_rejected_fds(
    fault: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Transport:
        def pause_reading(self) -> None:
            pass

        def resume_reading(self) -> None:
            pass

    class Writer:
        transport = Transport()

        def __init__(self, stream: socket.socket) -> None:
            self.stream = stream

        def get_extra_info(self, name: str) -> socket.socket:
            assert name == "socket"
            return self.stream

    actual_discard = attest_client._discard_descriptors
    rejected: list[int] = []

    def discard(descriptors: list[int]) -> None:
        rejected.extend(descriptors)
        actual_discard(descriptors)

    monkeypatch.setattr(attest_client, "_discard_descriptors", discard)

    async def exercise() -> None:
        incoming, outgoing = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        descriptor = seal_output(b"", b"")
        transferred: list[int] = []
        try:
            body = output()
            length = 8193 if fault == "oversize" else len(body)
            frame = length.to_bytes(4, "big") + body + (b"x" if fault == "extra" else b"")
            socket.send_fds(outgoing, [frame], [descriptor])
            writer = cast("asyncio.StreamWriter", Writer(incoming))
            if fault == "none":
                decoded, transferred = await status._read_status_reply(
                    asyncio.StreamReader(),
                    writer,
                    1,
                )
                assert decoded == body
                assert len(transferred) == 1
                assert os.fstat(transferred[0]).st_size == 0
                assert rejected == []
            else:
                with pytest.raises(status.AccountControlError, match="frame_refused"):
                    await status._read_status_reply(asyncio.StreamReader(), writer, 1)
                assert len(rejected) == 1
                with pytest.raises(OSError, match=r".+") as closed:
                    os.fstat(rejected[0])
                assert closed.value.errno == errno.EBADF
            assert os.fstat(descriptor).st_size == 0
        finally:
            for received in transferred:
                os.close(received)
            os.close(descriptor)
            incoming.close()
            outgoing.close()

    run_unit(exercise())


# H2-LATE-CONTROL-01 regression: original whole39 above remains byteexact.
def queued_account_control(kind: str) -> LinkFrame:
    from trader_domain.brain_wire import SignInCancel  # noqa: PLC0415 - append-only regression imports preserve original whole module.

    if kind == "cancel":
        return LinkFrame(LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=SESSION))
    account = "acc_" + "0" * 26 if kind == "unrelated" else ACCOUNT
    return LinkFrame(LinkVerb.SIGNOUT, SignOut(account_id=account))


async def deliver_received_controls(
    worker: owner.ControlWorker,
    frames: list[LinkFrame],
    delivery: str,
    release_report: asyncio.Event,
) -> None:
    assert worker._next is not None
    assert not worker._next.done()
    waiter_field = "_getters"  # CPython3.14 queue scheduling observation only.
    assert len(getattr(worker._session._controls, waiter_field)) == 1
    if delivery == "queued_getter":
        # Wake the sender FIRST, then the queue getter. When the sender
        # resumes, native Queue contains a received control but _next is
        # not done yet: checking only task.done() loses this real window.
        release_report.set()
        for frame in frames:
            worker._session._controls.put_nowait(frame)
        if frames:
            assert not worker._next.done()
            assert not worker._session._controls.empty()
    else:
        for frame in frames:
            worker._session._controls.put_nowait(frame)
        if frames:
            await worker._next
            assert worker._next.done()
        release_report.set()


async def status_send_race(
    monkeypatch: pytest.MonkeyPatch,
    controls: list[str],
    delivery: str,
) -> None:
    worker, core, transport = rig(monkeypatch)
    native = worker._session
    original_next = type(native).next_control
    report_entered, release_report, controls_dispatched = (
        asyncio.Event(),
        asyncio.Event(),
        asyncio.Event(),
    )
    consumed: list[LinkFrame] = []
    frames = [queued_account_control(kind) for kind in controls]

    async def native_next() -> LinkFrame:
        # This executes at the NEXT retrieval, after dispatch returned, not on
        # queue arrival. The actual original Queue.get/read remains unchanged.
        if frames and len(consumed) == len(frames):
            controls_dispatched.set()
        frame = await original_next(native)
        if frame.verb in {LinkVerb.SIGNIN_CANCEL, LinkVerb.SIGNOUT}:
            consumed.append(frame)
        return frame

    async def send(frame: LinkFrame) -> None:
        await core.send_control(frame)
        if frame.verb is LinkVerb.STATUS_REPORT:
            report_entered.set()
            await release_report.wait()

    monkeypatch.setattr(native, "next_control", native_next)
    monkeypatch.setattr(native, "send_control", send)
    worker._status_transport = SyntheticStatus(report())
    running = asyncio.create_task(worker.run())
    try:
        native._controls.put_nowait(start())
        assert relay(await core.next()).state is SignInState.STARTING
        transport.connection.events.put_nowait(
            owner.RelayEvent(
                transport.connection.session_id,
                SignInState.VERIFYING,
            )
        )
        assert relay(await core.next()).state is SignInState.VERIFYING
        native._controls.put_nowait(LinkFrame(LinkVerb.ACCOUNT_CHECK, check()))
        await report_entered.wait()
        assert (await core.next()).verb is LinkVerb.STATUS_REPORT
        await deliver_received_controls(worker, frames, delivery, release_report)
        cancelled = "cancel" in controls or "signout" in controls
        if cancelled:
            await controls_dispatched.wait()
            assert not any(
                type(frame.body) is SignInEvent and frame.body.state is SignInState.DONE_OK
                for frame in core.sent
            )
        else:
            assert relay(await core.next()).state is SignInState.DONE_OK
            if frames:
                await controls_dispatched.wait()
        assert consumed == frames
        assert native._controls.empty()
        assert [frame.verb for frame in core.sent].count(LinkVerb.STATUS_REPORT) == 1
        assert not core.closed.is_set()
        assert not running.done()
        assert not worker._status_debt  # Completed result, no invented cancellation receipt.
    finally:
        release_report.set()
        await worker.shutdown()


@pytest.mark.parametrize(
    "controls",
    [
        ["cancel"],
        ["signout"],
        ["unrelated"],
        ["unrelated", "cancel"],
    ],
)
@pytest.mark.parametrize("delivery", ["next_done", "queued_getter"])
def test_received_controls_during_report_send_precede_terminal_decision(
    controls: list[str],
    delivery: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_unit(status_send_race(monkeypatch, controls, delivery))


def test_report_send_without_control_keeps_exactly_one_report_and_done(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_unit(status_send_race(monkeypatch, [], "queued_getter"))
