"""Native Core owners with explicitly synthetic Codex ChatGPT/UID1133 input DATA.

No real CLI, native UID/Root acceptance or readiness is supplied by the fixtures.
Actual HUMAN journal, protected STATUS, current receipt, publisher, invocation,
debit, result and lifecycle paths are exercised by these offline unit controls.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain import test_runtime as runtime_data
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import canary_status_fixture as data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Existing protected-file custody DATA, no global authority defaults.
)
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, CoreInvocationProducer, RuntimeRefusedError
from trader.config.brain_keys import AI_MAX_CONCURRENT_CALLS, MIN_GAP_KEYS, MODEL_KEYS, RAMP_KEYS
from trader.config.secret_scan import looks_like_secret
from trader.config.settings import build_settings
from trader.sys.service.brain import BrainService
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile, SettingsRefusedError, snapshot
from trader.sys.service.brain_canary import HumanCanaryOwner
from trader.sys.service.brain_canary_schedule import AutomaticCanaryOwner, _signin_source
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.server import BrainServer
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import signin_canary_scope_id_of
from trader_domain.brain_invocation import InvocationKind
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    AiInvocationRecord,
    BrainAdminRecord,
    CheckStatus,
    CycleStartedRecord,
    DayAnchorRecord,
    ProviderBookState,
)
from trader_domain.brain_specs import CLAUDE_SPEC, CODEX_SPEC
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainInvocationV1,
    BrainReason,
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
    SignInEvent,
    SignInState,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.agent.brain.runtime import Session
    from trader.sys.service.brain_canary import _Issued


@asynccontextmanager
async def _owner(rig: data.CodexRig) -> AsyncIterator[AutomaticCanaryOwner]:
    owner = AutomaticCanaryOwner(rig.owner)
    rig.admin.bind_canary_event(owner.event)
    owner.start()
    try:
        yield owner
    finally:
        owner.begin_close()
        await owner.close()


async def _start(rig: data.CodexRig, account: str) -> str:
    reply = data.applied(rig.admin.handle(data.action(AdminVerb.SIGNIN_START, account=account)))
    assert reply.session_id is not None
    await rig.runtime._flush()
    async with asyncio.timeout(2):
        frame = await rig.channel.sent.get()
    assert frame.verb is LinkVerb.SIGNIN_START
    return reply.session_id


def _done(rig: data.CodexRig, sid: str, account: str) -> None:
    rig.runtime.signin_event(
        rig.session,
        SignInEvent(
            session_id=sid,
            provider_id=data.P,
            account_id=account,
            state=SignInState.DONE_OK,
            url=None,
            user_code=None,
            needs_paste=False,
            expires_utc_ns=None,
            reason=None,
        ),
    )


async def _verified(rig: data.CodexRig, root: Path, sid: str, account: str) -> None:
    await data._status(rig.runtime, rig.contexts, rig.channel, root, rig.session, sid, account)
    _done(rig, sid, account)


def _answer(
    rig: data.CodexRig, owner: AutomaticCanaryOwner, frame: LinkFrame, *, correct: bool = True
) -> BrainCallResult:
    assert type(frame.body) is BrainInvocationV1
    issued = owner._calls[data.P]
    echo = issued.job.probe_echo if correct else "wrong-original-echo"
    text = canonical_bytes({"ok": True, "echo": echo}).decode("ascii")
    return old.call_result(
        request_id=frame.body.request.request_id,
        provider_id=data.P,
        account_id=frame.body.request.account_id,
        model=data.MODEL,
        model_reported=data.MODEL,
        cli_version=rig.session.hello.cli_version,
        output_json=text,
        output_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        started_utc_ns=rig.clock.now_utc_ns(),
        received_utc_ns=rig.clock.now_utc_ns(),
        latency_ms=0,
    )


def _dispatched(rig: data.CodexRig, frame: LinkFrame, sid: str, account: str) -> None:
    assert frame.verb is LinkVerb.CALL_INVOKE
    assert type(frame.body) is BrainInvocationV1
    context = frame.body.context
    assert context.kind is InvocationKind.PROBE
    assert context.probe_only
    assert context.runner_uid == 1133
    assert frame.body.request.account_id == account
    assert frame.body.request.model_id == data.MODEL
    assert frame.body.request.pack_ref is None
    assert context.episode_id is None
    entries = rig.journal.replay()
    source = _signin_source(entries, data.P, account, sid)
    assert type(source.record) is BrainAdminRecord
    assert source.record.actor == "HUMAN"
    assert source.record.verb is AdminVerb.SIGNIN_START
    assert source.record.account_id == account
    assert frame.body.request.cycle_id == signin_canary_scope_id_of(source.record_hash)
    dispatch = next(e for e in entries if type(e.record) is AiDispatchRecord)
    invocation = next(e for e in entries if type(e.record) is AiInvocationRecord)
    assert entries.index(source) < entries.index(dispatch) < entries.index(invocation)
    assert context.dispatch_record_hash == dispatch.record_hash
    assert not any(type(e.record) is CycleStartedRecord for e in entries)
    assert not any(
        type(e.record) is BrainAdminRecord and e.record.verb is AdminVerb.TEST for e in entries
    )
    assert rig.runtime.budget.view(data.P).hour == 1
    assert rig.runtime.budget.view(data.P).in_flight == 1


@pytest.mark.parametrize("correct", [False, True])
def test_native_done_dispatches_one_original_accounted_probe_without_retry(
    tmp_path: Path, owned_status_files: Path, correct: bool
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            sid = await _start(rig, rig.account)
            async with _owner(rig) as owner:
                owner.consume()
                assert not owner._calls
                assert rig.channel.sent.empty()
                await _verified(rig, owned_status_files, sid, rig.account)
                async with asyncio.timeout(2):
                    frame = await rig.channel.sent.get()
                _dispatched(rig, frame, sid, rig.account)
                issued = owner._calls[data.P]
                assert issued.job.probe_echo is not None
                assert len(issued.job.probe_echo) == 32
                result = _answer(rig, owner, frame, correct=correct)
                receipt = rig.runtime.receive(rig.session, result)
                assert receipt is not None
                assert receipt is await issued.future
                assert receipt.result == result
                assert rig.runtime.budget.view(data.P).hour == 1
                assert rig.runtime.budget.view(data.P).in_flight == 0
                assert issued.job.request.request_id not in rig.runtime._pending
                calls = [e.record for e in rig.journal.replay() if type(e.record) is AiCallRecord]
                assert len(calls) == 1
                assert calls[0].check is CheckStatus.NOT_CHECKED
                owner.event.set()
                owner.consume()
                assert rig.channel.sent.empty()
                assert (
                    len([e for e in rig.journal.replay() if type(e.record) is AiDispatchRecord])
                    == 1
                )
                state = rig.runtime.book.state_record(data.P, rig.account)
                assert state is not None
                if correct:
                    assert (data.P, rig.account, data.MODEL) in rig.runtime._canaries
                    assert state.state is ProviderBookState.OK
                else:
                    assert (data.P, rig.account, data.MODEL) not in rig.runtime._canaries
                    assert state.state is ProviderBookState.CHECKING

    asyncio.run(run())


def test_disabled_signin_waits_for_actual_human_model_and_enable(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with (
            data.rig(tmp_path, owned_status_files, model_set=False) as rig,
            _owner(rig) as owner,
        ):
            owner.consume()
            assert data.P not in rig.runtime.settings.enabled
            assert not owner._calls
            assert rig.runtime.budget.view(data.P).hour == 0
            model = rig.admin.handle(
                aw.AdminWriteV2(
                    v=2,
                    request_id="human-set-real-forecaster-DATA",
                    verb=AdminVerb.ROLES_SET,
                    device_id="synthetic-human-device",
                    provider_id=data.P,
                    if_settings_sha256=rig.files.current_digest,
                    changes=(
                        aw.SettingChangeV2(
                            key=MODEL_KEYS[data.P, "forecaster"].name, value=data.MODEL
                        ),
                    ),
                )
            )
            assert type(model) is aw.AdminStateV2
            assert model.state == "APPLIED"
            owner.consume()
            assert data.P not in rig.runtime.settings.enabled
            assert not owner._calls
            assert rig.channel.sent.empty()
            enabled = rig.admin.handle(
                aw.AdminWriteV2(
                    v=2,
                    request_id="human-enable-after-signin-DATA",
                    verb=AdminVerb.PROVIDER_ENABLE,
                    device_id="synthetic-human-device",
                    provider_id=data.P,
                    if_settings_sha256=rig.files.current_digest,
                    changes=(),
                )
            )
            assert type(enabled) is aw.AdminStateV2
            assert enabled.state == "APPLIED"
            async with asyncio.timeout(2):
                frame = await rig.channel.sent.get()
            sid = next(iter(rig.runtime._signins))
            _dispatched(rig, frame, sid, rig.account)
            receipt = rig.runtime.receive(rig.session, _answer(rig, owner, frame))
            assert receipt is await owner._calls[data.P].future
            assert (data.P, rig.account, data.MODEL) in rig.runtime._canaries

    asyncio.run(run())


def test_spare_signin_probes_original_account_at_generation_zero_without_switch(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            spare = data.applied(rig.admin.handle(data.action(AdminVerb.ACCOUNT_ADD))).account_id
            assert spare is not None
            assert spare != rig.account
            sid = await _start(rig, spare)
            async with _owner(rig) as owner:
                await _verified(rig, owned_status_files, sid, spare)
                async with asyncio.timeout(2):
                    frame = await rig.channel.sent.get()
                _dispatched(rig, frame, sid, spare)
                assert type(frame.body) is BrainInvocationV1
                dispatch = next(
                    e.record for e in rig.journal.replay() if type(e.record) is AiDispatchRecord
                )
                assert dispatch.context_generation == 0
                receipt = rig.runtime.receive(rig.session, _answer(rig, owner, frame))
                assert receipt is await owner._calls[data.P].future
                state = rig.runtime.book.state_record(data.P, spare)
                assert state is not None
                assert state.state is ProviderBookState.OK
                current = AccountBook.of(rig.journal).current(data.P, rig.clock.now_utc_ns())
                assert current is not None
                assert current.account_id == rig.account
                assert not rig.runtime._canaries
                assert rig.runtime.budget.view(data.P).hour == 1
                assert rig.runtime.budget.view(data.P).in_flight == 0

    asyncio.run(run())


def test_native_day_rollover_preserves_original_signin_source(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            rig.clock.advance_ns(86400 * NS_PER_S)
            tip = rig.journal.tip
            sid = await _start(rig, rig.account)
            entries = rig.journal.replay()
            source = _signin_source(entries, data.P, rig.account, sid)
            index = next(i for i, e in enumerate(entries) if e.record_hash == tip)
            assert any(
                type(e.record) is DayAnchorRecord
                for e in entries[index + 1 : entries.index(source)]
            )
            async with _owner(rig) as owner:
                await _verified(rig, owned_status_files, sid, rig.account)
                async with asyncio.timeout(2):
                    frame = await rig.channel.sent.get()
                _dispatched(rig, frame, sid, rig.account)
                receipt = rig.runtime.receive(rig.session, _answer(rig, owner, frame))
                assert receipt is await owner._calls[data.P].future

    asyncio.run(run())


def test_close_and_shared_human_debt_do_not_cancel_retry_or_refund(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            accepted = rig.admin.handle(data.canary_request(rig))
            assert type(accepted) is aw.AdminStateV2
            async with asyncio.timeout(2):
                frame = await rig.channel.sent.get()
            issued = rig.owner._calls[data.P]
            async with _owner(rig) as owner:
                owner.consume()
                assert not owner._calls
                assert rig.runtime.budget.view(data.P).hour == 1
                assert rig.runtime.budget.view(data.P).in_flight == 1
                assert (
                    rig.runtime._pending[issued.job.request.request_id].queued.future
                    is issued.future
                )
                owner.begin_close()
                assert not issued.future.done()
                assert not issued.future.cancelled()
                receipt = rig.runtime.receive(rig.session, data.answer(rig, frame))
                assert receipt is await issued.future
            assert not owner._calls
            assert rig.runtime.budget.view(data.P).hour == 1
            assert rig.runtime.budget.view(data.P).in_flight == 0
            assert len([e for e in rig.journal.replay() if type(e.record) is AiDispatchRecord]) == 1
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_failed_human_future_keeps_original_debt_ahead_of_automatic_work(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body_completed = False
    completed: list[tuple[data.CodexRig, asyncio.Task[None]]] = []
    send_errors: list[tuple[LinkVerb, OSError]] = []

    async def run() -> None:
        nonlocal body_completed
        async with data.rig(tmp_path, owned_status_files) as rig:
            pump = rig.runtime._task
            assert pump is not None
            original_send = rig.channel.send

            async def record_send(frame: LinkFrame) -> None:
                try:
                    await original_send(frame)
                except OSError as error:
                    send_errors.append((frame.verb, error))
                    raise

            monkeypatch.setattr(rig.channel, "send", record_send)
            rig.channel.fail = True
            accepted = rig.admin.handle(data.canary_request(rig))
            assert type(accepted) is aw.AdminStateV2
            issued = rig.owner._calls[data.P]
            with pytest.raises(RuntimeRefusedError, match="DELIVERY_UNCERTAIN"):
                async with asyncio.timeout(2):
                    await asyncio.shield(issued.future)
            assert issued.future.done()
            async with _owner(rig) as owner:
                owner.consume()
                assert not owner._calls
                assert (
                    rig.runtime._pending[issued.job.request.request_id].queued.future
                    is issued.future
                )
                assert rig.runtime.budget.view(data.P).hour == 1
                assert rig.runtime.budget.view(data.P).in_flight == 1
                assert not any(type(e.record) is AiCallRecord for e in rig.journal.replay())
                assert (
                    len([e for e in rig.journal.replay() if type(e.record) is AiDispatchRecord])
                    == 1
                )
            completed.append((rig, pump))
            body_completed = True

    with pytest.raises(OSError, match="synthetic uncertain delivery") as raised:
        asyncio.run(run())
    assert body_completed
    assert len(send_errors) == 2
    assert send_errors[-1][0] is LinkVerb.CALL_CANCEL
    assert raised.value is send_errors[-1][1]
    assert raised.value.args == ("synthetic uncertain delivery",)
    ((value, pump),) = completed
    assert (value.runtime._closed, value.runtime._task, pump.done()) == (True, None, True)
    closing = value.runtime._closing_task
    assert closing is not None
    # exception() rejects unfinished or cancelled cleanup tasks.
    assert closing.exception() is raised.value
    assert not any(
        (
            value.runtime._queue,
            value.runtime._queued,
            value.runtime._pending,
            value.runtime._sessions,
            value.runtime._outbox,
        )
    )
    assert value.files._fd is None


def test_general_positive_status_cannot_replace_revoked_original_receipt(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            for signed_in in (False, True):
                rig.runtime.status(
                    rig.session,
                    ProviderStatusReport(
                        provider_id=data.P,
                        account_id=rig.account,
                        installed=True,
                        cli_version=rig.session.hello.cli_version,
                        tree_sha256=rig.session.hello.tree_sha256,
                        version_ok=True,
                        signed_in=signed_in,
                        auth_method="chatgpt" if signed_in else None,
                        reason=None if signed_in else BrainReason.NOT_SIGNED_IN,
                        observed_utc_ns=rig.clock.now_utc_ns(),
                    ),
                )
            async with _owner(rig) as owner:
                owner.consume()
                assert not rig.runtime._status_completed
                assert not owner._calls
                assert rig.runtime.budget.view(data.P).hour == 0
                assert rig.runtime.budget.view(data.P).in_flight == 0
                assert rig.channel.sent.empty()

    asyncio.run(run())


def test_close_admission_precedes_native_done_notification(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            sid = await _start(rig, rig.account)
            async with _owner(rig) as owner:
                owner.begin_close()
                await _verified(rig, owned_status_files, sid, rig.account)
                await owner.close()
                assert not owner._calls
                assert rig.runtime.budget.view(data.P).hour == 0
                assert rig.channel.sent.empty()
                assert (data.P, rig.account, data.MODEL) not in rig.runtime._canaries

    asyncio.run(run())


def test_failed_automatic_task_still_retires_genuine_owned_market_task(
    tmp_path: Path, owned_status_files: Path
) -> None:
    class Log:
        def __init__(self) -> None:
            self.events: list[tuple[str, dict[str, str | int | None]]] = []

        def emit(self, event: str, **fields: str | int | None) -> None:
            self.events.append((event, fields))

    async def run() -> None:
        async with (
            data.rig(tmp_path, owned_status_files) as rig,
            _owner(rig) as owner,
        ):
            pack_directory = tmp_path / "close-packs"
            pack_directory.mkdir(mode=0o700)
            log = Log()
            service = BrainService(
                rig.runtime,
                BrainServer(rig.runtime, path=tmp_path / "brain.sock", socket_gid=os.getegid()),
                rig.journal,
                log,
                packs=PackStore(pack_directory),
                admin=rig.admin,
                settings_file=rig.files,
                canary_owner=rig.owner,
                canary_schedule=owner,
            )
            market = make_hub()
            service.bind_market(
                market.hub,
                PackPolicy((24, 32, 48, 30, 30)),
                market.parts.clock_service.exchange_time,
            )
            events = service._events
            assert events is not None
            automatic_task = owner._task
            assert automatic_task is not None
            # Use the defining production coroutine and its real bound Hub
            # subscription/cycle. Runtime is already started by the fixture;
            # no socket, fake waiter coroutine or feed readiness is supplied.
            market_task = asyncio.create_task(service._market_events())
            service._event_task = market_task
            # Actual protected-file corruption makes the original native
            # SettingsFile.check fail in the actual automatic consumer task.
            (rig.files._path / "settings.json").write_bytes(b"{}\n")
            await asyncio.sleep(0)
            assert not market_task.done()
            with pytest.raises(SettingsRefusedError) as failed:
                await automatic_task
            original_error = failed.value
            assert automatic_task.done()
            assert automatic_task.exception() is original_error
            assert not owner._calls
            assert rig.runtime.budget.view(data.P).hour == 0
            with pytest.raises(SettingsRefusedError) as closing:
                await service.close()
            assert closing.value is original_error
            assert vars(service)["_event_task"] is None
            assert market_task.done()
            assert market_task.cancelled() or market_task.result() is None
            assert events.closed
            assert service._closed
            assert rig.runtime._closed
            assert rig.runtime._task is None
            assert owner._closed
            assert owner._task is None
            assert rig.channel.sent.empty()
            assert log.events == (
                []
                if market_task.cancelled()
                else [
                    (
                        "brain",
                        {"state": "CYCLE_SOURCE_ENDED", "provider_readiness": "UNVERIFIED"},
                    )
                ]
            )

    asyncio.run(run())


async def _observed_automatic_frame(rig: data.CodexRig) -> LinkFrame | None:
    """Observe the actual channel; no consumer call or automatic wake is injected."""
    try:
        async with asyncio.timeout(2):
            return await rig.channel.sent.get()
    except TimeoutError:
        return None


def _original_human_result(rig: data.CodexRig) -> BrainCallResult:
    """Delayed runner-result DATA for the exact original admitted HUMAN job."""
    job = rig.owner._calls[data.P].job
    text = canonical_bytes({"ok": True, "echo": job.probe_echo}).decode("ascii")
    return old.call_result(
        request_id=job.request.request_id,
        provider_id=job.provider_id,
        account_id=job.request.account_id,
        model=job.request.model_id,
        model_reported=job.request.model_id,
        cli_version=rig.session.hello.cli_version,
        output_json=text,
        output_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        started_utc_ns=rig.clock.now_utc_ns(),
        received_utc_ns=rig.clock.now_utc_ns(),
        latency_ms=0,
    )


def _retired_call_accounting(rig: data.CodexRig, *, dispatches: int, calls: int) -> None:
    entries = rig.journal.replay()
    debits = [e for e in entries if type(e.record) is AiDispatchRecord]
    invocations = [e for e in entries if type(e.record) is AiInvocationRecord]
    results = [e for e in entries if type(e.record) is AiCallRecord]
    assert len(debits) == dispatches
    assert len(invocations) == dispatches
    assert len(results) == calls
    assert {
        e.record.context.dispatch_record_hash
        for e in invocations
        if type(e.record) is AiInvocationRecord
    } == {e.record_hash for e in debits}
    assert rig.runtime.budget.view(data.P).hour == dispatches
    assert rig.runtime.budget.view(data.P).in_flight == 0
    assert not rig.runtime._pending
    assert not rig.runtime._queued
    assert not rig.runtime._queue
    assert rig.channel.sent.empty()


async def _paced_human_job(rig: data.CodexRig) -> _Issued:
    first = rig.admin.handle(data.canary_request(rig))
    assert type(first) is aw.AdminStateV2
    async with asyncio.timeout(2):
        warmup = await rig.channel.sent.get()
    warmup_issued = rig.owner._calls[data.P]
    receipt = rig.runtime.receive(rig.session, data.answer(rig, warmup))
    assert receipt is warmup_issued.future.result()
    pacing = rig.admin.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="human-real-pacing-before-automatic-DATA",
            verb=AdminVerb.CYCLE_SET,
            device_id="synthetic-human-device",
            provider_id=None,
            if_settings_sha256=rig.files.current_digest,
            changes=(aw.SettingChangeV2(key=MIN_GAP_KEYS[data.P].name, value=1),),
        )
    )
    assert type(pacing) is aw.AdminStateV2
    assert pacing.state == "APPLIED"
    second = rig.admin.handle(data.canary_request(rig))
    assert type(second) is aw.AdminStateV2
    issued = rig.owner._calls[data.P]
    await asyncio.sleep(0)
    queued = next(row[3] for row in rig.runtime._queue)
    assert queued.future is issued.future
    assert queued.retry_utc_ns > rig.clock.now_utc_ns()
    assert issued.job.request.request_id in rig.runtime._queued
    assert issued.job.request.request_id not in rig.runtime._pending
    return issued


def test_actual_paced_human_queue_retirement_resumes_unattempted_signin_source(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            issued = await _paced_human_job(rig)
            async with _owner(rig) as owner:
                await asyncio.sleep(0)
                assert not owner._calls
                assert not owner._seen
                assert not issued.future.done()
                assert rig.runtime.budget.view(data.P).hour == 1
                assert rig.runtime.budget.view(data.P).in_flight == 0
                gap = rig.runtime.settings.budget(data.P).min_gap_s * NS_PER_S + 1
                rig.clock.advance_ns(gap)
                rig.runtime.wake()  # Native clock notification; no automatic Event injection.
                async with asyncio.timeout(2):
                    human_frame = await rig.channel.sent.get()
                assert type(human_frame.body) is BrainInvocationV1
                assert human_frame.body.request.request_id == issued.job.request.request_id
                assert (
                    rig.runtime._pending[issued.job.request.request_id].queued.future
                    is issued.future
                )
                rig.clock.advance_ns(gap)
                original_result = data.answer(rig, human_frame)
                completed = rig.runtime.receive(rig.session, original_result)
                assert completed is not None
                assert completed is issued.future.result()
                assert completed.result == original_result
                assert issued.job.request.request_id not in rig.runtime._pending
                assert rig.runtime.budget.view(data.P).hour == 2
                assert rig.runtime.budget.view(data.P).in_flight == 0
                automatic = await _observed_automatic_frame(rig)
                if automatic is not None:
                    result = rig.runtime.receive(rig.session, _answer(rig, owner, automatic))
                    assert result is owner._calls[data.P].future.result()
                observed = int(automatic is not None)
                _retired_call_accounting(rig, dispatches=2 + observed, calls=2 + observed)
                assert owner._task is not None
                assert not owner._task.done()
                assert issued.future.result() is completed
                # Both original HUMAN calls and any real automatic call are
                # fully accounted before this final resumption oracle.
                assert automatic is not None
                assert owner._calls[data.P].job.request.request_id != issued.job.request.request_id

    asyncio.run(run())


def test_actual_uncertain_pending_expiry_resumes_unattempted_signin_source(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            rig.channel.fail = True
            accepted = rig.admin.handle(data.canary_request(rig))
            assert type(accepted) is aw.AdminStateV2
            issued = rig.owner._calls[data.P]
            with pytest.raises(RuntimeRefusedError, match="DELIVERY_UNCERTAIN") as failed:
                async with asyncio.timeout(2):
                    await asyncio.shield(issued.future)
            original_error = failed.value
            rig.channel.fail = False
            async with _owner(rig) as owner:
                await asyncio.sleep(0)
                assert not owner._calls
                assert not owner._seen
                assert issued.future.done()
                assert not issued.future.cancelled()
                assert issued.future.exception() is original_error
                pending = rig.runtime._pending[issued.job.request.request_id]
                assert pending.queued.future is issued.future
                assert rig.runtime.budget.view(data.P).hour == 1
                assert rig.runtime.budget.view(data.P).in_flight == 1
                rig.clock.advance_ns(pending.debit.deadline_utc_ns - rig.clock.now_utc_ns() + 1)
                rig.runtime.wake()  # The original runtime pump performs its actual _expire.
                await asyncio.sleep(0)
                assert issued.job.request.request_id not in rig.runtime._pending
                assert issued.job.request.request_id not in rig.runtime._queued
                assert issued.future.exception() is original_error
                assert rig.runtime.budget.view(data.P).hour == 1
                assert rig.runtime.budget.view(data.P).in_flight == 0
                assert not any(type(e.record) is AiCallRecord for e in rig.journal.replay())
                automatic = await _observed_automatic_frame(rig)
                if automatic is not None:
                    result = rig.runtime.receive(rig.session, _answer(rig, owner, automatic))
                    assert result is owner._calls[data.P].future.result()
                observed = int(automatic is not None)
                _retired_call_accounting(rig, dispatches=1 + observed, calls=observed)
                assert issued.future.exception() is original_error
                assert owner._task is not None
                assert not owner._task.done()
                # Expiry retires original runtime ownership, without inventing
                # an original result, refund or process/slot cleanup receipt.
                assert automatic is not None
                assert owner._calls[data.P].job.request.request_id != issued.job.request.request_id

    asyncio.run(run())


def test_actual_late_result_retires_uncertain_debt_and_resumes_unattempted_source(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            rig.channel.fail = True
            accepted = rig.admin.handle(data.canary_request(rig))
            assert type(accepted) is aw.AdminStateV2
            issued = rig.owner._calls[data.P]
            with pytest.raises(RuntimeRefusedError, match="DELIVERY_UNCERTAIN") as failed:
                async with asyncio.timeout(2):
                    await asyncio.shield(issued.future)
            original_error = failed.value
            rig.channel.fail = False
            async with _owner(rig) as owner:
                await asyncio.sleep(0)
                assert not owner._calls
                assert not owner._seen
                assert (
                    rig.runtime._pending[issued.job.request.request_id].queued.future
                    is issued.future
                )
                assert rig.runtime.budget.view(data.P).hour == 1
                assert rig.runtime.budget.view(data.P).in_flight == 1
                original_result = _original_human_result(rig)
                completed = rig.runtime.receive(rig.session, original_result)
                assert completed is not None
                assert completed.result == original_result
                assert issued.future.done()
                assert not issued.future.cancelled()
                assert issued.future.exception() is original_error
                assert issued.job.request.request_id not in rig.runtime._pending
                assert rig.runtime.budget.view(data.P).hour == 1
                assert rig.runtime.budget.view(data.P).in_flight == 0
                original_calls = [
                    e.record for e in rig.journal.replay() if type(e.record) is AiCallRecord
                ]
                assert len(original_calls) == 1
                assert original_calls[0].result == original_result
                automatic = await _observed_automatic_frame(rig)
                if automatic is not None:
                    result = rig.runtime.receive(rig.session, _answer(rig, owner, automatic))
                    assert result is owner._calls[data.P].future.result()
                observed = int(automatic is not None)
                _retired_call_accounting(rig, dispatches=1 + observed, calls=1 + observed)
                assert issued.future.exception() is original_error
                assert owner._task is not None
                assert not owner._task.done()
                # The actual late original result/debit and unchanged failed
                # Future are retained before checking the preserved source.
                assert automatic is not None
                assert owner._calls[data.P].job.request.request_id != issued.job.request.request_id

    asyncio.run(run())


class _HeldInvocationChannel(runtime_data.Channel):
    """Transport-delay DATA only; actual Core publication precedes this send."""

    def __init__(self, journal: BrainJournal) -> None:
        super().__init__(journal)
        self.hold_next = False
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.held: LinkFrame | None = None

    async def send(self, frame: LinkFrame) -> None:
        if self.hold_next and frame.verb is LinkVerb.CALL_INVOKE:
            self.hold_next = False
            self.held = frame
            self.entered.set()
            await self.release.wait()
        await super().send(frame)


@asynccontextmanager
async def _two_provider_queue_rig(
    tmp_path: Path, root: Path
) -> AsyncIterator[tuple[data.CodexRig, status_data.CompletedData, _HeldInvocationChannel]]:
    """Two real Core owner paths over explicit Codex/Claude installation/peer DATA."""
    clock = ManualClock(old.AT_NS)
    journal_dir, settings_dir = tmp_path / "queue-journal", tmp_path / "queue-settings"
    journal_dir.mkdir(mode=0o700)
    settings_dir.mkdir(mode=0o700)
    providers = ((data.P, data.MODEL), (ProviderId.CLAUDE_CLI, "sonnet"))
    rows = [row(AI_MAX_CONCURRENT_CALLS, "2", actor=HUMAN)]
    for provider, model in providers:
        rows.extend(
            (
                row(MODEL_KEYS[provider, "forecaster"], json.dumps(model), actor=HUMAN),
                row(MIN_GAP_KEYS[provider], "0", actor=HUMAN),
                row(RAMP_KEYS[provider], "false", actor=HUMAN),
            )
        )
    base = build_settings(valid_bootstrap(), rows)
    policy, models = snapshot(base)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {
                data.P: replace(CODEX_SPEC, tree_sha256=data.TREE),
                ProviderId.CLAUDE_CLI: replace(CLAUDE_SPEC, tree_sha256=runtime_data.TREE),
            },
            models,
            prompt_guard=looks_like_secret,
            charter_hash=None,
        )
        contexts = AccountContextPublisher(journal, clock, status_data._IdentityData())
        runtime.bind_login_contexts(contexts)
        runtime.bind_status_contexts(contexts)
        producer = CoreInvocationProducer(journal, clock, publisher=contexts)
        runtime.bind_invocations(producer)
        files = SettingsFile(settings_dir, journal, base)
        controller = BrainAdmin(base, runtime, files, contexts=contexts)
        human = HumanCanaryOwner(runtime, files, contexts, producer)
        controller.bind_canary(human)
        target_channel, other_channel = (
            runtime_data.Channel(journal),
            _HeldInvocationChannel(journal),
        )
        try:
            session, account = await data._connect(
                runtime, controller, files, contexts, target_channel, root, model_set=True
            )
            other = await status_data.StatusOwnerData(runtime, root, contexts, controller).connect(
                other_channel
            )
            await runtime.start()
            human.start()
            yield (
                data.CodexRig(
                    clock,
                    journal,
                    runtime,
                    files,
                    controller,
                    contexts,
                    producer,
                    human,
                    target_channel,
                    account,
                    session,
                ),
                other,
                other_channel,
            )
        finally:
            other_channel.release.set()
            human.close()
            try:
                await runtime.close()
            finally:
                files.close()


def _two_provider_answer(rig: data.CodexRig, issued: _Issued, session: Session) -> BrainCallResult:
    job = issued.job
    text = canonical_bytes({"ok": True, "echo": job.probe_echo}).decode("ascii")
    return old.call_result(
        request_id=job.request.request_id,
        provider_id=job.provider_id,
        account_id=job.request.account_id,
        model=job.request.model_id,
        model_reported=job.request.model_id,
        cli_version=session.hello.cli_version,
        output_json=text,
        output_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        started_utc_ns=rig.clock.now_utc_ns(),
        received_utc_ns=rig.clock.now_utc_ns(),
        latency_ms=0,
    )


async def _other_probe_before_hidden_queue(
    rig: data.CodexRig,
    owner: AutomaticCanaryOwner,
    other: status_data.CompletedData,
    channel: _HeldInvocationChannel,
) -> None:
    async with asyncio.timeout(2):
        frame = await channel.sent.get()
    assert type(frame.body) is BrainInvocationV1
    assert frame.body.context.provider_id is ProviderId.CLAUDE_CLI
    issued = owner._calls[ProviderId.CLAUDE_CLI]
    result = rig.runtime.receive(other.session, _two_provider_answer(rig, issued, other.session))
    assert result is issued.future.result()
    await asyncio.sleep(0)
    assert ProviderId.CLAUDE_CLI in owner._seen
    assert data.P not in owner._seen
    assert data.P not in owner._calls


async def _hold_other_human_send(rig: data.CodexRig, channel: _HeldInvocationChannel) -> _Issued:
    rig.clock.advance_ns(1)  # Target's original deadline sorts before the other provider's.
    channel.hold_next = True
    accepted = rig.admin.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="human-claude-blocked-original-send-DATA",
            verb=AdminVerb.TEST,
            device_id="synthetic-human-device",
            provider_id=ProviderId.CLAUDE_CLI,
            if_settings_sha256=rig.files.current_digest,
            changes=(),
        )
    )
    assert type(accepted) is aw.AdminStateV2
    assert accepted.state == "APPLIED"
    async with asyncio.timeout(2):
        await channel.entered.wait()
    return rig.owner._calls[ProviderId.CLAUDE_CLI]


def _published_hidden_queue_snapshot(
    rig: data.CodexRig, target: _Issued, other: _Issued, channel: _HeldInvocationChannel
) -> None:
    assert target.job.request.request_id in rig.runtime._queued
    queued = [row[3] for row in rig.runtime._queue if row[2] == target.job.request.request_id]
    assert len(queued) == 1
    assert queued[0].future is target.future
    assert target.job.request.request_id not in rig.runtime._pending
    assert rig.runtime._pending[other.job.request.request_id].queued.future is other.future
    assert not other.future.done()
    assert channel.held is not None
    assert type(channel.held.body) is BrainInvocationV1
    context = channel.held.body.context
    assert context.provider_id is ProviderId.CLAUDE_CLI
    assert any(
        type(e.record) is AiInvocationRecord and e.record.context == context
        for e in rig.journal.replay()
    )
    assert rig.runtime.budget.view(data.P).hour == 1
    assert rig.runtime.budget.view(data.P).in_flight == 0
    assert rig.runtime.budget.view(ProviderId.CLAUDE_CLI).hour == 2
    assert rig.runtime.budget.view(ProviderId.CLAUDE_CLI).in_flight == 1


async def _finish_two_provider_original_work(
    rig: data.CodexRig,
    owner: AutomaticCanaryOwner,
    other: status_data.CompletedData,
    channel: _HeldInvocationChannel,
) -> None:
    issued = rig.owner._calls[ProviderId.CLAUDE_CLI]
    channel.release.set()  # Release actual transport DATA, never the automatic Event.
    async with asyncio.timeout(2):
        frame = await channel.sent.get()
    assert frame is channel.held
    receipt = rig.runtime.receive(other.session, _two_provider_answer(rig, issued, other.session))
    assert receipt is issued.future.result()
    rig.clock.advance_ns(rig.runtime.settings.budget(data.P).min_gap_s * NS_PER_S + 1)
    rig.runtime.wake()  # Actual clock advance lets the original native sweep retire its row.
    async with asyncio.timeout(2):
        automatic = await rig.channel.sent.get()
    assert type(automatic.body) is BrainInvocationV1
    assert automatic.body.context.provider_id is data.P
    current = owner._calls[data.P]
    completed = rig.runtime.receive(rig.session, _two_provider_answer(rig, current, rig.session))
    assert completed is current.future.result()


def _two_provider_final_accounting(rig: data.CodexRig, cancelled: _Issued) -> None:
    entries = rig.journal.replay()
    debits = [e for e in entries if type(e.record) is AiDispatchRecord]
    calls = [e for e in entries if type(e.record) is AiCallRecord]
    invocations = [e for e in entries if type(e.record) is AiInvocationRecord]
    assert len(debits) == len(calls) == len(invocations) == 4
    assert all(
        e.record.request_id != cancelled.job.request.request_id
        for e in debits
        if type(e.record) is AiDispatchRecord
    )
    assert {
        e.record.context.dispatch_record_hash
        for e in invocations
        if type(e.record) is AiInvocationRecord
    } == {e.record_hash for e in debits}
    for provider in (data.P, ProviderId.CLAUDE_CLI):
        assert rig.runtime.budget.view(provider).hour == 2
        assert rig.runtime.budget.view(provider).in_flight == 0
    assert cancelled.future.cancelled()
    assert not rig.runtime._pending
    assert not rig.runtime._queued
    assert not rig.runtime._queue


def test_hidden_native_retained_human_queue_still_blocks_unattempted_source(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with _two_provider_queue_rig(tmp_path, owned_status_files) as (rig, other, channel):
            target = await _paced_human_job(rig)
            async with _owner(rig) as owner:
                await _other_probe_before_hidden_queue(rig, owner, other, channel)
                assert target.future in owner._watching
                issued_other = await _hold_other_human_send(rig, channel)
                _published_hidden_queue_snapshot(rig, target, issued_other, channel)
                assert not target.future.done()
                assert target.future.cancel()
                # Only the actual original Future callback wakes the native
                # automatic pump. Cancellation leaves original _queued owned.
                await asyncio.sleep(0)
                await asyncio.sleep(0)
                admitted_while_hidden = data.P in owner._calls
                seen_while_hidden = data.P in owner._seen
                _published_hidden_queue_snapshot(rig, target, issued_other, channel)
                assert target.future.cancelled()
                await _finish_two_provider_original_work(rig, owner, other, channel)
                _two_provider_final_accounting(rig, target)
                assert rig.channel.sent.empty()
                assert channel.sent.empty()
                assert owner._task is not None
                assert not owner._task.done()
                # Every original/automatic call and the actual cancelled-row
                # retirement is complete before either captured final oracle.
                assert not admitted_while_hidden
                assert not seen_while_hidden

    asyncio.run(run())


def test_brain_canary_schedule_pins_its_subject_constants() -> None:
    assert NS_PER_S == 1000000000
    assert ProviderId.CLAUDE_CLI.value == "claude_cli"
