"""Original-row projections and actual PAPER quality rechecks; no calibration/model authority."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_calibration_custody import owner
from tests.unit.learn.runtime.test_training_runtime import external_example, record
from tests.unit.learn.test_records import training_example
from tests.unit.paper import DEADLINE, order, rig
from trader.learn.record.observations import PaperObservationReader, stored_paper_observation
from trader.store.errors import StoreError
from trader.store.repos.learn_training import LearnTrainingRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.learn_observations import PaperObservation, project_paper_observation
from trader_domain.learn_records import ShortfallInput, shortfall
from trader_domain.paper_results import PaperResultBatch, PaperResultQuality
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_ports import DispatchToken

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.learn_records import TrainingExample
    from trader_domain.venue_models import VenueScope

__all__ = ["owner"]


def _observed_example(observed_pnl: Decimal | None) -> TrainingExample:
    original = training_example()
    data = ShortfallInput(
        **(
            original.execution.shortfall_input.model_dump()
            | {
                "observed_net_pnl": observed_pnl,
                "observed_ledger_ref": "original-recurring-ledger"
                if observed_pnl is not None
                else None,
            }
        )
    )
    result = shortfall(data)
    observed = result.observed_net_r
    return external_example(
        execution=original.execution.model_dump(mode="json")
        | {"shortfall_input": data.model_dump(mode="json")},
        outcome=original.outcome.model_dump(mode="json")
        | {
            "observed_pnl": None if observed_pnl is None else str(observed_pnl),
            "observed_pnl_asset": None if observed_pnl is None else data.settlement_asset,
            "net_r": None if observed is None else str(observed.display()),
            "shortfall": result.model_dump(mode="json"),
            "excluded_from_learning": observed_pnl is None,
        },
    )


def test_original_stored_recurring_observed_ratio_survives_projection_and_page(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    saved = record(repo, _observed_example(Decimal(20)))
    assert repo.get_training(saved.example.example_id) == saved
    original = saved.example.outcome.shortfall.observed_net_r
    assert original is not None
    assert saved.example.outcome.shortfall.risk_unit.fraction() == 60
    assert original.fraction() == Fraction(1, 3)
    legacy = saved.example.outcome.net_r
    assert legacy is not None
    assert Fraction(legacy) != Fraction(1, 3)
    observation = stored_paper_observation(saved, as_of_ns=saved.recorded_ns)
    assert observation is not None
    assert observation.net_r == legacy
    assert observation.net_r_exact == original
    assert observation.net_r_exact.fraction() == Fraction(1, 3)
    page = repo.paper_observations_page_as_of(
        deadline_ns=owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        book=RiskBook.PAPER,
        as_of_ns=saved.recorded_ns,
    )
    assert page.observations == (observation,)
    assert page.observations[0].net_r_exact == original
    assert PaperObservation.from_bytes(observation.canonical_bytes()) == observation


def test_missing_observed_ledger_does_not_substitute_economic_net_r(owner: WriterThread) -> None:
    repo = LearnTrainingRepository(owner)
    saved = record(repo, _observed_example(None))
    assert saved.example.execution.shortfall_input.observed_net_pnl is None
    assert saved.example.outcome.shortfall.observed_net_r is None
    assert saved.example.outcome.shortfall.economic_net_r is not None
    assert saved.example.outcome.net_r is None
    assert repo.get_training(saved.example.example_id) == saved
    assert stored_paper_observation(saved, as_of_ns=saved.recorded_ns) is None
    page = repo.paper_observations_page_as_of(
        deadline_ns=owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        book=RiskBook.PAPER,
        as_of_ns=saved.recorded_ns,
    )
    assert page.observations == ()


def test_legacy_observation_wire_omits_the_absent_exact_ratio(owner: WriterThread) -> None:
    saved = record(LearnTrainingRepository(owner))
    observation = stored_paper_observation(saved, as_of_ns=saved.recorded_ns)
    assert observation is not None
    original = loads_strict(observation.canonical_bytes())
    assert isinstance(original, dict)
    original.pop("net_r_exact")
    legacy_bytes = canonical_bytes(original)
    legacy = PaperObservation.from_bytes(legacy_bytes)
    assert legacy.net_r_exact is None
    assert legacy.net_r == observation.net_r
    assert legacy.canonical_bytes() == legacy_bytes
    assert "net_r_exact" not in legacy.model_dump(mode="json")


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
            example = _observed_example(Decimal(20))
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
            observation_horizon = (
                owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            )
            selected = reader.paper_observations_as_of(
                book=RiskBook.PAPER,
                as_of_ns=saved.recorded_ns,
            )
            assert len(selected) == 1
            assert selected[0].paper_cut.event_id == original.saved.event_id
            assert selected[0].net_r_exact is not None
            assert selected[0].net_r_exact.fraction() == Fraction(1, 3)
            assert selected[0].net_r is not None
            assert Fraction(selected[0].net_r) != Fraction(1, 3)
            page = reader.paper_observations_page_as_of(
                book=RiskBook.PAPER, as_of_ns=saved.recorded_ns, deadline_ns=observation_horizon
            )
            assert page.observations == selected
            assert (
                page.observations[0].net_r_exact == saved.example.outcome.shortfall.observed_net_r
            )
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
                deadline_ns=observation_horizon,
            )
            assert rechecked.observations == ()
            assert rechecked.scanned_count == 1
            assert rechecked.next_cursor == saved.example.example_id

    asyncio.run(scenario())


def test_generic_paper_result_reader_accepts_original_deadline_without_financial_owner(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "generic-result-deadline") as paper:
            await paper.venue._genesis(paper.market.capture_clock())
            assert paper.repo.financial is None
            scope = paper.settings.scope
            legacy = paper.repo.result_batches(scope, after=0, limit=1)
            horizon = paper.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            bounded = paper.repo.result_batches(scope, after=0, limit=1, deadline_ns=horizon)
            assert bounded == legacy
            assert bounded

    asyncio.run(scenario())


def test_actual_sqlite_result_read_stops_at_original_deadline_before_query_finishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "physical-result-deadline") as paper:
            await paper.venue._genesis(paper.market.capture_clock())
            clock = paper.clock
            assert isinstance(clock, ManualClock)
            original_sync, original_mono = paper.repo._sync, clock.monotonic_ns
            horizon = original_mono() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            active = False
            checks = 0
            finished = False

            def observed_clock() -> int:
                nonlocal checks
                if active:
                    checks += 1
                    # query() checks first; the next check belongs to SQLite VM progress.
                    if checks == 2:
                        clock.advance_ns(horizon - original_mono())
                return original_mono()

            def physical_read(writer: WriterConnection, scopes: Iterable[VenueScope]) -> None:
                nonlocal active, finished
                original_sync(writer, scopes)
                active = True
                try:
                    writer.query(
                        "WITH RECURSIVE original_read(n) AS "
                        "(VALUES(1) UNION ALL SELECT n+1 FROM original_read WHERE n<1000000) "
                        "SELECT sum(n) FROM original_read"
                    )
                    finished = True
                finally:
                    active = False

            monkeypatch.setattr(clock, "monotonic_ns", observed_clock)
            monkeypatch.setattr(paper.repo, "_sync", physical_read)
            with pytest.raises(TimeoutError, match="PAPER_RESULT_ORIGINAL_READ_DEADLINE_EXPIRED"):
                paper.repo.result_batches(
                    paper.settings.scope, after=0, limit=1, deadline_ns=horizon
                )
            assert checks == 2
            assert not finished
            assert paper.owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]

    asyncio.run(scenario())


def test_bounded_paper_result_read_does_not_replace_the_callers_budget(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "nested-result-deadline") as paper:
            await paper.venue._genesis(paper.market.capture_clock())
            owner = paper.repo.owner
            observed = []

            def read(writer: WriterConnection) -> None:
                with writer.read_budget(lambda: observed.append("original-caller-budget")):
                    with pytest.raises(StoreError, match="WRITER_READ_BUDGET_OWNERSHIP_REQUIRED"):
                        paper.repo.result_batches(
                            paper.settings.scope,
                            after=0,
                            limit=1,
                            deadline_ns=owner.clock.monotonic_ns()
                            + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
                        )
                    before = len(observed)
                    writer.query("SELECT 1")
                    assert len(observed) > before

            owner.call(read)

    asyncio.run(scenario())
