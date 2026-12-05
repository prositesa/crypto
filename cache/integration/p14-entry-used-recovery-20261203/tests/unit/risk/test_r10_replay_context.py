"""R10 D7 restores full decision originals from canonical stored bytes, without Stage A."""

import json
import subprocess
import sys
from dataclasses import fields, replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.gate_support import approved_case
from trader_domain import risk_evaluate
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import encode
from trader_domain.risk_evaluate import EvaluationPolicy, evaluate
from trader_domain.risk_inputs import CanarySource, GuardSource
from trader_domain.risk_limits import METHOD_KEYS, RiskMethod
from trader_domain.risk_records import GENESIS_HASH, canonical_json, content_hash
from trader_domain.risk_replay import CONTEXT_VERSION, DecisionContext
from trader_domain.risk_verdict import check_record

D = Decimal
BAD_HASH = "a" * 64


def _case() -> FamilyCase:
    specs = tuple(
        family_spec(coin, ContractFamily.CRYPTO_PERPETUAL) for coin in ("BTC", "ETH", "XRP")
    )
    return family_case(
        specs[0],
        price=D(100),
        extra_specs=specs[1:],
        prices={"ETH": D(100), "XRP": D(100)},
    )


def _capture(case: FamilyCase) -> DecisionContext:
    return DecisionContext.capture(
        *case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns
    )


def _document(context: DecisionContext) -> dict[str, Any]:
    value = json.loads(context.to_bytes())
    assert isinstance(value, dict)
    return value


def _resealed(document: dict[str, Any]) -> tuple[bytes, str]:
    digest = content_hash(document["payload"])
    document["context_hash"] = digest
    return canonical_bytes(document), digest


def test_deserialized_full_context_replays_identical_answer_and_complete_audit_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    expected = approved_case(case)
    expected_record = check_record(
        case[0], expected.verdict, prev_hash=GENESIS_HASH, at_utc_ns=case[1].now_utc_ns
    )

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("stored replay must not recompute statistics or read current bars")

    for name in (
        "derive_inputs",
        "vol_estimate",
        "wilder_atr",
        "fhs_scenarios",
        "correlation_matrix",
    ):
        monkeypatch.setattr(risk_evaluate, name, forbidden)
    original = _capture(case)
    data = original.to_bytes()
    stored = DecisionContext.from_bytes(data, expected_context_hash=original.context_hash)
    assert stored is not original
    assert stored.payload.inputs is not case[1]
    assert stored.payload.pre_state is not case[3]
    replayed = stored.replay()
    assert replayed.context_hash == original.context_hash
    assert canonical_json(replayed.answer) == canonical_json(expected)
    assert canonical_json(replayed.record) == canonical_json(expected_record)
    replayed.record.verify()
    assert stored.to_bytes() == data


def test_all_policy_and_quantized_derived_fields_survive_typed_reconstruction() -> None:
    case = _case()
    context = _capture(case)
    stored = DecisionContext.from_bytes(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    policy, derived = stored.payload.policy.restore(), stored.payload.derived.restore()
    assert policy.policy_hash == case[5].policy_hash
    assert derived.derived_hash == case[4].derived_hash
    aliases = {"ceiling_wire": "ceiling", "guard_wire": "guard"}
    stored_policy_fields = {
        aliases.get(name, name) for name in type(stored.payload.policy).model_fields
    }
    # Configured fee/settlement metadata and the OP2 FAST limits belong to V2; V1 rejects them.
    v2_only_fields = {
        "paper_fee_selection",
        "paper_fee_effective_at_utc_ns",
        "settlement_limits",
        "settlement_total_loss_fraction",
        "fast_limits",
    }
    assert stored_policy_fields.isdisjoint(v2_only_fields)
    assert stored_policy_fields | v2_only_fields == {
        field.name for field in fields(EvaluationPolicy)
    }
    assert all(getattr(policy, name) is None for name in v2_only_fields)
    assert all(getattr(case[5], name) is None for name in v2_only_fields)
    assert policy == case[5]
    assert {row.key: row for row in derived.instruments} == {
        row.key: row for row in case[4].instruments
    }
    assert derived.cvar_model == case[4].cvar_model
    assert derived.scenario_set_hash == case[4].scenario_set_hash
    assert derived.stress_moves == case[4].stress_moves
    assert stored.payload.intent == case[0]
    assert stored.payload.inputs == case[1].canonical_snapshot()
    assert stored.payload.limits == case[2]
    assert stored.payload.pre_state == case[3]
    assert policy.guard is not None
    assert policy.ceiling is not None
    assert encode(policy.guard) == encode(case[5].guard)
    assert encode(policy.ceiling) == encode(case[5].ceiling)
    assert policy.guard_origin is not None
    assert policy.guard_origin.source is GuardSource.VIRTUAL_ACCOUNT
    assert policy.guard_origin.canary_source is CanarySource.UNAVAILABLE


def test_fresh_isolated_child_replays_only_stored_bytes_with_no_fixture_or_stage_a() -> None:
    case = _case()
    expected = approved_case(case)
    expected_record = check_record(
        case[0], expected.verdict, prev_hash=GENESIS_HASH, at_utc_ns=case[1].now_utc_ns
    )
    context = _capture(case)
    root = Path(__file__).resolve().parents[3]
    program = """
import sys,time
from pathlib import Path
root=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(root/'src'))
from trader_domain import risk_evaluate,risk_replay
from trader_domain.risk_records import canonical_json
assert Path(risk_replay.__file__).resolve()==root/'src/trader_domain/risk_replay.py'
assert Path(risk_evaluate.__file__).resolve()==root/'src/trader_domain/risk_evaluate.py'
assert not any(name=='tests' or name.startswith('tests.') for name in sys.modules)
def bomb(*args,**kwargs):
    raise AssertionError('stored-only replay accessed Stage A or the host clock')
for name in ('derive_inputs','vol_estimate','wilder_atr','fhs_scenarios','correlation_matrix'):
    setattr(risk_evaluate,name,bomb)
for name in ('time','time_ns','monotonic','monotonic_ns','perf_counter','perf_counter_ns'):
    setattr(time,name,bomb)
context=risk_replay.DecisionContext.from_bytes(sys.stdin.buffer.read(),expected_context_hash=sys.argv[1])
answer=context.replay()
print(canonical_json(dict(module=str(Path(risk_replay.__file__).resolve()),
    context_hash=answer.context_hash,record=canonical_json(answer.record),
    answer=canonical_json(answer.answer),verdict=canonical_json(answer.answer.verdict),
    approval=canonical_json(answer.answer.approval))))
"""
    child = subprocess.run(
        [sys.executable, "-I", "-B", "-c", program, context.context_hash, str(root)],
        cwd=root,
        input=context.to_bytes(),
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert child.returncode == 0, child.stderr.decode("utf-8")
    restored = json.loads(child.stdout)
    assert Path(restored["module"]).resolve() == root / "src/trader_domain/risk_replay.py"
    assert restored["context_hash"] == context.context_hash
    assert restored["record"] == canonical_json(expected_record)
    assert restored["answer"] == canonical_json(expected)
    assert restored["verdict"] == canonical_json(expected.verdict)
    assert restored["approval"] == canonical_json(expected.approval)


def test_method_stores_every_declared_key_and_reconstructs_ewma_only_from_half_life() -> None:
    case = _case()
    context = _capture(case)
    document = _document(context)
    for section in ("policy", "derived"):
        values = document["payload"][section]["method"]["values"]
        assert set(values) == set(METHOD_KEYS)
        assert len(values) == len(RiskMethod.model_fields) - 1
    assert b"ewma_lambda" not in context.to_bytes()
    restored = context.payload.policy.method.restore()
    assert restored.ewma_lambda == case[5].method.ewma_lambda
    assert restored.vol_half_life_bars == case[5].method.vol_half_life_bars


def test_forged_source_ewma_is_rejected_before_the_derived_float_is_omitted() -> None:
    case = _case()
    bad = case[5].method.model_copy(update={"ewma_lambda": 0.5})
    with pytest.raises(ValidationError, match="ewma_lambda"):
        _capture((*case[:5], replace(case[5], method=bad)))


@pytest.mark.parametrize(
    "field", ["gate_policy", "guard_origin", "guard", "ceiling", "guard_leverage"]
)
def test_stored_unknown_sources_remain_unknown_and_replay_the_original_refusal(field: str) -> None:
    case = _case()
    updates: dict[str, Any] = {field: None}
    policy = replace(case[5], **updates)
    altered = (*case[:5], policy)
    expected = evaluate(*altered)
    assert expected.approval is None
    context = _capture(altered)
    stored = DecisionContext.from_bytes(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    assert getattr(stored.payload.policy.restore(), field) is None
    replayed = stored.replay()
    assert canonical_json(replayed.answer) == canonical_json(expected)
    assert replayed.record == check_record(
        case[0], expected.verdict, prev_hash=GENESIS_HASH, at_utc_ns=case[1].now_utc_ns
    )


@pytest.mark.parametrize(
    "family",
    [
        ContractFamily.COIN_M_PERPETUAL,
        ContractFamily.QUARTERLY_DELIVERY,
        ContractFamily.COIN_M_DELIVERY,
        ContractFamily.TRADIFI_PERPETUAL,
    ],
)
def test_family_specific_stored_originals_replay_the_complete_verified_positive(
    family: ContractFamily,
) -> None:
    inverse = family in {ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY}
    coin = "XAU" if family is ContractFamily.TRADIFI_PERPETUAL else "BTC"
    case = family_case(family_spec(coin, family), price=D(100_000) if inverse else D(100))
    expected = approved_case(case)
    context = _capture(case)
    stored = DecisionContext.from_bytes(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    assert canonical_json(stored.replay().answer) == canonical_json(expected)
    assert stored.replay().record == check_record(
        case[0], expected.verdict, prev_hash=GENESIS_HASH, at_utc_ns=case[1].now_utc_ns
    )


def test_exact_predecision_state_is_bound_and_restored_instead_of_a_later_state() -> None:
    case = _case()
    original = _capture(case)
    later_state = case[3].model_copy(update={"resume_remaining": 1, "resume_multiplier": D(".8")})
    later = _capture((*case[:3], later_state, *case[4:]))
    assert later.context_hash != original.context_hash
    before = DecisionContext.from_bytes(
        original.to_bytes(), expected_context_hash=original.context_hash
    ).replay()
    after = later.replay()
    assert before.answer.approval is not None
    assert after.answer.approval is not None
    assert before.answer.approval.quantity == D(1)
    assert after.answer.approval.quantity == D(".8")
    assert canonical_json(before.record) != canonical_json(after.record)
    assert before.record == check_record(
        case[0], evaluate(*case).verdict, prev_hash=GENESIS_HASH, at_utc_ns=case[1].now_utc_ns
    )


@pytest.mark.parametrize("changed", ["readings", "floored", "atr_bars"])
def test_full_statistics_metadata_are_context_bound_even_when_legacy_derived_hash_omits_them(
    changed: str,
) -> None:
    case = _case()
    rows = list(case[4].instruments)
    first = rows[0]
    if changed == "atr_bars":
        rows[0] = replace(first, atr=replace(first.atr, bars=first.atr.bars + 1))
    elif changed == "readings":
        rows[0] = replace(
            first, volatility=replace(first.volatility, readings=first.volatility.readings + 1)
        )
    else:
        rows[0] = replace(
            first, volatility=replace(first.volatility, floored=not first.volatility.floored)
        )
    derived = replace(case[4], instruments=tuple(rows))
    assert derived.derived_hash == case[4].derived_hash
    changed_context = _capture((*case[:4], derived, case[5]))
    assert changed_context.context_hash != _capture(case).context_hash
    restored = changed_context.payload.derived.restore()
    assert restored.instruments[0] == rows[0]


@pytest.mark.parametrize(
    "changed", ["policy", "limits", "intent", "now", "audit_time", "audit_head"]
)
def test_context_hash_binds_all_original_decision_and_audit_dependencies(changed: str) -> None:
    case = _case()
    context = _capture(case)
    if changed == "policy":
        altered = _capture((*case[:5], replace(case[5], intent_ttl_ns=case[5].intent_ttl_ns + 1)))
    elif changed == "limits":
        limits = case[2].model_copy(
            update={"min_quote_volume_24h": case[2].min_quote_volume_24h + 1}
        )
        altered = _capture((*case[:2], limits, *case[3:]))
    elif changed == "intent":
        intent = case[0].model_copy(update={"created_utc_ns": case[0].created_utc_ns - 1})
        altered = _capture((intent, *case[1:]))
    elif changed == "now":
        inputs = case[1].model_copy(update={"now_utc_ns": case[1].now_utc_ns + 1})
        altered = _capture((case[0], inputs, *case[2:]))
    else:
        altered = DecisionContext.capture(
            *case,
            record_prev_hash=BAD_HASH if changed == "audit_head" else GENESIS_HASH,
            record_at_utc_ns=case[1].now_utc_ns + (changed == "audit_time"),
        )
    assert altered.context_hash != context.context_hash
    with pytest.raises(ValueError, match="cited decision context"):
        DecisionContext.from_bytes(altered.to_bytes(), expected_context_hash=context.context_hash)


def test_exact_guard_wire_order_is_preserved_and_nested_mutation_cannot_bypass_integrity() -> None:
    context = _capture(_case())
    document = _document(context)
    guard_text = document["payload"]["policy"]["guard_wire"]
    assert guard_text.encode("ascii") == encode(context.payload.policy.restore().guard)
    context.payload.derived.scenarios.sigmas["BTC"] = D(".006")
    with pytest.raises(ValueError, match=r"scenario hash|context hash"):
        context.to_bytes()
    with pytest.raises(ValueError, match=r"scenario hash|context hash"):
        context.replay()


@pytest.mark.parametrize(
    "bad",
    [
        "version",
        "bool_version",
        "extra",
        "missing_policy",
        "unknown_method",
        "missing_method",
        "duplicate_pair",
        "duplicate_stress",
        "backward_days",
        "scenario_hash",
        "unknown_volatility",
        "noncanonical_guard",
    ],
)
def test_even_rehashed_structurally_invalid_contexts_fail_closed(bad: str) -> None:
    document = _document(_capture(_case()))
    payload = document["payload"]
    derived, policy = payload["derived"], payload["policy"]
    if bad == "version":
        payload["version"] = CONTEXT_VERSION + 1
    elif bad == "bool_version":
        payload["version"] = True
    elif bad == "extra":
        policy["guessed_freshness"] = 1
    elif bad == "missing_policy":
        policy.pop("max_guard_age_ns")
    elif bad == "unknown_method":
        policy["method"]["values"]["risk.inv.ewma_lambda"] = "0.9"
    elif bad == "missing_method":
        policy["method"]["values"].pop("risk.inv.vol_half_life_bars")
    elif bad == "duplicate_pair":
        derived["matrix"]["pairs"].append(derived["matrix"]["pairs"][0])
    elif bad == "duplicate_stress":
        derived["stress"].append(derived["stress"][0])
    elif bad == "backward_days":
        derived["scenarios"]["days"].reverse()
    elif bad == "scenario_hash":
        derived["scenario_set_hash"] = BAD_HASH
    elif bad == "unknown_volatility":
        derived["instruments"][0]["volatility"]["sigma_now"] = None
    else:
        policy["guard_wire"] = " " + policy["guard_wire"]
    data, digest = _resealed(document)
    with pytest.raises(ValidationError):
        DecisionContext.from_bytes(data, expected_context_hash=digest)


@pytest.mark.parametrize("bad", ["hash", "external_hash", "whitespace", "duplicate_key", "float"])
def test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference(
    bad: str,
) -> None:
    context = _capture(_case())
    document = _document(context)
    expected_hash = context.context_hash
    if bad == "hash":
        document["payload"]["record_at_utc_ns"] += 1
        data = canonical_bytes(document)
    elif bad == "external_hash":
        data, expected_hash = context.to_bytes(), BAD_HASH
    elif bad == "whitespace":
        data = b" " + context.to_bytes()
    elif bad == "duplicate_key":
        data = b'{"context_hash":"' + BAD_HASH.encode("ascii") + b'",' + context.to_bytes()[1:]
    else:
        document["payload"]["policy"]["fence_margin"] = 0.02
        data = json.dumps(document).encode("ascii")
    with pytest.raises((ValueError, ValidationError, CanonicalJsonError)):
        DecisionContext.from_bytes(data, expected_context_hash=expected_hash)
