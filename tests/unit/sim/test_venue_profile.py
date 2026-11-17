"""E10 explicit immutable/native profile data; MV20 production profiles stay separate."""

from decimal import Decimal
from hashlib import sha256

import pytest
from pydantic import BaseModel, ValidationError

from tests.unit.sim import profile
from trader_domain.contract_family import QuantityUnit
from trader_domain.venue_profile import VenueProfile


@pytest.mark.parametrize(
    "field", ["maker_fee", "latency_ns", "contract_value", "brackets", "fee_source"]
)
def test_matching_facts_are_required(field: str) -> None:
    original = profile()
    fields = {name: getattr(original, name) for name in VenueProfile.model_fields}
    fields.pop(field)
    with pytest.raises(ValidationError):
        VenueProfile.model_validate(fields, strict=True)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("market_take_bound", 0.05),
        ("maker_fee", "0.0002"),
        ("latency_ns", True),
        ("contract_value", Decimal(0)),
        ("percent_price_down", Decimal("1.01")),
        ("qty_unit", QuantityUnit.CONTRACT_INVERSE),
    ],
)
def test_coercion_and_inconsistent_profile_are_refused(field: str, value: object) -> None:
    original = profile()
    fields = {name: getattr(original, name) for name in VenueProfile.model_fields}
    fields[field] = value
    with pytest.raises(ValidationError):
        VenueProfile.model_validate(fields, strict=True)


def _change(model: BaseModel, name: str, value: object) -> None:
    setattr(model, name, value)


def test_profile_and_nested_capabilities_are_frozen() -> None:
    p = profile()
    with pytest.raises(ValidationError):
        _change(p, "latency_ns", 4)
    with pytest.raises(ValidationError):
        _change(p.capabilities, "gtd", value=False)
    assert p.profile_id == "E10-PUBLIC-SYNTHETIC-V1"
    assert p.brackets.source.value == "SYNTHETIC_PAPER"


def test_native_nul_assets_are_refused_before_matching() -> None:
    original = profile()
    fields = {name: getattr(original, name) for name in VenueProfile.model_fields}
    fields["margin_asset"] = "\x00"
    fields["commission_asset"] = "\x00"
    with pytest.raises(ValidationError, match="contains no NUL"):
        VenueProfile.model_validate(fields, strict=True)


@pytest.mark.parametrize(
    ("inverse", "digest"),
    [
        (False, "26b1bb4a483e7c9f838ef77a72dafd3d8b1376d375e31192c33db4f49a849d63"),
        (True, "b2268be95e207e860618be8292def83926c09425e6079972ba63ae97ba2784fc"),
    ],
)
def test_legacy_profile_wire_bytes_omit_unprovided_market_filters(
    inverse: bool, digest: str
) -> None:
    original = profile(inverse=inverse)
    assert original.market_quantity_step is None
    assert original.market_minimum_quantity is None
    assert original.market_maximum_quantity is None
    assert sha256(original.model_dump_json().encode("utf-8")).hexdigest() == digest


@pytest.mark.parametrize(
    "missing", ["market_quantity_step", "market_minimum_quantity", "market_maximum_quantity"]
)
def test_market_filters_require_the_complete_original_triple(missing: str) -> None:
    original = profile()
    fields = {name: getattr(original, name) for name in VenueProfile.model_fields}
    fields.update(
        market_quantity_step=Decimal("0.001"),
        market_minimum_quantity=Decimal("0.001"),
        market_maximum_quantity=Decimal(120),
    )
    fields[missing] = None
    with pytest.raises(ValidationError, match="market quantity filters must be supplied together"):
        VenueProfile.model_validate(fields, strict=True)


def test_market_filter_bounds_are_ordered_without_rewriting_general_limits() -> None:
    original = profile()
    fields = {name: getattr(original, name) for name in VenueProfile.model_fields}
    fields.update(
        market_quantity_step=Decimal(1),
        market_minimum_quantity=Decimal(3),
        market_maximum_quantity=Decimal(2),
    )
    with pytest.raises(ValidationError, match="market quantity bounds are ordered"):
        VenueProfile.model_validate(fields, strict=True)


def test_inverse_market_filter_step_is_native_integer_contracts() -> None:
    original = profile(inverse=True)
    fields = {name: getattr(original, name) for name in VenueProfile.model_fields}
    fields.update(
        market_quantity_step=Decimal("0.5"),
        market_minimum_quantity=Decimal(1),
        market_maximum_quantity=Decimal(120),
    )
    with pytest.raises(ValidationError, match="inverse market steps are integer contracts"):
        VenueProfile.model_validate(fields, strict=True)


def test_zero_market_step_is_not_replaced_with_an_invented_quantity_rule() -> None:
    original = profile()
    fields = {name: getattr(original, name) for name in VenueProfile.model_fields}
    fields.update(
        market_quantity_step=Decimal(0),
        market_minimum_quantity=Decimal("0.001"),
        market_maximum_quantity=Decimal(120),
    )
    with pytest.raises(ValidationError) as refused:
        VenueProfile.model_validate(fields, strict=True)
    assert [(error["loc"], error["type"]) for error in refused.value.errors()] == [
        (("market_quantity_step",), "greater_than")
    ]


def test_explicit_market_filter_decimal_lexemes_survive_the_original_codec() -> None:
    original = profile()
    fields = {name: getattr(original, name) for name in VenueProfile.model_fields}
    fields.update(
        market_quantity_step=Decimal("0.0010"),
        market_minimum_quantity=Decimal("0.0020"),
        market_maximum_quantity=Decimal("120.00"),
    )
    supplied = VenueProfile.model_validate(fields, strict=True)
    restored = VenueProfile.model_validate_json(supplied.model_dump_json(), strict=True)
    assert restored == supplied
    assert str(restored.market_quantity_step) == "0.0010"
    assert str(restored.market_minimum_quantity) == "0.0020"
    assert str(restored.market_maximum_quantity) == "120.00"
