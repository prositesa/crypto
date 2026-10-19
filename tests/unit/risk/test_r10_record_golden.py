"""D6: a literal complete approved R10 RiskCheckRecord, independently SHA-pinned.

The fixture edition is v1, engine p4-r10, at the literal times below. It uses
the existing check-record format, which has no persisted-context schema field.
This is a standalone record golden and typed readback, not the separate D7
reconstruction of inputs, pre-state, policy and DerivedInputs from storage.
No expected record or expected hash is generated during the test.
"""

import hashlib
import json
from pathlib import Path
from typing import Final

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.gate_support import approved_case
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_records import RiskCheckRecord
from trader_domain.risk_verdict import RiskVerdict, VerdictDecision, check_record

FIXTURE: Final = Path(__file__).resolve().parents[2] / "fixtures/risk/r10-approved-check-v1.json"
EVALUATION_UTC_NS: Final = 1_791_619_201_000_000_000
RECORD_UTC_NS: Final = 1_791_619_201_000_000_123
PREVIOUS_HASH: Final = "0000000000000000000000000000000000000000000000000000000000000000"
ENGINE_VERSION: Final = "p4-r10"
FILE_SHA256: Final = "34ed528f803e08d1fd8a6e9f12e24bdcb2d567d35dcfda3dd8c65a80b0aa89cc"
BODY_SHA256: Final = "ef77487eaaf090086a6c84c8b73aa83dbd24f47130cbd475152637b07f1ba011"
POLICY_HASH: Final = "b7f2da7cf5a6d25b7389c977f6573b82df97ede0978a31c24c3d1e26bad6853c"
DERIVED_HASH: Final = "36709db7a9d468e2cc233a6239497344c68ec5bd6d19bb3bbfe6ec0dadb9ce22"
INPUTS_HASH: Final = "2caa842c1222a61c3f0fd1fa8d00e54a84876b30a518616be6edddb157617754"


def test_literal_golden_has_independently_pinned_file_and_record_body_hashes() -> None:
    raw = FIXTURE.read_bytes()
    assert raw.isascii()
    assert len(raw) == 4015
    assert hashlib.sha256(raw).hexdigest() == FILE_SHA256
    # Stdlib JSON over the literal's already-plain values is independent of the
    # production canonical encoder. Record hash excludes its own record_hash.
    body = json.loads(raw)
    assert body.pop("record_hash") == BODY_SHA256
    encoded = json.dumps(
        body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")
    assert hashlib.sha256(encoded).hexdigest() == BODY_SHA256


def test_current_complete_approved_check_record_matches_every_literal_golden_byte() -> None:
    case = entry_case()
    assert case[1].now_utc_ns == EVALUATION_UTC_NS
    assert case[5].engine_version == ENGINE_VERSION
    answer = approved_case(case)  # actual gates, evaluator and independent verifier
    assert answer.verdict.policy_hash == POLICY_HASH
    assert answer.verdict.derived_hash == DERIVED_HASH
    assert answer.verdict.inputs_hash == INPUTS_HASH
    actual = check_record(case[0], answer.verdict, prev_hash=PREVIOUS_HASH, at_utc_ns=RECORD_UTC_NS)
    assert actual.record_hash == BODY_SHA256
    assert actual.to_json().encode("ascii") == FIXTURE.read_bytes()


def test_standalone_golden_reads_back_as_a_full_typed_intent_and_verdict() -> None:
    raw = FIXTURE.read_bytes()
    record = RiskCheckRecord.from_json(raw)
    assert record.to_json().encode("ascii") == raw
    assert record.record_hash == BODY_SHA256
    assert record.at_utc_ns == RECORD_UTC_NS
    assert record.prev_hash == PREVIOUS_HASH
    intent = TradeIntent.model_validate(record.intent)
    verdict = RiskVerdict.from_record(record.verdict)
    assert intent.intent_id == record.intent_id
    assert verdict.intent_id == record.intent_id
    assert verdict.decision is VerdictDecision.APPROVED
    assert verdict.engine_version == ENGINE_VERSION
    assert verdict.policy_hash == POLICY_HASH
    assert verdict.derived_hash == DERIVED_HASH
    assert verdict.inputs_hash == INPUTS_HASH
    assert verdict.gates is not None
    assert verdict.gates.open
    rebuilt = check_record(intent, verdict, prev_hash=record.prev_hash, at_utc_ns=record.at_utc_ns)
    assert rebuilt.record_hash == BODY_SHA256
    assert rebuilt.to_json().encode("ascii") == raw
