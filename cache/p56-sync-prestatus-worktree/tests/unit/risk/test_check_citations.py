"""Optional audit citations bind supplied values without inventing provenance authority."""

import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Final

import pytest
from pydantic import ValidationError

from tests.unit.risk.support import make_intent, make_verdict
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_records import (
    GENESIS_HASH,
    RecordIntegrityError,
    RiskCheckRecord,
    verify_chain,
)
from trader_domain.risk_verdict import RiskVerdict, VerdictDecision, check_record

_FIXTURE: Final = Path(__file__).resolve().parents[2] / "fixtures/risk/r10-approved-check-v1.json"
_FILE_SHA256: Final = "34ed528f803e08d1fd8a6e9f12e24bdcb2d567d35dcfda3dd8c65a80b0aa89cc"
_BODY_SHA256: Final = "ef77487eaaf090086a6c84c8b73aa83dbd24f47130cbd475152637b07f1ba011"
_HASH_FIELDS: Final = (
    "ceiling_set_sha256",
    "guard_facts_sha256",
    "decision_context_sha256",
)
_CITATIONS: Final = (*_HASH_FIELDS, "facts_seq")


def _legacy() -> RiskCheckRecord:
    return RiskCheckRecord.from_json(_FIXTURE.read_bytes())


def _inputs() -> tuple[TradeIntent, RiskVerdict]:
    record = _legacy()
    return TradeIntent.model_validate(record.intent), RiskVerdict.from_record(record.verdict)


def _cited(*, prev_hash: str = GENESIS_HASH) -> RiskCheckRecord:
    intent, verdict = _inputs()
    return check_record(
        intent,
        verdict,
        prev_hash=prev_hash,
        at_utc_ns=_legacy().at_utc_ns,
        ceiling_set_sha256="a" * 64,
        guard_facts_sha256="b" * 64,
        facts_seq=7,
        decision_context_sha256="c" * 64,
    )


def test_explicit_none_preserves_every_literal_legacy_byte_and_both_hashes() -> None:
    raw = _FIXTURE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == _FILE_SHA256
    legacy = _legacy()
    intent, verdict = _inputs()
    assert verdict.policy_hash is not None
    assert verdict.derived_hash is not None
    record = check_record(
        intent,
        verdict,
        prev_hash=legacy.prev_hash,
        at_utc_ns=legacy.at_utc_ns,
        ceiling_set_sha256=None,
        guard_facts_sha256=None,
        facts_seq=None,
        decision_context_sha256=None,
    )
    assert record.record_hash == _BODY_SHA256
    assert record.to_json().encode("ascii") == raw
    assert record == legacy
    for field in _CITATIONS:
        assert getattr(record, field) is None
        assert field not in record.model_dump()
        assert field not in record.body()


def test_null_citations_read_as_absent_without_changing_a_legacy_seal() -> None:
    raw = json.loads(_FIXTURE.read_bytes())
    raw.update(dict.fromkeys(_CITATIONS))
    record = RiskCheckRecord.from_json(json.dumps(raw))
    assert record.record_hash == _BODY_SHA256
    assert record.to_json().encode("ascii") == _FIXTURE.read_bytes()


@pytest.mark.parametrize("field", _CITATIONS)
def test_each_citation_is_independent_and_zero_sequence_is_retained(field: str) -> None:
    intent, verdict = _inputs()
    record = check_record(
        intent,
        verdict,
        prev_hash=GENESIS_HASH,
        at_utc_ns=_legacy().at_utc_ns,
        ceiling_set_sha256="a" * 64 if field == "ceiling_set_sha256" else None,
        guard_facts_sha256="b" * 64 if field == "guard_facts_sha256" else None,
        facts_seq=0 if field == "facts_seq" else None,
        decision_context_sha256="c" * 64 if field == "decision_context_sha256" else None,
    )
    assert set(record.body()) - set(_legacy().body()) == {field}
    assert record.intent == _legacy().intent
    assert record.verdict == _legacy().verdict
    assert RiskCheckRecord.from_json(record.to_json()) == record
    for absent in set(_CITATIONS) - {field}:
        assert getattr(record, absent) is None
    if field == "facts_seq":
        assert record.body()[field] == 0


def test_all_explicit_values_roundtrip_and_are_bound_by_an_independent_body_hash() -> None:
    record = _cited()
    body = json.loads(record.to_json())
    seal = body.pop("record_hash")
    assert body["ceiling_set_sha256"] == "a" * 64
    assert body["guard_facts_sha256"] == "b" * 64
    assert body["facts_seq"] == 7
    assert body["decision_context_sha256"] == "c" * 64
    independent_bytes = json.dumps(
        body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")
    assert hashlib.sha256(independent_bytes).hexdigest() == seal
    assert seal != _BODY_SHA256
    assert RiskCheckRecord.from_json(record.to_json()) == record
    assert record.verdict == _legacy().verdict  # citations do not rewrite the judged verdict


@pytest.mark.parametrize("field", _CITATIONS)
@pytest.mark.parametrize("operation", ["change", "remove", "null"])
def test_changing_or_removing_any_citation_breaks_the_existing_seal(
    field: str, operation: str
) -> None:
    record = _cited()
    raw = json.loads(record.to_json())
    if operation == "change":
        raw[field] = 8 if field == "facts_seq" else "d" * 64
    elif operation == "remove":
        raw.pop(field)
    else:
        raw[field] = None
    with pytest.raises(RecordIntegrityError):
        RiskCheckRecord.from_json(json.dumps(raw))
    record.verify()


@pytest.mark.parametrize("field", _HASH_FIELDS)
@pytest.mark.parametrize(
    "bad", ["a" * 63, "a" * 65, "A" * 64, "g" * 64, " " + "a" * 64, b"a" * 64, 1, True]
)
def test_each_hash_citation_rejects_wrong_syntax_and_coercible_types(
    field: str, bad: object
) -> None:
    raw = _legacy().body()
    with pytest.raises(ValidationError):
        RiskCheckRecord.model_validate({**raw, field: bad})


@pytest.mark.parametrize("bad", [True, False, -1, 1.0, "1", Decimal(1)])
def test_facts_sequence_requires_nonnegative_strict_integer(bad: object) -> None:
    with pytest.raises(ValidationError):
        RiskCheckRecord.model_validate({**_legacy().body(), "facts_seq": bad})


@pytest.mark.parametrize("sequence", [0, 2**80])
def test_sequence_has_no_invented_upper_bound_or_pair_requirement(sequence: int) -> None:
    intent, verdict = _inputs()
    record = check_record(
        intent,
        verdict,
        prev_hash=GENESIS_HASH,
        at_utc_ns=_legacy().at_utc_ns,
        facts_seq=sequence,
    )
    assert record.facts_seq == sequence
    assert type(record.facts_seq) is int
    assert set(record.body()) - set(_legacy().body()) == {"facts_seq"}
    assert RiskCheckRecord.from_json(record.to_json()).facts_seq == sequence


def test_helper_refuses_bad_explicit_values_without_normalizing_them() -> None:
    intent, verdict = _inputs()
    with pytest.raises(ValidationError):
        check_record(
            intent, verdict, prev_hash=GENESIS_HASH, at_utc_ns=0, guard_facts_sha256="A" * 64
        )
    with pytest.raises(ValidationError):
        check_record(intent, verdict, prev_hash=GENESIS_HASH, at_utc_ns=0, facts_seq=True)


def test_wire_hash_can_be_cited_while_a_malformed_raw_sequence_is_unciteable() -> None:
    raw_source = b'{"facts_seq":"not-an-integer","source":"fixture"}'
    digest = hashlib.sha256(raw_source).hexdigest()
    intent, verdict = _inputs()
    record = check_record(
        intent,
        verdict,
        prev_hash=GENESIS_HASH,
        at_utc_ns=_legacy().at_utc_ns,
        guard_facts_sha256=digest,
    )
    assert record.guard_facts_sha256 == digest
    assert record.facts_seq is None
    assert set(record.body()) - set(_legacy().body()) == {"guard_facts_sha256"}
    record.verify()  # seal integrity alone does not authenticate the source or authorize entry


def test_rejected_verdict_does_not_implicitly_supply_new_citations() -> None:
    intent = make_intent()
    verdict = make_verdict(
        decision=VerdictDecision.REJECTED,
        reason_codes=(RiskCode.NO_STOP,),
        approved_quantity=None,
        approved_notional_usd=None,
        approved_notional_fraction=None,
        effective_leverage=None,
        margin_type=None,
        margin_asset=None,
        valid_until_utc_ns=None,
        reservation_id=None,
        policy_hash="a" * 64,
    )
    record = check_record(intent, verdict, prev_hash=GENESIS_HASH, at_utc_ns=0)
    assert verdict.policy_hash is not None
    assert verdict.inputs_hash
    assert verdict.derived_hash is not None
    assert not set(_CITATIONS) & set(record.body())
    assert RiskVerdict.from_record(record.verdict).decision is VerdictDecision.REJECTED
    record.verify()


def test_cited_record_extends_a_legacy_chain_without_rewriting_the_prior_record() -> None:
    prior = _legacy()
    before = prior.to_json()
    cited = _cited(prev_hash=prior.record_hash)
    verify_chain((prior, cited))
    assert prior.to_json() == before
    assert prior.to_json().encode("ascii") == _FIXTURE.read_bytes()
