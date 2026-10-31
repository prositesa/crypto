"""Authenticated opaque bytes only; public synthetic fixtures, never JSON validation."""

import ast
import dataclasses
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from trader.admin.vault import fileformat as m
from trader.admin.vault.errors import (
    VaultFileCorruptError,
    VaultFormatError,
    VaultKeyMissingError,
    VaultKeyWrongError,
    VaultUnavailableError,
)
from trader.admin.vault.fileformat import MAX_FILE_BYTES, Subkeys, derive, read_header
from trader.admin.vault.vaultkey import VaultKey

PUBLIC_MASTER = bytes(range(32))
PUBLIC_NONCE = bytes(range(12))
PUBLIC_PAYLOAD = b"public opaque canary, not JSON"

# Public deterministic full-envelope KAT; independent HMAC/exact-offset construction.
PUBLIC_GOLDEN = bytes.fromhex(
    "54 52 44 56 41 55 4c 54 00 01 00 01 00 01 00 00 db cc f2 d6 00 e4 c0 4f "
    "13 31 7f 73 4c 82 57 56 00 00 00 00 00 00 00 07 00 00 00 00 00 00 00 09 "
    "00 01 02 03 04 05 06 07 08 09 0a 0b 00 00 00 2e a0 f3 67 92 63 0e 45 b1 "
    "60 42 e4 eb 50 d3 9b e7 9d bb f2 af 6a 86 0a f3 c3 58 a7 c2 ee e7 0d 1b "
    "74 a1 9e fd 21 4b 63 df d6 68 bb 57 ae 0e "
)


def bundle(reverse: bool = False) -> Subkeys:
    return derive(VaultKey(bytes(reversed(range(32))) if reverse else PUBLIC_MASTER))


def nonce(size: int) -> bytes:
    assert size == 12
    return PUBLIC_NONCE


def seal(payload: bytes = PUBLIC_PAYLOAD, key: Subkeys | None = None) -> bytes:
    return m.seal_payload(bundle() if key is None else key, payload, 7, 9, nonce)


def closed(error: BaseException) -> None:
    assert error.__context__ is None
    assert error.__cause__ is None
    assert PUBLIC_PAYLOAD.decode() not in str(error)
    trace = error.__traceback__
    while trace is not None:
        if trace.tb_frame.f_code.co_filename == m.__file__:
            values = trace.tb_frame.f_locals
            assert PUBLIC_PAYLOAD.decode() not in repr(values)
            assert PUBLIC_MASTER.hex() not in repr(values)
            assert "data" not in values
            assert "payload" not in values
            assert "candidates" not in values
            assert "nonce_source" not in values
        trace = trace.tb_next


def test_independent_fixed_offset_header_and_ciphertext_golden() -> None:
    key = bundle()
    # Independent field offsets, never the producer Struct or dataclass serializer.
    header = (
        b"TRDVAULT"
        + (1).to_bytes(2, "big") * 3
        + bytes(2)
        + key.key_id
        + (7).to_bytes(8, "big")
        + (9).to_bytes(8, "big")
        + PUBLIC_NONCE
        + (len(PUBLIC_PAYLOAD) + 16).to_bytes(4, "big")
    )
    assert len(header) == 64
    expected = header + key.index.encrypt(PUBLIC_NONCE, PUBLIC_PAYLOAD, header)
    actual = seal(key=key)
    assert actual == expected
    assert actual == PUBLIC_GOLDEN
    parsed, payload, chosen = m.open_payload(actual, (key,))
    assert parsed == read_header(actual)
    assert payload == PUBLIC_PAYLOAD
    assert chosen is key
    assert parsed.body_len == len(PUBLIC_PAYLOAD) + 16


@pytest.mark.parametrize("payload", [b"", PUBLIC_PAYLOAD, bytes(range(256)), b"\xff\x00not-json"])
def test_opaque_payload_roundtrips_without_json_or_entry_claim(
    payload: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The consolidated module also owns the index layer. Opaque operations must
    # still roundtrip arbitrary bytes without invoking any of those higher layers.
    higher_layer_calls: list[str] = []

    def forbidden(*_: object, **__: object) -> None:
        higher_layer_calls.append("index-or-entry")
        raise AssertionError("opaque operations must not enter the index/entry layer")

    for name in ("make_index", "decode_index", "open_entry_record"):
        monkeypatch.setattr(m, name, forbidden)
    key = bundle()
    data = seal(payload, key)
    assert m.open_payload(data, (key,))[1] == payload
    assert len(data) == 64 + len(payload) + 16
    assert higher_layer_calls == []
    assert not hasattr(m, "seal_file")
    assert not hasattr(m, "open_file")


@pytest.mark.parametrize("order", [0, 1])
def test_current_next_candidate_selection_returns_the_authenticated_owner(order: int) -> None:
    current, next_key = bundle(), bundle(reverse=True)
    data = seal(key=next_key)
    candidates = (current, next_key) if order == 0 else (next_key, current)
    assert m.open_payload(data, candidates)[2] is next_key
    assert m.open_payload(data, candidates)[1] == PUBLIC_PAYLOAD


def test_matching_failure_is_corrupt_and_later_match_may_authenticate() -> None:
    actual = bundle()
    wrong = bundle(reverse=True)
    wrong_same_id = Subkeys(actual.key_id, wrong.index, wrong.entry)
    data = seal(key=actual)
    with pytest.raises(VaultFileCorruptError, match="FILE_CORRUPT") as caught:
        m.open_payload(data, (wrong_same_id,))
    closed(caught.value)
    assert m.open_payload(data, (wrong_same_id, actual))[2] is actual


def test_empty_candidates_missing_unmatched_id_wrong_and_neither_authenticates_a_cause() -> None:
    data = seal()
    with pytest.raises(VaultKeyMissingError, match="KEY_MISSING") as missing:
        m.open_payload(data, ())
    closed(missing.value)
    with pytest.raises(VaultKeyWrongError, match="KEY_WRONG") as wrong:
        m.open_payload(data, (bundle(reverse=True),))
    closed(wrong.value)
    changed = data[:16] + bytes(16) + data[32:]
    with pytest.raises(VaultKeyWrongError, match="KEY_WRONG"):
        m.open_payload(changed, (bundle(),))


@pytest.mark.parametrize("data", [None, False, 64, "public", bytearray(80), memoryview(bytes(80))])
def test_original_parser_runs_before_candidate_validation(data: Any) -> None:
    with pytest.raises(VaultFileCorruptError, match="FILE_CORRUPT") as caught:
        m.open_payload(data, None)  # type: ignore[arg-type]
    closed(caught.value)


@pytest.mark.parametrize("offset", [0, 8, 10, 12, 14])
def test_unsupported_ids_precede_invalid_candidates(
    offset: int,
) -> None:
    data = bytearray(seal())
    data[offset] ^= 128
    with pytest.raises(VaultFormatError, match="FORMAT_UNSUPPORTED") as caught:
        m.open_payload(bytes(data), None)  # type: ignore[arg-type]
    closed(caught.value)


@pytest.mark.parametrize("candidates", [None, [], [None], (None,), (False,), (b"public",)])
def test_candidate_container_and_elements_must_have_exact_closed_shape(candidates: Any) -> None:
    with pytest.raises(VaultUnavailableError, match="vault payload open refused") as caught:
        m.open_payload(seal(), candidates)
    assert type(caught.value) is VaultUnavailableError
    closed(caught.value)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("key_id", bytes(15)),
        ("key_id", bytearray(16)),
        ("index", None),
        ("entry", None),
    ],
)
def test_invalid_bundle_fields_refuse_both_directions_before_nonce(field: str, value: Any) -> None:
    key = bundle()
    valid = seal(key=key)
    object.__setattr__(key, field, value)
    calls = []

    def source(size: int) -> bytes:
        calls.append(size)
        return PUBLIC_NONCE

    with pytest.raises(VaultUnavailableError, match="vault payload seal refused") as caught:
        m.seal_payload(key, PUBLIC_PAYLOAD, 7, 9, source)
    closed(caught.value)
    assert calls == []
    with pytest.raises(VaultUnavailableError, match="vault payload open refused") as opened:
        m.open_payload(valid, (key,))
    closed(opened.value)


def test_shared_aead_owner_and_bundle_subclass_are_refused() -> None:
    key = bundle()
    object.__setattr__(key, "entry", key.index)
    with pytest.raises(VaultUnavailableError, match="vault payload seal refused"):
        seal(key=key)

    class Foreign(Subkeys):
        pass

    other = bundle()
    foreign = Foreign(other.key_id, other.index, other.entry)
    with pytest.raises(VaultUnavailableError, match="vault payload open refused"):
        m.open_payload(seal(key=other), (foreign,))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("subkeys", None),
        ("subkeys", PUBLIC_MASTER),
        ("payload", None),
        ("payload", bytearray(32)),
        ("payload", memoryview(bytes(32))),
        ("payload", "public"),
        ("payload", 32),
        ("generation", False),
        ("generation", -1),
        ("generation", 2**64),
        ("generation", 1.0),
        ("generation", "public"),
        ("now_ns", True),
        ("now_ns", -1),
        ("now_ns", 2**64),
        ("now_ns", 1.0),
        ("nonce_source", None),
        ("nonce_source", 12),
    ],
)
def test_seal_native_input_refusals_are_fixed_and_drop_owned_locals(field: str, value: Any) -> None:
    args: dict[str, Any] = {
        "subkeys": bundle(),
        "payload": PUBLIC_PAYLOAD,
        "generation": 7,
        "now_ns": 9,
        "nonce_source": nonce,
    }
    args[field] = value
    with pytest.raises(VaultUnavailableError, match="vault payload seal refused") as caught:
        m.seal_payload(**args)
    closed(caught.value)


@pytest.mark.parametrize(
    ("generation", "now_ns"), [(0, 0), (0, 2**64 - 1), (2**64 - 1, 0), (2**64 - 1, 2**64 - 1)]
)
def test_u64_endpoints_add_no_clock_policy(generation: int, now_ns: int) -> None:
    key = bundle()
    data = m.seal_payload(key, b"", generation, now_ns, nonce)
    header, payload, chosen = m.open_payload(data, (key,))
    assert header.generation == generation
    assert header.written_utc_ns == now_ns
    assert payload == b""
    assert chosen is key


@pytest.mark.parametrize(
    "value",
    [
        None,
        False,
        12,
        "public",
        b"",
        bytes(11),
        bytes(13),
        bytes(64),
        bytearray(12),
        memoryview(bytes(12)),
    ],
)
def test_nonce_source_called_once_for_twelve_and_bad_native_shape_is_closed(value: Any) -> None:
    calls = []

    def source(size: int) -> Any:
        calls.append(size)
        return value

    with pytest.raises(VaultUnavailableError, match="vault payload seal refused") as caught:
        m.seal_payload(bundle(), PUBLIC_PAYLOAD, 7, 9, source)
    assert calls == [12]
    closed(caught.value)


def test_success_calls_nonce_once_and_callback_error_loses_text_and_context() -> None:
    calls = []

    def source(size: int) -> bytes:
        calls.append(size)
        return PUBLIC_NONCE

    key = bundle()
    data = m.seal_payload(key, PUBLIC_PAYLOAD, 7, 9, source)
    assert calls == [12]
    assert m.open_payload(data, (key,))[1] == PUBLIC_PAYLOAD

    def failure(_size: int) -> bytes:
        raise RuntimeError(PUBLIC_PAYLOAD.decode())

    with pytest.raises(VaultUnavailableError, match="vault payload seal refused") as caught:
        m.seal_payload(key, PUBLIC_PAYLOAD, 7, 9, failure)
    closed(caught.value)


def test_nonce_callback_cannot_replace_validated_id_or_dispatch_payload_to_donor() -> None:
    key = bundle()
    original = Subkeys(key.key_id, key.index, key.entry)
    called: list[bytes] = []
    nonce_calls: list[int] = []

    class Donor:
        def encrypt(self, observed_nonce: bytes, plaintext: bytes, aad: bytes) -> bytes:
            called.append(plaintext)
            return original.index.encrypt(observed_nonce, plaintext, aad)

    def replace(size: int) -> bytes:
        nonce_calls.append(size)
        object.__setattr__(key, "key_id", b"Q" * 16)
        object.__setattr__(key, "index", Donor())
        return PUBLIC_NONCE

    data = m.seal_payload(key, PUBLIC_PAYLOAD, 7, 9, replace)
    assert nonce_calls == [12]
    assert called == []
    assert read_header(data).key_id == original.key_id
    parsed, payload, chosen = m.open_payload(data, (original,))
    assert parsed.key_id == original.key_id
    assert payload == PUBLIC_PAYLOAD
    assert chosen is original


def test_hostile_bytes_lengths_are_rejected_without_dispatch() -> None:
    class Hostile(bytes):
        def __len__(self) -> int:
            raise AssertionError("must never dispatch a subclass length")

    with pytest.raises(VaultUnavailableError, match="vault payload seal refused"):
        m.seal_payload(bundle(), Hostile(PUBLIC_PAYLOAD), 7, 9, nonce)
    with pytest.raises(VaultUnavailableError, match="vault payload seal refused"):
        m.seal_payload(bundle(), PUBLIC_PAYLOAD, 7, 9, lambda _: Hostile(PUBLIC_NONCE))
    with pytest.raises(VaultFileCorruptError, match="FILE_CORRUPT"):
        m.open_payload(Hostile(seal()), ())


def test_documented_physical_mib_limit_includes_header_and_tag_before_nonce() -> None:
    key = bundle()
    payload = b"P" * (MAX_FILE_BYTES - 64 - 16)
    data = seal(payload, key)
    assert len(data) == MAX_FILE_BYTES
    assert m.open_payload(data, (key,))[1] == payload
    calls = []

    def source(size: int) -> bytes:
        calls.append(size)
        return PUBLIC_NONCE

    with pytest.raises(VaultUnavailableError, match="vault payload seal refused"):
        m.seal_payload(key, payload + b"P", 7, 9, source)
    assert calls == []
    with pytest.raises(VaultFileCorruptError, match="FILE_CORRUPT"):
        m.open_payload(data + b"P", ())


def test_every_truncation_extra_and_wrong_body_length_is_corrupt() -> None:
    key = bundle()
    data = seal(key=key)
    for cut in range(len(data)):
        with pytest.raises(VaultFileCorruptError, match="FILE_CORRUPT"):
            m.open_payload(data[:cut], (key,))
    with pytest.raises(VaultFileCorruptError, match="FILE_CORRUPT"):
        m.open_payload(data + b"X", (key,))
    with pytest.raises(VaultFileCorruptError, match="FILE_CORRUPT"):
        m.open_payload(data[:60] + bytes(4) + data[64:], (key,))
    # Pure parser still permits structurally matching zero/short bodies; auth refuses.
    for size in (0, 1, 15):
        short = data[:60] + size.to_bytes(4, "big") + bytes(size)
        assert read_header(short).body_len == size
        with pytest.raises(VaultFileCorruptError, match="FILE_CORRUPT"):
            m.open_payload(short, (key,))


@pytest.mark.parametrize(
    ("start", "end"), [(32, 40), (40, 48), (48, 60), (64, 64 + len(PUBLIC_PAYLOAD) + 16)]
)
def test_all_bits_of_generation_time_nonce_body_authenticate(start: int, end: int) -> None:
    key = bundle()
    data = seal(key=key)
    for offset in range(start, min(end, len(data))):
        for bit in range(8):
            changed = bytearray(data)
            changed[offset] ^= 1 << bit
            with pytest.raises(VaultFileCorruptError, match="FILE_CORRUPT") as caught:
                m.open_payload(bytes(changed), (key,))
            closed(caught.value)


def test_no_clock_io_json_environment_export_or_other_project_imports() -> None:
    source = ast.parse(Path(m.__file__).read_text(encoding="utf-8"))
    function_names = [
        "_callable",
        "_payload_uint64",
        "_refuse_open",
        "_valid_subkeys",
        "open_payload",
        "seal_payload",
    ]
    selected: list[ast.stmt] = [
        node
        for node in source.body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in function_names
    ]
    assert {
        node.name for node in selected if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    } == set(function_names)
    tree = ast.Module(body=selected, type_ignores=[])
    calls = {
        n.func.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    }
    assert not calls.intersection(
        {
            "open",
            "print",
            "eval",
            "exec",
            "getattr",
            "setattr",
            "HKDF",
            "derive",
            "encode_index",
            "decode_index",
        }
    )
    assert not any(
        isinstance(n, ast.Attribute)
        and n.attr in {"render_text", "environ", "getenv", "write_bytes", "read_bytes", "time_ns"}
        for n in ast.walk(tree)
    )
    assert dataclasses.is_dataclass(Subkeys)
    assert type(bundle().index) is AESGCM
