"""Configured fee math/replay with original historical and current approved-default editions.

Absent fee metadata stays absent; no native ACTIVE custody is fabricated.
"""

import json
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal, cast

import pytest
from pydantic import ValidationError

from tests.unit.risk.engine_support import management_case
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from trader_domain import risk_evaluate, risk_verify
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import GuardFacts
from trader_domain.paper_config import (
    PaperConfigKeyOrigin,
    PaperConfigRowOrigin,
    PaperFeeSelection,
    paper_fee_model_from_record,
    paper_fee_model_record,
    paper_fee_selection_from_record,
    paper_fee_selection_record,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import FeeRates
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH, canonical_json, content_hash
from trader_domain.risk_replay import DecisionContext, DecisionContextV2
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval

D = Decimal
_ZERO = D(0)
_RELEASE = "d" * 64  # Synthetic explicit release reference, not a measured artifact.
_OLD_VALUE = "not valid JSON [ retained original history"

_ABSENCE_FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/risk/fee-absence-editions"
_CURRENT_ABSENCE: dict[str, tuple[str, str, str, int, str, str]] = {
    "entry": (
        "c5ee1d9f8bab45a6b97a9d2bf4e586fc0e0f8f31dc8729736a46a70b695c802c",
        "0f0f3e6b5caa40348f27ab48d48068c02d4283d2c15cd2c1f8f6be05d6b07605",
        "778a06645fc888d75eb0565615ba2e7fa6093179654e8b5bef7948819224f803",
        23261,
        "bea95cdc87a08cad3b52a1cde87d71b45aa5b4a99485bd126d9934db96700c57",
        "592f42cd1eeb119de8274b3347864446f1409707c6ea9e72eb0ddc7de736665b",
    ),
    "protection": (
        "dcf46f096fc5eb2c9e967f792941334297669896632f105acf0b9592950703b8",
        "2fe4107af6b0f021cbeff6b44e0ec83c86f639e4efadd373f90a52305bbdd0c1",
        "e73820644e3118d7a552dbcd33acc08f01680f2f1f23644b39b0668c0aee0773",
        22314,
        "8c1904dabcd5a3c54c5c1dbfea01d9ef0fb69d79254d0c380adc1afab466f74c",
        "b5829fc13b90c1ba952579f6a06ca008b293e7c9666cd4ce6967fc7a33ef2eda",
    ),
}


def _origin(
    key: Literal["paper.fee.maker_rate", "paper.fee.taker_rate"], rate: Decimal
) -> PaperConfigKeyOrigin:
    return PaperConfigKeyOrigin(
        key=key,
        key_class="H",
        type_name="decimal",
        default_kind="VALUE",
        default_value=rate,
        registry_source="synthetic declared model; no actual loader authority",
        selected_version=0,
        source="REGISTRY_DEFAULT",
        history=(),
        selected_history_index=None,
    )


def _selection(maker: Decimal = _ZERO, taker: Decimal = _ZERO) -> PaperFeeSelection:
    return PaperFeeSelection(
        book=RiskBook.PAPER,
        source_kind="PAPER_CONFIGURED_MODEL",
        maker_rate=maker,
        taker_rate=taker,
        maker_origin=_origin("paper.fee.maker_rate", maker),
        taker_origin=_origin("paper.fee.taker_rate", taker),
    )


def _legacy_case(kind: str = "entry") -> FamilyCase:
    if kind == "protection":
        return management_case()
    return family_case(family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100))


def _model_case(*, kind: str = "entry", at: int = 0, nonzero: bool = False) -> FamilyCase:
    case = _legacy_case(kind)
    selected = _selection(D("0.0002"), D("0.0005")) if nonzero else _selection()
    fees = tuple(
        FeeRates(
            symbol=row.symbol,
            venue=row.venue,
            maker_rate=selected.maker_rate,
            taker_rate=selected.taker_rate,
            as_of_utc_ns=at,
        )
        for row in case[1].fees
    )
    gates = case[5].gate_policy
    assert gates is not None
    policy = replace(
        case[5],
        gate_policy=replace(gates, fee_max_age_ns=None),
        paper_fee_selection=selected,
        paper_fee_effective_at_utc_ns=at,
    )
    return case[0], case[1].model_copy(update={"fees": fees}), *case[2:5], policy


def _capture(case: FamilyCase) -> DecisionContextV2:
    legacy_guard = case[5].guard
    assert legacy_guard is None or isinstance(legacy_guard, GuardFacts)
    return DecisionContextV2.capture(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=legacy_guard,
        expected_answer=evaluate(*case),
        release_sha256=_RELEASE,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )


def test_finite_codec_preserves_all_original_history_without_parsing_it() -> None:
    selected = _selection(D("0.0002"), D("0.0005"))
    row = PaperConfigRowOrigin(
        key="paper.fee.maker_rate",
        key_class="H",
        type_name="decimal",
        value_json=_OLD_VALUE,
        version=1,
        ts_utc_ns=0,
        actor_kind="HUMAN",
        actor_role=None,
        actor_episode_id=None,
        rationale="  original whitespace  ",
        evidence_refs=("original:one", "original:two"),
    )
    latest = replace(row, version=2, ts_utc_ns=3, value_json='"0.0002"')
    selected = replace(
        selected,
        maker_origin=replace(
            selected.maker_origin,
            source="CONFIG_ROW",
            history=(row, latest),
            selected_version=2,
            selected_history_index=1,
        ),
    )
    record = paper_fee_selection_record(selected)
    assert set(record) == {
        "book",
        "source_kind",
        "maker_rate",
        "taker_rate",
        "maker_origin",
        "taker_origin",
    }
    assert record["maker_rate"] == "0.0002"
    restored = paper_fee_selection_from_record(record)
    assert restored == selected
    assert restored is not selected
    assert restored.maker_origin.history[0].value_json == _OLD_VALUE
    assert restored.maker_origin.history[1].value_json == '"0.0002"'
    assert restored.maker_origin.history[0].rationale == "  original whitespace  "
    assert restored.maker_origin.history[0].evidence_refs == ("original:one", "original:two")
    assert paper_fee_selection_record(restored) == record
    model = paper_fee_model_record(selected, 7)
    assert set(model) == {"basis", "selection", "effective_at_utc_ns"}
    assert model["basis"] == "LOCAL_CONFIG_EFFECT"
    assert paper_fee_model_from_record(model) == (selected, 7)


@pytest.mark.parametrize("change", ["extra", "missing", "basis", "bool", "negative", "overflow"])
def test_finite_model_codec_refuses_unknown_members_and_invalid_effect(change: str) -> None:
    record = paper_fee_model_record(_selection(), 0)
    if change == "extra":
        record["source_is_current"] = True
    elif change == "missing":
        del record["selection"]
    elif change == "basis":
        record["basis"] = "EXCHANGE_OBSERVATION"
    else:
        record["effective_at_utc_ns"] = {"bool": True, "negative": -1, "overflow": 1 << 63}[change]
    with pytest.raises((TypeError, ValueError)):
        paper_fee_model_from_record(record)


def test_rate_one_is_valid_model_evidence_but_cannot_be_a_usable_fee_row() -> None:
    model = paper_fee_model_record(_selection(D(1), D(1)), 0)
    selected, at = paper_fee_model_from_record(model)
    assert selected.maker_rate == selected.taker_rate == 1
    assert at == 0
    original = _legacy_case()[1].fees[0]
    with pytest.raises(ValidationError):
        FeeRates(
            symbol=original.symbol,
            venue=original.venue,
            maker_rate=D(1),
            taker_rate=D(1),
            as_of_utc_ns=0,
        )


def test_policy_pair_is_explicit_and_cannot_mix_model_effect_with_observation_age() -> None:
    legacy = _legacy_case()[5]
    assert legacy.gate_policy is not None
    with pytest.raises(ValueError, match="selection and original effect together"):
        replace(legacy, paper_fee_selection=_selection())
    with pytest.raises(ValueError, match="selection and original effect together"):
        replace(legacy, paper_fee_effective_at_utc_ns=0)
    with pytest.raises(ValueError, match="observation-age policy"):
        replace(legacy, paper_fee_selection=_selection(), paper_fee_effective_at_utc_ns=0)


def test_pair_absent_none_age_stays_closed_without_a_default_or_model_fallback() -> None:
    case = _legacy_case()
    assert evaluate(*case).approval is not None
    assert case[5].gate_policy is not None
    absent = replace(case[5], gate_policy=replace(case[5].gate_policy, fee_max_age_ns=None))
    answer = evaluate(*case[:5], absent)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.CALC_FAILURE in answer.verdict.reason_codes
    assert answer.approval is None
    assert answer.protection_approval is None


@pytest.mark.parametrize("kind", ["entry", "protection"])
@pytest.mark.parametrize("at_now", [False, True])
def test_declared_local_model_uses_original_effect_without_an_invented_numeric_age(
    kind: str, at_now: bool
) -> None:
    at = _legacy_case(kind)[1].now_utc_ns if at_now else 0
    case = _model_case(kind=kind, at=at)
    answer = evaluate(*case)
    assert answer.verdict.decision in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
    assert (answer.approval if kind == "entry" else answer.protection_approval) is not None
    policy = case[5] if kind == "entry" else replace(case[5], reservation_id=None)
    assert verify_approval(*case[:5], policy, answer)


def test_nonzero_declared_model_rates_remain_real_math_operands() -> None:
    zero = _model_case()
    charged = _model_case(nonzero=True)
    answer = evaluate(*charged)
    assert answer.approval is not None
    assert verify_approval(*charged, answer)
    assert charged[5].policy_hash != zero[5].policy_hash
    zero_answer = evaluate(*zero)
    assert zero_answer.approval is not None
    assert answer.approval.quantity == zero_answer.approval.quantity
    assert answer.verdict.max_loss_fraction is not None
    assert zero_answer.verdict.max_loss_fraction is not None
    assert answer.verdict.max_loss_fraction > zero_answer.verdict.max_loss_fraction


@pytest.mark.parametrize("change", ["maker", "taker", "row-time", "future"])
def test_model_time_or_rate_mismatch_closes_evaluator_and_independent_verifier(
    change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = _model_case(nonzero=True)
    original = case[1].fees[0]
    updates: dict[str, object]
    if change == "future":
        at = case[1].now_utc_ns + 1
        case = _model_case(at=at, nonzero=True)
    else:
        changes: dict[str, dict[str, object]] = {
            "maker": {"maker_rate": D("0.0003")},
            "taker": {"taker_rate": D("0.0006")},
            "row-time": {"as_of_utc_ns": 1},
        }
        updates = changes[change]
        changed = original.model_copy(update=updates)
        case = case[0], case[1].model_copy(update={"fees": (changed, *case[1].fees[1:])}), *case[2:]
    answer = evaluate(*case)
    assert answer.approval is None
    assert answer.protection_approval is None
    assert RiskCode.CALC_FAILURE in answer.verdict.reason_codes

    def forged_accept(_run: object) -> bool:
        return True

    def forged_internal_verification(*_args: object, **_kwargs: object) -> bool:
        return True

    # Construct a compromised first-pass candidate by bypassing its gate and its internal
    # verifier callback. Restore both before calling the independently retained verifier.
    with monkeypatch.context() as broken:
        broken.setattr(risk_evaluate._GateRun, "model_fees_match", forged_accept)
        broken.setattr(risk_verify, "verify_approval", forged_internal_verification)
        forged = evaluate(*case)
    assert forged.approval is not None
    assert not verify_approval(*case, forged)


def test_model_rule_binds_the_whole_declared_fee_table_including_an_extra_key() -> None:
    case = _model_case()
    extra = FeeRates(
        symbol="ETHUSDT",
        venue=case[1].fees[0].venue,
        maker_rate=D(0),
        taker_rate=D("0.0005"),
        as_of_utc_ns=0,
    )
    changed = case[0], case[1].model_copy(update={"fees": (*case[1].fees, extra)}), *case[2:]
    answer = evaluate(*changed)
    assert answer.approval is None
    assert RiskCode.CALC_FAILURE in answer.verdict.reason_codes


def test_v2_replays_complete_model_policy_and_binds_original_metadata() -> None:
    case = _model_case(nonzero=True)
    context = _capture(case)
    answer = evaluate(*case)
    assert context.evaluation_policy() == case[5]
    assert context.payload.decision.policy.restore().paper_fee_selection is None
    assert context.payload.decision.policy.restore().policy_hash != case[5].policy_hash
    assert context.payload.paper_fee_model == paper_fee_model_record(
        cast("PaperFeeSelection", case[5].paper_fee_selection), 0
    )
    record = context.cited_record().to_json().encode("ascii")
    result = context.replay(
        expected_context_hash=context.context_hash,
        expected_release_sha256=_RELEASE,
        expected_record_bytes=record,
    )
    assert canonical_json(result.answer) == canonical_json(answer)

    document: dict[str, Any] = json.loads(context.to_bytes())
    document["payload"]["paper_fee_model"]["selection"]["maker_origin"]["registry_source"] += (
        " changed"
    )
    altered_hash = content_hash(document["payload"])
    document["context_hash"] = altered_hash
    changed = DecisionContextV2.from_bytes(
        canonical_bytes(document), expected_context_hash=altered_hash
    )
    # Re-sealing H2 cannot preserve the old expected answer's independently bound policy hash.
    with pytest.raises(ValueError, match="complete answer differs"):
        changed.cited_record()


def test_new_model_semantics_cannot_be_silently_replayed_positive_by_frozen_v1() -> None:
    case = _model_case()
    assert evaluate(*case).approval is not None
    legacy = DecisionContext.capture(
        *case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns
    )
    assert "paper_fee_model" not in json.loads(legacy.to_bytes())["payload"]["policy"]
    replayed = legacy.replay().answer
    assert replayed.verdict.decision is VerdictDecision.REJECTED
    assert replayed.approval is None
    assert replayed.protection_approval is None
    assert RiskCode.CALC_FAILURE in replayed.verdict.reason_codes


@pytest.mark.parametrize(
    ("kind", "policy_hash", "context_hash", "wire_hash", "wire_size"),
    [
        (
            "entry",
            "cff6afa372af8cc4787398c38a85e669a57a4602e43917086d8c855b2e790dc5",
            "3ac1e946db8cf904b8e0fc6f48144e8da07b835978ba8023a4b553906a329ae7",
            "caaf6d1dd3a67e583d1073a896d8550203fe2c91dc42261168f200de17421d65",
            22769,
        ),
        (
            "protection",
            "f5b1d9200208033f27e22af34b1d340bc019c0064a6f2bb7212ca3844291a4ad",
            "0f1899d0979e9c8f360669a84caa890470eec84f44bffc4017580e425ac00678",
            "e98e3560bf1254dc2ac54bb7dda546c6baaef007443be57e9c5c97459e36f5a6",
            21823,
        ),
    ],
)
def test_absent_model_preserves_historical_wire_and_current_approved_defaults(
    kind: str, policy_hash: str, context_hash: str, wire_hash: str, wire_size: int
) -> None:
    """Original b9cf capture is historical DATA; current approved defaults have new literals."""
    historical_wire = (_ABSENCE_FIXTURES / f"{kind}-historical-context-v2.json").read_bytes()
    historical = DecisionContextV2.from_bytes(historical_wire, expected_context_hash=context_hash)
    assert historical.context_hash == context_hash
    assert len(historical_wire) == wire_size
    assert sha256(historical_wire).hexdigest() == wire_hash
    assert historical.to_bytes() == historical_wire
    assert historical.payload.expected_answer.verdict.policy_hash == policy_hash
    assert historical.payload.paper_fee_model is None
    assert "paper_fee_model" not in json.loads(historical_wire)["payload"]

    current_policy, current_context, current_wire_hash, current_size, record_hash, record_body = (
        _CURRENT_ABSENCE[kind]
    )
    expected_wire = (_ABSENCE_FIXTURES / f"{kind}-current-context-v2.json").read_bytes()
    case = _legacy_case(kind)
    context = _capture(case)
    wire = context.to_bytes()
    assert case[5].policy_hash == current_policy
    assert context.context_hash == current_context
    assert len(wire) == current_size
    assert sha256(wire).hexdigest() == current_wire_hash
    assert wire == expected_wire
    restored = DecisionContextV2.from_bytes(expected_wire, expected_context_hash=current_context)
    assert restored.to_bytes() == expected_wire
    assert context.payload.paper_fee_model is None
    assert "paper_fee_model" not in json.loads(wire)["payload"]
    assert context.evaluation_policy() == case[5]
    expected_record = (_ABSENCE_FIXTURES / f"{kind}-current-record.json").read_bytes()
    assert sha256(expected_record).hexdigest() == record_hash
    record = context.cited_record()
    assert record.record_hash == record_body
    assert record.to_json().encode("ascii") == expected_record
    replayed = restored.replay(
        expected_context_hash=current_context,
        expected_release_sha256=_RELEASE,
        expected_record_bytes=expected_record,
    )
    assert replayed.answer == context.payload.expected_answer
    assert replayed.record.to_json().encode("ascii") == expected_record


def test_model_policy_hash_changes_for_effect_and_original_metadata() -> None:
    policy = _model_case()[5]
    selected = policy.paper_fee_selection
    assert selected is not None
    later = replace(policy, paper_fee_effective_at_utc_ns=1)
    changed = replace(
        policy,
        paper_fee_selection=replace(
            selected, maker_origin=replace(selected.maker_origin, registry_source="other original")
        ),
    )
    assert len({policy.policy_hash, later.policy_hash, changed.policy_hash}) == 3
