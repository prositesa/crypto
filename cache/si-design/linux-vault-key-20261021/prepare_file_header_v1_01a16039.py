"""Prepare only the documented pure64 header extraction; no cryptography or I/O."""
import ast
import hashlib
import json
from pathlib import Path
import shutil

here = Path(__file__).resolve().parent
project = here.parents[2]
base = here / "vault-contract-v1/source"
folder = here / "file-header-v1"
folder.mkdir()
source = folder / "source"
shutil.copytree(base, source)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
basepins = {p.relative_to(base).as_posix(): sha(p) for p in sorted(base.rglob("*")) if p.is_file()}
assert len(basepins) == 24
basepacket = here / "vault-contract-v1/packet.json"
assert sha(basepacket) == "b3bcdf4e5e1baeec7977d31783bf434830ff8f7db3238ae8e8336d793f8e18c0"
design = project / ".cache/linux-design/result.json"
research = json.loads(design.read_bytes())["research"][1]["report"]
assert research.startswith("VAULT DESIGN FOR LINUX")
section = research.split("5. FILE FORMAT v1", 1)[1].split("6. FILE I/O", 1)[0]
(folder / "design-section5.txt").write_bytes(("5. FILE FORMAT v1" + section).encode("utf-8"))
errors = source / "src/trader_safebox/vault/errors.py"
old = errors.read_text(encoding="utf-8")
additions = '''

class VaultFileCorruptError(VaultUnavailableError):
    """The file shape is corrupt; no untrusted bytes or foreign text are retained."""

    def __init__(self) -> None:
        super().__init__("FILE_CORRUPT")


class VaultFormatError(VaultUnavailableError):
    """The fixed header identifiers are unsupported, without echoing their bytes."""

    def __init__(self) -> None:
        super().__init__("FORMAT_UNSUPPORTED")
'''
errors.write_bytes((old.rstrip() + additions + "\n").encode("utf-8"))
oldtree, newtree = ast.parse(old), ast.parse(errors.read_bytes())
assert ast.dump(ast.Module(body=newtree.body[:-2], type_ignores=[]), include_attributes=False) == ast.dump(oldtree, include_attributes=False)
production = '''"""Pure structural reading of the documented64-byte Linux vault header.

Owner document: Linux vault design result.json research[1], sections5 and11; SI3/L6.
Filled in: SI3 cache foundation. No cryptography, key derivation or storage is present.

The header is untrusted metadata until the future open_file authenticates its AAD.
This parser neither authenticates the body nor detects arbitrary body/key-id changes.
Zero-length bodies and all unsigned generation/time values are structural inputs;
AES-GCM tag validity, monotonic generations and clock policy belong to later layers.
"""

from dataclasses import dataclass
from struct import Struct

from trader_safebox.vault.errors import VaultFileCorruptError, VaultFormatError

MAGIC = b"TRDVAULT"
FORMAT_VERSION = 1
AEAD_AES_256_GCM = 1
KDF_HKDF_SHA256 = 1
HEADER_BYTES = 64
MAX_FILE_BYTES = 1024 * 1024
_HEADER = Struct(">8sHHHH16sQQ12sI")


@dataclass(frozen=True, slots=True)
class VaultHeader:
    """Fixed-width structural metadata; this object is not authentication evidence."""

    magic: bytes
    format_version: int
    aead_id: int
    kdf_id: int
    flags: int
    key_id: bytes
    generation: int
    written_utc_ns: int
    nonce: bytes
    body_len: int


def read_header(data: bytes) -> VaultHeader:
    """Return only a known, exactly sized native-bytes header/body framing.

    Unsupported fixed identifiers raise VaultFormatError. Wrong native input,
    truncated/extra bytes or a file over1MiB raise VaultFileCorruptError. Both
    carry fixed messages and drop parser-owned untrusted objects before raising.
    """
    if type(data) is not bytes:
        del data
        raise VaultFileCorruptError
    size = len(data)
    if size < HEADER_BYTES or size > MAX_FILE_BYTES:
        del data
        raise VaultFileCorruptError
    header = VaultHeader(*_HEADER.unpack_from(data))
    del data
    if size != HEADER_BYTES + header.body_len:
        del header
        raise VaultFileCorruptError
    if (
        header.magic != MAGIC
        or header.format_version != FORMAT_VERSION
        or header.aead_id != AEAD_AES_256_GCM
        or header.kdf_id != KDF_HKDF_SHA256
        or header.flags != 0
    ):
        del header
        raise VaultFormatError
    return header
'''
(source / "src/trader_safebox/vault/fileformat.py").write_bytes(production.encode("utf-8"))
tests = '''"""Independent offsets, lengths and closed errors for structural parsing only."""

import ast
from dataclasses import FrozenInstanceError, fields
from pathlib import Path
from typing import cast

import pytest

from trader_safebox.vault import fileformat
from trader_safebox.vault.errors import VaultFileCorruptError, VaultFormatError
from trader_safebox.vault.fileformat import VaultHeader, read_header

_GOLDEN = bytes.fromhex(
    "5452445641554c54"
    "0001000100010000"
    "000102030405060708090a0b0c0d0e0f"
    "0102030405060708"
    "1112131415161718"
    "202122232425262728292a2b"
    "00000005"
) + b"body!"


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
    with pytest.raises(VaultFileCorruptError, match="^FILE_CORRUPT$"):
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
    with pytest.raises(VaultFormatError, match="^FORMAT_UNSUPPORTED$"):
        read_header(_changed(_GOLDEN, offset, 1, value))


@pytest.mark.parametrize(
    ("offset", "value"),
    [(8, 0), (8, 2), (8, 65535), (10, 0), (10, 2), (10, 65535),
     (12, 0), (12, 2), (12, 65535), (14, 1), (14, 65535)],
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
    "bad", [None, False, 1, 1.5, "PUBLIC-SYNTHETIC-NOT-A-FILE", bytearray(_GOLDEN),
            memoryview(_GOLDEN), []],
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
        "magic", "format_version", "aead_id", "kdf_id", "flags", "key_id", "generation",
        "written_utc_ns", "nonce", "body_len",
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
    tree = ast.parse(Path(fileformat.__file__).read_bytes())
    imports = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert imports == {"dataclasses", "struct", "trader_safebox.vault.errors"}
    assert not any(isinstance(node, ast.Import) for node in ast.walk(tree))
    forbidden = {"open", "print", "exec", "eval", "getenv", "write_text", "write_bytes"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in forbidden
'''
(source / "tests/safebox/vault/test_file_header.py").write_bytes(tests.encode("utf-8"))
after = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
changed = [p for p in basepins if basepins[p] != after[p]]
assert changed == ["src/trader_safebox/vault/errors.py"]
(folder / "base-pins.json").write_text(json.dumps(basepins, indent=2) + "\n", encoding="utf-8")
(folder / "pins-initial.json").write_text(json.dumps(after, indent=2) + "\n", encoding="utf-8")
(folder / "initial-scope.json").write_text(json.dumps({
    "base_packet_sha256": sha(basepacket), "base24_preserved_snapshot": str(base),
    "base23_raw_unchanged": True, "base_errors_AST_preserved_with_two_additive_closed_classes": True,
    "design_file_sha256": sha(design), "report_section5_sha256": sha(folder / "design-section5.txt"),
    "layout": ">8sHHHH16sQQ12sI", "header_bytes": 64, "file_limit_bytes": 1048576,
    "classification": "Unsupported magic/version/aead/kdf/flags=>FORMAT_UNSUPPORTED; native-type/size/length=>FILE_CORRUPT",
    "no_authentication_crypto_body_parse_or_file_IO": True,
    "no_minimum_tag_generation_time_policy": True,
}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"folder": str(folder), "candidate_files": len(after), "new_header_sha256": sha(source / "src/trader_safebox/vault/fileformat.py"), "errors_sha256": sha(errors)}, indent=2))
