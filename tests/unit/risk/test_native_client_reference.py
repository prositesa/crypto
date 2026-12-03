"""E1 AMEND4 native client targets share the original producer format, not authority.

These are pure shape/canonical controls. The original client_id function supplies
all native positives. In particular an S-book producer ID is not evidence that a
PAPER runtime issued an order or that any cancellation is authorized.
"""

import hashlib
from decimal import Decimal

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.risk.support import CLIENT_ORDER_ID, TRADE_ID, make_intent
from trader_domain.contract_family import ContractVenue, decimal_text
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    client_id,
)
from trader_domain.risk_intent import (
    NO_TARGET,
    TargetRef,
    TradeIntent,
    parse_intent_json,
)
from trader_domain.risk_records import canonical_json


def _generated(
    role: ClientIdRole = ClientIdRole.ENT,
    book: BookLetter = BookLetter.SIMULATION,
    attempt: int = 0,
    venue: ContractVenue = ContractVenue.USD_M,
) -> str:
    key = DispatchKey(make_intent().intent_id, DispatchPurpose.PRIMARY, attempt, 0)
    return client_id(key, role, book, venue, 0)


def _cancel(target: str) -> TradeIntent:
    return make_intent(
        action="CANCEL_ENTRY",
        trade_ref=TRADE_ID,
        leg=1,
        target_ref=target,
        order_kind=None,
        entry_price=None,
        time_in_force=None,
        sizing=None,
        leverage_request=None,
        margin_type_pref=None,
        protection=None,
        invalidation_price=None,
        timeframe=None,
    )


@pytest.mark.parametrize(
    "role",
    [
        ClientIdRole.ENT,
        ClientIdRole.ADD,
        ClientIdRole.RPL,
        ClientIdRole.RED,
        ClientIdRole.CLS,
        ClientIdRole.STP,
        ClientIdRole.TKP,
        ClientIdRole.TRL,
        ClientIdRole.EMG,
        ClientIdRole.BKP,
        ClientIdRole.BRC,
        ClientIdRole.LQR,
        ClientIdRole.XSC,
        ClientIdRole.KFL,
        ClientIdRole.MAN,
        ClientIdRole.DRL,
        ClientIdRole.LGU,
    ],
)
def test_actual_core_generated_target_roundtrips_without_rewriting(role: ClientIdRole) -> None:
    for book in BookLetter:
        for attempt in (0, 99):
            for venue in (ContractVenue.USD_M, ContractVenue.COIN_M):
                target = _generated(role, book, attempt, venue)
                assert len(target) == 32
                assert "-" not in target
                intent = _cancel(target)
                assert intent.target_ref == target
                assert TypeAdapter(TargetRef).validate_python(target, strict=True) == target
                wire = canonical_json(intent)
                restored = parse_intent_json(wire)
                assert restored == intent
                assert restored.intent_id == intent.intent_id
                assert restored.target_ref == target
                assert canonical_json(restored) == wire


@pytest.mark.parametrize(
    "mutation",
    [
        "unknown_role",
        "uppercase_role",
        "lowercase_book",
        "unknown_book",
        "letter_attempt",
        "unicode_attempt",
        "one_digit_attempt",
        "three_digit_attempt",
        "ambiguous_I",
        "ambiguous_L",
        "ambiguous_O",
        "ambiguous_U",
        "lowercase_suffix",
        "short_suffix",
        "long_suffix",
        "embedded_dash",
        "leading_space",
        "trailing_space",
        "trailing_newline",
        "nul",
        "arbitrary_32_characters",
    ],
)
def test_native_target_near_misses_remain_refused(mutation: str) -> None:
    target = _generated()
    bad = {
        "unknown_role": "zzz" + target[3:],
        "uppercase_role": target[:3].upper() + target[3:],
        "lowercase_book": target[:3] + "s" + target[4:],
        "unknown_book": target[:3] + "X" + target[4:],
        "letter_attempt": target[:4] + "0A" + target[6:],
        "unicode_attempt": target[:4] + "\u06600" + target[6:],
        "one_digit_attempt": target[:4] + target[5:],
        "three_digit_attempt": target[:4] + "000" + target[6:],
        "ambiguous_I": target[:-1] + "I",
        "ambiguous_L": target[:-1] + "L",
        "ambiguous_O": target[:-1] + "O",
        "ambiguous_U": target[:-1] + "U",
        "lowercase_suffix": target[:-1] + "a",
        "short_suffix": target[:-1],
        "long_suffix": target + "0",
        "embedded_dash": target[:3] + "-" + target[3:],
        "leading_space": " " + target,
        "trailing_space": target + " ",
        "trailing_newline": target + "\n",
        "nul": target[:-1] + "\0",
        "arbitrary_32_characters": "a" * 32,
    }[mutation]
    with pytest.raises(ValidationError):
        TypeAdapter(TargetRef).validate_python(bad, strict=True)
    with pytest.raises(ValidationError):
        _cancel(bad)


@pytest.mark.parametrize("bad", [None, 1, True, b"entS00Y0H8KRNFDVVY2N276M27B5B2TS"])
def test_target_reference_remains_strict_text(bad: object) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(TargetRef).validate_python(bad, strict=True)


def test_legacy_and_no_target_keep_original_ids_and_canonical_payloads() -> None:
    # The golden bytes were captured with the per-trade fraction 0.005, the registry default of
    # that time (now 0.10, RISK-LIMITS-USER-20261127): the captured input is pinned here.
    entry = make_intent(sizing={"basis": "RISK_FRACTION", "value": decimal_text(Decimal("0.005"))})
    assert entry.target_ref == NO_TARGET
    assert entry.intent_id == "ti_J02WC314PP7HE3S7PNVZS58E0F"
    assert hashlib.sha256(canonical_json(entry).encode()).hexdigest() == (
        "15883bda37bb5f8c9497be1a3b148546461c79c0ddd8e6cf2d8145206c46ebdd"
    )
    legacy = _cancel(CLIENT_ORDER_ID)
    assert legacy.target_ref == CLIENT_ORDER_ID
    assert legacy.intent_id == "ti_SE0E4WXWVKWNBWFSXAQ75KJFDG"
    assert hashlib.sha256(canonical_json(legacy).encode()).hexdigest() == (
        "dadd786be25a5cd0ac8a8b3b80543f9ed938f04044efc245461f6e91a60c23b0"
    )
    for intent in (entry, legacy):
        wire = canonical_json(intent)
        assert parse_intent_json(wire) == intent
        assert canonical_json(parse_intent_json(wire)) == wire


def test_native_target_acceptance_preserves_original_action_shape_refusals() -> None:
    with pytest.raises(ValidationError):
        make_intent(target_ref=_generated())
    with pytest.raises(ValidationError):
        _cancel(NO_TARGET)
