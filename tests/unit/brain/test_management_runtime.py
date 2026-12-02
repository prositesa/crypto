"""Linux journal/status/invocation integration; synthetic replies grant no trading authority."""

import asyncio
import hashlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import record_builders as old
from tests.unit.brain.management_builders import (
    management_pack,
    management_reply,
    management_request,
)
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_runtime import TREE, Channel
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit native file-custody fixture.
)
from trader.agent.brain.health import BrainJournalHealth
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    BrainJob,
    BrainRuntime,
    CoreInvocationProducer,
    RuntimeRefusedError,
)
from trader.config.secret_scan import brain_output_has_secret
from trader_domain.ai_health import AiHealthFacts
from trader_domain.brain_ids import management_request_id_of
from trader_domain.brain_invocation import InvocationIntent, InvocationKind
from trader_domain.brain_management import management_scope_of
from trader_domain.brain_management_context import PreparedManagementContext
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import (
    AiCallRecordV2,
    AiDispatchRecordV2,
    AiInvocationRecordV3,
    CheckStatus,
    ManagementReviewRecord,
    ProviderBookState,
)
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainInvocationV1,
    BrainInvocationV2,
    BrainReason,
    CallOutcome,
    CallPurpose,
    LinkVerb,
    ManagementCallRequest,
    NativeBrainInvocation,
    request_sha256,
)
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.manage_review import ReviewV2, ReviewV2Action

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
CALL_WINDOW_NS = 150 * NS_PER_S
HEALTH_AGE_NS = 300 * NS_PER_S


def management_owner(journal: BrainJournal, clock: ManualClock) -> BrainRuntime:
    return BrainRuntime(
        journal,
        clock,
        policy(),
        {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
        {(P, "forecaster"): old.MODEL, (P, "final"): old.MODEL},
        prompt_guard=lambda _text: False,
        output_guard=brain_output_has_secret,
        charter_hash=lambda: "c" * 64,
    )


def management_job(
    clock: ManualClock, account: str, *, request_ref: str = "recover:17:review:1"
) -> BrainJob:
    pack = management_pack(as_of_ns=clock.now_utc_ns())
    scope = management_scope_of(
        pack,
        original_request_ref=request_ref,
        deadline_utc_ns=clock.now_utc_ns() + CALL_WINDOW_NS,
    )
    request = management_request(
        pack,
        scope=scope,
        cycle_id=scope.review_id,
        request_id=management_request_id_of(scope.review_id, P),
        deadline_utc_ns=scope.deadline_utc_ns,
        account_id=account,
        model_id=old.MODEL,
    )
    return BrainJob(
        P,
        request,
        scope.episode_id,
        None,
        0,
        0,
        None,
        None,
        InvocationIntent(InvocationKind.FINAL, probe_only=False),
        PreparedManagementContext(request, pack),
    )


@dataclass(frozen=True)
class ManagementRig:
    journal: BrainJournal
    clock: ManualClock
    runtime: BrainRuntime
    channel: Channel
    connected: status_data.CompletedData
    result_event: asyncio.Event
    context_root: Path

    async def frame(self) -> NativeBrainInvocation:
        frame = await asyncio.wait_for(self.channel.sent.get(), WAIT_S)
        assert isinstance(frame.body, (BrainInvocationV1, BrainInvocationV2))
        if frame.body.request.purpose is CallPurpose.PROBE:
            assert frame.verb is LinkVerb.CALL_INVOKE
            assert type(frame.body) is BrainInvocationV1
        else:
            assert frame.body.request.purpose is CallPurpose.DECISION
            assert frame.verb is LinkVerb.CALL_INVOKE_V2
            assert type(frame.body) is BrainInvocationV2
        return frame.body

    def answer(self, job: BrainJob, text: str) -> BrainCallResult:
        return self.connected.answer(
            self.clock,
            job,
            output_json=text,
            output_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        )


@asynccontextmanager
async def management_runtime(tmp_path: Path, context_root: Path) -> AsyncIterator[ManagementRig]:
    clock = ManualClock(old.AT_NS)
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        runtime = management_owner(journal, clock)
        async with status_data.owned_runtime(runtime, context_root, tmp_path) as owner:
            runtime.bind_invocations(
                CoreInvocationProducer(journal, clock, publisher=owner.publisher)
            )
            result_event = asyncio.Event()
            runtime.bind_management_result_event(result_event)
            channel = Channel(journal)
            connected = await owner.connect(channel)
            await runtime.start()
            rig = ManagementRig(
                journal, clock, runtime, channel, connected, result_event, context_root
            )
            canary = replace(connected.probe(clock), invocation=InvocationIntent.probe())
            future = runtime.submit(canary)
            frame = await rig.frame()
            assert frame.context.probe_only is True
            receipt = runtime.receive(connected.session, connected.answer(clock, canary))
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert runtime.budget.view(P).hour == 1
            yield rig


@pytest.mark.parametrize("action", ["HOLD", "RE_STUDY"])
def test_native_management_dispatch_result_budget_health_and_event(
    tmp_path: Path,
    owned_status_files: Path,
    action: str,
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            frame = await rig.frame()
            assert frame.request == request
            assert frame.context.kind is InvocationKind.FINAL
            assert frame.context.probe_only is False
            assert frame.context.episode_id == request.scope.episode_id
            assert frame.context.request_sha256 == request_sha256(request)
            entries = rig.journal.replay()
            original = next(e for e in entries if type(e.record) is ManagementReviewRecord)
            debit = next(e for e in entries if type(e.record) is AiDispatchRecordV2)
            invocation = next(
                e
                for e in entries
                if type(e.record) is AiInvocationRecordV3
                and e.record.request_id == request.request_id
            )
            assert entries.index(original) < entries.index(debit) < entries.index(invocation)
            assert frame.context.scope_record_hash == original.record_hash
            assert frame.context.dispatch_record_hash == debit.record_hash
            assert any((rig.context_root / "calls").glob(f"{frame.context.call_id}.*.json"))
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 1
            assert not rig.result_event.is_set()
            with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_DELIVERY_UNCERTAIN"):
                rig.runtime.submit_management_review_job(job)
            assert (
                len([e for e in rig.journal.replay() if type(e.record) is AiDispatchRecordV2]) == 1
            )
            text = management_reply(request.pack_ref, action=action)
            result = rig.answer(job, text)
            receipt = rig.runtime.receive(rig.connected.session, result)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)
            assert isinstance(receipt.parsed.answer, ReviewV2)
            assert receipt.parsed.answer.positions[0].action is ReviewV2Action(action)
            assert rig.result_event.is_set()
            assert rig.runtime.budget.view(P).in_flight == 0
            assert rig.runtime.receive(rig.connected.session, result) is None
            calls = [e for e in rig.journal.replay() if type(e.record) is AiCallRecordV2]
            assert len(calls) == 1
            assert isinstance(calls[0].record, AiCallRecordV2)
            assert calls[0].record.check is CheckStatus.PARSED
            assert receipt.journal_hash == calls[0].record_hash
            health = BrainJournalHealth(
                rig.journal, rig.clock, evidence_max_age_ns=HEALTH_AGE_NS, recover_hold_ns=0
            )
            assert health.facts() == AiHealthFacts(ai_available=True, malformed_ai_response=False)
            replay = await rig.runtime.submit_management_review_job(job)
            assert replay.journal_hash == receipt.journal_hash
            assert replay.parsed == receipt.parsed
            assert rig.channel.sent.empty()
            assert rig.runtime.budget.view(P).hour == 2

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["version", "pack", "late"])
def test_real_result_rejects_wrong_version_pack_and_core_deadline(
    tmp_path: Path,
    owned_status_files: Path,
    fault: str,
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            await rig.frame()
            pack_ref = (
                management_pack(evidence_ref="position:FULL:18").pack_ref
                if fault == "pack"
                else request.pack_ref
            )
            text = management_reply(pack_ref, version=8 if fault == "version" else 7)
            if fault == "late":
                rig.clock.advance_ns(CALL_WINDOW_NS + 1)
            receipt = rig.runtime.receive(rig.connected.session, rig.answer(job, text))
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Abstain)
            expected = BrainReason.LATE if fault == "late" else BrainReason.UNGROUNDED_OUTPUT
            assert receipt.parsed.reason is expected
            call = next(e.record for e in rig.journal.replay() if type(e.record) is AiCallRecordV2)
            assert call.check is CheckStatus.ABSTAIN
            assert call.check_reason is expected
            (delivery,) = ManagementReviewResults(rig.journal).pending()
            assert delivery.answer is None
            assert delivery.refusal_reason is expected
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 0
            if fault != "late":
                health = BrainJournalHealth(
                    rig.journal, rig.clock, evidence_max_age_ns=HEALTH_AGE_NS, recover_hold_ns=0
                )
                assert health.facts() == AiHealthFacts(
                    ai_available=False, malformed_ai_response=True
                )
                repair = management_job(
                    rig.clock, rig.connected.account, request_ref="recover:17:review:2"
                )
                repair_request = repair.request
                assert isinstance(repair_request, ManagementCallRequest)
                repaired = rig.runtime.submit_management_review_job(repair)
                await rig.frame()
                accepted = rig.runtime.receive(
                    rig.connected.session,
                    rig.answer(repair, management_reply(repair_request.pack_ref)),
                )
                assert accepted is await asyncio.wait_for(repaired, WAIT_S)
                assert health.facts() == AiHealthFacts(
                    ai_available=True, malformed_ai_response=False
                )
                assert rig.runtime.budget.view(P).hour == 3

    asyncio.run(run())


def test_foreign_request_does_not_complete_or_release_management_debit(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            foreign = management_job(
                rig.clock, rig.connected.account, request_ref="recover:17:review:2"
            )
            foreign_request = foreign.request
            assert isinstance(foreign_request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            await rig.frame()
            assert (
                rig.runtime.receive(
                    rig.connected.session,
                    rig.answer(foreign, management_reply(foreign_request.pack_ref)),
                )
                is None
            )
            assert not future.done()
            assert not rig.result_event.is_set()
            assert not ManagementReviewResults(rig.journal).pending()
            assert rig.runtime.budget.view(P).in_flight == 1
            receipt = rig.runtime.receive(
                rig.connected.session, rig.answer(job, management_reply(request.pack_ref))
            )
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert len(ManagementReviewResults(rig.journal).pending()) == 1

    asyncio.run(run())


def test_uncertain_charged_management_delivery_is_not_recalled_after_restart(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            rig.channel.fail = True
            future = rig.runtime.submit_management_review_job(job)
            with pytest.raises(RuntimeRefusedError, match="DELIVERY_UNCERTAIN"):
                await asyncio.wait_for(future, WAIT_S)
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 1
            assert not ManagementReviewResults(rig.journal).pending()
            with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_DELIVERY_UNCERTAIN"):
                rig.runtime.submit_management_review_job(job)
            assert job.management is not None
            repair_request = ManagementCallRequest.model_validate(
                {
                    **request.model_dump(mode="python"),
                    "request_id": management_request_id_of(request.scope.review_id, P, 1),
                },
                strict=True,
            )
            repair = replace(
                job,
                attempt=1,
                request=repair_request,
                management=PreparedManagementContext(repair_request, job.management.pack),
            )
            tip = rig.journal.tip
            with pytest.raises(RuntimeRefusedError, match="NATIVE_MANAGEMENT_JOB_REQUIRED"):
                rig.runtime.submit_management_review_job(repair)
            with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_REPAIR_UNAVAILABLE"):
                CoreInvocationProducer(rig.journal, rig.clock).check(repair)
            assert rig.journal.tip == tip
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.channel.sent.empty()
            rig.channel.fail = False
            clock = rig.clock
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as journal:
            restored = management_owner(journal, clock)
            restored.bind_invocations(CoreInvocationProducer(journal, clock))
            try:
                with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_DELIVERY_UNCERTAIN"):
                    restored.submit_management_review_job(job)
                assert restored.budget.view(P).hour == 2
                assert (
                    len([e for e in journal.replay() if type(e.record) is AiDispatchRecordV2]) == 1
                )
                assert not ManagementReviewResults(journal).pending()
            finally:
                await restored.close()

    asyncio.run(run())


def test_cancelled_waiter_retains_received_management_result(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            await rig.frame()
            future.cancel()
            receipt = rig.runtime.receive(
                rig.connected.session, rig.answer(job, management_reply(request.pack_ref))
            )
            assert future.cancelled()
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)
            (delivery,) = ManagementReviewResults(rig.journal).pending()
            assert delivery.result_record_hash == receipt.journal_hash
            replay = await rig.runtime.submit_management_review_job(job)
            assert replay.journal_hash == receipt.journal_hash
            assert rig.channel.sent.empty()
            assert rig.runtime.budget.view(P).hour == 2

    asyncio.run(run())


def test_serial_management_and_probe_cli_faults_share_existing_provider_cooldown(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            assert rig.runtime.settings.budget(P).max_parallel == 1
            management = management_job(rig.clock, rig.connected.account)
            probes = [
                replace(rig.connected.probe(rig.clock, index), invocation=InvocationIntent.probe())
                for index in (1, 2)
            ]
            # The MANAGEMENT fault clears its canary. Failed native PROBEs may
            # follow serially; no successful canary resets this fault history.
            for job in (management, *probes):
                future = (
                    rig.runtime.submit_management_review_job(job)
                    if job is management
                    else rig.runtime.submit(job)
                )
                frame = await rig.frame()
                assert frame.request == job.request
                assert rig.runtime.budget.view(P).in_flight == 1
                result = rig.connected.answer(
                    rig.clock,
                    job,
                    outcome=CallOutcome.ABSTAIN,
                    reason=BrainReason.CLI_ERROR,
                    output_json=None,
                    output_sha256=None,
                )
                receipt = rig.runtime.receive(rig.connected.session, result)
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                assert rig.runtime.budget.view(P).in_flight == 0
            state = rig.runtime.book.state_record(P, rig.connected.account)
            assert state is not None
            assert state.state is ProviderBookState.ERROR
            assert state.consecutive_faults == 3
            assert state.until_utc_ns == rig.clock.now_utc_ns() + 900 * NS_PER_S
            assert rig.runtime.budget.view(P).hour == 4
            assert rig.runtime.budget.view(P).in_flight == 0
            (delivery,) = ManagementReviewResults(rig.journal).pending()
            assert delivery.request_id == management.request.request_id
            assert delivery.refusal_reason is BrainReason.CLI_ERROR

    asyncio.run(run())
