# ruff: noqa: INP001 - standalone deploy-test namespace, no new package marker.
"""Streaming Ollama model bundle verifier controls; synthetic bundles never qualify a release.

Every input is synthetic: tiny Ollama models (a vendor manifest, a config, a GGUF v3 model head,
a template, two licences and params), the approved pin row monkeypatched to the synthetic vendor
manifest, and each bundle written by the real builder. No .cache artifact is opened and the real
2 GB bundle is never built or verified here.

Every control in CONTROLS runs the verifier on one concrete bundle and compares the actual
outcome with a fixed expectation; test_named_mutant_turns_its_control_red runs the same control
on an in-memory copy of the real verifier text with the control's one named mutant applied and
requires a different outcome (AGENTS lessons 46 and 81). A refused bundle differs from a built
one by exactly one property: the pack, gzip and member helpers here are proven identities on a
built bundle first. Expected values are literals of this file or hashlib recomputations of the
synthetic inputs; no verifier constant or function is an oracle, and every builder value this
file relies on is pinned to a literal below.
"""

import ast
import dataclasses
import gzip
import hashlib
import io
import json
import os
import struct
import sys
import tarfile
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Any, Final

import pytest
from scripts.deploy import build_ollama_model_bundle as builder
from scripts.deploy import verify_ollama_model_bundle as verifier

MODEL = "llama3.2:3b"
DISTILLED = "hf.co/mradermacher/DeepSeek-V4-Pro-Qwen3.5-4B-GGUF:Q4_K_M"
STATUS = "BUNDLE_VERIFIED_RUNTIME_OPEN"
MANIFEST_MEMBER = "manifest.json"
VENDOR_MEMBER = "artifact/manifests/registry.ollama.ai/library/llama3.2/3b"
OTHER_TAG_MEMBER = "artifact/manifests/registry.ollama.ai/library/llama3.2/1b"
MANIFEST_TYPE = "application/vnd.docker.distribution.manifest.v2+json"
CONFIG_TYPE = "application/vnd.docker.container.image.v1+json"
MODEL_TYPE = "application/vnd.ollama.image.model"
TEMPLATE_TYPE = "application/vnd.ollama.image.template"
LICENSE_TYPE = "application/vnd.ollama.image.license"
PARAMS_TYPE = "application/vnd.ollama.image.params"
# RFC 1952 member header with no name, MTIME 0, XFL 2 (level 9) and OS 255.
GZIP_HEADER = b"\x1f\x8b\x08\x00" + bytes(4) + b"\x02\xff"
BLOCK = 512
RECORD = 10240
# The builder's MAX_JSON_BLOB_BYTES and MAX_MANIFEST_BYTES, MAX_LAYERS + 1 and GGUF_HEADER.size;
# test_the_builder_values_these_controls_rely_on_are_pinned pins each of them.
JSON_BOUND = 65536
MAX_BLOB_MEMBERS = 17
GGUF_HEAD = 24

type Layers = tuple[tuple[str, bytes], ...]
type Members = list[tuple[str, bytes]]
type Runner = Callable[[Path, pytest.MonkeyPatch, ModuleType], str]
type Edit = Callable[[tarfile.TarInfo], None]
type ManifestEdit = Callable[[dict[str, Any]], bytes]


def _gguf(magic: bytes = b"GGUF", version: int = 3, tensors: int = 255, values: int = 30) -> bytes:
    """A synthetic GGUF v3 header (magic, uint32 version, uint64 counts) and a short body."""
    return magic + struct.pack("<IQQ", version, tensors, values) + bytes(range(1, 41))


GGUF = _gguf()
TEMPLATE = b"{{ .System }}\n{{ .Prompt }}\n"
LICENCE = b"synthetic licence text\n"
POLICY = b"synthetic acceptable use text\n"
PARAMS = b'{"stop":["<|eot_id|>"]}'
LAYERS: Final[Layers] = (
    (MODEL_TYPE, GGUF),
    (TEMPLATE_TYPE, TEMPLATE),
    (LICENSE_TYPE, LICENCE),
    (LICENSE_TYPE, POLICY),
    (PARAMS_TYPE, PARAMS),
)
# A model layer above the JSON bound: streaming may keep only its 24-byte head.
BIG_GGUF = _gguf() + b"\x07" * 70000
STRAY = b"a stray blob that the manifest does not name\n"
EXTRA_BLOBS: Final = tuple(f"extra blob {index}\n".encode("ascii") for index in range(12))
# 64 KiB of padding: a JSON document that carries it is larger than 64 KiB.
PADDING = "x" * 65536


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _digest(data: bytes) -> str:
    return "sha256:" + _sha(data)


def _blob_name(content: bytes) -> str:
    return f"artifact/blobs/sha256-{_sha(content)}"


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _config(layers: Layers = LAYERS, **changes: object) -> bytes:
    """A config blob shaped like the measured llama3.2:3b one (its keys and facts)."""
    data: dict[str, object] = {
        "model_format": "gguf",
        "model_family": "llama",
        "model_families": ["llama"],
        "model_type": "3.2B",
        "file_type": "Q4_K_M",
        "architecture": "amd64",
        "os": "linux",
        "rootfs": {"type": "layers", "diff_ids": [_digest(content) for _, content in layers]},
    }
    data.update(changes)
    return json.dumps(data, separators=(",", ":")).encode("utf-8")


def _descriptor(media_type: str, content: bytes) -> dict[str, object]:
    return {"mediaType": media_type, "digest": _digest(content), "size": len(content)}


def _manifest(config: bytes, layers: Layers) -> bytes:
    """A vendor manifest shaped like the registry one: compact, no trailing LF."""
    data = {
        "schemaVersion": 2,
        "mediaType": MANIFEST_TYPE,
        "config": _descriptor(CONFIG_TYPE, config),
        "layers": [_descriptor(media_type, content) for media_type, content in layers],
    }
    return json.dumps(data, separators=(",", ":")).encode("utf-8")


def _with_layer(index: int, content: bytes) -> Layers:
    media_type = LAYERS[index][0]
    return (*LAYERS[:index], (media_type, content), *LAYERS[index + 1 :])


def _replaced(data: bytes, old: bytes, new: bytes) -> bytes:
    """``data`` with its one occurrence of ``old`` replaced by ``new``."""
    assert old != new
    assert data.count(old) == 1, old
    return data.replace(old, new)


def _pin(monkeypatch: pytest.MonkeyPatch, vendor: bytes) -> None:
    """Pin the approved row to one synthetic vendor manifest; its other fields stay approved."""
    approved = builder.PINS[MODEL]
    row = dataclasses.replace(approved, manifest_bytes=len(vendor), manifest_sha256=_sha(vendor))
    monkeypatch.setattr(builder, "PINS", MappingProxyType({**builder.PINS, MODEL: row}))


def _members(tar: bytes) -> Members:
    """Every member of a tar stream in stream order, read by tarfile itself."""
    found: Members = []
    with tarfile.open(fileobj=io.BytesIO(tar), mode="r:", encoding="utf-8") as archive:
        for member in archive.getmembers():
            stream = archive.extractfile(member)
            assert stream is not None
            found.append((member.name, stream.read()))
    return found


@dataclass(frozen=True, slots=True)
class Built:
    """One bundle the real builder wrote from synthetic inputs, and those inputs."""

    root: Path
    bundle: Path
    tar: bytes
    vendor: bytes
    config: bytes
    layers: Layers

    def members(self) -> Members:
        return _members(self.tar)

    def contents(self) -> Members:
        """The config and every layer in manifest order, as (media type, bytes)."""
        return [(CONFIG_TYPE, self.config), *self.layers]


def _built(root: Path, monkeypatch: pytest.MonkeyPatch, layers: Layers = LAYERS) -> Built:
    """Write the synthetic model under ``root``, pin it and build its bundle with the builder."""
    config = _config(layers)
    vendor = _manifest(config, layers)
    _pin(monkeypatch, vendor)
    blobs = root / "source" / "blobs"
    blobs.mkdir(parents=True)
    for content in (config, *(content for _, content in layers)):
        (blobs / f"sha256-{_sha(content)}").write_bytes(content)
    manifest = root / "source" / "vendor.json"
    manifest.write_bytes(vendor)
    bundle = root / "bundle.tar.gz"
    builder.build_bundle(MODEL, manifest, blobs, bundle)
    return Built(root, bundle, gzip.decompress(bundle.read_bytes()), vendor, config, layers)


def _pack(
    members: Members,
    *,
    target: str = "",
    edit: Edit | None = None,
    tar_format: int = tarfile.USTAR_FORMAT,
) -> bytes:
    """The members in the given order, serialised by tarfile with the builder's metadata; the
    header of ``target`` is changed by ``edit`` first."""
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tar_format, encoding="utf-8") as archive:
        for name, payload in members:
            entry = tarfile.TarInfo(name)
            entry.size = len(payload)
            entry.mode = 0o644
            entry.mtime = 0
            entry.uid = entry.gid = 0
            entry.uname = entry.gname = ""
            if edit is not None and name == target:
                edit(entry)
            archive.addfile(entry, io.BytesIO(payload))
    return output.getvalue()


def _gzip(tar: bytes, *, level: int = 9, header: bytes = GZIP_HEADER) -> bytes:
    """One gzip member: ``header``, a raw deflate stream and the CRC32/ISIZE trailer."""
    engine = zlib.compressobj(level, zlib.DEFLATED, -zlib.MAX_WBITS)
    body = engine.compress(tar) + engine.flush()
    return header + body + struct.pack("<II", zlib.crc32(tar), len(tar) % 2**32)


def _write(built: Built, bundle: bytes, name: str = "variant.tar.gz") -> Path:
    path = built.root / name
    path.write_bytes(bundle)
    return path


# AttributeError and KeyError: a mutant that skips a presence check fails on its first lookup;
# zlib.error and struct.error: a mutant that skips a gzip check fails in the library.
ESCAPES: Final = (
    OSError,
    ValueError,
    LookupError,
    TypeError,
    AttributeError,
    struct.error,
    zlib.error,
)


def _outcome(module: ModuleType, path: Path) -> str:
    """The closed refusal code, the class of an escaped error, or VERIFIED: what a control
    compares when it runs on the verifier or on an in-memory mutant of it."""
    try:
        module.verify_bundle(path)
    except builder.QualificationError as exc:
        return str(exc)
    except ESCAPES as exc:
        return type(exc).__name__
    return "VERIFIED"


def _expected_report(built: Built, path: Path | None = None) -> dict[str, object]:
    """The report a built bundle must give, written out from literals and hashlib."""
    bundle = (built.bundle if path is None else path).read_bytes()
    tar = gzip.decompress(bundle)
    contents = built.contents()
    rows: list[dict[str, object]] = [
        {
            "member": VENDOR_MEMBER,
            "path": "manifests/registry.ollama.ai/library/llama3.2/3b",
            "bytes": len(built.vendor),
            "sha256": _sha(built.vendor),
        }
    ]
    rows.extend(
        {
            "member": _blob_name(content),
            "path": f"blobs/sha256-{_sha(content)}",
            "bytes": len(content),
            "sha256": _sha(content),
        }
        for _, content in contents
    )
    return {
        "status": STATUS,
        "format": "trader.ollama-model-bundle.v1",
        "model": "llama3.2:3b",
        "provider": "ollama",
        "version": "3b",
        "bundle_bytes": len(bundle),
        "bundle_sha256": _sha(bundle),
        "tar_bytes": len(tar),
        "tar_sha256": _sha(tar),
        "artifact_sha256": _sha(built.vendor),
        "blob_count": 6,
        "blob_bytes": sum(len(content) for _, content in contents),
        "installed_layout_measured": False,
        "open_reason": "MODEL_STORE_CONTRACT_OPEN",
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "loaded": False,
        "model_store_plan": {
            "variable": "OLLAMA_MODELS",
            "root": "/data/ollama/models",
            "owner": "ai-local",
            "mode": "0700",
            "effects_performed": False,
            "rows": rows,
        },
    }


# --- control runners: each returns the actual outcome of one concrete verification -------------


def _verifies(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    return _outcome(module, _built(root, monkeypatch).bundle)


def _report(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    built = _built(root, monkeypatch)
    try:
        report = module.verify_bundle(built.bundle)
    except builder.QualificationError as exc:
        return str(exc)
    return "EXPECTED" if report == _expected_report(built) else "DIFFERENT"


def _bundle_case(edit: Callable[[bytes], bytes]) -> Runner:
    """Verify the built bundle file with its bytes changed by ``edit``."""

    def run(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
        built = _built(root, monkeypatch)
        return _outcome(module, _write(built, edit(built.bundle.read_bytes())))

    return run


def _tar_case(edit: Callable[[Built], bytes]) -> Runner:
    """Verify the built tar changed by ``edit``, framed again as one fixed-header gzip member."""

    def run(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
        built = _built(root, monkeypatch)
        return _outcome(module, _write(built, _gzip(edit(built))))

    return run


def _members_case(edit: Callable[[Members], Members]) -> Runner:
    """Verify the built members changed by ``edit``, packed and framed again."""

    def run(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
        built = _built(root, monkeypatch)
        return _outcome(module, _write(built, _gzip(_pack(edit(built.members())))))

    return run


def _header_case(edit: Edit | None, tar_format: int = tarfile.USTAR_FORMAT) -> Runner:
    """Verify the built members in ``tar_format`` with the vendor manifest's header changed by
    ``edit``."""

    def run(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
        built = _built(root, monkeypatch)
        tar = _pack(built.members(), target=VENDOR_MEMBER, edit=edit, tar_format=tar_format)
        return _outcome(module, _write(built, _gzip(tar)))

    return run


def _manifest_case(edit: ManifestEdit) -> Runner:
    """Verify the built members with manifest.json rewritten by ``edit``."""

    def run(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
        built = _built(root, monkeypatch)
        members = dict(built.members())
        members[MANIFEST_MEMBER] = edit(json.loads(members[MANIFEST_MEMBER]))
        return _outcome(module, _write(built, _gzip(_pack(sorted(members.items())))))

    return run


def _content_case(
    *,
    layers: Layers = LAYERS,
    config: bytes | None = None,
    vendor_edit: Callable[[bytes], bytes] | None = None,
) -> Runner:
    """Verify a bundle the builder would refuse: new blobs and a vendor manifest naming them,
    pinned like an approved one, beside the built manifest.json; packed and framed here."""

    def run(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
        built = _built(root, monkeypatch)
        config_bytes = _config(layers) if config is None else config
        vendor = _manifest(config_bytes, layers)
        if vendor_edit is not None:
            vendor = vendor_edit(vendor)
        _pin(monkeypatch, vendor)
        members = {MANIFEST_MEMBER: dict(built.members())[MANIFEST_MEMBER], VENDOR_MEMBER: vendor}
        for content in (config_bytes, *(content for _, content in layers)):
            members[_blob_name(content)] = content
        return _outcome(module, _write(built, _gzip(_pack(sorted(members.items())))))

    return run


# --- bundle file and custody --------------------------------------------------------------------


def _bundle_symlink(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    built = _built(root, monkeypatch)
    original = root / "original.tar.gz"
    built.bundle.rename(original)
    built.bundle.symlink_to(original)
    return _outcome(module, built.bundle)


def _bundle_directory(root: Path, _monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    directory = root / "bundle-directory"
    directory.mkdir()
    return _outcome(module, directory)


def _bundle_missing(root: Path, _monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    return _outcome(module, root / "absent.tar.gz")


def _bundle_empty(root: Path, _monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    empty = root / "empty.tar.gz"
    empty.write_bytes(b"")
    return _outcome(module, empty)


def _replaced_at_open(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """Put a same-byte replacement at the bundle path only around its open, then put the
    original back: only the descriptor identity comparisons can see it."""
    built = _built(root, monkeypatch)
    bundle = built.bundle
    replacement, stash = root / "replacement.tar.gz", root / "stash.tar.gz"
    replacement.write_bytes(bundle.read_bytes())
    original_open = os.open
    swaps: list[Path] = []

    def swap_around_open(path: Path, flags: int) -> int:
        if path != bundle or swaps:
            return original_open(path, flags)
        swaps.append(path)
        bundle.replace(stash)
        replacement.replace(bundle)
        try:
            return original_open(path, flags)
        finally:
            stash.replace(bundle)

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", swap_around_open)
        outcome = _outcome(module, bundle)
    return f"{outcome} swaps={len(swaps)}"


def _replaced_after_read(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """Put a same-byte replacement at the bundle path right after the post-read fstat: only
    the final path re-check can see it."""
    built = _built(root, monkeypatch)
    bundle = built.bundle
    replacement = root / "replacement.tar.gz"
    replacement.write_bytes(bundle.read_bytes())
    before = bundle.lstat()
    original_fstat = os.fstat
    seen: list[int] = []

    def replace_after_second_fstat(descriptor: int) -> os.stat_result:
        result = original_fstat(descriptor)
        if (result.st_dev, result.st_ino) == (before.st_dev, before.st_ino):
            seen.append(descriptor)
            if len(seen) == 2:
                replacement.replace(bundle)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(os, "fstat", replace_after_second_fstat)
        outcome = _outcome(module, bundle)
    return f"{outcome} fstats={len(seen)}"


def _invalid_deflate(root: Path, _monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    # 0xff starts a final block of the reserved type 3, which every inflater refuses.
    path = root / "invalid.tar.gz"
    path.write_bytes(GZIP_HEADER + b"\xff" * 16)
    return _outcome(module, path)


# --- gzip envelope edits of the built bundle file -----------------------------------------------


def _header_mtime(bundle: bytes) -> bytes:
    return bundle[:4] + b"\x01\x00\x00\x00" + bundle[8:]


def _header_xfl(bundle: bytes) -> bytes:
    # XFL 0: the header gzip writes at its default level.
    return bundle[:8] + b"\x00" + bundle[9:]


def _second_member(bundle: bytes) -> bytes:
    return bundle + gzip.compress(b"second member\n", mtime=0)


def _trailing_byte(bundle: bytes) -> bytes:
    return bundle + b"\x00"


def _wrong_crc(bundle: bytes) -> bytes:
    (crc,) = struct.unpack("<I", bundle[-8:-4])
    return bundle[:-8] + struct.pack("<I", crc ^ 1) + bundle[-4:]


def _wrong_isize(bundle: bytes) -> bytes:
    (size,) = struct.unpack("<I", bundle[-4:])
    return bundle[:-4] + struct.pack("<I", (size + 1) % 2**32)


def _half(bundle: bytes) -> bytes:
    return bundle[: len(bundle) // 2]


def _short_trailer(bundle: bytes) -> bytes:
    return bundle[:-3]


# --- tar stream edits ---------------------------------------------------------------------------


def _set(field: str, value: object) -> Edit:
    def edit(entry: tarfile.TarInfo) -> None:
        setattr(entry, field, value)

    return edit


def _checksum_digit(built: Built) -> bytes:
    """The first header with one digit of its checksum field changed."""
    tar = bytearray(built.tar)
    tar[148] = ord("1") if tar[148] != ord("1") else ord("2")
    return bytes(tar)


def _padding_byte(built: Built) -> bytes:
    """One padding byte after the first member that has padding, set to 1."""
    offset = 0
    for _, payload in built.members():
        offset += BLOCK
        if len(payload) % BLOCK:
            tar = bytearray(built.tar)
            tar[offset + len(payload)] = 1
            return bytes(tar)
        offset += len(payload)
    raise AssertionError("no member has padding")


def _member_area(built: Built) -> int:
    """The bytes of every header and padded payload, before the end blocks."""
    return sum(BLOCK + len(payload) + (-len(payload) % BLOCK) for _, payload in built.members())


def _end_short(built: Built) -> bytes:
    return built.tar[:-BLOCK]


def _end_one_block(built: Built) -> bytes:
    return built.tar[: _member_area(built)] + bytes(BLOCK)


def _end_missing(built: Built) -> bytes:
    return built.tar[: _member_area(built)]


def _end_extra_record(built: Built) -> bytes:
    return built.tar + bytes(RECORD)


def _end_nonzero(built: Built) -> bytes:
    return built.tar[:-1] + b"\x01"


def _tar_cut(built: Built) -> bytes:
    # 600 bytes end inside the first member, whose payload and padding fill at least 512.
    return built.tar[:600]


# --- member edits -------------------------------------------------------------------------------


def _swap_first_two(members: Members) -> Members:
    return [members[1], members[0], *members[2:]]


def _first_twice(members: Members) -> Members:
    return [members[0], *members]


def _added(*extra: tuple[str, bytes]) -> Callable[[Members], Members]:
    def edit(members: Members) -> Members:
        return sorted([*members, *extra])

    return edit


def _without(name: str) -> Callable[[Members], Members]:
    def edit(members: Members) -> Members:
        kept = [member for member in members if member[0] != name]
        assert len(kept) == len(members) - 1
        return kept

    return edit


def _second_vendor(members: Members) -> Members:
    return sorted([*members, (OTHER_TAG_MEMBER, dict(members)[VENDOR_MEMBER])])


def _vendor_renamed(members: Members) -> Members:
    renamed = [
        (OTHER_TAG_MEMBER if name == VENDOR_MEMBER else name, data) for name, data in members
    ]
    return sorted(renamed)


def _payload(name: str, change: Callable[[bytes], bytes]) -> Callable[[Members], Members]:
    """The members with the payload of ``name`` changed; order and names stay."""

    def edit(members: Members) -> Members:
        assert name in dict(members)
        return [(member, change(data) if member == name else data) for member, data in members]

    return edit


def _flipped(data: bytes) -> bytes:
    # Byte 30 of the synthetic model lies after its 24-byte GGUF head.
    return data[:30] + bytes([data[30] ^ 0xFF]) + data[31:]


# --- manifest.json edits ------------------------------------------------------------------------


def _changed(key: str) -> ManifestEdit:
    """manifest.json with the value of one top-level ``key`` changed and nothing else."""

    def edit(data: dict[str, Any]) -> bytes:
        value = data[key]
        if type(value) is bool:
            data[key] = not value
        elif type(value) is int:
            data[key] = value + 1
        elif type(value) is str:
            data[key] = value + "x"
        elif type(value) is list:
            data[key] = [*value, None]
        else:
            data[key] = {**value, "extra": None}
        return _canonical(data)

    return edit


def _nested(path: tuple[str | int, ...], value: object) -> ManifestEdit:
    """manifest.json with one nested value replaced."""

    def edit(data: dict[str, Any]) -> bytes:
        target: Any = data
        for step in path[:-1]:
            target = target[step]
        assert target[path[-1]] != value
        target[path[-1]] = value
        return _canonical(data)

    return edit


def _without_key(data: dict[str, Any]) -> bytes:
    del data["loaded"]
    return _canonical(data)


def _with_key(data: dict[str, Any]) -> bytes:
    data["note"] = None
    return _canonical(data)


def _indented(data: dict[str, Any]) -> bytes:
    return (json.dumps(data, sort_keys=True, indent=1) + "\n").encode("ascii")


def _no_final_newline(data: dict[str, Any]) -> bytes:
    return _canonical(data)[:-1]


def _duplicate_key(data: dict[str, Any]) -> bytes:
    return _replaced(
        _canonical(data), b'{"artifact_bytes":', b'{"artifact_bytes":0,"artifact_bytes":'
    )


def _not_object(_data: dict[str, Any]) -> bytes:
    return b"[]\n"


def _not_json(_data: dict[str, Any]) -> bytes:
    return b"{\n"


def _oversized(data: dict[str, Any]) -> bytes:
    data["padding"] = PADDING
    return _canonical(data)


def _other_model(data: dict[str, Any]) -> bytes:
    data["model"] = "llama3.2:1b"
    return _canonical(data)


def _duplicate_schema(vendor: bytes) -> bytes:
    return _replaced(vendor, b'{"schemaVersion":2,', b'{"schemaVersion":2,"schemaVersion":2,')


def _config_edit(old: bytes, new: bytes) -> bytes:
    """The measured-shape config blob with one exact unique fragment replaced."""
    return _replaced(_config(), old, new)


# --- streaming bounds ---------------------------------------------------------------------------


def _bounded(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """Verify with a 7-byte chunk bound; record every read request and every inflated piece."""
    built = _built(root, monkeypatch)
    monkeypatch.setattr(module, "CHUNK_BYTES", 7)
    original_read = os.read
    original_feed = module._TarStream.feed
    reads: list[int] = []
    pieces: list[int] = []

    def recording_read(descriptor: int, size: int) -> bytes:
        reads.append(size)
        return original_read(descriptor, size)

    def recording_feed(stream: object, data: bytes) -> None:
        pieces.append(len(data))
        original_feed(stream, data)

    with monkeypatch.context() as patch:
        patch.setattr(os, "read", recording_read)
        patch.setattr(module._TarStream, "feed", recording_feed)
        outcome = _outcome(module, built.bundle)
    return f"{outcome} largest-read={max(reads, default=0)} largest-piece={max(pieces, default=0)}"


def _retention(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """Verify a bundle whose model layer is above the JSON bound; report what streaming kept."""
    built = _built(root, monkeypatch, _with_layer(0, BIG_GGUF))
    original = module._stream
    seen: list[Any] = []

    def recording(path: Path) -> Any:
        streamed = original(path)
        seen.append(streamed)
        return streamed

    monkeypatch.setattr(module, "_stream", recording)
    outcome = _outcome(module, built.bundle)
    if not seen:
        return outcome
    records = seen[0].records
    (model,) = [record for record in records if record.name == _blob_name(BIG_GGUF)]
    over = [record.name for record in records if len(record.content or b"") > JSON_BOUND]
    return (
        f"{outcome} model-kept={model.content is not None} model-head={len(model.head)} "
        f"over-bound={len(over)}"
    )


@dataclass(frozen=True, slots=True)
class Control:
    """One control: its runner, the outcome the real verifier must give, and the named mutant
    of the verifier that must change that outcome."""

    run: Runner
    expected: str
    mutant: str


# Every top-level key of the bundle manifest except model (its own control below).
MANIFEST_KEYS: Final = (
    "format",
    "provider",
    "version",
    "licence",
    "source_url",
    "artifact_path",
    "artifact_format",
    "artifact_bytes",
    "artifact_sha256",
    "blobs",
    "config_facts",
    "gguf",
    "candidate_model_store",
    "installed_layout_measured",
    "open_reason",
    "qualification",
    "signature_verified",
    "executed",
    "installed",
    "loaded",
)

_FIELD_CONTROLS: Final = {
    f"manifest-field-{key}": Control(
        _manifest_case(_changed(key)), "BUNDLE_MANIFEST_MISMATCH", "drop-manifest-compare"
    )
    for key in MANIFEST_KEYS
}

CONTROLS: Final[Mapping[str, Control]] = MappingProxyType(
    {
        # Healthy bundles: verified, with the exact report.
        "verifies": Control(_verifies, "VERIFIED", "header-mode-0755"),
        "report": Control(_report, "EXPECTED", "plan-owner-root"),
        # Custody of the bundle file.
        "bundle-symlink": Control(_bundle_symlink, "BUNDLE_NOT_REGULAR", "stat-follows-link"),
        "bundle-directory": Control(_bundle_directory, "BUNDLE_NOT_REGULAR", "drop-regular-check"),
        "bundle-missing": Control(_bundle_missing, "BUNDLE_MISSING", "missing-escapes"),
        "bundle-empty": Control(_bundle_empty, "BUNDLE_SIZE", "drop-empty-check"),
        "replaced-at-open": Control(
            _replaced_at_open, "BUNDLE_CHANGED swaps=1", "drop-descriptor-identities"
        ),
        "replaced-after-read": Control(
            _replaced_after_read, "BUNDLE_CHANGED fstats=2", "drop-path-recheck"
        ),
        # The gzip envelope: the fixed header, one member, CRC32 and ISIZE, nothing after.
        "gzip-header-mtime": Control(
            _bundle_case(_header_mtime), "GZIP_HEADER", "drop-gzip-header"
        ),
        "gzip-header-xfl": Control(_bundle_case(_header_xfl), "GZIP_HEADER", "drop-gzip-header"),
        "gzip-second-member": Control(
            _bundle_case(_second_member), "GZIP_SECOND_MEMBER", "no-second-member-code"
        ),
        "gzip-trailing-byte": Control(
            _bundle_case(_trailing_byte), "GZIP_TRAILING_BYTES", "drop-trailing-refusal"
        ),
        "gzip-crc": Control(_bundle_case(_wrong_crc), "GZIP_CRC", "drop-crc"),
        "gzip-isize": Control(_bundle_case(_wrong_isize), "GZIP_SIZE", "drop-isize"),
        "gzip-truncated": Control(_bundle_case(_half), "GZIP_TRUNCATED", "drop-eof-check"),
        "gzip-short-trailer": Control(
            _bundle_case(_short_trailer), "GZIP_TRAILER", "drop-trailer-length"
        ),
        "gzip-invalid": Control(_invalid_deflate, "GZIP_INVALID", "zlib-error-escapes"),
        # Each header equals the builder's canonical header for its name and size.
        "header-mode": Control(
            _header_case(_set("mode", 0o600)), "TAR_HEADER", "drop-header-compare"
        ),
        "header-mtime": Control(
            _header_case(_set("mtime", 1)), "TAR_HEADER", "drop-header-compare"
        ),
        "header-uid": Control(_header_case(_set("uid", 1000)), "TAR_HEADER", "drop-header-compare"),
        "header-uname": Control(
            _header_case(_set("uname", "root")), "TAR_HEADER", "drop-header-compare"
        ),
        "header-aregtype": Control(
            _header_case(_set("type", tarfile.AREGTYPE)), "TAR_HEADER", "drop-header-compare"
        ),
        "header-gnu-format": Control(
            _header_case(None, tarfile.GNU_FORMAT),
            "TAR_HEADER",
            "drop-header-compare",
        ),
        "header-checksum": Control(_tar_case(_checksum_digit), "TAR_HEADER", "drop-header-compare"),
        # Zero padding, strictly sorted unique names, exactly the end blocks and record fill.
        "padding": Control(_tar_case(_padding_byte), "TAR_PADDING", "drop-padding-check"),
        "unsorted": Control(_members_case(_swap_first_two), "TAR_ORDER", "drop-order"),
        "duplicate-member": Control(_members_case(_first_twice), "TAR_ORDER", "drop-order"),
        "tar-truncated": Control(_tar_case(_tar_cut), "TAR_TRUNCATED", "drop-truncation-check"),
        "end-short": Control(_tar_case(_end_short), "TAR_END", "drop-end-length"),
        "end-one-block": Control(_tar_case(_end_one_block), "TAR_END", "drop-end-length"),
        "end-missing": Control(_tar_case(_end_missing), "TAR_END", "drop-end-length"),
        "end-extra-record": Control(
            _tar_case(_end_extra_record), "TAR_TRAILING_DATA", "drop-end-overrun"
        ),
        "end-nonzero": Control(_tar_case(_end_nonzero), "TAR_END_DATA", "drop-end-data-check"),
        # Exactly manifest.json, the vendor manifest and one blob per descriptor.
        "extra-blob-member": Control(
            _members_case(_added((_blob_name(STRAY), STRAY))), "TAR_MEMBER_SET", "drop-member-set"
        ),
        "extra-unknown-member": Control(
            _members_case(_added(("extra.txt", b"extra\n"))), "TAR_MEMBER_NAME", "admit-any-name"
        ),
        "missing-blob-member": Control(
            _members_case(_without(_blob_name(POLICY))), "TAR_MEMBER_SET", "drop-member-set"
        ),
        "missing-bundle-manifest": Control(
            _members_case(_without(MANIFEST_MEMBER)), "TAR_MEMBER_SET", "drop-member-presence"
        ),
        "second-vendor-member": Control(
            _members_case(_second_vendor), "TAR_MEMBER_COUNT", "drop-member-count"
        ),
        "too-many-blob-members": Control(
            _members_case(_added(*((_blob_name(blob), blob) for blob in EXTRA_BLOBS))),
            "TAR_MEMBER_COUNT",
            "drop-member-count",
        ),
        "vendor-member-path": Control(
            _members_case(_vendor_renamed), "TAR_MEMBER_SET", "vendor-any-path"
        ),
        "oversized-bundle-manifest": Control(
            _manifest_case(_oversized), "TAR_MEMBER_SIZE", "drop-member-size-bound"
        ),
        # Every blob's streamed size and SHA256 equal its descriptor; the vendor manifest is
        # the pinned one before it is parsed.
        "blob-byte": Control(
            _members_case(_payload(_blob_name(GGUF), _flipped)), "BLOB_DIGEST", "drop-blob-digest"
        ),
        "blob-size": Control(
            _members_case(_payload(_blob_name(TEMPLATE), lambda data: data + b"x")),
            "BLOB_SIZE",
            "drop-blob-size",
        ),
        "vendor-bytes": Control(
            _members_case(_payload(VENDOR_MEMBER, lambda data: data + b" ")),
            "MANIFEST_PIN",
            "drop-vendor-pin",
        ),
        "vendor-duplicate-key": Control(
            _content_case(vendor_edit=_duplicate_schema),
            "MANIFEST_DUPLICATE_KEY",
            "blobs-from-bundle-manifest",
        ),
        # The config facts, the GGUF DATA and the params object are derived again.
        "config-fact": Control(
            _content_case(config=_config(LAYERS, file_type="Q8_0")),
            "CONFIG_FACTS",
            "skip-config-facts",
        ),
        "config-duplicate-key": Control(
            _content_case(
                config=_config_edit(
                    b'{"model_format":"gguf",', b'{"model_format":"gguf","model_format":"gguf",'
                )
            ),
            "CONFIG_DUPLICATE_KEY",
            "skip-config-facts",
        ),
        "config-over-bound": Control(
            _content_case(config=_config(LAYERS, padding=PADDING)),
            "JSON_BLOB_SIZE",
            "drop-json-blob-bound",
        ),
        "gguf-magic": Control(
            _content_case(layers=_with_layer(0, _gguf(magic=b"GGUX"))), "GGUF_MAGIC", "skip-gguf"
        ),
        "gguf-version": Control(
            _content_case(layers=_with_layer(0, _gguf(version=2))), "GGUF_VERSION", "skip-gguf"
        ),
        "params-not-object": Control(
            _content_case(layers=_with_layer(4, b'["<|eot_id|>"]')), "PARAMS_TYPE", "skip-params"
        ),
        "params-duplicate-key": Control(
            _content_case(layers=_with_layer(4, b'{"stop":["<|eot_id|>"],"stop":["<|end|>"]}')),
            "PARAMS_DUPLICATE_KEY",
            "skip-params",
        ),
        # manifest.json is strict JSON naming a known model and equal to the derived bytes.
        "unknown-model": Control(
            _manifest_case(_other_model), "MODEL_UNKNOWN", "model-not-from-manifest"
        ),
        "manifest-duplicate-key": Control(
            _manifest_case(_duplicate_key),
            "BUNDLE_MANIFEST_DUPLICATE_KEY",
            "bundle-manifest-plain-json",
        ),
        "manifest-not-object": Control(
            _manifest_case(_not_object), "BUNDLE_MANIFEST_TYPE", "bundle-manifest-plain-json"
        ),
        "manifest-not-json": Control(
            _manifest_case(_not_json), "BUNDLE_MANIFEST_JSON", "bundle-manifest-plain-json"
        ),
        **_FIELD_CONTROLS,
        "manifest-blob-row": Control(
            _manifest_case(_nested(("blobs", 1, "sha256"), "0" * 64)),
            "BUNDLE_MANIFEST_MISMATCH",
            "drop-manifest-compare",
        ),
        "manifest-store-mode": Control(
            _manifest_case(_nested(("candidate_model_store", "mode"), "0755")),
            "BUNDLE_MANIFEST_MISMATCH",
            "drop-manifest-compare",
        ),
        "manifest-gguf-count": Control(
            _manifest_case(_nested(("gguf", "tensor_count"), 7)),
            "BUNDLE_MANIFEST_MISMATCH",
            "drop-manifest-compare",
        ),
        "manifest-architecture": Control(
            _manifest_case(_nested(("config_facts", "architecture"), "arm64")),
            "BUNDLE_MANIFEST_MISMATCH",
            "drop-manifest-compare",
        ),
        "manifest-key-removed": Control(
            _manifest_case(_without_key), "BUNDLE_MANIFEST_MISMATCH", "drop-manifest-compare"
        ),
        "manifest-key-added": Control(
            _manifest_case(_with_key), "BUNDLE_MANIFEST_MISMATCH", "drop-manifest-compare"
        ),
        "manifest-indented": Control(
            _manifest_case(_indented), "BUNDLE_MANIFEST_MISMATCH", "drop-manifest-compare"
        ),
        "manifest-no-final-newline": Control(
            _manifest_case(_no_final_newline), "BUNDLE_MANIFEST_MISMATCH", "drop-manifest-compare"
        ),
        # Streaming bounds: no read and no inflated piece above the chunk bound, and no member
        # above the JSON bound kept beyond its 24-byte head.
        "bounded-reads": Control(
            _bounded, "VERIFIED largest-read=7 largest-piece=7", "unbounded-read"
        ),
        "bounded-inflate": Control(
            _bounded, "VERIFIED largest-read=7 largest-piece=7", "unbounded-inflate"
        ),
        "retention-bound": Control(
            _retention,
            "VERIFIED model-kept=False model-head=24 over-bound=0",
            "retain-every-member",
        ),
    }
)

# In-memory edits of the real verifier text: (exact unique original, replacement).
MUTANTS: Final[Mapping[str, tuple[tuple[str, str], ...]]] = MappingProxyType(
    {
        "header-mode-0755": (("entry.mode = builder.MEMBER_MODE", "entry.mode = 0o755"),),
        "plan-owner-root": (('"owner": builder.MODEL_STORE_OWNER,', '"owner": "root",'),),
        "stat-follows-link": (("before = path.lstat()", "before = path.stat()"),),
        "drop-regular-check": (("if not stat.S_ISREG(before.st_mode):", "if False:"),),
        "missing-escapes": (('raise QualificationError("BUNDLE_MISSING") from exc', "raise"),),
        "drop-empty-check": (("if before.st_size <= 0:", "if False:"),),
        "drop-descriptor-identities": (
            (
                "if not stat.S_ISREG(opened.st_mode) or _identity(opened) != _identity(before):",
                "if not stat.S_ISREG(opened.st_mode):",
            ),
            ("or _identity(after) != _identity(before)", "or False"),
        ),
        "drop-path-recheck": (("or _identity(path.lstat()) != _identity(before)", "or False"),),
        "drop-gzip-header": (
            ("if bytes(self._header) != builder.GZIP_HEADER[: len(self._header)]:", "if False:"),
        ),
        "no-second-member-code": (("if extra.startswith(GZIP_MAGIC):", "if False:"),),
        "drop-trailing-refusal": (('raise QualificationError("GZIP_TRAILING_BYTES")', "pass"),),
        "drop-crc": (("if crc != self._crc:", "if False:"),),
        "drop-isize": (("if size != self.tar_bytes & builder.GZIP_SIZE_MASK:", "if False:"),),
        "drop-eof-check": (("if not self._engine.eof:", "if False:"),),
        "drop-trailer-length": (("if len(self._trailer) < GZIP_TRAILER.size:", "if False:"),),
        "zlib-error-escapes": (("except zlib.error as exc:", "except EOFError as exc:"),),
        "drop-header-compare": (("if block != canonical:", "if False:"),),
        "drop-padding-check": ((r'if bytes(view[:used]).strip(b"\x00"):', "if False:"),),
        "drop-order": (("if name <= self._last:", "if False:"),),
        "drop-truncation-check": (
            ("if self._block or self._remaining or self._padding:", "if False:"),
        ),
        "drop-end-length": (("if self._end is None or self._ended != self._end:", "if False:"),),
        "drop-end-overrun": (("if len(view) > room:", "if False:"),),
        "drop-end-data-check": ((r'if bytes(view[:room]).strip(b"\x00"):', "if False:"),),
        "drop-member-set": (
            ("if set(records) != {builder.MANIFEST_MEMBER, vendor_member, *members}:", "if False:"),
        ),
        "admit-any-name": (('raise QualificationError("TAR_MEMBER_NAME")', "return _BLOB"),),
        "drop-member-presence": (("if record is None or record.content is None:", "if False:"),),
        "drop-member-count": (("if self._counts[kind] > self._limits[kind]:", "if False:"),),
        "vendor-any-path": (
            (
                "vendor_member = builder._member(builder._store_manifest(name, tag))",
                "vendor_member = next(n for n in records if n.startswith(_VENDOR_PREFIX))",
            ),
        ),
        "drop-member-size-bound": (("elif size > self._manifest_limit:", "elif False:"),),
        "drop-blob-digest": (("if records[member].sha256 != blob.sha256:", "if False:"),),
        "drop-blob-size": (("if records[member].size != blob.size:", "if False:"),),
        "drop-vendor-pin": (
            ("if (len(vendor), hashlib.sha256(vendor).hexdigest()) != pinned:", "if False:"),
        ),
        "blobs-from-bundle-manifest": (
            (
                "blobs = builder._model_manifest(vendor, row)",
                (
                    "blobs = tuple(builder.Blob(item['mediaType'], item['sha256'], item['bytes'])"
                    " for item in data['blobs'])"
                ),
            ),
        ),
        "skip-config-facts": (
            (
                "facts = builder._config_facts(_json_blob(records, config), layers, row)",
                "facts = {}",
            ),
        ),
        "drop-json-blob-bound": (("if content is None:", "if False:"),),
        "skip-gguf": (("gguf = builder._gguf(records[_blob_member(model)].head)", "gguf = {}"),),
        "skip-params": (
            ("builder._strict_json(_json_blob(records, params), builder._PARAMS_JSON)", "pass"),
        ),
        "model-not-from-manifest": (('model = data.get("model")', "model = builder.MODELS[0]"),),
        "bundle-manifest-plain-json": (
            ("data = builder._strict_json(raw, _BUNDLE_JSON)", "data = json.loads(raw)"),
        ),
        "drop-manifest-compare": (("if builder._canonical(expected) != raw:", "if False:"),),
        "unbounded-read": (
            (
                "chunk = os.read(descriptor, min(CHUNK_BYTES, remaining))",
                "chunk = os.read(descriptor, remaining)",
            ),
        ),
        "unbounded-inflate": (
            ("piece = engine.decompress(data, CHUNK_BYTES)", "piece = engine.decompress(data)"),
        ),
        "retain-every-member": (("keep = size <= self._retain", "keep = True"),),
    }
)


def _verifier_text() -> str:
    return Path(verifier.__file__).read_text(encoding="utf-8")


def _mutant_module(monkeypatch: pytest.MonkeyPatch, mutant: str) -> ModuleType:
    """An executed copy of the real verifier text with one named mutant applied in memory."""
    filename = verifier.__file__
    source = _verifier_text()
    for old, new in MUTANTS[mutant]:
        assert source.count(old) == 1, (mutant, old)
        source = source.replace(old, new)
    name = verifier.__name__ + "_mutant"
    module = ModuleType(name)
    module.__file__ = filename
    # A package keeps the copy from inserting the repository root into sys.path.
    module.__package__ = "scripts.deploy"
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source, filename, "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def test_every_named_mutant_belongs_to_a_control_and_applies_once() -> None:
    source = _verifier_text()
    assert {control.mutant for control in CONTROLS.values()} == set(MUTANTS)
    for edits in MUTANTS.values():
        for old, new in edits:
            assert source.count(old) == 1, old
            assert old != new


def test_every_refusal_code_the_verifier_raises_has_a_control() -> None:
    # RED if a new refusal of the verifier has no control and so no measured mutant.
    raised: set[object] = set()
    for node in ast.walk(ast.parse(_verifier_text())):
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "QualificationError":
            (code,) = node.args
            assert isinstance(code, ast.Constant)
            raised.add(code.value)
    assert len(raised) == 29
    assert raised <= {control.expected.split()[0] for control in CONTROLS.values()}


@pytest.mark.parametrize("case", sorted(CONTROLS))
def test_control_on_the_verifier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    control = CONTROLS[case]
    assert control.run(tmp_path, monkeypatch, verifier) == control.expected


@pytest.mark.parametrize("case", sorted(CONTROLS))
def test_named_mutant_turns_its_control_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    # Lessons 46 and 81: the same control, input and comparison run on the real verifier and on
    # the verifier text with the control's named mutant; the mutant must change the outcome.
    control = CONTROLS[case]
    healthy, changed = tmp_path / "healthy", tmp_path / "mutant"
    healthy.mkdir()
    changed.mkdir()
    assert control.run(healthy, monkeypatch, verifier) == control.expected
    mutant = _mutant_module(monkeypatch, control.mutant)
    assert control.run(changed, monkeypatch, mutant) != control.expected


def test_the_builder_values_these_controls_rely_on_are_pinned() -> None:
    # RED if a builder value this file copies or bounds by literal moves.
    assert builder.MODELS == ("llama3.2:3b", "gemma4:e4b", DISTILLED)
    approved = builder.PINS[MODEL]
    assert (
        approved.model,
        approved.provider,
        approved.source_url,
        approved.licence,
        approved.model_family,
        approved.file_type,
    ) == (
        "llama3.2:3b",
        "ollama",
        "https://registry.ollama.ai/v2/library/llama3.2/manifests/3b",
        "Meta Llama 3.2 Community License",
        "llama",
        "Q4_K_M",
    )
    assert builder.MAX_JSON_BLOB_BYTES == builder.MAX_MANIFEST_BYTES == JSON_BOUND == 65536
    assert builder.MAX_LAYERS + 1 == MAX_BLOB_MEMBERS == 17
    assert builder.GGUF_HEADER.size == GGUF_HEAD == 24
    assert builder.TAR_END_BLOCKS == 2
    assert builder.GZIP_HEADER == GZIP_HEADER


def test_mutation_helpers_are_identities_on_a_built_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # RED if a helper adds a change of its own: then a refusal could come from the helper.
    built = _built(tmp_path, monkeypatch)
    bundle = built.bundle.read_bytes()
    names = [name for name, _ in built.members()]
    expected = {
        MANIFEST_MEMBER,
        VENDOR_MEMBER,
        *(_blob_name(content) for _, content in built.contents()),
    }
    assert names == sorted(expected)
    assert _pack(built.members()) == built.tar
    assert gzip.decompress(_gzip(built.tar)) == built.tar
    assert _gzip(built.tar)[:10] == bundle[:10] == GZIP_HEADER
    assert len(built.tar) % RECORD == 0
    framed = _write(built, _gzip(_pack(built.members())))
    assert verifier.verify_bundle(framed) == _expected_report(built, framed)


def test_legacy_model_envelope_reports_its_format_and_checks_the_vendor_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = _built(tmp_path, monkeypatch)
    members = dict(built.members())
    manifest = json.loads(members[MANIFEST_MEMBER])
    assert manifest["format"] == "trader.ollama-model-bundle.v1"
    manifest["format"] = "trader.cli-bundle.v1"
    members[MANIFEST_MEMBER] = _canonical(manifest)
    legacy = _write(built, _gzip(_pack(sorted(members.items()))))
    assert verifier.verify_bundle(legacy) == {
        **_expected_report(built, legacy),
        "format": "trader.cli-bundle.v1",
    }

    members[VENDOR_MEMBER] += b"\n"
    changed = _write(built, _gzip(_pack(sorted(members.items()))), "changed.tar.gz")
    assert _outcome(verifier, changed) == "MANIFEST_PIN"


def test_two_builds_verify_to_one_tar_sha256(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # RED if two builds of the same pinned model verify to different identities, or if the
    # verifier's tar_sha256 is not the builder's.
    built = _built(tmp_path, monkeypatch)
    second = tmp_path / "second.tar.gz"
    source = tmp_path / "source"
    rebuilt = builder.build_bundle(MODEL, source / "vendor.json", source / "blobs", second)
    one = verifier.verify_bundle(built.bundle)
    two = verifier.verify_bundle(second)
    assert one == two == _expected_report(built)
    tar = gzip.decompress(second.read_bytes())
    assert one["tar_sha256"] == two["tar_sha256"] == rebuilt["tar_sha256"] == _sha(tar)


@pytest.mark.parametrize("level", [0, 1, 6])
def test_another_deflate_encoding_of_the_same_tar_verifies_to_the_same_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, level: int
) -> None:
    # RED if acceptance depends on the compressed bytes instead of the inflated tar.
    built = _built(tmp_path, monkeypatch)
    other = _write(built, _gzip(built.tar, level=level), f"level-{level}.tar.gz")
    report = verifier.verify_bundle(other)
    assert report == _expected_report(built, other)
    assert report["tar_sha256"] == _sha(built.tar)


def test_main_reports_and_refuses_with_closed_reasons(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    built = _built(tmp_path, monkeypatch)
    assert verifier.main(["--bundle", str(built.bundle)]) == 0
    assert json.loads(capsys.readouterr().out) == _expected_report(built)
    # RED if a refusal echoes its path or reports anything but the closed reason.
    hidden = tmp_path / "hidden-5b1e"
    hidden.mkdir()
    tampered = hidden / "bundle.tar.gz"
    tampered.write_bytes(_wrong_crc(built.bundle.read_bytes()))
    cases = (
        (tampered, "GZIP_CRC"),
        (hidden / "absent.tar.gz", "BUNDLE_MISSING"),
        (hidden, "BUNDLE_NOT_REGULAR"),
        # An OS error other than a missing file (a regular file used as a directory).
        (tampered / "child", "INPUT_INVALID"),
    )
    for path, reason in cases:
        assert verifier.main(["--bundle", str(path)]) == 1
        captured = capsys.readouterr()
        assert json.loads(captured.out) == {"status": "REFUSED", "reason": reason}
        assert "hidden-5b1e" not in captured.out + captured.err


def _build_distilled(
    root: Path, monkeypatch: pytest.MonkeyPatch, change: str = "original"
) -> Built:
    model = _gguf(tensors=8, values=6)
    projector = _gguf(tensors=9, values=5)
    template = b"{{ if .Prompt }} .Prompt }}<|im_end|>{{ end }}"
    params = b'{"stop":["<think>",".Prompt }}<|im_end|>"]}'
    layers: Layers = (
        (MODEL_TYPE, model),
        (TEMPLATE_TYPE, template),
        ("application/vnd.ollama.image.projector", projector),
        (PARAMS_TYPE, params),
    )
    rootfs = [model, projector, template, params]
    if change == "manifest-order":
        layers = (layers[0], layers[2], layers[1], layers[3])
    if change == "rootfs-order":
        rootfs = [model, template, projector, params]
    config = _canonical(
        {
            "model_format": "gguf",
            "model_family": "qwen35",
            "model_families": ["qwen35"],
            "model_type": "4.33B",
            "file_type": "Q4_K_M" if change == "inferred-file-type" else "unknown",
            "architecture": "amd64",
            "os": "linux",
            "config": {
                "format": "gguf",
                "architecture": "qwen35",
                "parameters": "4.33B",
                "size": "2.78B",
            },
            "descriptor": {"created": "2026-08-02T05:40:26.000Z"},
            "rootfs": {"type": "layers", "diff_ids": [_digest(content) for content in rootfs]},
        }
    )
    vendor = _manifest(config, layers)
    row = dataclasses.replace(
        builder.PINS[DISTILLED], manifest_bytes=len(vendor), manifest_sha256=_sha(vendor)
    )
    monkeypatch.setattr(builder, "PINS", MappingProxyType({**builder.PINS, DISTILLED: row}))
    blobs = root / "blobs"
    blobs.mkdir()
    for body in (config, *(payload for _, payload in layers)):
        (blobs / f"sha256-{_sha(body)}").write_bytes(body)
    manifest = root / "vendor.json"
    manifest.write_bytes(vendor)
    bundle = root / "model.tar.gz"
    builder.build_bundle(DISTILLED, manifest, blobs, bundle)
    return Built(root, bundle, gzip.decompress(bundle.read_bytes()), vendor, config, layers)


def test_distilled_registry_bundle_preserves_publisher_bytes_and_namespace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = _build_distilled(tmp_path, monkeypatch)
    path = "manifests/hf.co/mradermacher/DeepSeek-V4-Pro-Qwen3.5-4B-GGUF/Q4_K_M"
    members = dict(built.members())
    expected = {f"artifact/{path}": built.vendor}
    expected.update({_blob_name(body): body for _, body in built.contents()})
    declared = json.loads(members.pop(MANIFEST_MEMBER))
    assert members == expected
    assert declared["config_facts"]["file_type"] == "unknown"
    assert declared["projector_gguf"] == {"version": 3, "tensor_count": 9, "kv_count": 5}
    report = verifier.verify_bundle(built.bundle)
    assert report["model"] == DISTILLED
    assert report["tar_sha256"] == _sha(built.tar)
    assert report["installed"] is report["loaded"] is report["executed"] is False
    store = report["model_store_plan"]
    assert isinstance(store, dict)
    assert store["rows"][0]["path"] == path

    # Only the two models distributed before the new format can have a legacy envelope.
    declared["format"] = "trader.cli-bundle.v1"
    members[MANIFEST_MEMBER] = _canonical(declared)
    changed = _write(built, _gzip(_pack(sorted(members.items()))))
    assert _outcome(verifier, changed) == "BUNDLE_MANIFEST_MISMATCH"


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("manifest-order", "DISTILLED_LAYER_LAYOUT"),
        ("rootfs-order", "DISTILLED_CONFIG_FACTS"),
        ("inferred-file-type", "DISTILLED_CONFIG_FACTS"),
    ],
)
def test_distilled_registry_bundle_rejects_changed_distribution_facts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str, reason: str
) -> None:
    with pytest.raises(builder.QualificationError, match=f"^{reason}$"):
        _build_distilled(tmp_path, monkeypatch, change)
    assert not (tmp_path / "model.tar.gz").exists()


QWEN_MODEL = "qwen3.5:2b-q4_K_M"
QWEN_PROJECTOR_TYPE = "application/vnd.ollama.image.projector"
QWEN_CONFIG = (
    b'{"model_format":"gguf","model_family":"qwen35","model_families":["qwen35"],'
    b'"model_type":"1.9B","file_type":"Q4_K_M","renderer":"qwen3.5",'
    b'"parser":"qwen3.5","requires":"0.30.0"}'
)


def _qwen_built(root: Path, monkeypatch: pytest.MonkeyPatch) -> Built:
    """Independent tiny Qwen source with both model and projector headers, no cache input."""
    layers: Layers = (
        (QWEN_PROJECTOR_TYPE, _gguf(tensors=9, values=4)),
        (MODEL_TYPE, _gguf(tensors=7, values=5)),
        (TEMPLATE_TYPE, b"qwen template"),
        (LICENSE_TYPE, b"synthetic Apache-2.0"),
        (PARAMS_TYPE, b'{"temperature":1}'),
    )
    data = {
        "schemaVersion": 2,
        "mediaType": MANIFEST_TYPE,
        "config": _descriptor(CONFIG_TYPE, QWEN_CONFIG),
        "layers": [
            {
                **_descriptor(media, body),
                **({"from": "mmproj.gguf" if index == 0 else "model.gguf"} if index < 2 else {}),
            }
            for index, (media, body) in enumerate(layers)
        ],
        "runner": "llamacpp",
        "format": "gguf",
    }
    vendor = json.dumps(data, separators=(",", ":")).encode("ascii")
    # Explicit historical codec injection; this name is not publicly selected.
    row = builder.ModelPin(
        QWEN_MODEL,
        "ollama",
        "https://registry.ollama.ai/v2/library/qwen3.5/manifests/2b-q4_K_M",
        len(vendor),
        _sha(vendor),
        "Apache-2.0",
        "qwen35",
        "Q4_K_M",
    )
    monkeypatch.setattr(builder, "MODELS", (*builder.MODELS, QWEN_MODEL))
    monkeypatch.setattr(builder, "PINS", MappingProxyType({**builder.PINS, QWEN_MODEL: row}))
    blobs = root / "source" / "blobs"
    blobs.mkdir(parents=True)
    for content in (QWEN_CONFIG, *(body for _, body in layers)):
        (blobs / f"sha256-{_sha(content)}").write_bytes(content)
    manifest = root / "source" / "vendor.json"
    manifest.write_bytes(vendor)
    output = root / "qwen.tar.gz"
    builder.build_bundle(QWEN_MODEL, manifest, blobs, output)
    return Built(root, output, gzip.decompress(output.read_bytes()), vendor, QWEN_CONFIG, layers)


def test_qwen_bundle_verifier_preserves_projector_and_model_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Skipping Qwen dispatch or using the old Llama schema rejects this healthy original shape."""
    built = _qwen_built(tmp_path, monkeypatch)
    result = verifier.verify_bundle(built.bundle)
    assert (
        result["model"],
        result["blob_count"],
        result["installed"],
        result["loaded"],
        result["executed"],
    ) == ("qwen3.5:2b-q4_K_M", 6, False, False, False)
    assert result["artifact_sha256"] == _sha(built.vendor)
    assert result["tar_sha256"] == _sha(built.tar)
    store = result["model_store_plan"]
    assert isinstance(store, dict)
    rows = store["rows"]
    assert len(rows) == 7
    expected = {
        "manifests/registry.ollama.ai/library/qwen3.5/2b-q4_K_M",
        *(f"blobs/sha256-{_sha(body)}" for _, body in built.contents()),
    }
    assert {row["path"] for row in rows} == expected


def test_qwen_verifier_recomputes_projector_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bundle-manifest projector claim cannot replace the streamed projector's measured head."""
    built = _qwen_built(tmp_path, monkeypatch)
    members = built.members()
    changed = []
    for name, payload in members:
        modified = payload
        if name == "manifest.json":
            body = json.loads(payload)
            body["projector_gguf"]["tensor_count"] = 100
            modified = _canonical(body)
        changed.append((name, modified))
    assert _outcome(verifier, _write(built, _gzip(_pack(changed)))) == "BUNDLE_MANIFEST_MISMATCH"


def test_qwen_verifier_rejects_changed_projector_blob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The projector is checked by its original digest, not just model metadata."""
    built = _qwen_built(tmp_path, monkeypatch)
    projector = _blob_name(built.layers[0][1])
    members = [
        (name, b"X" + body[1:] if name == projector else body) for name, body in built.members()
    ]
    assert _outcome(verifier, _write(built, _gzip(_pack(members)))) == "BLOB_DIGEST"


class _Tee:
    def __init__(self) -> None:
        self.members: dict[str, bytearray] = {}
        self.current = ""
        self.sizes: dict[str, int] = {}

    def begin(self, name: str, size: int) -> None:
        assert name not in self.members
        self.current = name
        self.members[name] = bytearray()
        self.sizes[name] = size

    def write(self, data: memoryview) -> None:
        self.members[self.current].extend(data)

    def end(self, record: verifier._Record) -> None:
        raw = bytes(self.members[self.current])
        assert len(raw) == self.sizes[self.current] == record.size
        assert hashlib.sha256(raw).hexdigest() == record.sha256


@pytest.mark.parametrize("model", ["llama", "gemma", "distilled", "historical-qwen"])
def test_private_tee_preserves_all_original_payloads_and_read_only_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, model: str
) -> None:
    constructors: Mapping[str, Callable[[Path, pytest.MonkeyPatch], Built]] = {
        "llama": _built,
        "gemma": _gemma_built,
        "historical-qwen": _qwen_built,
        "distilled": _build_distilled,
    }
    built = constructors[model](tmp_path, monkeypatch)
    before = verifier.verify_bundle(built.bundle)
    tee = _Tee()
    descriptor = os.open(built.bundle, os.O_RDONLY)
    try:
        os.lseek(descriptor, 3, os.SEEK_SET)
        streamed, checked = verifier._verify_held_bundle(
            descriptor,
            verifier._StreamBounds(built.bundle.stat().st_size, len(built.tar)),
            tee,
            lambda: None,
        )
        assert os.lseek(descriptor, 0, os.SEEK_CUR) == 3
        assert streamed.bundle_sha256 == hashlib.sha256(built.bundle.read_bytes()).hexdigest()
        assert (
            checked.row.model
            == {
                "llama": "llama3.2:3b",
                "gemma": "gemma4:e4b",
                "historical-qwen": "qwen3.5:2b-q4_K_M",
                "distilled": DISTILLED,
            }[model]
        )
        assert {name: bytes(raw) for name, raw in tee.members.items()} == dict(built.members())
        assert verifier.verify_bundle(built.bundle) == before
        assert before["installed"] is False
        assert before["loaded"] is False
    finally:
        os.close(descriptor)


def test_private_tee_inflated_bound_refuses_before_payload_exceeds_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = _built(tmp_path, monkeypatch)
    tee = _Tee()
    descriptor = os.open(built.bundle, os.O_RDONLY)
    try:
        with pytest.raises(verifier.StreamAdmissionError, match=r"^TAR_SIZE$"):
            verifier._verify_held_bundle(
                descriptor,
                verifier._StreamBounds(built.bundle.stat().st_size, 511),
                tee,
                lambda: None,
            )
        assert sum(len(raw) for raw in tee.members.values()) == 0
    finally:
        os.close(descriptor)


def test_private_tee_callback_error_prevents_verified_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = _built(tmp_path, monkeypatch)

    class RefusingTee(_Tee):
        def write(self, _data: memoryview) -> None:
            raise RuntimeError("controlled write failure")

    descriptor = os.open(built.bundle, os.O_RDONLY)
    try:
        with pytest.raises(RuntimeError, match=r"^controlled write failure$"):
            verifier._verify_held_bundle(
                descriptor,
                verifier._StreamBounds(built.bundle.stat().st_size, len(built.tar)),
                RefusingTee(),
                lambda: None,
            )
    finally:
        os.close(descriptor)


GEMMA = "gemma4:e4b"
GEMMA_FROM = "gemma4-validation-20260929:e4b-imatrix-attention-q6-q8-draft2"
GEMMA_CONFIG = (
    b'{"model_format":"gguf","model_family":"gemma4","model_families":["gemma4"],'
    b'"model_type":"7.5B","file_type":"Q4_K_M","renderer":"gemma4",'
    b'"parser":"gemma4","requires":"0.30.9",'
    b'"draft":{"model_format":"gguf","architecture":"gemma4-assistant"}}\n'
)
GEMMA_LAYERS: Final[Layers] = (
    (MODEL_TYPE, _gguf(tensors=13, values=7)),
    ("application/vnd.ollama.image.projector", _gguf(tensors=9, values=5)),
    ("application/vnd.ollama.image.draft", _gguf(tensors=11, values=6)),
    (TEMPLATE_TYPE, b"{{ .Prompt }}"),
    (LICENSE_TYPE, b"synthetic Apache-2.0 licence\n"),
    (PARAMS_TYPE, b'{"draft_num_predict":3,"temperature":1,"top_k":64,"top_p":0.95}\n'),
)


def _gemma_built(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    config: bytes = GEMMA_CONFIG,
    layers: Layers = GEMMA_LAYERS,
    edit: Callable[[dict[str, Any]], None] | None = None,
) -> Built:
    """Original closed Gemma schema, synthetic GGUFs and no public weight download."""
    data = {
        "schemaVersion": 2,
        "mediaType": MANIFEST_TYPE,
        "config": _descriptor(CONFIG_TYPE, config),
        "layers": [
            {**_descriptor(media, body), **({"from": GEMMA_FROM} if index < 5 else {})}
            for index, (media, body) in enumerate(layers)
        ],
        "runner": "llamacpp",
        "format": "gguf",
    }
    if edit is not None:
        edit(data)
    vendor = json.dumps(data, separators=(",", ":")).encode("ascii")
    row = dataclasses.replace(
        builder.PINS[GEMMA], manifest_bytes=len(vendor), manifest_sha256=_sha(vendor)
    )
    monkeypatch.setattr(builder, "PINS", MappingProxyType({**builder.PINS, GEMMA: row}))
    blobs = root / "source/blobs"
    blobs.mkdir(parents=True)
    for body in (config, *(body for _, body in layers)):
        (blobs / ("sha256-" + _sha(body))).write_bytes(body)
    manifest = root / "source/vendor.json"
    manifest.write_bytes(vendor)
    output = root / "gemma.tar.gz"
    builder.build_bundle(GEMMA, manifest, blobs, output)
    return Built(root, output, gzip.decompress(output.read_bytes()), vendor, config, layers)


def test_gemma_roundtrip_preserves_all_original_roles_and_false_runtime_flags(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built = _gemma_built(tmp_path, monkeypatch)
    report = verifier.verify_bundle(built.bundle)
    members = dict(built.members())
    manifest = json.loads(members["manifest.json"])
    assert report["model"] == "gemma4:e4b"
    plan = report["model_store_plan"]
    assert isinstance(plan, dict)
    assert len(plan["rows"]) == 8
    assert members["artifact/manifests/registry.ollama.ai/library/gemma4/e4b"] == built.vendor
    assert all(members[_blob_name(body)] == body for _, body in built.contents())
    assert manifest["gguf"] == {"version": 3, "tensor_count": 13, "kv_count": 7}
    assert manifest["projector_gguf"] == {"version": 3, "tensor_count": 9, "kv_count": 5}
    assert manifest["draft_gguf"] == {"version": 3, "tensor_count": 11, "kv_count": 6}
    assert manifest["format"] == "trader.ollama-model-bundle.v1"
    assert all(
        manifest[key] is False
        for key in (
            "installed_layout_measured",
            "installed",
            "loaded",
            "executed",
            "signature_verified",
        )
    )


@pytest.mark.parametrize(
    "change",
    [
        "mlx",
        "format",
        "from",
        "missing-draft",
        "extra-layer",
        "params-from",
        "draft-config",
        "rootfs",
    ],
)
def test_gemma_builder_accepts_only_the_closed_gguf_child_schema(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    def edit(data: dict[str, Any]) -> None:
        if change == "mlx":
            data["runner"] = "mlx"
        elif change == "format":
            data["format"] = "safetensors"
        elif change == "from":
            data["layers"][0]["from"] = "other.gguf"
        elif change == "missing-draft":
            data["layers"].pop(2)
        elif change == "extra-layer":
            data["layers"].append(_descriptor(TEMPLATE_TYPE, b"extra"))
        elif change == "params-from":
            data["layers"][-1]["from"] = GEMMA_FROM

    config = json.loads(GEMMA_CONFIG)
    if change == "draft-config":
        config["draft"]["model_format"] = "safetensors"
    elif change == "rootfs":
        config["rootfs"] = {"type": "layers", "diff_ids": []}
    expected = (
        "GEMMA_CONFIG_FACTS"
        if change in {"draft-config", "rootfs"}
        else (
            "MANIFEST_LAYER_COUNT"
            if change in {"missing-draft", "extra-layer"}
            else "MANIFEST_SCHEMA"
        )
    )
    with pytest.raises(builder.QualificationError) as caught:
        _gemma_built(tmp_path, monkeypatch, config=_canonical(config), edit=edit)
    assert caught.value.args == (expected,)


@pytest.mark.parametrize("role", [0, 1, 2])
def test_gemma_builder_checks_each_main_projector_and_draft_gguf_header(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    role: int,
) -> None:
    layers = list(GEMMA_LAYERS)
    media, body = layers[role]
    layers[role] = (media, b"BAD!" + body[4:])
    with pytest.raises(builder.QualificationError) as caught:
        _gemma_built(tmp_path, monkeypatch, layers=tuple(layers))
    assert caught.value.args == ("GGUF_MAGIC",)


def test_gemma_verifier_rederives_draft_header_instead_of_trusting_bundle_claim(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built = _gemma_built(tmp_path, monkeypatch)
    changed = []
    for name, content in built.members():
        updated = content
        if name == "manifest.json":
            manifest = json.loads(content)
            manifest["draft_gguf"]["tensor_count"] = 999
            updated = _canonical(manifest)
        changed.append((name, updated))
    built.bundle.write_bytes(_gzip(_pack(changed)))
    with pytest.raises(builder.QualificationError) as caught:
        verifier.verify_bundle(built.bundle)
    assert caught.value.args == ("BUNDLE_MANIFEST_MISMATCH",)


@pytest.mark.parametrize("role", [0, 1, 2])
def test_gemma_verifier_checks_each_whole_gguf_blob_digest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    role: int,
) -> None:
    built = _gemma_built(tmp_path, monkeypatch)
    member = _blob_name(built.layers[role][1])
    changed = [
        (name, body[:-1] + b"X" if name == member else body) for name, body in built.members()
    ]
    built.bundle.write_bytes(_gzip(_pack(changed)))
    with pytest.raises(builder.QualificationError) as caught:
        verifier.verify_bundle(built.bundle)
    assert caught.value.args == ("BLOB_DIGEST",)


def test_large_pinned_gemma_member_header_keeps_full_64bit_size_and_exact_tar_bound() -> None:
    """Actual USTAR framing of the declared size, without creating weight bytes."""
    size = 5_493_439_296
    name = "artifact/blobs/sha256-" + "a" * 64
    member = tarfile.TarInfo(name)
    member.size, member.mode = size, 0o644
    header = member.tobuf(tarfile.USTAR_FORMAT, "utf-8", "strict")
    assert verifier._header(header) == (name, size)
    stream = verifier._TarStream(bounds=verifier._StreamBounds(1, size + 511))
    with pytest.raises(verifier.StreamAdmissionError) as caught:
        stream.feed(header)
    assert caught.value.args == ("TAR_SIZE",)
    assert builder.MAX_BLOB_BYTES == 8_589_934_591
