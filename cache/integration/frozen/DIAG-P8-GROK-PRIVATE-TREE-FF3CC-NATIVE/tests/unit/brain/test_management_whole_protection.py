"""Declared protection observations through the real MANAGEMENT codec; no order authority."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.brain.management_builders import (
    management_pack,
    management_position,
    management_reply,
    management_request,
)
from trader_domain.brain_management import (
    UNKNOWN,
    ManagementPack,
    ManagementPresentV1,
    ManagementProtectionV1,
    management_pack_from_bytes,
    unknown_management_present,
)
from trader_domain.brain_management_context import PreparedManagementContext, management_result_of
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_wire import BrainReason
from trader_domain.canonical_json import canonical_bytes, loads_strict

LEGACY_BYTES = (
    b'{"evidence_ref":"protection:unit-17","observed_ns":999,'
    b'"order_ref":"order:unit-17","quantity":"1.25",'
    b'"status":"CONFIRMED","stop_price":"90"}'
)


def protection(**changes: object) -> ManagementProtectionV1:
    """Actual supplied unit DATA; no position-size or order-revision fallback."""
    fields: dict[str, object] = {
        "status": "CONFIRMED",
        "evidence_ref": "protection:unit-17",
        "order_ref": "order:unit-17",
        "stop_price": Decimal(90),
        "quantity": Decimal("1.25"),
        "observed_ns": 999,
    }
    fields.update(changes)
    return ManagementProtectionV1.model_validate(fields, strict=True)


def packed(row: ManagementProtectionV1) -> ManagementPack:
    # These other present facts deliberately remain unavailable. A known whole
    # stop alone cannot make CLOSE or another actionable proposal grounded.
    present = ManagementPresentV1.model_validate(
        {**unknown_management_present().model_dump(mode="python"), "protection": row},
        strict=True,
    )
    return management_pack(positions=(management_position(present=present),))


def test_whole_confirmed_unknown_quantity_roundtrips_without_borrowing_position_size() -> None:
    observed = protection(whole=True, quantity=UNKNOWN)
    pack = packed(observed)
    assert management_pack_from_bytes(pack.document) == pack
    position = pack.native_document().positions[0]
    assert position.quantity == Decimal(2)
    assert isinstance(position.present.protection, ManagementProtectionV1)
    assert position.present.protection.quantity == UNKNOWN
    raw = loads_strict(pack.document)
    assert isinstance(raw, dict)
    assert b'"whole":true' in pack.document
    assert b'"quantity":"UNKNOWN"' in pack.document
    assert position.history.initial_quantity == UNKNOWN
    request = management_request(pack)
    assert PreparedManagementContext(request, pack).request == request


@pytest.mark.parametrize("whole", [False, True])
def test_known_quantity_remains_the_actual_reported_number(whole: bool) -> None:
    pack = packed(protection(whole=whole))
    position = pack.native_document().positions[0]
    assert isinstance(position.present.protection, ManagementProtectionV1)
    assert position.present.protection.quantity == Decimal("1.25")
    assert position.present.protection.quantity != position.quantity
    fields = position.present.protection.model_dump(mode="python")
    assert fields["whole"] is whole


@pytest.mark.parametrize("explicit_none", [False, True])
def test_legacy_known_protection_keeps_exact_canonical_bytes(explicit_none: bool) -> None:
    legacy = protection()
    row = protection(whole=None) if explicit_none else legacy
    assert canonical_bytes(row.model_dump(mode="python")) == LEGACY_BYTES
    assert canonical_bytes(legacy.model_dump(mode="python")) == LEGACY_BYTES
    assert packed(row).document == packed(legacy).document
    assert packed(row).pack_ref == packed(legacy).pack_ref
    assert b'"whole"' not in packed(row).document


@pytest.mark.parametrize("whole", [None, False])
def test_quantity_scoped_or_legacy_confirmed_protection_still_requires_quantity(
    whole: bool | None,
) -> None:
    fields = {} if whole is None else {"whole": whole}
    with pytest.raises(ValidationError):
        protection(**fields, quantity=UNKNOWN)


@pytest.mark.parametrize("whole", [0, 1, "true"])
def test_whole_flag_never_coerces_numbers_or_text(whole: object) -> None:
    with pytest.raises(ValidationError):
        protection(whole=whole)


@pytest.mark.parametrize("whole", [None, False, True])
def test_confirmed_zero_quantity_is_never_a_position_size_substitute(whole: bool | None) -> None:
    fields = {} if whole is None else {"whole": whole}
    with pytest.raises(ValidationError):
        protection(**fields, quantity="0")


@pytest.mark.parametrize("missing", ["order_ref", "stop_price"])
def test_whole_confirmation_still_requires_actual_order_and_stop(missing: str) -> None:
    with pytest.raises(ValidationError):
        protection(**{"whole": True, "quantity": UNKNOWN, missing: UNKNOWN})


def test_whole_fact_preserves_other_unknowns_and_does_not_authorize_blind_close() -> None:
    pack = packed(protection(whole=True, quantity=UNKNOWN))
    held = management_result_of(pack, management_reply(pack.pack_ref, action="HOLD"))
    assert isinstance(held, Parsed)
    close = management_result_of(pack, management_reply(pack.pack_ref, action="CLOSE"))
    assert isinstance(close, Abstain)
    assert close.reason is BrainReason.UNGROUNDED_OUTPUT


@pytest.mark.parametrize("status", ["MISSING", "UNCERTAIN"])
def test_other_legacy_protection_states_keep_their_original_unknown_facts(status: str) -> None:
    row = protection(status=status, order_ref=UNKNOWN, stop_price=UNKNOWN, quantity=UNKNOWN)
    assert row.quantity == UNKNOWN
    assert row.order_ref == UNKNOWN
    assert row.stop_price == UNKNOWN
    assert "whole" not in row.model_dump(mode="python")
