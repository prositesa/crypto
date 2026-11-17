"""C24 actual queue/journal repair mechanics with synthetic contexts/channels only.

No actual charter, provider identity, release, inference or native peer authority
comes from these unit fixtures. Production's SI6 preparer remains unavailable.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_cycle import activate_probe, policy
from tests.unit.brain.test_runtime import Channel, answer, owner, probe
from tests.unit.service import brain_status_fixture as status_data
from trader.agent.brain.budget import BudgetRefusedError
from trader.agent.brain.cycle import BrainCycleEngine, CyclePolicy
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, BrainRuntime, Session
from trader_domain.brain_catalog import Role
from trader_domain.brain_context import prepare_grounded_context
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_outputs import SchemaMode
from trader_domain.brain_records import (
    AiCallRecord,
    AiDispatchRecord,
    CheckStatus,
    CycleFinishedRecord,
    CycleRequestState,
    JournalRecord,
    PredictionRecord,
)
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallOutcome, LinkFrame
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.agent.brain.routing import ForecastRoute
    from trader_domain.brain_context import PreparedGroundedContext
    from trader_domain.brain_pack import EvidencePack


class Preparer:
    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.messages: list[str | None] = []
        self.requests: list[BrainCallRequest] = []
        self.pack_shas: list[str] = []

    def __call__(
        self,
        route: ForecastRoute,
        cycle_id: str,
        pack: EvidencePack,
        deadline_utc_ns: int,
        attempt: int,
        repair_message: str | None,
    ) -> PreparedGroundedContext:
        self.messages.append(repair_message)
        self.pack_shas.append(pack.content_sha256())
        original = packs.call_request(pack)
        fields = {name: getattr(original, name) for name in BrainCallRequest.model_fields}
        fields.update(
            request_id=request_id_of(
                cycle_id,
                Role.FORECASTER,
                route.provider_id,
                0 if attempt and self.mode == "wrong_id" else attempt,
            ),
            cycle_id=cycle_id,
            account_id=route.account_id,
            model_id=route.model_id,
            deadline_utc_ns=deadline_utc_ns,
        )
        if repair_message is not None and self.mode != "missing_message":
            fields["user_text"] = original.user_text + "\nVALIDATOR_MESSAGE:\n" + repair_message
        request = BrainCallRequest.model_validate(fields, strict=True)
        self.requests.append(request)
        return prepare_grounded_context(
            route.provider_id, request, pack, mode=SchemaMode.NATIVE, symbol=None
        )


@dataclass
class Rig:
    clock: ManualClock
    journal: BrainJournal
    runtime: BrainRuntime
    channel: Channel
    session: Session
    pack: EvidencePack
    preparer: Preparer
    engine: BrainCycleEngine
    policies: list[CyclePolicy]
    builds: list[int]
    account: str


@asynccontextmanager
async def rig(tmp_path: Path, mode: str) -> AsyncIterator[Rig]:
    clock = ManualClock(old.AT_NS)
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        runtime = owner(journal, clock, charter=True)
        with pytest.MonkeyPatch.context() as patch:
            root = status_data.provision_owned_status_files(tmp_path, patch)
            async with status_data.owned_runtime(runtime, root, tmp_path) as owner_data:
                channel = Channel(journal)
                connected = await owner_data.connect(channel)
                session = connected.session
                await activate_probe(runtime, channel, session, clock, completed=connected)
                pack = packs.evidence_pack(as_of_ms=packs.AS_OF_MS + 20_000)
                preparer = Preparer(mode)
                policies, builds = [policy()], []

                def build(cut: int, _symbols: tuple[str, ...]) -> PackBuild:
                    builds.append(cut)
                    return PackBuild(pack, ())

                engine = BrainCycleEngine(
                    runtime,
                    clock,
                    build_pack=build,
                    exchange_ms=lambda: pack.as_of_exch_ms,
                    policy=lambda: policies[0],
                    prepare=preparer,
                )
                try:
                    yield Rig(
                        clock,
                        journal,
                        runtime,
                        channel,
                        session,
                        pack,
                        preparer,
                        engine,
                        policies,
                        builds,
                        connected.account,
                    )
                finally:
                    await engine.close()
                    await runtime.close()


def reply(r: Rig, frame: LinkFrame, raw: str, *, quota: bool = False) -> None:
    assert type(frame.body) is BrainCallRequest
    job = BrainJob(
        P,
        frame.body,
        None,
        None,
        0,
        1 if frame.body.request_id == request_id_of(packs.CYCLE, Role.FORECASTER, P, 1) else 0,
        r.pack,
        None,
    )
    result = answer(
        r.clock,
        job,
        account_id=job.request.account_id,
        output_json=None if quota else raw,
        output_sha256=None if quota else hashlib.sha256(raw.encode()).hexdigest(),
        outcome=CallOutcome.ABSTAIN if quota else CallOutcome.OK,
        reason=BrainReason.QUOTA_EXHAUSTED if quota else None,
        quota_until_utc_ns=r.clock.now_utc_ns() + 900 * NS_PER_S if quota else None,
    )
    assert r.runtime.receive(r.session, result) is not None


def observed(
    r: Rig,
) -> tuple[
    tuple[JournalRecord, ...],
    tuple[AiCallRecord, ...],
    tuple[AiDispatchRecord, ...],
    CycleFinishedRecord,
]:
    records = tuple(e.record for e in r.journal.replay())
    calls = tuple(
        row for row in records if type(row) is AiCallRecord and row.cycle_id == packs.CYCLE
    )
    debits = tuple(
        row for row in records if type(row) is AiDispatchRecord and row.cycle_id == packs.CYCLE
    )
    terminal = records[-1]
    assert type(terminal) is CycleFinishedRecord
    return records, calls, debits, terminal


@pytest.mark.parametrize(
    "mode",
    [
        "repair_valid",
        "repair_invalid",
        "stale",
        "quota",
        "deadline",
        "disabled",
        "missing_message",
        "wrong_id",
        "max_repair_zero",
    ],
)
def test_only_one_core_invalid_repair_uses_original_pack_deadline_and_exact_message(
    tmp_path: Path, mode: str
) -> None:
    async def run() -> None:
        async with rig(tmp_path, mode) as r:
            task = asyncio.create_task(r.engine.run_boundary(packs.AS_OF_MS))
            first = await asyncio.wait_for(r.channel.sent.get(), 1)
            raw = json.dumps({"not": "a forecast"})
            if mode == "stale":
                stale = packs.forecast_answer(r.pack)
                stale["pack_hash"] = "pk_" + "f" * 16
                raw = json.dumps(stale)
            elif mode == "deadline":
                r.clock.advance_ns(300 * NS_PER_S)
            elif mode == "disabled":
                r.policies[0] = replace(policy(), enabled=False)
            elif mode == "max_repair_zero":
                r.policies[0] = replace(policy(), max_repair=0)
            reply(r, first, raw, quota=mode == "quota")
            if mode in {"repair_valid", "repair_invalid"}:
                second = await asyncio.wait_for(r.channel.sent.get(), 1)
                assert type(first.body) is BrainCallRequest
                assert type(second.body) is BrainCallRequest
                assert second.body.request_id == request_id_of(packs.CYCLE, Role.FORECASTER, P, 1)
                assert second.body.deadline_utc_ns == first.body.deadline_utc_ns
                assert second.body.pack_sha256 == first.body.pack_sha256
                assert second.body.account_id == first.body.account_id
                assert second.body.model_id == first.body.model_id
                reply(
                    r,
                    second,
                    json.dumps(packs.forecast_answer(r.pack)) if mode == "repair_valid" else raw,
                )
            result = await asyncio.wait_for(task, 1)
            records, calls, debits, terminal = observed(r)
            actual_repair = mode in {"repair_valid", "repair_invalid"}
            assert len(calls) == (2 if actual_repair else 1)
            assert len(debits) == (2 if actual_repair else 1)
            assert r.runtime.budget.view(P).hour == (3 if actual_repair else 2)
            assert not r.channel.sent.qsize()
            assert len(r.builds) == 1
            assert set(r.preparer.pack_shas) == {r.pack.content_sha256()}
            assert all(row.attempt <= 1 for row in terminal.requests)
            if actual_repair or mode in {"missing_message", "wrong_id"}:
                assert calls[0].check is CheckStatus.ABSTAIN
                assert calls[0].check_reason is BrainReason.INVALID_OUTPUT
                assert r.preparer.messages == [None, calls[0].check_message]
            else:
                assert r.preparer.messages == [None]
            if mode in {"missing_message", "wrong_id"}:
                refused = next(row for row in terminal.requests if row.attempt == 1)
                assert refused.state is CycleRequestState.LOCAL_REFUSAL
                assert refused.result_record_hash is None
            assert len(result.prediction_ids) == (2 if mode == "repair_valid" else 0)
            assert sum(type(row) is PredictionRecord for row in records) == len(
                result.prediction_ids
            )
            r.engine.recover()

    asyncio.run(run())


def test_actual_budget_admits_one_same_context_core_invalid_repair(tmp_path: Path) -> None:
    async def run() -> None:
        async with rig(tmp_path, "budget-baseline") as r:
            route = r.runtime.forecast_routes()[0]
            original = r.preparer(
                route, packs.CYCLE, r.pack, r.clock.now_utc_ns() + 300 * NS_PER_S, 0, None
            ).outbound_request()
            future = r.runtime.submit(BrainJob(P, original, None, None, 0, 0, r.pack, None))
            frame = await asyncio.wait_for(r.channel.sent.get(), 1)
            reply(r, frame, json.dumps({"not": "a forecast"}))
            receipt = await future
            assert receipt is not None
            actual = next(
                e.record for e in r.journal.replay() if e.record_hash == receipt.journal_hash
            )
            assert type(actual) is AiCallRecord
            assert actual.check is CheckStatus.ABSTAIN
            assert actual.check_reason is BrainReason.INVALID_OUTPUT
            source = next(
                e.record
                for e in r.journal.replay()
                if type(e.record) is AiDispatchRecord and e.record.request_id == original.request_id
            )
            assert type(source) is AiDispatchRecord
            fields = {name: getattr(source, name) for name in AiDispatchRecord.model_fields}
            fields.update(
                request_id=request_id_of(packs.CYCLE, Role.FORECASTER, P, 1),
                attempt=1,
                prompt_sha256="e" * 64,
            )
            candidate = AiDispatchRecord.model_validate(fields, strict=True)
            # Reservation/accounting only. This call is not a send/delivery proof.
            reserved = r.runtime.budget.reserve(candidate)
            assert reserved.request_id == candidate.request_id
            assert r.runtime.budget.view(P).hour == 3
            assert r.runtime.budget.view(P).in_flight == 1
            assert r.channel.sent.empty()

    asyncio.run(run())


async def invalid_candidate(r: Rig, *, parsed: bool = False) -> AiDispatchRecord:
    route = r.runtime.forecast_routes()[0]
    request = r.preparer(
        route, packs.CYCLE, r.pack, r.clock.now_utc_ns() + 300 * NS_PER_S, 0, None
    ).outbound_request()
    future = r.runtime.submit(BrainJob(P, request, None, None, 0, 0, r.pack, None))
    frame = await asyncio.wait_for(r.channel.sent.get(), 1)
    reply(r, frame, json.dumps(packs.forecast_answer(r.pack) if parsed else {"not": "forecast"}))
    await future
    original = next(
        e.record
        for e in r.journal.replay()
        if type(e.record) is AiDispatchRecord and e.record.request_id == request.request_id
    )
    assert type(original) is AiDispatchRecord
    fields = {name: getattr(original, name) for name in AiDispatchRecord.model_fields}
    fields.update(
        request_id=request_id_of(packs.CYCLE, Role.FORECASTER, P, 1),
        attempt=1,
        prompt_sha256="e" * 64,
    )
    return AiDispatchRecord.model_validate(fields, strict=True)


@pytest.mark.parametrize(
    "attack",
    [
        "context",
        "generation",
        "charter",
        "model",
        "account",
        "pack",
        "deadline",
        "schema",
        "parsed",
    ],
)
def test_repair_attempt_number_cannot_borrow_another_context_or_a_valid_original(
    tmp_path: Path, attack: str
) -> None:
    async def run() -> None:
        async with rig(tmp_path, "negative") as r:
            candidate = await invalid_candidate(r, parsed=attack == "parsed")
            fields = {name: getattr(candidate, name) for name in AiDispatchRecord.model_fields}
            if attack == "context":
                fields["context_sha256"] = "f" * 64
            elif attack == "generation":
                fields["context_generation"] += 1
            elif attack == "charter":
                fields["charter_sha256"] = "f" * 64
            elif attack == "model":
                fields["model_id"] = "claude-opus-4-1"
            elif attack == "account":
                fields["account_id"] = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
            elif attack == "pack":
                fields.update(pack_sha256="f" * 64, pack_ref="pk_" + "f" * 16)
            elif attack == "deadline":
                fields["deadline_utc_ns"] += 1
            elif attack == "schema":
                fields["output_schema_id"] = "brain.advisor.v1"
            offered = AiDispatchRecord.model_validate(fields, strict=True)
            before = r.journal.replay()
            with pytest.raises(BudgetRefusedError) as error:
                r.runtime.budget.reserve(offered)
            assert error.value.reason is BrainReason.PACING_DEFERRED
            assert r.journal.replay() == before
            assert r.runtime.budget.view(P).hour == 2

    asyncio.run(run())


@pytest.mark.parametrize("guard", ["cap", "min_gap", "slot", "quota", "clock"])
def test_proven_invalid_repair_preserves_real_caps_gap_slot_quota_and_clock(
    tmp_path: Path, guard: str
) -> None:
    async def run() -> None:
        async with rig(tmp_path, "hardguards") as r:
            candidate = await invalid_candidate(r)
            expected = BrainReason.PACING_DEFERRED
            if guard in {"cap", "min_gap"}:
                limits = r.runtime.settings.budget(P)
                limits = (
                    replace(limits, max_calls_hour=2)
                    if guard == "cap"
                    else replace(limits, min_gap_s=20)
                )
                r.runtime.budget.configure(replace(r.runtime.settings, budgets=(limits,)))
            elif guard in {"slot", "quota"}:
                pending = r.runtime.submit(probe(r.clock, 1, account=r.account))
                frame = await asyncio.wait_for(r.channel.sent.get(), 1)
                if guard == "quota":
                    reply(r, frame, "", quota=True)
                    await pending
                    expected = BrainReason.QUOTA_EXHAUSTED
                else:
                    # The actual unrelated reservation remains pending, not refunded.
                    expected = BrainReason.SLOT_BUSY
            else:
                r.clock.step_utc_ns(NS_PER_S)
                expected = BrainReason.STALE_RESPONSE
            before = r.journal.replay()
            with pytest.raises(BudgetRefusedError) as error:
                r.runtime.budget.reserve(candidate)
            assert error.value.reason is expected
            assert r.journal.replay() == before

    asyncio.run(run())
