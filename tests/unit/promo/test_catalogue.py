"""Original FULL historical DATA controls; Linux execution remains required.

The native registrar publishes real RuleVersion/definition identities. Promotion
callbacks below are labelled storage DATA and do not claim gate/Risk/HUMAN PASS.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo import test_promotion_repository as stored
from tests.unit.promo import test_strategy_registration as registrar
from tests.unit.promo.async_support import run_case
from trader.learn.promote.catalogue import AuditHead, CatalogueAfter, CatalogueBudgetError
from trader.learn.promote.models import (
    CriterionRecord,
    PolicyPin,
    PromotionBundleDecision,
    PromotionBundleResult,
    PromotionDecision,
    PromotionNiche,
    PromotionParticipantChange,
    PromotionResult,
    PromotionUnavailable,
    UninitializedPromotionResult,
)
from trader.store import WriterConnection, core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.promotion import PromotionCatalogueUnavailableError, PromotionRepository
from trader.store.repos.strategy import StrategyRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import ManualClock
from trader_domain.promo_desk import DeskVerdict
from trader_domain.promo_gate import RowOutcome
from trader_domain.promo_pin import demotion_pin
from trader_domain.promo_stage import LiveSubState, Stage
from trader_domain.promotion_catalogue_port import CatalogueCursorError

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.learn.promote.catalogue import CataloguePage
    from trader.learn.promote.models import (
        ObserveStartInput,
        PromotionInput,
        PromotionSnapshot,
        SourceDocument,
    )
    from trader.learn.promote.strategy_registration import StrategyRegistrationReceipt

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_READ_BOUND = 1_048_576


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[ExecutionStoreRuntime]:
    store = ExecutionStoreRuntime(ManualClock(100), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        yield store
    finally:
        store.close()


def _repository(runtime: ExecutionStoreRuntime) -> PromotionRepository:
    return PromotionRepository(
        runtime.core_writer,
        strategies=StrategyRepository(runtime.core_writer, max_definition_bytes=262_144),
    )


async def _registered(
    runtime: ExecutionStoreRuntime,
) -> tuple[StrategyRegistrationReceipt, StrategyRegistrationReceipt]:
    parent, child = registrar._publish_parent_and_child(runtime)
    first = await registrar._register(runtime, registrar._definition(parent))
    second = await registrar._register(
        runtime, registrar._definition(child), parent=first.registration.strategy_version_id
    )
    return first, second


async def _page(
    repository: PromotionRepository,
    *,
    cut: AuditHead | None = None,
    after: CatalogueAfter | None = None,
    limit: int = 10,
    bound: int = _READ_BOUND,
) -> CataloguePage:
    return await repository.catalogue(
        cut=cut,
        after=after,
        limit=limit,
        max_bytes=bound,
        deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
    )


def _counts(runtime: ExecutionStoreRuntime) -> tuple[object, ...]:
    return runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT (SELECT COUNT(*) FROM audit_log),(SELECT COUNT(*) FROM strategy_version),"
            "(SELECT COUNT(*) FROM promotion_record),(SELECT COUNT(*) FROM promotion_state),"
            "(SELECT COUNT(*) FROM promotion_niche),(SELECT COUNT(*) FROM trade_intent),"
            "(SELECT COUNT(*) FROM stage_history)"
        )[0],
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def _request(runtime: ExecutionStoreRuntime, identity: str) -> PromotionInput:
    original = stored._source(runtime)
    return original.model_copy(update={"version_id": identity, "candidate_ids": (identity,)})


def _rows(count: int = 2) -> tuple[CriterionRecord, ...]:
    return tuple(
        CriterionRecord(
            name=f"storage.measurement.{index}",
            required=index % 2 == 0,
            floor_applied=index % 2 == 0,
            observed=Decimal(index),
            bound=Decimal(index + 1),
            outcome=RowOutcome.FAILED if index % 2 == 0 else RowOutcome.NOT_APPLIED,
        )
        for index in range(count)
    )


async def _hold(
    repository: PromotionRepository,
    request: PromotionInput,
    *,
    operation: str,
    revision: int = 0,
    niche_revision: int = 0,
    rows: tuple[CriterionRecord, ...] = (),
) -> PromotionResult:
    def evaluate(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        decision = stored._hold(writer, snapshot, original, sources)
        return PromotionDecision(
            state=decision.state,
            niche=decision.niche,
            record=decision.record.model_copy(
                update={"rows": rows, "reason": "CATALOGUE_STORAGE_DATA"}
            ),
        )

    result = await repository.evaluate(
        request,
        operation_id=operation,
        expected_revision=revision,
        expected_niche_revision=niche_revision,
        evaluator=evaluate,
        deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
    )
    assert isinstance(result, PromotionResult)
    return result


async def _case_test_registry_roster_cold_none_fixed_cut_and_unrelated_append(
    runtime: ExecutionStoreRuntime,
) -> None:
    parent, child = registrar._publish_parent_and_child(runtime)
    first = await registrar._register(runtime, registrar._definition(parent))
    repository = _repository(runtime)
    baseline = _counts(runtime)
    page = await _page(repository)
    assert _counts(runtime) == baseline
    assert len(page.items) == 1
    item = page.items[0]
    assert item.registration == first.registration
    assert item.registration.origin_stage == "LAB"
    assert item.snapshot.state is None
    assert item.snapshot.niche is None
    assert item.snapshot.revision == item.snapshot.niche_revision == 0
    assert item.snapshot.participants == ()
    assert item.latest_primary_assessment is item.state_origin is None
    assert item.origins == ()
    assert not page.has_more

    runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).append(
            "UNRELATED_CATALOGUE_DATA", {}, AuditContext("SYSTEM", "catalogue.fixture")
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    second = await registrar._register(
        runtime, registrar._definition(child), parent=first.registration.strategy_version_id
    )
    assert second.registration.audit_sequence > page.cut.sequence
    assert await _page(repository, cut=page.cut) == page
    current = await _page(repository)
    assert tuple(item.registration for item in current.items) == (
        first.registration,
        second.registration,
    )


def test_registry_roster_cold_none_fixed_cut_and_unrelated_append(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_registry_roster_cold_none_fixed_cut_and_unrelated_append(runtime))


async def _case_test_native_state_criteria_and_niche_remain_asof_after_relevant_updates(
    runtime: ExecutionStoreRuntime,
) -> None:
    first, _ = await _registered(runtime)
    repository = _repository(runtime)
    request = _request(runtime, first.registration.strategy_version_id)
    original = await _hold(repository, request, operation="historical:first", rows=_rows())
    before = await _page(repository)
    item = before.items[0]
    assert item.snapshot.state == original.decision.state
    assert item.latest_primary_assessment is not None
    assert item.latest_primary_assessment.result == original
    assert item.latest_primary_assessment.result.decision.record.rows == _rows()
    assert item.state_origin == item.latest_primary_assessment

    later = await _hold(
        repository,
        request,
        operation="historical:later",
        revision=1,
        niche_revision=1,
        rows=_rows(9),
    )
    assert later.audit_sequence > before.cut.sequence
    unchanged = _counts(runtime)
    assert await _page(repository, cut=before.cut) == before
    assert _counts(runtime) == unchanged
    current = await _page(repository)
    assert current.items[0].snapshot.revision == 2
    assert current.items[0].latest_primary_assessment is not None
    assert current.items[0].latest_primary_assessment.result == later


def test_native_state_criteria_and_niche_remain_asof_after_relevant_updates(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_native_state_criteria_and_niche_remain_asof_after_relevant_updates(runtime))


async def _case_actual_uninitialized_record_retains_no_state_and_unregistered_rows_are_excluded(
    runtime: ExecutionStoreRuntime,
) -> None:
    first, _ = await _registered(runtime)
    repository = _repository(runtime)
    request = stored._observe_request(runtime, complete=False).model_copy(
        update={
            "version_id": first.registration.strategy_version_id,
            "candidate_ids": (first.registration.strategy_version_id,),
        }
    )

    def unavailable(
        _writer: WriterConnection,
        _snapshot: PromotionSnapshot,
        _request: ObserveStartInput,
        _sources: tuple[SourceDocument, ...],
    ) -> PromotionUnavailable:
        return PromotionUnavailable(reason="MISSING_ORIGINAL_OWNER", missing_owners=("REGISTRY",))

    result = await repository.start_observe(
        request,
        operation_id="catalogue:cold",
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=unavailable,
        deadline_ns=_WAIT_NS,
    )
    assert isinstance(result, UninitializedPromotionResult)
    # The old mechanism fixture deliberately writes an unregistered version.
    await stored._evaluate(PromotionRepository(runtime.core_writer), stored._source(runtime))
    before = _counts(runtime)
    page = await _page(repository)
    assert _counts(runtime) == before
    assert len(page.items) == 2
    item = page.items[0]
    assert item.latest_primary_assessment is not None
    assert item.latest_primary_assessment.result == result
    assert item.snapshot.state is None
    assert item.snapshot.revision == 0
    assert item.state_origin is None
    assert {item.registration.strategy_version_id for item in page.items} == {
        first.registration.strategy_version_id,
        page.items[1].registration.strategy_version_id,
    }
    assert all(
        item.registration.strategy_version_id != "strategy@v1.0#01234567" for item in page.items
    )


def test_actual_uninitialized_record_retains_no_state_and_unregistered_rows_are_excluded(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_actual_uninitialized_record_retains_no_state_and_unregistered_rows_are_excluded(
            runtime
        )
    )


async def _bundle(
    runtime: ExecutionStoreRuntime,
) -> tuple[PromotionRepository, PromotionResult, PromotionBundleResult]:
    first, second = await _registered(runtime)
    champion, candidate = (
        first.registration.strategy_version_id,
        second.registration.strategy_version_id,
    )
    repository = _repository(runtime)
    family = tuple(sorted((champion, candidate)))
    request = _request(runtime, champion).model_copy(update={"candidate_ids": family})

    def seed(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        decision = stored._hold(writer, snapshot, original, sources)
        return PromotionDecision(
            state=decision.state.model_copy(
                update={
                    "stage": Stage.CONTROLLED_LIVE,
                    "sub_state": LiveSubState.ACTIVE,
                    "allocation_applied": Decimal("0.1"),
                }
            ),
            niche=PromotionNiche(niche_id=request.niche_id, champion_id=champion),
            record=decision.record.model_copy(
                update={
                    "from_stage": Stage.SHADOW,
                    "requested_stage": Stage.CONTROLLED_LIVE,
                    "stage_after": Stage.CONTROLLED_LIVE,
                    "verdict": DeskVerdict.PROMOTE,
                    "reason": "STORAGE_ONLY_SEED",
                }
            ),
        )

    seeded = await repository.evaluate(
        request,
        operation_id="catalogue:seed",
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=seed,
        deadline_ns=_WAIT_NS,
    )
    assert isinstance(seeded, PromotionResult)
    candidate_request = request.model_copy(update={"version_id": candidate})
    await _hold(repository, candidate_request, operation="catalogue:candidate", niche_revision=1)

    def handover(
        _writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        _sources: tuple[SourceDocument, ...],
    ) -> PromotionBundleDecision:
        assert snapshot.state is not None
        assert snapshot.niche is not None
        participant = next(item for item in snapshot.participants if item.version_id == champion)
        assert participant.state is not None
        pin = PolicyPin.of(
            demotion_pin(
                original.policy_ref,
                {
                    "promo.cooldown_s.after_demotion": Decimal(2),
                    "promo.min_dwell_s.SHADOW": Decimal(4),
                    "promo.gate.paper_to_shadow.min_trades": Decimal(30),
                },
                original.recorded_ns,
                "SHADOW",
            )
        )
        decision = stored._hold(_writer, snapshot, original, _sources)
        return PromotionBundleDecision(
            state=decision.state.model_copy(
                update={
                    "stage": Stage.CONTROLLED_LIVE,
                    "sub_state": LiveSubState.ACTIVE,
                    "allocation_applied": Decimal("0.1"),
                }
            ),
            niche=PromotionNiche(niche_id=original.niche_id, champion_id=candidate),
            record=decision.record.model_copy(
                update={
                    "from_stage": Stage.PAPER,
                    "requested_stage": Stage.CONTROLLED_LIVE,
                    "stage_after": Stage.CONTROLLED_LIVE,
                    "verdict": DeskVerdict.PROMOTE,
                    "rows": _rows(),
                    "reason": "STORAGE_ONLY_BUNDLE",
                }
            ),
            participants=(
                PromotionParticipantChange(
                    expected_revision=participant.revision,
                    state=participant.state.model_copy(
                        update={
                            "stage": Stage.SHADOW,
                            "sub_state": None,
                            "allocation_applied": Decimal(1),
                            "last_demotion_ns": original.recorded_ns,
                            "stage_entered_ns": original.recorded_ns,
                            "pins": (*participant.state.pins, pin),
                        }
                    ),
                    verdict=DeskVerdict.DEMOTE,
                    reason="STORAGE_ONLY_REPLACEMENT",
                ),
            ),
        )

    result = await repository.evaluate(
        candidate_request,
        operation_id="catalogue:bundle",
        expected_revision=1,
        expected_niche_revision=2,
        evaluator=handover,
        deadline_ns=_WAIT_NS,
    )
    assert isinstance(result, PromotionBundleResult)
    return repository, seeded, result


async def _case_test_bundle_state_origin_keeps_other_primary_identity_pins_and_full_participants(
    runtime: ExecutionStoreRuntime,
) -> None:
    repository, seeded, bundle = await _bundle(runtime)
    before = _counts(runtime)
    page = await _page(repository)
    assert _counts(runtime) == before
    champion, candidate = page.items
    assert champion.snapshot.revision == candidate.snapshot.revision == 2
    assert champion.snapshot.state == bundle.decision.participants[0].state
    assert champion.snapshot.state is not None
    assert champion.snapshot.state.pins == bundle.decision.participants[0].state.pins
    assert champion.latest_primary_assessment is not None
    assert champion.state_origin is not None
    assert champion.latest_primary_assessment.result == seeded
    assert champion.state_origin.result == bundle
    assert champion.state_origin.request.version_id == candidate.registration.strategy_version_id
    assert champion.state_origin.request.version_id != champion.registration.strategy_version_id
    assert champion.state_origin.result.decision.record.rows == _rows()
    assert champion.snapshot.participants[0].state == bundle.decision.state
    assert candidate.snapshot.participants[0].state == bundle.decision.participants[0].state
    assert candidate.latest_primary_assessment == candidate.state_origin
    assert champion.snapshot.niche == candidate.snapshot.niche == bundle.decision.niche

    ((original_hash,),) = runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT row_hash FROM audit_log WHERE seq=?", (seeded.audit_sequence,)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(original_hash) is str
    historical = await _page(
        repository, cut=AuditHead("core.db", seeded.audit_sequence, original_hash)
    )
    old_champion, uninitialized_candidate = historical.items
    assert old_champion.snapshot.state == seeded.decision.state
    assert old_champion.snapshot.niche == seeded.decision.niche
    assert old_champion.snapshot.participants[0].state is None
    assert old_champion.snapshot.participants[0].revision == 0
    assert uninitialized_candidate.snapshot.state is None
    assert uninitialized_candidate.latest_primary_assessment is None


def test_bundle_state_origin_keeps_other_primary_identity_pins_and_full_participants(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_bundle_state_origin_keeps_other_primary_identity_pins_and_full_participants(
            runtime
        )
    )


async def _case_test_page_shortening_never_clips_next_criteria_or_advances_unemitted_cursor(
    runtime: ExecutionStoreRuntime,
) -> None:
    first, second = await _registered(runtime)
    repository = _repository(runtime)
    await _hold(
        repository,
        _request(runtime, second.registration.strategy_version_id),
        operation="catalogue:large",
        rows=_rows(128),
    )
    one = await _page(repository, limit=1)
    metadata_budget = runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT length(CAST(s.registration_json AS BLOB))+"
            "length(CAST(a.payload_json AS BLOB)) FROM strategy_version s "
            "JOIN audit_log a ON a.seq=s.audit_seq WHERE s.strategy_version_id=?",
            (first.registration.strategy_version_id,),
        )[0][0],
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(metadata_budget) is int
    bound = len(one.canonical_bytes()) + metadata_budget
    short = await _page(repository, cut=one.cut, bound=bound)
    assert short.items == one.items
    assert short.has_more
    assert short.next_after == CatalogueAfter(
        first.registration.audit_sequence, first.registration.strategy_version_id
    )
    resumed = await _page(repository, cut=short.cut, after=short.next_after)
    assert len(resumed.items) == 1
    assert not resumed.has_more
    assessment = resumed.items[0].latest_primary_assessment
    assert assessment is not None
    assert isinstance(assessment.result, PromotionResult)
    assert assessment.result.decision.record.rows == _rows(128)
    with pytest.raises(CatalogueBudgetError):
        await _page(repository, cut=short.cut, after=short.next_after, bound=bound)


def test_page_shortening_never_clips_next_criteria_or_advances_unemitted_cursor(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_page_shortening_never_clips_next_criteria_or_advances_unemitted_cursor(runtime)
    )


async def _case_test_cursor_cut_and_missing_registrar_are_explicit_without_defaulting(
    runtime: ExecutionStoreRuntime,
) -> None:
    first, _ = await _registered(runtime)
    repository = _repository(runtime)
    page = await _page(repository, limit=1)
    before = _counts(runtime)
    with pytest.raises(CatalogueCursorError, match="AUDIT_CUT_MISMATCH"):
        await _page(repository, cut=replace(page.cut, row_hash="0" * 64))
    with pytest.raises(CatalogueCursorError, match="CURSOR_MISMATCH"):
        await _page(
            repository,
            cut=page.cut,
            after=CatalogueAfter(first.registration.audit_sequence, "wrong@v1.0#01234567"),
        )
    with pytest.raises(CatalogueCursorError, match="CUT_CURSOR_REQUIRED"):
        await _page(repository, after=page.next_after)
    with pytest.raises(PromotionCatalogueUnavailableError, match="REGISTRAR_MISSING"):
        await _page(PromotionRepository(runtime.core_writer))
    with pytest.raises(CatalogueBudgetError):
        await _page(repository, bound=1)
    assert _counts(runtime) == before
    assert await _page(repository, cut=page.cut, limit=1) == page


def test_cursor_cut_and_missing_registrar_are_explicit_without_defaulting(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_cursor_cut_and_missing_registrar_are_explicit_without_defaulting(runtime))


async def _case_test_final_boolean_byte_boundary_returns_complete_shorter_page(
    runtime: ExecutionStoreRuntime,
) -> None:
    first, second = await _registered(runtime)
    repository = _repository(runtime)
    stored_rows = _rows(20)
    result = await _hold(
        repository,
        _request(runtime, second.registration.strategy_version_id),
        operation="catalogue:final-byte",
        rows=stored_rows,
    )
    complete = await _page(repository)
    assert len(complete.items) == 2
    assert not complete.has_more
    boundary = len(complete.canonical_bytes()) - 1
    # This is the actual native two-item page at the true/false wire boundary;
    # no item or criterion length is guessed to arrange the boundary.
    hypothetical_more = replace(complete, has_more=True)
    assert len(hypothetical_more.canonical_bytes()) == boundary
    baseline = _counts(runtime)
    short = await _page(repository, cut=complete.cut, bound=boundary)
    assert short.items == (complete.items[0],)
    assert short.has_more
    assert short.next_after == CatalogueAfter(
        first.registration.audit_sequence, first.registration.strategy_version_id
    )
    assert len(short.canonical_bytes()) <= boundary
    resumed = await _page(repository, cut=short.cut, after=short.next_after)
    assert resumed.items == (complete.items[1],)
    assert not resumed.has_more
    assessment = resumed.items[0].latest_primary_assessment
    assert assessment is not None
    assert assessment.result == result
    assert isinstance(assessment.result, PromotionResult)
    assert assessment.result.decision.record.rows == stored_rows
    assert await _page(repository, cut=complete.cut, bound=boundary + 1) == complete
    assert _counts(runtime) == baseline


def test_final_boolean_byte_boundary_returns_complete_shorter_page(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_final_boolean_byte_boundary_returns_complete_shorter_page(runtime))


async def _case_test_file_reopen_preserves_exact_cut_and_native_registration_state(
    runtime: ExecutionStoreRuntime,
) -> None:
    repository, _, _ = await _bundle(runtime)
    page = await _page(repository)
    settings = runtime.core_writer.settings
    runtime.close()
    reopened = ExecutionStoreRuntime(runtime.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        reopened.open_writer(settings, wait_for_dead_holder=True)
        before = _counts(reopened)
        assert await _page(_repository(reopened), cut=page.cut) == page
        assert _counts(reopened) == before
    finally:
        reopened.close()


def test_file_reopen_preserves_exact_cut_and_native_registration_state(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_file_reopen_preserves_exact_cut_and_native_registration_state(runtime))
