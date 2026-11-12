# ruff: noqa: INP001 - standalone deploy-test namespace, no new package marker.
"""IMAGE CLI bundle verifier and tree installer controls (B10).

Synthetic bundles come from the real lane builder scripts/deploy/build_claude_bundle.py,
with its vendor pins moved to a synthetic ELF exactly as test_build_claude_bundle.py does,
and the IMAGE approval row moved to the identity that builder REPORTS (tar_sha256,
tar_bytes, candidate installed tree). Every refusal code has a control that changes one
property and asserts that exact code. Ordinary tests run as uid 1000. The actual root
install-and-measure controls run only in the explicit native root mode at the end of this
file, following tests/unit/deploy/test_brain_root_policy.py. Synthetic bytes never qualify
a native release, a published tree pin, an activation or an execution of any CLI.
"""

from __future__ import annotations

import ast
import dataclasses
import errno
import fcntl
import gzip
import hashlib
import io
import json
import os
import shutil
import stat
import struct
import sys
import tarfile
import tempfile
import tomllib
import zlib
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, NamedTuple, cast

import pytest
from deploy.router import brain_cli_install as install
from deploy.router import brain_root_policy as policy
from deploy.router import brain_spawn_helper as helper
from scripts.deploy import build_claude_bundle as builder
from scripts.deploy import verify_claude_bundle as verifier

if TYPE_CHECKING:
    from collections.abc import Callable

PROVIDER = "claude_cli"
VERSION = "2.1.292"
ZERO_DIGEST = "0" * 64
Entry = tuple[tarfile.TarInfo, bytes]
_EFFECTS = (
    "open",
    "mkdir",
    "rename",
    "replace",
    "chmod",
    "fchmod",
    "chown",
    "fchown",
    "unlink",
    "rmdir",
    "link",
    "symlink",
    "fsync",
)


class Built(NamedTuple):
    bundle: bytes
    archive: bytes
    content: bytes
    report: dict[str, object]


def _elf() -> bytes:
    content = bytearray(128)
    content[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", content, 16, 3, 183, 1)
    struct.pack_into("<H", content, 52, 64)
    return bytes(content)


def _build(root: Path, patch: pytest.MonkeyPatch) -> Built:
    """Run the real lane builder on a synthetic ELF and approve exactly what it reports."""
    content = _elf()
    digest = hashlib.sha256(content).hexdigest()
    patch.setattr(builder, "APPROVED_BYTES", len(content))
    patch.setattr(builder, "APPROVED_SHA256", digest)
    assert builder.APPROVED_VERSION == VERSION
    vendor = root / "vendor.json"
    vendor.write_text(
        json.dumps(
            {
                "version": VERSION,
                "platforms": {
                    "linux-arm64": {"binary": "claude", "checksum": digest, "size": len(content)}
                },
            }
        ),
        encoding="utf-8",
    )
    artifact = root / "claude"
    artifact.write_bytes(content)
    output = root / "bundle.tar.gz"
    report = builder.build_bundle(vendor, artifact, output)
    tar_bytes = report["tar_bytes"]
    tar_sha256 = report["tar_sha256"]
    tree = report["candidate_installed_tree_sha256"]
    assert type(tar_bytes) is int
    assert type(tar_sha256) is str
    assert type(tree) is str
    row = install.ApprovedBundle(
        artifact_member=builder.ARTIFACT_MEMBER,
        binary_name="claude",
        artifact_bytes=len(content),
        artifact_sha256=digest,
        tar_bytes=tar_bytes,
        tar_sha256=tar_sha256,
        installed_tree_sha256=tree,
    )
    patch.setattr(install, "_APPROVED", MappingProxyType({(PROVIDER, VERSION): row}))
    bundle = output.read_bytes()
    return Built(bundle, gzip.decompress(bundle), content, report)


@pytest.fixture
def built(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Built:
    return _build(tmp_path, monkeypatch)


def _row() -> install.ApprovedBundle:
    return install._APPROVED[(PROVIDER, VERSION)]


def _set_row(patch: pytest.MonkeyPatch, **changes: Any) -> None:
    changed = dataclasses.replace(_row(), **changes)
    patch.setattr(install, "_APPROVED", MappingProxyType({(PROVIDER, VERSION): changed}))


def _approved_bundle(patch: pytest.MonkeyPatch, archive: bytes, **changes: Any) -> bytes:
    """Pin a changed tar as if approved, so the guard AFTER the tar digest is reached."""
    _set_row(
        patch,
        tar_bytes=len(archive),
        tar_sha256=hashlib.sha256(archive).hexdigest(),
        **changes,
    )
    return builder._gzip(archive)


def _refused(bundle: bytes, provider: str = PROVIDER, version: str = VERSION) -> str:
    with pytest.raises(install.CliInstallError) as caught:
        install.verify_bundle(bundle, provider, version)
    assert caught.value.args == (caught.value.code,)
    assert caught.value.residue == ()
    return caught.value.code


def _unpack(archive: bytes) -> list[Entry]:
    entries: list[Entry] = []
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as source:
        for member in source.getmembers():
            stream = source.extractfile(member)
            assert stream is not None
            entries.append((member, stream.read()))
    return entries


def _pack(entries: list[Entry], tar_format: int = tarfile.USTAR_FORMAT) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tar_format) as archive:
        for entry, payload in entries:
            archive.addfile(entry, io.BytesIO(payload) if entry.isreg() else None)
    return output.getvalue()


def _entry(name: str, payload: bytes) -> Entry:
    entry = tarfile.TarInfo(name)
    entry.type = tarfile.REGTYPE
    entry.size = len(payload)
    entry.mode = 0o644
    return entry, payload


def _artifact_archive(built: Built, content: bytes) -> bytes:
    entries = _unpack(built.archive)
    entries[0][0].size = len(content)
    return _pack([(entries[0][0], content), entries[1]])


def _manifest_archive(built: Built, raw: bytes) -> bytes:
    entries = _unpack(built.archive)
    entries[1][0].size = len(raw)
    return _pack([entries[0], (entries[1][0], raw)])


def _reencoded(
    archive: bytes,
    *,
    level: int = 9,
    split: bool = False,
    header: bytes = install.GZIP_HEADER,
    optional: bytes = b"",
) -> bytes:
    """One gzip member built by hand: any deflate encoding, any header bytes."""
    raw = zlib.compressobj(level, zlib.DEFLATED, -zlib.MAX_WBITS)
    half = len(archive) // 2 if split else len(archive)
    body = raw.compress(archive[:half]) + raw.flush(zlib.Z_FULL_FLUSH if split else zlib.Z_NO_FLUSH)
    body += raw.compress(archive[half:]) + raw.flush()
    return header + optional + body + struct.pack("<II", zlib.crc32(archive), len(archive))


def _header(flg: int = 0, mtime: int = 0, xfl: int = 2, system: int = 255) -> bytes:
    return b"\x1f\x8b\x08" + bytes([flg]) + struct.pack("<I", mtime) + bytes([xfl, system])


def test_mutation_helpers_are_identities_on_the_built_bundle(built: Built) -> None:
    entries = _unpack(built.archive)
    assert [entry.name for entry, _payload in entries] == [
        builder.ARTIFACT_MEMBER,
        builder.MANIFEST_MEMBER,
    ]
    assert _pack(entries) == built.archive
    assert _artifact_archive(built, built.content) == built.archive
    assert _manifest_archive(built, entries[1][1]) == built.archive
    assert builder._gzip(built.archive) == built.bundle
    assert _reencoded(built.archive) == built.bundle
    assert _header() == install.GZIP_HEADER == built.bundle[:10]


def test_builder_bundle_verifies_to_the_reported_tar_identity(built: Built) -> None:
    verified = install.verify_bundle(built.bundle, PROVIDER, VERSION)
    assert type(verified) is install.VerifiedBundle
    assert (verified.provider, verified.version) == (PROVIDER, VERSION)
    # The builder's reported identity is the one the IMAGE verifier recomputes.
    assert verified.tar_sha256 == built.report["tar_sha256"]
    assert verified.tar_sha256 == hashlib.sha256(built.archive).hexdigest()
    assert built.report["tar_bytes"] == len(built.archive)
    assert verified.artifact == built.content
    assert built.content.hex() not in repr(verified)
    row = _row()
    assert row.installed_tree_sha256 == built.report["candidate_installed_tree_sha256"]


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
    bundle = _reencoded(built.archive, level=level, split=split)
    assert bundle[:10] == built.bundle[:10]
    assert gzip.decompress(bundle) == built.archive
    verified = install.verify_bundle(bundle, PROVIDER, VERSION)
    assert verified.tar_sha256 == built.report["tar_sha256"]
    assert verified.artifact == built.content


def test_request_and_input_types_are_closed(built: Built, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _refused(built.bundle, version="2.1.293") == "BUNDLE_NOT_APPROVED"
    assert _refused(built.bundle, provider="agy_cli") == "BUNDLE_NOT_APPROVED"
    with pytest.raises(install.CliInstallError, match=r"^BUNDLE_NOT_APPROVED$"):
        install.verify_bundle(built.bundle, cast("str", None), VERSION)
    with pytest.raises(install.CliInstallError, match=r"^BUNDLE_INPUT$"):
        install.verify_bundle(cast("bytes", bytearray(built.bundle)), PROVIDER, VERSION)
    # Even a table row under a non-token version is never selected as a directory name.
    rows = {(PROVIDER, VERSION): _row(), (PROVIDER, "../2.1.292"): _row()}
    monkeypatch.setattr(install, "_APPROVED", MappingProxyType(rows))
    assert _refused(built.bundle, version="../2.1.292") == "BUNDLE_NOT_APPROVED"
    assert install.verify_bundle(built.bundle, PROVIDER, VERSION).version == VERSION


def test_bundle_bound_follows_the_pinned_tar_size(built: Built) -> None:
    limit = len(built.archive) + len(built.archive) // 512 + 1024 * 1024
    at_limit = built.bundle + bytes(limit - len(built.bundle))
    assert len(at_limit) == limit
    assert _refused(at_limit) == "GZIP_TRAILING_BYTES"
    assert _refused(at_limit + b"\0") == "BUNDLE_SIZE"


def test_gzip_is_one_complete_member(built: Built) -> None:
    assert _refused(built.bundle + b"\0") == "GZIP_TRAILING_BYTES"
    assert _refused(built.bundle + built.bundle) == "GZIP_SECOND_MEMBER"
    assert _refused(built.bundle[:-9]) == "GZIP_TRUNCATED"
    crc = bytearray(built.bundle)
    crc[-8] ^= 1
    assert _refused(bytes(crc)) == "GZIP_INVALID"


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
    ],
)
def test_gzip_header_is_the_fixed_builder_envelope(
    built: Built, header: bytes, optional: bytes
) -> None:
    bundle = _reencoded(built.archive, header=header, optional=optional)
    # A well-formed member with the canonical payload: only the header differs.
    assert gzip.decompress(bundle) == built.archive
    assert sum(left != right for left, right in zip(header, install.GZIP_HEADER, strict=True)) == 1
    assert _refused(bundle) == "GZIP_ENVELOPE"
    assert _refused(built.archive) == "GZIP_ENVELOPE"
    assert _refused(b"") == "GZIP_ENVELOPE"


def test_decompression_is_bounded_by_the_pinned_tar_size(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_row(monkeypatch, tar_bytes=len(built.archive) - 1)
    assert _refused(built.bundle) == "TAR_SIZE"
    _set_row(monkeypatch, tar_bytes=len(built.archive))
    # Ten MiB of zeros deflate to a few KiB: far inside the bundle bound, never inflated.
    expanding = builder._gzip(built.archive + bytes(10 * 1024 * 1024))
    assert len(expanding) < len(built.archive) + 1024 * 1024
    assert _refused(expanding) == "TAR_SIZE"


def test_unapproved_tar_is_refused_before_any_parse(built: Built) -> None:
    entries = _unpack(built.archive)
    entries[1][0].mtime = 1
    other = _pack(entries)
    assert len(other) == len(built.archive)
    assert _refused(builder._gzip(other)) == "TAR_DIGEST"
    # Parsing this one would refuse TAR_MEMBER_SET: the digest guard comes first.
    assert _refused(builder._gzip(bytes(len(built.archive)))) == "TAR_DIGEST"


def test_tar_blocks_and_end_of_archive_are_strict(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = built.archive
    manifest_bytes = len(_unpack(archive)[1][1])
    payload_end = 1536 + manifest_bytes
    padded_end = payload_end + (-manifest_bytes % 512)
    assert archive[padded_end:] == bytes(len(archive) - padded_end)
    assert len(archive) > padded_end + 1024
    corrupted = bytearray(archive)
    corrupted[150] ^= 1  # one checksum digit of the first header
    assert _refused(_approved_bundle(monkeypatch, bytes(corrupted))) == "TAR_HEADER"
    # Not a whole block, cut inside the manifest payload, no end block, one end block.
    for cut in (len(archive) - 1, 1536, padded_end, padded_end + 512):
        assert _refused(_approved_bundle(monkeypatch, archive[:cut])) == "TAR_TRUNCATED", cut
    padded = bytearray(archive)
    padded[-1] = 1
    assert _refused(_approved_bundle(monkeypatch, bytes(padded))) == "TAR_TRAILING_DATA"


def _extra(entries: list[Entry]) -> list[Entry]:
    return [*entries, _entry("extra", b"x")]


def _missing(entries: list[Entry]) -> list[Entry]:
    return entries[:1]


def _reordered(entries: list[Entry]) -> list[Entry]:
    return [entries[1], entries[0]]


def _renamed(entries: list[Entry]) -> list[Entry]:
    entries[1][0].name = "manifest.jsom"
    return entries


def _retyped(kind: bytes, linkname: str = "") -> Callable[[list[Entry]], list[Entry]]:
    def mutate(entries: list[Entry]) -> list[Entry]:
        entry = entries[1][0]
        entry.type = kind
        entry.linkname = linkname
        entry.size = 0
        return [entries[0], (entry, b"")]

    return mutate


def _field(index: int, name: str, value: object) -> Callable[[list[Entry]], list[Entry]]:
    def mutate(entries: list[Entry]) -> list[Entry]:
        setattr(entries[index][0], name, value)
        return entries

    return mutate


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        pytest.param(_extra, "TAR_MEMBER_SET", id="extra-member"),
        pytest.param(_missing, "TAR_MEMBER_SET", id="missing-member"),
        pytest.param(_reordered, "TAR_MEMBER_SET", id="reordered"),
        pytest.param(_renamed, "TAR_MEMBER_SET", id="renamed"),
        pytest.param(_retyped(tarfile.SYMTYPE, "claude"), "TAR_MEMBER_TYPE", id="symlink"),
        pytest.param(_retyped(tarfile.LNKTYPE, "x"), "TAR_MEMBER_TYPE", id="hardlink"),
        pytest.param(_retyped(tarfile.DIRTYPE), "TAR_MEMBER_TYPE", id="directory"),
        pytest.param(_retyped(tarfile.FIFOTYPE), "TAR_MEMBER_TYPE", id="fifo"),
        pytest.param(_field(0, "mode", 0o755), "TAR_MEMBER_META", id="artifact-mode"),
        pytest.param(_field(1, "uid", 1000), "TAR_MEMBER_META", id="uid"),
        pytest.param(_field(1, "gid", 1), "TAR_MEMBER_META", id="gid"),
        pytest.param(_field(0, "uname", "root"), "TAR_MEMBER_META", id="uname"),
        pytest.param(_field(1, "gname", "root"), "TAR_MEMBER_META", id="gname"),
        pytest.param(_field(0, "mtime", 1), "TAR_MEMBER_META", id="mtime"),
        pytest.param(_field(1, "linkname", "claude"), "TAR_MEMBER_META", id="regular-linkname"),
    ],
)
def test_member_mutation_is_refused_with_its_own_code(
    built: Built,
    monkeypatch: pytest.MonkeyPatch,
    mutate: Callable[[list[Entry]], list[Entry]],
    code: str,
) -> None:
    assert install.verify_bundle(built.bundle, PROVIDER, VERSION).tar_sha256 == _row().tar_sha256
    archive = _pack(mutate(_unpack(built.archive)))
    assert archive != built.archive
    assert _refused(_approved_bundle(monkeypatch, archive)) == code


def test_pax_and_gnu_archives_are_refused(built: Built, monkeypatch: pytest.MonkeyPatch) -> None:
    entries = _unpack(built.archive)
    entries[0][0].pax_headers = {"comment": "x"}
    extended = _pack(entries, tarfile.PAX_FORMAT)
    assert extended[156:157] == b"x"
    assert _refused(_approved_bundle(monkeypatch, extended)) == "TAR_MEMBER_TYPE"
    entries[0][0].pax_headers = {}
    gnu = _pack(entries, tarfile.GNU_FORMAT)
    assert gnu[257:265] == b"ustar  \x00"
    assert _refused(_approved_bundle(monkeypatch, gnu)) == "TAR_NOT_USTAR"


def test_artifact_size_and_digest_pins_hold_inside_an_approved_tar(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    changed = bytearray(built.content)
    changed[-1] ^= 1
    archive = _artifact_archive(built, bytes(changed))
    assert _refused(_approved_bundle(monkeypatch, archive)) == "ARTIFACT_DIGEST"
    longer = _artifact_archive(built, built.content + b"\0")
    assert _refused(_approved_bundle(monkeypatch, longer)) == "ARTIFACT_SIZE"


@pytest.mark.parametrize(
    ("offset", "replacement", "code"),
    [
        pytest.param(0, b"BAD!", "ELF_HEADER", id="magic"),
        pytest.param(4, b"\x01", "ELF_HEADER", id="elf32"),
        pytest.param(5, b"\x02", "ELF_HEADER", id="big-endian"),
        pytest.param(16, b"\x01\0", "ELF_TARGET", id="relocatable"),
        pytest.param(18, b"\x3e\0", "ELF_TARGET", id="x86-64"),
        pytest.param(20, b"\x02\0\0\0", "ELF_TARGET", id="version"),
        pytest.param(52, b"\x20\0", "ELF_TARGET", id="header-size"),
    ],
)
def test_elf_header_is_read_even_for_an_approved_artifact(
    built: Built,
    monkeypatch: pytest.MonkeyPatch,
    offset: int,
    replacement: bytes,
    code: str,
) -> None:
    content = bytearray(built.content)
    content[offset : offset + len(replacement)] = replacement
    archive = _artifact_archive(built, bytes(content))
    digest = hashlib.sha256(content).hexdigest()
    assert _refused(_approved_bundle(monkeypatch, archive, artifact_sha256=digest)) == code


def _canonical(data: dict[str, object]) -> bytes:
    return builder._canonical(data)


def _edited(key: str, value: object) -> Callable[[dict[str, object]], bytes]:
    def mutate(data: dict[str, object]) -> bytes:
        assert key in data
        data[key] = value
        return _canonical(data)

    return mutate


def _removed(data: dict[str, object]) -> bytes:
    del data["candidate_installed_tree_sha256"]
    return _canonical(data)


def _literal(raw: bytes) -> Callable[[dict[str, object]], bytes]:
    def mutate(_data: dict[str, object]) -> bytes:
        return raw

    return mutate


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        pytest.param(_literal(b"{"), "MANIFEST_INVALID", id="not-json"),
        pytest.param(_literal(b""), "MANIFEST_INVALID", id="empty"),
        pytest.param(_literal(b"[]\n"), "MANIFEST_INVALID", id="array"),
        pytest.param(_literal(b'{"format":1,"format":1}'), "MANIFEST_INVALID", id="duplicate"),
        pytest.param(_literal(b'{"version":NaN}'), "MANIFEST_INVALID", id="constant"),
        pytest.param(_literal(b'{"artifact_bytes":128.0}'), "MANIFEST_INVALID", id="float"),
        pytest.param(_literal(b'{"version":"\xc3\xa9"}'), "MANIFEST_INVALID", id="non-ascii"),
        pytest.param(
            _literal(b'{"pad":"' + b"x" * (64 * 1024) + b'"}'), "MANIFEST_INVALID", id="oversized"
        ),
        pytest.param(_edited("format", "trader.cli-bundle.v2"), "MANIFEST_BINDING", id="format"),
        pytest.param(_edited("provider", "agy_cli"), "MANIFEST_BINDING", id="provider"),
        pytest.param(_edited("version", "2.1.293"), "MANIFEST_BINDING", id="version"),
        pytest.param(_edited("artifact_path", "artifact/x"), "MANIFEST_BINDING", id="path"),
        pytest.param(_edited("artifact_bytes", 129), "MANIFEST_BINDING", id="bytes"),
        pytest.param(_edited("artifact_bytes", value=True), "MANIFEST_BINDING", id="bytes-bool"),
        pytest.param(_edited("artifact_sha256", ZERO_DIGEST), "MANIFEST_BINDING", id="sha"),
        pytest.param(_edited("installed_tree_format", "x"), "MANIFEST_BINDING", id="tree-format"),
        pytest.param(
            _edited("candidate_installed_tree_sha256", ZERO_DIGEST),
            "MANIFEST_BINDING",
            id="tree-pin",
        ),
        pytest.param(_removed, "MANIFEST_BINDING", id="tree-pin-removed"),
    ],
)
def test_manifest_mutation_is_refused_with_its_own_code(
    built: Built,
    monkeypatch: pytest.MonkeyPatch,
    mutate: Callable[[dict[str, object]], bytes],
    code: str,
) -> None:
    original = _unpack(built.archive)[1][1]
    data = json.loads(original)
    assert type(data) is dict
    assert _canonical(data) == original
    raw = mutate(data)
    assert raw != original
    assert _refused(_approved_bundle(monkeypatch, _manifest_archive(built, raw))) == code


def test_refusals_carry_no_bundle_data(built: Built, monkeypatch: pytest.MonkeyPatch) -> None:
    data = json.loads(_unpack(built.archive)[1][1])
    data["version"] = "secret-marker-7f3a"
    archive = _manifest_archive(built, _canonical(data))
    with pytest.raises(install.CliInstallError) as caught:
        install.verify_bundle(_approved_bundle(monkeypatch, archive), PROVIDER, VERSION)
    assert caught.value.code == "MANIFEST_BINDING"
    assert "secret" not in repr(caught.value)
    assert "secret" not in str(caught.value)
    assert caught.value.__cause__ is None


def test_installer_measures_with_the_protected_policy_sibling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The installer's measurement owner is the protected sibling module, not a copy.
    assert vars(install)["policy"] is policy
    assert vars(install)["helper"] is helper
    row = install._APPROVED[(PROVIDER, VERSION)]
    pin = row.installed_tree_sha256
    measured: list[Path] = []
    answers: list[object] = [pin, ZERO_DIGEST, helper.HelperError("CLI tree entry refused")]

    def tree_sha256(root: Path) -> str:
        measured.append(root)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        assert type(answer) is str
        return answer

    monkeypatch.setattr(policy, "tree_sha256", tree_sha256)
    target = tmp_path / "tree"
    assert install._measure(target, row, code="INSTALL_TREE_DIGEST") == pin
    for _ in range(2):
        with pytest.raises(install.CliInstallError, match=r"^INSTALL_TARGET_DIFFERS$"):
            install._measure(target, row, code="INSTALL_TARGET_DIFFERS")
    assert measured == [target, target, target]
    answers.extend([pin, ZERO_DIGEST, helper.HelperError("CLI tree is mutable or foreign-owned")])
    target.mkdir()
    assert install._listed(tmp_path / "absent", row) == ("ABSENT", None)
    assert install._listed(target, row) == ("INSTALLED", pin)
    assert install._listed(target, row) == ("DIFFERS", ZERO_DIGEST)
    assert install._listed(target, row) == ("REFUSED", None)
    assert measured == [target] * 6


def test_install_rechecks_the_verified_bundle_before_any_effect(
    built: Built, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verified = install.verify_bundle(built.bundle, PROVIDER, VERSION)
    bin_root = tmp_path / "bin"
    monkeypatch.setattr(install, "_BIN_ROOT", bin_root)
    changed = bytearray(verified.artifact)
    changed[-1] ^= 1
    forged = [
        dataclasses.replace(verified, artifact=bytes(changed)),
        dataclasses.replace(verified, artifact=verified.artifact + b"\0"),
        dataclasses.replace(verified, tar_sha256=ZERO_DIGEST),
        dataclasses.replace(verified, version="2.1.293"),
        dataclasses.replace(verified, provider="agy_cli"),
        cast("install.VerifiedBundle", built),
    ]
    for candidate in forged:
        with pytest.raises(install.CliInstallError, match=r"^INSTALL_INPUT$"):
            install.install_tree(candidate)
    assert not bin_root.exists()


def _recorder(
    calls: list[str], name: str, original: Callable[..., object]
) -> Callable[..., object]:
    def record(*args: object, **kwargs: object) -> object:
        calls.append(name)
        return original(*args, **kwargs)

    return record


def test_install_refuses_nonroot_before_any_filesystem_effect(built: Built, tmp_path: Path) -> None:
    assert os.geteuid() == 1000
    verified = install.verify_bundle(built.bundle, PROVIDER, VERSION)
    bin_root = tmp_path / "bin"
    before = sorted(path.name for path in tmp_path.iterdir())
    calls: list[str] = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(install, "_BIN_ROOT", bin_root)
        for name in _EFFECTS:
            patch.setattr(os, name, _recorder(calls, name, getattr(os, name)))
        patch.setattr(fcntl, "flock", _recorder(calls, "flock", fcntl.flock))
        with pytest.raises(install.CliInstallError, match=r"^INSTALL_NOT_ROOT$") as caught:
            install.install_tree(verified)
    assert calls == []
    assert caught.value.residue == ()
    assert sorted(path.name for path in tmp_path.iterdir()) == before
    assert not bin_root.exists()


def test_publication_never_replaces_an_existing_name(tmp_path: Path) -> None:
    (tmp_path / "staged").mkdir()
    (tmp_path / "staged/kept").write_bytes(b"staged")
    (tmp_path / "existing").mkdir()
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        # A plain rename(2) would silently replace this EMPTY directory.
        with pytest.raises(install.CliInstallError, match=r"^INSTALL_TARGET_RACE$"):
            install._rename_new(directory, "staged", "existing")
        assert list((tmp_path / "existing").iterdir()) == []
        assert (tmp_path / "staged/kept").read_bytes() == b"staged"
        install._rename_new(directory, "staged", "published")
    finally:
        os.close(directory)
    assert (tmp_path / "published/kept").read_bytes() == b"staged"
    assert not (tmp_path / "staged").exists()


def _record(directory: int, name: str, path: Path, *, is_directory: bool) -> install._Created:
    details = path.lstat()
    return install._Created(
        directory, name, details.st_dev, details.st_ino, is_directory=is_directory
    )


def test_cleanup_removes_only_recorded_inodes(tmp_path: Path) -> None:
    stage = tmp_path / "stage"
    stage.mkdir()
    (tmp_path / "unrecorded").write_bytes(b"unrecorded")
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    child = os.open(stage, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        created = [_record(parent, "stage", stage, is_directory=True)]
        for name in ("kept", "replaced"):
            (stage / name).write_bytes(b"recorded")
            created.append(_record(child, name, stage / name, is_directory=False))
        (stage / "foreign").write_bytes(b"foreign")
        (stage / "foreign").replace(stage / "replaced")
        # Newest first: the replaced name is not this run's inode, so neither it nor the
        # now non-empty stage is removed; both are reported as residue.
        assert install._cleanup(created) == ("replaced", "stage")
    finally:
        os.close(child)
        os.close(parent)
    assert sorted(path.name for path in stage.iterdir()) == ["replaced"]
    assert (stage / "replaced").read_bytes() == b"foreign"
    assert (tmp_path / "unrecorded").read_bytes() == b"unrecorded"


@pytest.mark.parametrize("relative", [False, True])
def test_listing_refuses_an_unprotected_bin_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    relative: bool,
) -> None:
    bin_root = tmp_path / "bin"
    bin_root.mkdir()
    bin_root.chmod(0o755)
    monkeypatch.setattr(install, "_BIN_ROOT", Path("data/bin") if relative else bin_root)
    with pytest.raises(install.CliInstallError, match=r"^LIST_PARENT$"):
        install.list_installed()
    assert install.main(["list"]) == 1
    assert json.loads(capsys.readouterr().out) == {"reason": "LIST_PARENT", "status": "REFUSED"}
    assert list(bin_root.iterdir()) == []


def test_root_handoff_and_invocation_point_are_held(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(install.CliInstallHeldError) as caught:
        install.install_from_handoff()
    assert caught.value.code == str(caught.value) == install.HELD_CODE
    assert install.HELD_CODE == "CLI_INSTALL_HANDOFF_HELD"
    assert caught.value.residue == ()
    assert install.main(["install"]) == 1
    output = capsys.readouterr().out
    assert json.loads(output) == {"reason": "CLI_INSTALL_HANDOFF_HELD", "status": "REFUSED"}
    # No bundle path, mount or socket is accepted at this seam.
    with pytest.raises(SystemExit) as exited:
        install.main(["install", "/run/trader-cli/bundle.tar.gz"])
    assert exited.value.code == 2


def test_production_row_binds_builder_pins_report_and_decider_profile() -> None:
    assert set(install._APPROVED) == {(PROVIDER, VERSION)}
    row = install._APPROVED[(PROVIDER, VERSION)]
    assert builder.APPROVED_VERSION == VERSION
    assert row.artifact_bytes == builder.APPROVED_BYTES == 250_798_072
    assert row.artifact_sha256 == builder.APPROVED_SHA256
    assert row.artifact_member == builder.ARTIFACT_MEMBER
    assert install.MANIFEST_MEMBER == builder.MANIFEST_MEMBER
    assert install.BUNDLE_FORMAT == builder.BUNDLE_FORMAT
    assert install.TREE_FORMAT == builder.INSTALLED_TREE_FORMAT
    assert install.GZIP_HEADER == verifier.GZIP_HEADER
    # docs/evidence/phase-7/report.md round 2: two byte-identical real builds.
    assert row.tar_bytes == 250_808_320
    assert row.tar_sha256 == "ba65b816a32aa7538de48768295524650b886cb50a55d8c74c52438d0285d576"
    assert (
        row.installed_tree_sha256
        == "4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238"
    )
    # The installed-tree pin is the brain.cli.tree.v1 digest of the pinned artifact rows.
    rows = [
        ["bin", "dir", 0o755, 0, None],
        ["bin/" + row.binary_name, "file", 0o555, row.artifact_bytes, row.artifact_sha256],
    ]
    encoded = json.dumps([install.TREE_FORMAT, rows], ensure_ascii=True, separators=(",", ":"))
    assert hashlib.sha256(encoded.encode("ascii")).hexdigest() == row.installed_tree_sha256
    # The SAFE_BOX decider row the brain starts from names this exact installed binary.
    table = Path(__file__).resolve().parents[3] / "src/trader_safebox/attestd/data/deciders.toml"
    rows_by_provider = tomllib.loads(table.read_text(encoding="utf-8"))["profiles"]
    profiles = [profile for profile in rows_by_provider if profile["provider"] == PROVIDER]
    assert len(profiles) == 1
    assert profiles[0]["version"] == VERSION
    expected = PurePosixPath(str(install._BIN_ROOT)) / PROVIDER / VERSION / "bin"
    assert PurePosixPath(profiles[0]["binary"]) == expected / row.binary_name


# Every closed code and the control that turns it RED when its guard is removed. Codes
# whose control needs actual root run in the native mode below (UNRUN on uid-1000 legs).
_CONTROLS = {
    "BUNDLE_INPUT": "test_request_and_input_types_are_closed",
    "BUNDLE_NOT_APPROVED": "test_request_and_input_types_are_closed",
    "BUNDLE_SIZE": "test_bundle_bound_follows_the_pinned_tar_size",
    "GZIP_ENVELOPE": "test_gzip_header_is_the_fixed_builder_envelope",
    "GZIP_INVALID": "test_gzip_is_one_complete_member",
    "GZIP_TRUNCATED": "test_gzip_is_one_complete_member",
    "GZIP_SECOND_MEMBER": "test_gzip_is_one_complete_member",
    "GZIP_TRAILING_BYTES": "test_gzip_is_one_complete_member",
    "TAR_SIZE": "test_decompression_is_bounded_by_the_pinned_tar_size",
    "TAR_DIGEST": "test_unapproved_tar_is_refused_before_any_parse",
    "TAR_TRUNCATED": "test_tar_blocks_and_end_of_archive_are_strict",
    "TAR_HEADER": "test_tar_blocks_and_end_of_archive_are_strict",
    "TAR_TRAILING_DATA": "test_tar_blocks_and_end_of_archive_are_strict",
    "TAR_NOT_USTAR": "test_pax_and_gnu_archives_are_refused",
    "TAR_MEMBER_TYPE": "test_member_mutation_is_refused_with_its_own_code",
    "TAR_MEMBER_META": "test_member_mutation_is_refused_with_its_own_code",
    "TAR_MEMBER_SET": "test_member_mutation_is_refused_with_its_own_code",
    "ARTIFACT_SIZE": "test_artifact_size_and_digest_pins_hold_inside_an_approved_tar",
    "ARTIFACT_DIGEST": "test_artifact_size_and_digest_pins_hold_inside_an_approved_tar",
    "ELF_HEADER": "test_elf_header_is_read_even_for_an_approved_artifact",
    "ELF_TARGET": "test_elf_header_is_read_even_for_an_approved_artifact",
    "MANIFEST_INVALID": "test_manifest_mutation_is_refused_with_its_own_code",
    "MANIFEST_BINDING": "test_manifest_mutation_is_refused_with_its_own_code",
    "INSTALL_INPUT": "test_install_rechecks_the_verified_bundle_before_any_effect",
    "INSTALL_NOT_ROOT": "test_install_refuses_nonroot_before_any_filesystem_effect",
    "INSTALL_PARENT": "_native_parent_refusals",
    "INSTALL_BUSY": "_native_busy_and_digest",
    "INSTALL_TARGET_DIFFERS": "_native_existing_target",
    "INSTALL_TREE_DIGEST": "_native_busy_and_digest",
    "INSTALL_TARGET_RACE": "test_publication_never_replaces_an_existing_name",
    "INSTALL_IO": "_native_io_cleanup",
    "LIST_PARENT": "test_listing_refuses_an_unprotected_bin_root",
    "CLI_INSTALL_HANDOFF_HELD": "test_root_handoff_and_invocation_point_are_held",
}


def _raised_codes() -> set[str]:
    """Every literal refusal code in the module: CliInstallError arguments and code=."""
    tree = ast.parse(Path(install.__file__).read_text(encoding="utf-8"))
    codes: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if (
            isinstance(node.func, ast.Name)
            and node.func.id in {"CliInstallError", "CliInstallHeldError"}
            and node.args
        ):
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                codes.add(first.value)
            elif isinstance(first, ast.Name) and first.id == "HELD_CODE":
                codes.add(install.HELD_CODE)
        for keyword in node.keywords:
            value = keyword.value
            if keyword.arg == "code" and isinstance(value, ast.Constant):
                assert isinstance(value.value, str)
                codes.add(value.value)
    return codes


def test_refusal_codes_are_closed_and_each_has_a_named_control() -> None:
    assert _raised_codes() == install.REFUSALS
    assert set(_CONTROLS) == install.REFUSALS
    for code, control in _CONTROLS.items():
        assert callable(globals()[control]), code


def _listing_row(bin_root: Path, state: str, measured: str | None) -> dict[str, object]:
    return {
        "provider": PROVIDER,
        "version": VERSION,
        "target_root": str(bin_root / PROVIDER / VERSION),
        "state": state,
        "installed_tree_sha256": measured,
    }


def _assert_root_directory(path: Path, mode: int) -> None:
    """Measured precondition: a real root-owned directory with exactly this mode."""
    details = path.lstat()
    assert stat.S_ISDIR(details.st_mode), path
    assert (details.st_uid, stat.S_IMODE(details.st_mode)) == (0, mode), path


def _native_exact_parent_mode(bin_root: Path, verified: install.VerifiedBundle) -> list[str]:
    """0711 is an admitted ANCESTOR mode (and the policy's _root_parents admits it), never a
    parent mode: /data/bin and /data/bin/<provider> must be exactly 0755 (_PARENT_MODES)."""
    provider = bin_root / PROVIDER
    bin_root.chmod(0o711)
    _assert_root_directory(bin_root, 0o711)
    unchanged = bin_root.lstat().st_mtime_ns
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_PARENT$") as caught:
        install.install_tree(verified)
    assert caught.value.residue == ()
    with pytest.raises(install.CliInstallError, match=r"^LIST_PARENT$"):
        install.list_installed()
    # Zero effects: nothing was created, not even created and removed again.
    assert list(bin_root.iterdir()) == []
    assert bin_root.lstat().st_mtime_ns == unchanged
    bin_root.chmod(0o755)
    provider.mkdir()
    provider.chmod(0o711)
    _assert_root_directory(provider, 0o711)
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_PARENT$") as caught:
        install.install_tree(verified)
    assert caught.value.residue == ()
    _assert_root_directory(provider, 0o711)
    assert list(provider.iterdir()) == []
    provider.rmdir()
    assert list(bin_root.iterdir()) == []
    return [
        "actual_bin_root_0711_refused_for_install_and_list",
        "actual_provider_directory_0711_refused",
    ]


def _native_parent_refusals(
    root: Path, bin_root: Path, verified: install.VerifiedBundle, patch: pytest.MonkeyPatch
) -> list[str]:
    provider = bin_root / PROVIDER
    controls = _native_exact_parent_mode(bin_root, verified)
    bin_root.chmod(0o775)
    _assert_root_directory(bin_root, 0o775)
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_PARENT$"):
        install.install_tree(verified)
    bin_root.chmod(0o755)
    assert list(bin_root.iterdir()) == []
    link = root / "bin-link"
    link.symlink_to(bin_root)
    patch.setattr(install, "_BIN_ROOT", link)
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_PARENT$"):
        install.install_tree(verified)
    with pytest.raises(install.CliInstallError, match=r"^LIST_PARENT$"):
        install.list_installed()
    patch.setattr(install, "_BIN_ROOT", root / "absent")
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_PARENT$"):
        install.install_tree(verified)
    assert not (root / "absent").exists()
    patch.setattr(install, "_BIN_ROOT", bin_root)
    link.unlink()
    provider.mkdir()
    provider.chmod(0o755)
    os.chown(provider, 1101, 1101)
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_PARENT$"):
        install.install_tree(verified)
    assert list(provider.iterdir()) == []
    provider.rmdir()
    elsewhere = root / "elsewhere"
    elsewhere.mkdir()
    elsewhere.chmod(0o755)
    provider.symlink_to(elsewhere)
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_PARENT$"):
        install.install_tree(verified)
    assert list(elsewhere.iterdir()) == []
    provider.unlink()
    elsewhere.rmdir()
    assert list(bin_root.iterdir()) == []
    return [
        *controls,
        "actual_bin_root_0775_refused",
        "actual_bin_root_symlink_refused_for_install_and_list",
        "actual_bin_root_missing_refused",
        "actual_provider_directory_foreign_owner_refused",
        "actual_provider_directory_symlink_refused",
    ]


def _native_install_and_measure(
    bin_root: Path, verified: install.VerifiedBundle, built: Built
) -> list[str]:
    provider = bin_root / PROVIDER
    target = provider / VERSION
    binary = target / "bin/claude"
    pin = _row().installed_tree_sha256
    assert pin == built.report["candidate_installed_tree_sha256"]
    assert install.list_installed()["rows"] == [_listing_row(bin_root, "ABSENT", None)]
    report = install.install_tree(verified)
    assert report == {
        "status": "CLI_TREE_INSTALLED",
        "provider": PROVIDER,
        "version": VERSION,
        "target_root": str(target),
        "tar_sha256": built.report["tar_sha256"],
        "installed_tree_format": "brain.cli.tree.v1",
        "installed_tree_sha256": pin,
        "installed_tree_measured": True,
        "activated": False,
        "executed": False,
    }
    assert policy.tree_sha256(target) == pin
    for path, mode in ((provider, 0o755), (target, 0o755), (target / "bin", 0o755)):
        details = path.lstat()
        assert stat.S_ISDIR(details.st_mode), path
        assert (details.st_uid, details.st_gid, stat.S_IMODE(details.st_mode)) == (0, 0, mode)
    details = binary.lstat()
    assert stat.S_ISREG(details.st_mode)
    assert (details.st_uid, details.st_gid, stat.S_IMODE(details.st_mode)) == (0, 0, 0o555)
    assert details.st_nlink == 1
    assert binary.read_bytes() == built.content
    assert [path.name for path in provider.iterdir()] == [VERSION]
    assert [path.name for path in target.iterdir()] == ["bin"]
    assert [path.name for path in (target / "bin").iterdir()] == ["claude"]
    assert install.list_installed() == {
        "format": "brain.cli.list.v1",
        "rows": [_listing_row(bin_root, "INSTALLED", pin)],
    }
    return [
        "actual_root_install_positive",
        "actual_installed_modes_owners_single_link",
        "actual_tree_sha256_equals_builder_candidate_pin",
        "actual_no_staging_residue",
        "actual_listing_absent_then_installed",
    ]


def _native_existing_target(bin_root: Path, verified: install.VerifiedBundle) -> list[str]:
    provider = bin_root / PROVIDER
    target = provider / VERSION
    binary = target / "bin/claude"
    pin = _row().installed_tree_sha256
    inodes = [path.lstat().st_ino for path in (target, target / "bin", binary)]
    again = install.install_tree(verified)
    assert again["status"] == "CLI_TREE_ALREADY_INSTALLED"
    assert again["installed_tree_sha256"] == pin
    assert [path.lstat().st_ino for path in (target, target / "bin", binary)] == inodes
    binary.chmod(0o755)
    with binary.open("ab") as stream:
        stream.write(b"\0")
    binary.chmod(0o555)
    tampered = binary.read_bytes()
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_TARGET_DIFFERS$") as caught:
        install.install_tree(verified)
    assert caught.value.residue == ()
    assert binary.read_bytes() == tampered
    assert binary.lstat().st_ino == inodes[2]
    measured = policy.tree_sha256(target)
    assert measured != pin
    assert install.list_installed()["rows"] == [_listing_row(bin_root, "DIFFERS", measured)]
    os.chown(binary, 1101, 1101)
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_TARGET_DIFFERS$"):
        install.install_tree(verified)
    assert install.list_installed()["rows"] == [_listing_row(bin_root, "REFUSED", None)]
    assert [path.name for path in provider.iterdir()] == [VERSION]
    shutil.rmtree(target)
    return [
        "actual_rerun_equal_digest_idempotent_same_inodes",
        "actual_changed_target_never_overwritten",
        "actual_foreign_owned_target_never_overwritten",
        "actual_listing_differs_and_refused",
    ]


def _native_busy_and_digest(bin_root: Path, verified: install.VerifiedBundle) -> list[str]:
    provider = bin_root / PROVIDER
    assert list(provider.iterdir()) == []
    holder = os.open(bin_root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(install.CliInstallError, match=r"^INSTALL_BUSY$"):
            install.install_tree(verified)
    finally:
        os.close(holder)
    assert list(provider.iterdir()) == []
    with pytest.MonkeyPatch.context() as inner:
        _set_row(inner, installed_tree_sha256=ZERO_DIGEST)
        with pytest.raises(install.CliInstallError, match=r"^INSTALL_TREE_DIGEST$") as caught:
            install.install_tree(verified)
    assert caught.value.residue == ()
    assert list(provider.iterdir()) == []
    original = policy.tree_sha256

    def after_publish(path: Path) -> str:
        measured = original(path)
        return measured if path.name.startswith(".staging-") else ZERO_DIGEST

    with pytest.MonkeyPatch.context() as inner:
        inner.setattr(policy, "tree_sha256", after_publish)
        with pytest.raises(install.CliInstallError, match=r"^INSTALL_TREE_DIGEST$") as caught:
            install.install_tree(verified)
    # The published tree was this run's recorded inodes: all of it is removed.
    assert caught.value.residue == ()
    assert list(provider.iterdir()) == []
    return [
        "actual_concurrent_installer_busy_without_effect",
        "actual_staged_digest_mismatch_cleans_staging",
        "actual_published_digest_mismatch_removes_only_recorded_tree",
    ]


def _native_race(bin_root: Path, verified: install.VerifiedBundle) -> list[str]:
    provider = bin_root / PROVIDER
    original = policy.tree_sha256

    def plant(path: Path) -> str:
        measured = original(path)
        if path.name.startswith(".staging-"):
            (path.parent / VERSION).mkdir(mode=0o755)
        return measured

    with pytest.MonkeyPatch.context() as inner:
        inner.setattr(policy, "tree_sha256", plant)
        with pytest.raises(install.CliInstallError, match=r"^INSTALL_TARGET_RACE$") as caught:
            install.install_tree(verified)
    assert caught.value.residue == ()
    planted = provider / VERSION
    assert planted.is_dir()
    assert not planted.is_symlink()
    assert list(planted.iterdir()) == []
    assert [path.name for path in provider.iterdir()] == [VERSION]
    planted.rmdir()
    return ["actual_planted_empty_target_never_replaced"]


def _native_io_cleanup(bin_root: Path, verified: install.VerifiedBundle) -> list[str]:
    provider = bin_root / PROVIDER
    provider.rmdir()

    def failing_write(_descriptor: int, _data: bytes) -> None:
        raise OSError(errno.ENOSPC, "synthetic write failure")

    with pytest.MonkeyPatch.context() as inner:
        inner.setattr(install, "_write_all", failing_write)
        with pytest.raises(install.CliInstallError, match=r"^INSTALL_IO$") as caught:
            install.install_tree(verified)
    # The provider directory this run created is a recorded name too.
    assert caught.value.residue == ()
    assert list(bin_root.iterdir()) == []
    provider.mkdir()
    provider.chmod(0o755)

    def replace_then_fail(descriptor: int, _data: bytes) -> None:
        staged = Path(f"/proc/self/fd/{descriptor}").readlink()
        foreign = staged.with_name("foreign")
        foreign.write_bytes(b"foreign")
        foreign.replace(staged)
        raise OSError(errno.EIO, "synthetic failure after replacement")

    with pytest.MonkeyPatch.context() as inner:
        inner.setattr(install, "_write_all", replace_then_fail)
        with pytest.raises(install.CliInstallError, match=r"^INSTALL_IO$") as caught:
            install.install_tree(verified)
    residue = caught.value.residue
    assert residue[:2] == ("claude", "bin")
    assert len(residue) == 3
    assert residue[2].startswith(".staging-" + VERSION + "-")
    stage = provider / residue[2]
    assert (stage / "bin/claude").read_bytes() == b"foreign"
    shutil.rmtree(stage)
    assert list(provider.iterdir()) == []
    return [
        "actual_io_failure_removes_every_recorded_name_including_created_provider",
        "actual_replaced_name_never_removed_and_reported_as_residue",
    ]


def _native_reinstall(bin_root: Path, verified: install.VerifiedBundle) -> list[str]:
    pin = _row().installed_tree_sha256
    report = install.install_tree(verified)
    assert report["status"] == "CLI_TREE_INSTALLED"
    assert report["installed_tree_sha256"] == pin
    assert install.list_installed()["rows"] == [_listing_row(bin_root, "INSTALLED", pin)]
    return ["actual_clean_reinstall_after_refusals"]


def _native_cli_install_main() -> None:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise RuntimeError("ROOT_NATIVE_INFRA: actual Linux root required")
    root = Path(tempfile.mkdtemp(prefix="brain-cli-install-fixture-", dir="/run"))
    root.chmod(0o755)
    try:
        inputs = root / "inputs"
        inputs.mkdir(mode=0o700)
        bin_root = root / "bin"
        bin_root.mkdir(mode=0o755)
        bin_root.chmod(0o755)
        with pytest.MonkeyPatch.context() as patch:
            built = _build(inputs, patch)
            patch.setattr(install, "_BIN_ROOT", bin_root)
            verified = install.verify_bundle(built.bundle, PROVIDER, VERSION)
            controls = _native_parent_refusals(root, bin_root, verified, patch)
            controls += _native_install_and_measure(bin_root, verified, built)
            controls += _native_existing_target(bin_root, verified)
            controls += _native_busy_and_digest(bin_root, verified)
            controls += _native_race(bin_root, verified)
            controls += _native_io_cleanup(bin_root, verified)
            controls += _native_reinstall(bin_root, verified)
        print(  # noqa: T201 - explicit supplemental native report.
            json.dumps(
                {
                    "status": "ROOT_CLI_INSTALL_FIXTURE_PASS",
                    "controls": controls,
                    "production_release_accepted": False,
                    "tree_pin_published": False,
                    "activated": False,
                    "executed": False,
                }
            )
        )
    finally:
        shutil.rmtree(root)


if __name__ == "__main__":
    if sys.argv[1:] != ["--root-native-cli-install"]:
        raise RuntimeError("explicit --root-native-cli-install fixture mode required")
    _native_cli_install_main()
