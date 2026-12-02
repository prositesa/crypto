"""Original timing codec DATA and actual journal lifetime; no native/charter authority."""

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.brain.discussion_builders import PACK, PACK_REF, SYMBOL, full_quorum
from tests.unit.brain.management_builders import management_reply, management_request
from tests.unit.brain.record_builders import (
    AT_NS,
    EMPTY_SHA,
    OTHER_SHA,
    call_result,
    sample_records,
    timing_records,
)
from tests.unit.brain.test_journal import path_of, state_digest
from tests.unit.brain.test_record_v2 import account_add, started_policy
from trader.agent.brain.journal import BrainJournal
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import discussion_outcome
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_pack import EvidencePack, pack_bytes
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallPlannedRecord,
    AiCallRecordV2,
    AiCallRecordV3,
    AiDispatchRecord,
    AiDispatchRecordV2,
    BrainAdminRecordV2,
    ChainError,
    ChainFault,
    CheckpointRecordV2,
    CheckStatus,
    CycleStartedRecordV3,
    DecisionRecord,
    DecisionRecordV2,
    DecisionRecordV3,
    ExchangeObservationV1,
    ExchangeTimingV1,
    JournalEntry,
    JournalRecord,
    OriginalDeadlineV1,
    RecordKind,
    read_entry,
)
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallOutcome, CallPurpose
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.clock import (
    NS_PER_S,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ClockOffsetState,
    ManualClock,
    OffsetReason,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.venues import VenueId

TIMING_PAIRS = (
    (RecordKind.CYCLE_STARTED, 3),
    (RecordKind.EPISODE_OPENED, 1),
    (RecordKind.AI_CALL_PLANNED, 1),
    (RecordKind.AI_DISPATCH, 3),
    (RecordKind.AI_CALL, 3),
    (RecordKind.DECISION, 3),
)
# The actual pre-timing corpus, including all reader9 MANAGEMENT pairs. This is
# a compatibility input list, not a restriction on later legitimate additions.
OLD_PAIRS = (
    (RecordKind.CYCLE_STARTED, 1),
    (RecordKind.CYCLE_SKIPPED, 1),
    (RecordKind.CYCLE_ABORTED, 1),
    (RecordKind.AI_CALL, 1),
    (RecordKind.POOL, 1),
    (RecordKind.CANDIDATE, 1),
    (RecordKind.DECISION, 1),
    (RecordKind.PREDICTION, 1),
    (RecordKind.OUTCOME_LABEL, 1),
    (RecordKind.SCORE, 1),
    (RecordKind.WEIGHT_SNAPSHOT, 1),
    (RecordKind.CALIBRATION_SNAPSHOT, 1),
    (RecordKind.PROVIDER_STATE, 1),
    (RecordKind.BRAIN_ADMIN, 1),
    (RecordKind.SECURITY_EVENT, 1),
    (RecordKind.DAY_ANCHOR, 1),
    (RecordKind.CHECKPOINT, 1),
    (RecordKind.AI_DISPATCH, 1),
    (RecordKind.CYCLE_FINISHED, 2),
    (RecordKind.AI_INVOCATION, 2),
    (RecordKind.ACCOUNT_OPERATION, 1),
    (RecordKind.CANARY_VERDICT, 1),
    (RecordKind.INSTALLATION_OBSERVATION, 1),
    (RecordKind.VERSION_STATUS_CONSUMPTION, 1),
    (RecordKind.MANAGEMENT_REVIEW, 1),
    (RecordKind.CYCLE_STARTED, 2),
    (RecordKind.BRAIN_ADMIN, 2),
    (RecordKind.CHECKPOINT, 2),
    (RecordKind.DECISION, 2),
    (RecordKind.AI_DISPATCH, 2),
    (RecordKind.AI_CALL, 2),
)


@pytest.fixture(scope="module")
def timed() -> dict[RecordKind, JournalRecord]:
    return timing_records()


def _plan(timed: dict[RecordKind, JournalRecord]) -> AiCallPlannedRecord:
    row = timed[RecordKind.AI_CALL_PLANNED]
    assert isinstance(row, AiCallPlannedRecord)
    return row


def _management_pair() -> tuple[AiDispatchRecordV2, AiCallRecordV2]:
    request = management_request()
    prompt_hash = canonical_sha256((request.system_text, request.user_text))
    debit = AiDispatchRecordV2(
        at_utc_ns=2000,
        request_id=request.request_id,
        cycle_id=request.cycle_id,
        episode_id=request.scope.episode_id,
        symbol=None,
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=request.account_id,
        model_id=request.model_id,
        role=Role.FINAL,
        purpose=CallPurpose.DECISION,
        round_no=0,
        attempt=0,
        output_schema_id="review.v2",
        pack_sha256=request.pack_sha256,
        pack_ref=request.pack_ref,
        prompt_sha256=prompt_hash,
        charter_sha256=EMPTY_SHA,
        context_ref="core:compatibility-unit",
        context_generation=1,
        context_sha256=OTHER_SHA,
        deadline_utc_ns=request.deadline_utc_ns,
        scope_kind="MANAGEMENT",
        scope=request.scope,
    )
    output = management_reply(request.pack_ref)
    result = call_result(
        request_id=request.request_id,
        account_id=request.account_id,
        model=request.model_id,
        output_json=output,
        output_sha256=hashlib.sha256(output.encode("ascii")).hexdigest(),
        started_utc_ns=2000,
        received_utc_ns=3000,
        latency_ms=0,
    )
    completed = AiCallRecordV2(
        at_utc_ns=3000,
        request_id=request.request_id,
        cycle_id=request.cycle_id,
        episode_id=request.scope.episode_id,
        symbol=None,
        role=Role.FINAL,
        purpose=CallPurpose.DECISION,
        round_no=0,
        attempt=0,
        output_schema_id="review.v2",
        pack_sha256=request.pack_sha256,
        pack_ref=request.pack_ref,
        prompt_sha256=prompt_hash,
        deadline_utc_ns=request.deadline_utc_ns,
        result=result,
        check=CheckStatus.PARSED,
        check_reason=None,
        check_message=None,
        scope_kind="MANAGEMENT",
        scope=request.scope,
    )
    return debit, completed


@pytest.fixture(scope="module")
def legacy_pairs() -> dict[tuple[RecordKind, int], JournalRecord]:
    samples = sample_records()
    rows = [row for row in samples.values() if (row.kind, row.v) in OLD_PAIRS]
    checkpoint = samples[RecordKind.CHECKPOINT]
    original_decision = samples[RecordKind.DECISION].body()
    original_decision.pop("mode")
    rows.extend(
        (
            started_policy(),
            BrainAdminRecordV2.model_validate(account_add(), strict=True),
            CheckpointRecordV2.model_validate({**checkpoint.body(), "v": 2}, strict=True),
            DecisionRecordV2.model_validate(
                {**original_decision, "v": 2, "book": "PAPER"}, strict=True
            ),
            *_management_pair(),
        )
    )
    return {(row.kind, row.v): row for row in rows}


@pytest.mark.parametrize(("kind", "version"), OLD_PAIRS)
def test_reader_keeps_every_existing_pair_and_its_exact_serialized_bytes(
    legacy_pairs: dict[tuple[RecordKind, int], JournalRecord], kind: RecordKind, version: int
) -> None:
    row = legacy_pairs[kind, version]
    entry = JournalEntry.seal(GENESIS_HASH, row)
    original = entry.line()
    restored = read_entry(original)
    assert restored == entry
    assert restored.line() == original
    assert type(restored.record) is type(row)


@pytest.mark.parametrize(("kind", "version"), TIMING_PAIRS)
def test_timing_pair_round_trip_keeps_actual_supplied_fields(
    timed: dict[RecordKind, JournalRecord], kind: RecordKind, version: int
) -> None:
    row = timed[kind]
    assert row.v == version
    entry = JournalEntry.seal(GENESIS_HASH, row)
    assert read_entry(entry.line()) == entry
    assert read_entry(entry.line()).line() == entry.line()


@pytest.mark.parametrize(("kind", "_version"), TIMING_PAIRS)
def test_unknown_version_refuses_at_closed_pair_decoder(
    timed: dict[RecordKind, JournalRecord], kind: RecordKind, _version: int
) -> None:
    body = timed[kind].body()
    body["v"] = 99
    line = canonical_bytes({"prev_hash": GENESIS_HASH, "record": body, "record_hash": EMPTY_SHA})
    with pytest.raises(ChainError) as caught:
        read_entry(line)
    assert caught.value.fault is ChainFault.BAD_RECORD


def _owned(
    *, missing: bool = False, invalidated: bool = False, alarm: bool = False
) -> OwnedExchangeObservation:
    policy = ClockOffsetPolicy()
    offset = (policy.offset_alarm_ms + 1) * 1_000_000 if alarm else 5_000_000
    samples = (
        ()
        if missing or invalidated
        else (
            OffsetSample(
                offset, 2_000_000, 2_000_000, AT_NS, NS_PER_S, (AT_NS + offset) // 1_000_000
            ),
        )
    )
    snapshot = ClockOffsetSnapshot(policy=policy, samples=samples, invalidated=invalidated)
    return OwnedExchangeObservation(
        VenueId.BINANCE, snapshot.project(host_utc_ns=AT_NS, monotonic_ns=NS_PER_S)
    )


def test_known_observation_preserves_exact_sample_estimate_and_source() -> None:
    owned = _owned()
    value = ExchangeObservationV1.from_owned(owned)
    assert value.to_owned() == owned
    assert value.source is VenueId.BINANCE
    assert value.host_utc_ns == owned.point.host_utc_ns
    assert value.monotonic_ns == owned.point.monotonic_ns
    assert value.selected_sample is not None
    assert value.selected_sample.to_sample() == owned.point.selected_sample
    assert value.estimate.to_estimate() == owned.point.estimate
    encoded = canonical_bytes(value.model_dump(mode="python"))
    assert ExchangeObservationV1.model_validate_json(encoded).to_owned() == owned
    timing = ExchangeTimingV1.from_owned(owned)
    assert timing.exchange_ms == (owned.point.host_utc_ns + 5_000_000) // 1_000_000
    assert timing.unavailable_reason is None


@pytest.mark.parametrize("invalidated", [False, True])
def test_unavailable_offset_retains_actual_missing_sample_and_reason(invalidated: bool) -> None:
    owned = _owned(missing=True, invalidated=invalidated)
    value = ExchangeTimingV1.from_owned(owned)
    assert value.exchange_ms is None
    assert value.unavailable_reason == "OFFSET_UNAVAILABLE"
    assert value.observation is not None
    assert value.observation.selected_sample is None
    assert value.observation.estimate.reasons == owned.point.estimate.reasons
    assert value.observation.estimate.reasons == (
        OffsetReason.INVALIDATED if invalidated else OffsetReason.NO_SAMPLE,
    )
    assert value.observation.to_owned() == owned
    assert (
        ExchangeTimingV1.unavailable("OFFSET_UNAVAILABLE", observation=value.observation) == value
    )


def test_offset_alarm_remains_known_data_without_becoming_entry_permission() -> None:
    owned = _owned(alarm=True)
    assert owned.point.estimate.state is ClockOffsetState.NO_TRADE
    assert owned.point.estimate.usable_for_signing
    value = ExchangeTimingV1.from_owned(owned)
    assert value.exchange_ms is not None
    assert value.unavailable_reason is None
    assert value.observation is not None
    assert value.observation.estimate.reasons == owned.point.estimate.reasons


@pytest.mark.parametrize(
    "fault", ["invented_time", "missing_reason", "both", "wrong_correction", "missing_observation"]
)
def test_timing_known_or_unavailable_fields_cannot_contradict_the_capture(fault: str) -> None:
    source = ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")
    known = ExchangeTimingV1.from_owned(_owned())
    fields = source.model_dump(mode="python")
    if fault == "invented_time":
        fields["exchange_ms"] = 0
    elif fault == "missing_reason":
        fields["unavailable_reason"] = None
    elif fault == "both":
        fields = {**known.model_dump(mode="python"), "unavailable_reason": "OFFSET_UNAVAILABLE"}
    elif fault == "wrong_correction":
        assert known.exchange_ms is not None
        fields = {**known.model_dump(mode="python"), "exchange_ms": known.exchange_ms + 1}
    else:
        fields["unavailable_reason"] = "OFFSET_UNAVAILABLE"
    with pytest.raises(ValidationError):
        ExchangeTimingV1.model_validate(fields, strict=True)


@pytest.mark.parametrize(
    "field", ["uncertainty_ns", "rtt_ns", "sample_age_ns", "samples_usable", "samples_held"]
)
def test_decoded_observation_reuses_existing_owned_estimate_invariants(field: str) -> None:
    fields = ExchangeObservationV1.from_owned(_owned()).model_dump(mode="python")
    fields["estimate"][field] = -1
    with pytest.raises(ValidationError):
        ExchangeObservationV1.model_validate_json(canonical_bytes(fields))


def test_original_deadline_keeps_the_supplied_pair_and_is_frozen(
    timed: dict[RecordKind, JournalRecord],
) -> None:
    planned = _plan(timed)
    deadline = planned.original_deadline
    pair = (deadline.deadline_utc_ns, deadline.deadline_exch_ms)
    before = canonical_bytes(deadline.model_dump(mode="python"))
    assert deadline.deadline_utc_ns == planned.request.deadline_utc_ns
    restored = OriginalDeadlineV1.model_validate_json(before)
    assert (restored.deadline_utc_ns, restored.deadline_exch_ms) == pair
    with pytest.raises(ValidationError):
        # This is ordinary assignment, not an unsafe model constructor.
        deadline.deadline_utc_ns += 1  # type: ignore[misc]
    assert canonical_bytes(deadline.model_dump(mode="python")) == before
    with pytest.raises(ValidationError):
        OriginalDeadlineV1(
            deadline_utc_ns=pair[0],
            deadline_exch_ms=pair[1],
            origin=ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE"),
        )


@pytest.mark.parametrize(
    "fault",
    [
        "request_hash",
        "prompt_hash",
        "pack_hash",
        "other_pack",
        "material_hash",
        "material_subject",
        "deadline",
        "missing_episode",
        "missing_material",
        "management",
    ],
)
def test_planned_record_refuses_unbound_original_inputs(
    timed: dict[RecordKind, JournalRecord], fault: str
) -> None:
    planned = _plan(timed)
    fields = planned.model_dump(mode="python")
    if fault == "request_hash":
        fields["request_sha256"] = EMPTY_SHA
    elif fault == "prompt_hash":
        fields["prompt_sha256"] = EMPTY_SHA
    elif fault == "pack_hash":
        fields["pack_document_sha256"] = EMPTY_SHA
    elif fault == "other_pack":
        other = EvidencePack.seal(
            as_of_exch_ms=PACK.as_of_exch_ms + 1,
            symbols=PACK.symbols,
            self_review=PACK.self_review,
        )
        raw_pack = pack_bytes(other)
        fields["pack_document"] = raw_pack.decode("ascii")
        fields["pack_document_sha256"] = hashlib.sha256(raw_pack).hexdigest()
    elif fault == "material_hash":
        fields["material_sha256"] = EMPTY_SHA
    elif fault == "material_subject":
        assert planned.material_document is not None
        material = json.loads(planned.material_document)
        material["symbol"] = "ETHUSDT"
        raw_material = canonical_bytes(material)
        fields["material_document"] = raw_material.decode("ascii")
        fields["material_sha256"] = hashlib.sha256(raw_material).hexdigest()
    elif fault == "deadline":
        fields["original_deadline"]["deadline_utc_ns"] += 1
    elif fault == "missing_episode":
        fields["episode_opened_record_hash"] = None
    elif fault == "missing_material":
        fields["material_document"] = None
        fields["material_sha256"] = None
    else:
        fields["request"] = management_request().model_dump(mode="python")
    with pytest.raises(ValidationError):
        AiCallPlannedRecord.model_validate(fields, strict=True)


def test_canonical_document_keeps_unicode_semantics_and_rejects_raw_noncanonical_utf8() -> None:
    rows = timing_records(peer_thesis="تحليل البيانات فقط")
    planned = _plan(rows)
    assert planned.material_document is not None
    raw = planned.material_document.encode("utf-8")
    assert raw.isascii()
    material = loads_strict(raw)
    assert isinstance(material, dict)
    assert "تحليل البيانات فقط" in [peer["thesis"] for peer in material["data"]["peer_answers"]]
    assert (
        AiCallPlannedRecord.model_validate_json(canonical_bytes(planned.body())).material_document
        == planned.material_document
    )
    noncanonical = json.dumps(material, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    assert not noncanonical.isascii()
    with pytest.raises(ValidationError):
        AiCallPlannedRecord.model_validate(
            {
                **planned.model_dump(mode="python"),
                "material_document": noncanonical,
                "material_sha256": hashlib.sha256(noncanonical.encode("utf-8")).hexdigest(),
            },
            strict=True,
        )


@pytest.mark.parametrize("kind", [RecordKind.AI_DISPATCH, RecordKind.AI_CALL])
def test_v3_is_not_a_management_or_probe_codec(
    timed: dict[RecordKind, JournalRecord], kind: RecordKind
) -> None:
    row = timed[kind]
    with pytest.raises(ValidationError):
        type(row).model_validate({**row.body(), "purpose": CallPurpose.PROBE}, strict=True)
    management = _management_pair()[0 if kind is RecordKind.AI_DISPATCH else 1]
    with pytest.raises(ValidationError):
        type(row).model_validate({**management.body(), "v": 3}, strict=True)


def test_ordinary_probe_keeps_its_existing_v1_codec() -> None:
    original = sample_records()[RecordKind.AI_DISPATCH]
    probe = AiDispatchRecord.model_validate(
        {
            **original.body(),
            "purpose": CallPurpose.PROBE,
            "pack_sha256": None,
            "pack_ref": None,
            "charter_sha256": None,
        },
        strict=True,
    )
    encoded = JournalEntry.seal(GENESIS_HASH, probe)
    assert read_entry(encoded.line()) == encoded


def test_planning_a_valid_native_probe_does_not_create_an_ordinary_timed_call(
    timed: dict[RecordKind, JournalRecord],
) -> None:
    original = _plan(timed)
    request = BrainCallRequest(
        request_id=request_id_of(
            original.request.cycle_id, Role.FORECASTER, original.provider_id, 0
        ),
        cycle_id=original.request.cycle_id,
        role=Role.FORECASTER,
        purpose=CallPurpose.PROBE,
        output_schema_id="brain.canary.v1",
        pack_sha256=None,
        pack_ref=None,
        system_text="synthetic probe role",
        user_text="synthetic probe input",
        model_id=original.request.model_id,
        account_id=original.request.account_id,
        deadline_utc_ns=original.request.deadline_utc_ns,
    )
    with pytest.raises(ValidationError, match="original native decision request"):
        AiCallPlannedRecord.model_validate(
            {
                **original.body(),
                "request": request,
                "request_sha256": canonical_sha256(request.model_dump(mode="python")),
                "prompt_sha256": canonical_sha256((request.system_text, request.user_text)),
            },
            strict=True,
        )


def test_received_output_and_hash_are_not_changed_when_exchange_receipt_is_unavailable(
    timed: dict[RecordKind, JournalRecord],
) -> None:
    original = timed[RecordKind.AI_CALL]
    assert isinstance(original, AiCallRecordV3)
    row = AiCallRecordV3.model_validate(
        {**original.body(), "received": ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")},
        strict=True,
    )
    assert row.result.output_json == original.result.output_json
    assert row.result.output_sha256 == original.result.output_sha256
    assert row.result.received_utc_ns == original.result.received_utc_ns
    assert row.received.exchange_ms is None
    assert row.received.unavailable_reason == "SOURCE_UNAVAILABLE"
    entry = JournalEntry.seal(GENESIS_HASH, row)
    assert read_entry(entry.line()) == entry


def test_final_publication_needs_the_actual_final_result_reference(
    timed: dict[RecordKind, JournalRecord],
) -> None:
    original = timed[RecordKind.DECISION]
    assert isinstance(original, DecisionRecordV3)
    assert original.outcome.final is not None
    with pytest.raises(ValidationError):
        DecisionRecordV3.model_validate(
            {**original.body(), "final_call_record_hash": None}, strict=True
        )


@pytest.mark.parametrize("received_final", [False, True])
def test_no_decision_can_preserve_absent_or_received_unusable_final(
    timed: dict[RecordKind, JournalRecord], received_final: bool
) -> None:
    original = timed[RecordKind.DECISION]
    completed = timed[RecordKind.AI_CALL]
    assert isinstance(original, DecisionRecordV3)
    assert isinstance(completed, AiCallRecordV3)
    outcome = discussion_outcome(full_quorum()[:-1], pack_ref=PACK_REF, symbol=SYMBOL)
    old = DecisionRecord.of(outcome, cycle_id=original.cycle_id, at_utc_ns=original.at_utc_ns)
    final_hash = None
    if received_final:
        result_fields = completed.result.model_dump(mode="python")
        result_fields.update(
            outcome=CallOutcome.ABSTAIN,
            reason=BrainReason.TIMEOUT,
            output_json=None,
            output_sha256=None,
        )
        unusable = AiCallRecordV3.model_validate(
            {
                **completed.body(),
                "result": result_fields,
                "check": CheckStatus.NOT_CHECKED,
            },
            strict=True,
        )
        final_hash = JournalEntry.seal(completed.dispatch_record_hash, unusable).record_hash
    row = DecisionRecordV3.model_validate(
        {
            **old.body(),
            "v": 3,
            "episode_opened_record_hash": original.episode_opened_record_hash,
            "final_call_record_hash": final_hash,
            "published": original.published,
        },
        strict=True,
    )
    assert row.outcome.final is None
    assert row.final_call_record_hash == final_hash


def test_first_v3_start_uses_modern_checkpoint_and_reopens_exact_bytes(
    tmp_path: Path, timed: dict[RecordKind, JournalRecord]
) -> None:
    start = timed[RecordKind.CYCLE_STARTED]
    assert isinstance(start, CycleStartedRecordV3)
    clock = ManualClock(start.at_utc_ns)
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=state_digest) as owner:
        first = owner.append(start)
        checkpoint = owner.checkpoint()
        assert isinstance(checkpoint.record, CheckpointRecordV2)
        assert {row.kind: row.count for row in checkpoint.record.kind_counts}[
            RecordKind.CYCLE_STARTED
        ] == 1
        expected = owner.replay()
        assert first.record == start
        saved = path_of(directory, clock).read_bytes()
    with BrainJournal.open(directory, clock, state_digest=state_digest) as reopened:
        assert reopened.replay() == expected
        assert reopened.tip == checkpoint.record_hash
    assert path_of(directory, clock).read_bytes() == saved
