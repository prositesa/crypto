"""The closed SI9 codecs: binding, init intent and SBOX_INIT payload (portable, no IO)."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from types import MappingProxyType
from typing import cast

import pytest

from tests.support.sbox_init_intent import encode_intent
from trader_safebox.ledger import GENESIS, Ledger, LedgerKind
from trader_safebox.vault import state_binding as sb
from trader_safebox.vault.state_binding import (
    InitIntent,
    StateBinding,
    StateBindingError,
    binding_for,
    binding_matches,
    decode_binding,
    decode_genesis_fields,
    decode_intent,
    encode_binding,
    genesis_fields,
    verified_genesis,
)

GENESIS_SHA = hashlib.sha256(b"actual first ledger row").hexdigest()
PINS = b'{"pins":"actual public identities"}\n'
PINS_SHA = hashlib.sha256(PINS).hexdigest()
BASIS_SHA = hashlib.sha256(b"immutable IMAGE basis").hexdigest()
STATE_ID = "0123456789abcdef0123456789abcdef"
OTHER_SHA = hashlib.sha256(b"other").hexdigest()

BINDING = StateBinding(sbox_db_genesis_sha256=GENESIS_SHA, pins_sha256=PINS_SHA, state_id=STATE_ID)
INTENT = InitIntent(state_id=STATE_ID, basis_sha256=BASIS_SHA, pins_sha256=PINS_SHA)


def _text(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def _binding_dict() -> dict[str, object]:
    return {"pins_sha256": PINS_SHA, "sbox_db_genesis_sha256": GENESIS_SHA, "state_id": STATE_ID}


def _intent_dict() -> dict[str, object]:
    return {
        "basis_sha256": BASIS_SHA,
        "format": "trader.sbox-init-intent.v1",
        "pins_sha256": PINS_SHA,
        "state_id": STATE_ID,
    }


# --- the literals of the Root ACK --------------------------------------------------------------


def test_the_literals_are_the_acknowledged_names() -> None:
    assert sb.BINDING_ENTRY == "si9_state_binding_v1"
    assert sb.BINDING_NAMESPACE == "trader"
    assert {"sbox_db_genesis_sha256", "pins_sha256", "state_id"} == sb.BINDING_FIELDS
    assert sb.INTENT_FORMAT == "trader.sbox-init-intent.v1"
    assert {"format", "state_id", "basis_sha256", "pins_sha256"} == sb.INTENT_FIELDS
    assert sb.GENESIS_KIND == "SBOX_INIT"
    assert sb.GENESIS_FORMAT == "trader.sbox-init.v1"
    assert {"format", "state_id", "basis_sha256", "pins_sha256"} == sb.GENESIS_FIELDS


# --- the binding --------------------------------------------------------------------------------


def test_binding_round_trips_as_exact_canonical_ascii_json() -> None:
    data = encode_binding(BINDING)
    assert data == (
        b'{"pins_sha256":"' + PINS_SHA.encode() + b'","sbox_db_genesis_sha256":"'
        + GENESIS_SHA.encode() + b'","state_id":"' + STATE_ID.encode() + b'"}'
    )  # fmt: skip
    assert data == _text(_binding_dict())
    assert decode_binding(data) == BINDING
    assert not data.endswith(b"\n")
    data.decode("ascii")


def _binding_variant(change: Callable[[dict[str, object]], object]) -> bytes:
    value = _binding_dict()
    change(value)
    return _text(value)


BINDING_REFUSALS: dict[str, bytes] = {
    "extra field": _binding_variant(lambda v: v.update(extra="x")),
    "missing genesis": _binding_variant(lambda v: v.pop("sbox_db_genesis_sha256")),
    "missing pins": _binding_variant(lambda v: v.pop("pins_sha256")),
    "missing state id": _binding_variant(lambda v: v.pop("state_id")),
    "integer value": _binding_variant(lambda v: v.update(state_id=1)),
    "boolean value": _binding_variant(lambda v: v.update(state_id=True)),
    "null value": _binding_variant(lambda v: v.update(pins_sha256=None)),
    "list value": _binding_variant(lambda v: v.update(pins_sha256=[PINS_SHA])),
    "object value": _binding_variant(lambda v: v.update(pins_sha256={"v": PINS_SHA})),
    "uppercase hex": _binding_variant(lambda v: v.update(pins_sha256=PINS_SHA.upper())),
    "short sha": _binding_variant(lambda v: v.update(pins_sha256=PINS_SHA[:63])),
    "long sha": _binding_variant(lambda v: v.update(pins_sha256=PINS_SHA + "0")),
    "non-hex sha": _binding_variant(lambda v: v.update(pins_sha256="g" * 64)),
    "state id of 31": _binding_variant(lambda v: v.update(state_id=STATE_ID[:31])),
    "state id of 64": _binding_variant(lambda v: v.update(state_id=PINS_SHA)),
    "uppercase state id": _binding_variant(lambda v: v.update(state_id=STATE_ID.upper())),
    "zero genesis": _binding_variant(lambda v: v.update(sbox_db_genesis_sha256=GENESIS)),
    "spaced json": json.dumps(_binding_dict(), sort_keys=True).encode("ascii"),
    "unsorted keys": json.dumps(
        dict(reversed(_binding_dict().items())), separators=(",", ":")
    ).encode("ascii"),
    "trailing newline": _text(_binding_dict()) + b"\n",
    "leading space": b" " + _text(_binding_dict()),
    "duplicate key": _text(_binding_dict())[:-1] + b',"state_id":"' + STATE_ID.encode() + b'"}',
    "escaped text": _text(_binding_dict()).replace(b'"state_id"', b'"state\\u005fid"'),
    "utf-8 bytes": _text(_binding_dict()).replace(STATE_ID[:1].encode(), "é".encode()),
    "float value": _binding_variant(lambda v: v.update(state_id=1.5)),
    "nan value": _text(_binding_dict())[:-1] + b',"x":NaN}',
    "json array": _text([_binding_dict()]),
    "json string": _text(STATE_ID),
    "empty": b"",
    "oversize": _text(_binding_dict()) + b" " * sb.MAX_RECORD_BYTES,
}


@pytest.mark.parametrize("case", sorted(BINDING_REFUSALS))
def test_binding_decode_refuses_every_form_outside_the_codec(case: str) -> None:
    with pytest.raises(StateBindingError, match=r"^state (record|binding) refused$"):
        decode_binding(BINDING_REFUSALS[case])


@pytest.mark.parametrize("data", [bytearray(b"{}"), memoryview(b"{}"), "{}", None, 7])
def test_binding_decode_takes_bytes_only(data: object) -> None:
    with pytest.raises(StateBindingError, match=r"^state record refused$"):
        decode_binding(data)  # type: ignore[arg-type]  # Deliberate invalid DATA.


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sbox_db_genesis_sha256", GENESIS),
        ("sbox_db_genesis_sha256", GENESIS_SHA.upper()),
        ("sbox_db_genesis_sha256", GENESIS_SHA[:-1]),
        ("pins_sha256", ""),
        ("pins_sha256", PINS_SHA + "\n"),
        ("state_id", STATE_ID + "0"),
        ("state_id", 0),
        ("state_id", STATE_ID.encode()),
    ],
)
def test_binding_construction_validates_every_value(field: str, value: object) -> None:
    values: dict[str, object] = {
        "sbox_db_genesis_sha256": GENESIS_SHA,
        "pins_sha256": PINS_SHA,
        "state_id": STATE_ID,
        field: value,
    }
    with pytest.raises(StateBindingError, match=r"^state binding refused$"):
        StateBinding(**values)  # type: ignore[arg-type]  # Deliberate invalid DATA.


def test_binding_encode_refuses_a_foreign_object() -> None:
    with pytest.raises(StateBindingError, match=r"^state binding refused$"):
        encode_binding(_binding_dict())  # type: ignore[arg-type]  # Deliberate invalid DATA.


# --- the init intent ----------------------------------------------------------------------------


def test_intent_round_trips_as_one_canonical_record_line() -> None:
    data = encode_intent(INTENT)
    assert data == _text(_intent_dict()) + b"\n"
    assert decode_intent(data) == INTENT


def test_intent_fixture_rejects_an_unvalidated_record() -> None:
    with pytest.raises(StateBindingError, match=r"^init intent refused$"):
        encode_intent(
            cast("InitIntent", _intent_dict())
        )  # Deliberately pass unvalidated fixture data.


def _intent_variant(change: Callable[[dict[str, object]], object]) -> bytes:
    value = _intent_dict()
    change(value)
    return _text(value) + b"\n"


INTENT_REFUSALS: dict[str, bytes] = {
    "no newline": _text(_intent_dict()),
    "two newlines": _text(_intent_dict()) + b"\n\n",
    "crlf": _text(_intent_dict()) + b"\r\n",
    "space for newline": _text(_intent_dict()) + b" ",
    "byte for newline": _text(_intent_dict()) + b"x",
    "wrong format": _intent_variant(lambda v: v.update(format="trader.sbox-init.v1")),
    "next format": _intent_variant(lambda v: v.update(format="trader.sbox-init-intent.v2")),
    "missing format": _intent_variant(lambda v: v.pop("format")),
    "missing basis": _intent_variant(lambda v: v.pop("basis_sha256")),
    "extra field": _intent_variant(lambda v: v.update(binding="x")),
    "integer state id": _intent_variant(lambda v: v.update(state_id=7)),
    "short basis": _intent_variant(lambda v: v.update(basis_sha256=BASIS_SHA[:-1])),
    "uppercase pins": _intent_variant(lambda v: v.update(pins_sha256=PINS_SHA.upper())),
    "long state id": _intent_variant(lambda v: v.update(state_id=STATE_ID + "00")),
    "spaced json": json.dumps(_intent_dict(), sort_keys=True).encode("ascii") + b"\n",
    "duplicate key": _text(_intent_dict())[:-1] + b',"format":"trader.sbox-init-intent.v1"}\n',
    "empty": b"",
    "newline only": b"\n",
}


@pytest.mark.parametrize("case", sorted(INTENT_REFUSALS))
def test_intent_decode_refuses_every_form_outside_the_codec(case: str) -> None:
    with pytest.raises(StateBindingError, match=r"^(state record|init intent) refused$"):
        decode_intent(INTENT_REFUSALS[case])


@pytest.mark.parametrize(
    ("field", "value"),
    [("state_id", STATE_ID[:-1]), ("basis_sha256", GENESIS_SHA + "a"), ("pins_sha256", None)],
)
def test_intent_construction_validates_every_value(field: str, value: object) -> None:
    values: dict[str, object] = {
        "state_id": STATE_ID,
        "basis_sha256": BASIS_SHA,
        "pins_sha256": PINS_SHA,
        field: value,
    }
    with pytest.raises(StateBindingError, match=r"^init intent refused$"):
        InitIntent(**values)  # type: ignore[arg-type]  # Deliberate invalid DATA.


# --- the SBOX_INIT payload ----------------------------------------------------------------------


def test_genesis_fields_are_the_closed_intent_values_under_the_init_format() -> None:
    assert genesis_fields(INTENT) == {
        "basis_sha256": BASIS_SHA,
        "format": "trader.sbox-init.v1",
        "pins_sha256": PINS_SHA,
        "state_id": STATE_ID,
    }
    assert decode_genesis_fields(genesis_fields(INTENT)) == INTENT
    # The ledger stores and returns them as one flat JSON object of text values.
    stored = json.loads(json.dumps(genesis_fields(INTENT), sort_keys=True, separators=(",", ":")))
    assert decode_genesis_fields(stored) == INTENT


GENESIS_REFUSALS: dict[str, object] = {
    "intent format": {**genesis_fields(INTENT), "format": "trader.sbox-init-intent.v1"},
    "start kind form": {**genesis_fields(INTENT), "format": "SBOX_START"},
    "extra field": {**genesis_fields(INTENT), "boot_id": "x"},
    "missing state id": {k: v for k, v in genesis_fields(INTENT).items() if k != "state_id"},
    "integer value": {**genesis_fields(INTENT), "state_id": 1},
    "boolean value": {**genesis_fields(INTENT), "basis_sha256": True},
    "bad pins": {**genesis_fields(INTENT), "pins_sha256": "0" * 63},
    "mapping proxy": MappingProxyType(genesis_fields(INTENT)),
    "empty": {},
}


@pytest.mark.parametrize("case", sorted(GENESIS_REFUSALS))
def test_genesis_decode_refuses_every_payload_outside_the_codec(case: str) -> None:
    with pytest.raises(StateBindingError, match=r"^(genesis payload|init intent) refused$"):
        decode_genesis_fields(GENESIS_REFUSALS[case])  # type: ignore[arg-type]  # DATA.


def test_genesis_fields_refuse_a_foreign_intent() -> None:
    with pytest.raises(StateBindingError, match=r"^init intent refused$"):
        genesis_fields(_intent_dict())  # type: ignore[arg-type]  # Deliberate invalid DATA.


# --- the relation binding = intent + actual genesis + held pins -----------------------------------


def test_binding_for_takes_the_intent_identity_and_the_actual_genesis_hash() -> None:
    assert binding_for(INTENT, GENESIS_SHA) == BINDING
    with pytest.raises(StateBindingError, match=r"^state binding refused$"):
        binding_for(INTENT, GENESIS)
    with pytest.raises(StateBindingError, match=r"^init intent refused$"):
        binding_for(_intent_dict(), GENESIS_SHA)  # type: ignore[arg-type]  # DATA.


def test_binding_matches_only_when_every_held_fact_matches() -> None:
    assert binding_matches(BINDING, intent=INTENT, genesis_sha256=GENESIS_SHA, pins=PINS)


MISMATCHES: dict[str, dict[str, object]] = {
    "other genesis": {"genesis_sha256": OTHER_SHA},
    "zero genesis": {"genesis_sha256": GENESIS},
    "malformed genesis": {"genesis_sha256": GENESIS_SHA.upper()},
    "other pins bytes": {"pins": PINS + b" "},
    "empty pins": {"pins": b""},
    "pins as text": {"pins": PINS.decode("ascii")},
    "other state id": {
        "intent": InitIntent(state_id="f" * 32, basis_sha256=BASIS_SHA, pins_sha256=PINS_SHA)
    },
    "intent pins differ": {
        "intent": InitIntent(state_id=STATE_ID, basis_sha256=BASIS_SHA, pins_sha256=OTHER_SHA)
    },
    "intent as dict": {"intent": _intent_dict()},
    "binding as dict": {"binding": _binding_dict()},
}


@pytest.mark.parametrize("case", sorted(MISMATCHES))
def test_binding_mismatch_of_any_one_fact_is_false(case: str) -> None:
    facts: dict[str, object] = {
        "binding": BINDING,
        "intent": INTENT,
        "genesis_sha256": GENESIS_SHA,
        "pins": PINS,
        **MISMATCHES[case],
    }
    binding = facts.pop("binding")
    assert binding_matches(binding, **facts) is False  # type: ignore[arg-type]  # DATA.


def test_empty_held_pins_never_match_even_when_the_intent_names_their_hash() -> None:
    empty = hashlib.sha256(b"").hexdigest()
    intent = InitIntent(
        state_id="0123456789abcdef0123456789abcdef", basis_sha256=empty, pins_sha256=empty
    )
    genesis = hashlib.sha256(b"actual first ledger row").hexdigest()
    binding = binding_for(intent, genesis)
    assert not binding_matches(binding, intent=intent, genesis_sha256=genesis, pins=b"")


def test_the_all_zero_state_id_is_refused_in_the_intent() -> None:
    digest = hashlib.sha256(b"x").hexdigest()
    with pytest.raises(StateBindingError):
        InitIntent(state_id="0" * 32, basis_sha256=digest, pins_sha256=digest)


def test_the_all_zero_state_id_is_refused_in_the_binding() -> None:
    digest = hashlib.sha256(b"x").hexdigest()
    with pytest.raises(StateBindingError):
        StateBinding(sbox_db_genesis_sha256=digest, pins_sha256=digest, state_id="0" * 32)


# --- the verified genesis of an actual ledger (portable sqlite3) -------------------------------


class _Clock:
    def now_utc_ns(self) -> int:
        return 1_700_000_000_000_000_000

    def monotonic_ns(self) -> int:
        return 0


def test_verified_genesis_is_the_actual_first_sbox_init_row_hash(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "sbox.db", clock=_Clock())
    try:
        ledger.record(LedgerKind.SBOX_INIT, genesis_fields(INTENT))
        ledger.record(LedgerKind.SBOX_START, {"boot_id": "x", "after_seq": 1})
        row = ledger.first_row()
        assert row is not None
        assert verified_genesis(ledger, INTENT) == row.sha256 != GENESIS
    finally:
        ledger.close()


@pytest.mark.parametrize("first", ["empty", "SBOX_START", "other_intent"])
def test_verified_genesis_refuses_a_ledger_without_this_intents_genesis(
    tmp_path: Path, first: str
) -> None:
    ledger = Ledger(tmp_path / "sbox.db", clock=_Clock())
    try:
        if first == "SBOX_START":
            ledger.record(LedgerKind.SBOX_START, {"boot_id": "x", "after_seq": 0})
        elif first == "other_intent":
            other = InitIntent(state_id="f" * 32, basis_sha256=BASIS_SHA, pins_sha256=PINS_SHA)
            ledger.record(LedgerKind.SBOX_INIT, genesis_fields(other))
        with pytest.raises(StateBindingError, match=r"^state binding genesis refused$"):
            verified_genesis(ledger, INTENT)
    finally:
        ledger.close()


def test_verified_genesis_takes_only_an_actual_ledger_and_intent(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "sbox.db", clock=_Clock())
    try:
        ledger.record(LedgerKind.SBOX_INIT, genesis_fields(INTENT))
        with pytest.raises(StateBindingError, match=r"^state binding custody refused$"):
            verified_genesis(GENESIS_SHA, INTENT)  # type: ignore[arg-type]  # Deliberate DATA.
        with pytest.raises(StateBindingError, match=r"^init intent refused$"):
            verified_genesis(ledger, BINDING)  # type: ignore[arg-type]  # Deliberate DATA.
    finally:
        ledger.close()


# --- the root.sock init request and result (supplement C5) -------------------------------------

INTENT_SHA = hashlib.sha256(b"held canonical intent bytes\n").hexdigest()


def _request() -> dict[str, object]:
    return {
        "format": "trader.sbox-init-request.v1",
        "intent_sha256": INTENT_SHA,
        "state_id": STATE_ID,
    }


def test_the_init_exchange_literals_are_the_supplements() -> None:
    assert sb.INIT_REQUEST_FORMAT == "trader.sbox-init-request.v1"
    assert {"format", "state_id", "intent_sha256"} == sb.INIT_REQUEST_FIELDS
    assert sb.INIT_RESULT_FORMAT == "trader.sbox-init-result.v1"
    assert sb.INIT_RESULT_BOUND == "BOUND"
    assert {
        "format",
        "result",
        "state_id",
        "intent_sha256",
        "sbox_db_genesis_sha256",
        "pins_sha256",
        "vault_generation",
    } == sb.INIT_RESULT_FIELDS
    assert sb.MAX_INIT_INNER_BYTES == 1024


def test_the_exact_init_request_decodes() -> None:
    assert sb.decode_init_request(_request()) == sb.InitRequest(STATE_ID, INTENT_SHA)


@pytest.mark.parametrize(
    "change",
    [
        {"format": "trader.sbox-init-request.v2"},
        {"state_id": "0" * 32},
        {"state_id": STATE_ID.upper()},
        {"state_id": 7},
        {"intent_sha256": INTENT_SHA[:-1]},
        {"intent_sha256": None},
        {"path": "/data/sb/releases/INIT_INTENT"},
        {"expected_sha256": PINS_SHA},
        {"ok": True},
    ],
)
def test_an_init_request_outside_the_closed_form_is_refused(change: dict[str, object]) -> None:
    payload = {**_request(), **change}
    with pytest.raises(StateBindingError, match=r"^init request refused$"):
        sb.decode_init_request(payload)


def test_an_init_request_missing_a_field_or_not_a_dict_is_refused() -> None:
    for name in ("format", "state_id", "intent_sha256"):
        payload = _request()
        del payload[name]
        with pytest.raises(StateBindingError, match=r"^init request refused$"):
            sb.decode_init_request(payload)
    with pytest.raises(StateBindingError, match=r"^init request refused$"):
        sb.decode_init_request(MappingProxyType(_request()))


def test_an_oversized_inner_init_request_is_refused() -> None:
    payload = {**_request(), "intent_sha256": "a" * 2000}
    with pytest.raises(StateBindingError, match=r"^init request refused$"):
        sb.decode_init_request(payload)


@pytest.mark.parametrize("value", [object(), float("nan"), b"bytes"])
def test_an_inner_init_request_that_is_not_json_text_is_refused(value: object) -> None:
    """Review F2: the inner-size measurement itself refuses a non-JSON value."""
    payload = {**_request(), "intent_sha256": value}
    with pytest.raises(StateBindingError, match=r"^init payload refused$"):
        sb.decode_init_request(payload)


def _result(**change: object) -> sb.InitResult:
    values: dict[str, object] = {
        "state_id": STATE_ID,
        "intent_sha256": INTENT_SHA,
        "sbox_db_genesis_sha256": GENESIS_SHA,
        "pins_sha256": PINS_SHA,
        "vault_generation": 3,
    }
    values.update(change)
    return sb.InitResult(**values)  # type: ignore[arg-type]


def test_the_bound_result_is_the_exact_closed_inner_object() -> None:
    payload = sb.encode_init_result(_result())
    assert payload == {
        "format": "trader.sbox-init-result.v1",
        "intent_sha256": INTENT_SHA,
        "pins_sha256": PINS_SHA,
        "result": "BOUND",
        "sbox_db_genesis_sha256": GENESIS_SHA,
        "state_id": STATE_ID,
        "vault_generation": 3,
    }
    assert set(payload) == sb.INIT_RESULT_FIELDS
    assert len(_text(payload)) <= sb.MAX_INIT_INNER_BYTES


@pytest.mark.parametrize(
    "change",
    [
        {"sbox_db_genesis_sha256": GENESIS},
        {"sbox_db_genesis_sha256": "x" * 64},
        {"state_id": "0" * 32},
        {"pins_sha256": ""},
        {"vault_generation": 0},
        {"vault_generation": True},
        {"vault_generation": 1.0},
    ],
)
def test_a_result_outside_the_closed_form_is_never_built(change: dict[str, object]) -> None:
    with pytest.raises(StateBindingError, match=r"^init result refused$"):
        _result(**change)


def test_only_an_init_result_is_encoded() -> None:
    with pytest.raises(StateBindingError, match=r"^init result refused$"):
        sb.encode_init_result({"result": "BOUND"})  # type: ignore[arg-type]


def test_state_binding_pins_its_subject_constants() -> None:
    assert GENESIS == "0000000000000000000000000000000000000000000000000000000000000000"
    assert sb.MAX_RECORD_BYTES == 1024
