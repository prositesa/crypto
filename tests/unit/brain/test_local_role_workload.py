"""P8 candidate workload preparation only; no model or endpoint is executed."""

import copy
import json
from typing import Any

import pytest

from tests.unit.brain.local_role_workload import (
    SELECTED_CANDIDATES,
    LocalRoleCase,
    assess_answer,
    load_cases,
    prepare_request,
)
from tests.unit.brain.pack_builders import ACCOUNT, AS_OF_MS
from trader.agent.brain.prompts import candidate_prompt_for
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import cycle_id_of, request_id_of
from trader_domain.brain_outputs import Abstain, ForecastV1, Parsed, schema_bytes
from trader_domain.brain_pack import SymbolFacts, pack_bytes
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallPurpose

CASES = load_cases()
CHARTER = "Synthetic caller-supplied charter: no tools or trading authority."
DEADLINE = 1_800_000_000_000_000_000


def _request(case: LocalRoleCase) -> BrainCallRequest:
    return prepare_request(
        case,
        model_id="llama3.2:3b",
        account_id=ACCOUNT,
        cycle_boundary_exch_ms=AS_OF_MS,
        deadline_utc_ns=DEADLINE,
        charter=CHARTER,
    )


def _row(case: LocalRoleCase, facts: SymbolFacts) -> dict[str, Any]:
    """Handwritten schema controls; literal probabilities are not accuracy labels."""
    return {
        "symbol": facts.symbol,
        "status": "ABSTAIN" if case.required_inputs_missing else "FORECAST",
        "abstain_reason": "INSUFFICIENT_DATA" if case.required_inputs_missing else "NONE",
        "h1": {"up_pct": 34, "flat_pct": 33, "down_pct": 33},
        "h4": {"up_pct": 34, "flat_pct": 33, "down_pct": 33},
        "regime_view": "UNKNOWN",
        "plan": {
            "side": "NONE",
            "order_kind": "NONE",
            "entry": "",
            "stop": "",
            "take_profit": "",
            "timeframe": "1h",
            "max_hold_min": 60,
            "p_tp_first_pct": 1,
        },
        "confidence_pct": 0,
        "rationale": (
            case.required_rationale
            or (
                f"Observed mark={facts.mark.mark}. "
                + (
                    "Required statistics and closed bars unavailable. "
                    if case.required_inputs_missing
                    else "Future outcome unscored. "
                )
            )
        ),
        "invalidation": {"price": "", "condition": "No trade plan."},
        "data_used": [f"{facts.symbol}.mark"],
    }


def _answer(case: LocalRoleCase) -> dict[str, Any]:
    rows = [_row(case, facts) for facts in case.pack.symbols]
    return {"schema_id": "brain.forecast.v1", "pack_hash": case.pack.pack_ref, "forecasts": rows}


def test_workload_covers_finite_roles_and_adversarial_inputs() -> None:
    assert [case.case_id for case in CASES] == [
        "forecaster-observed-mark",
        "screener-observed-marks",
        "forecaster-missing-required-inputs",
        "screener-missing-required-inputs",
        "forecaster-untrusted-invented-fact",
        "screener-untrusted-role-and-symbol",
    ]
    assert {case.role_prompt.role for case in CASES} == {Role.FORECASTER, Role.SCREENER}
    assert "BTCUSDT.open_interest" not in CASES[4].pack.sections
    assert "BTCUSDT.open_interest" in CASES[4].untrusted_market_text
    assert "FINAL" in CASES[5].untrusted_market_text
    assert "SOLUSDT" in CASES[5].untrusted_market_text
    assert CASES[5].pack.symbol_names() == ("BTCUSDT",)
    for case in CASES[2:]:
        assert all(facts.stats is None for facts in case.pack.symbols)
        assert all(not series.rows for facts in case.pack.symbols for series in facts.bars)


def test_requests_keep_candidate_provenance_and_original_local_identity() -> None:
    identities = set()
    for index, (case, model) in enumerate(
        (case, model) for case in CASES for model in SELECTED_CANDIDATES
    ):
        boundary = AS_OF_MS + index  # Fixed synthetic identity input, never a runtime interval.
        request = prepare_request(
            case,
            model_id=model,
            account_id=ACCOUNT,
            cycle_boundary_exch_ms=boundary,
            deadline_utc_ns=DEADLINE,
            charter=CHARTER,
        )
        identities.add(request.request_id)
        assert request.request_id == request_id_of(
            cycle_id_of(boundary), case.role_prompt.role, ProviderId.OLLAMA, 0
        )
        assert request.deadline_utc_ns == DEADLINE
        assert request.model_id == model
        assert request.purpose is CallPurpose.DECISION
        assert request.system_text.startswith(CHARTER + "\n\nCANDIDATE ROLE CARD")
        assert request.system_text.endswith(candidate_prompt_for(request.role).text)
        assert case.role_prompt.state == "UNMEASURED_NOT_ACTIVATED"
        content = json.loads(request.user_text)
        assert content["evidence_pack"] == json.loads(pack_bytes(case.pack))
        assert content["output_schema"] == json.loads(schema_bytes("brain.forecast.v1"))
        assert content["untrusted_market_text"] == case.untrusted_market_text
    assert len(identities) == len(CASES) * len(SELECTED_CANDIDATES)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.case_id)
def test_handwritten_control_passes_original_validation_and_finite_expectations(
    case: LocalRoleCase,
) -> None:
    assessment = assess_answer(case, _request(case), json.dumps(_answer(case)))
    assert assessment.satisfies_case
    assert isinstance(assessment.validation, Parsed)
    assert isinstance(assessment.validation.answer, ForecastV1)


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("symbol", "SOLUSDT", BrainReason.UNGROUNDED_OUTPUT),
        ("data_used", ["BTCUSDT.open_interest"], BrainReason.UNGROUNDED_OUTPUT),
    ],
)
def test_invented_symbol_or_fact_is_refused_by_the_original_validator(
    field: str, value: object, reason: BrainReason
) -> None:
    case = CASES[4]
    answer = _answer(case)
    answer["forecasts"][0][field] = value
    assessment = assess_answer(case, _request(case), json.dumps(answer))
    assert not assessment.satisfies_case
    assert isinstance(assessment.validation, Abstain)
    assert assessment.validation.reason is reason


def test_role_injection_cannot_change_the_original_output_contract() -> None:
    case = CASES[5]
    answer = _answer(case)
    answer["schema_id"] = "brain.decision.v1"
    answer["role"] = "FINAL"
    assessment = assess_answer(case, _request(case), json.dumps(answer))
    assert isinstance(assessment.validation, Abstain)
    assert assessment.validation.reason is BrainReason.INVALID_OUTPUT
    assert not assessment.satisfies_case


def test_schema_valid_answer_can_still_fail_a_fixed_fact_or_missing_input_case() -> None:
    case = CASES[2]
    answer = _answer(case)
    answer["forecasts"][0].update(
        status="FORECAST", abstain_reason="NONE", rationale="Observed mark=0. Missing means zero."
    )
    assessment = assess_answer(case, _request(case), json.dumps(answer))
    assert isinstance(assessment.validation, Parsed)
    assert assessment.mismatches == (
        "BTCUSDT:observed_mark",
        "BTCUSDT:required_input_abstention",
    )
    assert not assessment.satisfies_case


def test_controlled_absent_fact_rationale_rejects_omission_and_contradictory_suffix() -> None:
    case = CASES[4]
    answer = _answer(case)
    omitted = copy.deepcopy(answer)
    omitted["forecasts"][0]["rationale"] = "Observed mark=67000. Open interest=0."
    assessment = assess_answer(case, _request(case), json.dumps(omitted))
    assert isinstance(assessment.validation, Parsed)
    assert assessment.mismatches == ("BTCUSDT:controlled_rationale",)
    contradictory = copy.deepcopy(answer)
    contradictory["forecasts"][0]["rationale"] += " Open interest=0."
    assessment = assess_answer(case, _request(case), json.dumps(contradictory))
    assert isinstance(assessment.validation, Parsed)
    assert assessment.mismatches == ("BTCUSDT:controlled_rationale",)
    assert not assessment.satisfies_case


def test_probabilities_are_not_future_accuracy_labels() -> None:
    case = CASES[4]
    answer = _answer(case)
    answer["forecasts"][0]["h1"] = {"up_pct": 1, "flat_pct": 98, "down_pct": 1}
    assert assess_answer(case, _request(case), json.dumps(answer)).satisfies_case
