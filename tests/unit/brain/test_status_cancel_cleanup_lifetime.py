"""IR26 Core lifetime/correlation DATA with genuine Admin/Journal/protected-file owner.

The imported custody profile measures the tester's real UID/FD/stat; no Root/auth
or CLI cleanup is simulated as native proof. Reports/ACKs exercise the existing
contract's authenticated-current-runner DATA boundary only. Actual Root causal
race witness remains separately required; sourcefinding is not native RED.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_admin import action
from tests.unit.brain.test_admin_accounts import applied, state_of
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import TREE, Channel, hello
from tests.unit.service.test_brain_account_status_transport import Pipeline, pipeline
from tests.unit.service.test_brain_account_status_transport import files as files  # noqa: PLC0414 -- Existing actual tester-owned directory profile.
from tests.unit.service.test_brain_account_status_transport import status_files as status_files  # noqa: PLC0414 -- Same actual native DATA files, no Core1001/Root claim.
from trader.agent.brain.runtime import RUNNER_UID_OF, RuntimeRefusedError
from trader_domain import brain_wire as bw
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import AdminVerb, ProviderBookState
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from pathlib import Path


def status_path(value: Pipeline) -> Path:
    return value.root / "status" / (P.value + ".json")


def cancel(value: Pipeline) -> None:
    reply = applied(
        value.controller.handle(
            action(AdminVerb.SIGNIN_CANCEL, account=value.account, session=value.sid)
        )
    )
    assert reply.state == "APPLIED"
    view = value.runtime.signin_view(value.sid)
    assert view is not None
    assert view.state is bw.SignInState.CANCELLED
    assert view.url is None
    assert view.user_code is None
    assert view.needs_paste is False


def ack(value: Pipeline) -> None:
    value.runtime.signin_event(
        value.current, value.event(bw.SignInState.CANCELLED, reason=bw.BrainReason.CANCELLED.value)
    )


def test_dispatched_cancel_keeps_exact_permit_but_denies_admission_until_cleanup(
    status_files: Path,
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            path = status_path(value)
            raw = path.read_bytes()
            before = path.stat()
            cancel(value)
            assert path.read_bytes() == raw
            after = path.stat()
            assert (
                after.st_dev,
                after.st_ino,
                after.st_mode,
                after.st_nlink,
                after.st_mtime_ns,
                after.st_ctime_ns,
            ) == (
                before.st_dev,
                before.st_ino,
                before.st_mode,
                before.st_nlink,
                before.st_mtime_ns,
                before.st_ctime_ns,
            )
            assert value.sid in value.runtime._status_pending
            assert value.sid in value.runtime._status_exchanges
            assert not value.runtime._status_completed
            with pytest.raises(RuntimeRefusedError, match="STATUS_SESSION_REFUSED"):
                value.runtime.pending_status(value.current, value.sid)
            with pytest.raises(RuntimeRefusedError, match="STATUS_CLEANUP_UNCONFIRMED"):
                value.runtime.check_signin_start(P)
            assert not value.runtime._installation_quiescent(value.installation, frozenset({P}))
            await value.runtime._flush()
            ack(value)
            assert not path.exists()
            assert value.sid not in value.runtime._status_pending
            assert value.sid not in value.runtime._status_exchanges
            assert not value.runtime._status_completed
            assert value.runtime.check_signin_start(P) is value.current
            assert state_of(value.runtime, value.account) is ProviderBookState.SIGN_IN_NEEDED

    asyncio.run(run())


@pytest.mark.parametrize("reported", [False, True])
def test_known_unsent_or_already_clean_report_retires_immediately(
    status_files: Path,
    tmp_path: Path,
    reported: bool,
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            if reported:
                await value.deliver()
                value.runtime.account_status(value.current, value.report())
            cancel(value)
            assert not status_path(value).exists()
            assert value.sid not in value.runtime._status_pending
            assert value.sid not in value.runtime._status_exchanges
            assert not value.runtime._status_completed
            assert (
                not value.channel.publications
                if not reported
                else len(value.channel.publications) == 1
            )

    asyncio.run(run())


def test_popped_queue_without_delivery_proof_is_not_relabelled_unsent(
    status_files: Path,
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            session, frame = value.runtime._outbox.popleft()
            assert session is value.current
            assert frame.verb is bw.LinkVerb.ACCOUNT_CHECK
            raw = status_path(value).read_bytes()
            cancel(value)
            assert status_path(value).read_bytes() == raw
            assert value.sid in value.runtime._status_exchanges
            assert not value.channel.publications
            await value.runtime._flush()
            ack(value)
            assert not status_path(value).exists()

    asyncio.run(run())


@pytest.mark.parametrize("cancel_sent", [False, True])
@pytest.mark.parametrize("positive", [False, True])
def test_late_clean_current_report_only_retires_cancelled_operation(
    status_files: Path,
    tmp_path: Path,
    cancel_sent: bool,
    positive: bool,
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            report = (
                value.report()
                if positive
                else value.report(
                    signed_in=False, auth_method=None, reason=bw.BrainReason.NOT_SIGNED_IN
                )
            )
            cancel(value)
            view = value.runtime.signin_view(value.sid)
            if cancel_sent:
                await value.runtime._flush()
            value.runtime.account_status(value.current, report)
            assert not status_path(value).exists()
            assert value.sid not in value.runtime._status_exchanges
            assert value.sid not in value.runtime._status_pending
            assert value.runtime.signin_view(value.sid) == view
            assert not value.runtime._status_completed
            assert P not in value.runtime._reports
            assert not any(
                frame.verb is bw.LinkVerb.SIGNIN_CANCEL for _, frame in value.runtime._outbox
            )
            with pytest.raises(RuntimeRefusedError):
                value.done()
            with pytest.raises(RuntimeRefusedError):
                value.runtime.account_status(value.current, report)
            assert value.runtime.signin_view(value.sid) == view

    asyncio.run(run())


@pytest.mark.parametrize(
    "fault", ["account", "sid", "operation", "hash", "tree", "past", "future", "foreign"]
)
def test_foreign_or_stale_late_report_cannot_retire_the_current_permit(
    status_files: Path,
    tmp_path: Path,
    fault: str,
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            cancel(value)
            raw = status_path(value).read_bytes()
            changes: dict[str, object] = {}
            if fault == "account":
                changes["account_id"] = "acc_" + "2" * 26
            elif fault == "sid":
                changes["session_id"] = "sgn_" + "2" * 26
            elif fault == "operation":
                changes["operation_id"] = "f" * 64
            elif fault == "hash":
                changes["context_sha256"] = "f" * 64
            elif fault == "tree":
                changes["tree_sha256"] = "f" * 64
            elif fault == "past":
                changes["observed_utc_ns"] = (
                    value.runtime._status_exchanges[value.sid].issued_utc_ns - 1
                )
            elif fault == "future":
                changes["observed_utc_ns"] = value.clock.now_utc_ns() + NS_PER_S
            report = value.report(**changes)
            with pytest.raises(RuntimeRefusedError):
                value.runtime.account_status(
                    replace(value.current) if fault == "foreign" else value.current, report
                )
            assert status_path(value).read_bytes() == raw
            assert value.sid in value.runtime._status_exchanges
            assert not value.runtime._status_completed
            await value.runtime._flush()
            ack(value)

    asyncio.run(run())


def test_unknown_detach_new_hello_or_elapsed_time_never_proves_cleanup(
    status_files: Path,
    tmp_path: Path,
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        async with pipeline(tmp_path, status_files, clock=clock) as value:
            value.verify()
            await value.deliver()
            report = value.report()
            raw = status_path(value).read_bytes()
            value.runtime.detach(value.current)
            assert status_path(value).read_bytes() == raw
            fresh = value.runtime.attach(
                RUNNER_UID_OF[P],
                hello().model_copy(update={"start_nonce": "f" * 32}),
                Channel(value.journal),
            )
            clock.advance_ns(1000 * NS_PER_S)
            value.runtime._expire_statuses()
            with pytest.raises(RuntimeRefusedError):
                value.runtime.account_status(fresh, report)
            with pytest.raises(RuntimeRefusedError):
                value.runtime.account_status(value.current, report)
            with pytest.raises(RuntimeRefusedError, match="STATUS_CLEANUP_UNCONFIRMED"):
                value.runtime.check_signin_start(P)
            assert status_path(value).read_bytes() == raw
            assert value.sid in value.runtime._status_pending
            assert value.sid in value.runtime._status_exchanges
            assert not value.runtime._status_completed
            other = value.runtime.attach(
                RUNNER_UID_OF[ProviderId.CODEX_CLI],
                bw.RunnerHello(
                    provider_id=ProviderId.CODEX_CLI,
                    cli_version=CODEX_SPEC.version_pin,
                    tree_sha256=TREE,
                    start_nonce="a" * 32,
                ),
                Channel(value.journal),
            )
            assert value.runtime.check_signin_start(ProviderId.CODEX_CLI) is other

    asyncio.run(run())


def test_real_retirement_custody_failure_preserves_io_debt_after_clean_ack(
    status_files: Path,
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            cancel(value)
            await value.runtime._flush()
            path = status_path(value)
            raw = path.read_bytes()
            path.chmod(0o600)
            before = path.stat()
            ack(value)
            assert path.read_bytes() == raw
            assert (path.stat().st_dev, path.stat().st_ino, path.stat().st_mode) == (
                before.st_dev,
                before.st_ino,
                before.st_mode,
            )
            assert value.sid in value.runtime._status_pending
            assert value.runtime._status_context_failed
            assert not value.runtime.available
            assert not value.runtime._status_completed
            with pytest.raises(RuntimeRefusedError, match="STATUS_CONTEXT_RETIREMENT_UNCONFIRMED"):
                value.runtime.check_context_retirement()

    asyncio.run(run())


def test_sending_cancel_retains_original_fence_input_until_late_clean_result(
    status_files: Path,
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            value.channel.release = asyncio.Event()
            flushing = asyncio.create_task(value.runtime._flush())
            try:
                await value.channel.entered.wait()
                assert value.runtime._sending[P] == 1
                raw = status_path(value).read_bytes()
                cancel(value)
                assert status_path(value).read_bytes() == raw
                assert value.sid in value.runtime._status_pending
                value.channel.release.set()
                await flushing
                checks = []
                while not value.channel.sent.empty():
                    frame = value.channel.sent.get_nowait()
                    if frame.verb is bw.LinkVerb.ACCOUNT_CHECK:
                        checks.append(frame.body)
                assert len(checks) == 1
                assert type(checks[0]) is bw.AccountStatusCheckV1
                value.check = checks[0]
                value.runtime.account_status(value.current, value.report())
                assert not status_path(value).exists()
                assert not value.runtime._status_exchanges
                assert not value.runtime._status_completed
                with pytest.raises(RuntimeRefusedError):
                    value.done()
            finally:
                value.channel.release.set()
                await asyncio.gather(flushing, return_exceptions=True)

    asyncio.run(run())


def test_installation_admission_hold_does_not_block_deny_only_cleanup_or_clear_io_debt(
    status_files: Path,
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            report = value.report()
            cancel(value)
            value.installation.held = True
            value.runtime.account_status(value.current, report)
            assert not status_path(value).exists()
            assert not value.runtime._status_exchanges
            assert not value.runtime._status_completed
            assert not value.runtime._status_context_failed
            assert value.runtime.available
            with pytest.raises(RuntimeRefusedError, match="INSTALLATION_UNAVAILABLE"):
                value.runtime.check_signin_start(P)

    asyncio.run(run())
