"""Original operand grammars without a captured decision or an expected answer.

Existing risk fixtures supply calculation DATA, including explicitly synthetic fee
origins and native-paper component sources. No runtime admission or decision is claimed.
"""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.test_paper_fee_model import _model_case as configured_fee_case
from tests.unit.risk.test_paper_native_inputs import paper_native_case
from tests.unit.risk.test_settlement import LIMITS
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_ceilings import PaperNativeGuardFacts, native_guard_record
from trader_domain.risk_replay import (
    decode_derived_inputs,
    decode_evaluation_policy,
    encode_derived_inputs,
    encode_evaluation_policy,
)

D = Decimal


def operands() -> FamilyCase:
    specs = tuple(family_spec(coin, ContractFamily.CRYPTO_PERPETUAL) for coin in ("BTC", "ETH"))
    return family_case(specs[0], price=D(100), extra_specs=specs[1:], prices={"ETH": D(100)})


def test_legacy_policy_round_trip_retains_original_fields_and_unknown_extensions() -> None:
    original = operands()[5]
    restored = decode_evaluation_policy(encode_evaluation_policy(original))
    assert restored == original
    assert restored.paper_fee_selection is None
    assert restored.paper_fee_effective_at_utc_ns is None
    assert restored.settlement_limits is None
    assert restored.settlement_total_loss_fraction is None


def test_configured_fee_and_settlement_operands_survive_without_a_decision() -> None:
    original = replace(
        configured_fee_case(at=113, nonzero=True)[5],
        settlement_limits=LIMITS,
        settlement_total_loss_fraction=D("0.07"),
    )
    wire = encode_evaluation_policy(original)
    restored = decode_evaluation_policy(wire)
    assert restored == original
    assert restored.paper_fee_selection == original.paper_fee_selection
    assert restored.paper_fee_effective_at_utc_ns == 113
    assert restored.settlement_limits == LIMITS
    assert restored.settlement_total_loss_fraction == D("0.07")
    assert encode_evaluation_policy(restored) == wire


def test_native_guard_uses_the_original_native_record_codec() -> None:
    original = paper_native_case()[5]
    assert isinstance(original.guard, PaperNativeGuardFacts)
    wire = encode_evaluation_policy(original)
    restored = decode_evaluation_policy(wire)
    assert isinstance(restored.guard, PaperNativeGuardFacts)
    assert native_guard_record(restored.guard) == native_guard_record(original.guard)
    assert restored.guard_origin == original.guard_origin
    assert restored.paper_fee_selection == original.paper_fee_selection
    assert restored.paper_fee_effective_at_utc_ns == original.paper_fee_effective_at_utc_ns
    assert restored.settlement_limits == original.settlement_limits
    assert restored.settlement_total_loss_fraction == original.settlement_total_loss_fraction
    assert encode_evaluation_policy(restored) == wire


def test_derived_tuple_keyed_maps_and_complete_original_statistics_round_trip() -> None:
    original = operands()[4]
    assert original.cvar_model.matrix.values
    assert ("BTC", PositionDirection.LONG) in original.stress_moves
    wire = encode_derived_inputs(original)
    restored = decode_derived_inputs(wire)
    assert restored.instruments == original.instruments
    assert restored.cvar_model.scenarios == original.cvar_model.scenarios
    assert restored.cvar_model.matrix.values == original.cvar_model.matrix.values
    assert restored.cvar_model.matrix.groups == original.cvar_model.matrix.groups
    assert restored.cvar_model.method == original.cvar_model.method
    assert restored.scenario_set_hash == original.scenario_set_hash
    assert restored.stress_moves == original.stress_moves
    assert encode_derived_inputs(restored) == wire


@pytest.mark.parametrize(
    "field",
    [
        "paper_fee_model",
        "settlement_limits",
        "settlement_total_loss_fraction",
        "native_guard_record",
    ],
)
def test_external_policy_unknowns_must_be_explicit_instead_of_defaulted(field: str) -> None:
    source = loads_strict(encode_evaluation_policy(operands()[5]))
    assert isinstance(source, dict)
    del source[field]
    with pytest.raises(ValidationError, match=field):
        decode_evaluation_policy(canonical_bytes(source))


@pytest.mark.parametrize("decoder", [decode_evaluation_policy, decode_derived_inputs])
@pytest.mark.parametrize(
    "wire",
    [b'{"duplicate":0,"duplicate":1}', b'{"number":0.5}', b"[]", b'{"unexpected":null}'],
)
def test_external_operand_wire_retains_strict_json_and_original_record_validation(
    decoder: Callable[[bytes], object], wire: bytes
) -> None:
    with pytest.raises((CanonicalJsonError, ValidationError)):
        decoder(wire)


def test_external_derived_rows_cannot_repeat_a_tuple_mapping_key() -> None:
    source = loads_strict(encode_derived_inputs(operands()[4]))
    assert isinstance(source, dict)
    stress = source["stress"]
    assert isinstance(stress, list)
    stress.append(stress[0])
    with pytest.raises(ValidationError, match="stress rows repeat a coin and side"):
        decode_derived_inputs(canonical_bytes(source))
