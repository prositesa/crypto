"""D6: a literal complete approved R10 RiskCheckRecord, independently SHA-pinned.

The fixture editions are v1, v2 and v3, engine p4-r10, at the literal times below.
The legacy v1 bytes remain pinned and readable. Edition v2 changes only the
open-position utilization report to RK-S4b instrument counts (H2): one new
symbol uses one of six slots, regardless of its 0.001 order quantity. It uses
the existing check-record format, which has no persisted-context schema field.
Edition v3 records the approved 10-position/50-leverage limit defaults and current
per-venue guard policy; unchanged sample economics remain approved at 1x.
This is a standalone record golden and typed readback, not the separate D7
reconstruction of inputs, pre-state, policy and DerivedInputs from storage.
No expected record or expected hash is generated during the test.
"""

import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Final

import pytest

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.gate_support import approved_case
from trader_domain.risk_book import ScopeKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_records import RiskCheckRecord
from trader_domain.risk_verdict import RiskVerdict, VerdictDecision, check_record

LEGACY_FIXTURE: Final = (
    Path(__file__).resolve().parents[2] / "fixtures/risk/r10-approved-check-v1.json"
)
FIXTURE: Final = Path(__file__).resolve().parents[2] / "fixtures/risk/r10-approved-check-v2.json"
CURRENT_FIXTURE: Final = (
    Path(__file__).resolve().parents[2] / "fixtures/risk/r10-approved-check-v3.json"
)
EVALUATION_UTC_NS: Final = 1_791_619_201_000_000_000
RECORD_UTC_NS: Final = 1_791_619_201_000_000_123
PREVIOUS_HASH: Final = "0000000000000000000000000000000000000000000000000000000000000000"
ENGINE_VERSION: Final = "p4-r10"
LEGACY_FILE_SHA256: Final = "34ed528f803e08d1fd8a6e9f12e24bdcb2d567d35dcfda3dd8c65a80b0aa89cc"
FILE_SHA256: Final = "46e57203392f854ee0a9fecec241f3a376ab040d15500190f4803d39581634ec"
LEGACY_BODY_SHA256: Final = "ef77487eaaf090086a6c84c8b73aa83dbd24f47130cbd475152637b07f1ba011"
BODY_SHA256: Final = "0a0fc932e75c7e5adedd2993f593bcae22397a0efa8b5ab4c908a961da264e9d"
POLICY_HASH: Final = "b7f2da7cf5a6d25b7389c977f6573b82df97ede0978a31c24c3d1e26bad6853c"
CURRENT_FILE_SHA256: Final = "c0aec070f4b19fc2bec1d0406b063f7d797926f21b848e74407aae2cd3f8ecfd"
CURRENT_BODY_SHA256: Final = "7a23adf6d0f698eefd80381d3a66302b908fb2a1ab05f0e89e1070f41cd6a916"
CURRENT_POLICY_HASH: Final = "2c11fc6ebe5815e00e56a76ac97b0f170366e0b92c2cdeba965c9ac4fd13c80c"
DERIVED_HASH: Final = "36709db7a9d468e2cc233a6239497344c68ec5bd6d19bb3bbfe6ec0dadb9ce22"
INPUTS_HASH: Final = "2caa842c1222a61c3f0fd1fa8d00e54a84876b30a518616be6edddb157617754"


@pytest.mark.parametrize(
    ("fixture", "file_hash", "body_hash", "file_size"),
    [
        (LEGACY_FIXTURE, LEGACY_FILE_SHA256, LEGACY_BODY_SHA256, 4015),
        (FIXTURE, FILE_SHA256, BODY_SHA256, 4007),
        (CURRENT_FIXTURE, CURRENT_FILE_SHA256, CURRENT_BODY_SHA256, 4008),
    ],
    ids=("v1-legacy-quantity-report", "v2-distinct-instrument-count", "v3-approved-limits"),
)
def test_literal_golden_has_independently_pinned_file_and_record_body_hashes(
    fixture: Path, file_hash: str, body_hash: str, file_size: int
) -> None:
    raw = fixture.read_bytes()
    assert raw.isascii()
    assert len(raw) == file_size
    assert hashlib.sha256(raw).hexdigest() == file_hash
    # Stdlib JSON over the literal's already-plain values is independent of the
    # production canonical encoder. Record hash excludes its own record_hash.
    body = json.loads(raw)
    assert body.pop("record_hash") == body_hash
    encoded = json.dumps(
        body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")
    assert hashlib.sha256(encoded).hexdigest() == body_hash


def test_current_complete_approved_check_record_matches_every_literal_golden_byte() -> None:
    case = entry_case()
    assert case[1].now_utc_ns == EVALUATION_UTC_NS
    assert case[5].engine_version == ENGINE_VERSION
    answer = approved_case(case)  # actual gates, evaluator and independent verifier
    (count_use,) = (
        row
        for row in answer.verdict.utilization
        if row.code is RiskCode.LIMIT_OPEN_POSITIONS and row.binding_scope is ScopeKind.VENUE
    )
    assert count_use.limit == Decimal(10)
    assert count_use.used == Decimal(1)
    assert count_use.headroom_after == Decimal(9)
    assert answer.verdict.policy_hash == CURRENT_POLICY_HASH
    assert answer.verdict.derived_hash == DERIVED_HASH
    assert answer.verdict.inputs_hash == INPUTS_HASH
    actual = check_record(case[0], answer.verdict, prev_hash=PREVIOUS_HASH, at_utc_ns=RECORD_UTC_NS)
    assert actual.record_hash == CURRENT_BODY_SHA256
    assert actual.to_json().encode("ascii") == CURRENT_FIXTURE.read_bytes()


@pytest.mark.parametrize(
    ("fixture", "body_hash", "policy_hash"),
    [
        (LEGACY_FIXTURE, LEGACY_BODY_SHA256, POLICY_HASH),
        (FIXTURE, BODY_SHA256, POLICY_HASH),
        (CURRENT_FIXTURE, CURRENT_BODY_SHA256, CURRENT_POLICY_HASH),
    ],
    ids=("v1-legacy-quantity-report", "v2-distinct-instrument-count", "v3-approved-limits"),
)
def test_standalone_golden_reads_back_as_a_full_typed_intent_and_verdict(
    fixture: Path, body_hash: str, policy_hash: str
) -> None:
    raw = fixture.read_bytes()
    record = RiskCheckRecord.from_json(raw)
    assert record.to_json().encode("ascii") == raw
    assert record.record_hash == body_hash
    assert record.at_utc_ns == RECORD_UTC_NS
    assert record.prev_hash == PREVIOUS_HASH
    intent = TradeIntent.model_validate(record.intent)
    verdict = RiskVerdict.from_record(record.verdict)
    assert intent.intent_id == record.intent_id
    assert verdict.intent_id == record.intent_id
    assert verdict.decision is VerdictDecision.APPROVED
    assert verdict.engine_version == ENGINE_VERSION
    assert verdict.policy_hash == policy_hash
    assert verdict.derived_hash == DERIVED_HASH
    assert verdict.inputs_hash == INPUTS_HASH
    assert verdict.gates is not None
    assert verdict.gates.open
    rebuilt = check_record(intent, verdict, prev_hash=record.prev_hash, at_utc_ns=record.at_utc_ns)
    assert rebuilt.record_hash == body_hash
    assert rebuilt.to_json().encode("ascii") == raw
