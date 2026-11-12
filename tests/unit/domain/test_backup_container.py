"""FN32 `.tbk1` encrypted backup container framing tests.

Every control runs the real framing with the real AESGCM (cryptography, from the shared venv) on
concrete bytes and compares the actual output or the actual closed refusal code. Each guard has
at least one source mutant that must turn its control RED (AGENTS lesson 81): the mutant is the
real module source with exact text replacements, imported from a temporary file. The two plan
mutants are "AAD without the last-flag" and "nonce reused" (caught by a recording AEAD that
refuses a repeated nonce).
"""

import ast
import importlib.util
import struct
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from types import ModuleType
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
_CHUNK = 8
_TAG = 16
_HEADER = 64
_MARKER = b"payload-marker-must-never-leak"

Control = Callable[[ModuleType], None]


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


def _header(m: ModuleType, **overrides: Any) -> Any:
    fields: dict[str, Any] = {
        "key_id": _KEY_ID,
        "created_utc_ms": 1_700_000_000_000,
        "release": (0, 3, 1),
        "salt": _SALT,
        "chunk_bytes": _CHUNK,
    }
    fields.update(overrides)
    return m.BackupHeader(**fields)


def _seal(m: ModuleType, payload: bytes, key: bytes = _KEY) -> bytes:
    blob = m.seal(payload, _header(m), AESGCM(key))
    assert type(blob) is bytes
    return blob


def _open(m: ModuleType, blob: bytes, key: bytes = _KEY, key_id: bytes = _KEY_ID) -> bytes:
    header, payload = m.open_container(blob, AESGCM(key), key_id=key_id)
    assert header == _header(m)
    assert type(payload) is bytes
    return payload


def _code(m: ModuleType, call: Callable[[], object]) -> str:
    with pytest.raises(m.BackupContainerError) as caught:
        call()
    assert type(caught.value) is m.BackupContainerError
    assert caught.value.args == (caught.value.code.value,)
    return str(caught.value.code.value)


def _payload(size: int) -> bytes:
    return bytes((index * 7 + 3) % 251 for index in range(size))


def _record(blob: bytes, index: int) -> bytes:
    start = _HEADER + index * (_CHUNK + _TAG)
    return blob[start : start + _CHUNK + _TAG]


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
    without_last = blob[: _HEADER + 3 * (_CHUNK + _TAG)]
    assert _code(m, lambda: _open(m, without_last)) == "AUTH_FAILED"
    two_full = _seal(m, _payload(2 * _CHUNK))
    first_only = two_full[: _HEADER + _CHUNK + _TAG]
    assert _code(m, lambda: _open(m, first_only)) == "AUTH_FAILED"
    mid_record = blob[:-1]
    assert _code(m, lambda: _open(m, mid_record)) == "AUTH_FAILED"


def nonces_are_never_reused(m: ModuleType) -> None:
    aead = RecordingAead(_KEY)
    payload = _payload(4 * _CHUNK + 1)
    blob = m.seal(payload, _header(m), aead)
    assert aead.nonces == [index.to_bytes(12, "big") for index in range(5)]
    assert m.open_container(blob, aead, key_id=_KEY_ID)[1] == payload


def reorder_refused(m: ModuleType) -> None:
    blob = _seal(m, _payload(3 * _CHUNK + 1))
    swapped = blob[:_HEADER] + _record(blob, 1) + _record(blob, 0) + blob[_HEADER + 2 * 24 :]
    assert len(swapped) == len(blob)
    assert _code(m, lambda: _open(m, swapped)) == "AUTH_FAILED"


def wrong_key_is_a_closed_auth_failure(m: ModuleType) -> None:
    blob = _seal(m, _MARKER)
    with pytest.raises(m.BackupContainerError) as caught:
        _open(m, blob, key=_OTHER_KEY)
    assert caught.value.args == ("AUTH_FAILED",)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True
    assert _MARKER.decode() not in repr(caught.value) + str(caught.value)


def foreign_key_id_refused(m: ModuleType) -> None:
    blob = _seal(m, _payload(5))
    assert _code(m, lambda: _open(m, blob, key_id=_OTHER_KEY_ID)) == "KEY_ID_MISMATCH"


def header_change_refused(m: ModuleType) -> None:
    blob = _seal(m, _payload(2 * _CHUNK + 3))
    for offset in (29, 37, 41, 50):  # created_utc_ms, release major/minor/patch, salt
        flipped = bytearray(blob)
        flipped[offset] ^= 0x01
        assert _code(m, partial(_open, m, bytes(flipped))) == "AUTH_FAILED"


def short_tail_is_truncated(m: ModuleType) -> None:
    full = _seal(m, _payload(_CHUNK))
    assert _code(m, lambda: _open(m, full + b"x")) == "TRUNCATED"
    assert _code(m, lambda: _open(m, full[:_HEADER])) == "TRUNCATED"
    assert _code(m, lambda: _open(m, full[: _HEADER - 1])) == "TRUNCATED"
    short = _seal(m, _payload(3))
    assert _code(m, lambda: _open(m, short + b"x")) == "AUTH_FAILED"
    assert _code(m, lambda: _open(m, short + _record(full, 0))) == "AUTH_FAILED"


def header_grammar_refused(m: ModuleType) -> None:
    good = m.encode_header(_header(m))
    assert m.decode_header(good) == _header(m)

    def patched(fmt: str, offset: int, value: int | bytes) -> bytes:
        data = bytearray(good)
        struct.pack_into(fmt, data, offset, value)
        return bytes(data)

    bad = (
        patched(">8s", 0, b"TRDTBK2\x00"),
        patched(">H", 8, 2),
        patched(">H", 10, 1),
        patched(">H", 62, 1),
        patched(">I", 42, 0),
        patched(">I", 42, 4 * 1024 * 1024 + 1),
        good[:-1],
        good + b"\x00",
        bytearray(good),
    )
    for data in bad:
        assert _code(m, partial(m.decode_header, data)) == "HEADER_GRAMMAR"


def header_fields_validated(m: ModuleType) -> None:
    assert _header(m, chunk_bytes=4 * 1024 * 1024).chunk_bytes == 4 * 1024 * 1024
    assert _header(m, release=(65535, 0, 0)).release == (65535, 0, 0)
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
        {"chunk_bytes": 4 * 1024 * 1024 + 1},
    ):
        assert _code(m, partial(_header, m, **overrides)) == "HEADER_FIELDS"


def wire_layout_matches_the_documented_bytes(m: ModuleType) -> None:
    header = _header(m)
    encoded = m.encode_header(header)
    assert encoded == (
        b"TRDTBK1\x00\x00\x01\x00\x00"
        + _KEY_ID
        + (1_700_000_000_000).to_bytes(8, "big")
        + b"\x00\x00\x00\x03\x00\x01"
        + _CHUNK.to_bytes(4, "big")
        + _SALT
        + b"\x00\x00"
    )
    assert m.chunk_nonce(1) == bytes(11) + b"\x01"
    assert m.chunk_nonce(2**32 - 1) == bytes(8) + b"\xff" * 4
    assert m.chunk_aad(encoded, 2, last=True) == encoded + bytes(7) + b"\x02" + b"\x01"
    assert m.chunk_aad(encoded, 2, last=False) == encoded + bytes(7) + b"\x02" + b"\x00"
    assert _code(m, lambda: m.chunk_nonce(2**32)) == "TOO_LARGE"
    assert _code(m, lambda: m.chunk_aad(encoded, 0, last=1)) == "TOO_LARGE"
    blob = _seal(m, _payload(_CHUNK + 1))
    nonce1 = m.chunk_nonce(1)
    tail = AESGCM(_KEY).decrypt(nonce1, blob[_HEADER + 24 :], m.chunk_aad(encoded, 1, last=True))
    assert tail == _payload(_CHUNK + 1)[_CHUNK:]


def native_payload_and_key_id_required(m: ModuleType) -> None:
    payload = bytearray(_payload(3))
    assert _code(m, lambda: m.seal(payload, _header(m), AESGCM(_KEY))) == "PAYLOAD_TYPE"
    blob = _seal(m, _payload(3))
    assert _code(m, lambda: _open(m, blob, key_id=b"K" * 15)) == "HEADER_FIELDS"
    assert _code(m, lambda: m.open_container(bytearray(blob), AESGCM(_KEY), key_id=_KEY_ID)) == (
        "TRUNCATED"
    )


def aead_length_contract_enforced(m: ModuleType) -> None:
    assert _code(m, lambda: m.seal(_payload(3), _header(m), LyingAead())) == "AEAD_CONTRACT"
    blob = _seal(m, _payload(3))
    assert _code(m, lambda: m.open_container(blob, LyingAead(), key_id=_KEY_ID)) == (
        "AEAD_CONTRACT"
    )


_CONTROLS: tuple[Control, ...] = (
    round_trip_at_chunk_edges,
    boundary_truncation_and_missing_last_refused,
    nonces_are_never_reused,
    reorder_refused,
    wrong_key_is_a_closed_auth_failure,
    foreign_key_id_refused,
    header_change_refused,
    short_tail_is_truncated,
    header_grammar_refused,
    header_fields_validated,
    wire_layout_matches_the_documented_bytes,
    native_payload_and_key_id_required,
    aead_length_contract_enforced,
)

Edits = tuple[tuple[str, str], ...]

_MUTANTS: tuple[tuple[Edits, Control], ...] = (
    (
        (("count = max(1, -(-len(payload)", "count = max(0, -(-len(payload)"),),
        round_trip_at_chunk_edges,
    ),
    # Plan mutant 1: the AAD without the last-flag.
    (
        (
            (
                "return header_bytes + _INDEX.pack(index) + (_LAST if last else _NOT_LAST)",
                "return header_bytes + _INDEX.pack(index)",
            ),
        ),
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
    (
        (
            ('return index.to_bytes(NONCE_BYTES, "big")', "return bytes(NONCE_BYTES)"),
            ("_INDEX.pack(index) + (_LAST", "_INDEX.pack(0) + (_LAST"),
        ),
        reorder_refused,
    ),
    (
        (("raise _fail(ContainerCode.AUTH_FAILED) from None", "raise"),),
        wrong_key_is_a_closed_auth_failure,
    ),
    (
        (("raise _fail(ContainerCode.AUTH_FAILED) from None", "continue"),),
        wrong_key_is_a_closed_auth_failure,
    ),
    ((("if header.key_id != key_id:", "if False:"),), foreign_key_id_refused),
    (
        (("return header_bytes + _INDEX.pack(index) + (", "return _INDEX.pack(index) + ("),),
        header_change_refused,
    ),
    ((("if len(records[-1]) < TAG_BYTES:", "if False:"),), short_tail_is_truncated),
    ((("if len(body) < TAG_BYTES:", "if False:"),), short_tail_is_truncated),
    ((("if magic != MAGIC or version", "if version"),), header_grammar_refused),
    ((("or version != FORMAT_VERSION or flags", "or flags"),), header_grammar_refused),
    ((("or flags != 0 or reserved != 0:", "or reserved != 0:"),), header_grammar_refused),
    ((("or flags != 0 or reserved != 0:", "or flags != 0:"),), header_grammar_refused),
    (
        (("if type(data) is not bytes or len(data) != HEADER_BYTES:", "if False:"),),
        header_grammar_refused,
    ),
    (
        (
            (
                "not 1 <= self.chunk_bytes <= MAX_CHUNK_BYTES:",
                "not 0 <= self.chunk_bytes <= MAX_CHUNK_BYTES + 1:",
            ),
        ),
        header_grammar_refused,
    ),
    ((("len(self.key_id) != KEY_ID_BYTES", "len(self.key_id) < 0"),), header_fields_validated),
    (
        (("if type(self.key_id) is not bytes or", "if type(self.key_id) is bytes and"),),
        header_fields_validated,
    ),
    (
        (("not 0 <= self.created_utc_ms < _U64_LIMIT", "self.created_utc_ms < 0"),),
        header_fields_validated,
    ),
    (
        (
            (
                "if type(self.created_utc_ms) is not int or",
                "if type(self.created_utc_ms) is bool and",
            ),
        ),
        header_fields_validated,
    ),
    ((("type(release) is not tuple\n", "False\n"),), header_fields_validated),
    ((("len(release) != _RELEASE_PARTS", "len(release) < 2"),), header_fields_validated),
    (
        (("return type(value) is int and 0 <= value < _U16_LIMIT", "return 0 <= value"),),
        header_fields_validated,
    ),
    ((("len(self.salt) != SALT_BYTES", "len(self.salt) < 0"),), header_fields_validated),
    (
        (
            (
                'return index.to_bytes(NONCE_BYTES, "big")',
                'return index.to_bytes(NONCE_BYTES, "little")',
            ),
        ),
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
        (("if type(index) is not int or not 0 <= index < MAX_CHUNKS:", "if False:"),),
        wire_layout_matches_the_documented_bytes,
    ),
    (
        (("or type(last) is not bool:", ":"),),
        wire_layout_matches_the_documented_bytes,
    ),
    ((("if type(payload) is not bytes:", "if False:"),), native_payload_and_key_id_required),
    (
        (("if type(key_id) is not bytes or len(key_id) != KEY_ID_BYTES:", "if False:"),),
        native_payload_and_key_id_required,
    ),
    (
        (
            (
                "if type(data) is not bytes or len(data) < HEADER_BYTES:",
                "if len(data) < HEADER_BYTES:",
            ),
        ),
        native_payload_and_key_id_required,
    ),
    (
        (
            (
                "if type(record) is not bytes or len(record) != len(chunk) + TAG_BYTES:",
                "if type(record) is not bytes:",
            ),
        ),
        aead_length_contract_enforced,
    ),
    (
        (
            (
                "if type(chunk) is not bytes or len(chunk) != len(record) - TAG_BYTES:",
                "if type(chunk) is not bytes:",
            ),
        ),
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
    mutant = _load_mutant(tmp_path, edits)
    with pytest.raises((Exception, pytest.fail.Exception)):
        control(mutant)


def test_every_control_has_a_mutant() -> None:
    assert {row[1] for row in _MUTANTS} == set(_CONTROLS)
    assert len(set(_CONTROLS)) == len(_CONTROLS)


def test_an_unchanged_copy_passes_every_control(tmp_path: Path) -> None:
    """The mutant loader itself breaks nothing: an identical copy stays GREEN."""
    anchor = "FORMAT_VERSION: Final = 1"
    copy = _load_mutant(tmp_path, ((anchor, anchor),))
    assert copy is not backup_container
    for control in _CONTROLS:
        control(copy)


def test_default_chunk_is_four_mebibytes_and_round_trips_past_it() -> None:
    assert backup_container.DEFAULT_CHUNK_BYTES == 4 * 1024 * 1024
    header = backup_container.BackupHeader(
        key_id=_KEY_ID, created_utc_ms=0, release=(0, 3, 0), salt=_SALT
    )
    assert header.chunk_bytes == backup_container.DEFAULT_CHUNK_BYTES
    payload = _payload(251) * (4 * 1024 * 1024 // 251 + 1)
    assert len(payload) > backup_container.DEFAULT_CHUNK_BYTES
    aead = RecordingAead(_KEY)
    blob = backup_container.seal(payload, header, aead)
    assert len(aead.nonces) == 2
    assert len(blob) == _HEADER + len(payload) + 2 * _TAG
    assert backup_container.open_container(blob, aead, key_id=_KEY_ID) == (header, payload)


def test_backup_container_is_pure_stdlib_only() -> None:
    tree = ast.parse(_SOURCE.read_bytes(), filename=str(_SOURCE))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert imported == {"dataclasses", "enum", "struct", "typing"}
    called = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not called & {"open", "print", "input", "exec", "eval", "__import__", "compile"}
    attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    assert not attributes & {"urandom", "time", "time_ns", "now", "utcnow", "token_bytes"}
