"""Independent offsets, lengths and closed errors for structural parsing only."""

import ast
from dataclasses import FrozenInstanceError, fields
from pathlib import Path
from typing import cast

import pytest

from trader.admin.vault import fileformat
from trader.admin.vault.errors import VaultFileCorruptError, VaultFormatError
from trader.admin.vault.fileformat import VaultHeader, read_header

_GOLDEN = (
    bytes.fromhex(
        "5452445641554c54"
        "0001000100010000"
        "000102030405060708090a0b0c0d0e0f"
        "0102030405060708"
        "1112131415161718"
        "202122232425262728292a2b"
        "00000005"
    )
    + b"body!"
)


def _frame(body: bytes, *, generation: int = 0, written: int = 0) -> bytes:
    # Independent fixture: explicit documented offsets, no production packer/constants.
    header = bytearray(_GOLDEN[:64])
    header[32:40] = generation.to_bytes(8, "big")
    header[40:48] = written.to_bytes(8, "big")
    header[60:64] = len(body).to_bytes(4, "big")
    return bytes(header) + body


def _changed(data: bytes, offset: int, width: int, value: int) -> bytes:
    result = bytearray(data)
    result[offset : offset + width] = value.to_bytes(width, "big")
    return bytes(result)


def test_independent_literal_golden_header_has_every_documented_field() -> None:
    assert len(_GOLDEN) == 69
    header = read_header(_GOLDEN)
    assert header == VaultHeader(
        magic=b"TRDVAULT",
        format_version=1,
        aead_id=1,
        kdf_id=1,
        flags=0,
        key_id=bytes(range(16)),
        generation=0x0102030405060708,
        written_utc_ns=0x1112131415161718,
        nonce=bytes(range(32, 44)),
        body_len=5,
    )


@pytest.mark.parametrize(
    ("name", "offset", "width"),
    [
        ("format_version", 8, 2),
        ("aead_id", 10, 2),
        ("kdf_id", 12, 2),
        ("flags", 14, 2),
        ("generation", 32, 8),
        ("written_utc_ns", 40, 8),
        ("body_len", 60, 4),
    ],
)
def test_unsigned_big_endian_offsets_are_independent(name: str, offset: int, width: int) -> None:
    assert getattr(read_header(_GOLDEN), name) == int.from_bytes(
        _GOLDEN[offset : offset + width], "big"
    )


@pytest.mark.parametrize("length", range(69))
def test_every_truncation_of_the_golden_file_is_corrupt(length: int) -> None:
    with pytest.raises(VaultFileCorruptError, match=r"^FILE_CORRUPT$"):
        read_header(_GOLDEN[:length])


def test_extra_byte_is_corrupt_even_with_a_complete_declared_body() -> None:
    with pytest.raises(VaultFileCorruptError):
        read_header(_GOLDEN + b"x")


@pytest.mark.parametrize("declared", [0, 4, 6, 0xFFFFFFFF])
def test_declared_body_length_must_equal_physical_remaining_bytes(declared: int) -> None:
    with pytest.raises(VaultFileCorruptError):
        read_header(_changed(_GOLDEN, 60, 4, declared))


@pytest.mark.parametrize("offset", range(8))
def test_each_wrong_magic_byte_is_unsupported(offset: int) -> None:
    value = _GOLDEN[offset] ^ 1
    with pytest.raises(VaultFormatError, match=r"^FORMAT_UNSUPPORTED$"):
        read_header(_changed(_GOLDEN, offset, 1, value))


@pytest.mark.parametrize(
    ("offset", "value"),
    [
        (8, 0),
        (8, 2),
        (8, 65535),
        (10, 0),
        (10, 2),
        (10, 65535),
        (12, 0),
        (12, 2),
        (12, 65535),
        (14, 1),
        (14, 65535),
    ],
)
def test_unknown_version_aead_kdf_and_nonzero_flags_are_unsupported(
    offset: int, value: int
) -> None:
    with pytest.raises(VaultFormatError):
        read_header(_changed(_GOLDEN, offset, 2, value))


@pytest.mark.parametrize("body", [b"", b"x", b"x" * 15])
def test_structural_parser_adds_no_gcm_tag_minimum(body: bytes) -> None:
    header = read_header(_frame(body))
    assert header.body_len == len(body)


@pytest.mark.parametrize("generation", [0, 0xFFFFFFFFFFFFFFFF])
@pytest.mark.parametrize("written", [0, 0xFFFFFFFFFFFFFFFF])
def test_unsigned_generation_and_time_have_no_invented_minimum(
    generation: int, written: int
) -> None:
    header = read_header(_frame(b"", generation=generation, written=written))
    assert header.generation == generation
    assert header.written_utc_ns == written


def test_exact_documented_mib_file_limit_includes_the_header() -> None:
    data = _frame(b"x" * (1048576 - 64))
    assert len(data) == 1048576
    assert read_header(data).body_len == 1048576 - 64


def test_one_byte_above_documented_mib_limit_is_corrupt() -> None:
    data = _frame(b"x" * (1048576 - 64 + 1))
    assert len(data) == 1048577
    with pytest.raises(VaultFileCorruptError):
        read_header(data)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        False,
        1,
        1.5,
        "PUBLIC-SYNTHETIC-NOT-A-FILE",
        bytearray(_GOLDEN),
        memoryview(_GOLDEN),
        [],
    ],
)
def test_non_native_bytes_are_closed_refusals_without_coercion(bad: object) -> None:
    with pytest.raises(VaultFileCorruptError) as caught:
        read_header(cast("bytes", bad))
    assert caught.value.args == ("FILE_CORRUPT",)


def test_bytes_subclasses_are_rejected_before_any_override() -> None:
    called: list[str] = []

    class ForeignBytes(bytes):
        def __len__(self) -> int:
            called.append("length")
            raise AssertionError("foreign length must not run")

        def __bytes__(self) -> bytes:
            called.append("bytes")
            raise AssertionError("foreign coercion must not run")

    with pytest.raises(VaultFileCorruptError):
        read_header(ForeignBytes(_GOLDEN))
    assert called == []


@pytest.mark.parametrize("kind", ["length", "format"])
def test_closed_errors_drop_parser_owned_untrusted_bytes_and_metadata(kind: str) -> None:
    body = b"PUBLIC-SYNTHETIC-INPUT-NEVER-RETAINED-IN-ERROR"
    data = _frame(body)
    error_type = VaultFileCorruptError if kind == "length" else VaultFormatError
    data = data[:-1] if kind == "length" else _changed(data, 8, 2, 2)
    with pytest.raises(error_type) as caught:
        read_header(data)
    message = "FILE_CORRUPT" if kind == "length" else "FORMAT_UNSUPPORTED"
    assert type(caught.value) is error_type
    assert caught.value.args == (message,)
    assert body.decode("ascii") not in str(caught.value)
    assert body.decode("ascii") not in repr(caught.value)
    trace = caught.value.__traceback__
    owned = []
    while trace is not None:
        if trace.tb_frame.f_globals.get("__name__") == fileformat.__name__:
            owned.append(trace.tb_frame.f_locals)
        trace = trace.tb_next
    assert owned
    assert all("data" not in row and "header" not in row for row in owned)


def test_header_is_frozen_metadata_and_never_retains_or_renders_the_body() -> None:
    body = b"PUBLIC-SYNTHETIC-BODY-OUTSIDE-HEADER"
    header = read_header(_frame(body))
    with pytest.raises(FrozenInstanceError):
        header.generation = 8  # type: ignore[misc]  # Normal mutation must fail.
    assert not hasattr(header, "__dict__")
    assert {field.name for field in fields(header)} == {
        "magic",
        "format_version",
        "aead_id",
        "kdf_id",
        "flags",
        "key_id",
        "generation",
        "written_utc_ns",
        "nonce",
        "body_len",
    }
    assert body.decode("ascii") not in repr(header)


def test_same_shape_body_changes_are_not_claimed_to_be_authenticated() -> None:
    first = _frame(b"aaaaa")
    second = first[:-1] + b"b"
    assert first != second
    assert read_header(first) == read_header(second)


def test_key_id_and_nonce_bytes_are_untrusted_metadata_not_verified_identity() -> None:
    first = _GOLDEN
    second = _changed(first, 16, 1, 0xFF)
    third = _changed(first, 48, 1, 0xFF)
    assert read_header(second).key_id != read_header(first).key_id
    assert read_header(third).nonce != read_header(first).nonce


def test_header_reader_has_only_struct_dataclass_and_owned_error_dependencies() -> None:
    source = ast.parse(Path(fileformat.__file__).read_bytes())
    reader = next(
        node
        for node in source.body
        if isinstance(node, ast.FunctionDef) and node.name == "read_header"
    )
    calls = {
        node.func.id
        for node in ast.walk(reader)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert calls == {"type", "len", "VaultHeader"}
    attributes = {node.attr for node in ast.walk(reader) if isinstance(node, ast.Attribute)}
    assert attributes == {
        "unpack_from",
        "body_len",
        "magic",
        "format_version",
        "aead_id",
        "kdf_id",
        "flags",
    }
    assert not any(isinstance(node, (ast.Import, ast.ImportFrom)) for node in ast.walk(reader))
