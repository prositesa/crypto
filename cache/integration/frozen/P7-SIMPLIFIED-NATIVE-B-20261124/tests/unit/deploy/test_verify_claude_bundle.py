# ruff: noqa: INP001 - standalone deploy-test namespace, no new package marker.
"""Offline Claude bundle verifier controls; synthetic bytes never qualify a native release.

Every refusal mutates exactly one property of a bundle the real builder produced and
asserts the specific code. The helper identities below prove the unpack/pack/gzip
helpers add no mutation of their own, and the positive control proves the unmutated
bundle passes.
"""

import copy
import gzip
import hashlib
import io
import json
import struct
import tarfile
import types
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scripts.deploy import build_claude_bundle as builder
from scripts.deploy import verify_claude_bundle as verifier

from trader_domain import brain_specs

Entries = list[tuple[tarfile.TarInfo, bytes]]
ARTIFACT = "artifact/claude_linux_arm64"
MANIFEST = "manifest.json"


class Built(NamedTuple):
    root: Path
    path: Path
    report: dict[str, object]
    bundle: bytes
    content: bytes
    vendor_sha256: str


def _elf() -> bytes:
    content = bytearray(128)
    content[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", content, 16, 3, 183, 1)
    struct.pack_into("<H", content, 52, 64)
    return bytes(content)


@pytest.fixture
def built(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Built:
    content = _elf()
    digest = hashlib.sha256(content).hexdigest()
    monkeypatch.setattr(builder, "APPROVED_BYTES", len(content))
    monkeypatch.setattr(builder, "APPROVED_SHA256", digest)
    vendor = json.dumps(
        {
            "version": "2.1.292",
            "platforms": {
                "linux-arm64": {"binary": "claude", "checksum": digest, "size": len(content)}
            },
        }
    ).encode("ascii")
    manifest = tmp_path / "vendor.json"
    manifest.write_bytes(vendor)
    artifact = tmp_path / "claude"
    artifact.write_bytes(content)
    path = tmp_path / "bundle.tar.gz"
    report = builder.build_bundle(manifest, artifact, path)
    return Built(
        tmp_path, path, report, path.read_bytes(), content, hashlib.sha256(vendor).hexdigest()
    )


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
    header: bytes = verifier.GZIP_HEADER,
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
    with pytest.raises(builder.QualificationError) as caught:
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


def _canonical(data: dict[str, object]) -> bytes:
    return (
        json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        + b"\n"
    )


def test_mutation_helpers_are_identities_on_the_built_bundle(built: Built) -> None:
    archive = gzip.decompress(built.bundle)
    entries = _unpack(archive)
    assert [entry.name for entry, _payload in entries] == [ARTIFACT, MANIFEST]
    assert _pack(entries) == archive
    assert _gz(archive) == built.bundle
    assert _reencoded(archive) == built.bundle
    assert built.bundle[:10] == verifier.GZIP_HEADER
    data = json.loads(entries[1][1])
    assert _canonical(data) == entries[1][1]


def test_built_bundle_verifies_and_report_matches_the_builder(built: Built) -> None:
    before = sorted(path.name for path in built.root.iterdir())
    report = verifier.verify_bundle(built.path)
    digest = hashlib.sha256(built.content).hexdigest()
    plan = {
        "target_root": "/data/bin/claude_cli/2.1.292",
        "owner_uid": 0,
        "owner_gid": 0,
        "effects_performed": False,
        "rows": [
            {"path": "bin", "kind": "dir", "mode": "0755", "bytes": 0, "sha256": None},
            {
                "path": "bin/claude",
                "kind": "file",
                "mode": "0555",
                "bytes": len(built.content),
                "sha256": digest,
                "source_member": ARTIFACT,
            },
        ],
    }
    assert report == {
        "status": "BUNDLE_VERIFIED_RUNTIME_OPEN",
        "format": built.report["format"],
        "provider": built.report["provider"],
        "version": built.report["version"],
        "bundle_bytes": built.report["bundle_bytes"],
        "bundle_sha256": built.report["bundle_sha256"],
        "tar_bytes": built.report["tar_bytes"],
        "tar_sha256": built.report["tar_sha256"],
        "artifact_bytes": len(built.content),
        "artifact_sha256": digest,
        "source_manifest_sha256": built.vendor_sha256,
        "tree_sha256": built.report["tree_sha256"],
        "installed_tree_format": built.report["installed_tree_format"],
        "candidate_installed_tree_sha256": built.report["candidate_installed_tree_sha256"],
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "install_plan": plan,
    }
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


def test_install_plan_matches_the_brain_install_path_and_tree_rows(built: Built) -> None:
    report = verifier.verify_bundle(built.path)
    plan = report["install_plan"]
    assert type(plan) is dict
    assert brain_specs.CLAUDE_SPEC.version_pin == builder.APPROVED_VERSION
    assert f"{plan['target_root']}/bin" == brain_specs.bin_dir(brain_specs.CLAUDE_SPEC)
    assert f"{plan['target_root']}/{plan['rows'][1]['path']}" == brain_specs.binary_path(
        brain_specs.CLAUDE_SPEC
    )
    # The rows are exactly the builder's candidate brain.cli.tree.v1 inventory.
    rows = [
        [row["path"], row["kind"], int(row["mode"], 8), row["bytes"], row["sha256"]]
        for row in plan["rows"]
    ]
    canonical = json.dumps(
        ["brain.cli.tree.v1", rows], ensure_ascii=True, separators=(",", ":")
    ).encode("ascii")
    assert hashlib.sha256(canonical).hexdigest() == report["candidate_installed_tree_sha256"]
    # The logical tree inventory carries the same installed file mode as the plan.
    entries = _unpack(gzip.decompress(built.bundle))
    inventory = json.loads(entries[1][1])["tree_inventory"]
    assert [(row["path"], row["mode"]) for row in inventory] == [
        (row["path"], row["mode"]) for row in plan["rows"] if row["kind"] == "file"
    ]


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
    path = built.path
    if level is not None:
        path = _write(built, _reencoded(gzip.decompress(built.bundle), level=level))
    assert _tar_identity_mismatches(built.report, path) == []
    assert (
        verifier.verify_bundle(path)["bundle_sha256"]
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )


def test_builder_hashing_the_gzip_bytes_breaks_the_tar_identity(
    built: Built, tmp_path: Path
) -> None:
    # Lesson 81 mutant of the producer: the builder hashes the gzip file instead of the tar.
    source = Path(builder.__file__).read_text(encoding="utf-8")
    original = '"tar_sha256": hashlib.sha256(archive).hexdigest(),'
    assert source.count(original) == 1
    mutant = types.ModuleType("mutant_build_claude_bundle")
    exec(  # noqa: S102 - the repository's own builder source with one literal mutation.
        compile(
            source.replace(original, '"tar_sha256": hashlib.sha256(bundle).hexdigest(),'),
            builder.__file__,
            "exec",
        ),
        mutant.__dict__,
    )
    # The fixture's synthetic pin, exactly as the real builder holds it in this test.
    mutant.__dict__.update(
        APPROVED_BYTES=builder.APPROVED_BYTES, APPROVED_SHA256=builder.APPROVED_SHA256
    )
    output = tmp_path / "mutant.tar.gz"
    report = mutant.build_bundle(built.root / "vendor.json", built.root / "claude", output)
    assert output.read_bytes() == built.bundle
    assert _tar_identity_mismatches(report, output) == ["tar_sha256"]
    assert _tar_identity_mismatches(built.report, output) == []


def test_two_builds_verify_to_one_report(built: Built) -> None:
    second = built.root / "second.tar.gz"
    builder.build_bundle(built.root / "vendor.json", built.root / "claude", second)
    assert verifier.verify_bundle(second) == verifier.verify_bundle(built.path)


def test_synthetic_bundle_never_passes_the_real_approved_pin(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert verifier.verify_bundle(built.path)["status"] == "BUNDLE_VERIFIED_RUNTIME_OPEN"
    monkeypatch.undo()
    assert builder.APPROVED_BYTES == 250_798_072
    assert _refused(built.path) == "ARTIFACT_PIN"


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


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        pytest.param(_extra, "TAR_MEMBER_SET", id="extra-member"),
        pytest.param(_missing, "TAR_MEMBER_SET", id="missing-member"),
        pytest.param(_reordered, "TAR_MEMBER_ORDER", id="reordered"),
        pytest.param(_duplicate, "TAR_DUPLICATE_MEMBER", id="duplicate"),
        pytest.param(_retyped(tarfile.SYMTYPE, "claude"), "TAR_LINK", id="symlink"),
        pytest.param(_retyped(tarfile.LNKTYPE, ARTIFACT), "TAR_LINK", id="hardlink"),
        pytest.param(_retyped(tarfile.CHRTYPE), "TAR_DEVICE", id="char-device"),
        pytest.param(_retyped(tarfile.BLKTYPE), "TAR_DEVICE", id="block-device"),
        pytest.param(_retyped(tarfile.FIFOTYPE), "TAR_DEVICE", id="fifo"),
        pytest.param(_retyped(tarfile.DIRTYPE), "TAR_MEMBER_TYPE", id="directory"),
        pytest.param(_renamed("/manifest.json"), "TAR_MEMBER_NAME", id="absolute"),
        pytest.param(_renamed("../manifest.json"), "TAR_MEMBER_NAME", id="parent"),
        pytest.param(_renamed("artifact/../manifest.json"), "TAR_MEMBER_NAME", id="inner-parent"),
        pytest.param(_renamed("./manifest.json"), "TAR_MEMBER_NAME", id="dot"),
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
    assert verifier.verify_bundle(built.path)["status"] == "BUNDLE_VERIFIED_RUNTIME_OPEN"
    assert _refused(_with_entries(built, mutate)) == code


def test_pax_and_gnu_archives_are_refused(built: Built) -> None:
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
    archive = gzip.decompress(built.bundle)
    manifest_bytes = len(_unpack(archive)[1][1])
    payload_end = 1536 + manifest_bytes
    padded_end = payload_end + (-manifest_bytes % 512)
    corrupted = bytearray(archive)
    corrupted[150] ^= 1  # one checksum digit of the first header
    assert _refused(_write(built, _gz(bytes(corrupted)))) == "TAR_HEADER"
    # Cut inside the manifest payload, on a block boundary, and after one end block.
    for cut in (payload_end - 3, 1536, padded_end, padded_end + 512):
        assert _refused(_write(built, _gz(archive[:cut]))) == "TAR_TRUNCATED", cut
    assert archive[padded_end:] == bytes(len(archive) - padded_end)
    assert len(archive) > padded_end + 1024
    padded = bytearray(archive)
    padded[-1] = 1
    assert _refused(_write(built, _gz(bytes(padded)))) == "TAR_TRAILING_DATA"
    assert _refused(_write(built, _gz(archive + bytes(200_000)))) == "TAR_SIZE"


def test_gzip_envelope_is_one_complete_member(built: Built) -> None:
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
    archive = gzip.decompress(built.bundle)
    bundle = _reencoded(archive, level=level, split=split)
    assert gzip.decompress(bundle) == archive
    report = verifier.verify_bundle(_write(built, bundle))
    reference = verifier.verify_bundle(built.path)
    assert report["bundle_sha256"] == hashlib.sha256(bundle).hexdigest()
    assert report["bundle_sha256"] != reference["bundle_sha256"]
    assert report["bundle_bytes"] == len(bundle)
    assert report["tar_sha256"] == reference["tar_sha256"] == hashlib.sha256(archive).hexdigest()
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
    archive = gzip.decompress(built.bundle)
    bundle = _reencoded(archive, header=header, optional=optional)
    # A well-formed member with the canonical payload: only the header differs.
    assert gzip.decompress(bundle) == archive
    assert sum(left != right for left, right in zip(header, verifier.GZIP_HEADER, strict=True)) == 1
    assert _refused(_write(built, bundle)) == "GZIP_ENVELOPE"


def test_only_the_rebuild_equality_refuses_a_noncanonical_tar(built: Built) -> None:
    archive = gzip.decompress(built.bundle)
    # Exactly two end blocks is a complete tar, but not the builder's full record.
    manifest_bytes = len(_unpack(archive)[1][1])
    two_end_blocks = 1536 + manifest_bytes + (-manifest_bytes % 512) + 1024
    assert len(archive) > two_end_blocks
    assert _refused(_write(built, _gz(archive[:two_end_blocks]))) == "BUNDLE_NOT_CANONICAL"


def _edited(key: str, value: object) -> Callable[[dict[str, object]], bytes]:
    def mutate(data: dict[str, object]) -> bytes:
        assert key in data
        assert data[key] != value or type(data[key]) is not type(value)
        data[key] = value
        return _canonical(data)

    return mutate


def _added(data: dict[str, object]) -> bytes:
    data["activated"] = False
    return _canonical(data)


def _removed(data: dict[str, object]) -> bytes:
    del data["qualification"]
    return _canonical(data)


def _float_mode(data: dict[str, object]) -> bytes:
    inventory = json.loads(json.dumps(data["candidate_installed_tree_inventory"]))
    assert inventory[0][2] == 493
    inventory[0][2] = 493.0
    data["candidate_installed_tree_inventory"] = inventory
    return _canonical(data)


def _old_file_mode(data: dict[str, object]) -> bytes:
    # The round-1 logical inventory recorded bin/claude as 0755: no longer canonical.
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


def _constant(data: dict[str, object]) -> bytes:
    return _canonical(data).replace(b'"executed":false', b'"executed":NaN')


def _oversized(data: dict[str, object]) -> bytes:
    data["source_url"] = "x" * (64 * 1024)
    return _canonical(data)


ZERO_DIGEST = "0" * 64


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        pytest.param(_indented, "MANIFEST_NOT_CANONICAL", id="indented"),
        pytest.param(_unsorted, "MANIFEST_NOT_CANONICAL", id="unsorted"),
        pytest.param(_no_newline, "MANIFEST_NOT_CANONICAL", id="no-newline"),
        pytest.param(_duplicate_key, "MANIFEST_DUPLICATE_KEY", id="duplicate-key"),
        pytest.param(_array, "MANIFEST_SHAPE", id="array"),
        pytest.param(_constant, "MANIFEST_JSON", id="nan"),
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
        pytest.param(
            _edited("source_manifest_sha256", "A" * 64), "MANIFEST_SOURCE_DIGEST", id="upper"
        ),
        pytest.param(
            _edited("source_manifest_sha256", "0" * 63), "MANIFEST_SOURCE_DIGEST", id="short"
        ),
        pytest.param(_edited("source_manifest_sha256", 7), "MANIFEST_SOURCE_DIGEST", id="int"),
        pytest.param(_added, "MANIFEST_FIELDS", id="extra-field"),
        pytest.param(_removed, "MANIFEST_FIELDS", id="missing-field"),
        pytest.param(_edited("version", "2.1.293"), "MANIFEST_MISMATCH", id="version"),
        pytest.param(_edited("provider", "codex_cli"), "MANIFEST_MISMATCH", id="provider"),
        pytest.param(_edited("artifact_sha256", ZERO_DIGEST), "MANIFEST_MISMATCH", id="artifact"),
        pytest.param(_edited("artifact_bytes", 129), "MANIFEST_MISMATCH", id="bytes"),
        pytest.param(_edited("tree_inventory", []), "MANIFEST_MISMATCH", id="inventory"),
        pytest.param(_edited("qualification", "QUALIFIED"), "MANIFEST_MISMATCH", id="claim"),
        pytest.param(_float_mode, "MANIFEST_MISMATCH", id="float-mode"),
        pytest.param(_old_file_mode, "MANIFEST_MISMATCH", id="round1-file-mode-0755"),
    ],
)
def test_manifest_mutation_is_refused_with_its_own_code(
    built: Built, mutate: Callable[[dict[str, object]], bytes], code: str
) -> None:
    assert verifier.verify_bundle(built.path)["status"] == "BUNDLE_VERIFIED_RUNTIME_OPEN"
    assert _refused(_with_manifest(built, mutate)) == code


def test_any_valid_source_digest_is_carried_but_never_reproduces_other_bytes(
    built: Built,
) -> None:
    # The vendor manifest is not in the bundle, so its digest is recorded DATA: another
    # well-formed value is a different, self-consistent bundle with a different identity.
    path = _with_manifest(built, _edited("source_manifest_sha256", ZERO_DIGEST))
    report = verifier.verify_bundle(path)
    assert report["source_manifest_sha256"] == ZERO_DIGEST
    assert report["bundle_sha256"] != built.report["bundle_sha256"]
    assert report["tree_sha256"] == built.report["tree_sha256"]


def _with_artifact(built: Built, content: bytes) -> Path:
    def replace(entries: Entries) -> Entries:
        entries[0][0].size = len(content)
        return [(entries[0][0], content), entries[1]]

    return _with_entries(built, replace)


def test_changed_artifact_is_not_authenticated_by_its_manifest(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    changed = bytearray(built.content)
    changed[-1] ^= 1
    assert _refused(_with_artifact(built, bytes(changed))) == "ARTIFACT_PIN"
    assert _refused(_with_artifact(built, built.content + b"\0")) == "ARTIFACT_PIN"
    assert _refused(_with_artifact(built, built.content[:-1])) == "ARTIFACT_PIN"
    # Even with a pin moved onto other bytes, the header is still read from the artifact.
    wrong_machine = bytearray(built.content)
    struct.pack_into("<H", wrong_machine, 18, 62)
    monkeypatch.setattr(builder, "APPROVED_SHA256", hashlib.sha256(wrong_machine).hexdigest())
    assert _refused(_with_artifact(built, bytes(wrong_machine))) == "ELF_TARGET"
    not_elf = bytes(len(built.content))
    monkeypatch.setattr(builder, "APPROVED_SHA256", hashlib.sha256(not_elf).hexdigest())
    assert _refused(_with_artifact(built, not_elf)) == "ELF_HEADER"


def test_input_snapshot_is_bounded_and_regular(built: Built) -> None:
    limit = verifier._bundle_limit()
    assert len(built.bundle) < limit
    huge = built.root / "huge.tar.gz"
    huge.write_bytes(built.bundle + bytes(limit))
    assert _refused(huge) == "INPUT_SIZE"
    empty = built.root / "empty.tar.gz"
    empty.write_bytes(b"")
    assert _refused(empty) == "INPUT_SIZE"
    assert _refused(built.root) == "INPUT_NOT_REGULAR"


def test_bound_follows_the_approved_size(monkeypatch: pytest.MonkeyPatch) -> None:
    assert verifier._bundle_limit() > builder.APPROVED_BYTES == 250_798_072
    assert verifier._bundle_limit() < 2 * builder.APPROVED_BYTES
    monkeypatch.setattr(builder, "APPROVED_BYTES", 128)
    assert verifier._tar_limit() == 128 + 64 * 1024 + 40_960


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


# Closed public refusal vocabulary, independent of the implementation's raise sites.
_PROPERTY_REFUSALS = frozenset(
    {
        "INPUT_SIZE",
        "INPUT_NOT_REGULAR",
        "INPUT_CHANGED",
        "GZIP_INVALID",
        "GZIP_TRUNCATED",
        "GZIP_SECOND_MEMBER",
        "GZIP_TRAILING_BYTES",
        "GZIP_ENVELOPE",
        "TAR_SIZE",
        "TAR_TRUNCATED",
        "TAR_HEADER",
        "TAR_NOT_USTAR",
        "TAR_PAX_HEADER",
        "TAR_LINK",
        "TAR_DEVICE",
        "TAR_MEMBER_TYPE",
        "TAR_MEMBER_NAME",
        "TAR_TRAILING_DATA",
        "TAR_DUPLICATE_MEMBER",
        "TAR_MEMBER_SET",
        "TAR_MEMBER_ORDER",
        "TAR_MEMBER_MODE",
        "TAR_MEMBER_OWNER",
        "TAR_MEMBER_OWNER_NAME",
        "TAR_MEMBER_MTIME",
        "MANIFEST_SIZE",
        "MANIFEST_JSON",
        "MANIFEST_DUPLICATE_KEY",
        "MANIFEST_SHAPE",
        "MANIFEST_NOT_CANONICAL",
        "MANIFEST_SOURCE_DIGEST",
        "MANIFEST_FIELDS",
        "MANIFEST_FLAG",
        "MANIFEST_TREE_DIGEST",
        "MANIFEST_INSTALLED_TREE_DIGEST",
        "MANIFEST_MISMATCH",
        "ARTIFACT_PIN",
        "ELF_HEADER",
        "ELF_TARGET",
        "BUNDLE_NOT_CANONICAL",
    }
)
_PROPERTY_JSON = st.recursive(
    st.one_of(
        st.none(),
        st.booleans(),
        st.integers(min_value=-(10**40), max_value=10**40),
        st.text(max_size=40),
    ),
    lambda children: st.one_of(
        st.lists(children, max_size=4),
        st.dictionaries(st.text(max_size=20), children, max_size=4),
    ),
    max_leaves=12,
)


def _property_outcome(path: Path) -> tuple[str, object]:
    try:
        report = verifier.verify_bundle(path)
    except builder.QualificationError as exc:
        code, arguments = str(exc), exc.args
    else:
        assert report["status"] == verifier.STATUS
        assert report["installed"] is report["executed"] is False
        return "VERIFIED", report
    # Membership rejects raw input/path text, interpolated details and unknown failures.
    assert code in _PROPERTY_REFUSALS
    assert arguments == (code,)
    return "REFUSED", code


def _property_check_bytes(built: Built, payload: bytes) -> None:
    path = built.root / "property-input.tar.gz"
    path.write_bytes(payload)
    names = sorted(item.name for item in built.root.iterdir())
    first = _property_outcome(path)
    assert _property_outcome(path) == first
    assert path.read_bytes() == payload
    assert sorted(item.name for item in built.root.iterdir()) == names


def _property_manifest_bundle(built: Built, raw: bytes) -> bytes:
    entries = _unpack(gzip.decompress(built.bundle))
    entries[1][0].size = len(raw)
    entries[1] = entries[1][0], raw
    return _gz(_pack(entries))


def test_property_untrusted_bundle_bytes_have_closed_deterministic_outcomes(built: Built) -> None:
    # Fixtures are established once, outside Hypothesis; each example overwrites its own input.
    @settings(max_examples=150, deadline=None)
    @given(payload=st.one_of(st.binary(max_size=4096), st.just(built.bundle)))
    def check(payload: bytes) -> None:
        _property_check_bytes(built, payload)

    check()


def test_property_arbitrary_gzip_payload_reaches_the_tar_parser(built: Built) -> None:
    @settings(max_examples=150, deadline=None)
    @given(archive=st.binary(max_size=4096))
    def check(archive: bytes) -> None:
        _property_check_bytes(built, _gz(archive))

    check()


def test_property_untrusted_manifest_bytes_have_closed_deterministic_outcomes(
    built: Built,
) -> None:
    # Valid gzip/header/member layers keep arbitrary bytes at the JSON boundary.
    @settings(max_examples=150, deadline=None)
    @given(raw=st.binary(max_size=4096))
    def check(raw: bytes) -> None:
        _property_check_bytes(built, _property_manifest_bundle(built, raw))

    check()


def test_property_structured_manifest_values_have_closed_deterministic_outcomes(
    built: Built,
) -> None:
    original = json.loads(_unpack(gzip.decompress(built.bundle))[1][1])
    keys = tuple(original)

    @settings(max_examples=150, deadline=None)
    @given(key=st.sampled_from(keys), value=_PROPERTY_JSON)
    def check(key: str, value: object) -> None:
        data = dict(original)
        data[key] = value
        _property_check_bytes(built, _property_manifest_bundle(built, _canonical(data)))

    check()


def test_property_valid_encodings_keep_the_complete_tar_identity(built: Built) -> None:
    archive = gzip.decompress(built.bundle)
    expected = verifier.verify_bundle(built.path)

    @settings(max_examples=40, deadline=None)
    @given(level=st.integers(min_value=0, max_value=9), split=st.booleans())
    def check(level: int, split: bool) -> None:
        payload = _reencoded(archive, level=level, split=split)
        _property_check_bytes(built, payload)
        path = built.root / "property-input.tar.gz"
        actual = verifier.verify_bundle(path)
        variable = {"bundle_bytes", "bundle_sha256"}
        assert {key: value for key, value in actual.items() if key not in variable} == {
            key: value for key, value in expected.items() if key not in variable
        }
        assert actual["bundle_sha256"] == hashlib.sha256(payload).hexdigest()

    check()
