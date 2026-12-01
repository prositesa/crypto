"""Actual Core idle activity plus explicit V3 history DATA, never native authority.

The existing unit STATUS/files and deterministic waiter remain the input ports.
No provider call, real charter, ordinary V3 writer or restored readiness is claimed.
"""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.management_builders import management_reply
from tests.unit.brain.test_cycle import policy
from tests.unit.brain.test_management_runtime import management_job, management_runtime
from tests.unit.brain.test_reader10_union import observed, ordinary_samples
from tests.unit.brain.test_runtime import Channel
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import canary_status_fixture as data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing explicit unit-file custody fixture.
from trader.agent.brain.canary_schedule_history import CanaryScheduleHistory
from trader.agent.brain.cycle import BrainCycleEngine
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, CoreInvocationProducer
from trader.config.secret_scan import looks_like_secret
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile, snapshot
from trader.sys.service.brain_canary import HumanCanaryOwner
from trader.sys.service.brain_canary_schedule import AutomaticCanaryOwner
from trader_domain import brain_records as r
from trader_domain.brain_canary_schedule import (
    IDLE_NS,
    CanaryTrigger,
    due_after,
    scheduled_canary_scope_id_of,
)
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_context import prepare_grounded_context
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_outputs import SchemaMode
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainInvocationV1,
    BrainInvocationV2,
    ManagementCallRequest,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.agent.brain.routing import ForecastRoute
    from trader_domain.brain_context import PreparedGroundedContext
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_wire import LinkFrame

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


class TimeDataWaiter:
    """Existing backoff fixture's Clock/Event port, without unrelated test imports."""

    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.gate = asyncio.Event()

    async def __call__(self, event: asyncio.Event, delay: int | None) -> None:
        if event.is_set():
            return
        if delay is None:
            await event.wait()
        else:
            await self.gate.wait()
            self.gate.clear()

    def advance(self, duration: int) -> None:
        self.clock.advance_ns(duration)
        self.gate.set()


@asynccontextmanager
async def idle_world(
    tmp_path: Path, root: Path
) -> AsyncIterator[tuple[data.CodexRig, AutomaticCanaryOwner, TimeDataWaiter]]:
    """Same concrete canary owners, with declared unit charter DATA for DECISION."""
    clock = ManualClock(old.AT_NS)
    journal_dir, settings_dir = tmp_path / "journal", tmp_path / "settings"
    journal_dir.mkdir(mode=0o700)
    settings_dir.mkdir(mode=0o700)
    base = data._base(model_set=True)
    settings, models = snapshot(base)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            settings,
            {data.P: replace(CODEX_SPEC, tree_sha256=data.TREE)},
            models,
            prompt_guard=looks_like_secret,
            charter_hash=lambda: hashlib.sha256(
                b"public unit charter DATA, no native custody"
            ).hexdigest(),
        )
        contexts = AccountContextPublisher(journal, clock, status_data._IdentityData())
        runtime.bind_login_contexts(contexts)
        runtime.bind_status_contexts(contexts)
        producer = CoreInvocationProducer(journal, clock, publisher=contexts)
        runtime.bind_invocations(producer)
        files = SettingsFile(settings_dir, journal, base)
        admin = BrainAdmin(base, runtime, files, contexts=contexts)
        human = HumanCanaryOwner(runtime, files, contexts, producer)
        admin.bind_canary(human)
        channel = Channel(journal)
        waiter = TimeDataWaiter(clock)
        automatic = AutomaticCanaryOwner(human, waiter=waiter)
        admin.bind_canary_event(automatic.event)
        try:
            session, account = await data._connect(
                runtime, admin, files, contexts, channel, root, model_set=True
            )
            await runtime.start()
            human.start()
            automatic.start()
            yield (
                data.CodexRig(
                    clock,
                    journal,
                    runtime,
                    files,
                    admin,
                    contexts,
                    producer,
                    human,
                    channel,
                    account,
                    session,
                ),
                automatic,
                waiter,
            )
        finally:
            automatic.begin_close()
            waiter.gate.set()
            try:
                await automatic.close()
            finally:
                human.close()
                try:
                    await runtime.close()
                finally:
                    files.close()


async def complete_probe(
    rig: data.CodexRig, automatic: AutomaticCanaryOwner, frame: LinkFrame
) -> None:
    assert isinstance(frame.body, BrainInvocationV1)
    issued = automatic._calls[data.P]
    text = canonical_bytes({"ok": True, "echo": issued.job.probe_echo}).decode("ascii")
    result = old.call_result(
        request_id=frame.body.request.request_id,
        provider_id=data.P,
        account_id=rig.account,
        model=data.MODEL,
        model_reported=data.MODEL,
        cli_version=rig.session.hello.cli_version,
        output_json=text,
        output_sha256=hashlib.sha256(text.encode("ascii")).hexdigest(),
        started_utc_ns=rig.clock.now_utc_ns(),
        received_utc_ns=rig.clock.now_utc_ns(),
        latency_ms=0,
    )
    receipt = rig.runtime.receive(rig.session, result)
    assert receipt is await asyncio.wait_for(issued.future, WAIT_S)
    assert receipt is not None


def prepare_forecast(
    route: ForecastRoute,
    cycle_id: str,
    pack: EvidencePack,
    deadline_utc_ns: int,
    attempt: int,
    repair_message: str | None,
) -> PreparedGroundedContext:
    request = BrainCallRequest.model_validate(
        {
            **packs.call_request(pack).model_dump(mode="python"),
            "request_id": request_id_of(cycle_id, Role.FORECASTER, route.provider_id, attempt),
            "cycle_id": cycle_id,
            "account_id": route.account_id,
            "model_id": route.model_id,
            "deadline_utc_ns": deadline_utc_ns,
        },
        strict=True,
    )
    assert repair_message is None
    return prepare_grounded_context(
        route.provider_id, request, pack, mode=SchemaMode.NATIVE, symbol=None
    )


async def complete_decision(
    rig: data.CodexRig, *, secret: bool
) -> tuple[r.JournalEntry, r.JournalEntry]:
    pack = packs.evidence_pack(as_of_ms=packs.AS_OF_MS + 20_000)
    engine = BrainCycleEngine(
        rig.runtime,
        rig.clock,
        build_pack=lambda _cut, _symbols: PackBuild(pack, ()),
        exchange_ms=lambda: pack.as_of_exch_ms,
        policy=policy,
        prepare=prepare_forecast,
    )
    task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
    try:
        frame = await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
        assert isinstance(frame.body, BrainInvocationV2)
        request, context = frame.body.request, frame.body.context
        assert isinstance(request, BrainCallRequest)
        debit = next(
            e for e in rig.journal.replay() if e.record_hash == context.dispatch_record_hash
        )
        assert isinstance(debit.record, r.AiDispatchRecord)
        assert context.expected_charter_sha256 == debit.record.charter_sha256
        assert context.start_nonce == rig.session.hello.start_nonce
        remaining = request.deadline_utc_ns - rig.clock.now_utc_ns()
        gap = remaining // 2
        assert gap > 0
        rig.clock.advance_ns(gap)
        assert rig.clock.now_utc_ns() < request.deadline_utc_ns
        document = packs.forecast_answer(pack)
        if secret:
            document["provider_note"] = "tvk1.union-public-synthetic"
        text = canonical_bytes(document).decode("ascii")
        native = old.call_result(
            request_id=request.request_id,
            provider_id=data.P,
            account_id=rig.account,
            model=data.MODEL,
            model_reported=data.MODEL,
            cli_version=CODEX_SPEC.version_pin,
            output_json=text,
            output_sha256=hashlib.sha256(text.encode("ascii")).hexdigest(),
            started_utc_ns=debit.record.at_utc_ns,
            received_utc_ns=rig.clock.now_utc_ns(),
            latency_ms=gap // NS_PER_MS,
        )
        receipt = rig.runtime.receive(rig.session, native)
        assert receipt is not None
        assert (await asyncio.wait_for(task, WAIT_S)).state == "COMPLETE"
        completed = next(e for e in rig.journal.replay() if e.record_hash == receipt.journal_hash)
        assert isinstance(completed.record, r.AiCallRecordV4 if secret else r.AiCallRecord)
        assert completed.record.at_utc_ns > debit.record.at_utc_ns
        assert rig.runtime.budget.view(data.P).in_flight == 0
        return debit, completed
    finally:
        await engine.close()


def assert_idle(
    journal: BrainJournal, provider: ProviderId, account: str, completed: r.JournalEntry
) -> None:
    before = journal.replay()
    candidate = CanaryScheduleHistory(journal).idle(provider, account)
    assert candidate is not None
    assert candidate.trigger is CanaryTrigger.IDLE24H
    assert candidate.source.record_hash == completed.record_hash
    assert candidate.due_utc_ns == due_after(completed.record.at_utc_ns, IDLE_NS)
    assert journal.replay() == before


@pytest.mark.parametrize("secret", [False, True])
def test_actual_ordinary_completion_owns_idle_source_after_physical_reopen(
    tmp_path: Path, owned_status_files: Path, secret: bool
) -> None:
    async def run() -> tuple[ManualClock, str, r.JournalEntry]:
        async with idle_world(tmp_path, owned_status_files) as (rig, automatic, _waiter):
            await complete_probe(
                rig, automatic, await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
            )
            _debit, completed = await complete_decision(rig, secret=secret)
            assert_idle(rig.journal, data.P, rig.account, completed)
            assert rig.channel.sent.empty()
            return rig.clock, rig.account, completed

    clock, account, completed = asyncio.run(run())
    with BrainJournal.open(
        tmp_path / "journal", clock, state_digest=provider_state_digest
    ) as journal:
        assert_idle(journal, data.P, account, completed)


def test_automatic_owner_waits_for_v4_completion_idle_due_instead_of_debit_due(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with idle_world(tmp_path, owned_status_files) as (rig, automatic, waiter):
            await complete_probe(
                rig, automatic, await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
            )
            debit, completed = await complete_decision(rig, secret=True)
            original = automatic._calls[data.P]
            before = rig.journal.replay()
            waiter.advance(due_after(debit.record.at_utc_ns, IDLE_NS) - rig.clock.now_utc_ns())
            automatic.consume()
            assert automatic._calls[data.P] is original
            assert rig.channel.sent.empty()
            assert rig.journal.replay() == before
            waiter.advance(due_after(completed.record.at_utc_ns, IDLE_NS) - rig.clock.now_utc_ns())
            automatic.consume()
            frame = await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
            assert isinstance(frame.body, BrainInvocationV1)
            # The just-dispatched probe is new activity; its cycle retains the
            # earlier original completion source in the actual native request.
            assert frame.body.request.cycle_id == scheduled_canary_scope_id_of(
                CanaryTrigger.IDLE24H, completed.record_hash
            )
            await complete_probe(rig, automatic, frame)
            assert (
                len([e for e in rig.journal.replay() if isinstance(e.record, r.AiDispatchRecord)])
                == 3
            )
            assert rig.runtime.budget.view(data.P).in_flight == 0

    asyncio.run(run())


def test_actual_management_v2_completion_owns_idle_source_after_reopen(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> tuple[ManualClock, str, r.JournalEntry]:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            assert isinstance(job.request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            frame = await rig.frame()
            debit = next(
                e
                for e in rig.journal.replay()
                if e.record_hash == frame.context.dispatch_record_hash
            )
            assert isinstance(debit.record, r.AiDispatchRecordV2)
            rig.clock.advance_ns((job.request.deadline_utc_ns - rig.clock.now_utc_ns()) // 2)
            assert rig.clock.now_utc_ns() < job.request.deadline_utc_ns
            receipt = rig.runtime.receive(
                rig.connected.session, rig.answer(job, management_reply(job.request.pack_ref))
            )
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            completed = next(
                e for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
            )
            assert isinstance(completed.record, r.AiCallRecordV2)
            assert completed.record.at_utc_ns > debit.record.at_utc_ns
            assert_idle(rig.journal, debit.record.provider_id, rig.connected.account, completed)
            return rig.clock, rig.connected.account, completed

    clock, account, completed = asyncio.run(run())
    with BrainJournal.open(
        tmp_path / "journal", clock, state_digest=provider_state_digest
    ) as journal:
        assert isinstance(completed.record, r.AiCallRecordV2)
        assert_idle(journal, completed.record.result.provider_id, account, completed)


def test_external_v3_history_completion_owns_idle_source_after_reopen(tmp_path: Path) -> None:
    """Typed external history and physical recovery only; no ordinary V3 producer claim."""
    clock = ManualClock(old.AT_NS, NS_PER_S)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        templates = ordinary_samples(old.sample_records())
        start = journal.append(templates[r.RecordKind.CYCLE_STARTED, 3])
        planned = journal.append(
            r.AiCallPlannedRecord.model_validate(
                {
                    **templates[r.RecordKind.AI_CALL_PLANNED, 1].body(),
                    "started_record_hash": start.record_hash,
                },
                strict=True,
            )
        )
        assert isinstance(planned.record, r.AiCallPlannedRecord)
        debit = journal.append(
            r.AiDispatchRecordV3.model_validate(
                {
                    **templates[r.RecordKind.AI_DISPATCH, 3].body(),
                    "planned_record_hash": planned.record_hash,
                    "prompt_sha256": planned.record.prompt_sha256,
                    "deadline_utc_ns": planned.record.request.deadline_utc_ns,
                },
                strict=True,
            )
        )
        assert isinstance(debit.record, r.AiDispatchRecordV3)
        clock.advance_ns((debit.record.deadline_utc_ns - clock.now_utc_ns()) // 2)
        template = templates[r.RecordKind.AI_CALL, 3]
        assert isinstance(template, r.AiCallRecordV3)
        native = template.result.model_dump(mode="python")
        native.update(
            started_utc_ns=debit.record.at_utc_ns, received_utc_ns=clock.now_utc_ns(), latency_ms=0
        )
        completed = journal.append(
            r.AiCallRecordV3.model_validate(
                {
                    **template.body(),
                    "at_utc_ns": clock.now_utc_ns(),
                    "result": native,
                    "prompt_sha256": debit.record.prompt_sha256,
                    "deadline_utc_ns": debit.record.deadline_utc_ns,
                    "dispatch_record_hash": debit.record_hash,
                    "received": observed(clock),
                },
                strict=True,
            )
        )
        assert_idle(journal, debit.record.provider_id, debit.record.account_id, completed)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        assert_idle(journal, debit.record.provider_id, debit.record.account_id, completed)
