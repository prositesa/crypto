# ruff: noqa: INP001 - standalone deploy-test namespace, no new package marker.
"""Offline pinned CLI bundle controls; synthetic archives never qualify a native release.

Every archive here is synthetic: the pin table is monkeypatched to the synthetic bytes and no
vendor artifact is opened. Each refusal control names, in a comment, the mutant of the builder
that turns it RED. Where guards overlap (the member type and link-name checks, the first-block
length check and tarfile's own header checks, the three input identity comparisons, stat
against lstat, the gzip MTIME, the bundle member typeflag, the archive pin against parsing),
test_named_mutant_measurement executes every named mutant of those controls in memory on the
real builder text, singly and combined, and records each single mutant that the overlap leaves
GREEN (AGENTS lesson 46). The mutants named by the other rows are stated in their comments and
not executed here.

This is the control set of the single-member rows (agy, Kimi, Codex and Copilot) of the one B10
builder (AMENDMENT SIMPLIFY-P6-P7-P8-20261126, P6-BRAIN/B10/CLI-BUNDLES); its Grok row has its
own controls in test_build_pinned_cli_bundle_grok.py. The rows and tests marked "ported" come
from the retired duplicate producer build_codex_copilot_bundle.py and its test: each had no
equivalent here when that producer was removed. The agy row replaced the retired agy builder
build_cli_bundle.py and its qualifier scripts/qualify_agy_artifact.py: the generic single-member
controls below cover it, and its own pins and binding have the controls marked "agy".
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
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from types import MappingProxyType, ModuleType
from typing import Final, Literal

import pytest
from scripts.deploy import build_pinned_cli_bundle as builder

import trader_safebox
from trader_domain import brain_specs
from trader_domain.brain_catalog import ProviderId
from trader_safebox.attestd import spawn_profile

ELF_SIZE = 128
BLOCK = 512
# The gzip header MTIME field (RFC 1952: bytes 4 to 8 of the member).
GZIP_MTIME = slice(4, 8)
# GNU tar fills its 10240-byte record with zero blocks; the overhead must admit a full record.
TAR_RECORD_BLOCKS = 20
MEMBERS = {
    "kimi_cli": "kimi",
    "codex_cli": "codex-aarch64-unknown-linux-musl",
    "copilot_cli": "copilot",
    "agy_cli": "antigravity",
}
BINARIES = {"kimi_cli": "kimi", "codex_cli": "codex", "copilot_cli": "copilot", "agy_cli": "agy"}
ARTIFACT_PATHS = {
    "kimi_cli": "artifact/kimi-code-linux-arm64.tar.gz",
    "codex_cli": "artifact/codex-aarch64-unknown-linux-musl.tar.gz",
    "copilot_cli": "artifact/copilot-linux-arm64.tar.gz",
    "agy_cli": "artifact/cli_linux_arm64.tar.gz",
}
VERSIONS = {
    "kimi_cli": "2.1.1",
    "codex_cli": "0.162.1",
    "copilot_cli": "1.0.95",
    "agy_cli": "1.4.10",
}
SOURCE_URLS = {
    "kimi_cli": "https://code.kimi.ai/kimi-code/binaries/2.1.1/kimi-code-linux-arm64.tar.gz",
    "codex_cli": (
        "https://github.com/openai/codex/releases/download/rust-v0.162.1/"
        "codex-aarch64-unknown-linux-musl.tar.gz"
    ),
    "copilot_cli": (
        "https://github.com/github/copilot-cli/releases/download/v1.0.95/copilot-linux-arm64.tar.gz"
    ),
    "agy_cli": (
        "https://storage.googleapis.com/antigravity-public/antigravity-cli/"
        "1.4.10-5501573669978112/linux-arm/cli_linux_arm64.tar.gz"
    ),
}
# A gzip member header with no file name (FLG 0), MTIME 0, level 9 (XFL 2) and OS 255.
GZIP_HEADER = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
POSIX_TAR_MAGIC = b"ustar\x0000"
GNU_TAR_MAGIC = b"ustar  \x00"
# The tar header field that holds the magic.
TAR_MAGIC = slice(257, 265)
# The tar header typeflag byte (POSIX ustar: after name, mode, uid, gid, size, mtime, chksum).
TAR_TYPEFLAG = slice(156, 157)
ENVELOPE_KEYS = {
    "format",
    "provider",
    "version",
    "platform",
    "source_url",
    "artifact_path",
    "artifact_format",
    "artifact_bytes",
    "artifact_sha256",
    "member_name",
    "binary_bytes",
    "binary_sha256",
    "tree_format",
    "tree_inventory",
    "tree_sha256",
    "installed_tree_format",
    "candidate_installed_tree_inventory",
    "candidate_installed_tree_sha256",
    "installed_tree_measured",
    "qualification",
    "signature_verified",
    "executed",
    "installed",
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _elf() -> bytes:
    """A synthetic ELF64 LE AArch64 ET_EXEC header followed by a nonzero body."""
    content = bytearray(ELF_SIZE)
    content[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", content, 16, 2, 183, 1)
    struct.pack_into("<H", content, 52, 64)
    content[64:] = bytes(range(1, ELF_SIZE - 63))
    return bytes(content)


ELF = _elf()


def _header(
    name: str,
    *,
    size: int = ELF_SIZE,
    mode: int = 0o755,
    kind: bytes = tarfile.REGTYPE,
    linkname: str = "",
    tar_format: Literal[0, 1] = tarfile.USTAR_FORMAT,
) -> bytes:
    """One USTAR header block shaped like the vendor members (uid/gid 1001, mtime 0); GNU format
    gives the GNU magic, and a name above 100 bytes a preceding long-name header."""
    info = tarfile.TarInfo(name)
    info.size = size
    info.mode = mode
    info.type = kind
    info.linkname = linkname
    info.uid = info.gid = 1001
    info.mtime = 0
    return info.tobuf(tar_format, "utf-8", "strict")


def _tar(
    header: bytes,
    *,
    body: bytes = ELF,
    padding: bytes | None = None,
    end_blocks: int = 2,
    after: bytes = b"",
) -> bytes:
    """Raw tar bytes: header, body, padding, zero end blocks and anything appended."""
    pad = bytes(-len(body) % BLOCK) if padding is None else padding
    return header + body + pad + bytes(BLOCK * end_blocks) + after


def _gz(data: bytes) -> bytes:
    return gzip.compress(data, mtime=0)


def _pax_tar(name: str) -> bytes:
    """A PAX archive: an extended 'x' header precedes the member header."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as archive:
        info = tarfile.TarInfo(name)
        info.size = ELF_SIZE
        info.mode = 0o755
        info.pax_headers = {"comment": "pax"}
        archive.addfile(info, io.BytesIO(ELF))
    return buffer.getvalue()


def _flip(data: bytes, index: int) -> bytes:
    changed = bytearray(data)
    changed[index] ^= 1
    return bytes(changed)


def _with_checksum(header: bytes) -> bytes:
    """Recompute a changed header block's checksum the way tarfile writes it."""
    changed = bytearray(header)
    changed[148:156] = b" " * 8
    changed[148:155] = b"%06o\x00" % sum(changed)
    return bytes(changed)


KIMI = _header("kimi")
KIMI_ARCHIVE = _gz(_tar(KIMI))
# The archive rows whose named mutants test_named_mutant_measurement executes, as
# (uncompressed tar bytes, refusal); the refusal tests below use the same entries.
MEASURED_TARS: Final[Mapping[str, tuple[bytes, str]]] = MappingProxyType(
    {
        "member-symlink": (_tar(_header("kimi", kind=tarfile.SYMTYPE)), "TAR_MEMBER_TYPE"),
        "member-hardlink": (_tar(_header("kimi", kind=tarfile.LNKTYPE)), "TAR_MEMBER_TYPE"),
        "member-directory": (_tar(_header("kimi", kind=tarfile.DIRTYPE)), "TAR_MEMBER_TYPE"),
        "member-fifo": (_tar(_header("kimi", kind=tarfile.FIFOTYPE)), "TAR_MEMBER_TYPE"),
        "member-pax-header": (_pax_tar("kimi"), "TAR_MEMBER_TYPE"),
        "member-old-regular": (_tar(_header("kimi", kind=tarfile.AREGTYPE)), "TAR_MEMBER_TYPE"),
        "member-regular-with-link": (_tar(_header("kimi", linkname="target")), "TAR_MEMBER_TYPE"),
        "member-symlink-with-link": (
            _tar(_header("kimi", kind=tarfile.SYMTYPE, linkname="target")),
            "TAR_MEMBER_TYPE",
        ),
        "member-hardlink-with-link": (
            _tar(_header("kimi", kind=tarfile.LNKTYPE, linkname="target")),
            "TAR_MEMBER_TYPE",
        ),
        "first-block-empty": (b"", "TAR_FORMAT"),
        "first-block-short-zeros": (bytes(100), "TAR_FORMAT"),
        "first-block-short-header": (KIMI[:100], "TAR_FORMAT"),
    }
)


def _install(
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    archive: bytes,
    binary: bytes,
    module: ModuleType = builder,
) -> None:
    """Pin one row of ``module`` (the builder or an in-memory mutant of it) to synthetic bytes;
    its names and version stay the approved ones."""
    approved = module.PINS[provider]
    pinned = approved.binary_bytes is not None
    row = dataclasses.replace(
        approved,
        archive_bytes=len(archive),
        archive_sha256=_sha(archive),
        binary_bytes=len(binary) if pinned else None,
        binary_sha256=_sha(binary) if pinned else None,
    )
    monkeypatch.setattr(module, "PINS", MappingProxyType({**module.PINS, provider: row}))


def _prepare(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider: str = "kimi_cli",
    *,
    archive: bytes | None = None,
    binary: bytes = ELF,
    module: ModuleType = builder,
) -> Path:
    data = _gz(_tar(_header(MEMBERS[provider]))) if archive is None else archive
    _install(monkeypatch, provider, data, binary, module)
    path = tmp_path / "vendor.tar.gz"
    path.write_bytes(data)
    return path


def _read_bundle(path: Path, artifact_path: str) -> tuple[dict[str, object], bytes]:
    with tarfile.open(path, mode="r:gz") as archive:
        members = archive.getmembers()
        assert [member.name for member in members] == [artifact_path, "manifest.json"]
        for member in members:
            # Ported (the retired reader's exact type check). RED if _tar_bytes writes another
            # regular-file typeflag (`entry.type = tarfile.AREGTYPE`, bundle-old-regular, measured
            # below; or CONTTYPE): isreg() admits AREGTYPE, CONTTYPE and GNUTYPE_SPARSE, and
            # names, owners, times, modes, magic and payloads stay equal.
            assert member.type == tarfile.REGTYPE
            assert (member.uid, member.gid, member.mtime, member.mode) == (0, 0, 0, 0o644)
            assert member.uname == member.gname == ""
        manifest = archive.extractfile("manifest.json")
        assert manifest is not None
        data = json.loads(manifest.read())
        bundled = archive.extractfile(artifact_path)
        assert bundled is not None
        content = bundled.read()
    assert type(data) is dict
    return data, content


def _build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> tuple[dict[str, object], dict[str, object], bytes, Path]:
    artifact = _prepare(tmp_path, monkeypatch, provider)
    output = tmp_path / f"{provider}.tar.gz"
    report = builder.build_bundle(provider, artifact, output)
    data, bundled = _read_bundle(output, ARTIFACT_PATHS[provider])
    return report, data, bundled, artifact


def _reason(provider: str, artifact: Path, output: Path) -> str:
    with pytest.raises(builder.QualificationError) as caught:
        builder.build_bundle(provider, artifact, output)
    return str(caught.value)


def _outcome(module: ModuleType, provider: str, artifact: Path, output: Path) -> str:
    """The closed refusal code, the class of an escaped error, or BUILT: what a control compares
    when it runs on the builder or on an in-memory mutant of it."""
    try:
        module.build_bundle(provider, artifact, output)
    except module.QualificationError as exc:
        return str(exc)
    except (OSError, tarfile.TarError) as exc:
        return type(exc).__name__
    return "BUILT"


def _stable(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns)


def test_approved_pins_are_fixed_literals() -> None:
    # RED if any approved pin, member or binary name moves, or Codex/Copilot gain a binary pin.
    # agy: the official 1.4.10 archive and binary of docs/evidence/phase-8/report.md ("Official
    # Linux-arm64 artifact prerequisite"); RED if the agy row drifts from those measured values.
    assert builder.PINS["kimi_cli"] == builder.PinRow(
        provider="kimi_cli",
        version="2.1.1",
        source_url="https://code.kimi.ai/kimi-code/binaries/2.1.1/kimi-code-linux-arm64.tar.gz",
        archive_bytes=65_342_666,
        archive_sha256="5c68d74b139b47fb3457f3805a159cdfa942a6a98a159ab158a1baf93b024bbd",
        member_name="kimi",
        binary_name="kimi",
        binary_bytes=188_484_736,
        binary_sha256="8bcc0a2267a0ecb1ff48cad284f7e364528a01598f38d696ec1baa6b069a88c8",
    )
    assert builder.PINS["codex_cli"] == builder.PinRow(
        provider="codex_cli",
        version="0.162.1",
        source_url=(
            "https://github.com/openai/codex/releases/download/rust-v0.162.1/"
            "codex-aarch64-unknown-linux-musl.tar.gz"
        ),
        archive_bytes=103_595_962,
        archive_sha256="bf3ca2719f1143b1440fbd85c149379e696c782c50ad7991f8bfcec60b2600c1",
        member_name="codex-aarch64-unknown-linux-musl",
        binary_name="codex",
        binary_bytes=None,
        binary_sha256=None,
    )
    assert builder.PINS["copilot_cli"] == builder.PinRow(
        provider="copilot_cli",
        version="1.0.95",
        source_url=(
            "https://github.com/github/copilot-cli/releases/download/v1.0.95/"
            "copilot-linux-arm64.tar.gz"
        ),
        archive_bytes=115_973_697,
        archive_sha256="4cae94d3abd15699d6a479103a9a39fb3c1dcd85a6ce191882f1902340f10f44",
        member_name="copilot",
        binary_name="copilot",
        binary_bytes=None,
        binary_sha256=None,
    )
    assert builder.PINS["agy_cli"] == builder.PinRow(
        provider="agy_cli",
        version="1.4.10",
        source_url=(
            "https://storage.googleapis.com/antigravity-public/antigravity-cli/"
            "1.4.10-5501573669978112/linux-arm/cli_linux_arm64.tar.gz"
        ),
        archive_bytes=63_116_831,
        archive_sha256="107b7499ca90018ab2b6c1b636cdec4251dfd836656526845e354be1bfe05eba",
        member_name="antigravity",
        binary_name="agy",
        binary_bytes=221_204_856,
        binary_sha256="e0d816ae609bc24ee0f24e3753bb0c869d1e380333e21ed719d3477fed002dbc",
    )
    assert builder.MAX_BINARY_BYTES == 256 * 1024 * 1024
    assert builder.TAR_OVERHEAD_BYTES == 24 * BLOCK
    for provider in builder.PROVIDERS:
        assert builder._artifact_path(builder.PINS[provider]) == ARTIFACT_PATHS[provider]


def test_providers_are_the_catalog_provider_ids() -> None:
    # RED if a provider key leaves the closed ProviderId catalogue (e.g. "kimi" for "kimi_cli"),
    # or if a provider row is added or dropped without its controls.
    assert builder.PROVIDERS == ("kimi_cli", "codex_cli", "copilot_cli", "agy_cli")
    assert tuple(builder.PINS) == builder.PROVIDERS
    assert builder.ALL_PROVIDERS == (
        "kimi_cli",
        "codex_cli",
        "copilot_cli",
        "agy_cli",
        "grok_cli",
        "ollama",
        "claude_cli",
    )
    assert [ProviderId(provider) for provider in builder.ALL_PROVIDERS] == [
        ProviderId.KIMI_CLI,
        ProviderId.CODEX_CLI,
        ProviderId.COPILOT_CLI,
        ProviderId.AGY_CLI,
        ProviderId.GROK_CLI,
        ProviderId.OLLAMA,
        ProviderId.CLAUDE_CLI,
    ]


@pytest.mark.parametrize("provider", builder.PROVIDERS)
def test_bundle_envelope_carries_the_vendor_archive_verbatim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # RED if a key is added or lost, the archive is re-encoded, or a no-claim flag turns true.
    report, data, bundled, artifact = _build(tmp_path, monkeypatch, provider)
    row = builder.PINS[provider]
    path = "bin/" + BINARIES[provider]
    inventory = [{"path": path, "bytes": ELF_SIZE, "mode": "0555", "sha256": _sha(ELF)}]
    tree = (
        json.dumps(
            {"format": "trader.cli-tree.v1", "files": inventory},
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("ascii")
    assert set(data) == ENVELOPE_KEYS
    assert bundled == artifact.read_bytes()
    assert data["format"] == "trader.cli-bundle.v1"
    assert data["provider"] == report["provider"] == provider
    assert data["version"] == report["version"] == row.version
    assert data["platform"] == "linux-arm64"
    assert data["source_url"] == row.source_url
    assert data["artifact_path"] == ARTIFACT_PATHS[provider]
    assert data["artifact_format"] == "tar.gz-single-member"
    assert data["artifact_bytes"] == len(bundled) == row.archive_bytes
    assert data["artifact_sha256"] == report["artifact_sha256"] == _sha(bundled)
    assert data["member_name"] == MEMBERS[provider]
    assert data["binary_bytes"] == ELF_SIZE
    assert data["binary_sha256"] == report["binary_sha256"] == _sha(ELF)
    assert data["tree_format"] == "trader.cli-tree.v1"
    assert data["tree_inventory"] == inventory
    assert data["tree_sha256"] == report["tree_sha256"] == _sha(tree)
    assert data["qualification"] == "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
    assert data["installed_tree_measured"] is data["signature_verified"] is False
    assert data["executed"] is data["installed"] is False
    assert report["status"] == "BUNDLE_BUILT_RUNTIME_OPEN"
    assert report["executed"] is report["installed"] is report["signature_verified"] is False


@pytest.mark.parametrize("provider", builder.PROVIDERS)
def test_candidate_installed_tree_matches_image_algorithm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # RED if the candidate rows or digest leave the IMAGE shape (e.g. a trailing LF or 0755 file).
    report, data, _, _ = _build(tmp_path, monkeypatch, provider)
    rows = [
        ["bin", "dir", 493, 0, None],
        ["bin/" + BINARIES[provider], "file", 365, ELF_SIZE, _sha(ELF)],
    ]
    # Exact IMAGE brain_root_policy.tree_sha256 shape: no trailing LF, integer modes,
    # directory row included, root omitted. This is candidate DATA, never Root custody.
    canonical = json.dumps(
        ["brain.cli.tree.v1", rows], ensure_ascii=True, separators=(",", ":")
    ).encode("ascii")
    assert data["installed_tree_format"] == report["installed_tree_format"] == "brain.cli.tree.v1"
    assert data["candidate_installed_tree_inventory"] == rows
    assert (
        data["candidate_installed_tree_sha256"]
        == report["candidate_installed_tree_sha256"]
        == _sha(canonical)
    )
    assert data["installed_tree_measured"] is report["installed_tree_measured"] is False
    assert data["tree_sha256"] != _sha(canonical)


@pytest.mark.parametrize("provider", builder.PROVIDERS)
def test_two_builds_are_byte_identical(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # RED if the gzip header MTIME follows the build clock (gzip-mtime-clock, measured below):
    # bytes 4:8 turn nonzero. This comparison names no tar member time, owner or order mutant:
    # two builds in one process, on one host and in one second would agree on those;
    # _read_bundle compares them with fixed values in the envelope test instead.
    artifact = _prepare(tmp_path, monkeypatch, provider)
    first, second = tmp_path / "first.tar.gz", tmp_path / "second.tar.gz"
    one = builder.build_bundle(provider, artifact, first)
    two = builder.build_bundle(provider, artifact, second)
    assert one == two
    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes()[GZIP_MTIME] == bytes(4)
    serialised = gzip.decompress(first.read_bytes())
    assert one["tar_bytes"] == len(serialised)
    assert one["tar_sha256"] == two["tar_sha256"] == _sha(serialised) != one["bundle_sha256"]
    assert one["bundle_bytes"] == len(first.read_bytes())
    assert one["bundle_sha256"] == _sha(first.read_bytes())


def _canonical_json(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _bundle_tar(output: Path) -> tuple[bytes, dict[str, bytes], list[int]]:
    """The uncompressed bundle, its member payloads by name and its header offsets."""
    serialised = gzip.decompress(output.read_bytes())
    payloads: dict[str, bytes] = {}
    offsets: list[int] = []
    with tarfile.open(fileobj=io.BytesIO(serialised), mode="r:") as archive:
        for member in archive.getmembers():
            stream = archive.extractfile(member)
            assert stream is not None
            payloads[member.name] = stream.read()
            offsets.append(member.offset)
    return serialised, payloads, offsets


@pytest.mark.parametrize("provider", builder.PROVIDERS)
def test_bundle_gzip_header_is_fixed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # Ported. RED if the gzip member names a file (FLG 8, e.g. `filename="manifest"` in _gzip)
    # or leaves level 9 (XFL 0, e.g. `compresslevel=6` in _gzip). Two builds would still agree
    # and the MTIME stays 0, so the two-builds control above cannot see either.
    artifact = _prepare(tmp_path, monkeypatch, provider)
    output = tmp_path / "bundle.tar.gz"
    builder.build_bundle(provider, artifact, output)
    assert output.read_bytes()[: len(GZIP_HEADER)] == GZIP_HEADER


@pytest.mark.parametrize("provider", builder.PROVIDERS)
def test_bundle_members_are_posix_ustar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # Ported. RED if the bundle is serialised in another tar format (`format=tarfile.GNU_FORMAT`
    # in _tar_bytes writes the GNU magic): names, owners, times and modes stay equal, so only
    # the header magic of each member shows it. Ported too: RED if a member header carries
    # another typeflag than "0" (`entry.type = tarfile.AREGTYPE` in _tar_bytes writes NUL,
    # bundle-old-regular, measured below; CONTTYPE writes "7", bundle-contiguous): the magic
    # stays ustar and tarfile's isreg() still admits the member.
    artifact = _prepare(tmp_path, monkeypatch, provider)
    output = tmp_path / "bundle.tar.gz"
    builder.build_bundle(provider, artifact, output)
    serialised, payloads, offsets = _bundle_tar(output)
    assert sorted(payloads) == [ARTIFACT_PATHS[provider], "manifest.json"]
    assert len(offsets) == 2
    for offset in offsets:
        assert serialised[offset + TAR_MAGIC.start : offset + TAR_MAGIC.stop] == POSIX_TAR_MAGIC
        assert serialised[offset + TAR_TYPEFLAG.start : offset + TAR_TYPEFLAG.stop] == b"0"


@pytest.mark.parametrize("provider", builder.PROVIDERS)
def test_bundle_manifest_bytes_and_report_are_exact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # Ported. RED if the manifest member is serialised other than as canonical JSON (e.g.
    # `json.dumps(qualified).encode()` for `_canonical(qualified)` in build_bundle: the same
    # content in other bytes, so another tar_sha256), or if the report gains, loses or renames a
    # field (e.g. an added `"artifact": str(artifact)` row). The envelope control above compares
    # parsed values only.
    artifact = _prepare(tmp_path, monkeypatch, provider)
    archive = artifact.read_bytes()
    output = tmp_path / "bundle.tar.gz"
    report = builder.build_bundle(provider, artifact, output)
    serialised, payloads, _ = _bundle_tar(output)
    path = "bin/" + BINARIES[provider]
    inventory = [{"path": path, "bytes": ELF_SIZE, "mode": "0555", "sha256": _sha(ELF)}]
    tree = _sha(_canonical_json({"format": "trader.cli-tree.v1", "files": inventory}))
    rows: list[list[object]] = [
        ["bin", "dir", 493, 0, None],
        [path, "file", 365, ELF_SIZE, _sha(ELF)],
    ]
    # Exact IMAGE brain_root_policy.tree_sha256 shape: no trailing LF, integer modes.
    image_rows = json.dumps(
        ["brain.cli.tree.v1", rows], ensure_ascii=True, separators=(",", ":")
    ).encode("ascii")
    candidate = _sha(image_rows)
    expected: dict[str, object] = {
        "format": "trader.cli-bundle.v1",
        "provider": provider,
        "version": VERSIONS[provider],
        "platform": "linux-arm64",
        "source_url": SOURCE_URLS[provider],
        "artifact_path": ARTIFACT_PATHS[provider],
        "artifact_format": "tar.gz-single-member",
        "artifact_bytes": len(archive),
        "artifact_sha256": _sha(archive),
        "member_name": MEMBERS[provider],
        "binary_bytes": ELF_SIZE,
        "binary_sha256": _sha(ELF),
        "tree_format": "trader.cli-tree.v1",
        "tree_inventory": inventory,
        "tree_sha256": tree,
        "installed_tree_format": "brain.cli.tree.v1",
        "candidate_installed_tree_inventory": rows,
        "candidate_installed_tree_sha256": candidate,
        "installed_tree_measured": False,
        "qualification": "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN",
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }
    assert payloads == {
        ARTIFACT_PATHS[provider]: archive,
        "manifest.json": _canonical_json(expected),
    }
    raw = output.read_bytes()
    assert report == {
        "status": "BUNDLE_BUILT_RUNTIME_OPEN",
        "format": "trader.cli-bundle.v1",
        "provider": provider,
        "version": VERSIONS[provider],
        "bundle_bytes": len(raw),
        "bundle_sha256": _sha(raw),
        "tar_bytes": len(serialised),
        "tar_sha256": _sha(serialised),
        "artifact_sha256": _sha(archive),
        "binary_sha256": _sha(ELF),
        "tree_sha256": tree,
        "installed_tree_format": "brain.cli.tree.v1",
        "candidate_installed_tree_sha256": candidate,
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }
    # Dictionary equality takes 0 for False; the flags must be the booleans.
    for flag in ("installed_tree_measured", "signature_verified", "executed", "installed"):
        assert report[flag] is False


def _admitted_tree_file_modes() -> frozenset[int]:
    """File modes IMAGE brain_root_policy.tree_sha256 admits, read from its source (no import:
    the module needs fcntl). The one ``mode in {...}`` set literal of that function."""
    source = Path(__file__).resolve().parents[3] / "deploy/router/brain_root_policy.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    functions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "tree_sha256"
    ]
    assert len(functions) == 1
    sets = [
        node.comparators[0]
        for node in ast.walk(functions[0])
        if isinstance(node, ast.Compare)
        and isinstance(node.left, ast.Name)
        and node.left.id == "mode"
        and isinstance(node.ops[0], ast.In)
        and isinstance(node.comparators[0], ast.Set)
    ]
    assert len(sets) == 1
    modes = frozenset(ast.literal_eval(sets[0]))
    assert all(type(mode) is int for mode in modes)
    return modes


@pytest.mark.parametrize("provider", builder.PROVIDERS)
def test_logical_inventory_mode_is_the_installed_admitted_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # RED if the logical inventory records the archive mode 0755, which IMAGE refuses.
    admitted = _admitted_tree_file_modes()
    assert admitted == {0o444, 0o555}
    _, data, _, _ = _build(tmp_path, monkeypatch, provider)
    inventory = data["tree_inventory"]
    candidate = data["candidate_installed_tree_inventory"]
    assert type(inventory) is list
    assert type(candidate) is list
    files = [row for row in candidate if type(row) is list and row[1] == "file"]
    paths = [row["path"] for row in inventory if type(row) is dict]
    assert paths == [row[0] for row in files] == ["bin/" + BINARIES[provider]]
    modes = [int(row["mode"], 8) for row in inventory if type(row) is dict]
    assert modes == [row[2] for row in files] == [builder.INSTALLED_FILE_MODE] == [0o555]
    assert set(modes) <= admitted


def _candidate_files(data: dict[str, object]) -> list[list[object]]:
    rows = data["candidate_installed_tree_inventory"]
    assert type(rows) is list
    files = [row for row in rows if type(row) is list and row[1] == "file"]
    assert len(files) == 1
    return files


def test_codex_row_matches_the_b5_codex_spec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # B5 consumer: the L0 provider spec that renders the started path. RED if the codex pin
    # moves on one side only: the bundle would hold a binary the brain never starts.
    spec = brain_specs.CODEX_SPEC
    row = builder.PINS["codex_cli"]
    assert row.version == brain_specs.CODEX_VERSION_PIN == spec.version_pin == "0.162.1"
    assert row.provider == spec.provider.value == ProviderId.CODEX_CLI.value
    assert row.binary_name == spec.binary_name == "codex"
    assert (
        brain_specs.bin_dir(spec)
        == f"/data/bin/{row.provider}/{row.version}/bin"
        == "/data/bin/codex_cli/0.162.1/bin"
    )
    _, data, _, _ = _build(tmp_path, monkeypatch, "codex_cli")
    assert data["provider"] == spec.provider.value
    files = _candidate_files(data)
    assert [file[0] for file in files] == ["bin/" + spec.binary_name]
    install_root = PurePosixPath(brain_specs.bin_dir(spec)).parent
    assert brain_specs.binary_path(spec) == str(install_root / str(files[0][0]))


def test_codex_candidate_matches_the_packaged_decider_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # SAFE_BOX consumer (brain AMENDMENT 6): the packaged table attestd/runtime.py reads as
    # <package>/attestd/data/deciders.toml through load_profiles. The unpublished tree pin is
    # deliberately not asserted. RED if the profile binary or version leaves the codex row.
    packaged = Path(trader_safebox.__file__).parent / "attestd/data/deciders.toml"
    table = spawn_profile.load_profiles(packaged.read_bytes())
    profiles = [profile for profile in table.profiles if profile.provider == "codex_cli"]
    assert len(profiles) == 1
    profile = profiles[0]
    # Compared before the build: a moved pin must fail here, not as a builder refusal.
    assert profile.version == builder.PINS["codex_cli"].version
    _, data, _, _ = _build(tmp_path, monkeypatch, "codex_cli")
    assert data["provider"] == profile.provider
    install_root = PurePosixPath("/data/bin") / profile.provider / profile.version
    member = PurePosixPath(profile.binary).relative_to(install_root).as_posix()
    assert data["candidate_installed_tree_inventory"] == [
        ["bin", "dir", 0o755, 0, None],
        [member, "file", 0o555, ELF_SIZE, _sha(ELF)],
    ]


def test_copilot_binding_stays_open_until_reviewed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The archive row is available for offline builds. Execution still requires an admitted
    # spec, a reviewed decider profile and a measured installed tree.
    assert ProviderId.COPILOT_CLI.value == "copilot_cli"
    assert ProviderId.COPILOT_CLI not in brain_specs.SPECS
    with pytest.raises(ValueError, match="no provider spec for copilot_cli"):
        brain_specs.spec_of(ProviderId.COPILOT_CLI)
    row = builder.PINS["copilot_cli"]
    assert row.provider == "copilot_cli"
    assert row.version == "1.0.95"
    assert row.binary_name == "copilot"
    report, data, _, _ = _build(tmp_path, monkeypatch, "copilot_cli")
    assert data["provider"] == row.provider
    assert data["version"] == row.version
    assert data["artifact_path"] == "artifact/copilot-linux-arm64.tar.gz"
    assert data["candidate_installed_tree_inventory"] == [
        ["bin", "dir", 0o755, 0, None],
        ["bin/copilot", "file", 0o555, ELF_SIZE, _sha(ELF)],
    ]
    assert report["status"] == "BUNDLE_BUILT_RUNTIME_OPEN"
    assert report["installed_tree_measured"] is data["installed_tree_measured"] is False
    assert report["installed"] is data["installed"] is False
    assert report["executed"] is data["executed"] is False
    packaged = Path(trader_safebox.__file__).parent / "attestd/data/deciders.toml"
    table = spawn_profile.load_profiles(packaged.read_bytes())
    assert "copilot_cli" not in [profile.provider for profile in table.profiles]


def test_agy_binding_stays_open_until_reviewed() -> None:
    # agy. The approved archive is 1.4.10 (the 2026-10-29 approval permits the replacement for
    # the unavailable 1.3.5), while the B5 spec and the packaged decider profile still pin
    # 1.3.5 (docs/evidence/phase-8/report.md: the pin change is coupled to the B10 image and
    # release integration). RED on purpose when either side moves: a review must then bind the
    # spec version, binary name and install path to PINS["agy_cli"], as the Codex controls do.
    spec = brain_specs.AGY_SPEC
    row = builder.PINS["agy_cli"]
    assert row.provider == spec.provider.value == ProviderId.AGY_CLI.value
    assert row.binary_name == spec.binary_name == "agy"
    assert spec.version_pin == brain_specs.AGY_VERSION_PIN == "1.3.5"
    assert row.version == "1.4.10"
    packaged = Path(trader_safebox.__file__).parent / "attestd/data/deciders.toml"
    table = spawn_profile.load_profiles(packaged.read_bytes())
    profiles = [profile for profile in table.profiles if profile.provider == row.provider]
    assert len(profiles) == 1
    assert profiles[0].version == "1.3.5"
    assert profiles[0].binary == "/data/bin/agy_cli/1.3.5/bin/agy"


@pytest.mark.parametrize(
    ("provider", "change", "reason"),
    [
        # RED if the archive length is not compared (the SHA256 still matches).
        pytest.param(
            "kimi_cli",
            lambda row: dataclasses.replace(row, archive_bytes=row.archive_bytes + 1),
            "ARTIFACT_PIN",
            id="archive-shorter-than-pin",
        ),
        # RED if the archive SHA256 is not compared.
        pytest.param(
            "kimi_cli",
            lambda row: dataclasses.replace(row, archive_sha256="0" * 64),
            "ARTIFACT_PIN",
            id="kimi-archive-sha256",
        ),
        pytest.param(
            "codex_cli",
            lambda row: dataclasses.replace(row, archive_sha256="0" * 64),
            "ARTIFACT_PIN",
            id="codex-archive-sha256",
        ),
        pytest.param(
            "copilot_cli",
            lambda row: dataclasses.replace(row, archive_sha256="0" * 64),
            "ARTIFACT_PIN",
            id="copilot-archive-sha256",
        ),
        pytest.param(
            "agy_cli",
            lambda row: dataclasses.replace(row, archive_sha256="0" * 64),
            "ARTIFACT_PIN",
            id="agy-archive-sha256",
        ),
        # RED if the snapshot reads past the pinned archive size.
        pytest.param(
            "kimi_cli",
            lambda row: dataclasses.replace(row, archive_bytes=row.archive_bytes - 1),
            "INPUT_SIZE",
            id="archive-longer-than-pin",
        ),
        # RED if the member size is not compared with the Kimi binary pin.
        pytest.param(
            "kimi_cli",
            lambda row: dataclasses.replace(row, binary_bytes=ELF_SIZE + 1),
            "BINARY_PIN",
            id="kimi-binary-bytes",
        ),
        # RED if the member SHA256 is not compared with the Kimi binary pin.
        pytest.param(
            "kimi_cli",
            lambda row: dataclasses.replace(row, binary_sha256="0" * 64),
            "BINARY_PIN",
            id="kimi-binary-sha256",
        ),
        # agy: the same binary pin comparisons bind the agy member.
        pytest.param(
            "agy_cli",
            lambda row: dataclasses.replace(row, binary_bytes=ELF_SIZE + 1),
            "BINARY_PIN",
            id="agy-binary-bytes",
        ),
        pytest.param(
            "agy_cli",
            lambda row: dataclasses.replace(row, binary_sha256="0" * 64),
            "BINARY_PIN",
            id="agy-binary-sha256",
        ),
    ],
)
def test_pin_mismatch_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    change: Callable[[builder.PinRow], builder.PinRow],
    reason: str,
) -> None:
    artifact = _prepare(tmp_path, monkeypatch, provider)
    changed = change(builder.PINS[provider])
    monkeypatch.setattr(builder, "PINS", MappingProxyType({**builder.PINS, provider: changed}))
    output = tmp_path / "out.tar.gz"
    assert _reason(provider, artifact, output) == reason
    assert not output.exists()


def _counting_parser_calls(
    module: ModuleType, monkeypatch: pytest.MonkeyPatch, artifact: Path, output: Path
) -> str:
    """The Kimi build outcome on ``module`` and how often its archive parser _inspect ran."""
    parse: Callable[[bytes, builder.PinRow], tuple[int, str]] = module._inspect
    calls: list[int] = []

    def counted(content: bytes, row: builder.PinRow) -> tuple[int, str]:
        calls.append(len(content))
        return parse(content, row)

    with monkeypatch.context() as patch:
        patch.setattr(module, "_inspect", counted)
        outcome = _outcome(module, "kimi_cli", artifact, output)
    return f"{outcome} parser_calls={len(calls)}"


def _archive_pin_before_parse(
    root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType
) -> str:
    """Replace the pinned archive by zero bytes of its pinned size, then build: the zeros fail
    the archive pin and, once parsed, the gzip format, so the outcome shows which ran first."""
    artifact = _prepare(root, monkeypatch, module=module)
    artifact.write_bytes(bytes(len(artifact.read_bytes())))
    return _counting_parser_calls(module, monkeypatch, artifact, root / "out.tar.gz")


def test_archive_pin_is_checked_before_any_parsing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Ported (from 4ef7220b3). RED if the archive is parsed before its pin is compared
    # (parse-before-archive-pin, measured below): the zeros then reach the parser and fail as
    # GZIP_FORMAT. The pin rows above refuse a valid archive in either order, so they cannot
    # see the order.
    output = tmp_path / "out.tar.gz"
    assert _archive_pin_before_parse(tmp_path, monkeypatch, builder) == (
        "ARTIFACT_PIN parser_calls=0"
    )
    assert not output.exists()
    # The same zeros with the pin moved onto them do reach the counted parser once, and it
    # refuses them with the reordered build's reason: they fail the structure as well as the pin.
    artifact = tmp_path / "vendor.tar.gz"
    zeros = artifact.read_bytes()
    assert zeros == bytes(len(zeros))
    _install(monkeypatch, "kimi_cli", zeros, ELF)
    assert _counting_parser_calls(builder, monkeypatch, artifact, output) == (
        "GZIP_FORMAT parser_calls=1"
    )
    assert not output.exists()


@pytest.mark.parametrize(
    ("tar", "reason"),
    [
        # RED if the member name is not compared.
        pytest.param(_tar(_header("kimi-code")), "TAR_MEMBER_NAME", id="other-name"),
        # RED if the name is normalised before the comparison.
        pytest.param(_tar(_header("./kimi")), "TAR_MEMBER_NAME", id="dot-prefixed-name"),
        # RED if only the base name is compared.
        pytest.param(_tar(_header("bin/kimi")), "TAR_MEMBER_NAME", id="nested-name"),
        # RED if the member type is not checked (drop-member-type): the link, directory or FIFO
        # header would be hashed as a file. Their link names are empty, so the link-name check
        # cannot refuse them in its place.
        pytest.param(*MEASURED_TARS["member-symlink"], id="symlink"),
        pytest.param(*MEASURED_TARS["member-hardlink"], id="hardlink"),
        pytest.param(*MEASURED_TARS["member-directory"], id="directory"),
        pytest.param(*MEASURED_TARS["member-fifo"], id="fifo"),
        # Combined case: a link naming its target is refused by the type check and by the
        # link-name check alike, so only dropping both (drop-member-type-and-link) builds it;
        # drop-member-type or drop-member-link alone leaves these rows GREEN (measured below).
        pytest.param(*MEASURED_TARS["member-symlink-with-link"], id="symlink-with-link"),
        pytest.param(*MEASURED_TARS["member-hardlink-with-link"], id="hardlink-with-link"),
        # RED if the old-style regular type is admitted beside the measured REGTYPE
        # (admit-old-regular).
        pytest.param(*MEASURED_TARS["member-old-regular"], id="old-regular"),
        # RED if a regular member may carry a link name (drop-member-link).
        pytest.param(*MEASURED_TARS["member-regular-with-link"], id="regular-with-link"),
        # RED if the type check is dropped (drop-member-type): the pax header would then fail
        # on its name.
        pytest.param(*MEASURED_TARS["member-pax-header"], id="pax-header"),
        # Ported. RED if the type check becomes a denylist of the link, directory and FIFO
        # types (`if member.type in {SYMTYPE, LNKTYPE, DIRTYPE, FIFOTYPE} or member.linkname:`):
        # a device member would then be hashed as the file.
        pytest.param(
            _tar(_header("kimi", kind=tarfile.CHRTYPE)), "TAR_MEMBER_TYPE", id="char-device"
        ),
        pytest.param(
            _tar(_header("kimi", kind=tarfile.BLKTYPE)), "TAR_MEMBER_TYPE", id="block-device"
        ),
        # Ported. RED if tarfile's regular-file test replaces the REGTYPE comparison
        # (`if not member.isreg() or member.linkname:`): isreg() admits CONTTYPE.
        pytest.param(
            _tar(_header("kimi", kind=tarfile.CONTTYPE)), "TAR_MEMBER_TYPE", id="contiguous"
        ),
        # Ported. RED if the type check is dropped (drop-member-type): the GNU long-name header,
        # the extension the GNU-format vendor archives would use, then fails on its name.
        pytest.param(
            _tar(_header("d" * 120 + "kimi", tar_format=tarfile.GNU_FORMAT)),
            "TAR_MEMBER_TYPE",
            id="gnu-long-name-header",
        ),
        # RED if the mode is compared without its setuid bits, or only for execute bits.
        pytest.param(_tar(_header("kimi", mode=0o4755)), "TAR_MEMBER_MODE", id="setuid"),
        pytest.param(_tar(_header("kimi", mode=0o775)), "TAR_MEMBER_MODE", id="group-write"),
        pytest.param(_tar(_header("kimi", mode=0o555)), "TAR_MEMBER_MODE", id="read-only"),
        pytest.param(_tar(_header("kimi", mode=0o644)), "TAR_MEMBER_MODE", id="not-executable"),
    ],
)
def test_member_header_refusals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tar: bytes, reason: str
) -> None:
    artifact = _prepare(tmp_path, monkeypatch, archive=_gz(tar))
    output = tmp_path / "out.tar.gz"
    assert _reason("kimi_cli", artifact, output) == reason
    assert not output.exists()


@pytest.mark.parametrize(
    ("tar", "reason"),
    [
        # RED if a short member read is taken as the end of the member.
        pytest.param(
            _tar(KIMI, body=ELF[:100], padding=b"", end_blocks=0),
            "TAR_MEMBER_TRUNCATED",
            id="truncated-member",
        ),
        # RED if a short ELF header read is not refused before parsing it.
        pytest.param(
            _tar(KIMI, body=ELF[:32], padding=b"", end_blocks=0),
            "TAR_MEMBER_TRUNCATED",
            id="truncated-elf-header",
        ),
        # RED if the padding bytes are read without checking them.
        pytest.param(
            _tar(KIMI, padding=bytes(BLOCK - ELF_SIZE - 1) + b"\x01"),
            "TAR_PADDING",
            id="nonzero-padding",
        ),
        # RED if the padding length is not checked.
        pytest.param(
            _tar(KIMI, padding=bytes(100), end_blocks=0), "TAR_PADDING", id="short-padding"
        ),
        # RED if a missing end-of-archive marker is accepted.
        pytest.param(_tar(KIMI, end_blocks=0), "TAR_END_MISSING", id="no-end-blocks"),
        # RED if one zero block is taken as the end.
        pytest.param(_tar(KIMI, end_blocks=1), "TAR_END_MISSING", id="one-end-block"),
        # RED if reading stops at the end marker, as tar readers do.
        pytest.param(_tar(KIMI, after=b"x" * BLOCK), "TAR_DATA_AFTER_END", id="data-after-end"),
        pytest.param(_tar(KIMI, after=_tar(KIMI)), "TAR_DATA_AFTER_END", id="member-after-end"),
        # RED if a partial trailing block is counted as a zero block.
        pytest.param(_tar(KIMI, after=bytes(100)), "TAR_FORMAT", id="partial-block-after-end"),
        # RED if blocks before the end marker are not checked for a second header.
        pytest.param(
            _tar(KIMI, end_blocks=0, after=_tar(KIMI)), "TAR_EXTRA_MEMBER", id="duplicate-member"
        ),
        pytest.param(
            _tar(KIMI, end_blocks=0, after=_tar(_header("extra"))),
            "TAR_EXTRA_MEMBER",
            id="extra-member",
        ),
        # RED if a lone zero block ends the archive before a following header.
        pytest.param(
            _tar(KIMI, end_blocks=1, after=_tar(_header("extra"))),
            "TAR_EXTRA_MEMBER",
            id="member-after-lone-zero-block",
        ),
        # RED if an unparsable block is reported as a second member.
        pytest.param(
            _tar(KIMI, end_blocks=0, after=b"\x01" * BLOCK + bytes(2 * BLOCK)),
            "TAR_FORMAT",
            id="garbage-block",
        ),
        # RED if an all-zero first block is handed to the header parser.
        pytest.param(bytes(2 * BLOCK), "TAR_EMPTY", id="empty-archive"),
        # RED if the builder's first-block length check is dropped (drop-first-block-length):
        # an empty or short all-zero first block would then be refused as TAR_EMPTY.
        pytest.param(*MEASURED_TARS["first-block-empty"], id="empty-member"),
        pytest.param(*MEASURED_TARS["first-block-short-zeros"], id="short-zero-block"),
        # A short nonzero first block. tarfile's own TruncatedHeaderError overlaps the builder's
        # length check, so only dropping the length check and the TarError-to-TAR_FORMAT mapping
        # together turns it RED (drop-first-block-length-and-tar-error-mapping); each alone
        # leaves it GREEN (measured below).
        pytest.param(*MEASURED_TARS["first-block-short-header"], id="short-header"),
        # RED if the header checksum is not verified.
        pytest.param(_tar(b"j" + KIMI[1:]), "TAR_FORMAT", id="header-checksum"),
        # Ported: a valid checksum over a name that is not UTF-8. RED if the first header is
        # decoded leniently (errors "surrogateescape" in the frombuf call of _inspect: then
        # TAR_MEMBER_NAME) or its decoding error is not mapped (`except tarfile.TarError`:
        # UnicodeDecodeError then escapes).
        pytest.param(_tar(_with_checksum(b"\xff" + KIMI[1:])), "TAR_FORMAT", id="non-utf8-name"),
    ],
)
def test_tar_structure_refusals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tar: bytes, reason: str
) -> None:
    artifact = _prepare(tmp_path, monkeypatch, archive=_gz(tar))
    output = tmp_path / "out.tar.gz"
    assert _reason("kimi_cli", artifact, output) == reason
    assert not output.exists()


@pytest.mark.parametrize(
    ("archive", "reason"),
    [
        # RED if the reader inflates every gzip member (gzip.GzipFile does).
        pytest.param(
            KIMI_ARCHIVE + gzip.compress(b"x", mtime=0), "GZIP_SECOND_MEMBER", id="second-member"
        ),
        pytest.param(
            KIMI_ARCHIVE + gzip.compress(b"", mtime=0),
            "GZIP_SECOND_MEMBER",
            id="empty-second-member",
        ),
        # RED if trailing NUL bytes are tolerated (gzip.GzipFile ignores them).
        pytest.param(KIMI_ARCHIVE + bytes(8), "GZIP_TRAILING_BYTES", id="trailing-zeros"),
        pytest.param(KIMI_ARCHIVE + b"junk", "GZIP_TRAILING_BYTES", id="trailing-junk"),
        # RED if the end of the input is taken as the end of the member.
        pytest.param(KIMI_ARCHIVE[:-8], "GZIP_TRUNCATED", id="missing-trailer"),
        pytest.param(KIMI_ARCHIVE[:-1], "GZIP_TRUNCATED", id="partial-trailer"),
        # RED if deflate errors escape as an unclosed zlib.error.
        pytest.param(_flip(KIMI_ARCHIVE, -8), "GZIP_FORMAT", id="crc32"),
        pytest.param(_flip(KIMI_ARCHIVE, -4), "GZIP_FORMAT", id="isize"),
        pytest.param(_flip(KIMI_ARCHIVE, 1), "GZIP_FORMAT", id="magic"),
        pytest.param(_tar(KIMI), "GZIP_FORMAT", id="uncompressed-tar"),
    ],
)
def test_gzip_refusals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, archive: bytes, reason: str
) -> None:
    artifact = _prepare(tmp_path, monkeypatch, archive=archive)
    output = tmp_path / "out.tar.gz"
    assert _reason("kimi_cli", artifact, output) == reason
    assert not output.exists()


ELF_CASES: Final = (
    # RED if the ELF identification bytes are not compared.
    pytest.param(0, b"\x7fELG", "BINARY_ELF", id="magic"),
    pytest.param(4, b"\x01", "BINARY_ELF", id="elfclass32"),
    pytest.param(5, b"\x02", "BINARY_ELF", id="big-endian"),
    pytest.param(6, b"\x02", "BINARY_ELF", id="ident-version"),
    # RED if e_type, e_machine, e_version or e_ehsize is not compared.
    pytest.param(16, b"\x01\0", "BINARY_TARGET", id="relocatable"),
    pytest.param(18, b"\x3e\0", "BINARY_TARGET", id="x86-64"),
    pytest.param(20, b"\x02\0\0\0", "BINARY_TARGET", id="e-version"),
    pytest.param(52, b"\x34\0", "BINARY_TARGET", id="ehsize"),
)


@pytest.mark.parametrize(("offset", "replacement", "reason"), ELF_CASES)
def test_elf_header_refusals_even_for_matching_pins(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    offset: int,
    replacement: bytes,
    reason: str,
) -> None:
    binary = bytearray(ELF)
    binary[offset : offset + len(replacement)] = replacement
    archive = _gz(_tar(KIMI, body=bytes(binary)))
    artifact = _prepare(tmp_path, monkeypatch, archive=archive, binary=bytes(binary))
    output = tmp_path / "out.tar.gz"
    assert _reason("kimi_cli", artifact, output) == reason
    assert not output.exists()


@pytest.mark.parametrize("provider", ["codex_cli", "copilot_cli"])
@pytest.mark.parametrize(("offset", "replacement", "reason"), ELF_CASES)
def test_elf_header_refusals_for_unpinned_binaries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    offset: int,
    replacement: bytes,
    reason: str,
) -> None:
    # Ported (the Codex/Copilot ELF rows). Codex and Copilot carry no binary pin, so the archive
    # pin and these header checks alone bind their member. RED by each row's mutant above, and
    # if the header check is tied to a binary pin (e.g. `_elf(header)` run only for a row with
    # binary_sha256): these rows would then build.
    assert builder.PINS[provider].binary_sha256 is None
    binary = bytearray(ELF)
    binary[offset : offset + len(replacement)] = replacement
    archive = _gz(_tar(_header(MEMBERS[provider]), body=bytes(binary)))
    artifact = _prepare(tmp_path, monkeypatch, provider, archive=archive, binary=bytes(binary))
    output = tmp_path / "out.tar.gz"
    assert _reason(provider, artifact, output) == reason
    assert not output.exists()


@pytest.mark.parametrize("provider", builder.PROVIDERS)
@pytest.mark.parametrize("form", ["gnu-header", "elf-dyn"])
def test_accepted_member_forms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str, form: str
) -> None:
    # Ported positive controls. gnu-header: RED if the first header must carry the POSIX magic
    # (an added `if header[257:265] != tarfile.POSIX_MAGIC: raise QualificationError(...)`
    # after the frombuf call of _inspect); the pinned vendor archives carry the GNU magic
    # (measured, commit ad4c6d189). elf-dyn: RED if ET_DYN leaves the admitted ELF types
    # (`ELF_EXECUTABLE_TYPES: Final = frozenset({2})`).
    binary = bytearray(ELF)
    if form == "elf-dyn":
        binary[16:18] = b"\x03\0"
    tar_format: Literal[0, 1] = tarfile.GNU_FORMAT if form == "gnu-header" else tarfile.USTAR_FORMAT
    header = _header(MEMBERS[provider], tar_format=tar_format)
    assert header[TAR_MAGIC] == (GNU_TAR_MAGIC if form == "gnu-header" else POSIX_TAR_MAGIC)
    archive = _gz(_tar(header, body=bytes(binary)))
    artifact = _prepare(tmp_path, monkeypatch, provider, archive=archive, binary=bytes(binary))
    output = tmp_path / "out.tar.gz"
    report = builder.build_bundle(provider, artifact, output)
    assert report["status"] == "BUNDLE_BUILT_RUNTIME_OPEN"
    assert report["binary_sha256"] == _sha(bytes(binary))
    assert output.exists()


@pytest.mark.parametrize("provider", builder.PROVIDERS)
def test_decompressed_size_is_bounded_by_the_binary_plus_tar_overhead(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # Kimi is bounded by its binary pin, Codex and Copilot by MAX_BINARY_BYTES (lowered to the
    # synthetic size). RED if the overhead is not added (the accepted tail is refused) or if
    # the decompressed bytes are not counted (the longer tail builds).
    if builder.PINS[provider].binary_bytes is None:
        monkeypatch.setattr(builder, "MAX_BINARY_BYTES", ELF_SIZE)
    header = _header(MEMBERS[provider])
    accepted = (ELF_SIZE + builder.TAR_OVERHEAD_BYTES - 2 * BLOCK) // BLOCK
    assert accepted >= TAR_RECORD_BLOCKS
    inside, outside = tmp_path / "inside", tmp_path / "outside"
    inside.mkdir()
    outside.mkdir()
    artifact = _prepare(
        inside, monkeypatch, provider, archive=_gz(_tar(header, end_blocks=accepted))
    )
    builder.build_bundle(provider, artifact, inside / "out.tar.gz")
    artifact = _prepare(
        outside, monkeypatch, provider, archive=_gz(_tar(header, end_blocks=accepted + 1))
    )
    assert _reason(provider, artifact, outside / "out.tar.gz") == "TAR_SIZE"
    assert not (outside / "out.tar.gz").exists()


@pytest.mark.parametrize(
    ("maximum", "size", "reason"),
    [
        # RED if the upper binary bound is not checked before reading the member.
        pytest.param(ELF_SIZE - 1, ELF_SIZE, "BINARY_SIZE", id="above-bound"),
        # RED if a member shorter than an ELF header is read (it runs into the padding).
        pytest.param(ELF_SIZE, 32, "BINARY_SIZE", id="below-elf-header"),
    ],
)
def test_unpinned_binary_size_is_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, maximum: int, size: int, reason: str
) -> None:
    monkeypatch.setattr(builder, "MAX_BINARY_BYTES", maximum)
    header = _header(MEMBERS["codex_cli"], size=size)
    archive = _gz(_tar(header, body=ELF[:size]))
    artifact = _prepare(tmp_path, monkeypatch, "codex_cli", archive=archive)
    output = tmp_path / "out.tar.gz"
    assert _reason("codex_cli", artifact, output) == reason
    assert not output.exists()


type Runner = Callable[[Path, pytest.MonkeyPatch, ModuleType], str]


def _still_names(descriptor: int, device: int, inode: int) -> bool:
    try:
        info = os.fstat(descriptor)
    except OSError:
        return False
    return (info.st_dev, info.st_ino) == (device, inode)


@contextmanager
def _closing_descriptors_of(monkeypatch: pytest.MonkeyPatch, path: Path) -> Iterator[None]:
    """Close the descriptors this build opened on ``path`` and left open, and nothing else.

    os.fdopen leaves a directory descriptor open when it refuses it (IsADirectoryError); only a
    mutant without the lstat S_ISREG check opens one. A recorded descriptor is closed only while
    it still names the inode it was opened on.
    """
    original_open = os.open
    opened: list[tuple[int, int, int]] = []

    def record(target: Path, flags: int) -> int:
        descriptor = original_open(target, flags)
        if target == path:
            info = os.fstat(descriptor)
            opened.append((descriptor, info.st_dev, info.st_ino))
        return descriptor

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", record)
        try:
            yield
        finally:
            for descriptor, device, inode in opened:
                if _still_names(descriptor, device, inode):
                    os.close(descriptor)


def _input_directory(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    artifact = _prepare(root, monkeypatch, module=module)
    artifact.unlink()
    artifact.mkdir()
    with _closing_descriptors_of(monkeypatch, artifact):
        return _outcome(module, "kimi_cli", artifact, root / "out.tar.gz")


def _input_symlink(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    artifact = _prepare(root, monkeypatch, module=module)
    original = artifact.with_suffix(".original")
    artifact.rename(original)
    artifact.symlink_to(original)
    return _outcome(module, "kimi_cli", artifact, root / "out.tar.gz")


def _input_fifo(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    artifact = _prepare(root, monkeypatch, module=module)
    artifact.unlink()
    os.mkfifo(artifact)
    return _outcome(module, "kimi_cli", artifact, root / "out.tar.gz")


@pytest.mark.parametrize(
    "run",
    [
        # RED if the lstat S_ISREG check is dropped (drop-lstat-regular): the directory then
        # reaches the size bound (INPUT_SIZE) or the open (IsADirectoryError) instead. Examining
        # it with stat changes nothing for a directory (measured below).
        pytest.param(_input_directory, id="directory"),
        # RED if the input is examined with stat, following the link (stat-follows-link): the
        # O_NOFOLLOW open then fails with an OSError instead.
        pytest.param(_input_symlink, id="symlink"),
        # Ported. RED if the lstat check refuses only directories
        # (`if stat.S_ISDIR(before.st_mode):`): the FIFO, of size 0 to lstat, then fails the
        # size bound as INPUT_SIZE.
        pytest.param(_input_fifo, id="fifo"),
    ],
)
def test_nonregular_input_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, run: Runner
) -> None:
    assert run(tmp_path, monkeypatch, builder) == "INPUT_NOT_REGULAR"
    assert not (tmp_path / "out.tar.gz").exists()


def _input_replaced_at_open(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """Put a same-byte replacement at the path only around the open, then the original back.

    The path checks before and after the read see the unchanged original; the descriptor holds
    the replacement, so only the descriptor identity comparisons can refuse it.
    """
    artifact = _prepare(root, monkeypatch, module=module)
    replacement, stash = root / "replacement", root / "original"
    replacement.write_bytes(artifact.read_bytes())
    before = artifact.lstat()
    original_open = os.open
    swapped: list[Path] = []

    def swap_around_open(path: Path, flags: int) -> int:
        if path != artifact or swapped:
            return original_open(path, flags)
        swapped.append(path)
        artifact.replace(stash)
        replacement.replace(artifact)
        try:
            return original_open(path, flags)
        finally:
            stash.replace(artifact)

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", swap_around_open)
        outcome = _outcome(module, "kimi_cli", artifact, root / "out.tar.gz")
    assert swapped == [artifact]
    assert _stable(artifact.lstat()) == _stable(before)
    assert not replacement.exists()
    assert not stash.exists()
    return outcome


def _input_replaced_after_read(
    root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType
) -> str:
    """Put a same-byte replacement at the path right after the post-read descriptor fstat.

    The descriptor read the original bytes unchanged, so only the final path re-check can see
    that the path now names another inode.
    """
    artifact = _prepare(root, monkeypatch, module=module)
    content = artifact.read_bytes()
    replacement = root / "replacement"
    replacement.write_bytes(content)
    before = artifact.lstat()
    original_fstat = os.fstat
    observed: list[int] = []

    def replace_after_second_fstat(descriptor: int) -> os.stat_result:
        result = original_fstat(descriptor)
        if (result.st_dev, result.st_ino) == (before.st_dev, before.st_ino):
            observed.append(descriptor)
            if len(observed) == 2:
                replacement.replace(artifact)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(os, "fstat", replace_after_second_fstat)
        outcome = _outcome(module, "kimi_cli", artifact, root / "out.tar.gz")
    assert len(observed) == 2
    assert artifact.lstat().st_ino != before.st_ino
    assert artifact.read_bytes() == content
    return outcome


def test_input_replacement_between_path_check_and_open_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # RED if both descriptor identity comparisons are dropped (drop-both-descriptor-identities):
    # the replacement holds the same approved bytes and the original is back at the path before
    # the final path re-check. Either comparison alone still refuses, and so does the open-time
    # one when the path re-check is dropped (measured below).
    assert _input_replaced_at_open(tmp_path, monkeypatch, builder) == "INPUT_CHANGED"
    assert not (tmp_path / "out.tar.gz").exists()


def test_input_replacement_after_the_read_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # RED if the final path re-check is dropped (drop-path-recheck); the descriptor comparisons
    # cannot see this replacement (measured below).
    assert _input_replaced_after_read(tmp_path, monkeypatch, builder) == "INPUT_CHANGED"
    assert not (tmp_path / "out.tar.gz").exists()


@pytest.mark.parametrize("which", ["file", "dangling-symlink"])
def test_existing_output_is_never_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    # RED if the output is opened with truncation ("wb") or through a symlink.
    artifact = _prepare(tmp_path, monkeypatch)
    output = tmp_path / "out.tar.gz"
    target = tmp_path / "target"
    if which == "file":
        output.write_bytes(b"keep")
    else:
        output.symlink_to(target)
    assert _reason("kimi_cli", artifact, output) == "OUTPUT_EXISTS"
    if which == "file":
        assert output.read_bytes() == b"keep"
    else:
        assert output.is_symlink()
        assert not target.exists()


@pytest.mark.parametrize("which", ["directory", "symlink-to-file"])
def test_existing_output_directory_or_linked_file_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    # Ported. RED if the output is opened with truncation (`output.open("wb")` in _write_new):
    # the linked file's bytes are then replaced, and the directory raises IsADirectoryError
    # instead of the fixed OUTPUT_EXISTS.
    artifact = _prepare(tmp_path, monkeypatch)
    output = tmp_path / "out.tar.gz"
    target = tmp_path / "target"
    target.write_bytes(b"keep")
    if which == "directory":
        output.mkdir()
    else:
        output.symlink_to(target)
    assert _reason("kimi_cli", artifact, output) == "OUTPUT_EXISTS"
    assert target.read_bytes() == b"keep"
    if which == "directory":
        assert output.is_dir()
        assert list(output.iterdir()) == []
    else:
        assert output.is_symlink()
        assert output.readlink() == target


@pytest.mark.parametrize(
    "provider", ["other_cli", "agy", "KIMI_CLI", "kimi", "", "kimi_cli ", " kimi_cli", "grok"]
)
def test_unknown_provider_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    # RED if the provider is normalised or matched by prefix before the closed lookup: the
    # prepared Kimi archive would then build. The two white-space rows are ported: RED if the
    # name is stripped first (`provider = provider.strip()` at the top of _row).
    artifact = _prepare(tmp_path, monkeypatch)
    output = tmp_path / "out.tar.gz"
    assert _reason(provider, artifact, output) == "PROVIDER_UNKNOWN"
    assert not output.exists()


def test_pin_table_is_closed_and_bound_to_each_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifact = _prepare(tmp_path, monkeypatch)
    kimi = builder.PINS["kimi_cli"]
    full = dict(builder.PINS)
    output = tmp_path / "out.tar.gz"
    # RED if a row is not compared with the provider it is filed under.
    monkeypatch.setattr(builder, "PINS", MappingProxyType({**full, "codex_cli": kimi}))
    assert _reason("codex_cli", artifact, output) == "PIN_TABLE"
    # RED if a table without every provider is accepted.
    monkeypatch.setattr(builder, "PINS", MappingProxyType({"kimi_cli": kimi}))
    assert _reason("kimi_cli", artifact, output) == "PIN_TABLE"
    # RED if a pin is not checked as lowercase hex (it would only fail later as ARTIFACT_PIN).
    upper = dataclasses.replace(kimi, archive_sha256=kimi.archive_sha256.upper())
    monkeypatch.setattr(builder, "PINS", MappingProxyType({**full, "kimi_cli": upper}))
    assert _reason("kimi_cli", artifact, output) == "PIN_TABLE"
    # RED if half a binary pin is accepted (the size alone would let any content build).
    half = dataclasses.replace(kimi, binary_sha256=None)
    monkeypatch.setattr(builder, "PINS", MappingProxyType({**full, "kimi_cli": half}))
    assert _reason("kimi_cli", artifact, output) == "PIN_TABLE"
    assert not output.exists()


def test_main_reports_and_refuses_without_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    artifact = _prepare(tmp_path, monkeypatch)
    output = tmp_path / "out.tar.gz"
    args = ["--provider", "kimi_cli", "--artifact", str(artifact), "--output", str(output)]
    assert builder.main(args) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "BUNDLE_BUILT_RUNTIME_OPEN"
    before = output.read_bytes()
    assert builder.main(args) == 1
    assert output.read_bytes() == before
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "OUTPUT_EXISTS"}
    # RED if a refusal echoes archive content (the member name) into the report.
    secret = _prepare(tmp_path, monkeypatch, archive=_gz(_tar(_header("secret-marker-7f3a"))))
    refused = tmp_path / "refused.tar.gz"
    args = ["--provider", "kimi_cli", "--artifact", str(secret), "--output", str(refused)]
    assert builder.main(args) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"status": "REFUSED", "reason": "TAR_MEMBER_NAME"}
    assert "secret-marker" not in captured.out + captured.err
    assert not refused.exists()
    absent = tmp_path / "absent.tar.gz"
    # Claude's missing manifest is refused before attempting to read the absent ELF.
    args = ["--provider", "claude_cli", "--artifact", str(absent), "--output", str(refused)]
    assert builder.main(args) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"status": "REFUSED", "reason": "INPUT_LAYOUT"}
    assert captured.err == ""
    assert not refused.exists()
    args = ["--provider", "kimi_cli", "--artifact", str(absent), "--output", str(refused)]
    assert builder.main(args) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "INPUT_INVALID"}
    assert not refused.exists()


def test_main_refusals_echo_no_provider_or_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Ported. RED if a refusal writes its arguments or its exception to either stream (e.g. an
    # added `print(args, file=sys.stderr)` in main's refusal branch): the caller's provider
    # text and the missing path then appear. The control above reads stdout only for these.
    artifact = _prepare(tmp_path, monkeypatch)
    fresh = tmp_path / "fresh.tar.gz"
    marker = "secret-marker-provider"
    args = ["--provider", marker, "--artifact", str(artifact), "--output", str(fresh)]
    assert builder.main(args) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"status": "REFUSED", "reason": "PROVIDER_UNKNOWN"}
    assert "secret-marker" not in captured.out + captured.err
    missing = tmp_path / "secret-marker-missing.tar.gz"
    args = ["--provider", "kimi_cli", "--artifact", str(missing), "--output", str(fresh)]
    assert builder.main(args) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"status": "REFUSED", "reason": "INPUT_INVALID"}
    assert "secret-marker" not in captured.out + captured.err
    assert not fresh.exists()


def _archive_runner(tar: bytes) -> Runner:
    def run(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
        artifact = _prepare(root, monkeypatch, archive=_gz(tar), module=module)
        return _outcome(module, "kimi_cli", artifact, root / "out.tar.gz")

    return run


def _gzip_header_mtime(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """The gzip MTIME field of one built bundle, in hex: the two-builds test's [4:8] check."""
    artifact = _prepare(root, monkeypatch, module=module)
    output = root / "out.tar.gz"
    assert _outcome(module, "kimi_cli", artifact, output) == "BUILT"
    return output.read_bytes()[GZIP_MTIME].hex()


def _bundle_typeflags(root: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> str:
    """The raw typeflag bytes of the built bundle's member headers, in hex: the ustar test's
    [156:157] check."""
    artifact = _prepare(root, monkeypatch, module=module)
    output = root / "out.tar.gz"
    assert _outcome(module, "kimi_cli", artifact, output) == "BUILT"
    serialised, _, offsets = _bundle_tar(output)
    flags = [
        serialised[offset + TAR_TYPEFLAG.start : offset + TAR_TYPEFLAG.stop] for offset in offsets
    ]
    return b"".join(flags).hex()


# Each control whose named mutant is executed, with the result the real builder gives it.
CASES: Final[Mapping[str, tuple[Runner, str]]] = MappingProxyType(
    {
        **{name: (_archive_runner(tar), reason) for name, (tar, reason) in MEASURED_TARS.items()},
        "input-replaced-at-open": (_input_replaced_at_open, "INPUT_CHANGED"),
        "input-replaced-after-read": (_input_replaced_after_read, "INPUT_CHANGED"),
        "input-directory": (_input_directory, "INPUT_NOT_REGULAR"),
        "input-symlink": (_input_symlink, "INPUT_NOT_REGULAR"),
        "gzip-header-mtime": (_gzip_header_mtime, bytes(4).hex()),
        # Two members, each with the ustar regular-file typeflag "0".
        "bundle-member-typeflag": (_bundle_typeflags, b"00".hex()),
        "archive-pin-before-parse": (_archive_pin_before_parse, "ARTIFACT_PIN parser_calls=0"),
    }
)
# In-memory edits of the real builder text: (exact unique original, replacement).
_TYPE_CHECK = "if member.type != tarfile.REGTYPE or member.linkname:"
_FIRST_BLOCK_LENGTH = ("if len(header) != TAR_BLOCK_BYTES:", "if False:")
_TAR_ERROR_MAPPING = (
    "except (tarfile.TarError, UnicodeError) as exc:",
    "except UnicodeError as exc:",
)
_OPEN_IDENTITY = (
    "if not stat.S_ISREG(opened.st_mode) or _identity(opened) != _identity(before):",
    "if not stat.S_ISREG(opened.st_mode):",
)
_READ_IDENTITY = ("or _identity(after) != _identity(before)", "or False")
_PATH_RECHECK = ("or _identity(path.lstat()) != _identity(before)", "or False")
MUTANTS: Final[Mapping[str, tuple[tuple[str, str], ...]]] = MappingProxyType(
    {
        "drop-member-type": ((_TYPE_CHECK, "if member.linkname:"),),
        "drop-member-link": ((_TYPE_CHECK, "if member.type != tarfile.REGTYPE:"),),
        "drop-member-type-and-link": ((_TYPE_CHECK, "if False:"),),
        "admit-old-regular": (
            (
                _TYPE_CHECK,
                "if member.type not in {tarfile.REGTYPE, tarfile.AREGTYPE} or member.linkname:",
            ),
        ),
        "drop-first-block-length": (_FIRST_BLOCK_LENGTH,),
        "drop-tar-error-mapping": (_TAR_ERROR_MAPPING,),
        "drop-first-block-length-and-tar-error-mapping": (_FIRST_BLOCK_LENGTH, _TAR_ERROR_MAPPING),
        "drop-open-identity": (_OPEN_IDENTITY,),
        "drop-read-identity": (_READ_IDENTITY,),
        "drop-both-descriptor-identities": (_OPEN_IDENTITY, _READ_IDENTITY),
        "drop-path-recheck": (_PATH_RECHECK,),
        "drop-all-identities": (_OPEN_IDENTITY, _READ_IDENTITY, _PATH_RECHECK),
        "stat-follows-link": (("before = path.lstat()", "before = path.stat()"),),
        "drop-lstat-regular": (("if not stat.S_ISREG(before.st_mode):", "if False:"),),
        "gzip-mtime-clock": (('filename="", mtime=0)', 'filename="", mtime=None)'),),
        "bundle-old-regular": (("entry.type = tarfile.REGTYPE", "entry.type = tarfile.AREGTYPE"),),
        "bundle-contiguous": (("entry.type = tarfile.REGTYPE", "entry.type = tarfile.CONTTYPE"),),
        "parse-before-archive-pin": (
            (
                "archive_sha256 = _archive_pin(content, row)",
                "archive_sha256 = (_inspect(content, row), _archive_pin(content, row))[1]",
            ),
        ),
    }
)
# (control, mutant, bites). bites False records a single mutant that an overlapping guard
# leaves GREEN on that control; its combined mutant is listed beside it and bites.
MEASURED: Final = (
    ("member-symlink", "drop-member-type", True),
    ("member-hardlink", "drop-member-type", True),
    ("member-directory", "drop-member-type", True),
    ("member-fifo", "drop-member-type", True),
    ("member-pax-header", "drop-member-type", True),
    ("member-old-regular", "admit-old-regular", True),
    ("member-regular-with-link", "drop-member-link", True),
    ("member-symlink-with-link", "drop-member-type", False),
    ("member-symlink-with-link", "drop-member-link", False),
    ("member-symlink-with-link", "drop-member-type-and-link", True),
    ("member-hardlink-with-link", "drop-member-type", False),
    ("member-hardlink-with-link", "drop-member-link", False),
    ("member-hardlink-with-link", "drop-member-type-and-link", True),
    ("first-block-empty", "drop-first-block-length", True),
    ("first-block-short-zeros", "drop-first-block-length", True),
    ("first-block-short-header", "drop-first-block-length", False),
    ("first-block-short-header", "drop-tar-error-mapping", False),
    ("first-block-short-header", "drop-first-block-length-and-tar-error-mapping", True),
    ("input-replaced-at-open", "drop-open-identity", False),
    ("input-replaced-at-open", "drop-read-identity", False),
    ("input-replaced-at-open", "drop-path-recheck", False),
    ("input-replaced-at-open", "drop-both-descriptor-identities", True),
    ("input-replaced-at-open", "drop-all-identities", True),
    ("input-replaced-after-read", "drop-both-descriptor-identities", False),
    ("input-replaced-after-read", "drop-path-recheck", True),
    ("input-replaced-after-read", "drop-all-identities", True),
    ("input-directory", "stat-follows-link", False),
    ("input-directory", "drop-lstat-regular", True),
    ("input-symlink", "stat-follows-link", True),
    ("gzip-header-mtime", "gzip-mtime-clock", True),
    ("bundle-member-typeflag", "bundle-old-regular", True),
    ("bundle-member-typeflag", "bundle-contiguous", True),
    ("archive-pin-before-parse", "parse-before-archive-pin", True),
)


def _mutant_module(monkeypatch: pytest.MonkeyPatch, mutant: str) -> ModuleType:
    """An executed copy of the real builder text with one named mutant applied in memory."""
    filename = builder.__file__
    source = Path(filename).read_text(encoding="utf-8")
    subject_name = {
        "stat-follows-link": "_snapshot",
        "drop-lstat-regular": "_snapshot",
    }.get(mutant)
    for old, new in MUTANTS[mutant]:
        if subject_name is None:
            assert source.count(old) == 1, (mutant, old)
            source = source.replace(old, new)
        else:
            # Mutate this original boundary, even when another provider has similar code.
            subject = next(
                node
                for node in ast.parse(source).body
                if isinstance(node, ast.FunctionDef) and node.name == subject_name
            )
            lines = source.splitlines(keepends=True)
            start, stop = subject.lineno - 1, subject.end_lineno
            original = "".join(lines[start:stop])
            assert original.count(old) == 1, (mutant, subject_name, old)
            source = "".join(lines[:start]) + original.replace(old, new, 1) + "".join(lines[stop:])
    name = builder.__name__ + "_mutant"
    module = ModuleType(name)
    module.__file__ = filename
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source, filename, "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def test_every_named_mutant_and_control_is_measured() -> None:
    assert len({(case, mutant) for case, mutant, _ in MEASURED}) == len(MEASURED)
    assert {mutant for _, mutant, _ in MEASURED} == set(MUTANTS)
    assert {case for case, _, _ in MEASURED} == set(CASES)
    # Every measured control has a mutant that turns it RED.
    assert {case for case, _, bites in MEASURED if bites} == set(CASES)


@pytest.mark.parametrize(
    ("case", "mutant", "bites"),
    [pytest.param(*row, id=f"{row[0]}:{row[1]}") for row in MEASURED],
)
def test_named_mutant_measurement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str, mutant: str, bites: bool
) -> None:
    # Lesson 46: the control runs on the real builder first, then on the mutant with the same
    # input, check and comparison. A biting mutant changes the result; a non-biting one is the
    # measured overlap that the control's comment names.
    run, expected = CASES[case]
    healthy, changed = tmp_path / "healthy", tmp_path / "mutant"
    healthy.mkdir()
    changed.mkdir()
    assert run(healthy, monkeypatch, builder) == expected
    outcome = run(changed, monkeypatch, _mutant_module(monkeypatch, mutant))
    if bites:
        assert outcome != expected
    else:
        assert outcome == expected
