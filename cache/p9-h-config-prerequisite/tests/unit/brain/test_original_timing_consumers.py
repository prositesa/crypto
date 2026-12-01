"""Ordinary v3 consumer DATA; no charter, native execution or ENTRY authority."""

from decimal import Decimal

import pytest
from pydantic import BaseModel

from tests.unit.brain.discussion_builders import (
    CLIM,
    NO_COUNTERS,
    PACK,
    SUBJECT,
    W_CLIM,
    forecast,
    probs,
)
from tests.unit.brain.record_builders import timing_records
from tests.unit.brain.test_original_timing_labels import timed_forecast_chain
from tests.unit.brain.test_original_timing_records import _management_pair
from trader.agent.brain import pool as pool_kernel
from trader.agent.brain import provperf, readviews, scores
from trader.agent.brain.scores import ScorePolicy
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ensemble import Candidate, candidate_gate, pool
from trader_domain.brain_pack import PackSession
from trader_domain.brain_records import (
    GENESIS_HASH,
    AdminVerb,
    AiCallRecordV3,
    BrainAdminRecord,
    CandidateRecord,
    CheckStatus,
    CycleStartedRecordV3,
    DecisionRecordV3,
    EpisodeOpenedRecord,
    ExchangeTimingV1,
    JournalEntry,
    RecordKind,
)
from trader_domain.brain_weights import WeightPolicy
from trader_domain.brain_wire import BrainReason
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_MS, ClockOffsetPolicy, ClockOffsetSnapshot, OffsetSample
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.market_quality import VerdictStatus
from trader_domain.venues import VenueId


def changed[Model: BaseModel](row: Model, **fields: object) -> Model:
    values = {name: getattr(row, name) for name in type(row).model_fields}
    values.update(fields)
    return type(row).model_validate(values, strict=True)


def final_entries(
    *, unknown_receipt: bool = False, bad_vote: bool = False
) -> tuple[JournalEntry, ...]:
    """Seal the real compiler/ensemble sample, including its actual candidate prefix."""
    rows = timing_records()
    start = rows[RecordKind.CYCLE_STARTED]
    opened = rows[RecordKind.EPISODE_OPENED]
    call = rows[RecordKind.AI_CALL]
    decision = rows[RecordKind.DECISION]
    assert isinstance(start, CycleStartedRecordV3)
    assert isinstance(opened, EpisodeOpenedRecord)
    assert isinstance(call, AiCallRecordV3)
    assert isinstance(decision, DecisionRecordV3)
    a, b = ProviderId.CLAUDE_CLI, ProviderId.AGY_CLI
    result = pool(
        [forecast(a, probs(6, 2, 2)), forecast(b, probs(6, 2, 2))],
        {a: Decimal("0.5"), b: Decimal("0.5")},
        CLIM,
        W_CLIM,
        subject=SUBJECT,
    )
    verdict = candidate_gate(result, VerdictStatus.PASS, PackSession.CONTINUOUS, NO_COUNTERS)
    assert isinstance(verdict, Candidate)
    candidate = CandidateRecord.of(
        result, verdict, cycle_id=start.cycle_id, at_utc_ns=opened.at_utc_ns
    )
    if unknown_receipt:
        call = changed(call, received=ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE"))
    if bad_vote:
        vote = decision.outcome.final
        assert vote is not None
        outcome = changed(decision.outcome, final=changed(vote, structured_sha256="a" * 64))
        decision = changed(
            decision,
            outcome=outcome,
            outcome_sha256=canonical_sha256(outcome.model_dump(mode="python")),
        )
    entries: list[JournalEntry] = []
    for row in (
        start,
        candidate,
        opened,
        rows[RecordKind.AI_CALL_PLANNED],
        rows[RecordKind.AI_DISPATCH],
        call,
    ):
        entries.append(JournalEntry.seal(entries[-1].record_hash if entries else GENESIS_HASH, row))
    assert entries[0].record_hash == opened.started_record_hash
    assert entries[1].record_hash == opened.candidate_record_hash
    decision = changed(decision, final_call_record_hash=entries[-1].record_hash)
    entries.append(JournalEntry.seal(entries[-1].record_hash, decision))
    return tuple(entries)


def test_timed_start_uses_actual_observation_instead_of_boundary() -> None:
    entry = final_entries()[0]
    start = entry.record
    assert isinstance(start, CycleStartedRecordV3)
    assert start.started.exchange_ms is not None
    projection = readviews.BrainReadProjection((entry,))
    assert projection.status_view(as_of_ms=start.boundary_exch_ms, providers=()).cycles_started == 0
    assert (
        projection.status_view(as_of_ms=start.started.exchange_ms, providers=()).cycles_started == 1
    )


def test_final_log_visibility_waits_for_actual_publication() -> None:
    entries = final_entries()
    decision = entries[-1].record
    assert isinstance(decision, DecisionRecordV3)
    assert decision.published.exchange_ms is not None
    projection = readviews.BrainReadProjection(entries)
    assert projection.log_view(as_of_ms=decision.published.exchange_ms - 1).visible == 0
    shown = projection.log_view(as_of_ms=decision.published.exchange_ms)
    assert shown.visible == 1
    assert shown.rows[0].record == decision
    # This actual sample is conditional and uses MARK_PRICE. Visibility supplies
    # no substitute BarrierPlan, order permission or candidate-price translation.


def test_unknown_final_receipt_has_no_legacy_time_fallback() -> None:
    projection = readviews.BrainReadProjection(final_entries(unknown_receipt=True))
    assert projection.log_view(as_of_ms=PACK.as_of_exch_ms + 86_400_000).visible == 0


def test_final_vote_hash_binding_refuses_log_without_poisoning_scoreboard() -> None:
    projection = readviews.BrainReadProjection(final_entries(bad_vote=True))
    assert projection.scoreboard_view(as_of_ms=PACK.as_of_exch_ms).cells == ()
    with pytest.raises(readviews.ReadViewRefusedError, match="READ_DECISION_BINDING_REFUSED"):
        projection.log_view(as_of_ms=PACK.as_of_exch_ms)


def test_final_tail_advance_and_restore_select_identical_bound_facts() -> None:
    entries = final_entries()
    decision = entries[-1].record
    assert isinstance(decision, DecisionRecordV3)
    assert decision.published.exchange_ms is not None
    incremental = readviews.BrainReadProjection(entries[:-1])
    assert incremental.log_view(as_of_ms=decision.published.exchange_ms).visible == 0
    incremental.extend(entries[-1:])
    restored = readviews.BrainReadProjection(entries)
    for as_of in (
        PACK.as_of_exch_ms,
        decision.published.exchange_ms,
        decision.published.exchange_ms + 1,
    ):
        assert incremental.log_view(as_of_ms=as_of) == restored.log_view(as_of_ms=as_of)
    assert incremental.entry_count == len(entries)


def performance(entries: tuple[JournalEntry, ...], as_of_ms: int) -> provperf.ProvPerf:
    return provperf.provider_performance(
        entries,
        load_pack=lambda digest: PACK if digest == PACK.content_sha256() else None,
        as_of_ms=as_of_ms,
        policy=ScorePolicy(cadence_s=900, weights=WeightPolicy()),
    )


def test_performance_uses_receipt_and_omits_unknown_receipt() -> None:
    entries = final_entries()
    call = entries[-2].record
    assert isinstance(call, AiCallRecordV3)
    assert call.received.exchange_ms is not None
    assert performance(entries, call.received.exchange_ms - 1).calls == ()
    rows = performance(entries, call.received.exchange_ms).calls
    assert len(rows) == 1
    assert rows[0].calls == 1
    assert performance(final_entries(unknown_receipt=True), call.received.exchange_ms).calls == ()


def test_late_answer_remains_performance_data_at_its_actual_receipt() -> None:
    entries = final_entries()
    call = entries[-2].record
    assert isinstance(call, AiCallRecordV3)
    host = call.deadline_utc_ns + NS_PER_MS
    snapshot = ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(),
        samples=(OffsetSample(0, 2_000_000, 2_000_000, host, host, host // NS_PER_MS),),
        invalidated=False,
    )
    received = ExchangeTimingV1.from_owned(
        OwnedExchangeObservation(
            VenueId.BINANCE, snapshot.project(host_utc_ns=host, monotonic_ns=host)
        )
    )
    result = changed(
        call.result,
        received_utc_ns=host,
        latency_ms=(host - call.result.started_utc_ns) // NS_PER_MS,
    )
    late = changed(
        call,
        at_utc_ns=host,
        result=result,
        received=received,
        check=CheckStatus.ABSTAIN,
        check_reason=BrainReason.LATE,
        check_message="original deadline elapsed",
    )
    late_entries = (*entries[:-2], JournalEntry.seal(entries[-3].record_hash, late))
    assert received.exchange_ms is not None
    assert performance(late_entries, received.exchange_ms - 1).calls == ()
    rows = performance(late_entries, received.exchange_ms).calls
    assert len(rows) == 1
    assert rows[0].check_refusals == ((BrainReason.LATE, 1),)
    assert rows[0].parsed == 0


def test_timed_roster_cannot_be_revised_by_a_later_backdated_disable() -> None:
    entries = final_entries()
    start = entries[0].record
    assert isinstance(start, CycleStartedRecordV3)
    assert start.started.exchange_ms is not None
    before = performance(entries, start.started.exchange_ms).providers
    assert ProviderId.CLAUDE_CLI in before
    disable = BrainAdminRecord(
        at_utc_ns=start.at_utc_ns - 1,
        verb=AdminVerb.PROVIDER_DISABLE,
        actor="HUMAN",
        device_id="unit-phone",
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=None,
        before_sha256="a" * 64,
        after_sha256="b" * 64,
        terms_status=None,
        switch_reason=None,
        code_chars=None,
    )
    after = (*entries, JournalEntry.seal(entries[-1].record_hash, disable))
    assert performance(after, start.started.exchange_ms).providers == before


def test_compiled_forecast_chain_reaches_pool_and_score_seen_cells() -> None:
    chain = timed_forecast_chain()
    start = chain.start.record
    assert isinstance(start, CycleStartedRecordV3)
    packs = {chain.pack.content_sha256(): chain.pack}
    load = packs.get
    cycle = pool_kernel._cycle(chain.entries, start.cycle_id, load)
    results = pool_kernel._results(cycle)
    assert len(results) == len(start.symbols) * len(start.horizons_s)
    assert all(result.ok_voters == 1 for result in results)
    joined = scores.scored_join(
        chain.entries, load_pack=load, as_of_ms=chain.pack.as_of_exch_ms + 45_000
    )
    assert len(joined.seen) == len(start.horizons_s)


@pytest.mark.parametrize("received_ms", [None, PACK.as_of_exch_ms + 180_001])
def test_unknown_or_late_forecast_is_not_a_pool_vote_or_score_cell(received_ms: int | None) -> None:
    chain = timed_forecast_chain(received_ms=received_ms)
    start = chain.start.record
    assert isinstance(start, CycleStartedRecordV3)
    packs = {chain.pack.content_sha256(): chain.pack}
    load = packs.get
    cycle = pool_kernel._cycle(chain.entries, start.cycle_id, load)
    assert all(result.ok_voters == 0 for result in pool_kernel._results(cycle))
    joined = scores.scored_join(
        chain.entries, load_pack=load, as_of_ms=chain.pack.as_of_exch_ms + 180_001
    )
    assert joined.seen == ()


def test_prediction_receipt_must_equal_the_actual_core_receipt() -> None:
    chain = timed_forecast_chain(prediction_receipt_ms=PACK.as_of_exch_ms + 45_001)
    start = chain.start.record
    assert isinstance(start, CycleStartedRecordV3)
    packs = {chain.pack.content_sha256(): chain.pack}
    load = packs.get
    with pytest.raises(pool_kernel.PoolRefusedError, match="POOL_PREDICTION_BINDING_REFUSED"):
        pool_kernel._results(pool_kernel._cycle(chain.entries, start.cycle_id, load))
    with pytest.raises(scores.ScoreRefusedError, match="SCORE_CALL_BINDING_REFUSED"):
        scores.scored_join(
            chain.entries, load_pack=load, as_of_ms=chain.pack.as_of_exch_ms + 45_001
        )


def test_management_v2_calls_do_not_enter_ordinary_consumers() -> None:
    chain = timed_forecast_chain()
    entries = list(chain.entries)
    for row in _management_pair():
        entries.append(JournalEntry.seal(entries[-1].record_hash, row))
    packs = {chain.pack.content_sha256(): chain.pack}
    as_of = chain.pack.as_of_exch_ms + 45_000
    joined = scores.scored_join(tuple(entries), load_pack=packs.get, as_of_ms=as_of)
    assert len(joined.calls) == 1
    assert isinstance(joined.calls[0], AiCallRecordV3)
    rows = provperf.provider_performance(
        tuple(entries),
        load_pack=packs.get,
        as_of_ms=as_of,
        policy=ScorePolicy(cadence_s=900, weights=WeightPolicy()),
    ).calls
    assert len(rows) == 1
    assert rows[0].calls == 1
