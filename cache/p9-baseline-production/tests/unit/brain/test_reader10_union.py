"""Closed reader grammar and real journal IO with explicitly declared codec DATA.

These DTO samples prove decoding/checkpoint durability, never Runtime dispatch,
native custody, provider readiness or financial authority. The companion test
uses the actual management producer for those Core request/result joins.
"""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import asdict
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.management_builders import (
    management_pack,
    management_reply,
    management_request,
)
from tests.unit.brain.test_journal import path_of, transition
from tests.unit.brain.test_records import GOLDEN_TIP
from tests.unit.brain.test_records import entries as legacy_entries
from trader.agent.brain import journal as journal_module
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader_domain import brain_records as r
from trader_domain.brain_catalog import ProviderId, Role, TermsStatus, VendorPlan
from trader_domain.brain_ensemble import (
    DEFAULT_ENSEMBLE_POLICY,
    DEFAULT_ROUTING,
    discussion_outcome,
)
from trader_domain.brain_ids import episode_id_of, management_request_id_of, request_id_of
from trader_domain.brain_management import management_scope_of
from trader_domain.brain_outputs import DEFAULT_GROUNDING, SchemaMode
from trader_domain.brain_pack import pack_bytes
from trader_domain.brain_weights import DEFAULT_PARENT, DEFAULT_WEIGHT_POLICY
from trader_domain.brain_wire import BrainCallRequest, CallPurpose, request_sha256
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    SECONDS_PER_DAY,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ManualClock,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path


K = r.RecordKind
DAY_NS = SECONDS_PER_DAY * NS_PER_S
OLD_PAIRS = frozenset(
    {
        (K.CYCLE_STARTED, 1),
        (K.CYCLE_SKIPPED, 1),
        (K.CYCLE_ABORTED, 1),
        (K.AI_CALL, 1),
        (K.POOL, 1),
        (K.CANDIDATE, 1),
        (K.DECISION, 1),
        (K.PREDICTION, 1),
        (K.OUTCOME_LABEL, 1),
        (K.SCORE, 1),
        (K.WEIGHT_SNAPSHOT, 1),
        (K.CALIBRATION_SNAPSHOT, 1),
        (K.PROVIDER_STATE, 1),
        (K.BRAIN_ADMIN, 1),
        (K.SECURITY_EVENT, 1),
        (K.DAY_ANCHOR, 1),
        (K.CHECKPOINT, 1),
        (K.AI_DISPATCH, 1),
        (K.CYCLE_FINISHED, 2),
        (K.AI_INVOCATION, 2),
        (K.ACCOUNT_OPERATION, 1),
        (K.CANARY_VERDICT, 1),
        (K.INSTALLATION_OBSERVATION, 1),
        (K.VERSION_STATUS_CONSUMPTION, 1),
        (K.MANAGEMENT_REVIEW, 1),
        (K.DECISION, 2),
        (K.CHECKPOINT, 2),
        (K.CYCLE_STARTED, 2),
        (K.BRAIN_ADMIN, 2),
        (K.AI_DISPATCH, 2),
        (K.AI_CALL, 2),
    }
)
ADDED_PAIRS = frozenset(
    {
        (K.AI_INVOCATION, 3),
        (K.EPISODE_OPENED, 1),
        (K.AI_CALL_PLANNED, 1),
        (K.CYCLE_STARTED, 3),
        (K.AI_DISPATCH, 3),
        (K.AI_CALL, 3),
        (K.DECISION, 3),
        (K.DAILY_SNAPSHOT_PLANNED, 1),
        (K.WEIGHT_SNAPSHOT, 2),
        (K.CALIBRATION_SNAPSHOT, 2),
        (K.AI_CALL, 4),
        (K.MANAGEMENT_REVIEW, 2),
    }
)
EXPECTED_PAIRS = OLD_PAIRS | ADDED_PAIRS


def observed(clock: ManualClock) -> r.ExchangeTimingV1:
    """One explicit unit clock DATA point; no native source/permission claim."""
    utc, mono = clock.now_utc_ns(), clock.monotonic_ns()
    snapshot = ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(),
        samples=(OffsetSample(0, 0, 0, utc, mono, utc // NS_PER_MS),),
        invalidated=False,
    )
    return r.ExchangeTimingV1.from_owned(
        OwnedExchangeObservation(
            VenueId.BINANCE, snapshot.project(host_utc_ns=utc, monotonic_ns=mono)
        )
    )


def operation_horizon(request_ref: str, issued: int, deadline: int) -> ManagementOperationHorizonV1:
    return ManagementOperationHorizonV1(
        original_request_ref=request_ref,
        issued_utc_ns=issued,
        deadline_utc_ns=deadline,
        issued_mono_ns=NS_PER_S,
        deadline_mono_ns=NS_PER_S + deadline - issued,
        boot_id="01234567-0123-4567-89ab-0123456789ab",
        time_namespace="kernel-global",
    )


def management_samples(
    at: int,
) -> tuple[r.ManagementReviewRecordV2, r.AiDispatchRecordV2, r.AiCallRecordV2]:
    pack = management_pack(as_of_ns=at)
    scope = management_scope_of(
        pack, original_request_ref="union:review:1", deadline_utc_ns=at + NS_PER_S
    )
    request = management_request(
        pack,
        scope=scope,
        cycle_id=scope.review_id,
        request_id=management_request_id_of(scope.review_id, ProviderId.CLAUDE_CLI),
        deadline_utc_ns=scope.deadline_utc_ns,
    )
    prompt = canonical_sha256((request.system_text, request.user_text))
    review = r.ManagementReviewRecordV2(
        at_utc_ns=at,
        request_id=request.request_id,
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=request.account_id,
        model_id=request.model_id,
        attempt=0,
        scope=scope,
        pack_document=request.user_text,
        request_sha256=request_sha256(request),
        operation_horizon=operation_horizon(scope.original_request_ref, at, scope.deadline_utc_ns),
    )
    debit = r.AiDispatchRecordV2(
        at_utc_ns=at,
        request_id=request.request_id,
        cycle_id=request.cycle_id,
        episode_id=scope.episode_id,
        symbol=None,
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=request.account_id,
        model_id=request.model_id,
        role=Role.FINAL,
        purpose=CallPurpose.DECISION,
        round_no=0,
        attempt=0,
        output_schema_id="review.v2",
        pack_sha256=pack.pack_sha256,
        pack_ref=pack.pack_ref,
        prompt_sha256=prompt,
        charter_sha256=old.EMPTY_SHA,
        context_ref="core:codec-data",
        context_generation=1,
        context_sha256=old.OTHER_SHA,
        deadline_utc_ns=request.deadline_utc_ns,
        scope_kind="MANAGEMENT",
        scope=scope,
    )
    text = management_reply(pack.pack_ref)
    result = old.call_result(
        request_id=request.request_id,
        account_id=request.account_id,
        model=request.model_id,
        model_reported=request.model_id,
        output_json=text,
        output_sha256=hashlib.sha256(text.encode("ascii")).hexdigest(),
        started_utc_ns=at,
        received_utc_ns=at,
        latency_ms=0,
    )
    call = r.AiCallRecordV2(
        at_utc_ns=at,
        request_id=request.request_id,
        cycle_id=request.cycle_id,
        episode_id=scope.episode_id,
        symbol=None,
        role=Role.FINAL,
        purpose=CallPurpose.DECISION,
        round_no=0,
        attempt=0,
        output_schema_id="review.v2",
        pack_sha256=pack.pack_sha256,
        pack_ref=pack.pack_ref,
        prompt_sha256=prompt,
        deadline_utc_ns=request.deadline_utc_ns,
        result=result,
        check=r.CheckStatus.PARSED,
        check_reason=None,
        check_message=None,
        scope_kind="MANAGEMENT",
        scope=scope,
    )
    return review, debit, call


def ordinary_samples(samples: dict[K, r.JournalRecord]) -> dict[tuple[K, int], r.JournalRecord]:
    """Strict ordinary DTO inputs only; no pretend queue/dispatch producer."""
    at = old.AT_NS
    timing = observed(ManualClock(at, NS_PER_S))
    pack = packs.evidence_pack()
    document = pack_bytes(pack)
    deadline = r.OriginalDeadlineV1(
        deadline_utc_ns=at + 100 * NS_PER_S,
        deadline_exch_ms=(at + 100 * NS_PER_S) // NS_PER_MS,
        origin=timing,
    )
    policy = r.CyclePolicySnapshotV1(
        enabled=True,
        symbols=pack.symbol_names(),
        cycle_offset_s=30,
        forecast_deadline_s=150,
        horizons_s=(3600, 14400),
        max_repair=1,
    )
    start = r.CycleStartedRecordV3.model_validate(
        {
            **samples[K.CYCLE_STARTED].body(),
            "v": 3,
            "pack_sha256": pack.content_sha256(),
            "pack_ref": pack.pack_ref,
            "symbols": pack.symbol_names(),
            "horizons_s": policy.horizons_s,
            "pool_min_ok": 1,
            "started": timing,
            "forecast_deadline": deadline,
            "original_cycle_policy": policy,
        },
        strict=True,
    )
    symbol = pack.symbol_names()[0]
    episode = episode_id_of(packs.CYCLE, symbol)
    opening = r.EpisodeOpenedRecord(
        at_utc_ns=at,
        cycle_id=packs.CYCLE,
        episode_id=episode,
        symbol=symbol,
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        started_record_hash=old.EMPTY_SHA,
        candidate_record_hash=old.OTHER_SHA,
        t0_next_ms=pack.as_of_exch_ms + 900_000,
        deadline=deadline,
        opened=timing,
        original_ensemble_policy=r.EnsemblePolicySnapshotV1.from_policy(DEFAULT_ENSEMBLE_POLICY),
        original_routing=r.RoutingSnapshotV1.from_routing(DEFAULT_ROUTING),
    )
    request = BrainCallRequest(
        request_id=request_id_of(packs.CYCLE, Role.FORECASTER, ProviderId.CLAUDE_CLI, 0),
        cycle_id=packs.CYCLE,
        role=Role.FORECASTER,
        purpose=CallPurpose.DECISION,
        output_schema_id="brain.forecast.v1",
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        system_text=f"Forecast supplied unit DATA {pack.pack_ref}.",
        user_text=document.decode("ascii"),
        model_id=old.MODEL,
        account_id=packs.ACCOUNT,
        deadline_utc_ns=deadline.deadline_utc_ns,
    )
    planned = r.AiCallPlannedRecord(
        at_utc_ns=at,
        provider_id=ProviderId.CLAUDE_CLI,
        request=request,
        request_sha256=request_sha256(request),
        prompt_sha256=canonical_sha256((request.system_text, request.user_text)),
        episode_id=None,
        symbol=None,
        round_no=0,
        attempt=0,
        started_record_hash=old.EMPTY_SHA,
        episode_opened_record_hash=None,
        original_deadline=deadline,
        pack_document=document.decode("ascii"),
        pack_document_sha256=hashlib.sha256(document).hexdigest(),
        material_document=None,
        material_sha256=None,
        schema_mode=SchemaMode.NATIVE,
        max_entry_deviation=DEFAULT_GROUNDING.max_entry_deviation,
    )
    dispatch = r.AiDispatchRecordV3.model_validate(
        {
            **samples[K.AI_DISPATCH].body(),
            "v": 3,
            "planned_record_hash": old.OTHER_SHA,
            "dispatched": timing,
        },
        strict=True,
    )
    call = r.AiCallRecordV3.model_validate(
        {
            **samples[K.AI_CALL].body(),
            "v": 3,
            "dispatch_record_hash": old.EMPTY_SHA,
            "received": timing,
        },
        strict=True,
    )
    absent = r.DecisionRecord.of(
        discussion_outcome((), pack_ref=pack.pack_ref, symbol=symbol),
        cycle_id=packs.CYCLE,
        at_utc_ns=at,
    )
    decision = r.DecisionRecordV3.model_validate(
        {
            **absent.body(),
            "v": 3,
            "episode_opened_record_hash": old.EMPTY_SHA,
            "final_call_record_hash": None,
            "published": timing,
        },
        strict=True,
    )
    return {(row.kind, row.v): row for row in (start, opening, planned, dispatch, call, decision)}


@pytest.fixture(scope="module")
def union_samples() -> dict[tuple[K, int], r.JournalRecord]:
    original = old.sample_records()
    values = {(row.kind, row.v): row for row in original.values()}
    checkpoint = r.CheckpointRecordV2.model_validate(
        {**original[K.CHECKPOINT].body(), "v": 2}, strict=True
    )
    legacy_decision = original[K.DECISION].body()
    del legacy_decision["mode"]
    decision = r.DecisionRecordV2.model_validate(
        {**legacy_decision, "v": 2, "book": "PAPER"}, strict=True
    )
    start_policy = r.CycleStartedRecordV2.model_validate(
        {**original[K.CYCLE_STARTED].body(), "v": 2, "horizons_s": (3600, 14400), "pool_min_ok": 1},
        strict=True,
    )
    account = r.BrainAdminRecordV2.model_validate(
        {
            **original[K.BRAIN_ADMIN].body(),
            "v": 2,
            "verb": r.AdminVerb.ACCOUNT_ADD,
            "provider_id": ProviderId.CLAUDE_CLI,
            "account_id": packs.ACCOUNT,
            "terms_status": TermsStatus.NOT_ALLOWED,
            "plan": VendorPlan.CLAUDE_PRO,
        },
        strict=True,
    )
    extras = (checkpoint, decision, start_policy, account)
    values.update({(row.kind, row.v): row for row in extras})
    review, debit, call = management_samples(old.AT_NS)
    values.update({(row.kind, row.v): row for row in (debit, call, review)})
    values.update(ordinary_samples(original))
    invocation = original[K.AI_INVOCATION].body()
    context = invocation["context"]
    assert isinstance(context, dict)
    invocation.update(v=3, context={**context, "v": 2, "expected_charter_sha256": old.EMPTY_SHA})
    values[K.AI_INVOCATION, 3] = r.AiInvocationRecordV3.model_validate(invocation, strict=True)
    ordinary_debit = original[K.AI_DISPATCH]
    assert isinstance(ordinary_debit, r.AiDispatchRecord)
    values[K.AI_CALL, 4] = r.AiCallRecordV4(
        at_utc_ns=old.AT_NS,
        request_id=ordinary_debit.request_id,
        dispatch_record_hash=old.EMPTY_SHA,
        dispatch=ordinary_debit,
        core_received_utc_ns=old.AT_NS,
        received=r.ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE"),
        result_started_utc_ns=old.AT_NS,
        result_received_utc_ns=old.AT_NS,
        output_sha256=hashlib.sha256(b"public synthetic refusal").hexdigest(),
        native_result_sha256=old.OTHER_SHA,
    )
    daily_at = max(old.AT_NS, old.AT_NS // DAY_NS * DAY_NS + r.DAILY_DUE_UTC_NS)
    timing = observed(ManualClock(daily_at, NS_PER_S))
    weight = original[K.WEIGHT_SNAPSHOT]
    calibration = original[K.CALIBRATION_SNAPSHOT]
    assert isinstance(weight, r.WeightSnapshotRecord)
    assert isinstance(calibration, r.CalibrationSnapshotRecord)
    plan = r.DailySnapshotPlannedRecord(
        at_utc_ns=daily_at,
        utc_day=daily_at // DAY_NS,
        observed=timing,
        as_of_ms=daily_at // NS_PER_MS,
        source_tip_hash=r.GENESIS_HASH,
        policy=r.ScorePolicySnapshotV1(
            cadence_s=900,
            weights=r.WeightPolicySnapshotV1(**asdict(DEFAULT_WEIGHT_POLICY)),
            parent=DEFAULT_PARENT,
        ),
        expected_weights=(
            r.ExpectedWeightSnapshotV1(
                role=weight.snapshot.role,
                target_version=weight.snapshot.target_version,
                horizon_s=weight.snapshot.horizon_s,
                snapshot_sha256=weight.snapshot_sha256,
            ),
        ),
        calibration_sha256=calibration.snapshot_sha256,
    )
    plan_hash = r.JournalEntry.seal(r.GENESIS_HASH, plan).record_hash
    published = (
        plan,
        r.WeightSnapshotRecordV2.model_validate(
            {**weight.body(), "v": 2, "daily_plan_record_hash": plan_hash, "published": timing},
            strict=True,
        ),
        r.CalibrationSnapshotRecordV2.model_validate(
            {
                **calibration.body(),
                "v": 2,
                "daily_plan_record_hash": plan_hash,
                "published": timing,
            },
            strict=True,
        ),
    )
    values.update({(row.kind, row.v): row for row in published})
    return values


def test_reader10_admits_exact_closed_union_and_preserves_original31() -> None:
    assert r.RECORD_READER_REVISION == 10
    assert len(OLD_PAIRS) == 31
    assert len(EXPECTED_PAIRS) == 43
    assert set(r.RECORD_PAIRS) == EXPECTED_PAIRS


@pytest.mark.parametrize("pair", sorted(EXPECTED_PAIRS))
def test_every_native_pair_round_trips_without_changing_its_exact_line(
    union_samples: dict[tuple[K, int], r.JournalRecord], pair: tuple[K, int]
) -> None:
    row = union_samples[pair]
    entry = r.JournalEntry.seal(r.GENESIS_HASH, row)
    read = r.read_entry(entry.line())
    assert (read.record.kind, read.record.v) == pair
    assert read == entry
    assert read.line() == entry.line()


def test_literal_v1_history_tip_and_every_old_v1_sample_keep_their_original_bytes(
    union_samples: dict[tuple[K, int], r.JournalRecord],
) -> None:
    legacy = legacy_entries()
    assert legacy[-1].record_hash == GOLDEN_TIP
    assert tuple(r.read_entry(entry.line()).line() for entry in legacy) == tuple(
        entry.line() for entry in legacy
    )
    for pair in OLD_PAIRS:
        if pair[1] == 1:
            entry = r.JournalEntry.seal(r.GENESIS_HASH, union_samples[pair])
            assert r.read_entry(entry.line()).line() == entry.line()


@pytest.mark.parametrize("version", [True, "4", 0, 5])
def test_external_call_version_cannot_alias_an_allowed_native_pair(
    union_samples: dict[tuple[K, int], r.JournalRecord], version: object
) -> None:
    entry = r.JournalEntry.seal(r.GENESIS_HASH, union_samples[K.AI_CALL, 4])
    raw = {
        "prev_hash": entry.prev_hash,
        "record_hash": entry.record_hash,
        "record": {**entry.record.body(), "v": version},
    }
    with pytest.raises(r.ChainError) as refused:
        r.read_entry(canonical_bytes(raw))
    assert refused.value.fault is r.ChainFault.BAD_RECORD


@pytest.mark.parametrize(
    "first_pair", [(K.AI_CALL, 4), (K.CYCLE_STARTED, 3), (K.MANAGEMENT_REVIEW, 2)]
)
def test_modern_first_pair_checkpoint_rotation_and_reopen_keep_real_durable_bytes(
    tmp_path: Path, union_samples: dict[tuple[K, int], r.JournalRecord], first_pair: tuple[K, int]
) -> None:
    row = union_samples[first_pair]
    clock = ManualClock(row.at_utc_ns)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as owner:
        legacy = owner.append(union_samples[K.BRAIN_ADMIN, 1])
        owner.append(row)
        if isinstance(row, r.CycleStartedRecordV3):
            assert tuple((e.record.kind, e.record.v) for e in owner.replay()) == (
                (K.DAY_ANCHOR, 1),
                (K.BRAIN_ADMIN, 1),
                (K.CYCLE_STARTED, 3),
            )
        checkpoint = owner.checkpoint()
        assert type(checkpoint.record) is r.CheckpointRecordV2
        first_path = path_of(tmp_path, clock)
        first_bytes = first_path.read_bytes()
        clock.advance_ns(DAY_NS)
        owner.append(transition(clock))
        expected = owner.replay()
        assert all(
            isinstance(e.record, r.CheckpointRecordV2)
            for e in expected
            if e.record.kind is K.CHECKPOINT
        )
        second_path = path_of(tmp_path, clock)
        second_bytes = second_path.read_bytes()
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as restored:
        assert restored.replay() == expected
        assert restored.tip == expected[-1].record_hash
        assert (
            next(e.line() for e in restored.replay() if e.record_hash == legacy.record_hash)
            == legacy.line()
        )
    assert first_path.read_bytes().startswith(first_bytes)
    assert second_path.read_bytes() == second_bytes


def test_safe_completion_append_returns_only_after_actual_fsync(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    union_samples: dict[tuple[K, int], r.JournalRecord],
) -> None:
    row = union_samples[K.AI_CALL, 4]
    clock = ManualClock(row.at_utc_ns)
    synced: list[bytes] = []

    def sync(fd: int) -> None:
        os.fsync(fd)
        if stat.S_ISREG(os.fstat(fd).st_mode):
            synced.append(path_of(tmp_path, clock).read_bytes().splitlines()[-1])

    monkeypatch.setattr(journal_module, "_sync", sync)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as owner:
        entry = owner.append(row)
        assert synced[-1] == entry.line()
        assert r.read_entry(synced[-1]) == entry


def test_one_physical_history_contains_legacy_timing_hb_daily_invocation_and_horizon(
    tmp_path: Path,
    union_samples: dict[tuple[K, int], r.JournalRecord],
) -> None:
    pairs = (
        (K.BRAIN_ADMIN, 1),
        (K.CYCLE_STARTED, 3),
        (K.AI_INVOCATION, 3),
        (K.AI_CALL, 4),
        (K.MANAGEMENT_REVIEW, 2),
        (K.DAILY_SNAPSHOT_PLANNED, 1),
        (K.WEIGHT_SNAPSHOT, 2),
        (K.CALIBRATION_SNAPSHOT, 2),
    )
    selected = sorted((union_samples[pair] for pair in pairs), key=lambda row: row.at_utc_ns)
    clock = ManualClock(selected[0].at_utc_ns)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as owner:
        for row in selected:
            clock.advance_ns(row.at_utc_ns - clock.now_utc_ns())
            owner.append(row)
        checkpoint = owner.checkpoint()
        assert type(checkpoint.record) is r.CheckpointRecordV2
        expected = owner.replay()
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as recovered:
        assert recovered.replay() == expected
        assert {(e.record.kind, e.record.v) for e in expected} >= set(pairs)


def test_archived_mixed_day_without_checkpoint_refuses_valid_rechained_input(
    tmp_path: Path,
    union_samples: dict[tuple[K, int], r.JournalRecord],
) -> None:
    row = union_samples[K.AI_CALL, 4]
    clock = ManualClock(row.at_utc_ns)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as owner:
        owner.append(row)
        first_path = path_of(tmp_path, clock)
        clock.advance_ns(DAY_NS)
        owner.append(transition(clock))
    first = tuple(r.read_entry(line) for line in first_path.read_bytes().splitlines())[:-1]
    second_path = path_of(tmp_path, clock)
    second = tuple(r.read_entry(line) for line in second_path.read_bytes().splitlines())
    anchor = r.DayAnchorRecord.model_validate(
        {
            **second[0].record.body(),
            "previous_last_hash": first[-1].record_hash,
            "previous_records": len(first),
        },
        strict=True,
    )
    rebased = [r.JournalEntry.seal(first[-1].record_hash, anchor)]
    for entry in second[1:]:
        rebased.append(r.JournalEntry.seal(rebased[-1].record_hash, entry.record))
    first_bytes = b"".join(entry.line() + b"\n" for entry in first)
    second_bytes = b"".join(entry.line() + b"\n" for entry in rebased)
    first_path.write_bytes(first_bytes)
    second_path.write_bytes(second_bytes)
    assert r.verify_chain((first_bytes + second_bytes).splitlines())
    with pytest.raises(JournalBrokenError, match="JOURNAL_BROKEN"):
        BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest)
    assert (first_path.read_bytes(), second_path.read_bytes()) == (first_bytes, second_bytes)
