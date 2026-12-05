"""Paired original metadata codecs, without a financial approval or send claim.

The FIRE is produced by the original P10 function through the shared fixture.
The dispatch below is strictly decoded journal DATA for that exact intent; no
Risk answer, Guard envelope, venue call or durable publication is manufactured.
"""

from hashlib import sha256

import pytest

from tests.unit.plans.test_plan_fire_origin import _batch as pending_fire
from trader.store.repos.paper_risk import PaperRiskEvent, _canonical_plan_field
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import OrderKind, Side
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    client_id,
)
from trader_domain.exec_journal import DispatchRecord
from trader_domain.guard_wire import GateOrigin, WriteRequest, encode
from trader_domain.plan_fire import ORIGIN_V1, ORIGIN_V2, ORIGIN_V3, split_plan_origin
from trader_domain.plan_records import PendingPlanFire
from trader_domain.venue_models import VenueScope
from trader_domain.venues import venue_of


def _dispatch(batch: PendingPlanFire) -> DispatchRecord:
    intent = batch.intent
    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    placement_id = client_id(key, ClientIdRole.ENT, BookLetter.PAPER, intent.venue, 0)
    scope = VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue)
    raw = encode(
        WriteRequest(
            request_id="codec-primary-not-sent",
            venue=scope.venue_id,
            segment=scope.segment.value,
            endpoint_id="SYNTHETIC_ORDER_CREATE",
            params={"symbol": intent.symbol, "side": "BUY", "quantity": "1"},
            client_id=placement_id,
            intent_id=intent.intent_id,
            envelope=None,
        )
    )
    # Quantity, receipt and boot below are declared codec operands only. This
    # fixture never passes the record to a journal publisher, Risk or Guard.
    return DispatchRecord(
        key=key,
        scope=scope,
        instrument=intent.instrument_key,
        family=ContractFamily.CRYPTO_PERPETUAL,
        kind=OrderKind.ORDER,
        client_id=placement_id,
        canonical_request=raw,
        request_hash=sha256(raw).hexdigest(),
        side=Side.BUY,
        quantity=None,
        reduce_only=False,
        origin=GateOrigin.AI,
        trade_id=None,
        safety_exit=False,
        journal_source="DB",
        recv_window_ms=3000,
        horizon_local_ns=1,
        gate_request_sha256=sha256(raw).hexdigest(),
        tx2_boot_id="MODEL-not-issued",
        sign_ts_ms=None,
    )


def _origin(*, metadata: str | None, fire: bool) -> dict[str, object]:
    batch = pending_fire()
    result: dict[str, object] = {
        "format": ORIGIN_V2 if metadata is not None else ORIGIN_V1,
        "approval_json": "{}",
        "spec_json": "{}",
        "facts_json": "{}",
        "request_json": "{}",
        "record_json": canonical_bytes(_dispatch(batch).body()).decode("ascii"),
    }
    if metadata is not None:
        result["management_entry_json"] = metadata
    if fire:
        result["format"] = ORIGIN_V3
        result["pending_plan_fire_json"] = batch.canonical_bytes().decode("ascii")
    return result


@pytest.mark.parametrize(
    ("metadata", "code"),
    [
        ("[]", "PAPER_RISK_ORIGINAL_MANAGEMENT_ENTRY_REQUIRED"),
        ('"scalar"', "PAPER_RISK_ORIGINAL_MANAGEMENT_ENTRY_REQUIRED"),
        ("null", "PAPER_RISK_ORIGINAL_MANAGEMENT_ENTRY_REQUIRED"),
        ('{ "a":1}', "PAPER_RISK_CANONICAL_BYTES_REQUIRED"),
        ('{"b":2,"a":1}', "PAPER_RISK_CANONICAL_BYTES_REQUIRED"),
    ],
)
def test_fire_preserves_the_existing_management_metadata_guard(metadata: str, code: str) -> None:
    # The V2 origin consumer calls this exact guard before its original models.
    # V3 must not erase the field before the same strict input validation.
    with pytest.raises(ValueError, match=f"^{code}$"):
        _canonical_plan_field("management_entry_json", metadata)
    origin = _origin(metadata=metadata, fire=True)
    before = canonical_bytes(origin)
    with pytest.raises(ValueError, match=f"^{code}$"):
        PaperRiskEvent.financial_origin_projection(origin)
    assert canonical_bytes(origin) == before


@pytest.mark.parametrize("metadata", [None, '{"a":1,"b":2}'])
def test_fire_financial_view_preserves_full_original_bytes(metadata: str | None) -> None:
    original = _origin(metadata=metadata, fire=True)
    raw = canonical_bytes(original)
    digest = sha256(raw).hexdigest()
    legacy, pending = split_plan_origin(raw)
    legacy_document = loads_strict(legacy)
    assert isinstance(legacy_document, dict)
    if metadata is not None:
        assert legacy_document["management_entry_json"] == metadata
        _canonical_plan_field("management_entry_json", metadata)
    projected = PaperRiskEvent.financial_origin_projection(original)
    assert isinstance(projected, dict)
    assert set(projected) == {
        "format",
        "approval_json",
        "spec_json",
        "facts_json",
        "request_json",
        "record_json",
    }
    assert projected["format"] == ORIGIN_V1
    assert "management_entry_json" not in projected
    assert pending is not None
    assert pending.canonical_bytes().decode("ascii") == original["pending_plan_fire_json"]
    assert canonical_bytes(original) == raw
    assert sha256(canonical_bytes(original)).hexdigest() == digest


@pytest.mark.parametrize("metadata", [None, '{"a":1,"b":2}'])
def test_legacy_financial_projection_keeps_the_existing_view(metadata: str | None) -> None:
    original = _origin(metadata=metadata, fire=False)
    raw = canonical_bytes(original)
    assert PaperRiskEvent.financial_origin_projection(original) is original
    assert canonical_bytes(original) == raw
    assert split_plan_origin(raw) == (raw, None)
