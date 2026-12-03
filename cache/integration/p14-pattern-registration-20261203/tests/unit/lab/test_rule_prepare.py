"""Actual original RuleBook preparation for BACKTEST, including fresh adaptation/expiry."""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256

import pytest
from pydantic import ValidationError

from tests.unit.lab import make_job
from tests.unit.learn.test_adapt import changed, manifest, spec, version
from tests.unit.trigger.support.plans import spec as plan_spec
from trader.learn.lab.prepare import prepare_backtest_rule
from trader.plans.rules import RuleBook
from trader_domain.arming import CoverageMiss, NotCovered
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import PositionDirection
from trader_domain.lab_spec import JobSpec, TimeWindow
from trader_domain.learn_adapt import RuleState
from trader_domain.plan_records import (
    RuleEvidence,
    RuleReason,
    RuleRecord,
    RuleRefusal,
    RuleRequest,
    RuleStatus,
)
from trader_domain.plan_vocab import PlanOrigin
from trader_domain.replay_merge import ReplayClock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash

RULE_BYTES = b"synthetic registered rule code bytes"
UNTIL_MS = 3_600_000


class ObservedCoverage:
    """A real refusal for PAPER, and an observable port that virtual books must skip."""

    def __init__(self) -> None:
        self.calls = 0
        self.last: tuple[str, str, PositionDirection, int, str, str] | None = None

    def coverage(
        self,
        *,
        lineage_id: str,
        symbol: str,
        side: PositionDirection,
        now_exch_ms: int,
        family: str,
        cluster: str,
    ) -> NotCovered:
        self.calls += 1
        self.last = lineage_id, symbol, side, now_exch_ms, family, cluster
        return NotCovered(CoverageMiss.NOT_ARMED)


def preparation_case() -> tuple[JobSpec, RuleRequest, RuleBook, ObservedCoverage]:
    selected = version()
    request = RuleRequest(
        origin_id="synthetic-registered-origin",
        book=RiskBook.BACKTEST,
        plan=replace(
            plan_spec(origin=PlanOrigin.RULE, created=0, activated=0, until=UNTIL_MS),
            lineage_id=selected.lineage_id,
            rv=selected.rule_version_id,
        ),
        version=selected,
        registrations=(spec(),),
        cell=manifest().cells[0].cell,
        family="CRYPTO",
        cluster="L1",
    )
    base = make_job()
    job = changed(
        base,
        parameters_sha256=content_hash(selected.params),
        experiment=changed(
            base.experiment,
            rule_spec_sha256=sha256(RULE_BYTES).hexdigest(),
            param_spec_sha256=content_hash(request.registrations),
            window=TimeWindow(start_ns=0, end_ns=2 * UNTIL_MS * NS_PER_MS),
        ),
    )
    coverage = ObservedCoverage()
    book = RuleBook(
        coverage=coverage,
        max_records=4,
        registrations={selected.lineage_id: request.registrations},
    )
    return job, request, book, coverage


def test_backtest_uses_original_rulebook_and_retains_hypothetical_without_live_coverage() -> None:
    job, request, book, coverage = preparation_case()
    result = prepare_backtest_rule(
        job,
        request,
        rule_spec=RULE_BYTES,
        manifest=manifest(),
        clock=ReplayClock(0),
        prepare_rule=book.prepare,
        checkpoint=lambda: None,
    )
    assert isinstance(result, RuleRecord)
    assert result == book.records()[0]
    assert result.request == request
    assert result.status is RuleStatus.CANDIDATE
    assert result.authority is None
    assert result.evidence is RuleEvidence.HYPOTHETICAL
    assert result.admitted.spec == request.plan
    assert coverage.calls == 0
    paper = changed(request, book=RiskBook.PAPER, origin_id="synthetic-paper-origin")
    refused = book.prepare(paper, manifest=manifest(), now_exch_ms=0)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.NO_AUTHORITY
    assert coverage.calls == 1


def test_backtest_expiry_still_uses_original_kernel() -> None:
    job, request, book, coverage = preparation_case()
    clock = ReplayClock(0)
    result = prepare_backtest_rule(
        job,
        request,
        rule_spec=RULE_BYTES,
        manifest=manifest(),
        clock=clock,
        prepare_rule=book.prepare,
        checkpoint=lambda: None,
    )
    assert isinstance(result, RuleRecord)
    clock.advance_to(UNTIL_MS * NS_PER_MS)
    expired = prepare_backtest_rule(
        job,
        request,
        rule_spec=RULE_BYTES,
        manifest=manifest(),
        clock=clock,
        prepare_rule=book.prepare,
        checkpoint=lambda: None,
    )
    assert isinstance(expired, RuleRefusal)
    assert expired.reason is RuleReason.EXPIRED
    assert book.records()[0].status is RuleStatus.EXPIRED
    assert coverage.calls == 0


def test_fresh_inactive_adaptation_invalidates_original_candidate() -> None:
    _, request, book, coverage = preparation_case()
    original = manifest()
    result = book.prepare(request, manifest=original, now_exch_ms=0)
    assert isinstance(result, RuleRecord)
    inactive = changed(
        original,
        cells=(changed(original.cells[0], state=RuleState.OFF, m_state=Decimal(0)),),
    )
    refused = book.prepare(request, manifest=inactive, now_exch_ms=1)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.CELL_INACTIVE
    assert book.records()[0].status is RuleStatus.INVALIDATED
    assert coverage.calls == 0


def test_rule_candidate_book_does_not_admit_live() -> None:
    _, request, _, _ = preparation_case()
    with pytest.raises(ValidationError, match="RuleBook creates only"):
        changed(request, book=RiskBook.LIVE)


def test_different_registered_parameters_never_reach_rulebook() -> None:
    job, request, book, coverage = preparation_case()
    with pytest.raises(ValueError, match="original registered"):
        prepare_backtest_rule(
            changed(job, parameters_sha256="c" * 64),
            request,
            rule_spec=RULE_BYTES,
            manifest=manifest(),
            clock=ReplayClock(0),
            prepare_rule=book.prepare,
            checkpoint=lambda: None,
        )
    assert not book.records()
    assert coverage.calls == 0
