"""E10 explicit immutable/native profile data; MV20 production profiles stay separate."""

from decimal import Decimal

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
