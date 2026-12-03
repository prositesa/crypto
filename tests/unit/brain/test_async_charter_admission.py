"""Async charter admission over actual journal/STATUS owners; all charter bytes are unit DATA."""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_runtime import TREE, Channel
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit existing native-file custody fixture.
)
from trader.agent.brain import runtime as runtime_module
from trader.agent.brain.budget import BudgetRefusedError, CallBudget
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    BrainJob,
    BrainRuntime,
    CallReceipt,
    InstallationHeldError,
    RuntimeRefusedError,
    Session,
)
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import cycle_id_of, request_id_of
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    AiCallRecord,
    AiDispatchRecord,
    CanaryVerdictRecordV1,
    NativeAiDispatch,
)
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    AccountOperationReportV1,
    BrainCallRequest,
    BrainReason,
    CallOutcome,
    CallPurpose,
    LinkVerb,
    ProviderStatusReport,
)
from trader_domain.charter import CharterDigest
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
UNIT_DIGEST = CharterDigest(
    7, hashlib.sha256(b"synthetic public charter admission DATA").hexdigest()
)
OBSERVED_CLEANUP: dict[BaseException, BaseException] = {}


@dataclass
class InstallationData:
    """Declared installation port substitute over synthetic tree DATA only."""

    clock: ManualClock
    held: bool = False
    refused: asyncio.Event = field(default_factory=asyncio.Event)

    def check(self, _provider: ProviderId) -> None:
        if self.held:
            self.refused.set()
            raise InstallationHeldError


class OperationData:
    held = False

    def check_provider_idle(self, _provider: ProviderId) -> None:
        if self.held:
            raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")

    def retire_provider(self, _provider: ProviderId) -> None:
        pass

    def observe_runner_report(self, _session: Session, _report: AccountOperationReportV1) -> None:
        pass


class PendingReader:
    """One declared unit reader port; no SafeBox publication or production authority."""

    def __init__(self) -> None:
        self.entered: asyncio.Queue[int] = asyncio.Queue()
        self.settled: asyncio.Queue[int] = asyncio.Queue()
        self.release = asyncio.Event()
        self.cancelled = asyncio.Event()
        self.deadlines: list[int] = []
        self.failure: Exception | None = None

    async def charter_digest(self, *, deadline_ns: int) -> CharterDigest:
        self.deadlines.append(deadline_ns)
        self.entered.put_nowait(deadline_ns)
        try:
            await self.release.wait()
            if self.failure is not None:
                raise self.failure
        except asyncio.CancelledError:
            self.cancelled.set()
            raise
        else:
            return UNIT_DIGEST
        finally:
            self.settled.put_nowait(deadline_ns)


class InterruptedReader(PendingReader):
    """Declared read/cleanup failures, after the real blocked-read control is reached."""

    def __init__(self) -> None:
        super().__init__()
        self.exit_error: BaseException | None = None
        self.cleanup_error: RuntimeError | None = None

    async def charter_digest(self, *, deadline_ns: int) -> CharterDigest:
        try:
            digest = await super().charter_digest(deadline_ns=deadline_ns)
        except asyncio.CancelledError:
            if self.cleanup_error is not None:
                raise self.cleanup_error from None
            raise
        if self.exit_error is not None:
            raise self.exit_error
        return digest


def contains_error(error: BaseException, original: BaseException) -> bool:
    """A wrapped/grouped cleanup failure must remain observable as its actual cause."""
    pending = [error]
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if current is original:
            OBSERVED_CLEANUP[original] = error
            return True
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, BaseExceptionGroup):
            pending.extend(current.exceptions)
        pending.extend(
            cause for cause in (current.__cause__, current.__context__) if cause is not None
        )
    return False


@dataclass
class Rig:
    journal: BrainJournal
    clock: ManualClock
    runtime: BrainRuntime
    channel: Channel
    connected: status_data.CompletedData
    reader: PendingReader
    installation: InstallationData
    operations: OperationData
    retired: asyncio.Event
    models: dict[tuple[ProviderId, str], str]
    futures: list[asyncio.Future[CallReceipt]] = field(default_factory=list)

    def submit(self, job: BrainJob) -> asyncio.Future[CallReceipt]:
        future = self.runtime.submit(job)
        self.futures.append(future)
        return future

    def decision(self, *, window_ns: int = WAIT_NS, index: int = 0) -> BrainJob:
        pack = packs.evidence_pack(
            as_of_ms=packs.AS_OF_MS + index * self.runtime.settings.configured_cadence_s * 1000
        )
        original = packs.call_request(pack)
        fields = {name: getattr(original, name) for name in BrainCallRequest.model_fields}
        fields["account_id"] = self.connected.account
        fields["deadline_utc_ns"] = self.clock.now_utc_ns() + window_ns
        if index:
            cycle = cycle_id_of(pack.as_of_exch_ms)
            fields["cycle_id"] = cycle
            fields["request_id"] = request_id_of(cycle, original.role, P, 0)
        request = BrainCallRequest.model_validate(fields, strict=True)
        return BrainJob(P, request, None, None, 0, 0, pack, None)

    def dispatches(self, job: BrainJob) -> list[AiDispatchRecord]:
        return [
            entry.record
            for entry in self.journal.replay()
            if isinstance(entry.record, AiDispatchRecord)
            and entry.record.request_id == job.request.request_id
        ]

    def no_debit_or_send(self, job: BrainJob, *, baseline_hour: int = 1) -> None:
        assert self.dispatches(job) == []
        assert self.runtime.budget.view(P).hour == baseline_hour
        assert self.runtime.budget.view(P).in_flight == 0
        assert self.channel.sent.empty()

    async def pending_decision(self) -> tuple[BrainJob, asyncio.Future[CallReceipt]]:
        job = self.decision(index=1)
        future = self.submit(job)
        await asyncio.wait_for(self.reader.entered.get(), WAIT_S)
        self.reader.release.set()
        frame = await asyncio.wait_for(self.channel.sent.get(), WAIT_S)
        assert frame.verb is LinkVerb.CALL_REQUEST
        assert frame.body == job.request
        self.reader.release.clear()
        return job, future

    async def fault_pending(self, job: BrainJob, future: asyncio.Future[CallReceipt]) -> None:
        fault = self.connected.answer(
            self.clock,
            job,
            outcome=CallOutcome.ABSTAIN,
            reason=BrainReason.CLI_ERROR,
            output_json=None,
            output_sha256=None,
        )
        receipt = self.runtime.receive(self.connected.session, fault)
        assert receipt is await asyncio.wait_for(future, WAIT_S)
        assert receipt is not None
        assert receipt.result.reason is BrainReason.CLI_ERROR

    async def complete(self, job: BrainJob, future: asyncio.Future[CallReceipt]) -> None:
        frame = await asyncio.wait_for(self.channel.sent.get(), WAIT_S)
        assert frame.verb is LinkVerb.CALL_REQUEST
        assert frame.body == job.request
        assert isinstance(job.pack, EvidencePack)
        text = json.dumps(packs.forecast_answer(job.pack))
        result = self.connected.answer(
            self.clock,
            job,
            output_json=text,
            output_sha256=hashlib.sha256(text.encode()).hexdigest(),
        )
        receipt = self.runtime.receive(self.connected.session, result)
        assert receipt is await asyncio.wait_for(future, WAIT_S)
        assert receipt is not None
        assert isinstance(receipt.parsed, Parsed)


@asynccontextmanager
async def ready(
    tmp_path: Path,
    context_root: Path,
    *,
    bind_reader: bool = True,
    min_gap: int = 0,
    reader: PendingReader | None = None,
) -> AsyncIterator[Rig]:
    clock = ManualClock(old.AT_NS)
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        specs = {P: replace(CLAUDE_SPEC, tree_sha256=TREE)}
        models = {(P, "forecaster"): old.MODEL}
        runtime = BrainRuntime(
            journal,
            clock,
            policy(min_gap=min_gap),
            specs,
            models,
            prompt_guard=lambda _text: False,
            charter_hash=None,
        )
        reader = PendingReader() if reader is None else reader
        if bind_reader:
            runtime.bind_charter_reader(reader)
        installation = InstallationData(clock)
        runtime._bind_installation(installation)
        runtime._installation_resume(installation, specs, frozenset({P}))
        operations = OperationData()
        runtime.bind_account_operation_retirement(operations)
        retired = asyncio.Event()
        runtime.bind_canary_event(retired)
        async with status_data.owned_runtime(runtime, context_root, tmp_path) as owner:
            channel = Channel(journal)
            connected = await owner.connect(channel)
            rig = Rig(
                journal,
                clock,
                runtime,
                channel,
                connected,
                reader,
                installation,
                operations,
                retired,
                models,
            )
            try:
                await runtime.start()
                canary = connected.probe(clock)
                future = rig.submit(canary)
                frame = await asyncio.wait_for(channel.sent.get(), WAIT_S)
                assert frame.verb is LinkVerb.PROBE_CANARY
                receipt = runtime.receive(connected.session, connected.answer(clock, canary))
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                assert reader.deadlines == []
                assert runtime.budget.view(P).hour == 1
                retired.clear()
                yield rig
            finally:
                reader.release.set()
                expected = reader.cleanup_error if isinstance(reader, InterruptedReader) else None
                observed = OBSERVED_CLEANUP.pop(expected, None) if expected is not None else None
                try:
                    await runtime.close()
                except (RuntimeError, BaseExceptionGroup) as error:
                    # Only the exact terminal failure explicitly observed by this test body
                    # is an acknowledged duplicate. A new/different cleanup error still fails.
                    if error is not observed:
                        raise
                finally:
                    for future in rig.futures:
                        if future.done() and not future.cancelled():
                            future.exception()  # Observe completed errors on every assertion path.


def test_pending_read_has_no_debit_or_send_and_does_not_block_the_loop(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            job = rig.decision()
            expected = (
                rig.clock.monotonic_ns() + job.request.deadline_utc_ns - rig.clock.now_utc_ns()
            )
            future = rig.submit(job)
            assert await asyncio.wait_for(rig.reader.entered.get(), WAIT_S) == expected
            rig.no_debit_or_send(job)
            assert not future.done()
            responsive = asyncio.Event()
            asyncio.get_running_loop().call_soon(responsive.set)
            await asyncio.wait_for(responsive.wait(), WAIT_S)
            assert not future.done()
            rig.no_debit_or_send(job)
            rig.reader.release.set()
            await rig.complete(job, future)
            (debit,) = rig.dispatches(job)
            assert debit.purpose is CallPurpose.DECISION
            assert debit.charter_sha256 == UNIT_DIGEST.sha256
            assert debit.deadline_utc_ns == job.request.deadline_utc_ns
            assert rig.reader.deadlines == [expected]
            assert rig.runtime.budget.view(P).hour == 2

    asyncio.run(run())


@pytest.mark.parametrize(
    ("changed", "code"),
    [
        ("model", "CONFIGURATION_CALLS_BUSY"),
        ("status", "SIGNED_IN_CONTEXT_REQUIRED"),
        ("session", "RUNNER_CONTEXT_UNAVAILABLE"),
        ("canary", "CURRENT_CANARY_REQUIRED"),
        ("account_operation", "ACCOUNT_CONTEXT_UNAVAILABLE"),
    ],
)
def test_current_admission_facts_are_rechecked_after_the_actual_read(
    tmp_path: Path, owned_status_files: Path, changed: str, code: str
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            other_job = None
            other_future = None
            if changed == "canary":
                # A different actual DECISION stays pending while this admission reads.
                other_job, other_future = await rig.pending_decision()
            job = rig.decision()
            future = rig.submit(job)
            await asyncio.wait_for(rig.reader.entered.get(), WAIT_S)
            if changed == "model":
                rig.no_debit_or_send(job)
                with pytest.raises(RuntimeRefusedError) as busy:
                    rig.runtime.configure(
                        rig.runtime.settings, {(P, "forecaster"): "claude-opus-4-5"}
                    )
                assert busy.value.code == code
                rig.no_debit_or_send(job)
                rig.reader.release.set()
                await rig.complete(job, future)
                (debit,) = rig.dispatches(job)
                assert debit.model_id == job.request.model_id
                assert rig.runtime.budget.view(P).hour == 2
                return
            if changed == "status":
                rig.no_debit_or_send(job)
                session = rig.connected.session
                rig.runtime.status(
                    session,
                    ProviderStatusReport(
                        provider_id=P,
                        account_id=rig.connected.account,
                        installed=True,
                        cli_version=session.hello.cli_version,
                        tree_sha256=session.hello.tree_sha256,
                        version_ok=True,
                        signed_in=False,
                        auth_method=None,
                        reason=BrainReason.NOT_SIGNED_IN,
                        observed_utc_ns=rig.clock.now_utc_ns(),
                    ),
                )
            elif changed == "session":
                rig.no_debit_or_send(job)
                rig.runtime.detach(rig.connected.session)
            elif changed == "canary":
                assert other_job is not None
                assert other_future is not None
                assert rig.dispatches(job) == []
                assert rig.runtime.budget.view(P).in_flight == 1
                await rig.fault_pending(other_job, other_future)
                rig.no_debit_or_send(job, baseline_hour=2)
            else:
                rig.no_debit_or_send(job)
                rig.operations.held = True
            rig.reader.release.set()
            with pytest.raises(RuntimeRefusedError) as refused:
                await asyncio.wait_for(future, WAIT_S)
            assert refused.value.code == code
            rig.no_debit_or_send(job, baseline_hour=2 if changed == "canary" else 1)

    asyncio.run(run())


def test_installation_owner_hold_after_read_prevents_debit_until_fresh_recheck(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            job = rig.decision()
            future = rig.submit(job)
            deadline = await asyncio.wait_for(rig.reader.entered.get(), WAIT_S)
            rig.installation.held = True
            rig.reader.release.set()
            await asyncio.wait_for(rig.installation.refused.wait(), WAIT_S)
            assert not future.done()
            rig.no_debit_or_send(job)
            rig.installation.held = False
            rig.runtime.wake()
            await rig.complete(job, future)
            assert rig.reader.deadlines == [deadline, deadline]

    asyncio.run(run())


@pytest.mark.parametrize("cancelled", [False, True])
def test_elapsed_deadline_or_cancelled_future_cannot_debit_after_read(
    tmp_path: Path, owned_status_files: Path, cancelled: bool
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            job = rig.decision()
            future = rig.submit(job)
            await asyncio.wait_for(rig.reader.entered.get(), WAIT_S)
            if cancelled:
                assert future.cancel()
            else:
                rig.clock.advance_ns(job.request.deadline_utc_ns - rig.clock.now_utc_ns() + 1)
            rig.reader.release.set()
            await asyncio.wait_for(rig.retired.wait(), WAIT_S)
            if cancelled:
                assert future.cancelled()
            else:
                with pytest.raises(RuntimeRefusedError) as refused:
                    await asyncio.wait_for(future, WAIT_S)
                assert refused.value.code == "DEADLINE_ELAPSED"
            rig.no_debit_or_send(job)

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["timeout", "io", "declared_refusal"])
def test_reader_errors_remain_visible_and_have_no_debit(
    tmp_path: Path, owned_status_files: Path, failure: str
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            rig.reader.failure = (
                TimeoutError("unit reader timeout")
                if failure == "timeout"
                else OSError("unit reader unavailable")
                if failure == "io"
                else RuntimeRefusedError("CHARTER_OWNER_UNAVAILABLE")
            )
            job = rig.decision()
            future = rig.submit(job)
            await asyncio.wait_for(rig.reader.entered.get(), WAIT_S)
            rig.reader.release.set()
            with pytest.raises(RuntimeRefusedError) as refused:
                await asyncio.wait_for(future, WAIT_S)
            assert refused.value.code == "CHARTER_OWNER_UNAVAILABLE"
            rig.no_debit_or_send(job)

    asyncio.run(run())


def test_original_request_deadline_cancels_an_unfinished_reader_before_debit(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            job = rig.decision(window_ns=rig.runtime.settings.frame_timeout_ms * NS_PER_MS)
            future = rig.submit(job)
            await asyncio.wait_for(rig.reader.entered.get(), WAIT_S)
            with pytest.raises(RuntimeRefusedError) as refused:
                await asyncio.wait_for(future, WAIT_S)
            assert refused.value.code == "CHARTER_OWNER_UNAVAILABLE"
            await asyncio.wait_for(rig.reader.cancelled.wait(), WAIT_S)
            rig.no_debit_or_send(job)

    asyncio.run(run())


def test_budget_retry_retains_the_original_reader_cap_and_request_deadline(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        # Reuse test_budget's existing ManualClock pacing control, not a wall-clock delay.
        async with ready(tmp_path, owned_status_files, min_gap=20) as rig:
            job = rig.decision()
            original_utc = job.request.deadline_utc_ns
            paced = asyncio.Event()
            reserve = CallBudget.reserve

            def observed_reserve(owner: CallBudget, debit: NativeAiDispatch) -> NativeAiDispatch:
                try:
                    return reserve(owner, debit)
                except BudgetRefusedError as error:
                    if (
                        owner is rig.runtime.budget
                        and debit.request_id == job.request.request_id
                        and error.reason is BrainReason.PACING_DEFERRED
                    ):
                        paced.set()
                    raise

            # Observe the actual owner's refusal without changing its input/result/exception.
            with monkeypatch.context() as observer:
                observer.setattr(CallBudget, "reserve", observed_reserve)
                future = rig.submit(job)
                deadline = await asyncio.wait_for(rig.reader.entered.get(), WAIT_S)
                rig.reader.release.set()
                await asyncio.wait_for(paced.wait(), WAIT_S)
                assert not future.done()
                rig.no_debit_or_send(job)
            rig.clock.advance_ns(rig.runtime.settings.budget(P).min_gap_s * NS_PER_S)
            rig.runtime.wake()
            await rig.complete(job, future)
            assert rig.reader.deadlines == [deadline, deadline]
            (debit,) = rig.dispatches(job)
            assert debit.deadline_utc_ns == original_utc
            assert debit.charter_sha256 == UNIT_DIGEST.sha256

    asyncio.run(run())


def test_probe_never_reads_charter_and_missing_owner_keeps_decisions_held(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files, bind_reader=False) as rig:
            # ready completed its original real PROBE without any charter owner.
            assert rig.reader.deadlines == []
            job = rig.decision()
            future = rig.submit(job)
            with pytest.raises(RuntimeRefusedError) as refused:
                await asyncio.wait_for(future, WAIT_S)
            assert refused.value.code == "CHARTER_OWNER_UNAVAILABLE"
            rig.no_debit_or_send(job)

    asyncio.run(run())


def test_reader_cannot_be_first_bound_after_runtime_activity(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files, bind_reader=False) as rig:
            with pytest.raises(RuntimeRefusedError) as refused:
                rig.runtime.bind_charter_reader(PendingReader())
            assert refused.value.code == "CHARTER_OWNER_BINDING_REFUSED"
            assert rig.reader.deadlines == []
            assert rig.runtime.budget.view(P).hour == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "interruption",
    [
        "cancel",
        "close",
        "runtime_error",
        "reader_cancelled",
        "cancel_cleanup_error",
        "close_cleanup_error",
    ],
)
def test_submitted_future_and_read_cleanup_remain_owned_during_admission(
    tmp_path: Path, owned_status_files: Path, interruption: str
) -> None:
    async def run() -> None:
        reader = InterruptedReader()
        async with ready(tmp_path, owned_status_files, reader=reader) as rig:
            job = rig.decision()
            future = rig.submit(job)
            await asyncio.wait_for(reader.entered.get(), WAIT_S)
            rig.no_debit_or_send(job)
            try:
                if interruption in {"runtime_error", "reader_cancelled"}:
                    reader.exit_error = (
                        RuntimeError("unit reader unexpectedly failed")
                        if interruption == "runtime_error"
                        else asyncio.CancelledError("unit reader cancelled itself")
                    )
                    reader.release.set()
                    await asyncio.wait_for(reader.settled.get(), WAIT_S)
                else:
                    operation = (
                        rig.runtime.cancel(job.request.request_id)
                        if interruption.startswith("cancel")
                        else rig.runtime.close()
                    )
                    if interruption.endswith("cleanup_error"):
                        failure = RuntimeError("unit charter read cleanup failed")
                        reader.cleanup_error = failure
                        with pytest.raises((RuntimeError, BaseExceptionGroup)) as visible:
                            await asyncio.wait_for(operation, WAIT_S)
                        assert contains_error(visible.value, failure)
                    else:
                        await asyncio.wait_for(operation, WAIT_S)
                    assert reader.cancelled.is_set(), "the actual pending read was not cancelled"
                    await asyncio.wait_for(reader.settled.get(), WAIT_S)
                # Public cancel/close and a completed failing reader have already returned.
                # This assertion makes a lost future a direct failure, never a timeout proxy.
                assert future.done(), "the original submitted future lost its admission owner"
                with pytest.raises((RuntimeError, asyncio.CancelledError)):
                    await asyncio.wait_for(asyncio.shield(future), WAIT_S)
                rig.no_debit_or_send(job)
                if interruption == "cancel":
                    # Cancelling this read must leave the existing pump usable by another job.
                    follow = rig.connected.probe(rig.clock, index=1)
                    accepted = rig.submit(follow)
                    frame = await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
                    assert frame.verb is LinkVerb.PROBE_CANARY
                    assert frame.body == follow.request
                    receipt = rig.runtime.receive(
                        rig.connected.session, rig.connected.answer(rig.clock, follow)
                    )
                    assert receipt is await asyncio.wait_for(accepted, WAIT_S)
            finally:
                if not future.done():
                    # Caller cleanup only after the causal assertion; no runtime ACK is minted.
                    future.cancel()

    asyncio.run(run())


def test_post_read_monotonic_expiry_cannot_debit_inside_the_original_utc_deadline(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            job = rig.decision()
            original_utc = job.request.deadline_utc_ns
            future = rig.submit(job)
            original_mono = await asyncio.wait_for(rig.reader.entered.get(), WAIT_S)
            rig.no_debit_or_send(job)
            divergence = 20 * NS_PER_MS
            rig.clock.advance_ns(original_utc - rig.clock.now_utc_ns() + divergence // 2)
            rig.clock.step_utc_ns(-divergence)
            assert rig.clock.monotonic_ns() > original_mono
            assert rig.clock.now_utc_ns() < original_utc
            assert job.request.deadline_utc_ns == original_utc
            rig.reader.release.set()
            await asyncio.wait_for(rig.reader.settled.get(), WAIT_S)
            if rig.dispatches(job):
                # The buggy source really dispatches. Consume its exact matching unit result
                # before the refusal assertion, preserving that charged journal history.
                await rig.complete(job, future)
            with pytest.raises(RuntimeRefusedError) as refused:
                await asyncio.wait_for(future, WAIT_S)
            assert refused.value.code == "DEADLINE_ELAPSED"
            rig.no_debit_or_send(job)
            assert rig.reader.deadlines == [original_mono]

    asyncio.run(run())


def test_repeated_close_retains_the_original_read_cleanup_failure(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        reader = InterruptedReader()
        async with ready(tmp_path, owned_status_files, reader=reader) as rig:
            job = rig.decision()
            future = rig.submit(job)
            await asyncio.wait_for(reader.entered.get(), WAIT_S)
            failure = RuntimeError("unit repeated-close read cleanup failed")
            reader.cleanup_error = failure
            with pytest.raises((RuntimeError, BaseExceptionGroup)) as first:
                await asyncio.wait_for(rig.runtime.close(), WAIT_S)
            assert contains_error(first.value, failure)
            assert future.done()
            assert reader.cancelled.is_set()
            rig.no_debit_or_send(job)
            original_journal = rig.journal.replay()
            with pytest.raises((RuntimeError, BaseExceptionGroup)) as repeated:
                await asyncio.wait_for(rig.runtime.close(), WAIT_S)
            assert repeated.value is first.value
            assert contains_error(repeated.value, failure)
            assert rig.journal.replay() == original_journal
            rig.no_debit_or_send(job)

    asyncio.run(run())


def test_pending_reader_rechecks_original_failure_latch_before_debit(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            # Original session/physical STATUS and initial canary were completed by ready().
            probe = rig.connected.probe(rig.clock, index=1)
            probe_future = rig.submit(probe)
            frame = await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
            assert frame.verb is LinkVerb.PROBE_CANARY
            assert frame.body == probe.request
            job = rig.decision()
            original_deadline = job.request.deadline_utc_ns
            future = rig.submit(job)
            deadline = await asyncio.wait_for(rig.reader.entered.get(), WAIT_S)
            status = rig.runtime._status_completed[(P, rig.connected.account)]
            primary = LookupError("declared post-canary serialization failure DATA")

            def fail_verdict(*_args: object, **_kwargs: object) -> CanaryVerdictRecordV1:
                raise primary

            # Existing CanaryVerdict failure seam: the actual receive/accepted branch runs.
            # Restore it before the blocked reader returns; do not set a Runtime flag.
            with monkeypatch.context() as fault:
                fault.setattr(runtime_module, "CanaryVerdictRecordV1", fail_verdict)
                with pytest.raises(LookupError) as caught:
                    rig.runtime.receive(
                        rig.connected.session, rig.connected.answer(rig.clock, probe)
                    )
                assert caught.value is primary
            assert rig.runtime._broken
            assert not rig.runtime.available
            assert rig.runtime._sessions.get(P) is rig.connected.session
            assert rig.runtime._status_completed[(P, rig.connected.account)] is status
            assert (P, rig.connected.account, probe.request.model_id) in rig.runtime._canaries
            assert not future.done()
            assert not probe_future.done()
            assert any(
                isinstance(entry.record, AiCallRecord)
                and entry.record.request_id == probe.request.request_id
                for entry in rig.journal.replay()
            )
            rig.no_debit_or_send(job, baseline_hour=2)
            rig.reader.release.set()
            with pytest.raises(RuntimeRefusedError) as refused:
                await asyncio.wait_for(future, WAIT_S)
            assert refused.value.code == "BRAIN_OWNER_FAILED"
            await asyncio.wait_for(rig.reader.settled.get(), WAIT_S)
            await asyncio.wait_for(rig.retired.wait(), WAIT_S)
            assert job.request.deadline_utc_ns == original_deadline
            assert rig.reader.deadlines == [deadline]
            rig.no_debit_or_send(job, baseline_hour=2)

    asyncio.run(run())
