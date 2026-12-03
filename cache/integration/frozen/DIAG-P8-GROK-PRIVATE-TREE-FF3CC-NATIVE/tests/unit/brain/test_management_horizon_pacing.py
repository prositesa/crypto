"""Real budget pacing must retire an expired original MANAGEMENT cap.

Owned STATUS/admin/probe/context/journal fixtures use declared unit DATA. This
does not prove native clock custody, P6 position ownership or provider execution.
No queue row, retry timestamp or budget result is injected by this control.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_async_charter_admission import UNIT_DIGEST
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_management_horizon import horizon_for, with_horizon
from tests.unit.brain.test_management_runtime import ManagementRig, management_job
from tests.unit.brain.test_runtime import TREE, Channel
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit native-file unit DATA fixture.
)
from trader.agent.brain.budget import BudgetRefusedError, CallBudget
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    BrainRuntime,
    CallReceipt,
    CoreInvocationProducer,
    RuntimeRefusedError,
)
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_records import (
    AiDispatchRecordV2,
    ManagementReviewRecordV2,
    NativeAiDispatch,
)
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import BrainReason
from trader_domain.charter import CharterDigest
from trader_domain.clock import NS_PER_S, ManualClock

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


class CharterData:
    def __init__(self, journal: BrainJournal) -> None:
        self.journal = journal
        self.expected_request: str | None = None
        self.deadlines: list[int] = []

    async def charter_digest(self, *, deadline_ns: int) -> CharterDigest:
        originals = [
            entry.record
            for entry in self.journal.replay()
            if isinstance(entry.record, ManagementReviewRecordV2)
            and entry.record.request_id == self.expected_request
        ]
        assert len(originals) == 1
        assert originals[0].operation_horizon is not None
        assert originals[0].operation_horizon.deadline_mono_ns == deadline_ns
        self.deadlines.append(deadline_ns)
        return UNIT_DIGEST


@asynccontextmanager
async def paced_runtime(
    tmp_path: Path, context_root: Path
) -> AsyncIterator[tuple[ManagementRig, CharterData]]:
    clock = ManualClock(old.AT_NS)
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy(min_gap=20),  # Existing test_budget/async-charter pacing policy DATA.
            {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
            {(P, "forecaster"): old.MODEL, (P, "final"): old.MODEL},
            prompt_guard=lambda _text: False,
            charter_hash=None,
        )
        charter = CharterData(journal)
        runtime.bind_charter_reader(charter)
        async with status_data.owned_runtime(runtime, context_root, tmp_path) as owner:
            runtime.bind_invocations(
                CoreInvocationProducer(journal, clock, publisher=owner.publisher)
            )
            channel = Channel(journal)
            connected = await owner.connect(channel)
            await runtime.start()
            rig = ManagementRig(
                journal, clock, runtime, channel, connected, asyncio.Event(), context_root
            )
            probe = replace(connected.probe(clock), invocation=InvocationIntent.probe())
            probed = runtime.submit(probe)
            await rig.frame()
            receipt = runtime.receive(connected.session, connected.answer(clock, probe))
            assert receipt is await asyncio.wait_for(probed, WAIT_S)
            assert receipt is not None
            assert runtime.budget.view(P).hour == 1
            assert charter.deadlines == []
            yield rig, charter


def no_management_effect(rig: ManagementRig) -> None:
    assert rig.channel.sent.empty()
    assert rig.runtime.budget.view(P).hour == 1
    assert not any(type(e.record) is AiDispatchRecordV2 for e in rig.journal.replay())


async def stop_owned_call(runtime: BrainRuntime, future: asyncio.Future[CallReceipt]) -> None:
    if not future.done():
        future.cancel()
    runtime.wake()
    await runtime.close()
    if future.done() and not future.cancelled():
        future.exception()


def test_paced_management_retires_at_original_cap_before_budget_retry(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with paced_runtime(tmp_path, owned_status_files) as (rig, charter):
            runtime, clock = rig.runtime, rig.clock
            job = management_job(clock, rig.connected.account)
            gap_ns = runtime.settings.budget(P).min_gap_s * NS_PER_S
            horizon = horizon_for(job, clock, cap_ns=gap_ns // 2)
            job = with_horizon(job, horizon)
            charter.expected_request = job.request.request_id
            paced = asyncio.Event()
            refusals: list[tuple[BrainReason, int | None]] = []
            reserve = CallBudget.reserve

            def observed_reserve(budget: CallBudget, debit: NativeAiDispatch) -> NativeAiDispatch:
                try:
                    return reserve(budget, debit)
                except BudgetRefusedError as error:
                    if budget is runtime.budget and debit.request_id == job.request.request_id:
                        refusals.append((error.reason, error.retry_utc_ns))
                        paced.set()
                    raise

            # Observe the real reserve exception unchanged; Core owns the actual retry row.
            with monkeypatch.context() as observer:
                observer.setattr(CallBudget, "reserve", observed_reserve)
                future = runtime.submit_management_review_job(job)
                observed_refusal: str | None = None
                try:
                    await asyncio.wait_for(paced.wait(), WAIT_S)
                    assert refusals == [(BrainReason.PACING_DEFERRED, clock.now_utc_ns() + gap_ns)]
                    assert not future.done()
                    assert charter.deadlines == [horizon.deadline_mono_ns]
                    no_management_effect(rig)
                    clock.advance_ns(horizon.deadline_mono_ns - clock.monotonic_ns())
                    retry_utc_ns = refusals[0][1]
                    assert retry_utc_ns is not None
                    assert clock.now_utc_ns() < retry_utc_ns < job.request.deadline_utc_ns
                    runtime.wake()
                    try:
                        await asyncio.wait_for(asyncio.shield(future), WAIT_S)
                    except RuntimeRefusedError as error:
                        observed_refusal = error.code
                    except TimeoutError:
                        # Retire owned activity below before the causal assertion.
                        pass
                finally:
                    await stop_owned_call(runtime, future)
            assert charter.deadlines == [horizon.deadline_mono_ns]
            no_management_effect(rig)
            assert observed_refusal is not None, (
                "original management cap expired while the real budget retry kept its row open"
            )
            assert observed_refusal == "MANAGEMENT_HORIZON_REFUSED"

    asyncio.run(run())
