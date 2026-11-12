"""FN32 `.tbk1` encrypted backup container framing tests.

Every control runs the real framing with the real AESGCM (cryptography, from the shared venv) on
concrete bytes and compares the actual output or the actual closed refusal code. Each guard has
at least one source mutant that must turn its control RED (AGENTS lesson 81): the mutant is the
real module source with exact text replacements, imported from a temporary file. The two plan
mutants are "the AAD without the last-flag" and "the nonce reused" (a recording AEAD refuses a
nonce it has already been given). Two independent guards against reordering (the index in the
nonce and in the AAD) are mutated together (lesson 46).
"""

import ast
import dataclasses
import importlib.util
import struct
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from tests.conftest import PROJECT_ROOT
from trader_domain import backup_container

_SOURCE = PROJECT_ROOT / "src" / "trader_domain" / "backup_container.py"
_KEY = bytes(range(32))
_OTHER_KEY = bytes(range(1, 33))
_KEY_ID = b"K" * 16
_OTHER_KEY_ID = b"Q" * 16
_SALT = b"S" * 16
_CREATED = 1_700_000_000_000
_RELEASE = (0, 3, 1)
_CHUNK = 8
_TAG = 16
_STRIDE = _CHUNK + _TAG
_HEADER = 64
_MIB4 = 4 * 1024 * 1024
_MARKER = b"payload-marker-must-never-leak"

Control = Callable[[ModuleType], None]
Edits = tuple[tuple[str, str], ...]


class RecordingAead:
    """Real AESGCM that refuses any nonce it has already been given for encryption."""

    def __init__(self, key: bytes) -> None:
        self._inner = AESGCM(key)
        self.nonces: list[bytes] = []

    def encrypt(self, nonce: bytes, data: bytes, associated_data: bytes, /) -> bytes:
        if nonce in self.nonces:
            raise AssertionError("nonce reused")
        self.nonces.append(nonce)
        return self._inner.encrypt(nonce, data, associated_data)

    def decrypt(self, nonce: bytes, data: bytes, associated_data: bytes, /) -> bytes:
        return self._inner.decrypt(nonce, data, associated_data)


class LyingAead:
    """An AEAD owner that breaks the length contract on both sides."""

    def encrypt(self, nonce: bytes, data: bytes, associated_data: bytes, /) -> bytes:
        del nonce, associated_data
        return data

    def decrypt(self, nonce: bytes, data: bytes, associated_data: bytes, /) -> bytes:
        del nonce, associated_data
        return data


class BytearrayAead:
    """Real AESGCM whose results come back as bytearray: the right length, not native bytes."""

    def __init__(self, key: bytes) -> None:
        self._inner = AESGCM(key)

    def encrypt(self, nonce: bytes, data: bytes, associated_data: bytes, /) -> bytearray:
        return bytearray(self._inner.encrypt(nonce, data, associated_data))

    def decrypt(self, nonce: bytes, data: bytes, associated_data: bytes, /) -> bytearray:
        return bytearray(self._inner.decrypt(nonce, data, associated_data))


def _header(m: ModuleType, **overrides: Any) -> Any:
    fields: dict[str, Any] = {
        "key_id": _KEY_ID,
        "created_utc_ms": _CREATED,
        "release": _RELEASE,
        "salt": _SALT,
        "chunk_bytes": _CHUNK,
    }
    fields.update(overrides)
    return m.BackupHeader(**fields)


def _typed_header() -> backup_container.BackupHeader:
    return backup_container.BackupHeader(
        key_id=_KEY_ID, created_utc_ms=_CREATED, release=_RELEASE, salt=_SALT, chunk_bytes=_CHUNK
    )


def _payload(size: int) -> bytes:
    return bytes((index * 7 + 3) % 251 for index in range(size))


def _seal(m: ModuleType, payload: bytes) -> bytes:
    blob = m.seal_container(payload, _header(m), AESGCM(_KEY))
    assert type(blob) is bytes
    return blob


def _open(m: ModuleType, blob: bytes) -> bytes:
    header, payload = m.open_container(blob, AESGCM(_KEY), key_id=_KEY_ID)
    assert header == _header(m)
    assert type(payload) is bytes
    return payload


def _code(m: ModuleType, call: Callable[[], object]) -> str:
    with pytest.raises(m.BackupContainerError) as caught:
        call()
    error = caught.value
    assert type(error) is m.BackupContainerError
    assert error.args == (error.code.value,)
    return str(error.code.value)


def _refuse(m: ModuleType, blob: object, *, key: bytes = _KEY, key_id: object = _KEY_ID) -> str:
    return _code(m, partial(m.open_container, blob, AESGCM(key), key_id=key_id))


def _record(blob: bytes, index: int) -> bytes:
    start = _HEADER + index * _STRIDE
    return blob[start : start + _STRIDE]


# --- controls ---------------------------------------------------------------------------------


def round_trip_at_chunk_edges(m: ModuleType) -> None:
    for size in (0, 1, _CHUNK - 1, _CHUNK, _CHUNK + 1, 3 * _CHUNK):
        payload = _payload(size)
        blob = _seal(m, payload)
        records = max(1, -(-size // _CHUNK))
        assert len(blob) == _HEADER + size + records * _TAG
        assert _open(m, blob) == payload


def boundary_truncation_and_missing_last_refused(m: ModuleType) -> None:
    blob = _seal(m, _payload(3 * _CHUNK + 2))
    assert _refuse(m, blob[: _HEADER + 3 * _STRIDE]) == "AUTH_FAILED"
    two_full = _seal(m, _payload(2 * _CHUNK))
    assert _refuse(m, two_full[: _HEADER + _STRIDE]) == "AUTH_FAILED"
    assert _refuse(m, blob[:-1]) == "AUTH_FAILED"


def nonces_are_never_reused(m: ModuleType) -> None:
    aead = RecordingAead(_KEY)
    payload = _payload(4 * _CHUNK + 1)
    blob = m.seal_container(payload, _header(m), aead)
    assert aead.nonces == [index.to_bytes(12, "big") for index in range(5)]
    assert m.open_container(blob, aead, key_id=_KEY_ID) == (_header(m), payload)


def reorder_refused(m: ModuleType) -> None:
    blob = _seal(m, _payload(3 * _CHUNK + 1))
    swapped = blob[:_HEADER] + _record(blob, 1) + _record(blob, 0) + blob[_HEADER + 2 * _STRIDE :]
    assert len(swapped) == len(blob)
    assert swapped != blob
    assert _refuse(m, swapped) == "AUTH_FAILED"


def wrong_key_is_a_closed_auth_failure(m: ModuleType) -> None:
    blob = _seal(m, _MARKER)
    with pytest.raises(m.BackupContainerError) as caught:
        m.open_container(blob, AESGCM(_OTHER_KEY), key_id=_KEY_ID)
    error = caught.value
    assert error.args == ("AUTH_FAILED",)
    assert error.__cause__ is None
    assert error.__suppress_context__ is True
    assert _MARKER.decode("ascii") not in repr(error) + str(error)


def foreign_key_id_refused(m: ModuleType) -> None:
    blob = _seal(m, _payload(5))
    assert _refuse(m, blob, key_id=_OTHER_KEY_ID) == "KEY_ID_MISMATCH"
    flipped = bytearray(blob)
    flipped[12] ^= 0x01
    assert _refuse(m, bytes(flipped)) == "KEY_ID_MISMATCH"


def header_change_refused(m: ModuleType) -> None:
    blob = _seal(m, _payload(2 * _CHUNK + 3))
    assert _open(m, blob) == _payload(2 * _CHUNK + 3)
    # created_utc_ms, release major, release patch, chunk_bytes, salt
    for offset in (29, 37, 41, 45, 50):
        flipped = bytearray(blob)
        flipped[offset] ^= 0x01
        assert _refuse(m, bytes(flipped)) == "AUTH_FAILED"


def short_tail_and_trailing_bytes_refused(m: ModuleType) -> None:
    full = _seal(m, _payload(_CHUNK))
    assert _refuse(m, full + b"x") == "TRUNCATED"
    assert _refuse(m, full[:_HEADER]) == "TRUNCATED"
    assert _refuse(m, full[: _HEADER - 1]) == "TRUNCATED"
    short = _seal(m, _payload(3))
    assert _refuse(m, short + b"x") == "AUTH_FAILED"
    assert _refuse(m, short + _record(full, 0)) == "AUTH_FAILED"
    assert _refuse(m, full + _record(full, 0)) == "AUTH_FAILED"


def header_grammar_refused(m: ModuleType) -> None:
    good = m.encode_header(_header(m))
    assert m.decode_header(good) == _header(m)

    def patched(fmt: str, offset: int, value: int | bytes) -> bytes:
        data = bytearray(good)
        struct.pack_into(fmt, data, offset, value)
        return bytes(data)

    for data in (
        patched(">8s", 0, b"TRDTBK2\x00"),
        patched(">H", 8, 2),
        patched(">H", 10, 1),
        patched(">H", 62, 1),
        patched(">I", 42, 0),
        patched(">I", 42, _MIB4 + 1),
        good[:-1],
        good + b"\x00",
    ):
        assert _code(m, partial(m.decode_header, data)) == "HEADER_GRAMMAR"
    assert _code(m, partial(m.decode_header, bytearray(good))) == "INPUT_TYPE"


def header_fields_validated(m: ModuleType) -> None:
    assert _header(m, chunk_bytes=_MIB4).chunk_bytes == _MIB4
    assert _header(m, chunk_bytes=1).chunk_bytes == 1
    assert _header(m, release=(65535, 0, 0)).release == (65535, 0, 0)
    assert _header(m, created_utc_ms=2**64 - 1).created_utc_ms == 2**64 - 1
    for overrides in (
        {"key_id": b"K" * 15},
        {"key_id": bytearray(_KEY_ID)},
        {"created_utc_ms": -1},
        {"created_utc_ms": 2**64},
        {"created_utc_ms": True},
        {"release": (0, 3)},
        {"release": [0, 3, 1]},
        {"release": (0, 3, -1)},
        {"release": (0, 3, 65536)},
        {"release": (0, 3, True)},
        {"salt": b"S" * 17},
        {"chunk_bytes": 0},
        {"chunk_bytes": _MIB4 + 1},
        {"chunk_bytes": True},
    ):
        assert _code(m, partial(_header, m, **overrides)) == "HEADER_FIELDS"


def wire_layout_matches_the_documented_bytes(m: ModuleType) -> None:
    encoded = m.encode_header(_header(m))
    documented = (
        b"TRDTBK1\x00",
        b"\x00\x01",
        b"\x00\x00",
        _KEY_ID,
        _CREATED.to_bytes(8, "big"),
        b"\x00\x00\x00\x03\x00\x01",
        _CHUNK.to_bytes(4, "big"),
        _SALT,
        b"\x00\x00",
    )
    assert encoded == b"".join(documented)
    assert len(encoded) == _HEADER
    assert m.chunk_nonce(0) == bytes(12)
    assert m.chunk_nonce(1) == bytes(11) + b"\x01"
    assert m.chunk_nonce(2**32 - 1) == bytes(8) + b"\xff" * 4
    assert m.chunk_aad(encoded, 2, last=True) == encoded + bytes(7) + b"\x02\x01"
    assert m.chunk_aad(encoded, 2, last=False) == encoded + bytes(7) + b"\x02\x00"
    payload = _payload(_CHUNK + 1)
    blob = _seal(m, payload)
    assert blob[:_HEADER] == encoded
    first = AESGCM(_KEY).decrypt(bytes(12), _record(blob, 0), encoded + bytes(8) + b"\x00")
    assert first == payload[:_CHUNK]
    tail_nonce = bytes(11) + b"\x01"
    tail = AESGCM(_KEY).decrypt(
        tail_nonce, blob[_HEADER + _STRIDE :], encoded + bytes(7) + b"\x01\x01"
    )
    assert tail == payload[_CHUNK:]
    assert _code(m, partial(m.chunk_nonce, 2**32)) == "INDEX_RANGE"
    assert _code(m, partial(m.chunk_nonce, -1)) == "INDEX_RANGE"
    for index in (True, 1.0, "1", None):
        assert _code(m, partial(m.chunk_nonce, index)) == "INPUT_TYPE"
    assert _code(m, partial(m.chunk_aad, encoded, 0, last=1)) == "INPUT_TYPE"
    assert _code(m, partial(m.chunk_aad, encoded[:-1], 0, last=True)) == "HEADER_GRAMMAR"


def native_inputs_required(m: ModuleType) -> None:
    payload = _payload(3)
    header = _header(m)
    seal = partial(m.seal_container, bytearray(payload), header, AESGCM(_KEY))
    assert _code(m, seal) == "INPUT_TYPE"
    lookalike = SimpleNamespace(
        key_id=_KEY_ID, created_utc_ms=_CREATED, release=_RELEASE, salt=_SALT, chunk_bytes=_CHUNK
    )
    seal = partial(m.seal_container, payload, lookalike, AESGCM(_KEY))
    assert _code(m, seal) == "INPUT_TYPE"
    blob = _seal(m, payload)
    assert _refuse(m, blob, key_id=b"K" * 15) == "INPUT_TYPE"
    assert _refuse(m, bytearray(blob)) == "INPUT_TYPE"
    assert _refuse(m, None) == "INPUT_TYPE"
    assert _code(m, partial(m.split_chunks, b"", 0)) == "HEADER_FIELDS"


def aead_length_contract_enforced(m: ModuleType) -> None:
    payload = _payload(3)
    header = _header(m)
    assert _code(m, partial(m.seal_container, payload, header, LyingAead())) == "AEAD_CONTRACT"
    blob = _seal(m, payload)
    open_lying = partial(m.open_container, blob, LyingAead(), key_id=_KEY_ID)
    assert _code(m, open_lying) == "AEAD_CONTRACT"
    seal_bytearray = partial(m.seal_container, payload, header, BytearrayAead(_KEY))
    assert _code(m, seal_bytearray) == "AEAD_CONTRACT"
    open_bytearray = partial(m.open_container, blob, BytearrayAead(_KEY), key_id=_KEY_ID)
    assert _code(m, open_bytearray) == "AEAD_CONTRACT"


_CONTROLS: tuple[Control, ...] = (
    round_trip_at_chunk_edges,
    boundary_truncation_and_missing_last_refused,
    nonces_are_never_reused,
    reorder_refused,
    wrong_key_is_a_closed_auth_failure,
    foreign_key_id_refused,
    header_change_refused,
    short_tail_and_trailing_bytes_refused,
    header_grammar_refused,
    header_fields_validated,
    wire_layout_matches_the_documented_bytes,
    native_inputs_required,
    aead_length_contract_enforced,
)

_IF_FALSE = "    if False:\n"
_FIELD_IF_FALSE = "        if False:\n"
_AAD_RETURN = (
    "    return header_bytes + _INDEX.pack(_index(index)) + (_LAST if last else _NOT_LAST)\n"
)
_NONCE_RETURN = 'return _index(index).to_bytes(NONCE_BYTES, "big")'
_AUTH_RAISE = "raise BackupContainerError(ContainerCode.AUTH_FAILED) from None"
_NATIVE = "    return type(value) is bytes and len(value) == size\n"
_U16 = "    return type(value) is int and 0 <= value < _U16_LIMIT\n"
_CHUNK_SIZE = "    return type(value) is int and 1 <= value <= MAX_CHUNK_BYTES\n"
_OPEN_INPUT = "    if type(data) is not bytes or not _native(key_id, KEY_ID_BYTES):\n"
_SEAL_CONTRACT = "if type(record) is not bytes or len(record) != len(chunk) + TAG_BYTES:"
_OPEN_CONTRACT = "if type(chunk) is not bytes or len(chunk) != len(record) - TAG_BYTES:"

_MUTANTS: tuple[tuple[Edits, Control], ...] = (
    ((("count = max(1, ", "count = max(0, "),), round_trip_at_chunk_edges),
    (
        (("    stride = chunk_bytes + TAG_BYTES\n", "    stride = chunk_bytes + TAG_BYTES + 1\n"),),
        round_trip_at_chunk_edges,
    ),
    # Plan mutant 1: the AAD without the last-flag.
    (
        ((_AAD_RETURN, "    return header_bytes + _INDEX.pack(_index(index))\n"),),
        boundary_truncation_and_missing_last_refused,
    ),
    # Plan mutant 2: the nonce reused.
    (
        (
            (
                "record = aead.encrypt(chunk_nonce(index), chunk, aad)",
                "record = aead.encrypt(chunk_nonce(0), chunk, aad)",
            ),
        ),
        nonces_are_never_reused,
    ),
    (((_NONCE_RETURN, "return bytes(NONCE_BYTES)"),), nonces_are_never_reused),
    # The index is in the nonce AND in the AAD: reordering is accepted only without both.
    (
        (
            (_NONCE_RETURN, "return bytes(NONCE_BYTES)"),
            ("_INDEX.pack(_index(index))", "_INDEX.pack(0)"),
        ),
        reorder_refused,
    ),
    (((_AUTH_RAISE, "raise"),), wrong_key_is_a_closed_auth_failure),
    (((_AUTH_RAISE, "continue"),), wrong_key_is_a_closed_auth_failure),
    (
        (("ContainerCode.AUTH_FAILED) from None", "ContainerCode.AUTH_FAILED)"),),
        wrong_key_is_a_closed_auth_failure,
    ),
    ((("    if header.key_id != key_id:\n", _IF_FALSE),), foreign_key_id_refused),
    (
        (("    return header_bytes + _INDEX.pack(", "    return _INDEX.pack("),),
        header_change_refused,
    ),
    (
        (("    if len(records[-1]) < TAG_BYTES:\n", _IF_FALSE),),
        short_tail_and_trailing_bytes_refused,
    ),
    ((("    if len(body) < TAG_BYTES:\n", _IF_FALSE),), short_tail_and_trailing_bytes_refused),
    (
        (
            (
                "        raise BackupContainerError(ContainerCode.TRUNCATED)\n    return records\n",
                "        records = records[:-1]\n    return records\n",
            ),
        ),
        short_tail_and_trailing_bytes_refused,
    ),
    ((("    if len(data) < HEADER_BYTES:\n", _IF_FALSE),), short_tail_and_trailing_bytes_refused),
    ((("        magic != MAGIC\n", "        False\n"),), header_grammar_refused),
    ((("        or version != FORMAT_VERSION\n", "        or False\n"),), header_grammar_refused),
    ((("        or flags != 0\n", "        or False\n"),), header_grammar_refused),
    ((("        or reserved != 0\n", "        or False\n"),), header_grammar_refused),
    (
        (("        or not _chunk_size(chunk_bytes)\n", "        or False\n"),),
        header_grammar_refused,
    ),
    ((("    if len(data) != HEADER_BYTES:\n", _IF_FALSE),), header_grammar_refused),
    ((("    if type(data) is not bytes:\n", _IF_FALSE),), header_grammar_refused),
    (
        (("        if not _native(self.key_id, KEY_ID_BYTES):\n", _FIELD_IF_FALSE),),
        header_fields_validated,
    ),
    (((_NATIVE, "    return len(value) == size\n"),), header_fields_validated),
    (((_NATIVE, "    return type(value) is bytes\n"),), header_fields_validated),
    (
        (
            (
                "if type(self.created_utc_ms) is not int or",
                "if type(self.created_utc_ms) is bool and",
            ),
        ),
        header_fields_validated,
    ),
    (
        (("not 0 <= self.created_utc_ms < _U64_LIMIT", "self.created_utc_ms < 0"),),
        header_fields_validated,
    ),
    (
        (("not 0 <= self.created_utc_ms < _U64_LIMIT", "not self.created_utc_ms < _U64_LIMIT"),),
        header_fields_validated,
    ),
    ((("        if not _release(self.release):\n", _FIELD_IF_FALSE),), header_fields_validated),
    ((("type(value) is tuple and len(value)", "True and len(value)"),), header_fields_validated),
    ((("len(value) == _RELEASE_PARTS", "len(value) >= 2"),), header_fields_validated),
    ((("and all(_u16(part) for part in value)", "and True"),), header_fields_validated),
    (((_U16, "    return type(value) is int and 0 <= value\n"),), header_fields_validated),
    (((_U16, "    return type(value) is int and value < _U16_LIMIT\n"),), header_fields_validated),
    (((_U16, "    return 0 <= value < _U16_LIMIT\n"),), header_fields_validated),
    (
        (("        if not _native(self.salt, SALT_BYTES):\n", _FIELD_IF_FALSE),),
        header_fields_validated,
    ),
    (
        (("        if not _chunk_size(self.chunk_bytes):\n", _FIELD_IF_FALSE),),
        header_fields_validated,
    ),
    (
        ((_CHUNK_SIZE, "    return type(value) is int and 0 <= value <= MAX_CHUNK_BYTES\n"),),
        header_fields_validated,
    ),
    (
        ((_CHUNK_SIZE, "    return type(value) is int and 1 <= value <= MAX_CHUNK_BYTES + 1\n"),),
        header_fields_validated,
    ),
    (
        ((_CHUNK_SIZE, "    return 1 <= value <= MAX_CHUNK_BYTES\n"),),
        header_fields_validated,
    ),
    (
        ((_NONCE_RETURN, 'return _index(index).to_bytes(NONCE_BYTES, "little")'),),
        wire_layout_matches_the_documented_bytes,
    ),
    (
        (
            (
                '_HEADER: Final = Struct(">8sHH16sQHHHI16sH")',
                '_HEADER: Final = Struct("<8sHH16sQHHHI16sH")',
            ),
        ),
        wire_layout_matches_the_documented_bytes,
    ),
    (
        (("_INDEX.pack(_index(index))", "_INDEX.pack(0)"),),
        wire_layout_matches_the_documented_bytes,
    ),
    (
        (("    if not 0 <= index < MAX_CHUNKS:\n", _IF_FALSE),),
        wire_layout_matches_the_documented_bytes,
    ),
    (
        (("    if not 0 <= index < MAX_CHUNKS:\n", "    if not index < MAX_CHUNKS:\n"),),
        wire_layout_matches_the_documented_bytes,
    ),
    (
        (("    if type(index) is not int:\n", _IF_FALSE),),
        wire_layout_matches_the_documented_bytes,
    ),
    (
        (("    return type(value) is bool\n", "    return True\n"),),
        wire_layout_matches_the_documented_bytes,
    ),
    (
        (("    if not _flag(last):\n", _IF_FALSE),),
        wire_layout_matches_the_documented_bytes,
    ),
    (
        (("    if not _native(header_bytes, HEADER_BYTES):\n", _IF_FALSE),),
        wire_layout_matches_the_documented_bytes,
    ),
    ((("    if type(payload) is not bytes:\n", _IF_FALSE),), native_inputs_required),
    ((("    if type(header) is not BackupHeader:\n", _IF_FALSE),), native_inputs_required),
    (((_OPEN_INPUT, "    if type(data) is not bytes:\n"),), native_inputs_required),
    (((_OPEN_INPUT, "    if not _native(key_id, KEY_ID_BYTES):\n"),), native_inputs_required),
    ((("    if not _chunk_size(chunk_bytes):\n", _IF_FALSE),), native_inputs_required),
    (((_SEAL_CONTRACT, "if type(record) is not bytes:"),), aead_length_contract_enforced),
    (
        (("if type(record) is not bytes or len(record)", "if len(record)"),),
        aead_length_contract_enforced,
    ),
    (((_OPEN_CONTRACT, "if type(chunk) is not bytes:"),), aead_length_contract_enforced),
    (
        (("if type(chunk) is not bytes or len(chunk)", "if len(chunk)"),),
        aead_length_contract_enforced,
    ),
)


def _load_mutant(tmp_path: Path, edits: Edits) -> ModuleType:
    source = _SOURCE.read_text(encoding="utf-8")
    for old, new in edits:
        assert source.count(old) == 1, f"mutation anchor is not unique: {old!r}"
        source = source.replace(old, new)
    name = "backup_container_mutant"
    path = tmp_path / f"{name}.py"
    path.write_text(source, encoding="utf-8", newline="\n")
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        del sys.modules[name]
    return module


@pytest.mark.parametrize("control", _CONTROLS, ids=lambda control: control.__name__)
def test_control_holds_on_the_real_module(control: Control) -> None:
    control(backup_container)


@pytest.mark.parametrize(
    ("edits", "control"),
    _MUTANTS,
    ids=[f"{index:02d}-{row[1].__name__}" for index, row in enumerate(_MUTANTS)],
)
def test_each_guard_mutant_turns_its_control_red(
    tmp_path: Path, edits: Edits, control: Control
) -> None:
    assert all(old != new for old, new in edits)
    mutant = _load_mutant(tmp_path, edits)
    with pytest.raises((Exception, pytest.fail.Exception)):
        control(mutant)


def test_every_control_has_a_mutant() -> None:
    assert {row[1] for row in _MUTANTS} == set(_CONTROLS)
    assert len(set(_CONTROLS)) == len(_CONTROLS)


def test_an_unchanged_copy_passes_every_control(tmp_path: Path) -> None:
    """The mutant loader itself breaks nothing: an identical copy stays GREEN."""
    anchor = "FORMAT_VERSION: Final = 1\n"
    copy = _load_mutant(tmp_path, ((anchor, anchor),))
    assert copy is not backup_container
    for control in _CONTROLS:
        control(copy)


def test_real_aesgcm_is_an_aead_owner() -> None:
    aead: backup_container.Aead = AESGCM(_KEY)
    header = _typed_header()
    blob = backup_container.seal_container(_MARKER, header, aead)
    assert _MARKER not in blob
    assert backup_container.open_container(blob, aead, key_id=_KEY_ID) == (header, _MARKER)


def test_default_chunk_is_four_mebibytes_and_round_trips_past_it() -> None:
    assert backup_container.DEFAULT_CHUNK_BYTES == _MIB4
    assert backup_container.MAX_CHUNK_BYTES == _MIB4
    header = backup_container.BackupHeader(
        key_id=_KEY_ID, created_utc_ms=0, release=(0, 3, 0), salt=_SALT
    )
    assert header.chunk_bytes == _MIB4
    payload = _payload(251) * (_MIB4 // 251 + 1)
    assert len(payload) > _MIB4
    aead = RecordingAead(_KEY)
    blob = backup_container.seal_container(payload, header, aead)
    assert aead.nonces == [bytes(12), bytes(11) + b"\x01"]
    assert len(blob) == _HEADER + len(payload) + 2 * _TAG
    assert backup_container.open_container(blob, aead, key_id=_KEY_ID) == (header, payload)


def test_header_is_immutable() -> None:
    header = _typed_header()
    with pytest.raises(dataclasses.FrozenInstanceError):
        header.salt = b"T" * 16  # type: ignore[misc]
    assert header.salt == _SALT


def test_refusal_codes_are_closed_and_carry_only_their_code() -> None:
    assert [code.value for code in backup_container.ContainerCode] == [
        "INPUT_TYPE",
        "HEADER_FIELDS",
        "HEADER_GRAMMAR",
        "INDEX_RANGE",
        "TRUNCATED",
        "KEY_ID_MISMATCH",
        "AUTH_FAILED",
        "AEAD_CONTRACT",
    ]
    error = backup_container.BackupContainerError(backup_container.ContainerCode.TRUNCATED)
    assert error.args == ("TRUNCATED",)
    assert error.code is backup_container.ContainerCode.TRUNCATED
    assert isinstance(error, ValueError)


# --- purity: no I/O, clock, randomness or cipher import in the module --------------------------

_ALLOWED_IMPORTS = frozenset({"dataclasses", "enum", "struct", "typing"})
_FORBIDDEN_CALLS = frozenset(
    {"open", "print", "input", "exec", "eval", "compile", "__import__", "getattr", "setattr"}
)
_FORBIDDEN_ATTRIBUTES = frozenset(
    {
        "urandom", "token_bytes", "randbytes", "getrandbits", "time", "time_ns", "monotonic",
        "monotonic_ns", "now", "utcnow", "read_bytes", "write_bytes", "read_text", "write_text",
        "environ", "getenv",
    }
)  # fmt: skip


def _impurities(source: str) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.extend(
                f"import {alias.name}" for alias in node.names if alias.name not in _ALLOWED_IMPORTS
            )
        elif isinstance(node, ast.ImportFrom) and (
            node.level or node.module not in _ALLOWED_IMPORTS
        ):
            found.append(f"from {node.module}")
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _FORBIDDEN_CALLS
        ):
            found.append(f"call {node.func.id}")
        elif isinstance(node, ast.Attribute) and node.attr in _FORBIDDEN_ATTRIBUTES:
            found.append(f"attribute {node.attr}")
    return sorted(found)


def test_backup_container_is_pure_stdlib_only() -> None:
    assert _impurities(_SOURCE.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("line", "finding"),
    [
        (
            "from cryptography.hazmat.primitives.ciphers.aead import AESGCM",
            "from cryptography.hazmat.primitives.ciphers.aead",
        ),
        ("import cryptography", "import cryptography"),
        ("import os", "import os"),
        ("import secrets", "import secrets"),
        ("_SEEN = open('x', encoding='utf-8')", "call open"),
        ("_NOW = time.time_ns()", "attribute time_ns"),
        ("_SALT = os.urandom(16)", "attribute urandom"),
    ],
)
def test_the_purity_scan_finds_each_injected_impurity(line: str, finding: str) -> None:
    source = _SOURCE.read_text(encoding="utf-8") + "\n" + line + "\n"
    assert _impurities(source) == [finding]
