"""Original-row projections and actual PAPER quality rechecks; no calibration/model authority."""

import asyncio
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.runtime.test_training_runtime import external_example, record
from tests.unit.learn.test_records import training_example
from tests.unit.paper import DEADLINE, order, rig
from trader.learn.record.observations import PaperObservationReader, stored_paper_observation
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.learn_observations import project_paper_observation
from trader_domain.paper_results import PaperResultBatch, PaperResultQuality
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_ports import DispatchToken

__all__ = ["owner"]


def test_projection_keeps_original_identity_net_r_and_unavailable_stress(
    owner: WriterThread,
) -> None:
    saved = record(LearnTrainingRepository(owner))
    observation = stored_paper_observation(saved, as_of_ns=saved.recorded_ns)
    assert observation is not None
    identity = saved.example.identity
    assert observation.example_id == saved.example.example_id
    assert observation.trade_id == identity.trade_id
    assert observation.trade_intent_id == identity.trade_intent_id
    assert observation.decision_id == identity.decision_id
    assert observation.lineage_id == identity.lineage_id
    assert observation.plan_id == identity.plan_id
    assert observation.plan_family_id is None
    assert observation.rule_version == identity.rule_version
    assert observation.cluster_id == identity.cluster_id
    assert observation.cost_model_version == identity.cost_model_version
    assert observation.net_r == saved.example.outcome.net_r
    assert observation.source_event_id == saved.source_event_id
    assert observation.source_sha256 == saved.source_sha256
    assert observation.stress_net_r_2x is None
    assert observation.stress_source_ref is None


def test_plan_family_projection_preserves_the_original_nullable_identity(
    owner: WriterThread,
) -> None:
    raw = loads_strict(training_example().canonical_bytes())
    assert isinstance(raw, dict)
    assert isinstance(raw["identity"], dict)
    example = external_example(
        identity=raw["identity"] | {"plan_id": None, "plan_family_id": "family"}
    )
    saved = record(LearnTrainingRepository(owner), example)
    observation = stored_paper_observation(saved, as_of_ns=saved.recorded_ns)
    assert observation is not None
    assert observation.plan_id is None
    assert observation.plan_family_id == "family"


def test_exchange_trigger_time_is_not_rounded_or_compared_with_core_utc(
    owner: WriterThread,
) -> None:
    raw = loads_strict(training_example().canonical_bytes())
    assert isinstance(raw, dict)
    assert isinstance(raw["timing"], dict)
    trigger = owner.clock.now_utc_ns() + 987_654_321
    example = external_example(timing=raw["timing"] | {"trigger_event_t": trigger})
    saved = record(LearnTrainingRepository(owner), example)
    observation = stored_paper_observation(saved, as_of_ns=saved.recorded_ns)
    assert observation is not None
    assert observation.trigger_event_t == trigger
    assert observation.trigger_event_t > observation.recorded_ns
    assert observation.closed_utc_ns == saved.closed_utc_ns


def test_projection_excludes_a_future_recording_and_a_future_original_utc_close(
    owner: WriterThread,
) -> None:
    saved = record(LearnTrainingRepository(owner))
    assert stored_paper_observation(saved, as_of_ns=saved.recorded_ns - 1) is None
    assert (
        project_paper_observation(
            saved.example,
            source_event_id=saved.source_event_id,
            source_sha256=saved.source_sha256,
            recorded_ns=saved.recorded_ns,
            closed_utc_ns=saved.recorded_ns + 1,
            quality_json=saved.quality_json,
            exclusions=(),
            as_of_ns=saved.recorded_ns,
        )
        is None
    )


@pytest.mark.parametrize(
    "quality",
    [
        {},
        {"quality": "UNKNOWN"},
        {"quality": "INCOMPLETE"},
        {"quality": "COMPLETE", "coverage_complete": True, "unreplayed_gaps": []},
    ],
)
def test_missing_or_noncomplete_original_quality_never_becomes_an_observation(
    owner: WriterThread,
    quality: dict[str, object],
) -> None:
    saved = record(LearnTrainingRepository(owner))
    assert (
        project_paper_observation(
            saved.example,
            source_event_id=saved.source_event_id,
            source_sha256=saved.source_sha256,
            recorded_ns=saved.recorded_ns,
            closed_utc_ns=saved.closed_utc_ns,
            quality_json=canonical_bytes(quality),
            exclusions=(),
            as_of_ns=saved.recorded_ns,
        )
        is None
    )


def test_original_exclusions_are_retained_in_store_and_never_projected(owner: WriterThread) -> None:
    repo = LearnTrainingRepository(owner)
    saved = record(repo, exclusions=("PAPER_INCOMPLETE",))
    assert repo.get_training(saved.example.example_id) == saved
    assert stored_paper_observation(saved, as_of_ns=saved.recorded_ns) is None


def test_live_source_is_not_relabelled_as_paper(owner: WriterThread) -> None:
    raw = loads_strict(training_example().canonical_bytes())
    assert isinstance(raw, dict)
    assert isinstance(raw["identity"], dict)
    example = external_example(identity=raw["identity"] | {"book": "LIVE"})
    saved = record(LearnTrainingRepository(owner))
    assert (
        project_paper_observation(
            example,
            source_event_id=saved.source_event_id,
            source_sha256=saved.source_sha256,
            recorded_ns=saved.recorded_ns,
            closed_utc_ns=saved.closed_utc_ns,
            quality_json=saved.quality_json,
            exclusions=(),
            as_of_ns=saved.recorded_ns,
        )
        is None
    )


def quality_bytes(batch: PaperResultBatch) -> bytes:
    return canonical_bytes(
        {
            "event_id": batch.saved.event_id,
            "sequence": batch.saved.sequence,
            "revision": batch.saved.revision,
            "closed_utc_ns": batch.saved.transition.utc_ns,
            "from_utc_ns": batch.from_utc_ns,
            "through_utc_ns": batch.through_utc_ns,
            "coverage_complete": batch.coverage_complete,
            "quality": batch.quality.value,
            "unreplayed_gaps": [gap.model_dump(mode="json") for gap in batch.unreplayed_gaps],
        }
    )


def test_actual_gap_recheck_excludes_an_old_complete_snapshot(
    owner: WriterThread,
    tmp_path: Path,
) -> None:
    """Controlled training context; the quality cuts/gap are the actual PAPER repository's."""

    async def scenario() -> None:
        with rig(tmp_path / "observation-quality") as paper:
            await paper.venue._genesis(paper.market.capture_clock())
            paper.repo.result_baseline()
            deadline = paper.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            await asyncio.to_thread(
                paper.repo.record_restart_results,
                paper.clock.now_utc_ns(),
                deadline_ns=deadline,
            )
            request = order(paper.settings.profiles[0])
            await paper.venue.submit_order(
                DispatchToken(request.dispatch_key),
                request,
                deadline_ns=DEADLINE,
            )
            paper.inputs.publish()
            await paper.venue.refresh()
            original = paper.repo.result_batches(paper.settings.scope, after=0, limit=256)[-1]
            assert original.quality is PaperResultQuality.COMPLETE
            assert original.saved.transition.state.engines[0].quantity != 0
            clock = owner.clock
            assert isinstance(clock, ManualClock)
            clock.advance_ns(paper.clock.now_utc_ns() - clock.now_utc_ns())
            repo = LearnTrainingRepository(owner)
            example = training_example()
            source = {
                "training_example": loads_strict(example.canonical_bytes()),
                "paper_result_event_id": original.saved.event_id,
                "paper_result_sequence": original.saved.sequence,
            }
            saved = repo.record_training(
                example,
                source_event_id="controlled-original-close",
                source_json=canonical_bytes(source),
                quality_json=quality_bytes(original),
                exclusions=(),
                deadline_ns=owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
            )
            reader = PaperObservationReader(repo, paper.repo)
            selected = reader.paper_observations_as_of(
                book=RiskBook.PAPER,
                as_of_ns=saved.recorded_ns,
            )
            assert len(selected) == 1
            assert selected[0].paper_cut.event_id == original.saved.event_id
            page = reader.paper_observations_page_as_of(
                book=RiskBook.PAPER, as_of_ns=saved.recorded_ns
            )
            assert page.observations == selected
            paper.restart()
            paper.repo.result_baseline()
            paper.clock.advance_ns(NS_PER_S)
            deadline = paper.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            await asyncio.to_thread(
                paper.repo.record_restart_results,
                paper.clock.now_utc_ns(),
                deadline_ns=deadline,
            )
            # The stored snapshot has not changed. The real current gap census excludes it.
            assert stored_paper_observation(saved, as_of_ns=saved.recorded_ns) is not None
            reader = PaperObservationReader(repo, paper.repo)
            assert (
                reader.paper_observations_as_of(
                    book=RiskBook.PAPER,
                    as_of_ns=saved.recorded_ns,
                )
                == ()
            )
            rechecked = reader.paper_observations_page_as_of(
                book=RiskBook.PAPER,
                as_of_ns=page.as_of_ns,
                training_audit_highwater=page.training_audit_highwater,
            )
            assert rechecked.observations == ()
            assert rechecked.scanned_count == 1
            assert rechecked.next_cursor == saved.example.example_id

    asyncio.run(scenario())
