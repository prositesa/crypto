"""Same original Core registry/pure preparation with real arming coverage inputs."""

import pytest

from tests.unit.learn.test_adapt import changed
from tests.unit.rules.test_plan_records import manifest, record, request
from tests.unit.rules.test_rule_book import OriginalCoverage, new_book
from trader_domain.plan_records import RuleEvidence, RuleReason, RuleRecord, RuleRefusal, RuleStatus
from trader_domain.risk_intent import RiskBook
from trader_domain.rule_materialize import prepare_rule


def test_backtest_preparation_matches_core_and_never_reads_paper_authority() -> None:
    reader = OriginalCoverage()
    reader.error = RuntimeError("BACKTEST must not consult real PAPER authority")
    core = new_book(coverage=reader, max_records=1)
    original = request(book=RiskBook.BACKTEST)
    pure = prepare_rule(
        original,
        manifest=manifest(),
        now_exch_ms=1,
        registrations=original.registrations,
        existing=None,
        records=(),
        max_records=1,
        authority=core._authority,
    )
    found = core.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(found, RuleRecord)
    assert pure.result == pure.stored == found
    assert found.authority is None
    assert found.evidence is RuleEvidence.HYPOTHETICAL
    assert reader.calls == 0
    assert core.records() == (found,)


def test_paper_reuses_real_coverage_and_invalidates_when_original_authority_is_gone() -> None:
    reader = OriginalCoverage()
    core = new_book(coverage=reader, max_records=1)
    original = request()
    pure = prepare_rule(
        original,
        manifest=manifest(),
        now_exch_ms=1,
        registrations=original.registrations,
        existing=None,
        records=(),
        max_records=1,
        authority=core._authority,
    )
    found = core.prepare(original, manifest=manifest(), now_exch_ms=1)
    assert isinstance(found, RuleRecord)
    assert pure.result == found
    assert found.authority is not None
    assert found.evidence is RuleEvidence.UNVALIDATED
    assert reader.calls == 2
    reader.sheets = ()
    refused = core.prepare(original, manifest=manifest(), now_exch_ms=2)
    assert isinstance(refused, RuleRefusal)
    assert refused.reason is RuleReason.NO_AUTHORITY
    assert reader.calls == 3
    assert core.records()[0].status is RuleStatus.INVALIDATED


def test_backtest_record_cannot_carry_a_real_paper_authority() -> None:
    original = record()
    assert original.authority is not None
    with pytest.raises(ValueError, match="carry no authority"):
        changed(
            original,
            request=changed(original.request, book=RiskBook.BACKTEST),
            evidence=RuleEvidence.HYPOTHETICAL,
        )
