"""Real learning records from implemented code specs; no financial admission."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from tests.unit.trigger.support.plans import spec
from trader.plans.catalogue import crp3_catalogue_genesis, crp3_registrations
from trader_domain.brain_pack import RegimeBucket
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractFamily
from trader_domain.learn_adapt import (
    AdaptationSet,
    CellKey,
    ExecBinding,
    RuleState,
    RuleVersion,
    VersionResults,
)
from trader_domain.learn_view import ManifestView
from trader_domain.learn_vocab import ReasonCode
from trader_domain.plan_eval import AdaptCell, CellState, CoverageFacts, PlanContext
from trader_domain.plan_params import bind_plan_params
from trader_domain.risk_intent import RiskBook
from trader_domain.rule_specs import Crp3RuleSpec

RV = "rv_01JA0000000000000000000000"
ADS = "ads_01JB0000000000000000000000"
LINEAGE = "crp3_breakout_volume"


def registration(**changes: Any) -> dict[str, Any]:
    """Explicit fixture refs/policy are DATA, not proof that a registry accepted them."""
    key = CellKey(
        lineage_id=LINEAGE,
        family=ContractFamily.CRYPTO_PERPETUAL,
        regime_bucket=RegimeBucket.RANGE_NORMAL,
    )
    result: dict[str, Any] = {
        "rule_version_id": RV,
        "version_label": "v1.0",
        "release_id": "release_fixture",
        "parent_rule_version_id": None,
        "change_class": "MAJOR",
        "lookback": 20,
        "frequency_proxy": {
            "arm_bars": True,
            "s_atr": False,
            "hold_max_bars": False,
            "k_f": True,
            "m_v": False,
            "clv_min": True,
            "n_x": False,
            "kappa": False,
        },
        "objective_ref": "objective_fixture",
        "setup_ref": "registered_code_fixture",
        "universe_ref": "universe_fixture",
        "hypothesis_ref": "hypothesis_fixture",
        "risk_plan_ref": "risk_plan_fixture",
        "invalidation_ref": "invalidation_fixture",
        "created_utc_ns": 0,
        "evidence_refs": ("source_fixture",),
        "change_reason": ReasonCode.STRATEGY_PROMOTED,
        "change_refs": ("approval_fixture",),
        "created_by_ref": "registered_actor_fixture",
        "results": VersionResults(
            backtest_result_ref=None,
            out_of_sample_result_ref=None,
            paper_result_ref=None,
            shadow_result_ref=None,
            live_result_ref=None,
        ),
        "risk_characteristics_ref": None,
        "supported_regimes": (RegimeBucket.RANGE_NORMAL,),
        "known_weakness_refs": ("scope_fixture",),
        "stage_record_refs": (),
        "adapt_set_id": ADS,
        "parent_ads_id": None,
        "regime_policy": {key: Decimal("0.5")},
        "m_exec": (ExecBinding(family=ContractFamily.CRYPTO_PERPETUAL, tercile=1, m=Decimal(1)),),
        "symbol_throttles": (),
        "brain_weights_ref": "ws_01JC0000000000000000000000",
        "brain_calibration_ref": "cs_01JD0000000000000000000000",
        "routing_ref": "routing_fixture",
        "cost_model_version": "cost_fixture",
        "change_ids": (),
    }
    result.update(changes)
    return result


def test_registration_defaults_and_hash_have_an_independent_literal_golden() -> None:
    versions, registrations, manifest = crp3_catalogue_genesis(**registration())
    (version,) = versions
    assert [(p.name, p.value) for p in version.params] == [
        ("arm_bars", Decimal(2)),
        ("clv_min", Decimal("0.6")),
        ("hold_max_bars", Decimal(60)),
        ("k_f", Decimal("0.25")),
        ("kappa", Decimal(3)),
        ("m_v", Decimal("1.5")),
        ("n", Decimal(20)),
        ("n_x", Decimal(10)),
        ("s_atr", Decimal(2)),
    ]
    # Literal contract rows are independent of the product factory constants.
    rows = [
        {
            "name": "clv_min",
            "lo": "0.4",
            "hi": "0.8",
            "grid_step": "0.1",
            "default": "0.6",
            "direction_when_raised": "TIGHTEN",
            "frequency_proxy": True,
        },
        {
            "name": "k_f",
            "lo": "0",
            "hi": "0.5",
            "grid_step": "0.05",
            "default": "0.25",
            "direction_when_raised": "TIGHTEN",
            "frequency_proxy": True,
        },
        {
            "name": "kappa",
            "lo": "2",
            "hi": "6",
            "grid_step": "1",
            "default": "3",
            "direction_when_raised": "TIGHTEN",
            "frequency_proxy": False,
        },
        {
            "name": "m_v",
            "lo": "1",
            "hi": "3",
            "grid_step": "0.25",
            "default": "1.5",
            "direction_when_raised": "TIGHTEN",
            "frequency_proxy": False,
        },
        {
            "name": "n_x",
            "lo": "5",
            "hi": "20",
            "grid_step": "5",
            "default": "10",
            "direction_when_raised": "LOOSEN",
            "frequency_proxy": False,
        },
    ]
    rows.extend(
        [
            {
                "name": "arm_bars",
                "lo": "1",
                "hi": "3",
                "grid_step": "1",
                "default": "2",
                "direction_when_raised": "LOOSEN",
                "frequency_proxy": True,
            },
            {
                "name": "s_atr",
                "lo": "1.5",
                "hi": "3",
                "grid_step": "0.5",
                "default": "2",
                "direction_when_raised": "LOOSEN",
                "frequency_proxy": False,
            },
            {
                "name": "hold_max_bars",
                "lo": "20",
                "hi": "120",
                "grid_step": "20",
                "default": "60",
                "direction_when_raised": "LOOSEN",
                "frequency_proxy": False,
            },
        ]
    )
    rows.sort(key=lambda row: str(row["name"]))
    expected = hashlib.sha256(
        json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    ).hexdigest()
    assert version.spec_hash == expected
    assert [p.name for p in registrations] == [
        "arm_bars",
        "clv_min",
        "hold_max_bars",
        "k_f",
        "kappa",
        "m_v",
        "n_x",
        "s_atr",
    ]
    assert "n" not in {p.name for p in registrations}
    assert version.rule_version_id == RV
    assert manifest.champions[0].rule_version_id == RV
    assert version.setup_ref == "registered_code_fixture"
    assert version.results.paper_result_ref is None


def test_genesis_has_only_actual_probation_and_the_explicit_nonzero_regime_policy() -> None:
    versions, _registrations, manifest = crp3_catalogue_genesis(**registration())
    key = next(iter(registration()["regime_policy"]))
    view = ManifestView(manifest, RiskBook.PAPER)
    cell = view.state(key)
    assert cell is not None
    assert cell.state is RuleState.PROBATION
    assert cell.m_state == Decimal("0.5")
    assert cell.m_regime == Decimal("0.5")
    assert view.multiplier(key, "ETHUSDT", ContractFamily.CRYPTO_PERPETUAL, 1, now_ns=0) == Decimal(
        "0.25"
    )
    assert view.version(LINEAGE, RiskBook.PAPER) == versions[0].rule_version_id
    assert manifest.challengers == ()
    assert (
        view.state(
            CellKey(
                lineage_id="not_implemented", family=key.family, regime_bucket=key.regime_bucket
            )
        )
        is None
    )


@pytest.mark.parametrize("lookback", [10, 20, 30, 55])
def test_discrete_n_is_explicit_and_never_becomes_a_fabricated_grid(lookback: int) -> None:
    (version,), registrations, _manifest = crp3_catalogue_genesis(**registration(lookback=lookback))
    assert next(p.value for p in version.params if p.name == "n") == Decimal(lookback)
    assert all(p.name != "n" for p in registrations)


@pytest.mark.parametrize("lookback", [0, 15, 56, True, 20.0])
def test_unsupported_or_inexact_lookback_is_refused(lookback: object) -> None:
    with pytest.raises(ValueError, match="discrete"):
        crp3_catalogue_genesis(**registration(lookback=lookback))


@pytest.mark.parametrize("change", ["missing", "extra", "not_boolean"])
def test_registration_frequency_facts_must_be_complete_explicit_and_typed(change: str) -> None:
    flags = registration()["frequency_proxy"].copy()
    if change == "missing":
        del flags["m_v"]
    elif change == "extra":
        flags["n"] = True
    else:
        flags["m_v"] = 1
    with pytest.raises(ValueError, match=r"frequency|boolean"):
        crp3_registrations(frequency_proxy=flags)


def test_real_parameter_producers_feed_existing_crp3_and_cost_binding_consumers() -> None:
    (version,), registrations, manifest = crp3_catalogue_genesis(**registration())
    plan = replace(spec(), lineage_id=LINEAGE, rv=version.rule_version_id)
    params = {p.name: p for p in registrations}
    rule = Crp3RuleSpec(
        plan=plan,
        version=version,
        registration=params["k_f"],
        timeframe=Timeframe.H1,
        tick=Decimal("0.1"),
    )
    assert rule.lookback == 20
    assert rule.k_f == Fraction(1, 4)
    assert rule.volume_predicate(params["m_v"]).value == Decimal("1.5")
    context = PlanContext(
        cell=AdaptCell(CellState.ON, manifest.adapt_set_id),
        cost=None,
        coverage=CoverageFacts((), frozenset({LINEAGE}), "CRYPTO", "L1"),
    )
    bound = bind_plan_params(plan, context, version, specs=registrations)
    assert bound.params.kappa == Decimal(3)
    assert bound.cost is None


def test_original_records_roundtrip_without_minting_or_relabeling_ids() -> None:
    (version,), _registrations, manifest = crp3_catalogue_genesis(**registration())
    assert RuleVersion.from_bytes(version.canonical_bytes()) == version
    assert AdaptationSet.from_bytes(manifest.canonical_bytes()) == manifest
    assert version.rule_version_id == RV
    assert manifest.adapt_set_id == ADS
    assert manifest.brain_weights_ref == "ws_01JC0000000000000000000000"


def test_missing_or_foreign_genesis_policy_cannot_be_replaced_by_zero() -> None:
    with pytest.raises(ValueError, match="explicit cell/regime policy"):
        crp3_catalogue_genesis(**registration(regime_policy={}))
    key = CellKey(
        lineage_id="not_implemented",
        family=ContractFamily.CRYPTO_PERPETUAL,
        regime_bucket=RegimeBucket.RANGE_NORMAL,
    )
    with pytest.raises(ValueError, match="only the implemented"):
        crp3_catalogue_genesis(**registration(regime_policy={key: Decimal(1)}))


def test_invalid_policy_factor_is_refused_by_original_cell_binding() -> None:
    key = next(iter(registration()["regime_policy"]))
    with pytest.raises(ValueError, match="discrete"):
        crp3_catalogue_genesis(**registration(regime_policy={key: Decimal("0.25")}))
