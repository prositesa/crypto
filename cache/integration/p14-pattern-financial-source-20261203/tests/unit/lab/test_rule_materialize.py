"""Original RuleBook delegates the same pure preparation with real lifecycle/authority ports."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.lab.test_rule_prepare import UNTIL_MS, preparation_case
from tests.unit.learn.test_adapt import changed, manifest
from trader.plans.rules import RESTART_GAP_MS, RuleBook
from trader_domain.arming import Authority, CoverageMiss, NotCovered, ScopeKind
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import AdaptationSet, ParamValue, RuleState
from trader_domain.plan_records import (
    RuleEvidence,
    RuleReason,
    RuleRecord,
    RuleRefusal,
    RuleRequest,
    RuleStatus,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.rule_materialize import (
    RuleAuthorityReader,
    RulePreparation,
    prepare_rule,
    terminal_rule,
)


def pure(
    request: RuleRequest,
    *,
    existing: RuleRecord | None = None,
    records: tuple[RuleRecord, ...] = (),
    now: int = 0,
    adaptation: AdaptationSet | None = None,
    max_records: int = 4,
    authority: RuleAuthorityReader | None = None,
) -> RulePreparation:
    return prepare_rule(
        request,
        manifest=manifest() if adaptation is None else adaptation,
        now_exch_ms=now,
        registrations=request.registrations,
        existing=existing,
        records=records,
        max_records=max_records,
        authority=authority,
    )


class CurrentAuthority:
    def __init__(self, current: Authority | RuleRefusal) -> None:
        self.current = current
        self.calls: list[tuple[RuleRequest, RuleRecord | None, int]] = []

    def __call__(
        self, request: RuleRequest, existing: RuleRecord | None, now: int
    ) -> Authority | RuleRefusal:
        self.calls.append((request, existing, now))
        return self.current


class CurrentCoverage:
    def __init__(self, current: Authority | NotCovered) -> None:
        self.current = current
        self.calls: list[tuple[str, str, PositionDirection, int, str, str]] = []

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
        self.calls.append((lineage_id, symbol, side, now_exch_ms, family, cluster))
        return self.current


def test_original_core_and_pure_materialization_return_identical_backtest_record() -> None:
    _, request, book, coverage = preparation_case()
    result = pure(request)
    actual = book.prepare(request, manifest=manifest(), now_exch_ms=0)
    assert isinstance(actual, RuleRecord)
    assert result.result == actual
    assert result.stored == actual
    assert book.records() == (actual,)
    assert actual.authority is None
    assert actual.evidence is RuleEvidence.HYPOTHETICAL
    assert coverage.calls == 0
    # Rechecking the SAME immutable origin returns the retained record without another write.
    repeated = pure(request, existing=actual, records=(actual,), now=1)
    assert repeated.result is actual
    assert repeated.stored is None
    assert book.prepare(request, manifest=manifest(), now_exch_ms=1) == actual


@pytest.mark.parametrize("book", [RiskBook.BACKTEST, RiskBook.SIMULATION])
def test_virtual_preparation_does_not_invoke_the_supplied_authority_port(book: RiskBook) -> None:
    _, original, _, _ = preparation_case()
    request = changed(original, book=book)
    reader = CurrentAuthority(RuleRefusal(reason=RuleReason.NO_AUTHORITY))
    result = pure(request, authority=reader)
    assert isinstance(result.result, RuleRecord)
    assert result.result.authority is None
    assert result.result.evidence is RuleEvidence.HYPOTHETICAL
    assert not reader.calls


def test_first_expiry_is_a_sticky_original_tombstone_without_invented_binding() -> None:
    _, request, book, _ = preparation_case()
    result = pure(request, now=UNTIL_MS)
    core = book.prepare(request, manifest=manifest(), now_exch_ms=UNTIL_MS)
    assert isinstance(result.result, RuleRefusal)
    assert result.result.reason is RuleReason.EXPIRED
    assert result.result == core
    assert result.stored == book.records()[0]
    assert result.stored is not None
    assert result.stored.status is RuleStatus.EXPIRED
    assert result.stored.cell is None
    assert result.stored.adapt_set_id is None
    assert result.stored.authority is None
    repeated = pure(request, existing=result.stored, records=(result.stored,), now=0)
    assert repeated.result == result.result
    assert repeated.stored is None


def test_conflicting_origin_and_capacity_keep_the_original_refusal_order() -> None:
    _, request, _, _ = preparation_case()
    initial = pure(request)
    assert isinstance(initial.result, RuleRecord)
    record = initial.result
    conflicting = changed(
        request,
        version=changed(
            request.version,
            params=(ParamValue(name="threshold", value=Decimal(11)),),
        ),
    )
    reader = CurrentAuthority(RuleRefusal(reason=RuleReason.NO_AUTHORITY))
    result = pure(
        conflicting,
        existing=record,
        records=(record,),
        now=UNTIL_MS,
        authority=reader,
    )
    assert isinstance(result.result, RuleRefusal)
    assert result.result.reason is RuleReason.ORIGIN_CONFLICT
    assert result.stored is None
    assert not reader.calls
    another = changed(request, origin_id="synthetic-other-original-origin")
    full = pure(another, records=(record,), max_records=1, now=UNTIL_MS)
    assert isinstance(full.result, RuleRefusal)
    assert full.result.reason is RuleReason.CAPACITY
    assert full.stored is None
    collision = pure(another, records=(record,), max_records=2)
    assert isinstance(collision.result, RuleRefusal)
    assert collision.result.reason is RuleReason.ORIGIN_CONFLICT
    assert collision.stored is None


@pytest.mark.parametrize(
    ("state", "factor", "reason"),
    [
        (RuleState.THROTTLED, Decimal("0.5"), RuleReason.ADAPTATION_CHANGED),
        (RuleState.OFF, Decimal(0), RuleReason.CELL_INACTIVE),
    ],
)
def test_fresh_adaptation_rejection_returns_the_same_core_terminal_update(
    state: RuleState, factor: Decimal, reason: RuleReason
) -> None:
    _, request, book, _ = preparation_case()
    initial = book.prepare(request, manifest=manifest(), now_exch_ms=0)
    assert isinstance(initial, RuleRecord)
    original = manifest()
    adaptation = changed(
        original,
        cells=(changed(original.cells[0], state=state, m_state=factor),),
    )
    result = pure(request, existing=initial, records=(initial,), now=1, adaptation=adaptation)
    core = book.prepare(request, manifest=adaptation, now_exch_ms=1)
    assert result.result == core
    assert isinstance(result.result, RuleRefusal)
    assert result.result.reason is reason
    assert result.stored == book.records()[0]
    assert result.stored is not None
    assert result.stored.status is RuleStatus.INVALIDATED
    assert result.stored.reason is reason
    assert result.stored.request == initial.request
    assert initial.status is RuleStatus.CANDIDATE


def test_paper_requires_actual_port_and_rechecks_before_returning_existing_candidate() -> None:
    _, original, _, _ = preparation_case()
    request = changed(original, book=RiskBook.PAPER)
    authority = Authority(
        "arm_" + "0" * 26, 60_000, ScopeKind.SYMBOL, request.plan.symbol, Decimal("0.5")
    )
    reader = CurrentAuthority(authority)
    coverage = CurrentCoverage(authority)
    book = RuleBook(
        coverage=coverage,
        max_records=4,
        registrations={request.plan.lineage_id: request.registrations},
    )
    with pytest.raises(TypeError, match="requires its original authority port"):
        pure(request)
    result = pure(request, authority=reader)
    core = book.prepare(request, manifest=manifest(), now_exch_ms=0)
    assert result.result == core
    assert isinstance(result.result, RuleRecord)
    record = result.result
    assert record.effective_until_ms == authority.valid_until_ms
    assert record.authority == authority
    assert record.evidence is RuleEvidence.UNVALIDATED
    assert reader.calls == [(request, None, 0)]
    reader.current = RuleRefusal(
        reason=RuleReason.NO_AUTHORITY, coverage_miss=CoverageMiss.NOT_ARMED
    )
    coverage.current = NotCovered(CoverageMiss.NOT_ARMED)
    refused = pure(request, existing=record, records=(record,), now=1, authority=reader)
    assert refused.result == book.prepare(request, manifest=manifest(), now_exch_ms=1)
    assert isinstance(refused.result, RuleRefusal)
    assert refused.result.reason is RuleReason.NO_AUTHORITY
    assert refused.stored == book.records()[0]
    assert refused.stored is not None
    assert refused.stored.reason is RuleReason.AUTHORITY_CHANGED
    assert reader.calls[-1] == (request, record, 1)
    assert len(coverage.calls) == 2


def test_terminal_record_and_core_restart_restore_preserve_original_lifetime() -> None:
    _, request, book, _ = preparation_case()
    initial = pure(request)
    assert isinstance(initial.result, RuleRecord)
    record = initial.result
    dead = terminal_rule(record, RuleStatus.INVALIDATED, RuleReason.RESTART_GAP)
    assert dead.request == request
    assert dead.prepared_at_ms == record.prepared_at_ms
    assert dead.effective_until_ms == record.effective_until_ms
    assert record.status is RuleStatus.CANDIDATE
    book.restore((record,), now_exch_ms=1, restart_gap_ms=RESTART_GAP_MS + 1)
    assert book.records() == (dead,)
    assert not book.candidates(manifest=manifest(), now_exch_ms=1)


def test_unregistered_original_request_is_refused_before_syntax_expiry_or_authority() -> None:
    _, request, _, _ = preparation_case()
    reader = CurrentAuthority(RuleRefusal(reason=RuleReason.NO_AUTHORITY))
    result = prepare_rule(
        changed(request, book=RiskBook.PAPER, plan=replace(request.plan, max_entries=0)),
        manifest=manifest(),
        now_exch_ms=UNTIL_MS,
        registrations=None,
        existing=None,
        records=(),
        max_records=1,
        authority=reader,
    )
    assert isinstance(result.result, RuleRefusal)
    assert result.result.reason is RuleReason.UNREGISTERED_LINEAGE
    assert result.stored is None
    assert not reader.calls


def test_paper_missing_current_authority_cannot_reuse_a_previous_candidate() -> None:
    _, original, _, _ = preparation_case()
    request = changed(original, book=RiskBook.PAPER)
    authority = Authority(
        "arm_" + "0" * 26, 60_000, ScopeKind.SYMBOL, request.plan.symbol, Decimal("0.5")
    )
    initial = pure(request, authority=CurrentAuthority(authority))
    assert isinstance(initial.result, RuleRecord)
    record = initial.result

    seen: list[tuple[RuleRequest, RuleRecord | None, int]] = []

    def absent_current(request: RuleRequest, existing: RuleRecord | None, now: int) -> None:
        seen.append((request, existing, now))

    with pytest.raises(TypeError, match="current Authority or RuleRefusal"):
        pure(request, existing=record, records=(record,), now=1, authority=absent_current)
    assert seen == [(request, record, 1)]
    assert record.status is RuleStatus.CANDIDATE
