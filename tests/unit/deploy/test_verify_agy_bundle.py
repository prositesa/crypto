# ruff: noqa: INP001 - standalone deploy-test namespace, no new package marker.
"""Offline agy bundle verifier controls; synthetic bytes never qualify a native release.

Every refusal mutates exactly one property of a bundle the real builder produced and asserts
the specific code. The helper identities below prove the unpack/pack/gzip helpers add no
mutation of their own, and the positive control proves the unmutated bundle passes. Each
refusal family names the verifier mutant that turns it RED (AGENTS lesson 81), and
test_each_guard_has_a_biting_mutant executes those mutants of the verifier source.
"""

import ast
import copy
import gzip
import hashlib
import io
import json
import os
import struct
import tarfile
import types
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import pytest
from scripts import qualify_agy_artifact as qualifier
from scripts.deploy import build_cli_bundle as builder
from scripts.deploy import verify_agy_bundle as verifier
from scripts.qualify_agy_artifact import QualificationError

Entries = list[tuple[tarfile.TarInfo, bytes]]
ARTIFACT = "artifact/cli_linux_arm64.tar.gz"
MANIFEST = "manifest.json"
STATUS = "BUNDLE_VERIFIED_RUNTIME_OPEN"
VERSION = "9.9.9"
URL = (
    "https://storage.googleapis.com/antigravity-public/antigravity-cli/"
    "9.9.9-test/linux-arm/cli_linux_arm64.tar.gz"
)
# A small qualifier archive bound keeps every size refusal cheap; one test restores the real one.
SMALL_ARCHIVE_LIMIT = 4096
# The verifier's input bound, worked out by hand from its source arithmetic and never read from
# verifier._bundle_limit() itself (lessons 46 and 81): the tar bound is the archive bound plus the
# 64 KiB manifest bound plus 4 * 10 240 tar overhead, and the bundle bound adds tar // 512 and a
# 1 MiB margin. Small: 4096 + 65 536 + 40 960 = 110 592; 110 592 + 216 + 1 048 576 = 1 159 384.
SMALL_BUNDLE_LIMIT = 1_159_384
# Real: 268 435 456 + 65 536 + 40 960 = 268 541 952; 268 541 952 + 524 496 + 1 048 576.
REAL_BUNDLE_LIMIT = 270_115_024
# RFC 1952 member header as gzip.GzipFile writes it with no file name, MTIME 0 and level 9
# (FLG 0, MTIME 0, XFL 2, OS 255): the builder's fixed envelope, the same bytes
# test_build_cli_bundle compares with the built bundle. The fixtures and oracles below use this
# literal, never verifier.GZIP_HEADER, which is pinned to it (gzip-header-xfl0, executed below).
FIXED_GZIP_HEADER = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
ZERO_DIGEST = "0" * 64
# Every refusal code the verifier source raises itself; each is asserted below.
VERIFIER_CODES = frozenset(
    {
        "INPUT_NOT_REGULAR",
        "INPUT_SIZE",
        "INPUT_CHANGED",
        "GZIP_INVALID",
        "TAR_SIZE",
        "GZIP_TRUNCATED",
        "GZIP_SECOND_MEMBER",
        "GZIP_TRAILING_BYTES",
        "GZIP_ENVELOPE",
        "TAR_HEADER",
        "TAR_NOT_USTAR",
        "TAR_PAX_HEADER",
        "TAR_LINK",
        "TAR_DEVICE",
        "TAR_MEMBER_TYPE",
        "TAR_MEMBER_NAME",
        "TAR_TRUNCATED",
        "TAR_TRAILING_DATA",
        "TAR_DUPLICATE_MEMBER",
        "TAR_MEMBER_SET",
        "TAR_MEMBER_ORDER",
        "TAR_MEMBER_MODE",
        "TAR_MEMBER_OWNER",
        "TAR_MEMBER_OWNER_NAME",
        "TAR_MEMBER_MTIME",
        "ARTIFACT_SIZE",
        "MANIFEST_SIZE",
        "MANIFEST_JSON",
        "MANIFEST_SHAPE",
        "MANIFEST_NOT_CANONICAL",
        "MANIFEST_VENDOR_HASH",
        "MANIFEST_SOURCE_DIGEST",
        "MANIFEST_VERSION",
        "MANIFEST_URL",
        "MANIFEST_FIELDS",
        "MANIFEST_FLAG",
        "MANIFEST_TREE_DIGEST",
        "MANIFEST_INSTALLED_TREE_DIGEST",
        "MANIFEST_MISMATCH",
        "BUNDLE_NOT_CANONICAL",
    }
)


class Built(NamedTuple):
    root: Path
    path: Path
    report: dict[str, object]
    bundle: bytes
    artifact: bytes
    binary: bytes
    vendor: bytes


def _binary(machine: int = 183) -> bytes:
    header = bytearray(64)
    header[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", header, 16, 3, machine, 1)
    return bytes(header) + bytes(range(64)) * 2


def _vendor_archive(binary: bytes, *, mode: int = 0o755, name: str = "antigravity") -> bytes:
    tar = io.BytesIO()
    with tarfile.open(fileobj=tar, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        entry = tarfile.TarInfo(name)
        entry.size = len(binary)
        entry.mode = mode
        archive.addfile(entry, io.BytesIO(binary))
    return gzip.compress(tar.getvalue(), mtime=0)


@pytest.fixture
def built(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Built:
    monkeypatch.setattr(qualifier, "MAX_ARCHIVE_BYTES", SMALL_ARCHIVE_LIMIT)
    binary = _binary()
    artifact = _vendor_archive(binary)
    assert len(artifact) < SMALL_ARCHIVE_LIMIT
    vendor = json.dumps(
        {"version": VERSION, "url": URL, "sha512": hashlib.sha512(artifact).hexdigest()}
    ).encode("ascii")
    (tmp_path / "vendor.json").write_bytes(vendor)
    (tmp_path / "artifact.tar.gz").write_bytes(artifact)
    path = tmp_path / "bundle.tar.gz"
    report = builder.build_bundle(tmp_path / "vendor.json", tmp_path / "artifact.tar.gz", path)
    return Built(tmp_path, path, report, path.read_bytes(), artifact, binary, vendor)


def _gz(archive: bytes, *, mtime: int = 0, level: int = 9) -> bytes:
    output = io.BytesIO()
    with gzip.GzipFile(
        fileobj=output, mode="wb", filename="", mtime=mtime, compresslevel=level
    ) as zipped:
        zipped.write(archive)
    return output.getvalue()


def _reencoded(
    archive: bytes,
    *,
    level: int = 9,
    split: bool = False,
    header: bytes = FIXED_GZIP_HEADER,
    optional: bytes = b"",
) -> bytes:
    """One gzip member built by hand: any deflate encoding, any header bytes."""
    raw = zlib.compressobj(level, zlib.DEFLATED, -zlib.MAX_WBITS)
    half = len(archive) // 2 if split else len(archive)
    body = raw.compress(archive[:half]) + raw.flush(zlib.Z_FULL_FLUSH if split else zlib.Z_NO_FLUSH)
    body += raw.compress(archive[half:]) + raw.flush()
    return header + optional + body + struct.pack("<II", zlib.crc32(archive), len(archive))


def _unpack(archive: bytes) -> Entries:
    entries: Entries = []
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as source:
        for member in source.getmembers():
            stream = source.extractfile(member)
            assert stream is not None
            entries.append((member, stream.read()))
    return entries


def _pack(entries: Entries, tar_format: int = tarfile.USTAR_FORMAT) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tar_format) as archive:
        for entry, payload in entries:
            archive.addfile(entry, io.BytesIO(payload) if entry.isreg() else None)
    return output.getvalue()


def _entry(name: str, payload: bytes) -> tuple[tarfile.TarInfo, bytes]:
    entry = tarfile.TarInfo(name)
    entry.type = tarfile.REGTYPE
    entry.size = len(payload)
    entry.mode = 0o644
    return entry, payload


def _refused(path: Path) -> str:
    with pytest.raises(QualificationError) as caught:
        verifier.verify_bundle(path)
    return str(caught.value)


def _write(built: Built, bundle: bytes) -> Path:
    assert bundle != built.bundle
    path = built.root / "mutated.tar.gz"
    path.write_bytes(bundle)
    return path


def _with_entries(built: Built, mutate: Callable[[Entries], Entries]) -> Path:
    return _write(built, _gz(_pack(mutate(_unpack(gzip.decompress(built.bundle))))))


def _with_manifest(built: Built, mutate: Callable[[dict[str, object]], bytes]) -> Path:
    def replace(entries: Entries) -> Entries:
        data = json.loads(entries[1][1])
        assert type(data) is dict
        raw = mutate(data)
        entries[1][0].size = len(raw)
        return [entries[0], (entries[1][0], raw)]

    return _with_entries(built, replace)


def _with_artifact(built: Built, content: bytes) -> Path:
    def replace(entries: Entries) -> Entries:
        entries[0][0].size = len(content)
        return [(entries[0][0], content), entries[1]]

    return _with_entries(built, replace)


def _canonical(data: dict[str, object]) -> bytes:
    return (
        json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        + b"\n"
    )


def _padded(size: int) -> int:
    return size + (-size % 512)


def test_mutation_helpers_are_identities_on_the_built_bundle(built: Built) -> None:
    archive = gzip.decompress(built.bundle)
    entries = _unpack(archive)
    assert [entry.name for entry, _payload in entries] == [ARTIFACT, MANIFEST]
    assert entries[0][1] == built.artifact
    assert _pack(entries) == archive
    assert _gz(archive) == built.bundle
    assert _reencoded(archive) == built.bundle
    assert built.bundle[:10] == FIXED_GZIP_HEADER == verifier.GZIP_HEADER
    data = json.loads(entries[1][1])
    assert _canonical(data) == entries[1][1]


def test_built_bundle_verifies_and_report_matches_the_builder(built: Built) -> None:
    # Mutant: a verifier PLATFORM other than the qualifier's linux_arm64 refuses this genuine
    # bundle with MANIFEST_MISMATCH (RED); so does any envelope key the builder does not write.
    before = sorted(path.name for path in built.root.iterdir())
    report = verifier.verify_bundle(built.path)
    binary_digest = hashlib.sha256(built.binary).hexdigest()
    plan = {
        "target_root": "/data/bin/agy_cli/9.9.9",
        "owner_uid": 0,
        "owner_gid": 0,
        "effects_performed": False,
        "rows": [
            {"path": "bin", "kind": "dir", "mode": "0755", "bytes": 0, "sha256": None},
            {
                "path": "bin/agy",
                "kind": "file",
                "mode": "0555",
                "bytes": len(built.binary),
                "sha256": binary_digest,
                "source_member": ARTIFACT,
                "archive_member": "antigravity",
            },
        ],
    }
    assert report == {
        "status": STATUS,
        "format": built.report["format"],
        "provider": built.report["provider"],
        "version": built.report["version"],
        "bundle_bytes": built.report["bundle_bytes"],
        "bundle_sha256": built.report["bundle_sha256"],
        "tar_bytes": built.report["tar_bytes"],
        "tar_sha256": built.report["tar_sha256"],
        "artifact_bytes": len(built.artifact),
        "artifact_sha256": hashlib.sha256(built.artifact).hexdigest(),
        "vendor_sha512": hashlib.sha512(built.artifact).hexdigest(),
        "source_url": URL,
        "source_manifest_sha256": hashlib.sha256(built.vendor).hexdigest(),
        "tree_sha256": built.report["tree_sha256"],
        "installed_tree_format": built.report["installed_tree_format"],
        "candidate_installed_tree_sha256": built.report["candidate_installed_tree_sha256"],
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "install_plan": plan,
    }
    assert report["provider"] == "agy_cli"
    assert report["version"] == VERSION
    for flag in ("installed_tree_measured", "signature_verified", "executed", "installed"):
        assert report[flag] is built.report[flag] is False
    assert report["bundle_bytes"] == len(built.bundle)
    assert report["bundle_sha256"] == hashlib.sha256(built.bundle).hexdigest()
    archive = gzip.decompress(built.bundle)
    assert report["tar_bytes"] == len(archive)
    assert report["tar_sha256"] == hashlib.sha256(archive).hexdigest()
    # Every builder report field is reproduced by the verifier, not only a subset.
    builder_only = {"status"}
    assert set(built.report) - builder_only <= set(report)
    for key, value in built.report.items():
        if key not in builder_only:
            assert report[key] == value, key
    # The plan is DATA only: nothing was created, extracted or rewritten.
    assert sorted(path.name for path in built.root.iterdir()) == before
    assert built.path.read_bytes() == built.bundle
    json.dumps(report)


def test_install_plan_installs_the_archived_binary_as_the_candidate_tree(built: Built) -> None:
    # Mutant: a plan file row carrying artifact_bytes/artifact_sha256 (the raw-elf Claude form)
    # or another archive member name makes the binary comparisons below RED.
    report = verifier.verify_bundle(built.path)
    plan = report["install_plan"]
    assert type(plan) is dict
    rows = plan["rows"]
    assert type(rows) is list
    # The installed file is the vendor archive's one binary member, not the archive itself.
    with tarfile.open(fileobj=io.BytesIO(built.artifact), mode="r:gz") as vendor:
        members = vendor.getmembers()
        assert [member.name for member in members] == [rows[1]["archive_member"]]
        stream = vendor.extractfile(members[0])
        assert stream is not None
        binary = stream.read()
    assert binary == built.binary
    assert (rows[1]["bytes"], rows[1]["sha256"]) == (
        len(binary),
        hashlib.sha256(binary).hexdigest(),
    )
    assert rows[1]["sha256"] != report["artifact_sha256"]
    assert rows[1]["source_member"] == ARTIFACT
    # The rows are exactly the builder's candidate brain.cli.tree.v1 inventory.
    candidate = [
        [row["path"], row["kind"], int(row["mode"], 8), row["bytes"], row["sha256"]] for row in rows
    ]
    canonical = json.dumps(
        ["brain.cli.tree.v1", candidate], ensure_ascii=True, separators=(",", ":")
    ).encode("ascii")
    assert hashlib.sha256(canonical).hexdigest() == report["candidate_installed_tree_sha256"]
    # The logical tree inventory carries the same installed file mode as the plan.
    inventory = json.loads(_unpack(gzip.decompress(built.bundle))[1][1])["tree_inventory"]
    assert [(row["path"], row["mode"]) for row in inventory] == [
        (row["path"], row["mode"]) for row in rows if row["kind"] == "file"
    ]
    assert f"{plan['target_root']}/{rows[1]['path']}" == "/data/bin/agy_cli/9.9.9/bin/agy"


def _tar_identity_mismatches(report: dict[str, object], bundle: Path) -> list[str]:
    """Fields where a builder report disagrees with the verifier's encoder-free identity."""
    verified = verifier.verify_bundle(bundle)
    return [key for key in ("tar_bytes", "tar_sha256") if report.get(key) != verified[key]]


@pytest.mark.parametrize(
    "level",
    [
        pytest.param(None, id="as-built"),
        pytest.param(0, id="stored"),
        pytest.param(1, id="level-1"),
    ],
)
def test_builder_tar_identity_equals_the_verifier_identity(built: Built, level: int | None) -> None:
    # Mutant: the builder hashing its gzip bytes (executed in test_build_cli_bundle) reports a
    # tar_sha256 this comparison refuses.
    path = built.path
    if level is not None:
        path = _write(built, _reencoded(gzip.decompress(built.bundle), level=level))
    assert _tar_identity_mismatches(built.report, path) == []
    assert (
        verifier.verify_bundle(path)["bundle_sha256"]
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )


def test_two_builds_verify_to_one_report(built: Built) -> None:
    second = built.root / "second.tar.gz"
    builder.build_bundle(built.root / "vendor.json", built.root / "artifact.tar.gz", second)
    assert second.read_bytes() == built.bundle
    assert verifier.verify_bundle(second) == verifier.verify_bundle(built.path)


def _extra(entries: Entries) -> Entries:
    return [*entries, _entry("notes.txt", b"x")]


def _missing(entries: Entries) -> Entries:
    return entries[:1]


def _reordered(entries: Entries) -> Entries:
    return entries[::-1]


def _duplicate(entries: Entries) -> Entries:
    return [*entries, (copy.copy(entries[1][0]), entries[1][1])]


def _retyped(kind: bytes, linkname: str = "") -> Callable[[Entries], Entries]:
    def mutate(entries: Entries) -> Entries:
        entry = entries[1][0]
        entry.type = kind
        entry.linkname = linkname
        entry.size = 0
        return entries

    return mutate


def _renamed(name: str) -> Callable[[Entries], Entries]:
    def mutate(entries: Entries) -> Entries:
        entries[1][0].name = name
        return entries

    return mutate


def _field(index: int, name: str, value: object) -> Callable[[Entries], Entries]:
    def mutate(entries: Entries) -> Entries:
        setattr(entries[index][0], name, value)
        return entries

    return mutate


# Mutant (executed in test_each_guard_has_a_biting_mutant): _member_set without its order or
# set comparison, or without its mode check, returns another code for these rows (RED).
@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        pytest.param(_extra, "TAR_MEMBER_SET", id="extra-member"),
        pytest.param(_missing, "TAR_MEMBER_SET", id="missing-member"),
        pytest.param(_reordered, "TAR_MEMBER_ORDER", id="reordered"),
        pytest.param(_duplicate, "TAR_DUPLICATE_MEMBER", id="duplicate"),
        pytest.param(_retyped(tarfile.SYMTYPE, "agy"), "TAR_LINK", id="symlink"),
        pytest.param(_retyped(tarfile.LNKTYPE, ARTIFACT), "TAR_LINK", id="hardlink"),
        pytest.param(_field(0, "linkname", "elsewhere"), "TAR_LINK", id="regular-linkname"),
        pytest.param(_retyped(tarfile.CHRTYPE), "TAR_DEVICE", id="char-device"),
        pytest.param(_retyped(tarfile.BLKTYPE), "TAR_DEVICE", id="block-device"),
        pytest.param(_retyped(tarfile.FIFOTYPE), "TAR_DEVICE", id="fifo"),
        pytest.param(_retyped(tarfile.DIRTYPE), "TAR_MEMBER_TYPE", id="directory"),
        pytest.param(_renamed("/manifest.json"), "TAR_MEMBER_NAME", id="absolute"),
        pytest.param(_renamed("../manifest.json"), "TAR_MEMBER_NAME", id="parent"),
        pytest.param(_renamed("artifact/../manifest.json"), "TAR_MEMBER_NAME", id="inner-parent"),
        pytest.param(_renamed("./manifest.json"), "TAR_MEMBER_NAME", id="dot"),
        pytest.param(_renamed("d" * 100 + "/manifest.json"), "TAR_MEMBER_NAME", id="prefix"),
        pytest.param(_field(0, "mode", 0o755), "TAR_MEMBER_MODE", id="artifact-mode"),
        pytest.param(_field(1, "mode", 0o600), "TAR_MEMBER_MODE", id="manifest-mode"),
        pytest.param(_field(0, "uid", 1000), "TAR_MEMBER_OWNER", id="uid"),
        pytest.param(_field(1, "gid", 1), "TAR_MEMBER_OWNER", id="gid"),
        pytest.param(_field(0, "uname", "root"), "TAR_MEMBER_OWNER_NAME", id="uname"),
        pytest.param(_field(1, "gname", "root"), "TAR_MEMBER_OWNER_NAME", id="gname"),
        pytest.param(_field(0, "mtime", 1), "TAR_MEMBER_MTIME", id="artifact-mtime"),
        pytest.param(_field(1, "mtime", 1_700_000_000), "TAR_MEMBER_MTIME", id="manifest-mtime"),
    ],
)
def test_member_mutation_is_refused_with_its_own_code(
    built: Built, mutate: Callable[[Entries], Entries], code: str
) -> None:
    assert verifier.verify_bundle(built.path)["status"] == STATUS
    assert _refused(_with_entries(built, mutate)) == code


def test_pax_and_gnu_archives_are_refused(built: Built) -> None:
    # Mutant: _header without its type or magic check passes these headers to the member
    # checks, which return another code (RED).
    entries = _unpack(gzip.decompress(built.bundle))
    plain_pax = _pack(entries, tarfile.PAX_FORMAT)
    # A PAX archive without extended records is byte-identical USTAR; add one record.
    assert plain_pax == gzip.decompress(built.bundle)
    entries[0][0].pax_headers = {"comment": "x"}
    extended = _pack(entries, tarfile.PAX_FORMAT)
    assert extended[156:157] == b"x"
    assert _refused(_write(built, _gz(extended))) == "TAR_PAX_HEADER"
    entries[0][0].pax_headers = {}
    gnu = _pack(entries, tarfile.GNU_FORMAT)
    assert gnu[257:265] == b"ustar  \x00"
    assert _refused(_write(built, _gz(gnu))) == "TAR_NOT_USTAR"


def test_tar_header_checksum_and_end_of_archive_are_checked(built: Built) -> None:
    # Mutant (executed below): _header without its checksum comparison returns
    # BUNDLE_NOT_CANONICAL for the flipped digit instead of TAR_HEADER (RED).
    archive = gzip.decompress(built.bundle)
    manifest_bytes = len(_unpack(archive)[1][1])
    header_end = 512 + _padded(len(built.artifact)) + 512
    payload_end = header_end + manifest_bytes
    padded_end = header_end + _padded(manifest_bytes)
    assert archive[header_end:payload_end] == _unpack(archive)[1][1]
    corrupted = bytearray(archive)
    corrupted[150] ^= 1  # one checksum digit of the first header
    assert _refused(_write(built, _gz(bytes(corrupted)))) == "TAR_HEADER"
    # Cut inside the manifest payload, on its header boundary, with no and one end block.
    for cut in (header_end + 1, header_end, padded_end, padded_end + 512):
        assert _refused(_write(built, _gz(archive[:cut]))) == "TAR_TRUNCATED", cut
    assert archive[padded_end:] == bytes(len(archive) - padded_end)
    assert len(archive) > padded_end + 1024
    padded = bytearray(archive)
    padded[-1] = 1
    assert _refused(_write(built, _gz(bytes(padded)))) == "TAR_TRAILING_DATA"
    assert _refused(_write(built, _gz(archive + bytes(200_000)))) == "TAR_SIZE"


def test_gzip_envelope_is_one_complete_member(built: Built) -> None:
    # Mutant (executed below): _gunzip without its unused_data check accepts the trailing
    # byte, and without its magic test reports a second member as trailing bytes (RED).
    assert _refused(_write(built, built.bundle + b"\0")) == "GZIP_TRAILING_BYTES"
    assert _refused(_write(built, built.bundle + built.bundle)) == "GZIP_SECOND_MEMBER"
    assert _refused(_write(built, built.bundle[:-9])) == "GZIP_TRUNCATED"
    crc = bytearray(built.bundle)
    crc[-8] ^= 1
    assert _refused(_write(built, bytes(crc))) == "GZIP_INVALID"
    assert _refused(_write(built, gzip.decompress(built.bundle))) == "GZIP_INVALID"


@pytest.mark.parametrize(
    ("level", "split"),
    [
        pytest.param(0, False, id="stored"),
        pytest.param(1, False, id="fastest"),
        pytest.param(9, True, id="two-deflate-blocks"),
    ],
)
def test_acceptance_does_not_depend_on_the_deflate_encoder(
    built: Built, level: int, split: bool
) -> None:
    # What another zlib build does to the same payload: other compressed bytes, same tar.
    # Mutant: a verifier comparing the rebuilt gzip bytes instead of the tar refuses these
    # re-deflated bundles with BUNDLE_NOT_CANONICAL (RED).
    archive = gzip.decompress(built.bundle)
    bundle = _reencoded(archive, level=level, split=split)
    assert gzip.decompress(bundle) == archive
    report = verifier.verify_bundle(_write(built, bundle))
    reference = verifier.verify_bundle(built.path)
    assert report["bundle_sha256"] == hashlib.sha256(bundle).hexdigest()
    assert report["bundle_sha256"] != reference["bundle_sha256"]
    assert report["bundle_bytes"] == len(bundle)
    assert report["tar_sha256"] == reference["tar_sha256"] == hashlib.sha256(archive).hexdigest()
    assert report["tar_sha256"] == built.report["tar_sha256"]
    variable = {"bundle_bytes", "bundle_sha256"}
    assert {key: value for key, value in report.items() if key not in variable} == {
        key: value for key, value in reference.items() if key not in variable
    }


def _header(flg: int = 0, mtime: int = 0, xfl: int = 2, system: int = 255) -> bytes:
    return b"\x1f\x8b\x08" + bytes([flg]) + struct.pack("<I", mtime) + bytes([xfl, system])


@pytest.mark.parametrize(
    ("header", "optional"),
    [
        pytest.param(_header(mtime=1), b"", id="mtime"),
        pytest.param(_header(xfl=0), b"", id="xfl-default"),
        pytest.param(_header(xfl=4), b"", id="xfl-fastest"),
        pytest.param(_header(system=3), b"", id="os-unix"),
        pytest.param(_header(flg=8), b"name\0", id="file-name"),
        pytest.param(_header(flg=16), b"comment\0", id="comment"),
        pytest.param(_header(flg=4), struct.pack("<H", 4) + b"data", id="extra-field"),
        pytest.param(
            _header(flg=2), struct.pack("<H", zlib.crc32(_header(flg=2)) & 0xFFFF), id="header-crc"
        ),
    ],
)
def test_gzip_header_is_the_fixed_builder_envelope(
    built: Built, header: bytes, optional: bytes
) -> None:
    # Mutant (executed below): _gunzip without its header comparison accepts these (RED).
    archive = gzip.decompress(built.bundle)
    bundle = _reencoded(archive, header=header, optional=optional)
    # A well-formed member with the canonical payload: only the header differs.
    assert gzip.decompress(bundle) == archive
    assert sum(left != right for left, right in zip(header, FIXED_GZIP_HEADER, strict=True)) == 1
    assert _refused(_write(built, bundle)) == "GZIP_ENVELOPE"


def _two_end_blocks(built: Built) -> Path:
    archive = gzip.decompress(built.bundle)
    manifest_bytes = len(_unpack(archive)[1][1])
    end = 512 + _padded(len(built.artifact)) + 512 + _padded(manifest_bytes) + 1024
    assert len(archive) > end
    return _write(built, _gz(archive[:end]))


def test_only_the_rebuild_equality_refuses_a_noncanonical_tar(built: Built) -> None:
    # Exactly two end blocks is a complete tar, but not the builder's full record.
    # Mutant (executed below): verify_bundle without the rebuild comparison accepts it (RED).
    assert _refused(_two_end_blocks(built)) == "BUNDLE_NOT_CANONICAL"


def _edited(key: str, value: object) -> Callable[[dict[str, object]], bytes]:
    def mutate(data: dict[str, object]) -> bytes:
        assert key in data
        assert data[key] != value or type(data[key]) is not type(value)
        data[key] = value
        return _canonical(data)

    return mutate


def _uppercased(key: str) -> Callable[[dict[str, object]], bytes]:
    def mutate(data: dict[str, object]) -> bytes:
        value = data[key]
        assert type(value) is str
        assert value.upper() != value
        data[key] = value.upper()
        return _canonical(data)

    return mutate


def _added(data: dict[str, object]) -> bytes:
    data["activated"] = False
    return _canonical(data)


def _removed(data: dict[str, object]) -> bytes:
    del data["qualification"]
    return _canonical(data)


def _removed_vendor(data: dict[str, object]) -> bytes:
    del data["vendor_sha512"]
    return _canonical(data)


def _float_mode(data: dict[str, object]) -> bytes:
    inventory = json.loads(json.dumps(data["candidate_installed_tree_inventory"]))
    assert inventory[0][2] == 493
    inventory[0][2] = 493.0
    data["candidate_installed_tree_inventory"] = inventory
    return _canonical(data)


def _archive_file_mode(data: dict[str, object]) -> bytes:
    # The round-1 logical inventory recorded bin/agy with its archive mode 0755.
    inventory = json.loads(json.dumps(data["tree_inventory"]))
    assert inventory[0]["mode"] == "0555"
    inventory[0]["mode"] = "0755"
    data["tree_inventory"] = inventory
    return _canonical(data)


def _indented(data: dict[str, object]) -> bytes:
    return json.dumps(data, sort_keys=True, indent=2).encode("ascii") + b"\n"


def _unsorted(data: dict[str, object]) -> bytes:
    pairs = dict(reversed(list(data.items())))
    return json.dumps(pairs, separators=(",", ":")).encode("ascii") + b"\n"


def _no_newline(data: dict[str, object]) -> bytes:
    return _canonical(data)[:-1]


def _duplicate_key(data: dict[str, object]) -> bytes:
    return b'{"executed":false,' + _canonical(data)[1:]


def _array(_data: dict[str, object]) -> bytes:
    return b"[]\n"


def _nan(data: dict[str, object]) -> bytes:
    return _canonical(data).replace(b'"executed":false', b'"executed":NaN')


def _not_json(_data: dict[str, object]) -> bytes:
    return b"{\n"


def _not_utf8(_data: dict[str, object]) -> bytes:
    return b"\xff\n"


def _empty(_data: dict[str, object]) -> bytes:
    return b""


def _oversized(data: dict[str, object]) -> bytes:
    data["source_url"] = "x" * (64 * 1024)
    return _canonical(data)


OTHER_HOST = URL.replace("storage.googleapis.com", "storage.example.com")


# Mutants (executed in test_each_guard_has_a_biting_mutant): the canonical-bytes, vendor-hash,
# version, URL and flag guards removed one at a time each return another verdict (RED).
@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        pytest.param(_indented, "MANIFEST_NOT_CANONICAL", id="indented"),
        pytest.param(_unsorted, "MANIFEST_NOT_CANONICAL", id="unsorted"),
        pytest.param(_no_newline, "MANIFEST_NOT_CANONICAL", id="no-newline"),
        pytest.param(_duplicate_key, "MANIFEST_DUPLICATE_KEY", id="duplicate-key"),
        pytest.param(_array, "MANIFEST_SHAPE", id="array"),
        pytest.param(_nan, "MANIFEST_NONFINITE", id="nan"),
        pytest.param(_not_json, "MANIFEST_JSON", id="not-json"),
        pytest.param(_not_utf8, "MANIFEST_JSON", id="not-utf8"),
        pytest.param(_empty, "MANIFEST_SIZE", id="empty"),
        pytest.param(_oversized, "MANIFEST_SIZE", id="oversized"),
        pytest.param(_edited("installed", value=True), "MANIFEST_FLAG", id="installed"),
        pytest.param(_edited("executed", value=True), "MANIFEST_FLAG", id="executed"),
        pytest.param(_edited("signature_verified", value=True), "MANIFEST_FLAG", id="signature"),
        pytest.param(
            _edited("installed_tree_measured", value=True), "MANIFEST_FLAG", id="measured"
        ),
        pytest.param(_edited("installed", 0), "MANIFEST_FLAG", id="zero-is-not-false"),
        pytest.param(_edited("installed", None), "MANIFEST_FLAG", id="null-flag"),
        pytest.param(_edited("tree_sha256", ZERO_DIGEST), "MANIFEST_TREE_DIGEST", id="tree"),
        pytest.param(
            _edited("candidate_installed_tree_sha256", ZERO_DIGEST),
            "MANIFEST_INSTALLED_TREE_DIGEST",
            id="installed-tree",
        ),
        pytest.param(_edited("vendor_sha512", "0" * 128), "MANIFEST_VENDOR_HASH", id="vendor-zero"),
        pytest.param(_uppercased("vendor_sha512"), "MANIFEST_VENDOR_HASH", id="vendor-upper"),
        pytest.param(_edited("vendor_sha512", 7), "MANIFEST_VENDOR_HASH", id="vendor-int"),
        pytest.param(_removed_vendor, "MANIFEST_VENDOR_HASH", id="vendor-missing"),
        pytest.param(
            _edited("source_manifest_sha256", "A" * 64), "MANIFEST_SOURCE_DIGEST", id="upper"
        ),
        pytest.param(
            _edited("source_manifest_sha256", "0" * 63), "MANIFEST_SOURCE_DIGEST", id="short"
        ),
        pytest.param(_edited("source_manifest_sha256", 7), "MANIFEST_SOURCE_DIGEST", id="int"),
        pytest.param(_edited("version", "../9.9.9"), "MANIFEST_VERSION", id="version-path"),
        pytest.param(_edited("version", "9.9"), "MANIFEST_VERSION", id="version-short"),
        pytest.param(_edited("version", "9.9.9-rc1"), "MANIFEST_VERSION", id="version-suffix"),
        pytest.param(_edited("version", 9), "MANIFEST_VERSION", id="version-int"),
        pytest.param(
            _edited("source_url", URL.replace("https:", "http:")), "MANIFEST_URL", id="http"
        ),
        pytest.param(_edited("source_url", OTHER_HOST), "MANIFEST_URL", id="other-host"),
        pytest.param(_edited("source_url", URL + "?x=1"), "MANIFEST_URL", id="query"),
        pytest.param(_edited("source_url", 7), "MANIFEST_URL", id="url-int"),
        pytest.param(_added, "MANIFEST_FIELDS", id="extra-field"),
        pytest.param(_removed, "MANIFEST_FIELDS", id="missing-field"),
        pytest.param(_edited("provider", "claude_cli"), "MANIFEST_MISMATCH", id="provider"),
        pytest.param(_edited("platform", "linux_amd64"), "MANIFEST_MISMATCH", id="platform"),
        pytest.param(_edited("format", "trader.cli-bundle.v2"), "MANIFEST_MISMATCH", id="format"),
        pytest.param(_edited("artifact_sha256", ZERO_DIGEST), "MANIFEST_MISMATCH", id="artifact"),
        pytest.param(_edited("artifact_bytes", 1), "MANIFEST_MISMATCH", id="bytes"),
        pytest.param(_edited("artifact_path", "artifact/agy"), "MANIFEST_MISMATCH", id="path"),
        pytest.param(_edited("artifact_format", "raw-elf"), "MANIFEST_MISMATCH", id="kind"),
        pytest.param(_edited("tree_inventory", []), "MANIFEST_MISMATCH", id="inventory"),
        pytest.param(_edited("qualification", "QUALIFIED"), "MANIFEST_MISMATCH", id="claim"),
        pytest.param(_float_mode, "MANIFEST_MISMATCH", id="float-mode"),
        pytest.param(_archive_file_mode, "MANIFEST_MISMATCH", id="round1-file-mode-0755"),
    ],
)
def test_manifest_mutation_is_refused_with_its_own_code(
    built: Built, mutate: Callable[[dict[str, object]], bytes], code: str
) -> None:
    assert verifier.verify_bundle(built.path)["status"] == STATUS
    assert _refused(_with_manifest(built, mutate)) == code


@pytest.mark.parametrize(
    ("key", "value"),
    [
        pytest.param("source_manifest_sha256", ZERO_DIGEST, id="source-digest"),
        pytest.param("version", "9.9.10", id="version"),
        pytest.param("source_url", URL.replace("9.9.9-test", "9.9.10-other"), id="source-url"),
    ],
)
def test_carried_vendor_data_is_data_with_its_own_identity(
    built: Built, key: str, value: str
) -> None:
    # The vendor manifest is not in the bundle: another value that passes the qualifier's own
    # rules is a different, self-consistent bundle with a different tar identity, never the
    # original one. Mutant: a verifier that ignores the carried value and keeps the builder's
    # original reports the old value here (RED).
    path = _with_manifest(built, _edited(key, value))
    report = verifier.verify_bundle(path)
    reference = verifier.verify_bundle(built.path)
    assert report[key] == value
    assert report["tar_sha256"] != reference["tar_sha256"]
    assert report["tree_sha256"] == reference["tree_sha256"]
    assert report["artifact_sha256"] == reference["artifact_sha256"]
    plan = report["install_plan"]
    assert type(plan) is dict
    root = "/data/bin/agy_cli/9.9.10" if key == "version" else "/data/bin/agy_cli/9.9.9"
    assert plan["target_root"] == root


def test_changed_artifact_is_not_authenticated_by_its_manifest(built: Built) -> None:
    # Mutant (executed below): _expected without the vendor_sha512 comparison reports the
    # other valid archive as MANIFEST_MISMATCH, and without _artifact's bound the oversized
    # archive reaches the vendor hash (RED).
    other = _vendor_archive(built.binary[:-1] + b"\x01")
    assert _refused(_with_artifact(built, other)) == "MANIFEST_VENDOR_HASH"
    # The qualifier's bounded single-member parse reads the artifact itself.
    corrupt = bytearray(built.artifact)
    corrupt[-1] ^= 1  # gzip ISIZE
    assert _refused(_with_artifact(built, bytes(corrupt))) == "ARCHIVE_FORMAT"
    readable = _vendor_archive(built.binary, mode=0o644)
    assert _refused(_with_artifact(built, readable)) == "BINARY_MODE"
    assert _refused(_with_artifact(built, _vendor_archive(_binary(machine=62)))) == "BINARY_ARCH"
    renamed = _vendor_archive(built.binary, name="agy")
    assert _refused(_with_artifact(built, renamed)) == "ARCHIVE_ENTRY"
    assert _refused(_with_artifact(built, b"")) == "ARTIFACT_SIZE"
    oversized = built.artifact + bytes(SMALL_ARCHIVE_LIMIT)
    assert _refused(_with_artifact(built, oversized)) == "ARTIFACT_SIZE"


def _size_boundary(built: Built) -> tuple[Path, Path]:
    """Zero-filled inputs of exactly SMALL_BUNDLE_LIMIT and SMALL_BUNDLE_LIMIT + 1 bytes."""
    at_limit = built.root / "at-limit.tar.gz"
    at_limit.write_bytes(bytes(SMALL_BUNDLE_LIMIT))
    over_limit = built.root / "over-limit.tar.gz"
    over_limit.write_bytes(bytes(SMALL_BUNDLE_LIMIT + 1))
    return at_limit, over_limit


def test_input_snapshot_is_bounded_and_regular(built: Built) -> None:
    # Mutant (executed below): _snapshot without its regular-file check opens the symlink
    # and fails with an OS error instead of INPUT_NOT_REGULAR (RED). The size fixtures use the
    # literal SMALL_BUNDLE_LIMIT, never verifier._bundle_limit(): the margin and divisor
    # mutants of test_literal_size_bound_bites_the_limit_mutants are executed against them.
    assert verifier.BUNDLE_MARGIN_BYTES == 1024 * 1024
    assert verifier._bundle_limit() == SMALL_BUNDLE_LIMIT
    assert len(built.bundle) < SMALL_BUNDLE_LIMIT
    at_limit, over_limit = _size_boundary(built)
    # Positive boundary control: exactly at the bound the size check passes and the zero
    # bytes reach the gzip parser, which refuses them.
    assert _refused(at_limit) == "GZIP_INVALID"
    assert _refused(over_limit) == "INPUT_SIZE"
    empty = built.root / "empty.tar.gz"
    empty.write_bytes(b"")
    assert _refused(empty) == "INPUT_SIZE"
    assert _refused(built.root) == "INPUT_NOT_REGULAR"
    link = built.root / "link.tar.gz"
    link.symlink_to(built.path)
    assert _refused(link) == "INPUT_NOT_REGULAR"


def test_bundle_replaced_between_path_check_and_open_is_refused(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Mutant: _snapshot without its descriptor identity comparison reads the replacement,
    # whose identical bytes verify (RED).
    replacement = built.root / "replacement.tar.gz"
    replacement.write_bytes(built.bundle)
    original_open = os.open

    def replace_before_open(path: Path, flags: int) -> int:
        if path == built.path:
            replacement.replace(built.path)
        return original_open(path, flags)

    monkeypatch.setattr(os, "open", replace_before_open)
    assert _refused(built.path) == "INPUT_CHANGED"
    assert not replacement.exists()


def test_bound_follows_the_qualifier_archive_bound(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Mutant: a verifier with its own fixed archive bound ignores the qualifier's (RED).
    assert verifier._tar_limit() == SMALL_ARCHIVE_LIMIT + 64 * 1024 + 40_960
    assert verifier._bundle_limit() == SMALL_BUNDLE_LIMIT
    monkeypatch.undo()
    assert qualifier.MAX_ARCHIVE_BYTES == 256 * 1024 * 1024
    assert verifier._tar_limit() == 256 * 1024 * 1024 + 64 * 1024 + 40_960
    assert verifier._bundle_limit() == REAL_BUNDLE_LIMIT
    assert verifier._bundle_limit() < 2 * qualifier.MAX_ARCHIVE_BYTES
    # The synthetic bundle stays valid under the real bound.
    assert verifier.verify_bundle(built.path)["status"] == STATUS


# "1.4.10" in ARABIC-INDIC digits: not [0-9] for either rule.
ARABIC_INDIC_VERSION = "".join(chr(code) for code in (0x661, 0x2E, 0x664, 0x2E, 0x661, 0x660))


def _verifier_accepts(version: str, url: str) -> bool:
    try:
        verifier._carried_version(version)
        verifier._carried_source_url(url)
    except QualificationError:
        return False
    return True


def _qualifier_accepts(root: Path, version: str, url: str) -> bool:
    manifest = root / "rule.json"
    manifest.write_text(
        json.dumps({"version": version, "url": url, "sha512": "0" * 128}), encoding="utf-8"
    )
    try:
        qualifier._manifest(manifest)
    except QualificationError:
        return False
    return True


@pytest.mark.parametrize(
    ("version", "url", "accepted"),
    [
        pytest.param("1.4.10", URL, True, id="valid"),
        pytest.param("0.0.0", URL, True, id="zeros"),
        pytest.param("1.4", URL, False, id="two-parts"),
        pytest.param("1.4.10-rc1", URL, False, id="suffix"),
        pytest.param("../1.4.10", URL, False, id="path"),
        pytest.param("1.4.10\n", URL, False, id="newline"),
        pytest.param(ARABIC_INDIC_VERSION, URL, False, id="non-ascii-digits"),
        pytest.param("1.4.10", URL.replace("https:", "http:"), False, id="http"),
        pytest.param("1.4.10", OTHER_HOST, False, id="other-host"),
        pytest.param(
            "1.4.10",
            URL.replace("storage.googleapis.com", "storage.googleapis.com:443"),
            False,
            id="port",
        ),
        pytest.param("1.4.10", URL.replace("antigravity-public", "other"), False, id="prefix"),
        pytest.param("1.4.10", URL.replace("arm64", "amd64"), False, id="suffix-url"),
        pytest.param("1.4.10", URL + "?x=1", False, id="query"),
        pytest.param("1.4.10", URL + "#x", False, id="fragment"),
        pytest.param("1.4.10", "https://[::1", False, id="unparsable"),
    ],
)
def test_carried_rules_are_the_qualifier_vendor_manifest_rules(
    tmp_path: Path, version: str, url: str, accepted: bool
) -> None:
    # The verifier's copy of the qualifier's version/URL rules agrees with the original on
    # each concrete value. Mutant: re.match instead of re.fullmatch in _carried_version
    # accepts "1.4.10-rc1", which the qualifier refuses (RED).
    assert _qualifier_accepts(tmp_path, version, url) is accepted
    assert _verifier_accepts(version, url) is accepted


def _verify_code(module: types.ModuleType, path: Path) -> str:
    """The verdict the CLI would print: the refusal code, INPUT_INVALID or STATUS."""
    try:
        report = module.verify_bundle(path)
    except QualificationError as exc:
        return str(exc)
    except (ValueError, OSError):
        return "INPUT_INVALID"
    return str(report["status"])


def _mutant_verifier(original: str, replacement: str) -> types.ModuleType:
    """The repository's own verifier source with exactly one literal mutation."""
    source = Path(verifier.__file__).read_text(encoding="utf-8")
    assert source.count(original) == 1
    mutant = types.ModuleType("mutant_verify_agy_bundle")
    mutant.__dict__.update(__file__=verifier.__file__, __package__="scripts.deploy")
    exec(  # noqa: S102 - the repository's own verifier source with one literal mutation.
        compile(source.replace(original, replacement), verifier.__file__, "exec"),
        mutant.__dict__,
    )
    return mutant


def _reordered_bundle(built: Built) -> Path:
    return _with_entries(built, _reordered)


def _extra_bundle(built: Built) -> Path:
    return _with_entries(built, _extra)


def _artifact_mode_bundle(built: Built) -> Path:
    return _with_entries(built, _field(0, "mode", 0o755))


def _trailing_bundle(built: Built) -> Path:
    return _write(built, built.bundle + b"\0")


def _second_member_bundle(built: Built) -> Path:
    return _write(built, built.bundle + built.bundle)


def _mtime_header_bundle(built: Built) -> Path:
    return _write(built, _reencoded(gzip.decompress(built.bundle), header=_header(mtime=1)))


def _checksum_bundle(built: Built) -> Path:
    corrupted = bytearray(gzip.decompress(built.bundle))
    corrupted[150] ^= 1
    return _write(built, _gz(bytes(corrupted)))


def _indented_bundle(built: Built) -> Path:
    return _with_manifest(built, _indented)


def _vendor_bundle(built: Built) -> Path:
    return _with_manifest(built, _edited("vendor_sha512", "0" * 128))


def _version_bundle(built: Built) -> Path:
    return _with_manifest(built, _edited("version", "../9.9.9"))


def _host_bundle(built: Built) -> Path:
    return _with_manifest(built, _edited("source_url", OTHER_HOST))


def _flag_bundle(built: Built) -> Path:
    return _with_manifest(built, _edited("installed", value=True))


def _oversized_artifact_bundle(built: Built) -> Path:
    return _with_artifact(built, built.artifact + bytes(SMALL_ARCHIVE_LIMIT))


def _symlink_input(built: Built) -> Path:
    link = built.root / "link.tar.gz"
    link.symlink_to(built.path)
    return link


@pytest.mark.parametrize(
    ("original", "replacement", "case", "code"),
    [
        pytest.param(
            "if tuple(names) != EXPECTED_MEMBERS:",
            "if False:",
            _reordered_bundle,
            "TAR_MEMBER_ORDER",
            id="member-order",
        ),
        pytest.param(
            "if set(names) != set(EXPECTED_MEMBERS):",
            "if False:",
            _extra_bundle,
            "TAR_MEMBER_SET",
            id="member-set",
        ),
        pytest.param(
            'if fields["mode"] != MEMBER_MODE:',
            "if False:",
            _artifact_mode_bundle,
            "TAR_MEMBER_MODE",
            id="member-mode",
        ),
        pytest.param(
            "if stream.unused_data:",
            "if False:",
            _trailing_bundle,
            "GZIP_TRAILING_BYTES",
            id="tail",
        ),
        pytest.param(
            "if stream.unused_data.startswith(GZIP_MAGIC):",
            "if False:",
            _second_member_bundle,
            "GZIP_SECOND_MEMBER",
            id="second-member",
        ),
        pytest.param(
            "if bundle[: len(GZIP_HEADER)] != GZIP_HEADER:",
            "if False:",
            _mtime_header_bundle,
            "GZIP_ENVELOPE",
            id="envelope",
        ),
        pytest.param(
            "if _octal(block[148:156]) != checksum:",
            "if False:",
            _checksum_bundle,
            "TAR_HEADER",
            id="checksum",
        ),
        pytest.param(
            "if canonical != raw:",
            "if False:",
            _indented_bundle,
            "MANIFEST_NOT_CANONICAL",
            id="canonical-manifest",
        ),
        pytest.param(
            'if data.get("vendor_sha512") != vendor_sha512:',
            "if False:",
            _vendor_bundle,
            "MANIFEST_VENDOR_HASH",
            id="vendor-hash",
        ),
        pytest.param(
            "if type(value) is not str or re.fullmatch(VERSION_PATTERN, value) is None:",
            "if type(value) is not str:",
            _version_bundle,
            "MANIFEST_VERSION",
            id="version-path",
        ),
        pytest.param(
            "or url.netloc != SOURCE_HOST",
            "or False",
            _host_bundle,
            "MANIFEST_URL",
            id="source-host",
        ),
        pytest.param(
            "if data[flag] is not False:", "if False:", _flag_bundle, "MANIFEST_FLAG", id="flag"
        ),
        pytest.param(
            "if not 0 < len(content) <= qualifier.MAX_ARCHIVE_BYTES:",
            "if not content:",
            _oversized_artifact_bundle,
            "ARTIFACT_SIZE",
            id="artifact-bound",
        ),
        pytest.param(
            "if builder._tar_bytes(expected, content) != archive:",
            "if False:",
            _two_end_blocks,
            "BUNDLE_NOT_CANONICAL",
            id="rebuild",
        ),
        pytest.param(
            "if not stat.S_ISREG(before.st_mode):",
            "if False:",
            _symlink_input,
            "INPUT_NOT_REGULAR",
            id="regular-input",
        ),
    ],
)
def test_each_guard_has_a_biting_mutant(
    built: Built, original: str, replacement: str, case: Callable[[Built], Path], code: str
) -> None:
    path = case(built)
    assert _verify_code(verifier, path) == code
    mutant = _mutant_verifier(original, replacement)
    # The unmutated bundle still verifies under the mutant: only the one guard was removed.
    assert _verify_code(mutant, built.path) == STATUS
    assert _verify_code(mutant, path) != code


def test_gzip_header_literal_bites_the_header_constant_mutant(built: Built) -> None:
    # Lessons 46 and 81, mutant gzip-header-xfl0 (XFL 0 in verifier.GZIP_HEADER): the built
    # bundle and the literal-header re-encoding are refused, while a re-encoding that follows the
    # mutant's own constant (the old _reencoded default) verifies and so could not see it.
    archive = gzip.decompress(built.bundle)
    literal = _write(built, _reencoded(archive, level=1))
    assert _verify_code(verifier, built.path) == STATUS
    assert _verify_code(verifier, literal) == STATUS
    mutant = _mutant_verifier(
        r'GZIP_HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"',
        r'GZIP_HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff"',
    )
    assert mutant.GZIP_HEADER == b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff"
    assert _verify_code(mutant, built.path) == "GZIP_ENVELOPE"
    assert _verify_code(mutant, literal) == "GZIP_ENVELOPE"
    followed = built.root / "followed.tar.gz"
    followed.write_bytes(_reencoded(archive, level=1, header=mutant.GZIP_HEADER))
    assert _verify_code(mutant, followed) == STATUS


@pytest.mark.parametrize(
    ("original", "replacement", "small_limit", "real_limit", "verdicts"),
    [
        pytest.param(
            "BUNDLE_MARGIN_BYTES: Final = 1024 * 1024",
            "BUNDLE_MARGIN_BYTES: Final = 2 * 1024 * 1024",
            # 110 592 + 216 + 2 097 152; 268 541 952 + 524 496 + 2 097 152.
            2_207_960,
            271_163_600,
            ("GZIP_INVALID", "GZIP_INVALID"),
            id="margin-doubled",
        ),
        pytest.param(
            "BUNDLE_MARGIN_BYTES: Final = 1024 * 1024",
            "BUNDLE_MARGIN_BYTES: Final = 0",
            # 110 592 + 216; 268 541 952 + 524 496.
            110_808,
            269_066_448,
            ("INPUT_SIZE", "INPUT_SIZE"),
            id="margin-zero",
        ),
        pytest.param(
            "return limit + limit // 512 + BUNDLE_MARGIN_BYTES",
            "return limit + limit // 4 + BUNDLE_MARGIN_BYTES",
            # 110 592 + 27 648 + 1 048 576; 268 541 952 + 67 135 488 + 1 048 576.
            1_186_816,
            336_726_016,
            ("GZIP_INVALID", "GZIP_INVALID"),
            id="tar-divisor-4",
        ),
    ],
)
def test_literal_size_bound_bites_the_limit_mutants(
    built: Built,
    monkeypatch: pytest.MonkeyPatch,
    original: str,
    replacement: str,
    small_limit: int,
    real_limit: int,
    verdicts: tuple[str, str],
) -> None:
    # Lessons 46 and 81: each mutant moves the verifier's input bound. The literal-size pair
    # (exactly SMALL_BUNDLE_LIMIT: GZIP_INVALID, one byte over: INPUT_SIZE) gets other verdicts
    # under it, while the old fixture sized by the subject's own _bundle_limit() still gets
    # INPUT_SIZE under every mutant and so could not see any of them.
    at_limit, over_limit = _size_boundary(built)
    healthy = ("GZIP_INVALID", "INPUT_SIZE")
    assert (_verify_code(verifier, at_limit), _verify_code(verifier, over_limit)) == healthy
    mutant = _mutant_verifier(original, replacement)
    assert mutant._bundle_limit() == small_limit
    # Only the bound moved: the built bundle still verifies under the mutant.
    assert _verify_code(mutant, built.path) == STATUS
    assert (_verify_code(mutant, at_limit), _verify_code(mutant, over_limit)) == verdicts
    assert verdicts != healthy
    derived = built.root / "derived.tar.gz"
    derived.write_bytes(built.bundle + bytes(mutant._bundle_limit()))
    assert _verify_code(mutant, derived) == "INPUT_SIZE"
    # The real-bound pin of test_bound_follows_the_qualifier_archive_bound bites it too.
    monkeypatch.undo()
    assert verifier._bundle_limit() == REAL_BUNDLE_LIMIT
    assert mutant._bundle_limit() == real_limit
    assert real_limit != REAL_BUNDLE_LIMIT


def test_every_verifier_refusal_code_is_exercised() -> None:
    # Mutant: a new refusal code in the verifier without a control here makes this RED.
    tree = ast.parse(Path(verifier.__file__).read_text(encoding="utf-8"))
    raised = {
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "QualificationError"
        and len(node.args) == 1
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    }
    assert raised == VERIFIER_CODES
    own = Path(__file__).read_text(encoding="utf-8")
    for code in sorted(VERIFIER_CODES):
        # Once in VERIFIER_CODES and at least once in an asserted refusal.
        assert own.count(f'"{code}"') >= 2, code


def test_main_reports_json_and_data_free_refusals(
    built: Built, capsys: pytest.CaptureFixture[str]
) -> None:
    assert verifier.main(["--bundle", str(built.path)]) == 0
    assert json.loads(capsys.readouterr().out) == verifier.verify_bundle(built.path)
    mutated = _write(built, built.bundle + b"secret-looking-trailer")
    assert verifier.main(["--bundle", str(mutated)]) == 1
    output = capsys.readouterr().out
    assert json.loads(output) == {"status": "REFUSED", "reason": "GZIP_TRAILING_BYTES"}
    assert "secret" not in output
    assert str(built.root) not in output
    assert verifier.main(["--bundle", str(built.root / "absent.tar.gz")]) == 1
    output = capsys.readouterr().out
    assert json.loads(output) == {"status": "REFUSED", "reason": "INPUT_INVALID"}
    assert "absent" not in output
