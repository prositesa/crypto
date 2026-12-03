"""Original PAPER guard DATA keeps typed native and legacy wire with frozen maps.

Registry labels here are publication DATA, never an attestation or grant. The
original producer computes every financial/status fact; this module changes no
budget, snapshot, authority decision, or codec policy.
"""

import json
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, Any, cast

import pytest
from pydantic import TypeAdapter, ValidationError, WrapSerializer

from tests.unit.risk.test_ceilings import BINANCE, NOW, _ceiling, _paper, _position, _steps, _venue
from trader_domain.canonical_json import canonical_bytes
from trader_domain.guard_wire import (
    AuthorityKind,
    AuthoritySide,
    GuardFacts,
    RegisteredAuthority,
    VenueGuardFacts,
    decode,
    encode,
    frozen_mapping_wire,
)
from trader_domain.native_wire import decode_native_wire, native_wire
from trader_domain.risk_ceilings import paper_guard_facts

if TYPE_CHECKING:
    from trader_domain.venues import VenueId


def registry_data() -> RegisteredAuthority:
    return RegisteredAuthority(
        kind=AuthorityKind.PLAN,
        symbols=("BTCUSDT",),
        families=(),
        excluded_symbols=(),
        exclude_venues=(),
        sides=(AuthoritySide.LONG,),
        size_factor=Decimal("0.5"),
        valid_until_utc_ns=NOW + 1,
    )


def produced_facts() -> GuardFacts:
    venue = replace(_venue(), positions=(_position(),))
    account = replace(_paper(venue), registered_authorities={"virtual-authority": registry_data()})
    return paper_guard_facts(account, _ceiling(), _steps(), None)


def test_complete_original_guard_graph_keeps_native_and_legacy_wire_bytes() -> None:
    original = produced_facts()
    adapter = TypeAdapter(GuardFacts)
    legacy = encode(original)

    text = native_wire(adapter, original)
    restored = decode_native_wire(adapter, text)

    assert text.encode("ascii") == legacy
    assert restored == original
    assert encode(restored) == legacy
    assert native_wire(adapter, restored) == text
    assert restored.venues[BINANCE].leverage_in_force == {"BTCUSDT": 10}
    assert restored.registered_authorities["virtual-authority"].kind is AuthorityKind.PLAN
    assert restored.registered_authorities["virtual-authority"].size_factor == Decimal("0.5")


def test_str_and_record_mapping_fields_keep_independent_literal_wire() -> None:
    facts = produced_facts()
    leverage: TypeAdapter[Mapping[str, int]] = TypeAdapter(
        Annotated[Mapping[str, int], WrapSerializer(frozen_mapping_wire)]
    )
    registry: TypeAdapter[Mapping[str, RegisteredAuthority]] = TypeAdapter(
        Annotated[Mapping[str, RegisteredAuthority], WrapSerializer(frozen_mapping_wire)]
    )
    expected_registry = (
        '{"virtual-authority":{"exclude_venues":[],"excluded_symbols":[],"families":[],'
        '"kind":"PLAN","sides":["LONG"],"size_factor":"0.5","symbols":["BTCUSDT"],'
        '"valid_until_utc_ns":1000000000001}}'
    )

    assert native_wire(leverage, facts.venues[BINANCE].leverage_in_force) == '{"BTCUSDT":10}'
    assert native_wire(registry, facts.registered_authorities) == expected_registry


def test_serialization_preserves_original_and_legacy_decoded_frozen_maps() -> None:
    original = produced_facts()
    before = encode(original)
    frozen = decode(GuardFacts, before)
    native_wire(TypeAdapter(GuardFacts), original)
    for value in (original, frozen):
        with pytest.raises(TypeError):
            cast("dict[VenueId, VenueGuardFacts]", value.venues)[BINANCE] = value.venues[BINANCE]
        with pytest.raises(TypeError):
            cast("dict[str, int]", value.venues[BINANCE].leverage_in_force)["ETHUSDT"] = 5
        with pytest.raises(TypeError):
            cast("dict[str, RegisteredAuthority]", value.registered_authorities)["other"] = (
                registry_data()
            )
    assert encode(original) == before


@pytest.mark.parametrize("external", [{7: 10}, {"BTCUSDT": "10"}, {"BTCUSDT": True}])
def test_external_leverage_mapping_keeps_declared_strict_key_and_value(external: object) -> None:
    adapter: TypeAdapter[Mapping[str, int]] = TypeAdapter(
        Annotated[Mapping[str, int], WrapSerializer(frozen_mapping_wire)]
    )
    with pytest.raises(ValidationError):
        adapter.validate_python(external, strict=True)


@pytest.mark.parametrize("bad_key", [True, 7])
def test_external_registry_keys_do_not_create_an_authority(bad_key: object) -> None:
    adapter: TypeAdapter[Mapping[str, RegisteredAuthority]] = TypeAdapter(
        Annotated[Mapping[str, RegisteredAuthority], WrapSerializer(frozen_mapping_wire)]
    )
    with pytest.raises(ValidationError):
        adapter.validate_python({bad_key: registry_data()}, strict=True)


@pytest.mark.parametrize(
    "kind", ["venue_key", "leverage_value", "authority_kind", "registry_value"]
)
def test_external_guard_json_still_uses_original_strict_types(kind: str) -> None:
    adapter = TypeAdapter(GuardFacts)
    document: dict[str, Any] = json.loads(native_wire(adapter, produced_facts()))
    if kind == "venue_key":
        document["venues"]["NOT_A_VENUE"] = document["venues"].pop("BINANCE")
    elif kind == "leverage_value":
        document["venues"]["BINANCE"]["leverage_in_force"]["BTCUSDT"] = "ten"
    elif kind == "authority_kind":
        document["registered_authorities"]["virtual-authority"]["kind"] = "NOT_AN_AUTHORITY_KIND"
    else:
        document["registered_authorities"]["virtual-authority"] = None
    external = canonical_bytes(document).decode("ascii")

    with pytest.raises(ValidationError):
        decode_native_wire(adapter, external)
