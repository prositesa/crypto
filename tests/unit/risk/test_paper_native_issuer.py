"""Closed native PAPER inputs; these controls grant no installed issuer authority."""

from dataclasses import replace
from hashlib import sha256

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.risk.test_memory_store import _case, _repo
from tests.unit.risk.test_paper_native_context import anchors, native_context, paper_native_case
from tests.unit.risk.test_paper_native_inputs import native_source
from trader.risk.cash import opening_cash_requirement_from_context
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import encode_paper_root
from trader.store.repos.paper_risk import PaperRiskEvent
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.paper_financial import encode_financial, native_paper_projection
from trader_domain.risk_ceilings import (
    native_guard_from_record,
    native_guard_record,
    native_paper_guard_facts,
)
from trader_domain.risk_inputs import NativePaperSourceV2, RiskInputs
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger


def _source() -> NativePaperSourceV2:
    economic = native_source()
    ledger = native_paper_projection(economic).reservation_ledger
    raw = canonical_bytes(loads_strict(TypeAdapter(ReservationLedger).dump_json(ledger)))
    return NativePaperSourceV2(
        version=2,
        economic_source=economic,
        economic_event_id="a" * 64,
        economic_audit_sequence=1,
        risk_publication_id="b" * 64,
        risk_revision=0,
        risk_audit_head="0" * 64,
        risk_ledger_json=raw.decode("ascii"),
    )


def test_combined_source_preserves_economic_bytes_money_time_and_original_guard() -> None:
    source = _source()
    old = native_paper_projection(source.economic_source)
    combined = native_paper_projection(source)
    assert encode_financial(combined.cut) == encode_financial(old.cut)
    assert combined.cut.inputs.utc_ns == old.cut.inputs.utc_ns
    assert combined.reference_equity == old.reference_equity
    assert combined.reservation_ledger == old.reservation_ledger
    for actual, original in zip(combined.accounts, old.accounts, strict=True):
        assert actual.model_copy(update={"source_sha256": original.source_sha256}) == original
        assert actual.source_sha256 == source.sha256
    old_guard = native_paper_guard_facts(source.economic_source, None)
    guard = native_paper_guard_facts(source, None)
    assert guard.headroom_total_usd == old_guard.headroom_total_usd
    assert guard.headroom_fast_total_usd == old_guard.headroom_fast_total_usd
    assert guard.as_of_ns == old_guard.as_of_ns
    assert native_guard_record(old_guard)["version"] == 1
    record = native_guard_record(guard)
    assert record["version"] == 2
    assert native_guard_record(native_guard_from_record(record)) == record
    assert NativePaperSourceV2.model_validate_json(source.model_dump_json(), strict=True) == source


@pytest.mark.parametrize("changed", [True, "2", 1, 3])
def test_combined_source_refuses_nonliteral_version(changed: object) -> None:
    body = _source().model_dump()
    body["version"] = changed
    with pytest.raises(ValidationError):
        NativePaperSourceV2.model_validate(body, strict=True)


def test_combined_source_refuses_normalized_or_foreign_original_ledger() -> None:
    source = _source()
    body = source.model_dump()
    body["risk_ledger_json"] = source.risk_ledger_json + " "
    with pytest.raises(ValidationError):
        NativePaperSourceV2.model_validate(body, strict=True)
    ledger = replace(source.reservation_ledger, book=RiskBook.LIVE)
    body["risk_ledger_json"] = canonical_bytes(
        loads_strict(TypeAdapter(ReservationLedger).dump_json(ledger))
    ).decode("ascii")
    with pytest.raises(ValidationError):
        NativePaperSourceV2.model_validate(body, strict=True)


def test_native_paper_root_does_not_adopt_original_memory_owner() -> None:
    repository = _repo(_case())
    original = repository._capture_root()
    with pytest.raises(InvalidCommit):
        encode_paper_root(original)
    assert repository._capture_root() is original


def test_combined_event_rejects_unknown_effects_and_changed_risk_bytes() -> None:
    raw = canonical_bytes({"public": "DATA"})
    event = PaperRiskEvent(
        format="trader.paper-risk-publication.v1",
        operation="GENESIS",
        parent_publication_id=None,
        policy_sha256="a" * 64,
        economic_event_id="b" * 64,
        economic_audit_sequence=1,
        economic_cut_sha256="c" * 64,
        risk_codec="ROOT",
        risk_json=raw.decode("ascii"),
        risk_payload_sha256=sha256(raw).hexdigest(),
        risk_audit_sequences=(),
        dispatch_previous_sha256=None,
        dispatch_json=None,
        effects={},
    )
    assert PaperRiskEvent.from_bytes(event.to_bytes()) == event
    changed = event.model_dump()
    changed["risk_json"] = '{"public":"CHANGED"}'
    with pytest.raises(ValidationError):
        PaperRiskEvent.model_validate(changed, strict=True)
    event.effects["unexpected"] = "DATA"
    with pytest.raises(ValidationError):
        event.to_bytes()


def test_coincident_roots_replay_original_entry_and_cash_math_without_revaluation() -> None:
    source = _source()
    original_case = paper_native_case(source.economic_source)
    projection = native_paper_projection(source)
    inputs = original_case[1].model_copy(
        update={"native_paper": source, "accounts": projection.accounts}
    )
    inputs = RiskInputs.model_validate_json(inputs.model_dump_json(), strict=True)
    policy = replace(original_case[5], guard=native_paper_guard_facts(source, None))
    combined_case = (*original_case[:1], inputs, *original_case[2:5], policy)
    original = native_context(original_case)
    combined = native_context(combined_case)
    old_cash = opening_cash_requirement_from_context(original.to_bytes(), **anchors(original))
    new_cash = opening_cash_requirement_from_context(combined.to_bytes(), **anchors(combined))
    assert new_cash.reservation_spec == old_cash.reservation_spec
    assert new_cash.paying_pool == old_cash.paying_pool
    assert new_cash.native_amount == old_cash.native_amount
    assert new_cash.e_usd == old_cash.e_usd
    assert new_cash.v_usd == old_cash.v_usd
    assert new_cash.collateral_usd_price == old_cash.collateral_usd_price
    assert combined.context_hash != original.context_hash
    assert combined.payload.native_paper == source
    assert (
        combined.payload.decision.inputs.now_utc_ns == original.payload.decision.inputs.now_utc_ns
    )
