"""Accepted finance stores the original decision instrument, without legacy renewal."""

from dataclasses import replace

from pydantic import TypeAdapter

from tests.unit.lab.test_reference_finance import finance_case, runner
from trader_domain.canonical_json import loads_strict
from trader_domain.replay_events import event_order_key
from trader_lab.finance import AcceptedRiskOriginal
from trader_lab.job import decode_recorded_wire, recorded_wire
from trader_lab.runner import AddressedCase


def test_financial_acceptance_retains_original_selected_instrument_for_later_closure() -> None:
    job, event, operands, finance = finance_case()
    result = runner(job, operands, finance).replay(
        ((event,),), (AddressedCase(event_order_key(event), operands),)
    )
    for snapshot in result.financial:
        (source,) = snapshot.accepted
        assert source.instrument == operands.inputs.instruments[0]
        assert source.instrument is not None
        assert source.instrument.key == source.intent.instrument_key
        wire = recorded_wire(TypeAdapter(AcceptedRiskOriginal), source)
        assert decode_recorded_wire(TypeAdapter(AcceptedRiskOriginal), wire) == source


def test_legacy_accepted_source_omits_missing_instrument_without_inventing_a_spec() -> None:
    job, event, operands, finance = finance_case()
    result = runner(job, operands, finance).replay(
        ((event,),), (AddressedCase(event_order_key(event), operands),)
    )
    original = result.financial[0].accepted[0]
    legacy = replace(original, instrument=None)
    wire = recorded_wire(TypeAdapter(AcceptedRiskOriginal), legacy)
    record = loads_strict(wire.encode("utf-8"))
    assert isinstance(record, dict)
    assert "instrument" not in record
    assert decode_recorded_wire(TypeAdapter(AcceptedRiskOriginal), wire) == legacy
