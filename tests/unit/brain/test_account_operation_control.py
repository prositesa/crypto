"""Whole correlated operation consumer: declared DATA queues, plus real native UID denial.

Injected transports/HELLO never prove official logout, Root effects or Core acceptance. The
unmodified InvocationSession inbox is used to witness already-received control precedence.
All original R7/48 STATUS tests remain separate and unchanged.
"""

from __future__ import annotations

import asyncio
import dataclasses
import errno
import os
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.attestd.test_account_execution import operation, root_terminal
from tests.unit.brain.test_control_worker import SyntheticCore, SyntheticTransport, run_unit
from tests.unit.brain.test_invocation_session import session
from tests.unit.brain.test_runner import PINNED
from tests.unit.brain.test_wire import TREE
from trader_domain.brain_catalog import UID_OF
from trader_domain.brain_wire import (
    AccountOperationCancelV1,
    AccountOperationLookupControlV1,
    AccountOperationLookupReportV1,
    AccountOperationReportV1,
    AccountOperationRequestV1,
    AccountOperationResultV1,
    LinkFrame,
    LinkVerb,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import SystemClock
from trader_harness.supervisor import account_control as client
from trader_harness.supervisor import control_worker as owner

if TYPE_CHECKING:
    from collections.abc import Callable


class OperationData:
    """No native authenticity: only deterministic worker task/cancel/report lifecycle DATA."""

    def __init__(self) -> None:
        self.entered, self.release, self.cancelled = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )
        self.started: list[AccountOperationRequestV1] = []
        self.cancels: list[str] = []
        self.fail = False

    async def execute(self, selected: AccountOperationRequestV1) -> AccountOperationReportV1:
        self.started.append(selected)
        self.entered.set()
        await self.release.wait()
        if self.fail:
            raise RuntimeError("declared DATA cleanup failure")
        value = root_terminal()
        fields = selected.model_dump(mode="json", warnings="error")
        for name in fields.keys() - {
            "account_operation_version",
            "action",
            "boot_id",
            "time_namespace",
            "issued_mono_ns",
            "expires_mono_ns",
        }:
            value[name] = fields[name]
        phases = cast("list[dict[str, object]]", value["phases"])
        phases[1].update(detector_id="CLAUDE_AUTH_STATUS_JSON_V1", stdout_bytes=1, stderr_bytes=0)
        value["format"] = "brain.account-operation.result.v1"
        value["root_terminal_sha256"] = "8" * 64
        return AccountOperationReportV1(
            account_operation_version=1,
            action="RESULT",
            result=AccountOperationResultV1.model_validate_json(canonical_bytes(value)),
        )

    async def cancel(self, operation_id: str) -> None:
        self.cancels.append(operation_id)
        self.cancelled.set()
        self.release.set()


def rig(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[owner.ControlWorker, SyntheticCore, OperationData]:
    native, core, transport = session(), SyntheticCore(), OperationData()
    # Retain the actual native inbox implementation; only external HELLO/send/close are DATA.
    core.incoming = cast("asyncio.Queue[LinkFrame]", native._controls)
    monkeypatch.setattr(native, "send_control", core.send_control)
    monkeypatch.setattr(native, "aclose", core.aclose)
    worker = owner.ControlWorker(
        native,
        dataclasses.replace(PINNED, tree_sha256=TREE),
        frame_timeout_ms=1000,
        cancel_timeout_ms=1000,
        transport=SyntheticTransport(),
        operation_transport=transport,
    )
    return worker, core, transport


def selected(worker: owner.ControlWorker) -> AccountOperationRequestV1:
    raw = operation(
        provider_id=worker._spec.provider, start_nonce=worker._operation_start_nonce
    ).bytes()
    return AccountOperationRequestV1.model_validate_json(raw)


def cancellation(value: AccountOperationRequestV1, **changes: object) -> AccountOperationCancelV1:
    fields = value.model_dump(mode="json", warnings="error")
    fields.update(action="CANCEL", reason="CANCELLED")
    fields.update(changes)
    return AccountOperationCancelV1.model_validate_json(canonical_bytes(fields))


def test_actual_native_runner_uid_required_before_any_operation_connection() -> None:
    native = session()
    hello = native._hello
    assert os.geteuid() != UID_OF[hello.provider_id] + 30
    connection = client.AccountOperationClient(
        hello,
        dataclasses.replace(PINNED, tree_sha256=TREE),
        SystemClock(),
        frame_timeout_ms=1000,
        cancel_timeout_ms=1000,
    )
    raw = operation(provider_id=hello.provider_id, start_nonce=hello.start_nonce).bytes()

    async def exercise() -> None:
        await connection.execute(AccountOperationRequestV1.model_validate_json(raw))

    with pytest.raises(client.AccountControlError, match="native_session_required"):
        run_unit(exercise())


@pytest.mark.parametrize("field", ["account_id", "operation_id", "context_sha256", "start_nonce"])
def test_foreign_cancel_never_cancels_the_owned_operation(
    field: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        value = selected(worker)
        task = asyncio.create_task(worker.run())
        try:
            core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, value))
            await transport.entered.wait()
            replacement = (
                "acc_" + "0" * 26
                if field == "account_id"
                else "0" * (32 if field == "start_nonce" else 64)
            )
            core.incoming.put_nowait(
                LinkFrame(LinkVerb.SIGNOUT, cancellation(value, **{field: replacement}))
            )
            # A barrier through the same FIFO proves dispatch occurred without cancelling DATA.
            transport.release.set()
            report = await core.next()
            assert type(report.body) is AccountOperationReportV1
            assert transport.cancels == []
            assert len(transport.started) == 1
            assert report.body.result.operation_id == value.operation_id
            assert not task.done()
        finally:
            transport.release.set()
            worker.request_stop()
            await task

    run_unit(exercise())


def test_already_received_cancel_is_dispatched_before_completed_result_notification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        value = selected(worker)
        task = asyncio.create_task(worker.run())
        try:
            core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, value))
            await transport.entered.wait()
            # Queue.put_nowait is the real inbox; even a woken getter not yet resumed counts.
            core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, cancellation(value)))
            transport.release.set()
            report = await core.next()
            assert transport.cancelled.is_set()
            assert transport.cancels == [value.operation_id]
            assert type(report.body) is AccountOperationReportV1
            assert report.body.result.operation_id == value.operation_id
            assert [frame.verb for frame in core.sent] == [LinkVerb.STATUS_REPORT]
            # A notification creates no SIGNIN_EVENT/DONE_OK or new physical authority.
            assert not task.done()
        finally:
            transport.release.set()
            worker.request_stop()
            await task

    run_unit(exercise())


def test_second_run_is_refused_without_losing_or_replacing_owned_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        value = selected(worker)
        task = asyncio.create_task(worker.run())
        try:
            core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, value))
            await transport.entered.wait()
            other = value.model_copy(update={"operation_id": "0" * 64})
            core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, other))
            transport.release.set()
            report = await core.next()
            assert len(transport.started) == 1
            assert type(report.body) is AccountOperationReportV1
            assert report.body.result.operation_id == value.operation_id
            assert transport.cancels == []
        finally:
            transport.release.set()
            worker.request_stop()
            await task

    run_unit(exercise())


def test_unconfirmed_result_retains_owned_task_and_blocks_replacement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        value = selected(worker)
        transport.fail = True
        task = asyncio.create_task(worker.run())
        try:
            core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, value))
            await transport.entered.wait()
            assert worker._operation is not None
            operation_task = worker._operation.task
            transport.release.set()
            await asyncio.gather(operation_task, return_exceptions=True)
            # Explicit real task terminal followed by the actual synchronous advance decision.
            await worker._advance_operation()
            assert worker._operation_debt
            assert worker._operation is not None
            assert worker._operation.task is operation_task
            await worker._operation_control(value)
            assert len(transport.started) == 1
            assert core.sent == []
        finally:
            worker.request_stop()
            with pytest.raises(owner.ControlWorkerError, match="cleanup unconfirmed"):
                await task
            assert core.closed.is_set()

    run_unit(exercise())


def test_shutdown_waits_for_the_owned_operation_without_a_positive_ack(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        task = asyncio.create_task(worker.run())
        value = selected(worker)
        core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, value))
        await transport.entered.wait()
        worker.request_stop()
        await task
        assert transport.cancels == [value.operation_id]
        assert transport.cancelled.is_set()
        assert core.sent == []
        assert core.closed.is_set()

    run_unit(exercise())


def test_actual_native_clock_domain_matches_existing_independent_core_measurement() -> None:
    from trader.sys.service import brain_installation  # noqa: PLC0415 - TEST parity only, no harness production import.

    native = client._clock_domain()
    assert native == brain_installation._clock_domain()
    assert native == "kernel-global" or native.startswith("time:[")
    boot, combined = client.AccountOperationClient._native_domain()
    assert len(boot) == 36
    assert combined == native


@pytest.mark.parametrize("fault", ["wrong-filesystem", "required-lookup-absent", "feature-denied"])
def test_native_clock_guards_refuse_and_close_real_held_proc_descriptors(
    fault: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actual_native = client._clock_native
    actual_proc = client._clock_proc_fd
    held: set[int] = set()

    def native() -> tuple[Callable[[int], int], Callable[[int, str, int], int]]:
        fs_type, open_at = actual_native()

        def fs(descriptor: int) -> int:
            return 0 if fault == "wrong-filesystem" else fs_type(descriptor)

        def opened(directory: int, name: str, flags: int) -> int:
            if fault == "required-lookup-absent" and name == str(os.getpid()):
                raise OSError(errno.ENOENT, "declared required native lookup fault")
            if fault == "feature-denied" and name == "time":
                raise OSError(errno.EACCES, "declared optional native lookup denied")
            return open_at(directory, name, flags)

        return fs, opened

    def observed(descriptor: int, fs_type: Callable[[int], int]) -> os.stat_result:
        held.add(descriptor)
        return actual_proc(descriptor, fs_type)

    monkeypatch.setattr(client, "_clock_native", native)
    monkeypatch.setattr(client, "_clock_proc_fd", observed)
    with pytest.raises((client._ClockDomainError, OSError)):
        client._clock_domain()
    assert held
    for descriptor in held:
        with pytest.raises(OSError, match=r".+") as closed:
            os.fstat(descriptor)
        assert closed.value.errno == errno.EBADF


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ((None, None, None), ("time:[1]", None, None)),
        ((None, "time:[1]", None), (None, "time:[1]", None)),
        (("time:[1]", None, None), ("time:[1]", None, None)),
        ((None, None, b"invalid"), (None, None, b"invalid")),
    ],
)
def test_partial_or_changed_feature_data_never_mints_a_global_domain(
    before: tuple[str | None, str | None, bytes | None],
    after: tuple[str | None, str | None, bytes | None],
) -> None:
    with pytest.raises(client._ClockDomainError):
        client._clock_feature_domain(before, after)


def test_harness_preserves_actual_trusted_finite_transport_budgets() -> None:
    native = session()
    connection = client.AccountOperationClient(
        native._hello,
        dataclasses.replace(PINNED, tree_sha256=TREE),
        SystemClock(),
        frame_timeout_ms=6000,
        cancel_timeout_ms=6000,
    )
    assert connection._active is None  # Constructing metadata mints no native permission.


class LookupOperationData(OperationData):
    """Independent metadata and operation barriers, no native authority or Core receipt."""

    def __init__(self) -> None:
        super().__init__()
        self.lookup_entered, self.lookup_release = asyncio.Event(), asyncio.Event()
        self.lookups: list[AccountOperationLookupControlV1] = []

    async def lookup_metadata(
        self, control: AccountOperationLookupControlV1
    ) -> AccountOperationLookupReportV1:
        self.lookups.append(control)
        self.lookup_entered.set()
        await self.lookup_release.wait()
        return AccountOperationLookupReportV1.model_validate(
            {
                **control.model_dump(mode="python"),
                "action": "LOOKUP_RESULT",
                "record_hash": "a" * 64,
                "stage": "UNKNOWN",
                "result_sha256": "b" * 64,
            },
            strict=True,
        )


def lookup_rig(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[owner.ControlWorker, SyntheticCore, LookupOperationData]:
    native, core, transport = session(), SyntheticCore(), LookupOperationData()
    core.incoming = cast("asyncio.Queue[LinkFrame]", native._controls)
    monkeypatch.setattr(native, "send_control", core.send_control)
    monkeypatch.setattr(native, "aclose", core.aclose)
    worker = owner.ControlWorker(
        native,
        dataclasses.replace(PINNED, tree_sha256=TREE),
        frame_timeout_ms=1000,
        cancel_timeout_ms=1000,
        transport=SyntheticTransport(),
        operation_transport=transport,
    )
    return worker, core, transport


def lookup_for(
    worker: owner.ControlWorker, *, operation_id: str = "c" * 64
) -> AccountOperationLookupControlV1:
    value = selected(worker)
    return AccountOperationLookupControlV1(
        account_operation_version=1,
        action="LOOKUP",
        operation_id=operation_id,
        provider_id=value.provider_id,
        account_id=value.account_id,
        session_start_nonce=worker._operation_start_nonce,
        lookup_nonce="d" * 32,
    )


def test_real_worker_lookup_report_does_not_replace_unrelated_owned_run_or_its_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = lookup_rig(monkeypatch)
        operation = selected(worker)
        lookup = lookup_for(worker)
        task = asyncio.create_task(worker.run())
        try:
            core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, operation))
            await transport.entered.wait()
            original = worker._operation
            core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, lookup))
            await transport.lookup_entered.wait()
            assert worker._operation is original
            assert len(transport.started) == 1
            assert transport.cancels == []
            transport.lookup_release.set()
            metadata = await core.next()
            assert type(metadata.body) is AccountOperationLookupReportV1
            assert metadata.body.operation_id == lookup.operation_id
            assert metadata.body.stage == "UNKNOWN"
            assert worker._operation is original
            assert not task.done()
            assert transport.cancels == []
            transport.release.set()
            completed = await core.next()
            assert type(completed.body) is AccountOperationReportV1
            assert completed.body.result.operation_id == operation.operation_id
            assert len(transport.started) == 1
        finally:
            transport.lookup_release.set()
            transport.release.set()
            worker.request_stop()
            await task

    run_unit(exercise())


@pytest.mark.parametrize("field", ["provider_id", "session_start_nonce"])
def test_real_worker_foreign_lookup_is_nonfatal_and_cannot_displace_current_metadata(
    field: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trader_domain.brain_catalog import ProviderId  # noqa: PLC0415 -- New DATA-only branch witness.

    async def exercise() -> None:
        worker, core, transport = lookup_rig(monkeypatch)
        selected_lookup = lookup_for(worker)
        foreign = selected_lookup.model_copy(
            update={field: (ProviderId.CODEX_CLI if field == "provider_id" else "f" * 32)}
        )
        task = asyncio.create_task(worker.run())
        try:
            core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, foreign))
            core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, selected_lookup))
            await transport.lookup_entered.wait()
            assert transport.lookups == [selected_lookup]
            transport.lookup_release.set()
            report = await core.next()
            assert type(report.body) is AccountOperationLookupReportV1
            assert report.body.lookup_nonce == selected_lookup.lookup_nonce
            assert not task.done()
            assert transport.started == []
            assert transport.cancels == []
        finally:
            transport.lookup_release.set()
            transport.release.set()
            worker.request_stop()
            await task

    run_unit(exercise())


def test_real_worker_retains_metadata_task_after_cleanup_timeout_until_actual_release(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = lookup_rig(monkeypatch)
        cancellation_seen = asyncio.Event()
        actual = transport.lookup_metadata

        async def ignores_first_cancel(
            control: AccountOperationLookupControlV1,
        ) -> AccountOperationLookupReportV1:
            try:
                return await actual(control)
            except asyncio.CancelledError:
                cancellation_seen.set()
                await transport.lookup_release.wait()
                return AccountOperationLookupReportV1.model_validate(
                    {
                        **control.model_dump(mode="python"),
                        "action": "LOOKUP_RESULT",
                        "record_hash": "a" * 64,
                        "stage": "UNKNOWN",
                        "result_sha256": "b" * 64,
                    },
                    strict=True,
                )

        monkeypatch.setattr(transport, "lookup_metadata", ignores_first_cancel)
        task = asyncio.create_task(worker.run())
        try:
            core.incoming.put_nowait(LinkFrame(LinkVerb.SIGNOUT, lookup_for(worker)))
            await transport.lookup_entered.wait()
            retained = worker._lookup
            assert retained is not None
            worker.request_stop()
            await cancellation_seen.wait()
            with pytest.raises(
                owner.ControlWorkerError, match="account_metadata_cleanup_unconfirmed"
            ):
                await task
            assert worker.last_refusal == "account_metadata_cleanup_unconfirmed"
            assert worker._lookup is retained
            assert not retained.task.done()
            assert not worker._closed
            assert worker._operation is None
            assert not worker._operation_debt
            assert not worker._status_debt
            assert transport.cancels == []
            transport.lookup_release.set()
            await retained.task
            await worker.aclose()
            assert vars(worker)["_lookup"] is None
            assert vars(worker)["_closed"] is True
            assert transport.cancels == []
        finally:
            transport.lookup_release.set()
            transport.release.set()
            worker.request_stop()
            await asyncio.gather(task, return_exceptions=True)
            await worker.aclose()

    run_unit(exercise())
