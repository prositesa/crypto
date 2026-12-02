"""Actual production FINAL handoff over declared public model transport DATA.

The existing account/STATUS/PROBE/channel fixtures own their real lifecycle and
physical journal. Answers, marks and clock inputs are synthetic unit DATA: no
paid/native model, Source custody, order execution or financial grant is proved.
No Candidate, EpisodeOpened or Decision is inserted by these controls.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import suppress
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

import pytest
from pydantic import ValidationError

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.record_builders import timing_records
from tests.unit.brain.test_admin import request as admin_request
from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.brain.test_candidate_production import declared_answer
from tests.unit.brain.test_hb1_actual_producers import native_answer
from tests.unit.brain.test_original_timing_runtime import WAIT_S
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Same actual opt-in STATUS file fixture.
from tests.unit.service.test_brain_daily_snapshots import UnitObservedTime
from trader.agent.brain.cycle import BrainCycleEngine
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.pool import ForecastPool, original_call_plan
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection
from trader.config.brain_keys import DEBATE_DRIFT_SIGMA
from trader.sys.service.brain_cycle import cycle_policy, production_cycle
from trader.sys.service.brain_packs import PackStore
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import Role
from trader_domain.brain_ensemble import OutcomeKind
from trader_domain.brain_outputs import Abstain, DecisionAction, DecisionV2, Parsed, structured_view
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecordV3,
    BaselineCohortRecord,
    CandidateRecord,
    CycleFinishedRecord,
    CycleStartedRecordV3,
    DecisionRecordV3,
    EpisodeOpenedRecord,
    JournalEntry,
    PoolRecord,
    RecordKind,
    read_entry,
)
from trader_domain.brain_wire import BrainCallRequest, LinkVerb
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_MS
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.unit.brain.test_hb1_actual_producers import ProducerWorld
    from trader.agent.brain.cycle import CycleRun
    from trader.agent.brain.runtime import CallReceipt
    from trader_domain.brain_pack import EvidencePack


type FinalMode = Literal["entry", "no_trade", "mismatch_book", "legacy", "secret"]
CANARY = "sk-" + "SYNTHETICUNITDATA" * 3


def final_v2_answer(pack: EvidencePack, mode: FinalMode) -> dict[str, object]:
    """Fresh literal V2 ingress DATA; no V1 object is converted or recalled."""
    no_trade = mode == "no_trade"
    return {
        "schema_id": "brain.decision.v2",
        "book": "SIMULATION" if mode == "mismatch_book" else "PAPER",
        "authority": None
        if no_trade
        else {
            "kind": "PLAN",
            "symbols": ["BTCUSDT"],
            "families": [],
            "excluded_symbols": [],
            "exclude_venues": [],
            "sides": ["LONG"],
            "size_factor": "0.4",
            "valid_until_utc_ms": pack.as_of_exch_ms + 120 * 60_000,
        },
        "pack_hash": pack.pack_ref,
        "symbol": "BTCUSDT",
        "action": "NO_TRADE" if no_trade else "ENTER_LONG",
        "no_trade_reason": "NO_EDGE" if no_trade else "NONE",
        "entry": {
            "order_kind": "NONE" if no_trade else "LIMIT",
            "price": "" if no_trade else "66900",
            "price_low": "" if no_trade else "66800",
            "price_high": "" if no_trade else "67000",
            "time_in_force": "NONE" if no_trade else "GTC",
            "ttl_min": 0 if no_trade else 30,
        },
        "stop": {
            "price": "" if no_trade else "66000",
            "working_type": "NONE" if no_trade else "MARK_PRICE",
        },
        "take_profits": []
        if no_trade
        else [{"price": "68000", "fraction_pct": 60}, {"price": "69000", "fraction_pct": 40}],
        "horizon": {"timeframe": "1h", "max_hold_min": 137},
        "probability_pct": 58,
        "h1": {"up_pct": 45, "flat_pct": 30, "down_pct": 25},
        "h4": {"up_pct": 48, "flat_pct": 22, "down_pct": 30},
        "confidence_pct": 55,
        "sizing": {
            "basis": "NONE" if no_trade else "RISK_FRACTION",
            "value": "" if no_trade else "0.005",
        },
        "leverage_request": 0 if no_trade else 3,
        "thesis": "The frozen statistics describe the supplied one-hour trend.",
        "bull_case": "The supplied trend remains positive.",
        "bear_case": "The supplied funding is positive.",
        "rationale": CANARY
        if mode == "secret"
        else "Declared V2 unit answer from the issued FINAL.",
        "invalidation": {"price": "66200", "condition": "a 1h close below 66200"},
        "key_risks": ["a public unit news shock"],
        "reasons_not_to_trade": ["positive funding"],
        "decisive_factors": [{"ref": "BTCUSDT.stats", "why": "The supplied statistics."}],
        "advisors": {
            "followed_bull": True,
            "followed_bear": False,
            "followed_risk": True,
            "deviation_reason": "",
        },
        "self_critique": {
            "assumptions": ["the declared trend holds"],
            "contradicting_evidence": ["funding"],
            "what_makes_it_wrong": ["a close below 66200"],
            "overconfident": False,
            "reacting_to_recent_losses": False,
            "revenge_trade": False,
            "better_than_nothing": False,
            "why": "",
        },
        "stated_risk_reward": "" if no_trade else "1.8",
        "stated_ev_r": "" if no_trade else "0.21",
        "data_used": ["BTCUSDT.stats", "BTCUSDT.bars1h", "BTCUSDT.funding"],
        "triggers": [],
        "valid_for_min": 0 if no_trade else 120,
    }


@dataclass(frozen=True)
class ActualFinal:
    request: BrainCallRequest
    raw: str
    receipt: CallReceipt


@dataclass(frozen=True)
class ActualRun:
    result: CycleRun
    issued: tuple[BrainCallRequest, ...]
    finals: tuple[ActualFinal, ...]


async def drive(  # noqa: PLR0912 -- One finite race over the actual three channels and original owner, including every cleanup path.
    given: ProducerWorld,
    cycle: BrainCycleEngine,
    pack: EvidencePack,
    boundary: int,
    *,
    mode: FinalMode = "entry",
    after_first_forecast: Callable[[], None] | None = None,
) -> ActualRun:
    """Respond only to real issued requests; retain the original Runtime receipts."""
    task = asyncio.create_task(cycle.run_boundary(boundary))
    waiting = {
        asyncio.create_task(channel.sent.get()): provider
        for provider, channel in given.channels.items()
    }
    issued: list[BrainCallRequest] = []
    finals: list[ActualFinal] = []
    changed = False
    try:
        while True:
            done, _ = await asyncio.wait(
                (task, *waiting), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            assert done, "actual production neither dispatched nor reached its terminal"
            for received in tuple(waiting):
                if received not in done:
                    continue
                provider = waiting.pop(received)
                frame = received.result()
                assert frame.verb is LinkVerb.CALL_REQUEST
                assert isinstance(frame.body, BrainCallRequest)
                request = frame.body
                assert (request.pack_ref, request.pack_sha256) == (
                    pack.pack_ref,
                    pack.content_sha256(),
                )
                issued.append(request)
                if request.role is Role.FORECASTER and not changed:
                    changed = True
                    if after_first_forecast is not None:
                        after_first_forecast()
                if request.role is Role.FINAL:
                    assert request.output_schema_id == "brain.decision.v2"
                    # A wrong-schema V1 external answer remains wrong-schema DATA;
                    # it is never converted into V2 or into an AI NO_TRADE.
                    document = (
                        packs.decision_answer(pack)
                        if mode == "legacy"
                        else final_v2_answer(pack, mode)
                    )
                else:
                    document = declared_answer(pack, request.role)
                raw = json.dumps(document)
                receipt = given.runtime.receive(
                    given.sessions[provider], native_answer(given, provider, request, raw)
                )
                assert receipt is not None
                if request.role is Role.FINAL:
                    finals.append(ActualFinal(request, raw, receipt))
                else:
                    assert isinstance(receipt.parsed, Parsed)
                waiting[asyncio.create_task(given.channels[provider].sent.get())] = provider
            if task in done:
                return ActualRun(task.result(), tuple(issued), tuple(finals))
    finally:
        for child in (*waiting, task):
            if not child.done():
                child.cancel()
        for child in (*waiting, task):
            with suppress(asyncio.CancelledError):
                await child


def actual_decision(entries: tuple[JournalEntry, ...], run: ActualRun) -> DecisionRecordV3:
    assert run.result.handoff_reason is None
    assert len(run.result.decision_record_hashes) == 1
    (digest,) = run.result.decision_record_hashes
    decision = next(entry.record for entry in entries if entry.record_hash == digest)
    assert isinstance(decision, DecisionRecordV3)
    return decision


@pytest.mark.parametrize("mode", ["entry", "no_trade"])
def test_production_one_final_preserves_actual_v2_payload_and_reopens(  # noqa: PLR0915 -- Actual original plan/debit/call/decision and physical reopen belong to one lifetime.
    tmp_path: Path, owned_status_files: Path, mode: FinalMode
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Retain the original physical source and exact FINAL response through reopening.
        async with production_world(tmp_path, owned_status_files) as (given, cycle, pack, boundary):
            before = given.journal.replay()
            projection = BrainReadProjection(before)
            actual = await drive(given, cycle, pack, boundary, mode=mode)
            assert actual.result.state == "COMPLETE"
            assert len(actual.finals) == 1
            final = actual.finals[0]
            assert isinstance(final.receipt.parsed, Parsed)
            answer = final.receipt.parsed.answer
            assert isinstance(answer, DecisionV2)
            assert answer.book is RiskBook.PAPER
            assert answer.horizon.max_hold_min == 137
            assert answer.action is (
                DecisionAction.NO_TRADE if mode == "no_trade" else DecisionAction.ENTER_LONG
            )
            assert (answer.authority is None) is (mode == "no_trade")
            if answer.authority is not None:
                assert answer.authority.size_factor == "0.4"
                assert answer.authority.valid_until_utc_ms == pack.as_of_exch_ms + 120 * 60_000
            entries = given.journal.replay()
            by_hash = {entry.record_hash: entry for entry in entries}
            assert len([e for e in entries if isinstance(e.record, PoolRecord)]) == 2
            assert any(isinstance(e.record, CandidateRecord) for e in entries)
            decision = actual_decision(entries, actual)
            assert decision.outcome.kind is OutcomeKind.DECIDED
            assert decision.outcome.action is answer.action
            assert decision.outcome.final is not None
            assert decision.outcome.final.structured_sha256 == canonical_sha256(
                structured_view(answer)
            )
            assert decision.final_call_record_hash == final.receipt.journal_hash
            call = by_hash[final.receipt.journal_hash].record
            assert isinstance(call, AiCallRecordV3)
            assert call.result.output_json == final.raw
            assert (
                call.result.output_sha256 == hashlib.sha256(final.raw.encode("utf-8")).hexdigest()
            )
            assert call.output_schema_id == final.request.output_schema_id == "brain.decision.v2"
            debit = by_hash[call.dispatch_record_hash]
            assert isinstance(debit.record, AiDispatchRecordV3)
            plan = by_hash[debit.record.planned_record_hash]
            assert isinstance(plan.record, AiCallPlannedRecord)
            opening = by_hash[decision.episode_opened_record_hash]
            assert isinstance(opening.record, EpisodeOpenedRecord)
            start = by_hash[opening.record.started_record_hash]
            assert isinstance(start.record, CycleStartedRecordV3)
            assert (
                start.record.original_final_book
                is opening.record.original_final_book
                is RiskBook.PAPER
            )
            original = original_call_plan(call, debit, plan)
            assert original.request == final.request
            assert original.episode_opened_record_hash == opening.record_hash
            # One role call has its own original cap inside the whole episode.
            deadline = original.original_deadline
            assert deadline.origin == opening.record.deadline.origin
            assert deadline.deadline_utc_ns == final.request.deadline_utc_ns
            assert deadline.deadline_exch_ms <= opening.record.deadline.deadline_exch_ms
            assert debit.record.dispatched.exchange_ms is not None
            remaining = deadline.deadline_exch_ms - debit.record.dispatched.exchange_ms
            assert 0 < remaining <= opening.record.original_ensemble_policy.final_timeout_s * 1000
            projection.extend(entries[len(before) :])
            assert decision.published.exchange_ms is not None
            view = projection.log_view(as_of_ms=decision.published.exchange_ms)
            assert view == BrainReadProjection(entries).log_view(
                as_of_ms=decision.published.exchange_ms
            )
            assert any(row.kind is RecordKind.DECISION for row in view.rows)
            repeated = await cycle.run_boundary(boundary)
            assert repeated.state == "ALREADY_RECORDED"
            assert repeated.decision_record_hashes == actual.result.decision_record_hashes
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


@pytest.mark.parametrize("mode", ["mismatch_book", "legacy", "secret"])
def test_wrong_book_or_schema_or_secret_is_absence_and_never_a_vote(
    tmp_path: Path, owned_status_files: Path, mode: FinalMode
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files) as (given, cycle, pack, boundary):
            actual = await drive(given, cycle, pack, boundary, mode=mode)
            assert actual.finals
            entries = given.journal.replay()
            decision = actual_decision(entries, actual)
            assert decision.outcome.kind is OutcomeKind.NO_DECISION
            assert decision.outcome.action is None
            assert decision.outcome.final is None
            by_hash = {entry.record_hash: entry for entry in entries}
            for final in actual.finals:
                call = by_hash[final.receipt.journal_hash].record
                if mode == "mismatch_book":
                    assert isinstance(final.receipt.parsed, Parsed)
                    assert isinstance(final.receipt.parsed.answer, DecisionV2)
                    assert final.receipt.parsed.answer.book is RiskBook.SIMULATION
                    assert isinstance(call, AiCallRecordV3)
                    assert call.result.output_json == final.raw
                else:
                    assert isinstance(final.receipt.parsed, Abstain)
                if mode == "secret":
                    assert isinstance(call, AiCallRecordV4)
                    assert call.security_code == "SECRET_IN_OUTPUT"
                    assert CANARY.encode("ascii") not in by_hash[final.receipt.journal_hash].line()
            assert len({final.request.request_id for final in actual.finals}) == len(actual.finals)
            if mode == "secret":
                assert decision.final_call_record_hash == actual.finals[-1].receipt.journal_hash
                assert all(CANARY.encode("ascii") not in entry.line() for entry in entries)

    asyncio.run(run())


def test_human_drift_write_in_idle_restart_window_keeps_original_cycle_and_holds_handoff(  # noqa: PLR0915 -- Original finished work, real HUMAN write and restarted owner share one physical journal.
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Preserve the actual finished-cycle snapshots through one valid idle write and restart.
        async with production_world(tmp_path, owned_status_files, with_marks=False) as (
            given,
            cycle,
            pack,
            boundary,
        ):
            old_digest = given.files.current_digest
            early_policy = cycle_policy(given.files)
            actual = await drive(given, cycle, pack, boundary)
            assert actual.result.state == "COMPLETE"
            assert actual.result.handoff_reason == "DISCUSSION_MARK_OWNER_UNAVAILABLE"
            assert actual.result.decision_record_hashes == ()
            assert actual.finals == ()
            assert all(request.role is Role.FORECASTER for request in actual.issued)
            assert not given.runtime._pending
            assert all(row[3].future.done() for row in given.runtime._queue)
            prefix = given.journal.replay()
            (start,) = (entry for entry in prefix if isinstance(entry.record, CycleStartedRecordV3))
            assert isinstance(start.record, CycleStartedRecordV3)
            assert start.record.original_settings_sha256 == old_digest
            assert start.record.original_drift_sigma == Decimal("0.4")
            debits = tuple(
                entry for entry in prefix if isinstance(entry.record, AiDispatchRecordV3)
            )
            candidates = tuple(
                entry for entry in prefix if isinstance(entry.record, CandidateRecord)
            )
            assert debits
            assert candidates
            assert any(isinstance(entry.record, CycleFinishedRecord) for entry in prefix)
            assert not any(
                isinstance(entry.record, (EpisodeOpenedRecord, DecisionRecordV3))
                for entry in prefix
            )
            reply = given.status_owner.controller.handle(
                admin_request(
                    given.files,
                    changes=(aw.SettingChangeV2(key=DEBATE_DRIFT_SIGMA.name, value="0.5"),),
                )
            )
            assert isinstance(reply, aw.AdminStateV2)
            assert given.files.current_digest != old_digest
            assert cycle_policy(given.files) == early_policy
            after_write = given.journal.replay()
            assert after_write[: len(prefix)] == prefix
            await cycle.close()
            builds: list[tuple[int, tuple[str, ...]]] = []

            def original_pack(cut: int, symbols: tuple[str, ...]) -> PackBuild:
                builds.append((cut, symbols))
                assert (cut, symbols) == (pack.as_of_exch_ms, pack.symbol_names())
                return PackBuild(pack, ())

            facts = pack.facts_of("BTCUSDT")
            assert facts is not None
            resumed = production_cycle(
                given.runtime,
                given.files,
                original_pack,
                UnitObservedTime(given.clock),
                given.store,
                marks=lambda _symbol: Decimal(facts.mark.mark),
            )
            try:
                result = await resumed.run_boundary(boundary)
                assert result.state == "ALREADY_RECORDED"
                assert result.handoff_reason == "ENSEMBLE_POLICY_GENERATION_CHANGED"
                assert result.decision_record_hashes == ()
                after = given.journal.replay()
                assert after == after_write
                assert (
                    next(entry for entry in after if entry.record_hash == start.record_hash)
                    == start
                )
                assert (
                    tuple(entry for entry in after if isinstance(entry.record, AiDispatchRecordV3))
                    == debits
                )
                assert (
                    tuple(entry for entry in after if isinstance(entry.record, CandidateRecord))
                    == candidates
                )
                assert all(
                    entry.record.role is Role.FORECASTER
                    for entry in debits
                    if isinstance(entry.record, AiDispatchRecordV3)
                )
                assert not any(
                    isinstance(entry.record, (EpisodeOpenedRecord, DecisionRecordV3))
                    for entry in after
                )
                assert not given.runtime._pending
                assert all(channel.sent.empty() for channel in given.channels.values())
                assert builds == []
            finally:
                await resumed.close()

    asyncio.run(run())


def test_standalone_finished_cycle_without_original_human_capture_holds_without_recall(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files) as (
            given,
            unused,
            pack,
            boundary,
        ):
            await unused.close()
            exchange = UnitObservedTime(given.clock)

            def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
                assert (cut, symbols) == (pack.as_of_exch_ms, pack.symbol_names())
                return PackBuild(pack, ())

            standalone = BrainCycleEngine(
                given.runtime,
                given.clock,
                build_pack=build,
                exchange_ms=lambda: exchange.corrected_utc_ns() // NS_PER_MS,
                policy=lambda: cycle_policy(given.files),
                prepare=compile_forecast_call,
                pool=ForecastPool(
                    given.journal, given.clock, load_pack=given.store.get, minimum_ok=lambda: 1
                ),
            )
            standalone.bind_original_timing()
            try:
                original = await drive(given, standalone, pack, boundary)
                assert original.result.state == "COMPLETE"
                assert original.result.decision_record_hashes == ()
            finally:
                await standalone.close()
            prefix = given.journal.replay()
            (start,) = (e.record for e in prefix if isinstance(e.record, CycleStartedRecordV3))
            assert start.original_ensemble_policy is None
            assert start.original_routing is None
            assert start.original_drift_sigma is None
            assert start.original_settings_sha256 is None
            assert start.original_final_book is None
            resumed = production_cycle(
                given.runtime,
                given.files,
                build,
                exchange,
                given.store,
                marks=lambda _symbol: Decimal(67000),
            )
            try:
                result = await resumed.run_boundary(boundary)
                assert result.state == "ALREADY_RECORDED"
                assert result.handoff_reason == "DISCUSSION_ORIGINAL_POLICY_UNAVAILABLE"
                assert result.decision_record_hashes == ()
                after = given.journal.replay()
                assert after[: len(prefix)] == prefix
                # Startup may retain the original quota-free baseline cohort;
                # it may never backfill H or start another model/decision.
                assert all(
                    isinstance(entry.record, BaselineCohortRecord) for entry in after[len(prefix) :]
                )
                assert not given.runtime._pending
                assert all(channel.sent.empty() for channel in given.channels.values())
            finally:
                await resumed.close()

    asyncio.run(run())


def test_original_book_optional_legacy_bytes_and_closed_nonlive_codec() -> None:
    records = timing_records()
    for kind in (RecordKind.CYCLE_STARTED, RecordKind.EPISODE_OPENED):
        record = records[kind]
        assert isinstance(record, (CycleStartedRecordV3, EpisodeOpenedRecord))
        assert record.original_final_book is None
        assert "original_final_book" not in record.body()
        raw = record.model_dump(mode="json")
        for book in (RiskBook.PAPER, RiskBook.SIMULATION):
            raw["original_final_book"] = book.value
            known = type(record).model_validate_json(json.dumps(raw))
            assert known.original_final_book is book
            encoded = JournalEntry.seal(GENESIS_HASH, known).line()
            assert read_entry(encoded).line() == encoded
        raw["original_final_book"] = "LIVE"
        with pytest.raises(ValidationError):
            type(record).model_validate_json(json.dumps(raw))
