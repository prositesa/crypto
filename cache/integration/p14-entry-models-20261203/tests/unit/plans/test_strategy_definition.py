"""Stable CODE_RULE content tests; fixture pins/refs are not registry attestations."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.plans.test_catalogue import registration
from trader.plans.catalogue import crp3_catalogue_genesis, rule_definition
from trader_domain.candles import Timeframe
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import ParamSpec, ParamValue, RuleVersion, VersionResults
from trader_domain.strategy_definition import CodeRuleDefinition, CodeSourcePin


def definition_case(
    **changes: Any,
) -> tuple[RuleVersion, tuple[ParamSpec, ...], CodeRuleDefinition]:
    (version,), specs, _manifest = crp3_catalogue_genesis(**registration())
    args: dict[str, Any] = {
        "strategy_id": "crp3_strategy",
        "major": 1,
        "minor": 0,
        "source_pins": (
            CodeSourcePin(path="src/trader_domain/rule_specs.py", sha256="a" * 64),
            CodeSourcePin(path="src/trader_domain/plan_params.py", sha256="b" * 64),
        ),
        "n": 20,
        "timeframe": Timeframe.H1,
        "side": PositionDirection.LONG,
    }
    args.update(changes)
    return version, specs, rule_definition(version, specs, **args)


def test_semantic_hash_has_an_independent_literal_full_body_golden() -> None:
    _version, _specs, definition = definition_case()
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
    expected = {
        "kind": "CODE_RULE",
        "llm_agent": None,
        "lineage_id": "crp3_breakout_volume",
        "source_pins": [
            {"path": "src/trader_domain/plan_params.py", "sha256": "b" * 64},
            {"path": "src/trader_domain/rule_specs.py", "sha256": "a" * 64},
        ],
        "side": "LONG",
        "timeframe": "1h",
        "param_specs": rows,
        "param_values": [
            {"name": n, "value": v}
            for n, v in (
                ("arm_bars", "2"),
                ("clv_min", "0.6"),
                ("hold_max_bars", "60"),
                ("k_f", "0.25"),
                ("kappa", "3"),
                ("m_v", "1.5"),
                ("n", "20"),
                ("n_x", "10"),
                ("s_atr", "2"),
            )
        ],
        "n_choices": [10, 20, 30, 55],
        "operation_refs": [
            "trader_domain.plan_params.bind_plan_params",
            "trader_domain.rule_specs.Crp3RuleSpec.evaluate_channel_exit",
            "trader_domain.rule_specs.Crp3RuleSpec.evaluate_closed_bar",
            "trader_domain.rule_specs.Crp3RuleSpec.evaluate_clv",
            "trader_domain.rule_specs.Crp3RuleSpec.volume_predicate",
        ],
        "objective_ref": "objective_fixture",
        "setup_ref": "registered_code_fixture",
        "universe_ref": "universe_fixture",
        "hypothesis_ref": "hypothesis_fixture",
        "risk_plan_ref": "risk_plan_fixture",
        "invalidation_ref": "invalidation_fixture",
    }
    wire = json.dumps(expected, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    assert definition.content_bytes() == wire
    assert definition.content_sha256() == hashlib.sha256(wire).hexdigest()
    assert len(definition.content_sha256()) == hashlib.sha256().digest_size * 2
    assert definition.llm_agent is None


def test_temporal_and_identity_metadata_never_change_semantic_content() -> None:
    version, specs, original = definition_case()
    fields = {name: getattr(version, name) for name in type(version).model_fields}
    fields.update(
        rule_version_id="rv_01JZ0000000000000000000000",
        version_label="v9.4",
        release_id="another_release",
        created_utc_ns=999_999,
        results=VersionResults(
            backtest_result_ref="actual_result_fixture",
            out_of_sample_result_ref=None,
            paper_result_ref=None,
            shadow_result_ref=None,
            live_result_ref=None,
        ),
    )
    changed_version = RuleVersion(**fields)
    changed = rule_definition(
        changed_version,
        specs,
        strategy_id="another_strategy",
        major=9,
        minor=4,
        source_pins=original.source_pins,
        n=20,
        timeframe=Timeframe.H1,
        side=PositionDirection.LONG,
    )
    assert changed.content_bytes() == original.content_bytes()
    assert changed.content_sha256() == original.content_sha256()
    assert changed.canonical_bytes() != original.canonical_bytes()
    assert changed.rule_version_id != original.rule_version_id


def test_a_genuine_on_grid_selected_parameter_changes_semantic_identity() -> None:
    version, specs, original = definition_case()
    fields = {name: getattr(version, name) for name in type(version).model_fields}
    fields.update(
        rule_version_id="rv_01JY0000000000000000000000",
        version_label="v1.1",
        parent_rule_version_id=version.rule_version_id,
        change_class="MINOR",
        params=tuple(
            ParamValue(name=p.name, value=Decimal("1.75") if p.name == "m_v" else p.value)
            for p in version.params
        ),
    )
    changed = rule_definition(
        RuleVersion(**fields),
        specs,
        strategy_id=original.strategy_id,
        major=1,
        minor=1,
        source_pins=original.source_pins,
        n=20,
        timeframe=Timeframe.H1,
        side=PositionDirection.LONG,
    )
    assert changed.content_sha256() != original.content_sha256()
    assert next(p.value for p in changed.param_values if p.name == "m_v") == Decimal("1.75")


@pytest.mark.parametrize("change", ["timeframe", "source", "policy_ref"])
def test_real_semantic_coordinates_or_policy_refs_change_the_full_hash(change: str) -> None:
    version, specs, original = definition_case()
    tf = Timeframe.H4 if change == "timeframe" else Timeframe.H1
    pins = original.source_pins
    if change == "source":
        pins = (CodeSourcePin(path=pins[0].path, sha256="c" * 64), pins[1])
    if change == "policy_ref":
        fields = {name: getattr(version, name) for name in type(version).model_fields}
        fields["invalidation_ref"] = "another_registered_invalidation"
        version = RuleVersion(**fields)
    changed = rule_definition(
        version,
        specs,
        strategy_id=original.strategy_id,
        major=1,
        minor=0,
        source_pins=pins,
        n=20,
        timeframe=tf,
        side=PositionDirection.LONG,
    )
    assert changed.content_sha256() != original.content_sha256()


@pytest.mark.parametrize(
    ("field", "value"),
    [("n", 10), ("n", 15), ("timeframe", Timeframe.M1), ("side", PositionDirection.SHORT)],
)
def test_unimplemented_or_unbound_rule_coordinates_are_refused(field: str, value: object) -> None:
    with pytest.raises(ValueError, match=r"categorical n|discrete|timeframes|CRP3 LONG"):
        definition_case(**{field: value})


def test_unapproved_registration_cannot_receive_an_execution_definition() -> None:
    version, specs, original = definition_case()
    row = next(s for s in specs if s.name == "m_v")
    fields = {name: getattr(row, name) for name in type(row).model_fields}
    fields["hi"] = Decimal(4)
    changed = tuple(ParamSpec(**fields) if s.name == "m_v" else s for s in specs)
    with pytest.raises(ValueError, match="approved actual"):
        rule_definition(
            version,
            changed,
            strategy_id=original.strategy_id,
            major=1,
            minor=0,
            source_pins=original.source_pins,
            n=20,
            timeframe=Timeframe.H1,
            side=PositionDirection.LONG,
        )


def test_learning_version_id_is_not_relabelled_as_a_strategy_id() -> None:
    version, specs, original = definition_case()
    with pytest.raises(ValueError, match="learning rule-version"):
        rule_definition(
            version,
            specs,
            strategy_id=version.rule_version_id,
            major=1,
            minor=0,
            source_pins=original.source_pins,
            n=20,
            timeframe=Timeframe.H1,
            side=PositionDirection.LONG,
        )


def test_original_whole_record_codec_retains_binding_but_ai_variants_are_unimplemented() -> None:
    _version, _specs, definition = definition_case()
    restored = CodeRuleDefinition.from_bytes(definition.canonical_bytes())
    assert restored == definition
    assert restored.content_sha256() == definition.content_sha256()
    fields = {name: getattr(definition, name) for name in type(definition).model_fields}
    fields["llm_agent"] = "not_a_code_rule_agent"
    with pytest.raises(ValueError, match="None"):
        CodeRuleDefinition(**fields)


@pytest.mark.parametrize("path", ["../external.py", "C:/host.py", "/host.py", "a\\b.py"])
def test_source_coordinates_are_relative_stable_data_without_file_discovery(path: str) -> None:
    with pytest.raises(ValueError, match="relative repository"):
        CodeSourcePin(path=path, sha256="a" * 64)
