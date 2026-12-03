"""Frozen PAPER steps retain their original native wire and external validation."""

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter, ValidationError

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.guard_wire import B3Steps, GlobalSteps, StepsPending, VenueSteps
from trader_domain.native_wire import decode_native_wire, native_wire
from trader_domain.risk_ceilings import PaperSteps
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Mapping

LEGACY_WIRE = (
    '{"b3":{"BINANCE":{"daily_loss":"0.25","drawdown":"0.75"}},'
    '"fast":{"fast":"0.5","last_up_ns":null},'
    '"pending":{"BINANCE":{"daily":"0.5","drawdown":null}},'
    '"venues":{"BINANCE":{"daily_loss":"0.75","drawdown":"0.25",'
    '"last_up_ns":null,"risk_per_trade":"0.5"}}}'
)


def steps() -> PaperSteps:
    return PaperSteps(
        venues={
            VenueId.BINANCE: VenueSteps(
                risk_per_trade=Decimal("0.5"),
                daily_loss=Decimal("0.75"),
                drawdown=Decimal("0.25"),
                last_up_ns=None,
            )
        },
        fast=GlobalSteps(fast=Decimal("0.5"), last_up_ns=None),
        pending={VenueId.BINANCE: StepsPending(daily=Decimal("0.5"), drawdown=None)},
        b3={VenueId.BINANCE: B3Steps(daily_loss=Decimal("0.25"), drawdown=Decimal("0.75"))},
    )


def test_three_frozen_maps_keep_original_typed_wire_and_legacy_bytes() -> None:
    original = steps()
    adapter = TypeAdapter(PaperSteps)
    encoded = native_wire(adapter, original)
    restored = decode_native_wire(adapter, encoded)

    assert encoded.encode("ascii") == LEGACY_WIRE.encode("ascii")
    assert restored == original
    assert tuple(restored.venues) == (VenueId.BINANCE,)
    assert restored.venues[VenueId.BINANCE].risk_per_trade == Decimal("0.5")
    assert restored.pending[VenueId.BINANCE].daily == Decimal("0.5")
    assert restored.b3[VenueId.BINANCE].drawdown == Decimal("0.75")
    assert native_wire(adapter, restored) == encoded


def test_empty_default_maps_keep_original_literal_and_decode() -> None:
    original = PaperSteps(venues={}, fast=GlobalSteps(fast=Decimal(1), last_up_ns=None))
    literal = '{"b3":{},"fast":{"fast":"1","last_up_ns":null},"pending":{},"venues":{}}'
    adapter = TypeAdapter(PaperSteps)
    assert native_wire(adapter, original) == literal
    assert decode_native_wire(adapter, literal) == original


def test_original_and_decoded_maps_remain_immutable() -> None:
    original = steps()
    adapter = TypeAdapter(PaperSteps)
    restored = decode_native_wire(adapter, native_wire(adapter, original))
    for value in (original, restored):
        mappings: tuple[Mapping[VenueId, object], ...] = (value.venues, value.pending, value.b3)
        for mapping in mappings:
            with pytest.raises(TypeError):
                mapping[VenueId.BINANCE] = mapping[VenueId.BINANCE]  # type: ignore[index]


def test_constructor_still_snapshots_caller_maps() -> None:
    original = steps()
    venues, pending, b3 = dict(original.venues), dict(original.pending), dict(original.b3)
    captured = PaperSteps(venues=venues, fast=original.fast, pending=pending, b3=b3)
    venues.clear()
    pending.clear()
    b3.clear()
    assert native_wire(TypeAdapter(PaperSteps), captured) == LEGACY_WIRE
    assert captured == original


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ('"BINANCE"', '"NOT_A_VENUE"'),
        ('"risk_per_trade":"0.5"', '"risk_per_trade":"not_decimal"'),
        ('"last_up_ns":null', '"last_up_ns":"7"'),
        ('"pending":{"BINANCE":', '"pending":{"BYBIT":'),
    ],
)
def test_external_mapping_keys_and_values_keep_native_validation(before: str, after: str) -> None:
    with pytest.raises(ValidationError):
        decode_native_wire(TypeAdapter(PaperSteps), LEGACY_WIRE.replace(before, after))


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (',"pending":{"BINANCE":{"daily":"0.5","drawdown":null}}', ""),
        ('"venues":{', '"zz_extra":1,"venues":{'),
    ],
)
def test_external_fields_cannot_be_defaulted_or_discarded(before: str, after: str) -> None:
    external = canonical_bytes(
        loads_strict(LEGACY_WIRE.replace(before, after).encode("ascii"))
    ).decode("ascii")
    with pytest.raises(ValueError, match="discarded, defaulted or altered fields"):
        decode_native_wire(TypeAdapter(PaperSteps), external)
