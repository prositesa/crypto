"""E1/C-01 identities: literal goldens and an independent standard-library codec.

The codec oracle never imports the producer's canonical helpers. These are pure
vocabulary controls; durable send uniqueness and the cross-book property file
remain later E1 obligations.
"""

import base64
import hashlib
import json
import re
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from enum import StrEnum
from itertools import product
from typing import Final, cast

import pytest

from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import (
    OWN_CLIENT_ID_RE,
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    classify_client_id,
    client_id,
)
from trader_domain.venues import VenueId

_INTENT: Final = "ti_0123456789ABCDEFGHJKMNPQRS"
_CORE_ROLES: Final = (
    "ent",
    "add",
    "rpl",
    "red",
    "cls",
    "stp",
    "tkp",
    "trl",
    "emg",
    "bkp",
    "brc",
    "lqr",
    "xsc",
    "kfl",
    "man",
    "drl",
    "lgu",
)
_GUARD_ROLES: Final = ("gps", "gfl", "gfd")
_KEY: Final = DispatchKey(_INTENT, DispatchPurpose.PRIMARY, 0, 0)


def _oracle(
    key: DispatchKey,
    role: ClientIdRole,
    book: BookLetter,
    venue: ContractVenue,
    revision: int,
) -> str:
    payload = {
        "v": 1,
        "ti": key.intent_id,
        "revision": revision,
        "purpose": key.purpose.value,
        "attempt": key.attempt,
        "slice": key.slice,
        "venue": venue.value,
        "book": book.value,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    rfc = base64.b32encode(hashlib.sha256(raw).digest()).decode("ascii")
    suffix = rfc.translate(
        str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", "0123456789ABCDEFGHJKMNPQRSTVWXYZ")
    )[:26]
    return f"{role.value}{book.value}{key.attempt:02d}{suffix}"


def test_the_original_catalogues_and_amended_role_append_order_are_exact() -> None:
    assert tuple(role.value for role in ClientIdRole) == _CORE_ROLES + _GUARD_ROLES
    assert tuple(book.value for book in BookLetter) == ("L", "P", "S", "B")
    assert tuple(purpose.value for purpose in DispatchPurpose) == (
        "PRIMARY",
        "PROTECT_STOP",
        "PROTECT_TP",
        "PROTECT_TRAIL",
        "AMEND",
        "CANCEL_ENTRY",
        "CLEANUP",
        "SETTING_MARGIN",
        "SETTING_LEVERAGE",
        "EMERGENCY",
        "OUTAGE_CLOSE",
        "KILL_FLATTEN",
        "LIQ_REDUCE",
        "EXCESS_CLOSE",
        # ec8ff7078c: recovered management evidence, appended after the original catalogue.
        "MANAGEMENT_CLOSE",
        "MANAGEMENT_REDUCE",
    )
    assert tuple(owner.value for owner in Ownership) == (
        "OWN",
        "FOREIGN",
        "EXCHANGE_LIQUIDATION",
        "EXCHANGE_ADL",
        "EXCHANGE_SETTLEMENT",
    )


@pytest.mark.parametrize(
    ("key", "role", "book", "venue", "revision", "golden"),
    [
        (_KEY, "ent", "L", "USD_M", 0, "entL00AXN9W644JHBQG4X6ZVVA5P9FPM"),
        (
            DispatchKey("ti_ZYXWVTSRQPNMKJHGFEDCBA9876", DispatchPurpose.PRIMARY, 3, 2),
            "drl",
            "P",
            "BYBIT_LINEAR",
            1,
            "drlP037A7FCW9C79WYTBRSSKV0SZ6QBC",
        ),
        (
            DispatchKey("ti_00000000000000000000000000", DispatchPurpose.EXCESS_CLOSE, 99, 7),
            "lgu",
            "S",
            "KRAKEN_PF",
            5,
            "lguS992Y3X44FARV2NSE5DTDCWSMR3KJ",
        ),
    ],
)
def test_literal_golden_vectors_match_the_independent_codec_and_wire_form(
    key: DispatchKey,
    role: str,
    book: str,
    venue: str,
    revision: int,
    golden: str,
) -> None:
    args = (key, ClientIdRole(role), BookLetter(book), ContractVenue(venue), revision)
    assert _oracle(*args) == golden
    assert client_id(*args) == golden
    assert len(golden) == 32
    assert golden.isascii()
    assert "-" not in golden
    assert re.fullmatch(r"[.A-Z:/a-z0-9_-]{1,36}", golden) is not None
    assert OWN_CLIENT_ID_RE.fullmatch(golden) is not None
    assert classify_client_id(golden) is Ownership.OWN


@pytest.mark.parametrize("role", _CORE_ROLES)
def test_all_seventeen_core_roles_are_mintable_with_distinct_visible_prefixes(role: str) -> None:
    actual = client_id(_KEY, ClientIdRole(role), BookLetter.LIVE, ContractVenue.USD_M, 0)
    assert actual == role + "L00AXN9W644JHBQG4X6ZVVA5P9FPM"
    assert classify_client_id(actual) is Ownership.OWN


@pytest.mark.parametrize("role", _GUARD_ROLES)
def test_guard_roles_are_recognized_but_core_cannot_mint_them(role: str) -> None:
    for book in "LPSB":
        # Shape recognition does not establish an actual guard-SENT journal row.
        assert classify_client_id(role + book + "00" + "0" * 26) is Ownership.OWN
        with pytest.raises(ValueError, match="core-mintable"):
            client_id(_KEY, ClientIdRole(role), BookLetter(book), ContractVenue.USD_M, 0)


def test_each_key_field_revision_book_and_segment_is_hash_bound() -> None:
    cases = [
        (_KEY, BookLetter.LIVE, ContractVenue.USD_M, 0),
        (
            replace(_KEY, intent_id="ti_00000000000000000000000000"),
            BookLetter.LIVE,
            ContractVenue.USD_M,
            0,
        ),
        (replace(_KEY, purpose=DispatchPurpose.CLEANUP), BookLetter.LIVE, ContractVenue.USD_M, 0),
        (replace(_KEY, attempt=1), BookLetter.LIVE, ContractVenue.USD_M, 0),
        (replace(_KEY, slice=1), BookLetter.LIVE, ContractVenue.USD_M, 0),
        (_KEY, BookLetter.PAPER, ContractVenue.USD_M, 0),
        (_KEY, BookLetter.LIVE, ContractVenue.COIN_M, 0),
        (_KEY, BookLetter.LIVE, ContractVenue.USD_M, 1),
    ]
    actual = [client_id(key, ClientIdRole.ENT, book, venue, rev) for key, book, venue, rev in cases]
    expected = [_oracle(key, ClientIdRole.ENT, book, venue, rev) for key, book, venue, rev in cases]
    assert actual == expected
    # The attempt and book also appear visibly, but must change the hash suffix too.
    assert len({cid[6:] for cid in actual}) == len(cases)


def test_all_existing_segments_and_books_have_separate_hashes() -> None:
    cases = tuple(product(ContractVenue, BookLetter))
    suffixes = []
    for venue, book in cases:
        actual = client_id(_KEY, ClientIdRole.ENT, book, venue, 0)
        assert actual == _oracle(_KEY, ClientIdRole.ENT, book, venue, 0)
        suffixes.append(actual[6:])
    assert len(set(suffixes)) == 20


@pytest.mark.parametrize("purpose", list(DispatchPurpose))
def test_every_dispatch_purpose_is_part_of_the_hash(purpose: DispatchPurpose) -> None:
    key = replace(_KEY, purpose=purpose)
    actual = client_id(key, ClientIdRole.STP, BookLetter.LIVE, ContractVenue.USD_M, 0)
    assert actual == _oracle(key, ClientIdRole.STP, BookLetter.LIVE, ContractVenue.USD_M, 0)
    if purpose is not DispatchPurpose.PRIMARY:
        assert actual[6:] != "AXN9W644JHBQG4X6ZVVA5P9FPM"


def test_rederivation_is_independent_of_call_interleaving_and_key_object_identity() -> None:
    first = client_id(_KEY, ClientIdRole.ENT, BookLetter.LIVE, ContractVenue.USD_M, 0)
    client_id(
        replace(_KEY, attempt=1), ClientIdRole.RED, BookLetter.PAPER, ContractVenue.OKX_SWAP, 2
    )
    recreated = DispatchKey(_INTENT, DispatchPurpose.PRIMARY, 0, 0)
    assert client_id(recreated, ClientIdRole.ENT, BookLetter.LIVE, ContractVenue.USD_M, 0) == first
    assert first == "entL00AXN9W644JHBQG4X6ZVVA5P9FPM"


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "manual",
        "autoclose-123",
        "adl_autoclose",
        "settlement_autoclose-123",
        "entL00-" + "0" * 26,
        "entL0" + "0" * 26,
        "entL000" + "0" * 26,
        "entX00" + "0" * 26,
        "ENTL00" + "0" * 26,
        "dmtL00" + "0" * 26,
        "entL00" + "0" * 25,
        "entL00" + "0" * 27,
        "entL00" + "0" * 25 + "I",
        "entL00" + "0" * 25 + "O",
        "entL00" + "0" * 25 + "U",
        "entL00" + "0" * 25 + "a",
        "entL00" + "0" * 26 + "\n",
        "\nentL00" + "0" * 26,
        "entL" + chr(0x660) * 2 + "0" * 26,
    ],
)
def test_missing_foreign_native_exchange_and_malformed_shapes_are_foreign(
    value: str | None,
) -> None:
    assert classify_client_id(value) is Ownership.FOREIGN
    if value is not None:
        assert OWN_CLIENT_ID_RE.fullmatch(value) is None
        assert OWN_CLIENT_ID_RE.match(value) is None


@pytest.mark.parametrize(
    "value",
    [
        "",
        "ti_",
        "xx_" + "0" * 26,
        "ti_" + "0" * 25,
        "ti_" + "0" * 27,
        "ti_" + "0" * 25 + "I",
        "ti_" + "0" * 25 + "a",
        _INTENT + "\n",
        None,
        1,
    ],
)
def test_dispatch_keys_refuse_invalid_intent_ids(value: object) -> None:
    with pytest.raises(ValueError if isinstance(value, str) else TypeError, match="intent_id"):
        DispatchKey(cast("str", value), DispatchPurpose.PRIMARY, 0, 0)


@pytest.mark.parametrize("value", [-1, 100, True, 1.0, Decimal(1), "1", None])
def test_attempt_is_a_plain_nonnegative_two_digit_integer(value: object) -> None:
    with pytest.raises(ValueError if type(value) is int else TypeError, match="attempt"):
        DispatchKey(_INTENT, DispatchPurpose.PRIMARY, cast("int", value), 0)


@pytest.mark.parametrize("value", [-1, True, 1.0, Decimal(1), "1", None])
def test_slice_is_a_plain_nonnegative_integer(value: object) -> None:
    with pytest.raises(ValueError if type(value) is int else TypeError, match="slice"):
        DispatchKey(_INTENT, DispatchPurpose.PRIMARY, 0, cast("int", value))


@pytest.mark.parametrize("value", [-1, True, 1.0, Decimal(1), "1", None])
def test_revision_is_a_plain_nonnegative_integer(value: object) -> None:
    with pytest.raises(ValueError if type(value) is int else TypeError, match="revision"):
        client_id(_KEY, ClientIdRole.ENT, BookLetter.LIVE, ContractVenue.USD_M, cast("int", value))


def test_revision_and_slice_have_no_invented_two_digit_policy_bound() -> None:
    key = replace(_KEY, attempt=99, slice=100)
    actual = client_id(key, ClientIdRole.LGU, BookLetter.BACKTEST, ContractVenue.KRAKEN_PF, 100)
    assert actual == _oracle(
        key, ClientIdRole.LGU, BookLetter.BACKTEST, ContractVenue.KRAKEN_PF, 100
    )
    assert len(actual) == 32


class _OtherBook(StrEnum):
    LIVE = "L"


def test_typed_boundaries_refuse_same_text_strings_or_unrelated_enums() -> None:
    with pytest.raises(TypeError, match="purpose"):
        DispatchKey(_INTENT, cast("DispatchPurpose", "PRIMARY"), 0, 0)
    with pytest.raises(TypeError, match="ClientIdRole"):
        client_id(_KEY, cast("ClientIdRole", "ent"), BookLetter.LIVE, ContractVenue.USD_M, 0)
    for book in ["L", _OtherBook.LIVE]:
        with pytest.raises(TypeError, match="BookLetter"):
            client_id(_KEY, ClientIdRole.ENT, cast("BookLetter", book), ContractVenue.USD_M, 0)
    for venue in ["USD_M", VenueId.BINANCE]:
        with pytest.raises(TypeError, match="ContractVenue"):
            client_id(_KEY, ClientIdRole.ENT, BookLetter.LIVE, cast("ContractVenue", venue), 0)
    with pytest.raises(TypeError, match="DispatchKey"):
        client_id(
            cast("DispatchKey", {}), ClientIdRole.ENT, BookLetter.LIVE, ContractVenue.USD_M, 0
        )


def test_dispatch_key_is_frozen_and_a_forged_key_is_revalidated_before_hashing() -> None:
    key = replace(_KEY)
    for field, value in [
        ("intent_id", "other"),
        ("purpose", "other"),
        ("attempt", 1),
        ("slice", 1),
    ]:
        with pytest.raises(FrozenInstanceError):
            setattr(key, field, value)
    object.__setattr__(key, "attempt", True)
    with pytest.raises(TypeError, match="attempt"):
        client_id(key, ClientIdRole.ENT, BookLetter.LIVE, ContractVenue.USD_M, 0)
