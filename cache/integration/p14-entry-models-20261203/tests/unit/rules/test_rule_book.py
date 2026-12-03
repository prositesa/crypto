"""RuleBook behavior using real L0 coverage and ManifestView inputs, never a financial mock."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.learn.test_adapt import changed
from tests.unit.rules.test_plan_records import manifest, record, request, sheet
from trader.plans.rules import RuleBook
from trader_domain.arming import (
    ArmingParams,
    ArmingSheet,
    Authority,
    CoverageMiss,
    NotCovered,
    ScopeKind,
    coverage,
)
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import AdaptationSet, CellBinding, RuleState
from trader_domain.plan_records import (
    RuleEvidence,
    RuleReason,
    RuleRecord,
    RuleRefusal,
    RuleStatus,
)
from trader_domain.plan_vocab import PlanAction
from trader_domain.risk_intent import RiskBook

D = Decimal


class OriginalCoverage:
    """Test adapter to the production L0 function; Root's ArmingBook adds health/day rules."""

    def __init__(self, sheets: tuple[ArmingSheet, ...] | None = None) -> None:
        self.sheets = (sheet(),) if sheets is None else sheets
        self.params = ArmingParams(max_valid_s=3600)
        self.calls = 0
        self.error: RuntimeError | None = None

    def coverage(
        self,
        *,
        lineage_id: str,
        symbol: str,
        side: PositionDirection,
        now_exch_ms: int,
        family: str,
        cluster: str,
    ) -> Authority | NotCovered:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return coverage(
            self.sheets,
            catalogue=("lineage",),
            lineage_id=lineage_id,
            symbol=symbol,
            side=side,
            now_exch_ms=now_exch_ms,
            family=family,
            cluster=cluster,
            params=self.params,
        )


def new_book(*, coverage: OriginalCoverage, max_records: int) -> RuleBook:
    return RuleBook(
        coverage=coverage,
        max_records=max_records,
        registrations={"lineage": request().registrations},
    )


def off(current: AdaptationSet, state: RuleState) -> AdaptationSet:
    factor = D(0) if state in (RuleState.OFF, RuleState.RETIRED) else D("0.5")
    original = current.cells[0]
    bound = CellBinding(
        cell=original.cell,
        state=state,
        m_state=factor,
        m_regime=original.m_regime,
    )
    return changed(current, cells=(bound,))


def test_paper_materialization_uses_actual_coverage_and_clips_only_the_deadline() -> None:
    reader = OriginalCoverage()
    book = new_book(coverage=reader, max_records=4)
    original = request()
    found = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(found, RuleRecord)
    assert reader.calls == 1
    assert found.request is original
    assert found.request.plan.valid_until_ms == 3_600_000
    assert found.effective_until_ms == 300_000
    assert found.admitted.spec.activated_at_ms == 0
    assert found.authority is not None
    assert (found.authority.arm_id, found.authority.size_factor) == (
        "arm_" + "0" * 25 + "1",
        D("0.5"),
    )
    assert found.evidence is RuleEvidence.UNVALIDATED


def test_retry_rechecks_without_restamping_identity_factors_or_deadline() -> None:
    reader = OriginalCoverage()
    book = new_book(coverage=reader, max_records=1)
    original = request()
    first = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(first, RuleRecord)
    later = book.prepare(original, manifest=manifest(), now_exch_ms=200_000)
    assert later is first
    assert reader.calls == 2
    assert len(book.records()) == 1
    assert (first.prepared_at_ms, first.effective_until_ms) == (1, 300_000)
    assert book.prepare(original, manifest=manifest(), now_exch_ms=0) is first
    assert reader.calls == 3


def test_same_origin_with_different_plan_content_conflicts_without_replacing_the_record() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    original = request()
    first = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    conflicting = changed(original, plan=replace(original.plan, valid_until_ms=600_000))
    refused = book.prepare(conflicting, manifest=manifest(), now_exch_ms=2)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.ORIGIN_CONFLICT
    assert book.records() == (first,)


def test_different_origin_cannot_duplicate_the_same_canonical_plan_in_one_book() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    first = book.prepare(request(), manifest=manifest(), now_exch_ms=1)
    refused = book.prepare(request(origin="another-origin"), manifest=manifest(), now_exch_ms=2)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.ORIGIN_CONFLICT
    assert book.records() == (first,)


def test_later_version_result_annotations_do_not_create_an_origin_conflict() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    original = request()
    first = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    annotated = changed(
        original.version,
        results=changed(original.version.results, paper_result_ref="later-result"),
    )
    assert (
        book.prepare(changed(original, version=annotated), manifest=manifest(), now_exch_ms=2)
        is first
    )


def test_expiry_is_exclusive_and_a_backward_clock_read_cannot_revive_it() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    original = request()
    assert isinstance(book.prepare(original, manifest=manifest(), now_exch_ms=1), RuleRecord)
    assert isinstance(book.prepare(original, manifest=manifest(), now_exch_ms=299_999), RuleRecord)
    expired = book.prepare(original, manifest=manifest(), now_exch_ms=300_000)
    assert isinstance(expired, RuleRefusal)
    assert expired.reason is RuleReason.EXPIRED
    backwards = book.prepare(original, manifest=manifest(), now_exch_ms=2)
    assert isinstance(backwards, RuleRefusal)
    assert backwards.reason is RuleReason.EXPIRED
    assert book.records()[0].status is RuleStatus.EXPIRED
    assert book.candidates(manifest=manifest(), now_exch_ms=2) == ()


def test_first_observed_expiry_is_latched_without_manufactured_authority_or_cell() -> None:
    reader = OriginalCoverage()
    book = new_book(coverage=reader, max_records=4)
    original = request()
    expired = book.prepare(original, manifest=manifest(), now_exch_ms=3_600_000)
    assert isinstance(expired, RuleRefusal)
    assert expired.reason is RuleReason.EXPIRED
    assert reader.calls == 0
    held = book.records()[0]
    assert held.cell is None
    assert held.authority is None
    assert held.adapt_set_id is None
    assert RuleRecord.from_bytes(held.canonical_bytes()) == held
    assert isinstance(book.prepare(original, manifest=manifest(), now_exch_ms=1), RuleRefusal)


def test_disarm_after_materialization_stops_retry_and_candidate_exposure() -> None:
    reader = OriginalCoverage()
    book = new_book(coverage=reader, max_records=4)
    original = request()
    first = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(first, RuleRecord)
    reader.sheets = (
        *reader.sheets,
        ArmingSheet(
            arm_id="arm_" + "2" * 26,
            decided_at_exch_ms=10,
            discussion_ref="epi_disarm",
            entries=(),
            excluded=(),
            disarm_all=True,
        ),
    )
    assert book.candidates(manifest=manifest(), now_exch_ms=20) == ()
    terminal = book.records()[0]
    assert terminal.status is RuleStatus.INVALIDATED
    assert terminal.reason is RuleReason.AUTHORITY_CHANGED
    assert terminal.authority == first.authority
    assert terminal.effective_until_ms == first.effective_until_ms


def test_renewal_requires_a_new_original_setup_instead_of_rebinding_an_old_candidate() -> None:
    reader = OriginalCoverage()
    book = new_book(coverage=reader, max_records=4)
    original = request()
    first = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(first, RuleRecord)
    assert first.authority is not None
    reader.sheets = (*reader.sheets, sheet(number=2, decided=10))
    refused = book.prepare(original, manifest=manifest(), now_exch_ms=20)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.AUTHORITY_CHANGED
    assert book.records()[0].admitted.plan_id == first.admitted.plan_id
    fresh = book.prepare(
        request(origin="new-setup", created=20), manifest=manifest(), now_exch_ms=20
    )
    assert isinstance(fresh, RuleRecord)
    assert fresh.authority is not None
    assert fresh.authority.arm_id != first.authority.arm_id
    assert fresh.admitted.plan_id != first.admitted.plan_id
    assert first.effective_until_ms == 300_000


def test_a_real_additional_global_scope_can_narrow_the_same_symbol_authority() -> None:
    reader = OriginalCoverage((sheet(minutes=60),))
    book = new_book(coverage=reader, max_records=4)
    original = request()
    first = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(first, RuleRecord)
    assert first.authority is not None
    reader.sheets = (
        *reader.sheets,
        sheet(number=2, decided=10, factor="0.25", scope=ScopeKind.GLOBAL),
    )
    refused = book.prepare(original, manifest=manifest(), now_exch_ms=20)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.AUTHORITY_CHANGED
    # The new global intersection retains the original most-specific arm_id,
    # but its smaller factor/earlier expiry cannot leave the old binding usable.
    assert book.records()[0].authority == first.authority
    assert book.records()[0].status is RuleStatus.INVALIDATED


@pytest.mark.parametrize(("before", "after", "valid"), [(3600, 300, False), (600, 3600, True)])
def test_current_max_valid_policy_may_not_shrink_or_renew_the_stored_binding(
    before: int, after: int, valid: bool
) -> None:
    reader = OriginalCoverage((sheet(minutes=60),))
    reader.params = ArmingParams(max_valid_s=before)
    book = new_book(coverage=reader, max_records=4)
    original = request()
    first = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(first, RuleRecord)
    reader.params = ArmingParams(max_valid_s=after)
    later = book.prepare(original, manifest=manifest(), now_exch_ms=20)
    if valid:
        assert later is first
        assert first.effective_until_ms == 600_000
    else:
        assert isinstance(later, RuleRefusal)
        assert later.reason is RuleReason.AUTHORITY_CHANGED


@pytest.mark.parametrize("state", [RuleState.OFF, RuleState.RETIRED])
def test_off_and_retired_cells_never_materialize(state: RuleState) -> None:
    reader = OriginalCoverage()
    book = new_book(coverage=reader, max_records=4)
    refused = book.prepare(request(), manifest=off(manifest(), state), now_exch_ms=1)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.CELL_INACTIVE
    assert reader.calls == 0
    assert book.records() == ()


@pytest.mark.parametrize("state", [RuleState.THROTTLED, RuleState.PROBATION])
def test_actual_half_size_states_are_preserved_without_inventing_genesis(state: RuleState) -> None:
    selected = off(manifest(), state)
    found = new_book(coverage=OriginalCoverage(), max_records=4).prepare(
        request(), manifest=selected, now_exch_ms=1
    )
    assert isinstance(found, RuleRecord)
    assert found.cell is not None
    assert (found.cell.state, found.cell.m_state, found.cell.m_regime) == (state, D("0.5"), D(1))


def test_missing_cell_and_selected_version_are_unknown_not_healthy_defaults() -> None:
    reader = OriginalCoverage()
    book = new_book(coverage=reader, max_records=4)
    for selected, expected in (
        (changed(manifest(), cells=()), RuleReason.CELL_UNAVAILABLE),
        (changed(manifest(), champions=()), RuleReason.VERSION_UNAVAILABLE),
    ):
        refused = book.prepare(request(), manifest=selected, now_exch_ms=1)
        assert isinstance(refused, RuleRefusal)
        assert refused.reason is expected
    assert reader.calls == 0
    assert book.records() == ()


def test_zero_regime_factor_withholds_the_entry_candidate() -> None:
    selected = manifest()
    bound = changed(selected.cells[0], m_regime=D(0))
    refused = new_book(coverage=OriginalCoverage(), max_records=4).prepare(
        request(), manifest=changed(selected, cells=(bound,)), now_exch_ms=1
    )
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.CELL_INACTIVE


def test_actual_adaptation_change_invalidates_the_old_candidate() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    original = request()
    first = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(first, RuleRecord)
    refused = book.prepare(original, manifest=off(manifest(), RuleState.THROTTLED), now_exch_ms=2)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.ADAPTATION_CHANGED
    assert book.records()[0].cell == first.cell
    assert book.records()[0].status is RuleStatus.INVALIDATED


def test_unrelated_manifest_identity_change_does_not_rebind_an_unchanged_candidate() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    original = request()
    current = manifest()
    first = book.prepare(original, manifest=current, now_exch_ms=1)
    successor = changed(
        current,
        adapt_set_id="ads_" + "2" * 26,
        parent_ads_id=current.adapt_set_id,
    )
    assert book.prepare(original, manifest=successor, now_exch_ms=2) is first


def test_selected_version_change_invalidates_existing_materialization() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    original = request()
    assert isinstance(book.prepare(original, manifest=manifest(), now_exch_ms=1), RuleRecord)
    current = manifest()
    successor = changed(
        current,
        champions=(changed(current.champions[0], rule_version_id="rv_" + "2" * 26),),
    )
    refused = book.prepare(original, manifest=successor, now_exch_ms=2)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.VERSION_MISMATCH
    assert book.records()[0].status is RuleStatus.INVALIDATED


def test_simulation_is_book_bound_authority_free_and_never_calls_the_live_reader() -> None:
    reader = OriginalCoverage()
    reader.error = RuntimeError("SIMULATION must not request arming")
    book = new_book(coverage=reader, max_records=4)
    found = book.prepare(request(book=RiskBook.SIMULATION), manifest=manifest(), now_exch_ms=1)
    assert isinstance(found, RuleRecord)
    assert found.authority is None
    assert found.evidence is RuleEvidence.HYPOTHETICAL
    assert found.effective_until_ms == 3_600_000
    assert reader.calls == 0
    assert book.candidates(manifest=manifest(), now_exch_ms=2) == (found,)
    assert reader.calls == 0


def test_same_origin_in_paper_and_simulation_stays_in_two_separate_books() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    paper = book.prepare(request(), manifest=manifest(), now_exch_ms=1)
    simulation = book.prepare(request(book=RiskBook.SIMULATION), manifest=manifest(), now_exch_ms=1)
    assert isinstance(paper, RuleRecord)
    assert isinstance(simulation, RuleRecord)
    assert len(book.records()) == 2
    assert paper.evidence is not simulation.evidence
    assert simulation.authority is None
    assert paper.authority is not None


@pytest.mark.parametrize("gap", [0, 120_000])
def test_restore_returns_no_ready_candidate_until_fresh_coverage_is_read(gap: int) -> None:
    saved = RuleRecord.from_bytes(record().canonical_bytes())
    reader = OriginalCoverage(())
    book = new_book(coverage=reader, max_records=4)
    book.restore((saved,), now_exch_ms=2, restart_gap_ms=gap)
    assert reader.calls == 0
    assert book.candidates(manifest=manifest(), now_exch_ms=2) == ()
    assert reader.calls == 1
    assert book.records()[0].status is RuleStatus.INVALIDATED


def test_restore_with_a_fresh_actual_cover_keeps_original_identity_and_expiry() -> None:
    saved = RuleRecord.from_bytes(record().canonical_bytes())
    reader = OriginalCoverage()
    book = new_book(coverage=reader, max_records=4)
    book.restore((saved,), now_exch_ms=2, restart_gap_ms=120_000)
    assert reader.calls == 0
    assert book.candidates(manifest=manifest(), now_exch_ms=2) == (saved,)
    assert reader.calls == 1
    assert book.records()[0].prepared_at_ms == 1


@pytest.mark.parametrize("now", [2, 300_000])
def test_restart_gap_over_the_approved_boundary_cannot_reload_a_pre_gap_candidate(now: int) -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    book.restore((record(),), now_exch_ms=now, restart_gap_ms=120_001)
    assert book.records()[0].reason is RuleReason.RESTART_GAP
    assert book.candidates(manifest=manifest(), now_exch_ms=2) == ()


def test_restore_expiry_is_sticky_even_if_the_next_clock_read_moves_backwards() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    book.restore((record(),), now_exch_ms=300_000, restart_gap_ms=0)
    assert book.records()[0].status is RuleStatus.EXPIRED
    assert book.candidates(manifest=manifest(), now_exch_ms=1) == ()


def test_restore_conflict_and_capacity_fail_atomically_and_identical_replay_is_idempotent() -> None:
    saved = record()
    book = new_book(coverage=OriginalCoverage(), max_records=1)
    other = record(origin="other")
    with pytest.raises(ValueError, match="allocation"):
        book.restore((saved, other), now_exch_ms=2, restart_gap_ms=0)
    assert book.records() == ()
    conflicting = changed(saved, prepared_at_ms=2)
    with pytest.raises(ValueError, match="conflicting"):
        book.restore((saved, conflicting), now_exch_ms=2, restart_gap_ms=0)
    assert book.records() == ()
    book.restore((saved, saved), now_exch_ms=2, restart_gap_ms=0)
    assert book.records() == (saved,)


def test_explicit_allocation_counts_terminal_identities_and_does_not_evict_them() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=1)
    original = request()
    first = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(first, RuleRecord)
    assert book.invalidate(book=RiskBook.PAPER, origin_id=original.origin_id)
    assert not book.invalidate(book=RiskBook.PAPER, origin_id=original.origin_id)
    refused = book.prepare(request(origin="new", created=2), manifest=manifest(), now_exch_ms=2)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.CAPACITY
    assert book.records()[0].reason is RuleReason.CALLER_INVALIDATED


@pytest.mark.parametrize("limit", [0, -1, True])
def test_allocation_requires_an_explicit_positive_integer(limit: int) -> None:
    with pytest.raises(ValueError, match="positive int"):
        new_book(coverage=OriginalCoverage(), max_records=limit)


def test_coverage_errors_remain_visible_and_cannot_return_the_cached_candidate() -> None:
    reader = OriginalCoverage()
    book = new_book(coverage=reader, max_records=4)
    first = book.prepare(request(), manifest=manifest(), now_exch_ms=1)
    assert isinstance(first, RuleRecord)
    reader.error = RuntimeError("actual coverage reader unavailable")
    with pytest.raises(RuntimeError, match="actual coverage reader"):
        book.candidates(manifest=manifest(), now_exch_ms=2)


@pytest.mark.parametrize(
    ("flaw", "expected"),
    [
        ("parameter_missing", RuleReason.PARAMETER_MISSING),
        ("parameter_value", RuleReason.PARAMETER_VALUE),
        ("version", RuleReason.VERSION_MISMATCH),
        ("cell", RuleReason.CELL_MISMATCH),
        ("grammar", RuleReason.PLAN_INVALID),
        ("not_entry", RuleReason.PLAN_KIND),
    ],
)
def test_real_input_bindings_and_original_admission_refuse_before_coverage(
    flaw: str, expected: RuleReason
) -> None:
    reader = OriginalCoverage()
    original = request()
    if flaw == "parameter_missing":
        original = changed(original, version=changed(original.version, params=()))
    elif flaw == "parameter_value":
        selected = changed(
            original.version,
            params=(changed(original.version.params[0], value=D(21)),),
        )
        original = changed(original, version=selected)
    elif flaw == "version":
        original = changed(
            original, version=changed(original.version, rule_version_id="rv_" + "2" * 26)
        )
    elif flaw == "cell":
        original = changed(original, cell=changed(original.cell, lineage_id="other"))
    elif flaw == "grammar":
        original = changed(original, plan=replace(original.plan, trigger_all=()))
    else:
        original = changed(original, plan=replace(original.plan, action=PlanAction.CLOSE))
    book = new_book(coverage=reader, max_records=4)
    refused = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is expected
    assert book.records() == ()
    assert reader.calls == 0


def test_future_activation_is_not_exposed_as_a_current_candidate() -> None:
    original = request()
    original = changed(original, plan=replace(original.plan, activated_at_ms=100))
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    found = book.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(found, RuleRecord)
    assert book.candidates(manifest=manifest(), now_exch_ms=99) == ()
    assert book.candidates(manifest=manifest(), now_exch_ms=100) == (found,)


def test_no_cover_carries_the_original_refusal_without_creating_a_record() -> None:
    reader = OriginalCoverage(())
    book = new_book(coverage=reader, max_records=4)
    refused = book.prepare(request(), manifest=manifest(), now_exch_ms=1)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.NO_AUTHORITY
    assert refused.coverage_miss is CoverageMiss.NOT_ARMED
    assert book.records() == ()


def test_identical_restore_rows_remain_idempotent_when_expiry_is_applied() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=1)
    saved = record()
    book.restore((saved, saved), now_exch_ms=300_000, restart_gap_ms=0)
    assert len(book.records()) == 1
    assert book.records()[0].status is RuleStatus.EXPIRED


def test_wire_cannot_choose_different_numeric_bounds_than_the_code_binding_table() -> None:
    original = request()
    altered = changed(
        original,
        registrations=(changed(original.registrations[0], hi=D(30)),),
    )
    restored = type(altered).from_bytes(altered.canonical_bytes())
    reader = OriginalCoverage()
    book = new_book(coverage=reader, max_records=4)
    refused = book.prepare(restored, manifest=manifest(), now_exch_ms=1)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.REGISTRATION_MISMATCH
    assert reader.calls == 0
    assert book.records() == ()


def test_simulation_cannot_register_a_lineage_through_request_or_adaptation_data() -> None:
    original = request(book=RiskBook.SIMULATION)
    version = changed(original.version, lineage_id="unregistered")
    cell = changed(original.cell, lineage_id="unregistered")
    altered = changed(
        original,
        version=version,
        cell=cell,
        plan=replace(original.plan, lineage_id="unregistered"),
    )
    selected = manifest()
    selected = changed(
        selected,
        champions=(changed(selected.champions[0], lineage_id="unregistered"),),
        cells=(changed(selected.cells[0], cell=cell),),
    )
    reader = OriginalCoverage()
    book = new_book(coverage=reader, max_records=4)
    refused = book.prepare(altered, manifest=selected, now_exch_ms=1)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.UNREGISTERED_LINEAGE
    assert reader.calls == 0
    assert book.records() == ()


def test_restore_refuses_two_origins_for_one_canonical_plan_before_any_install() -> None:
    book = new_book(coverage=OriginalCoverage(), max_records=4)
    with pytest.raises(ValueError, match="duplicate canonical plan"):
        book.restore((record(), record(origin="other")), now_exch_ms=2, restart_gap_ms=0)
    assert book.records() == ()
