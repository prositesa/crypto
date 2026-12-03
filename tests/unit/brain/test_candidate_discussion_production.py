"""Real production owner handoff over declared public unit DATA.

Actual account, STATUS, PROBE, native request/hash/result and physical-journal
fixtures are reused. Market/clock/transport inputs remain unit DATA: these
controls grant no native CLI, charter custody, PAPER or financial authority.
No Candidate, opening or Decision is inserted by a test.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager, suppress
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.record_builders import timing_records
from tests.unit.brain.test_candidate_production import (
    complete_production_boundary,
    declared_answer,
)
from tests.unit.brain.test_hb1_actual_producers import (
    ProducerWorld,
    Q,
    native_answer,
    select_paper,
    world,
)
from tests.unit.brain.test_hb1_final_fallback import MODEL, TREE, R, accepted_probe, connect_grok
from tests.unit.brain.test_original_timing_runtime import WAIT_S
from tests.unit.config.support import HUMAN, row
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Actual opt-in STATUS fixture.
from tests.unit.service.canary_status_fixture import MODEL as CODEX_MODEL
from tests.unit.service.test_brain_daily_snapshots import UnitObservedTime
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.pool import original_call_plan
from trader.agent.brain.providers_state import provider_state_digest
from trader.config.brain_keys import (
    AI_EARLY_CADENCE_S,
    AI_EARLY_CYCLE_OFFSET_S,
    AI_EARLY_ENABLED,
    AI_EARLY_FORECAST_DEADLINE_S,
    AI_EARLY_HORIZONS_S,
    AI_EARLY_SYMBOLS,
    DEBATE_DEDUPE_S,
    DEBATE_DRIFT_SIGMA,
    DEBATE_MAX_PER_DAY,
    DEBATE_ROUNDS,
    ENSEMBLE_CANDIDATE_MIN_EDGE,
    ENSEMBLE_MODE,
    ENSEMBLE_POOL_MIN_OK,
    MIN_GAP_KEYS,
    MODEL_KEYS,
    RAMP_KEYS,
)
from trader.sys.service.brain_cycle import cycle_policy, production_cycle
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import OutcomeKind
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    CandidateRecord,
    CycleFinishedRecord,
    CyclePolicySnapshotV1,
    CycleStartedRecordV3,
    DecisionRecordV3,
    EpisodeOpenedRecord,
    GateVerdict,
    JournalEntry,
    PoolRecord,
    RecordKind,
    read_entry,
)
from trader_domain.brain_specs import GROK_SPEC
from trader_domain.brain_wire import BrainCallRequest, LinkVerb
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.agent.brain.cycle import BrainCycleEngine
    from trader_domain.clock import ManualClock


@asynccontextmanager
async def production_world(
    path: Path,
    root: Path,
    *,
    with_marks: bool = True,
    paper_book: bool = True,
    clock: ManualClock | None = None,
    native_invocations: bool = False,
) -> AsyncIterator[tuple[ProducerWorld, BrainCycleEngine, EvidencePack, int]]:
    rows = (
        *(
            row(MODEL_KEYS[R, group], json.dumps(MODEL), actor=HUMAN)
            for group in ("forecaster", "advisor")
        ),
        *(
            row(MODEL_KEYS[Q, group], json.dumps(CODEX_MODEL), actor=HUMAN)
            for group in ("advisor", "final")
        ),
        row(MIN_GAP_KEYS[R], "0", actor=HUMAN),
        row(RAMP_KEYS[R], "false", actor=HUMAN),
        row(AI_EARLY_ENABLED, "true", actor=HUMAN),
        row(AI_EARLY_SYMBOLS, '["BTCUSDT"]', actor=HUMAN),
        row(AI_EARLY_HORIZONS_S, "[3600,14400]", actor=HUMAN),
        row(AI_EARLY_CYCLE_OFFSET_S, "30", actor=HUMAN),
        row(AI_EARLY_FORECAST_DEADLINE_S, "600", actor=HUMAN),
        row(AI_EARLY_CADENCE_S, "1800", actor=HUMAN),
        row(ENSEMBLE_POOL_MIN_OK, "1", actor=HUMAN),
        row(ENSEMBLE_MODE, '"DISCUSSION"', actor=HUMAN),
        row(ENSEMBLE_CANDIDATE_MIN_EDGE, '"0.15"', actor=HUMAN),
        row(DEBATE_ROUNDS, "1", actor=HUMAN),
        row(DEBATE_MAX_PER_DAY, "12", actor=HUMAN),
        row(DEBATE_DEDUPE_S, "3600", actor=HUMAN),
        row(DEBATE_DRIFT_SIGMA, '"0.4"', actor=HUMAN),
    )
    async with world(
        path,
        root,
        mixed=True,
        extra_specs=(replace(GROK_SPEC, tree_sha256=TREE),),
        extra_rows=rows,
        initial_snapshots=False,
        bind_paper_origin=True,
        clock=clock,
        native_invocations=native_invocations,
    ) as given:
        await connect_grok(given, root, native_invocations=native_invocations)
        if paper_book:
            origin = select_paper(given)
            assert given.files.current_paper_origin() == origin
            # The final HUMAN settings write invalidates every earlier canary.
            # Restore readiness through distinct actual PROBEs, never fixture flags.
            for provider in (ProviderId.CLAUDE_CLI, Q, R):
                active = AccountBook.of(given.journal).current(provider, given.clock.now_utc_ns())
                assert active is not None
                await accepted_probe(
                    given,
                    provider,
                    active.account_id,
                    index=2,
                    native_invocations=native_invocations,
                )
        assert {route.provider_id for route in given.runtime.forecast_routes()} == {
            ProviderId.CLAUDE_CLI,
            Q,
            R,
        }
        await given.cycle.close()
        facts = given.pack.facts_of("BTCUSDT")
        assert facts is not None
        pack = EvidencePack.seal(as_of_exch_ms=given.pack.as_of_exch_ms, symbols=(facts,))
        given.store.put(pack)

        def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
            assert (cut, symbols) == (pack.as_of_exch_ms, pack.symbol_names())
            assert given.store.get(pack.content_sha256()) == pack
            return PackBuild(pack, ())

        exchange = UnitObservedTime(given.clock)
        policy = cycle_policy(given.files)
        now = exchange.corrected_utc_ns() // NS_PER_MS
        boundary = now // (policy.cadence_s * 1000) * (policy.cadence_s * 1000)
        assert boundary == packs.AS_OF_MS
        production = production_cycle(
            given.runtime,
            given.files,
            build,
            exchange,
            given.store,
            marks=(lambda _symbol: Decimal(facts.mark.mark)) if with_marks else None,
        )
        try:
            yield given, production, pack, boundary
        finally:
            await production.close()


def test_actual_factory_reaches_final_and_reopens_original_policy_without_recall(  # noqa: PLR0915 -- One actual producer lifetime and physical restart.
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Original START/policy/plan/call/result are one physical chain.
        from tests.unit.brain.test_final_v2_production import drive  # noqa: PLC0415 -- The actual shared V2 driver imports this fixture; defer until both test modules are initialized.

        async with production_world(tmp_path, owned_status_files) as (given, cycle, pack, boundary):
            generation = given.files.current_digest
            result = (await drive(given, cycle, pack, boundary)).result
            assert result.state == "COMPLETE"
            assert result.handoff_reason is None
            assert len(result.decision_record_hashes) == 1
            entries = given.journal.replay()
            by_hash = {entry.record_hash: entry for entry in entries}
            (start,) = (e for e in entries if isinstance(e.record, CycleStartedRecordV3))
            (candidate,) = (
                e
                for e in entries
                if isinstance(e.record, CandidateRecord)
                and e.record.verdict is GateVerdict.CANDIDATE
            )
            (opening,) = (e for e in entries if isinstance(e.record, EpisodeOpenedRecord))
            assert isinstance(start.record, CycleStartedRecordV3)
            assert isinstance(opening.record, EpisodeOpenedRecord)
            assert start.record.original_cycle_policy.cadence_s == 1800
            assert start.record.original_ensemble_policy is not None
            assert start.record.original_routing is not None
            assert start.record.original_drift_sigma == Decimal("0.4")
            assert start.record.original_settings_sha256 == generation
            assert opening.record.t0_next_ms == boundary + 1800 * 1000
            assert opening.record.original_drift_sigma == Decimal("0.4")
            assert opening.record.original_settings_sha256 == generation
            assert opening.record.original_ensemble_policy == start.record.original_ensemble_policy
            assert opening.record.original_routing == start.record.original_routing
            assert opening.record.deadline.origin == start.record.forecast_deadline.origin
            assert opening.record.started_record_hash == start.record_hash
            assert opening.record.candidate_record_hash == candidate.record_hash
            assert len([e for e in entries if isinstance(e.record, PoolRecord)]) == 2
            assert any(isinstance(e.record, CycleFinishedRecord) for e in entries)
            decision = by_hash[result.decision_record_hashes[0]].record
            assert isinstance(decision, DecisionRecordV3)
            assert decision.outcome.kind is OutcomeKind.DECIDED
            assert decision.episode_opened_record_hash == opening.record_hash
            assert decision.final_call_record_hash is not None
            call = by_hash[decision.final_call_record_hash].record
            assert isinstance(call, AiCallRecordV3)
            debit = by_hash[call.dispatch_record_hash]
            assert isinstance(debit.record, AiDispatchRecordV3)
            plan = by_hash[debit.record.planned_record_hash]
            assert isinstance(plan.record, AiCallPlannedRecord)
            original = original_call_plan(call, debit, plan)
            assert original.request.role is Role.FINAL
            assert original.episode_opened_record_hash == opening.record_hash
            assert original.original_deadline == opening.record.deadline
            assert original.request.pack_ref == pack.pack_ref
            replayed = await cycle.run_boundary(boundary)
            assert replayed.state == "ALREADY_RECORDED"
            assert replayed.handoff_reason is None
            assert replayed.decision_record_hashes == result.decision_record_hashes
            assert given.journal.replay() == entries
            assert all(channel.sent.empty() for channel in given.channels.values())
            clock = given.clock
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as reopened:
            assert reopened.replay() == entries
            with PackStore(tmp_path / "packs") as stored:
                assert stored.get(pack.content_sha256()) == pack

    asyncio.run(run())


def test_missing_mark_stops_then_new_owner_resumes_original_finished_cycle_without_recall(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        from tests.unit.brain.test_final_v2_production import drive  # noqa: PLC0415 -- Reuse the same actual V2 driver after fixture module initialization.

        async with production_world(tmp_path, owned_status_files, with_marks=False) as (
            given,
            cycle,
            pack,
            boundary,
        ):
            result = await complete_production_boundary(given, cycle, boundary, pack)
            assert result.handoff_reason == "DISCUSSION_MARK_OWNER_UNAVAILABLE"
            assert result.decision_record_hashes == ()
            entries = given.journal.replay()
            assert any(
                isinstance(e.record, CandidateRecord) and e.record.verdict is GateVerdict.CANDIDATE
                for e in entries
            )
            assert not any(
                isinstance(e.record, (EpisodeOpenedRecord, DecisionRecordV3)) for e in entries
            )
            assert all(channel.sent.empty() for channel in given.channels.values())
            (started,) = (e for e in entries if isinstance(e.record, CycleStartedRecordV3))
            assert isinstance(started.record, CycleStartedRecordV3)
            await cycle.close()
            facts = pack.facts_of("BTCUSDT")
            assert facts is not None
            recovered = production_cycle(
                given.runtime,
                given.files,
                lambda _cut, _symbols: PackBuild(pack, ()),
                UnitObservedTime(given.clock),
                given.store,
                marks=lambda _symbol: Decimal(facts.mark.mark),
            )
            try:
                resumed = (await drive(given, recovered, pack, boundary)).result
                assert resumed.state == "ALREADY_RECORDED"
                assert resumed.handoff_reason is None
                assert len(resumed.decision_record_hashes) == 1
                actual = given.journal.replay()
                assert actual[: len(entries)] == entries
                assert not any(
                    isinstance(e.record, AiDispatchRecordV3) and e.record.role is Role.FORECASTER
                    for e in actual[len(entries) :]
                )
                (opening,) = (e.record for e in actual if isinstance(e.record, EpisodeOpenedRecord))
                assert opening.started_record_hash == started.record_hash
                assert opening.original_settings_sha256 == started.record.original_settings_sha256
                assert opening.original_drift_sigma == started.record.original_drift_sigma
                assert opening.original_ensemble_policy == started.record.original_ensemble_policy
                assert opening.deadline.origin == started.record.forecast_deadline.origin
            finally:
                await recovered.close()

    asyncio.run(run())


def test_close_joins_actual_discussion_handoff_and_retains_uncertain_debit(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files) as (given, cycle, pack, boundary):
            task = asyncio.create_task(cycle.run_boundary(boundary))
            waiting = {
                asyncio.create_task(channel.sent.get()): provider
                for provider, channel in given.channels.items()
            }
            try:
                while True:
                    done, _ = await asyncio.wait(
                        (task, *waiting), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
                    )
                    assert done, "the original producer must emit or expose its actual failure"
                    if task in done:
                        task.result()
                        pytest.fail("the real discussion did not issue an advisor")
                    advisor: BrainCallRequest | None = None
                    for received in tuple(waiting):
                        if received not in done:
                            continue
                        provider = waiting.pop(received)
                        frame = received.result()
                        assert frame.verb is LinkVerb.CALL_REQUEST
                        assert isinstance(frame.body, BrainCallRequest)
                        request = frame.body
                        if request.role is not Role.FORECASTER:
                            advisor = request
                            continue
                        receipt = given.runtime.receive(
                            given.sessions[provider],
                            native_answer(
                                given,
                                provider,
                                request,
                                json.dumps(declared_answer(pack, request.role)),
                            ),
                        )
                        assert receipt is not None
                        waiting[asyncio.create_task(given.channels[provider].sent.get())] = provider
                    if advisor is not None:
                        break
                before = given.journal.replay()
                charges = tuple(e for e in before if isinstance(e.record, AiDispatchRecordV3))
                planned_ids = {
                    e.record.request.request_id
                    for e in before
                    if isinstance(e.record, AiCallPlannedRecord)
                }
                assert any(
                    isinstance(e.record, AiDispatchRecordV3)
                    and e.record.request_id == advisor.request_id
                    for e in charges
                )
                await asyncio.wait_for(cycle.close(), WAIT_S)
                assert task.cancelled()
                after = given.journal.replay()
                after_charges = tuple(e for e in after if isinstance(e.record, AiDispatchRecordV3))
                assert after_charges[: len(charges)] == charges
                charged_ids = [
                    e.record.request_id
                    for e in after_charges
                    if isinstance(e.record, AiDispatchRecordV3)
                ]
                assert len(charged_ids) == len(set(charged_ids))
                assert set(charged_ids) <= planned_ids
                assert advisor.request_id in given.runtime._pending
                assert not any(isinstance(e.record, DecisionRecordV3) for e in after)
            finally:
                for child in waiting:
                    child.cancel()
                if not task.done():
                    task.cancel()
                for retired in (*waiting, task):
                    with suppress(asyncio.CancelledError):
                        await retired

    asyncio.run(run())


def test_legacy_optional_policy_bytes_stay_absent_and_known_capture_round_trips() -> None:
    rows = timing_records()
    start, opening = rows[RecordKind.CYCLE_STARTED], rows[RecordKind.EPISODE_OPENED]
    assert isinstance(start, CycleStartedRecordV3)
    assert isinstance(opening, EpisodeOpenedRecord)
    assert "cadence_s" not in start.original_cycle_policy.model_dump(mode="python")
    for original in (start, opening):
        old = original.body()
        assert all(name not in old for name in ("original_drift_sigma", "original_settings_sha256"))
        entry = JournalEntry.seal(GENESIS_HASH, original)
        assert read_entry(entry.line()).line() == entry.line()
    known_start = CycleStartedRecordV3.model_validate(
        {
            **start.model_dump(mode="python"),
            "original_cycle_policy": {
                **start.original_cycle_policy.model_dump(mode="python"),
                "cadence_s": 1800,
            },
            "original_ensemble_policy": opening.original_ensemble_policy,
            "original_routing": opening.original_routing,
            "original_drift_sigma": Decimal("0.4"),
            "original_settings_sha256": "c" * 64,
        },
        strict=True,
    )
    known_opening = EpisodeOpenedRecord.model_validate(
        {
            **opening.model_dump(mode="python"),
            "original_drift_sigma": Decimal("0.4"),
            "original_settings_sha256": "c" * 64,
        },
        strict=True,
    )
    for original in (known_start, known_opening):
        entry = JournalEntry.seal(GENESIS_HASH, original)
        assert read_entry(entry.line()) == entry


@pytest.mark.parametrize("cadence", [True, 299, 86401])
def test_original_cadence_uses_existing_native_bounds(cadence: object) -> None:
    start = timing_records()[RecordKind.CYCLE_STARTED]
    assert isinstance(start, CycleStartedRecordV3)
    with pytest.raises(ValidationError):
        CyclePolicySnapshotV1.model_validate(
            {**start.original_cycle_policy.model_dump(mode="python"), "cadence_s": cadence},
            strict=True,
        )


@pytest.mark.parametrize(
    ("drift", "generation"),
    [
        (Decimal("0.4"), None),
        (None, "c" * 64),
        (Decimal("0.01"), "c" * 64),
        (Decimal("2.01"), "c" * 64),
    ],
)
def test_original_drift_and_generation_are_one_strict_capture(
    drift: object, generation: object
) -> None:
    opening = timing_records()[RecordKind.EPISODE_OPENED]
    assert isinstance(opening, EpisodeOpenedRecord)
    with pytest.raises(ValidationError):
        EpisodeOpenedRecord.model_validate_json(
            canonical_bytes(
                {
                    **opening.model_dump(mode="python"),
                    "original_drift_sigma": drift,
                    "original_settings_sha256": generation,
                }
            ),
            strict=True,
        )


@pytest.mark.parametrize(
    "missing",
    [
        "original_ensemble_policy",
        "original_routing",
        "original_drift_sigma",
        "original_settings_sha256",
    ],
)
def test_start_policy_capture_cannot_be_partial(missing: str) -> None:
    rows = timing_records()
    start, opening = rows[RecordKind.CYCLE_STARTED], rows[RecordKind.EPISODE_OPENED]
    assert isinstance(start, CycleStartedRecordV3)
    assert isinstance(opening, EpisodeOpenedRecord)
    fields = {
        **start.model_dump(mode="python"),
        "original_ensemble_policy": opening.original_ensemble_policy,
        "original_routing": opening.original_routing,
        "original_drift_sigma": Decimal("0.4"),
        "original_settings_sha256": "c" * 64,
    }
    fields[missing] = None
    with pytest.raises(ValidationError):
        CycleStartedRecordV3.model_validate(fields, strict=True)
