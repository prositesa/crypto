"""Native-id supplied callable reaches the same catalogue/composer without registry or grant."""

import pytest

from tests.unit.learn.test_adapt import changed
from tests.unit.plans.test_crp3_plan import KEY, case, compose
from tests.unit.risk.support import make_intent
from trader.plans.code_rule_runtime import Crp3RuleRuntime
from trader_domain.clock import NS_PER_MS
from trader_domain.learn_adapt import CellKey
from trader_domain.plan_eval import TriggerParams
from trader_domain.plan_records import RuleReason, RuleRefusal
from trader_domain.plan_vocab import RULE_PLAN_MAX_LIFE_MS
from trader_domain.risk_intent import RiskBook
from trader_domain.rule_materialize import prepare_rule


def test_native_version_id_is_retained_and_paper_callable_matches_same_composer() -> None:
    value = case()
    native_id = make_intent().strategy_version_id
    runtime = Crp3RuleRuntime(
        definition=value.definition,
        version=value.version,
        strategy_version_id=native_id,
        facts=value.facts,
        clock=value.clock,
        params=TriggerParams(),
    )
    actual = runtime(
        key=KEY,
        origin_id="original-setup-reference",
        cell=value.cell,
        family="CRYPTO",
        cluster="L1",
        valid_until_ms=value.clock.now_utc_ns() // NS_PER_MS + RULE_PLAN_MAX_LIFE_MS,
        book=RiskBook.PAPER,
    )
    assert actual == compose(value)
    assert runtime.strategy_version_id == native_id
    assert actual.request is not None
    assert actual.request.book is RiskBook.PAPER


def test_mismatched_original_definition_version_join_is_refused_by_same_composer() -> None:
    value = case()
    runtime = Crp3RuleRuntime(
        definition=value.definition,
        version=changed(value.version, setup_ref="another-original"),
        strategy_version_id=make_intent().strategy_version_id,
        facts=value.facts,
        clock=value.clock,
        params=TriggerParams(),
    )
    with pytest.raises(ValueError, match="exact bindings"):
        runtime(
            key=KEY,
            origin_id="original-setup-reference",
            cell=value.cell,
            family="CRYPTO",
            cluster="L1",
            valid_until_ms=value.clock.now_utc_ns() // NS_PER_MS + RULE_PLAN_MAX_LIFE_MS,
            book=RiskBook.PAPER,
        )


def test_unknown_actual_cell_is_preserved_without_an_assumed_regime_or_multiplier() -> None:
    value = case()
    actual_cell = CellKey(
        lineage_id=value.definition.lineage_id, family=value.cell.family, regime_bucket="UNKNOWN"
    )
    runtime = Crp3RuleRuntime(
        definition=value.definition,
        version=value.version,
        strategy_version_id=make_intent().strategy_version_id,
        facts=value.facts,
        clock=value.clock,
        params=TriggerParams(),
    )
    result = runtime(
        key=KEY,
        origin_id="original-setup-reference",
        cell=actual_cell,
        family="CRYPTO",
        cluster="L1",
        valid_until_ms=value.clock.now_utc_ns() // NS_PER_MS + RULE_PLAN_MAX_LIFE_MS,
        book=RiskBook.PAPER,
    )
    assert result.request is not None
    assert result.request.cell == actual_cell
    assert result.request.cell.regime_bucket == "UNKNOWN"
    assert value.manifest.cells[0].cell != actual_cell
    prepared = prepare_rule(
        result.request,
        manifest=value.manifest,
        now_exch_ms=value.clock.now_utc_ns() // NS_PER_MS,
        registrations=value.registrations,
        existing=None,
        records=(),
        max_records=1,
    )
    assert isinstance(prepared.result, RuleRefusal)
    assert prepared.result.reason is RuleReason.CELL_UNAVAILABLE
    assert prepared.stored is None
