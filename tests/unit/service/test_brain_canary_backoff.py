"""Real Core owners, native STATUS/journal/publisher; Codex/UID/clock inputs are DATA.

The deterministic waiter controls time only. It supplies no native currentness,
receipt, Ready flag, verdict, process retirement or budget permission.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import pytest

from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.service import canary_status_fixture as data
from tests.unit.service import test_brain_canary_schedule as original
from tests.unit.service import test_brain_current_status as startup
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Existing protected-file DATA; no global defaults changed.
)
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.budget import BudgetRefusedError
from trader.agent.brain.canary_history import CanaryHistory
from trader.agent.brain.canary_schedule_history import CanaryScheduleHistory, ScheduledCanary
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.config.brain_keys import AI_MAX_CONCURRENT_CALLS, MIN_GAP_KEYS, MODEL_KEYS, RAMP_KEYS
from trader.config.settings import build_settings
from trader.sys.service.brain_canary import HumanCanaryOwner
from trader.sys.service.brain_canary_schedule import AutomaticCanaryOwner, _signin_source
from trader_domain import brain_adminwire as aw
from trader_domain.brain_canary_schedule import (
    IDLE_NS,
    CanaryTrigger,
    backoff_ns,
    scheduled_canary_scope_id_of,
)
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    AiInvocationRecord,
    BrainAdminRecord,
    CanaryVerdict,
    CanaryVerdictRecordV1,
    CheckStatus,
)
from trader_domain.brain_wire import (
    BrainInvocationV1,
    BrainReason,
    CallOutcome,
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.agent.brain.canary_history import CanaryFact
    from trader.config.settings import Settings


class TimeDataWaiter:
    """One deterministic timeout gate. Actual native notifications still enter the owner.

    A timed wait is released explicitly by the test's ManualClock advancement;
    this does not set the automatic Event or impersonate native retirement.
    """

    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.delays: list[int] = []
        self.gate = asyncio.Event()

    async def __call__(self, event: asyncio.Event, delay: int | None) -> None:
        if event.is_set():
            return
        if delay is None:
            await event.wait()
        else:
            self.delays.append(delay)
            await self.gate.wait()
            self.gate.clear()

    def advance(self, duration: int) -> None:
        self.clock.advance_ns(duration)
        self.gate.set()


async def settled() -> None:
    for _ in range(8):
        await asyncio.sleep(0.001)


@asynccontextmanager
async def automatic(
    rig: data.CodexRig,
) -> AsyncIterator[tuple[AutomaticCanaryOwner, TimeDataWaiter]]:
    waiter = TimeDataWaiter(rig.clock)
    owner = AutomaticCanaryOwner(rig.owner, waiter=waiter)
    rig.admin.bind_canary_event(owner.event)
    owner.start()
    try:
        yield owner, waiter
    finally:
        owner.begin_close()
        waiter.gate.set()
        await owner.close()


async def frame(rig: data.CodexRig) -> LinkFrame:
    async with asyncio.timeout(2):
        result = await rig.channel.sent.get()
    assert type(result.body) is BrainInvocationV1
    assert result.body.context.runner_uid == 1133
    return result


async def complete(
    rig: data.CodexRig,
    owner: AutomaticCanaryOwner,
    sent: LinkFrame,
    *,
    correct: bool = True,
    reason: BrainReason | None = None,
    quota_until: int | None = None,
) -> None:
    answer = original._answer(rig, owner, sent, correct=correct)
    if reason is not None:
        answer = type(answer).model_validate(
            {
                **answer.model_dump(mode="python"),
                "outcome": CallOutcome.ABSTAIN,
                "reason": reason,
                "quota_until_utc_ns": quota_until,
                "output_json": None,
                "output_sha256": None,
            },
            strict=True,
        )
    issued = owner._calls[data.P]
    receipt = rig.runtime.receive(rig.session, answer)
    assert receipt is await issued.future
    assert receipt is not None
    assert receipt.result == answer
    assert receipt.parsed is None
    assert issued.job.request.request_id not in rig.runtime._pending
    assert rig.runtime.budget.view(data.P).in_flight == 0
    await settled()


def accounting(rig: data.CodexRig, count: int) -> None:
    entries = rig.journal.replay()
    assert len([e for e in entries if type(e.record) is AiDispatchRecord]) == count
    assert len([e for e in entries if type(e.record) is AiInvocationRecord]) == count
    assert len([e for e in entries if type(e.record) is AiCallRecord]) == count
    assert len([e for e in entries if type(e.record) is CanaryVerdictRecordV1]) == count
    assert all(
        e.record.check is CheckStatus.NOT_CHECKED for e in entries if type(e.record) is AiCallRecord
    )
    assert not rig.runtime._pending
    assert not rig.runtime._queued


def test_actual_wrong_echo_uses_each_backoff_step_and_current_native_success_resets(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig, automatic(rig) as (owner, waiter):
            first = await frame(rig)
            await complete(rig, owner, first, correct=False)
            for failures in range(1, 8):
                due = CanaryScheduleHistory(rig.journal).backoff(data.P)
                assert due is not None
                assert due.trigger is CanaryTrigger.BACKOFF
                assert due.due_utc_ns - rig.clock.now_utc_ns() == backoff_ns(failures)
                waiter.advance(backoff_ns(failures) - 1)
                await settled()
                assert rig.channel.sent.empty()
                waiter.advance(1)
                sent = await frame(rig)
                assert type(sent.body) is BrainInvocationV1
                assert sent.body.request.cycle_id == due.scope_id
                assert sent.body.request.account_id == rig.account
                await complete(rig, owner, sent, correct=failures == 7)
            accounting(rig, 8)
            assert CanaryScheduleHistory(rig.journal).backoff(data.P) is None
            assert rig.channel.sent.empty()
            assert waiter.delays
            assert (data.P, rig.account, data.MODEL) in rig.runtime._canaries
            waiter.advance(IDLE_NS)
            await complete(rig, owner, await frame(rig), correct=False)
            after_reset = CanaryScheduleHistory(rig.journal).backoff(data.P)
            assert after_reset is not None
            assert after_reset.due_utc_ns - rig.clock.now_utc_ns() == backoff_ns(1)
            # A genuine accepted HUMAN result may reset this extant chain.
            applied = rig.admin.handle(data.canary_request(rig))
            assert type(applied) is aw.AdminStateV2
            human = await frame(rig)
            answer = data.answer(rig, human)
            assert rig.runtime.receive(rig.session, answer) is await rig.owner._calls[data.P].future
            await settled()
            # The fixture's timer gate releases time only, never a native event.
            waiter.advance(0)
            await settled()
            assert CanaryScheduleHistory(rig.journal).backoff(data.P) is None
            assert rig.runtime.budget.view(data.P).in_flight == 0

    asyncio.run(run())


@pytest.mark.parametrize("known", [False, True])
def test_original_quota_parking_never_calls_early_and_known_expiry_coalesces_with_backoff(
    tmp_path: Path, owned_status_files: Path, known: bool
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig, automatic(rig) as (owner, waiter):
            first = await frame(rig)
            until = rig.clock.now_utc_ns() + 3600 * NS_PER_S if known else None
            await complete(rig, owner, first, reason=BrainReason.QUOTA_EXHAUSTED, quota_until=until)
            waiter.advance(15 * 60 * NS_PER_S)
            await settled()
            assert rig.channel.sent.empty()
            assert rig.runtime.budget.view(data.P).in_flight == 0
            if known:
                assert until is not None
                waiter.advance(until - rig.clock.now_utc_ns() - 1)
                await settled()
                assert rig.channel.sent.empty()
                waiter.advance(1)
                second = await frame(rig)
                await complete(rig, owner, second)
                accounting(rig, 2)
                assert CanaryScheduleHistory(rig.journal).quota(data.P, rig.account) is None
            else:
                for _ in range(24):
                    waiter.advance(3600 * NS_PER_S)
                    await settled()
                accounting(rig, 1)
            assert rig.channel.sent.empty()
            current = AccountBook.of(rig.journal).current(data.P, rig.clock.now_utc_ns())
            assert current is not None
            assert current.account_id == rig.account

    asyncio.run(run())


def test_actual_idle_24h_boundary_runs_once_without_catchup_or_cached_status_restore(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig, automatic(rig) as (owner, waiter):
            await complete(rig, owner, await frame(rig))
            waiter.advance(IDLE_NS - 1)
            await settled()
            assert rig.channel.sent.empty()
            waiter.advance(1)
            await complete(rig, owner, await frame(rig))
            accounting(rig, 2)
            waiter.advance(5 * IDLE_NS)
            await complete(rig, owner, await frame(rig))
            accounting(rig, 3)
            assert rig.channel.sent.empty()
            assert len(CanaryHistory(rig.journal).snapshot()) == 3
            assert CanaryHistory(rig.journal).snapshot()[-1].source is None
            rig.runtime.status(
                rig.session,
                ProviderStatusReport(
                    provider_id=data.P,
                    account_id=rig.account,
                    installed=True,
                    cli_version=rig.session.hello.cli_version,
                    tree_sha256=rig.session.hello.tree_sha256,
                    version_ok=True,
                    signed_in=False,
                    auth_method=None,
                    reason=BrainReason.NOT_SIGNED_IN,
                    observed_utc_ns=rig.clock.now_utc_ns(),
                ),
            )
            waiter.advance(IDLE_NS)
            await settled()
            accounting(rig, 3)
            assert rig.channel.sent.empty()
            assert not rig.runtime._canaries

    asyncio.run(run())


def test_actual_uncertain_original_debt_expires_before_delayed_unknown_step_without_refund(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            rig.channel.fail = True
            async with automatic(rig) as (owner, waiter):
                await settled()
                issued = owner._calls[data.P]
                with pytest.raises(
                    RuntimeRefusedError, match="DELIVERY_UNCERTAIN"
                ) as original_error:
                    await asyncio.shield(issued.future)
                request = issued.job.request
                assert request.request_id in rig.runtime._pending
                assert rig.runtime.budget.view(data.P).hour == 1
                assert rig.runtime.budget.view(data.P).in_flight == 1
                assert not CanaryHistory(rig.journal).snapshot()
                rig.channel.fail = False
                rig.clock.advance_ns(request.deadline_utc_ns - rig.clock.now_utc_ns() + 1)
                rig.runtime.wake()
                await settled()
                assert request.request_id not in rig.runtime._pending
                assert issued.future.exception() is original_error.value
                assert rig.channel.sent.empty()
                source = CanaryScheduleHistory(rig.journal).backoff(data.P)
                assert source is not None
                waiter.advance(source.due_utc_ns - rig.clock.now_utc_ns())
                await complete(rig, owner, await frame(rig))
                assert (
                    len([e for e in rig.journal.replay() if type(e.record) is AiDispatchRecord])
                    == 2
                )
                assert len([e for e in rig.journal.replay() if type(e.record) is AiCallRecord]) == 1
                assert len(CanaryHistory(rig.journal).snapshot()) == 1
                assert rig.runtime.budget.view(data.P).hour == 2
                assert rig.runtime.budget.view(data.P).in_flight == 0
                assert issued.future.exception() is original_error.value

    asyncio.run(run())


def test_actual_budget_due_beyond_request_lifetime_preserves_unpaid_original_source(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def paced_base(*, model_set: bool) -> Settings:
        # Explicit HUMAN settings input DATA before original owner construction;
        # BrainAdmin.ROLES_SET does not own budget keys and is not widened here.
        rows = [
            row(MIN_GAP_KEYS[data.P], "3600", actor=HUMAN),
            row(RAMP_KEYS[data.P], "false", actor=HUMAN),
        ]
        if model_set:
            rows.append(row(MODEL_KEYS[data.P, "forecaster"], json.dumps(data.MODEL), actor=HUMAN))
        return build_settings(valid_bootstrap(), rows)

    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            human = rig.admin.handle(data.canary_request(rig))
            assert type(human) is aw.AdminStateV2
            sent = await frame(rig)
            assert (
                rig.runtime.receive(rig.session, data.answer(rig, sent))
                is await rig.owner._calls[data.P].future
            )
            async with automatic(rig) as (owner, waiter):
                await settled()
                assert not owner._calls
                assert rig.channel.sent.empty()
                assert rig.runtime.budget.view(data.P).hour == 1
                waiter.advance(3600 * NS_PER_S)
                await complete(rig, owner, await frame(rig))
                accounting(rig, 2)
                assert owner._calls[data.P].job.request.deadline_utc_ns > rig.clock.now_utc_ns()

    with monkeypatch.context() as scoped_input:
        scoped_input.setattr(data, "_base", paced_base)
        asyncio.run(run())


def test_unknown_future_receipt_family_is_data_rejected_before_legacy_sid_access(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            key = data.P, rig.account
            saved = rig.runtime._status_completed[key]
            rig.runtime._status_completed[key] = object()  # type: ignore[assignment]
            async with automatic(rig) as (owner, _waiter):
                try:
                    await settled()
                    assert owner._task is not None
                    assert not owner._task.done()
                    assert not owner._calls
                    assert rig.channel.sent.empty()
                finally:
                    rig.runtime._status_completed[key] = saved
                # Actual durable HUMAN settings publication wakes the same owner.
                reply = rig.admin.handle(
                    aw.AdminWriteV2(
                        v=2,
                        request_id="restored-old-status-settings-DATA",
                        verb=AdminVerb.CYCLE_SET,
                        device_id="synthetic-human-device",
                        provider_id=None,
                        if_settings_sha256=rig.files.current_digest,
                        changes=(
                            aw.SettingChangeV2(
                                key=AI_MAX_CONCURRENT_CALLS.name,
                                value=1 if rig.runtime.settings.max_concurrent_calls != 1 else 2,
                            ),
                        ),
                    )
                )
                assert type(reply) is aw.AdminStateV2
                await complete(rig, owner, await frame(rig))
                accounting(rig, 1)
                assert (data.P, rig.account, data.MODEL) in rig.runtime._canaries

    asyncio.run(run())


@pytest.mark.parametrize("storm", ["cli_error", "unknown_quota", "signin_needed", "flapping"])
def test_one_provider_24h_failure_storm_has_bounded_steps_and_native_accounting(
    tmp_path: Path, owned_status_files: Path, storm: str
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig, automatic(rig) as (owner, waiter):
            started = rig.clock.now_utc_ns()
            count = 0
            delays = []
            while rig.clock.now_utc_ns() - started < IDLE_NS:
                sent = await frame(rig)
                reason = {
                    "cli_error": BrainReason.CLI_ERROR,
                    "unknown_quota": BrainReason.QUOTA_EXHAUSTED,
                    "signin_needed": BrainReason.NOT_SIGNED_IN,
                    "flapping": BrainReason.CLI_ERROR if count % 2 == 0 else None,
                }[storm]
                await complete(rig, owner, sent, reason=reason)
                count += 1
                candidate = CanaryScheduleHistory(rig.journal).backoff(data.P)
                if storm == "unknown_quota":
                    waiter.advance(IDLE_NS)
                    await settled()
                    break
                if candidate is None:
                    waiter.advance(started + IDLE_NS - rig.clock.now_utc_ns())
                    await settled()
                    break
                duration = candidate.due_utc_ns - rig.clock.now_utc_ns()
                delays.append(duration)
                if rig.clock.now_utc_ns() + duration >= started + IDLE_NS:
                    waiter.advance(started + IDLE_NS - rig.clock.now_utc_ns())
                    await settled()
                    break
                waiter.advance(duration)
            accounting(rig, count)
            assert count <= 10
            assert delays == sorted(delays)
            assert rig.runtime.budget.view(data.P).in_flight == 0
            assert len(rig.runtime._signins) == 1
            current = AccountBook.of(rig.journal).current(data.P, rig.clock.now_utc_ns())
            assert current is not None
            assert current.account_id == rig.account
            assert (
                len([e for e in rig.journal.replay() if type(e.record) is AiDispatchRecord])
                == count
            )
            assert (
                len([e for e in rig.journal.replay() if type(e.record) is CanaryVerdictRecordV1])
                == count
            )
            assert all(
                e.record.verdict in {CanaryVerdict.ACCEPTED_CURRENT, CanaryVerdict.REJECTED}
                for e in rig.journal.replay()
                if type(e.record) is CanaryVerdictRecordV1
            )

    asyncio.run(run())


def test_fresh_genuine_signin_preserves_admitted_automatic_delay_and_original_account(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with (
            data.rig(tmp_path, owned_status_files) as rig,
            automatic(rig) as (owner, waiter),
        ):
            await complete(rig, owner, await frame(rig), correct=False)
            prior = CanaryScheduleHistory(rig.journal).backoff(data.P)
            assert prior is not None
            sid = await original._start(rig, rig.account)
            await original._verified(rig, owned_status_files, sid, rig.account)
            waiter.advance(backoff_ns(1) - 1)
            await settled()
            assert rig.channel.sent.empty()
            waiter.advance(1)
            admitted = await frame(rig)
            assert type(admitted.body) is BrainInvocationV1
            assert admitted.body.request.cycle_id == prior.scope_id
            assert admitted.body.request.account_id == rig.account
            await complete(rig, owner, admitted)
            accounting(rig, 2)
            assert CanaryScheduleHistory(rig.journal).backoff(data.P) is None
            # The runtime retains one live provider view; the journal retains both starts.
            entries = rig.journal.replay()
            starts = [
                entry
                for entry in entries
                if type(entry.record) is BrainAdminRecord
                and entry.record.verb is AdminVerb.SIGNIN_START
                and (entry.record.provider_id, entry.record.account_id) == (data.P, rig.account)
            ]
            assert len(starts) == 2
            assert len({entry.record_hash for entry in starts}) == 2
            assert all(
                type(entry.record) is BrainAdminRecord and entry.record.actor == "HUMAN"
                for entry in starts
            )
            assert CanaryScheduleHistory(rig.journal).attempts[0].source == starts[0]
            assert _signin_source(entries, data.P, rig.account, sid) == starts[1]

    asyncio.run(run())


@pytest.mark.parametrize("blocked", ["revoked_status", "human_disabled"])
def test_due_timer_revalidates_actual_revocation_or_human_disable_without_new_debit(
    tmp_path: Path, owned_status_files: Path, blocked: str
) -> None:
    async def run() -> None:
        async with (
            data.rig(tmp_path, owned_status_files) as rig,
            automatic(rig) as (owner, waiter),
        ):
            await complete(rig, owner, await frame(rig), correct=False)
            if blocked == "revoked_status":
                rig.runtime.status(
                    rig.session,
                    ProviderStatusReport(
                        provider_id=data.P,
                        account_id=rig.account,
                        installed=True,
                        cli_version=rig.session.hello.cli_version,
                        tree_sha256=rig.session.hello.tree_sha256,
                        version_ok=True,
                        signed_in=False,
                        auth_method=None,
                        reason=BrainReason.NOT_SIGNED_IN,
                        observed_utc_ns=rig.clock.now_utc_ns(),
                    ),
                )
            else:
                reply = rig.admin.handle(
                    aw.AdminWriteV2(
                        v=2,
                        request_id="disable-before-real-timer-HUMAN-DATA",
                        verb=AdminVerb.PROVIDER_DISABLE,
                        device_id="synthetic-human-device",
                        provider_id=data.P,
                        if_settings_sha256=rig.files.current_digest,
                        changes=(),
                    )
                )
                assert type(reply) is aw.AdminStateV2
            waiter.advance(backoff_ns(1))
            await settled()
            accounting(rig, 1)
            assert rig.channel.sent.empty()
            assert not rig.runtime._canaries
            assert owner._task is not None
            assert not owner._task.done()

    asyncio.run(run())


def test_owned_timer_close_stops_admission_without_cancelling_or_refunding_original_call(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with (
            data.rig(tmp_path, owned_status_files) as rig,
            automatic(rig) as (owner, waiter),
        ):
            await complete(rig, owner, await frame(rig), correct=False)
            original_issued = owner._calls[data.P]
            result = original_issued.future.result()
            owner.begin_close()
            waiter.gate.set()
            await owner.close()
            await owner.close()
            waiter.advance(IDLE_NS)
            owner.consume()
            accounting(rig, 1)
            assert rig.channel.sent.empty()
            assert original_issued.future.result() is result
            assert not original_issued.future.cancelled()
            assert owner._task is None

    asyncio.run(run())


@pytest.mark.parametrize("wall_step", [-1, 3600 * NS_PER_S])
def test_original_clock_fault_propagates_before_a_future_timer_can_hide_it(
    tmp_path: Path, owned_status_files: Path, wall_step: int
) -> None:
    async def run() -> None:
        observed: list[BudgetRefusedError] = []

        async def fails() -> None:
            async with (
                data.rig(tmp_path, owned_status_files) as rig,
                automatic(rig) as (owner, waiter),
            ):
                await complete(rig, owner, await frame(rig), correct=False)
                rig.clock.step_utc_ns(wall_step)
                waiter.advance(0)
                assert owner._task is not None
                async with asyncio.timeout(2):
                    with pytest.raises(BudgetRefusedError) as primary:
                        await owner._task
                observed.append(primary.value)
                assert primary.value.reason is BrainReason.STALE_RESPONSE
                assert rig.channel.sent.empty()
                assert (
                    len(
                        [
                            entry
                            for entry in rig.journal.replay()
                            if type(entry.record) is AiDispatchRecord
                        ]
                    )
                    == 1
                )
                assert (
                    len(
                        [
                            entry
                            for entry in rig.journal.replay()
                            if type(entry.record) is AiCallRecord
                        ]
                    )
                    == 1
                )
                # Original owned close propagates that same task primary.

        with pytest.raises(BudgetRefusedError) as refused:
            await fails()
        assert len(observed) == 1
        assert refused.value is observed[0]

    asyncio.run(run())


async def _actual_rejected_human(rig: data.CodexRig) -> CanaryFact:
    # Genuine HUMAN request and native result precede automatic startup.
    applied = rig.admin.handle(data.canary_request(rig))
    assert type(applied) is aw.AdminStateV2
    assert applied.state == "APPLIED"
    human_frame = await frame(rig)
    assert human_frame.verb is LinkVerb.CALL_INVOKE
    assert type(human_frame.body) is BrainInvocationV1
    human_issued = rig.owner._calls[data.P]
    rejected = data.answer(rig, human_frame, correct=False)
    assert rejected.output_json is not None
    assert (
        rejected.output_sha256 == hashlib.sha256(rejected.output_json.encode("utf-8")).hexdigest()
    )
    receipt = rig.runtime.receive(rig.session, rejected)
    assert receipt is await human_issued.future
    assert receipt is not None
    native = CanaryHistory(rig.journal).snapshot()
    assert len(native) == 1
    human_fact = native[0]
    verdict = human_fact.entry.record
    assert type(verdict) is CanaryVerdictRecordV1
    assert verdict.verdict is CanaryVerdict.REJECTED
    assert human_fact.source is not None
    assert type(human_fact.source.record) is BrainAdminRecord
    assert human_fact.source.record.verb is AdminVerb.TEST
    assert human_fact.source.record.actor == "HUMAN"
    assert verdict.dispatch_record_hash == human_fact.dispatch.record_hash
    assert verdict.call_record_hash == human_fact.call.record_hash
    assert verdict.request_id == human_issued.job.request.request_id
    assert receipt.journal_hash == human_fact.call.record_hash
    assert rig.journal.replay().index(human_fact.source) < rig.journal.replay().index(
        human_fact.dispatch
    )
    accounting(rig, 1)
    assert rig.runtime.budget.view(data.P).hour == 1
    assert rig.runtime.budget.view(data.P).in_flight == 0
    assert rig.channel.sent.empty()
    return human_fact


def test_actual_rejected_human_probe_seeds_backoff_before_unpaid_signin(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            human_fact = await _actual_rejected_human(rig)
            verdict = human_fact.entry.record
            assert type(verdict) is CanaryVerdictRecordV1
            human_issued = rig.owner._calls[data.P]
            receipt = human_issued.future.result()
            # Capture the projection, but finish any actual original calls before
            # asserting the scheduling oracle on either baseline or repair.
            projected = CanaryScheduleHistory(rig.journal).backoff(data.P)
            due = verdict.at_utc_ns + backoff_ns(1)
            expected_scope = scheduled_canary_scope_id_of(
                CanaryTrigger.BACKOFF, human_fact.dispatch.record_hash
            )
            observed: list[LinkFrame] = []
            async with automatic(rig) as (owner, waiter):

                async def observe_and_complete() -> LinkFrame | None:
                    await settled()
                    if rig.channel.sent.empty():
                        return None
                    actual = rig.channel.sent.get_nowait()
                    assert type(actual.body) is BrainInvocationV1
                    observed.append(actual)
                    await complete(rig, owner, actual)
                    return actual

                early = await observe_and_complete()
                waiter.advance(due - rig.clock.now_utc_ns() - 1)
                before_boundary = await observe_and_complete()
                waiter.advance(1)
                boundary = await observe_and_complete()
                # Both paths retain all original accounting and retire debt;
                # the old product's early call is completed, never refunded.
                accounting(rig, 1 + len(observed))
                assert len(observed) == 1
                assert rig.runtime.budget.view(data.P).hour == 2
                assert rig.runtime.budget.view(data.P).in_flight == 0
                assert not human_issued.future.cancelled()
                assert human_issued.future.result() is receipt
                assert rig.channel.sent.empty()
                assert early is None
                assert before_boundary is None
                assert projected is not None
                assert projected.source == human_fact.dispatch
                assert projected.due_utc_ns == due
                assert boundary is not None
                assert type(boundary.body) is BrainInvocationV1
                assert boundary.body.request.cycle_id == expected_scope
                assert boundary.body.request.account_id == rig.account
                assert CanaryScheduleHistory(rig.journal).backoff(data.P) is None

    asyncio.run(run())


async def _seed_startup_canary(
    value: startup.StartupData, human: HumanCanaryOwner, trigger: str
) -> tuple[ScheduledCanary, int]:
    request = aw.AdminWriteV2(
        v=2,
        request_id="startup-timer-human-probe-DATA",
        verb=AdminVerb.TEST,
        device_id="synthetic-human-device",
        provider_id=data.P,
        if_settings_sha256=value.files.current_digest,
        changes=(),
    )
    assert type(value.admin.handle(request)) is aw.AdminStateV2
    async with asyncio.timeout(2):
        first = await value.channel.sent.get()
    assert type(first.body) is BrainInvocationV1
    echo = human._calls[data.P].job.probe_echo if trigger == "idle" else "wrong-echo"
    text = canonical_bytes({"ok": True, "echo": echo}).decode("ascii")
    until = value.clock.now_utc_ns() + 3600 * NS_PER_S
    answer = original.old.call_result(
        request_id=first.body.request.request_id,
        provider_id=data.P,
        account_id=value.account,
        model=data.MODEL,
        model_reported=data.MODEL,
        cli_version=value.session.hello.cli_version,
        output_json=None if trigger == "quota" else text,
        output_sha256=None
        if trigger == "quota"
        else hashlib.sha256(text.encode("ascii")).hexdigest(),
        outcome=CallOutcome.ABSTAIN if trigger == "quota" else CallOutcome.OK,
        reason=BrainReason.QUOTA_EXHAUSTED if trigger == "quota" else None,
        quota_until_utc_ns=until if trigger == "quota" else None,
        started_utc_ns=value.clock.now_utc_ns(),
        received_utc_ns=value.clock.now_utc_ns(),
        latency_ms=0,
    )
    receipt = value.runtime.receive(value.session, answer)
    assert receipt is await human._calls[data.P].future
    history = CanaryScheduleHistory(value.journal)
    source = history.idle(data.P, value.account) if trigger == "idle" else history.backoff(data.P)
    assert source is not None
    due = until if trigger == "quota" else source.due_utc_ns
    assert not value.runtime._signins
    return source, due


@pytest.mark.parametrize("trigger", ["backoff", "quota", "idle"])
def test_genuine_startup_status_resumes_durable_canary_timer_without_a_signin(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    trigger: str,
) -> None:
    async def run() -> None:
        async with startup.startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            value.runtime.account_current_status(value.session, value.report(check))
            invocation = value.runtime._invocations
            assert invocation is not None
            human = HumanCanaryOwner(value.runtime, value.files, value.contexts, invocation)
            value.admin.bind_canary(human)
            human.start()
            waiter = TimeDataWaiter(value.clock)
            owner = AutomaticCanaryOwner(human, waiter=waiter)
            value.admin.bind_canary_event(owner.event)
            try:
                source, due = await _seed_startup_canary(value, human, trigger)
                owner.start()
                await settled()
                assert value.channel.sent.empty()
                waiter.advance(due - value.clock.now_utc_ns() - 1)
                value.installation.refresh()
                await settled()
                assert value.channel.sent.empty()
                waiter.advance(1)
                value.installation.refresh()
                async with asyncio.timeout(2):
                    sent = await value.channel.sent.get()
                assert type(sent.body) is BrainInvocationV1
                assert sent.body.request.cycle_id == source.scope_id
                assert sent.body.request.account_id == value.account
                assert not value.runtime._signins
                assert (
                    sum(type(row.record) is AiDispatchRecord for row in value.journal.replay()) == 2
                )
                job = owner._calls[data.P].job
                text = canonical_bytes({"ok": True, "echo": job.probe_echo}).decode("ascii")
                result = original.old.call_result(
                    request_id=sent.body.request.request_id,
                    provider_id=data.P,
                    account_id=value.account,
                    model=data.MODEL,
                    model_reported=data.MODEL,
                    cli_version=value.session.hello.cli_version,
                    output_json=text,
                    output_sha256=hashlib.sha256(text.encode("ascii")).hexdigest(),
                    started_utc_ns=value.clock.now_utc_ns(),
                    received_utc_ns=value.clock.now_utc_ns(),
                    latency_ms=0,
                )
                assert (
                    value.runtime.receive(value.session, result)
                    is await owner._calls[data.P].future
                )
                assert value.runtime.budget.view(data.P).in_flight == 0
                assert len(CanaryHistory(value.journal).snapshot()) == 2
                assert CanaryScheduleHistory(value.journal).backoff(data.P) is None
            finally:
                owner.begin_close()
                waiter.gate.set()
                await owner.close()
                human.close()

    asyncio.run(run())


def test_brain_canary_backoff_pins_its_subject_constants() -> None:
    assert BrainReason.CLI_ERROR.value == "PROV.CLI_ERROR"
    assert BrainReason.NOT_SIGNED_IN.value == "PROV.NOT_SIGNED_IN"
    assert BrainReason.QUOTA_EXHAUSTED.value == "PROV.QUOTA_EXHAUSTED"
    assert CanaryVerdict.ACCEPTED_CURRENT.value == "ACCEPTED_CURRENT"
    assert CanaryVerdict.REJECTED.value == "REJECTED"
    assert IDLE_NS == 86400000000000
    assert NS_PER_S == 1000000000
