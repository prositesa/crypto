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

The deploy intake the root reader consumes is written by the real r4c producer
(deploy/router/trader_release.py ``Receiver.cli_install``), so this module needs the r4c
trader_release hunk applied before it; the intake constants are bound to that producer.
"""

from __future__ import annotations

import ast
import contextlib
import dataclasses
import errno
import fcntl
import gzip
import hashlib
import inspect
import io
import json
import os
import shutil
import signal
import stat
import struct
import sys
import tarfile
import tempfile
import textwrap
import tomllib
import zlib
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, NamedTuple, cast

import pytest
from deploy.router import brain_cli_install as install
from deploy.router import brain_root_policy as policy
from deploy.router import brain_spawn_helper as helper
from deploy.router import trader_release as release
from scripts.deploy import build_claude_bundle as builder
from scripts.deploy import verify_claude_bundle as verifier
from tests.unit.deploy import test_brain_cli_install_ollama as ollama_controls

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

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
# Native watchdog only: a planted FIFO that blocked the root reader's open would otherwise
# hang the run instead of failing its control.
_FIFO_WATCHDOG_SECONDS = 10.0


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


def test_intake_job_hashes_approved_artifact_once(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Count verification hashes separately from the retained installed-tree measurements.
    # Mutant: restore the old install_tree artifact re-hash; this count becomes two.
    hash_bytes = hashlib.sha256
    artifact_hashes: list[bytes] = []
    installed: list[install.VerifiedBundle] = []

    def digest(data: bytes = b"") -> Any:
        if data == built.content:
            artifact_hashes.append(data)
        return hash_bytes(data)

    def publish(
        _root: int,
        verified: install.VerifiedBundle,
        row: install.ApprovedBundle,
        _state: install._Run,
    ) -> tuple[str, str]:
        installed.append(verified)
        return "CLI_TREE_INSTALLED", row.installed_tree_sha256

    def retire(_descriptors: object, *, original: BaseException | None) -> None:
        assert original is None

    monkeypatch.setattr(hashlib, "sha256", digest)
    monkeypatch.setattr(install, "_root", lambda: None)
    monkeypatch.setattr(install, "_read_intake", lambda _provider, _version, _row: built.bundle)
    monkeypatch.setattr(install, "_directory", lambda _path, *, code: 31 if code else 0)
    monkeypatch.setattr(install, "_lock", lambda _descriptor: None)
    monkeypatch.setattr(install, "_publish", publish)
    monkeypatch.setattr(install, "_close_all", retire)
    report = install.install_from_intake(PROVIDER, VERSION)
    assert artifact_hashes == [built.content]
    assert len(installed) == 1
    assert installed[0].artifact == built.content
    assert installed[0].tar_sha256 == built.report["tar_sha256"]
    assert report["status"] == "CLI_TREE_INSTALLED"
    assert report["installed_tree_sha256"] == built.report["candidate_installed_tree_sha256"]


def test_intake_job_refuses_changed_bundle_before_installation(
    built: Built, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = bytearray(built.content)
    content[-1] ^= 1
    changed = builder._gzip(_artifact_archive(built, bytes(content)))
    assert changed != built.bundle
    bin_root = tmp_path / "bin"
    calls: list[str] = []
    monkeypatch.setattr(install, "_root", lambda: None)
    monkeypatch.setattr(install, "_BIN_ROOT", bin_root)
    monkeypatch.setattr(install, "_read_intake", lambda _provider, _version, _row: changed)
    for name in _EFFECTS:
        monkeypatch.setattr(os, name, _recorder(calls, name, getattr(os, name)))
    # Mutant: remove the tar hash comparison; the later artifact failure has another code.
    with pytest.raises(install.CliInstallError) as caught:
        install.install_from_intake(PROVIDER, VERSION)
    assert caught.value.code == "TAR_DIGEST"
    assert caught.value.args == ("TAR_DIGEST",)
    assert calls == []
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


class _Cancelled(BaseException):
    """A non-Exception cancellation witness whose identity must survive cleanup."""


def _cleanup_debt(error: BaseException) -> list[str]:
    notes = getattr(error, "__notes__", [])
    records = [note for note in notes if note.startswith("CLI_INSTALL_CLEANUP_RESIDUE:")]
    if not records:
        return []
    assert len(records) == 1
    debt = json.loads(records[0].partition(":")[2])
    assert type(debt) is list
    assert all(type(name) is str for name in debt)
    return cast("list[str]", debt)


def test_close_all_preserves_original_and_attempts_every_fd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    descriptors = [os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY) for _ in range(3)]
    closed: list[int] = []
    original = os.close
    failure = _Cancelled("original cancellation")

    def close(descriptor: int) -> None:
        original(descriptor)
        closed.append(descriptor)
        if descriptor == descriptors[0]:
            raise OSError(errno.EIO, "synthetic close failure after close")

    with monkeypatch.context() as patch:
        patch.setattr(os, "close", close)
        install._close_all(descriptors, original=failure)
    assert closed == descriptors
    assert failure.__notes__ == ["CLI_INSTALL_CLOSE_FAILED"]
    for descriptor in descriptors:
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)


def test_close_all_refuses_success_after_close_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    descriptor = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    original = os.close

    def close(value: int) -> None:
        original(value)
        raise OSError(errno.EIO, "synthetic close failure after close")

    with monkeypatch.context() as patch:
        patch.setattr(os, "close", close)
        with pytest.raises(install.CliInstallError) as caught:
            install._close_all((descriptor,))
    assert caught.value.code == "INSTALL_IO"
    assert caught.value.args == ("INSTALL_IO",)
    assert caught.value.__notes__ == ["CLI_INSTALL_CLOSE_FAILED"]
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(descriptor)


@pytest.mark.parametrize("succeed", [False, True])
def test_read_intake_retires_every_descriptor_after_close_failure(
    built: Built, succeed: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    closed: list[int] = []
    failure = _Cancelled("original intake failure")
    descriptors = [31, 32, 33, 34]
    details = _details(stat.S_IFDIR, 0o755)
    raw_record = _record_bytes(_record_fields(built.bundle))

    def directory(parent: int, _name: str, held: list[int]) -> int:
        following = parent + 1
        held.append(following)
        return following

    def read(_directory: int, name: str, _maximum: int) -> bytes:
        if not succeed:
            raise failure
        return raw_record if name == install.CLI_RECORD else built.bundle

    def close(descriptor: int) -> None:
        closed.append(descriptor)
        if descriptor == 34:
            raise OSError(errno.EIO, "synthetic descriptor close failure")

    with monkeypatch.context() as patch:
        patch.setattr(install, "_walk", lambda _path, *, code: 31 if code else 0)
        patch.setattr(install, "_intake_directory", directory)
        patch.setattr(install, "_intake_file", read)
        patch.setattr(os, "fstat", lambda _descriptor: details)
        patch.setattr(os, "close", close)
        with pytest.raises(install.CliInstallError if succeed else _Cancelled) as caught:
            install._read_intake(PROVIDER, VERSION, _row())
    if succeed:
        assert isinstance(caught.value, install.CliInstallError)
        assert caught.value.code == "INTAKE_IO"
    else:
        assert caught.value is failure
    assert caught.value.__notes__ == ["CLI_INSTALL_CLOSE_FAILED"]
    assert closed == list(reversed(descriptors))


def test_successful_publish_with_failed_retirement_is_not_success(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    closed: list[int] = []

    def publish(
        _root: int,
        _verified: install.VerifiedBundle,
        _row: install.ApprovedBundle,
        state: install._Run,
    ) -> tuple[str, str]:
        state.held.extend([32, 33])
        return "CLI_TREE_INSTALLED", _row.installed_tree_sha256

    def close(descriptor: int) -> None:
        closed.append(descriptor)
        if descriptor == 33:
            raise OSError(errno.EIO, "synthetic close failure")

    with monkeypatch.context() as patch:
        patch.setattr(install, "_root", lambda: None)
        patch.setattr(install, "_directory", lambda _path, *, code: 31 if code else 0)
        patch.setattr(install, "_lock", lambda _descriptor: None)
        patch.setattr(install, "_publish", publish)
        patch.setattr(os, "close", close)
        verified = install.verify_bundle(built.bundle, PROVIDER, VERSION)
        with pytest.raises(install.CliInstallError) as caught:
            install.install_tree(verified)
    assert caught.value.code == "INSTALL_IO"
    assert caught.value.args == ("INSTALL_IO",)
    assert closed == [33, 32, 31]
    # The published tree is the verified result, not a temporary name: no residue.
    assert caught.value.residue == ()
    assert _cleanup_debt(caught.value) == []
    assert caught.value.__notes__ == ["CLI_INSTALL_CLOSE_FAILED"]


@pytest.mark.parametrize("also_fail_following", [False, True])
def test_walk_retires_following_when_previous_close_fails(
    tmp_path: Path, also_fail_following: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    child = tmp_path / "child"
    child.mkdir()
    opened: list[int] = []
    closed: list[int] = []
    raw_open, raw_close = os.open, os.close

    def opening(name: str, flags: int, *, dir_fd: int | None = None) -> int:
        if name == "/":
            assert dir_fd is None
            return parent
        assert name == "child"
        assert dir_fd == parent
        descriptor = raw_open(name, flags, dir_fd=dir_fd)
        opened.append(descriptor)
        return descriptor

    def close(descriptor: int) -> None:
        raw_close(descriptor)
        closed.append(descriptor)
        if descriptor == parent or also_fail_following:
            raise OSError(errno.EIO, "synthetic close after retirement")

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", opening)
        patch.setattr(os, "close", close)
        patch.setattr(install, "_check_directory", lambda _fd, _modes, *, code: bool(code))
        with pytest.raises(install.CliInstallError) as caught:
            install._walk(Path("/child"), code="LIST_PARENT")
    assert caught.value.code == "LIST_PARENT"
    assert caught.value.args == ("LIST_PARENT",)
    assert len(opened) == 1
    assert closed == [parent, opened[0]]
    assert caught.value.__notes__ == ["CLI_INSTALL_CLOSE_FAILED"] * (
        2 if also_fail_following else 1
    )
    for descriptor in closed:
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)


def _staged(provider: Path, stage: str) -> Path:
    """This run's own staging tree as _stage builds it: stage/bin/claude."""
    (provider / stage / "bin").mkdir(parents=True)
    (provider / stage / "bin/claude").write_bytes(b"staged")
    return provider / stage


def test_cleanup_removes_only_the_own_staging_tree(tmp_path: Path) -> None:
    provider = tmp_path / "provider"
    provider.mkdir()
    (provider / VERSION).mkdir()
    (provider / "unrelated").write_bytes(b"unrelated")
    descriptor = os.open(provider, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    failure = _Cancelled("original failure")
    try:
        # Nothing staged yet (or already published): nothing to remove, no debt.
        assert install._cleanup(install._Run(provider=descriptor), "claude", failure) == ()
        # Mutant: skip the removal; the stage then stays and is reported as residue.
        _staged(provider, ".staging-own")
        state = install._Run(provider=descriptor, stage=".staging-own")
        assert install._cleanup(state, "claude", failure) == ()
        assert not (provider / ".staging-own").exists()
        # An entry this run did not create keeps the stage: visible debt, never removed.
        kept = _staged(provider, ".staging-kept")
        (kept / "foreign").write_bytes(b"foreign")
        state = install._Run(provider=descriptor, stage=".staging-kept")
        assert install._cleanup(state, "claude", failure) == (".staging-kept",)
        # A stage that is absent (published by the rename) is not debt.
        state = install._Run(provider=descriptor, stage=".staging-absent")
        assert install._cleanup(state, "claude", failure) == ()
    finally:
        os.close(descriptor)
    assert sorted(path.name for path in kept.iterdir()) == ["foreign"]
    assert (kept / "foreign").read_bytes() == b"foreign"
    assert sorted(path.name for path in provider.iterdir()) == [
        ".staging-kept",
        VERSION,
        "unrelated",
    ]
    assert (provider / "unrelated").read_bytes() == b"unrelated"
    assert not hasattr(failure, "__notes__")


def test_partial_provider_creation_is_removed_or_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual mkdir/open/rmdir of _create_provider in an ordinary-UID directory."""
    bin_root = tmp_path / "bin"
    bin_root.mkdir()
    descriptor = os.open(bin_root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    original_open = os.open
    cancellation = _Cancelled("cancelled after mkdir")

    def refuse_mkdir(_name: str, *_args: Any, **_kwargs: Any) -> None:
        raise OSError(errno.ENOSPC, "synthetic mkdir failure")

    def cancel_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if path == PROVIDER:
            raise cancellation
        return original_open(path, flags, *args, **kwargs)

    try:
        # A name another writer made before this mkdir is never this run's to remove.
        (bin_root / PROVIDER).mkdir()
        state = install._Run()
        with pytest.raises(FileExistsError):
            install._create_provider(descriptor, PROVIDER, state)
        assert state.provider_residue is None
        assert (bin_root / PROVIDER).is_dir()
        (bin_root / PROVIDER).rmdir()
        # mkdir itself fails: nothing was created and nothing is debt.
        with monkeypatch.context() as patch:
            patch.setattr(os, "mkdir", refuse_mkdir)
            with pytest.raises(OSError, match="synthetic mkdir failure"):
                install._create_provider(descriptor, PROVIDER, state)
        assert state.provider_residue is None
        assert list(bin_root.iterdir()) == []
        # Mutant: drop the rmdir; the private name made by mkdir then stays silently.
        with monkeypatch.context() as patch:
            patch.setattr(os, "open", cancel_open)
            with pytest.raises(_Cancelled) as caught:
                install._create_provider(descriptor, PROVIDER, state)
        assert caught.value is cancellation
        assert state.provider_residue is None
        assert list(bin_root.iterdir()) == []
        # A recorded provider leftover is the run's cleanup debt.
        recorded = install._Run(provider_residue=PROVIDER)
        assert install._cleanup(recorded, "claude", cancellation) == (PROVIDER,)
    finally:
        os.close(descriptor)
    assert not hasattr(cancellation, "__notes__")


@pytest.mark.parametrize("relative", [False, True])
def test_listing_refuses_an_unprotected_bin_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, relative: bool
) -> None:
    bin_root = tmp_path / "bin"
    bin_root.mkdir()
    bin_root.chmod(0o755)
    monkeypatch.setattr(install, "_BIN_ROOT", Path("data/bin") if relative else bin_root)
    with pytest.raises(install.CliInstallError, match=r"^LIST_PARENT$"):
        install.list_installed()
    assert list(bin_root.iterdir()) == []


@pytest.mark.parametrize(
    "path",
    [
        # Mutant: drop the is_absolute clause of _walk. parts[1:] is ("usr",), so the walk
        # holds /usr, which passes every check, and the listing returns an ABSENT row.
        pytest.param(Path("relative/usr"), id="relative"),
        # Mutant: drop the normpath clause. The walk descends /usr, .. (back to /) and usr,
        # every one an admitted root directory, and the listing returns an ABSENT row.
        pytest.param(Path("/usr/../usr"), id="not-normalized"),
        # Mutant: drop the OSError mapping of the component loop: FileNotFoundError escapes.
        pytest.param(Path("/nonexistent-p07-cli-root/bin"), id="missing-component"),
    ],
)
def test_bin_root_walk_refuses_open_path_shapes(
    monkeypatch: pytest.MonkeyPatch, path: Path
) -> None:
    # Measured preconditions (lesson 75): / and /usr are root directories at admitted modes
    # and the missing name is absent, so only the clause named for each row refuses it.
    for system, modes in ((Path("/"), {0o711, 0o755}), (Path("/usr"), {0o755})):
        details = system.lstat()
        assert stat.S_ISDIR(details.st_mode), system
        assert details.st_uid == 0, system
        assert stat.S_IMODE(details.st_mode) in modes, system
    assert not os.path.lexists("/nonexistent-p07-cli-root")
    monkeypatch.setattr(install, "_BIN_ROOT", path)
    with pytest.raises(install.CliInstallError, match=r"^LIST_PARENT$") as caught:
        install.list_installed()
    assert caught.value.__cause__ is None


def test_bin_root_walk_maps_an_unopenable_root(monkeypatch: pytest.MonkeyPatch) -> None:
    original = os.open
    opened: list[object] = []

    def refuse_root(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        opened.append(path)
        if path == "/":
            raise OSError(errno.EMFILE, "synthetic descriptor exhaustion")
        return original(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", refuse_root)
    # Mutant: drop the OSError mapping of os.open("/") in _walk: the raw OSError escapes.
    with pytest.raises(install.CliInstallError, match=r"^LIST_PARENT$"):
        install.list_installed()
    assert opened == ["/"]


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


class _NoCommands:
    """The deploy intake never runs a command; any call fails the test."""

    def run(self, argv: tuple[str, ...], directory: Path) -> object:
        raise AssertionError((argv, directory.name))


def test_intake_constants_equal_the_deploy_intake_producer() -> None:
    # Lesson 10: every IMAGE copy equals the r4c producer (trader_release hunk applied first).
    # Mutant: change any copied value, e.g. CLI_RECORD = "record.jsn" or _INTAKE_GROUP = 1003.
    assert install.CLI_INTAKE == release.CLI_INTAKE == "cli-intake"
    assert install.CLI_BUNDLE == release.CLI_BUNDLE
    assert install.CLI_RECORD == release.CLI_RECORD
    assert install.CLI_PENDING == release.CLI_PENDING
    assert install._CLI_FIELDS == release._CLI_FIELDS
    assert release.CLI_GZIP_HEADER == install.GZIP_HEADER
    assert str(install._RELEASES) == str(release.RELEASES) == "/data/releases"
    assert (install._INTAKE_OWNER, install._INTAKE_GROUP) == (
        release.DEPLOY_UID,
        release.RELEASE_GROUP,
    )
    # The producer's modes: Directory.write's default and Directory.create's mkdir literal.
    write = inspect.signature(release.Directory.write).parameters["mode"].default
    assert write == install._INTAKE_FILE_MODE == 0o640
    create = ast.parse(textwrap.dedent(inspect.getsource(release.Directory.create)))
    mkdirs = [
        node
        for node in ast.walk(create)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "mkdir"
    ]
    assert len(mkdirs) == 1
    mode = mkdirs[0].args[1]
    assert isinstance(mode, ast.Constant)
    assert mode.value == install._INTAKE_DIRECTORY_MODE == 0o750
    # The image entrypoint provisions /data/releases with exactly this owner and mode.
    entrypoint = Path(__file__).resolve().parents[3] / "deploy/router/entrypoint.sh"
    row = (
        f"{install._RELEASES}:{install._INTAKE_OWNER}:{install._INTAKE_GROUP}:"
        f"{install._RELEASES_MODE:o}"
    )
    assert row == "/data/releases:1003:1004:755"
    assert row in entrypoint.read_text(encoding="utf-8").split()


def _record_fields(data: bytes) -> dict[str, object]:
    """The closed r4c record for these bytes, spelled out independently of both modules."""
    return {
        "v": 1,
        "provider": PROVIDER,
        "version": VERSION,
        "bundle_sha256": hashlib.sha256(data).hexdigest(),
        "bundle_bytes": len(data),
        "state": "ROOT_INSTALL_PENDING",
    }


def _record_bytes(
    fields: object, *, sort_keys: bool = True, separators: tuple[str, str] = (",", ":")
) -> bytes:
    return (json.dumps(fields, sort_keys=sort_keys, separators=separators) + "\n").encode("ascii")


def test_deploy_producer_intake_is_accepted_by_the_root_reader(
    built: Built, tmp_path: Path
) -> None:
    # The real r4c producer writes the intake (uid 1000, its own owner and group, as the r4c
    # tests do); the root reader's pure record and binding accept exactly those bytes.
    # Mutant: _canonical_record without the trailing LF, or with the default ", "/": "
    # separators: the producer's record refuses INTAKE_RECORD. (sort_keys=False is no mutant
    # here: the parsed dict keeps the sorted order; the record test's "unsorted" row bites it.)
    path = tmp_path / "releases"
    path.mkdir(mode=0o750)
    root = release.Directory(path, os.getuid(), os.getgid())
    try:
        receiver = release.Receiver(root, _NoCommands(), None, None)
        result = receiver.cli_install(PROVIDER, VERSION, built.bundle)
    finally:
        root.close()
    assert result["intake"] == "RECEIVED"
    assert result["state"] == install.CLI_PENDING
    version = path / install.CLI_INTAKE / PROVIDER / VERSION
    assert sorted(entry.name for entry in version.iterdir()) == [
        install.CLI_BUNDLE,
        install.CLI_RECORD,
    ]
    raw = (version / install.CLI_RECORD).read_bytes()
    assert raw == _record_bytes(_record_fields(built.bundle))
    record = install._intake_record(raw, PROVIDER, VERSION, _row())
    assert record == install._IntakeRecord(
        hashlib.sha256(built.bundle).hexdigest(), len(built.bundle)
    )
    data = (version / install.CLI_BUNDLE).read_bytes()
    assert data == built.bundle
    install._intake_binding(data, record)
    assert install.verify_bundle(data, PROVIDER, VERSION).tar_sha256 == _row().tar_sha256


def _record_set(key: str, value: object) -> Callable[[dict[str, object], int], bytes]:
    def mutate(fields: dict[str, object], _bound: int) -> bytes:
        assert key in fields
        fields[key] = value
        return _record_bytes(fields)

    return mutate


def _record_dropped(fields: dict[str, object], _bound: int) -> bytes:
    del fields["state"]
    return _record_bytes(fields)


def _record_extra(fields: dict[str, object], _bound: int) -> bytes:
    return _record_bytes({**fields, "installed": "UNKNOWN"})


def _record_over_bound(fields: dict[str, object], bound: int) -> bytes:
    fields["bundle_bytes"] = bound + 1
    return _record_bytes(fields)


def _record_float_size(fields: dict[str, object], _bound: int) -> bytes:
    size = fields["bundle_bytes"]
    assert type(size) is int
    fields["bundle_bytes"] = float(size)
    return _record_bytes(fields)


def _record_names(fields: dict[str, object], _bound: int) -> bytes:
    return _record_bytes(sorted(fields))


def _record_spelled(
    *, sort_keys: bool = True, separators: tuple[str, str] = (",", ":"), end: bytes = b"\n"
) -> Callable[[dict[str, object], int], bytes]:
    def mutate(fields: dict[str, object], _bound: int) -> bytes:
        return _record_bytes(fields, sort_keys=sort_keys, separators=separators)[:-1] + end

    return mutate


def _record_raw(raw: bytes) -> Callable[[dict[str, object], int], bytes]:
    def mutate(_fields: dict[str, object], _bound: int) -> bytes:
        return raw

    return mutate


def _record_non_ascii(fields: dict[str, object], _bound: int) -> bytes:
    return _record_bytes(fields).replace(b"PENDING", b"PENDIN\xc3\x89")


@pytest.mark.parametrize(
    "mutate",
    [
        # Each row is canonical except where the row says otherwise and changes one property;
        # the comment names the single clause of _intake_record whose deletion turns it RED.
        pytest.param(_record_set("v", 2), id="v-value"),  # the v value clause
        pytest.param(_record_set("v", value=True), id="v-bool"),  # type(v) is int (True == 1)
        pytest.param(_record_set("provider", "agy_cli"), id="provider"),
        pytest.param(_record_set("version", "2.1.293"), id="version"),
        pytest.param(_record_set("state", "INSTALLED"), id="state"),
        pytest.param(_record_set("bundle_sha256", "A" * 64), id="digest-case"),  # fullmatch
        pytest.param(_record_set("bundle_sha256", "0" * 63), id="digest-short"),  # fullmatch
        # type(digest) is str: without it fullmatch(7) raises a raw TypeError.
        pytest.param(_record_set("bundle_sha256", 7), id="digest-int"),
        pytest.param(_record_float_size, id="bytes-float"),  # type(size) is int
        pytest.param(_record_set("bundle_bytes", 10), id="bytes-header-only"),  # lower bound
        pytest.param(_record_over_bound, id="bytes-over-bound"),  # upper bound
        pytest.param(_record_extra, id="extra-field"),  # set(data) == _CLI_FIELDS
        # Without the field-set clause the missing key raises a raw KeyError.
        pytest.param(_record_dropped, id="missing-field"),
        # type(data) is dict: a list of the six names has the same set; data[...] TypeError.
        pytest.param(_record_names, id="array-of-names"),
        pytest.param(_record_spelled(separators=(", ", ": ")), id="spaced"),  # canonical
        pytest.param(_record_spelled(sort_keys=False), id="unsorted"),  # canonical bytes
        pytest.param(_record_spelled(end=b""), id="no-final-lf"),  # canonical bytes
        pytest.param(_record_spelled(end=b"\r\n"), id="crlf"),  # canonical bytes
        # The ValueError mapping (UnicodeDecodeError and JSONDecodeError are ValueErrors).
        pytest.param(_record_non_ascii, id="non-ascii"),
        pytest.param(_record_raw(b"{\n"), id="not-json"),
        # RecursionError mapping: the recursive C scanner's guard raises it far below this
        # depth (UNMEASURED-PENDING-LINUX; without it the row is still refused as a list).
        pytest.param(_record_raw(b"[" * 200_000), id="deep-nesting"),
    ],
)
def test_intake_record_is_closed_canonical_and_bound_to_the_request(
    built: Built, mutate: Callable[[dict[str, object], int], bytes]
) -> None:
    fields = _record_fields(built.bundle)
    bound = len(built.archive) + len(built.archive) // 512 + 1024 * 1024
    assert install._bundle_bound(_row()) == bound
    canonical = _record_bytes(fields)
    expected = install._IntakeRecord(hashlib.sha256(built.bundle).hexdigest(), len(built.bundle))
    assert install._intake_record(canonical, PROVIDER, VERSION, _row()) == expected
    raw = mutate(dict(fields), bound)
    assert raw != canonical
    with pytest.raises(install.CliInstallError, match=r"^INTAKE_RECORD$") as caught:
        install._intake_record(raw, PROVIDER, VERSION, _row())
    assert caught.value.__cause__ is None


def test_intake_binding_refuses_other_bytes(built: Built) -> None:
    record = install._IntakeRecord(hashlib.sha256(built.bundle).hexdigest(), len(built.bundle))
    install._intake_binding(built.bundle, record)
    flipped = bytearray(built.bundle)
    flipped[-1] ^= 1
    # Mutant: drop the digest comparison: the flipped bundle of the same size is accepted.
    with pytest.raises(install.CliInstallError, match=r"^INTAKE_DIGEST$"):
        install._intake_binding(bytes(flipped), record)
    # Mutant: drop the size comparison: both rows then refuse INTAKE_DIGEST instead.
    for other in (built.bundle + b"\0", built.bundle[:-1]):
        with pytest.raises(install.CliInstallError, match=r"^INTAKE_BYTES$"):
            install._intake_binding(other, record)


def _details(
    kind: int, mode: int, *, uid: int = 1003, gid: int = 1004, links: int = 1
) -> os.stat_result:
    return os.stat_result((kind | mode, 1, 1, links, uid, gid, 0, 0, 0, 0))


@pytest.mark.parametrize(
    ("details", "kind", "mode", "code"),
    [
        # The clause whose single deletion turns each refused row RED is named in its id.
        pytest.param(_details(stat.S_IFREG, 0o640), stat.S_IFREG, 0o640, None, id="file"),
        pytest.param(
            _details(stat.S_IFDIR, 0o750, links=5), stat.S_IFDIR, 0o750, None, id="directory"
        ),
        pytest.param(
            _details(stat.S_IFDIR, 0o755, links=3), stat.S_IFDIR, 0o755, None, id="releases"
        ),
        pytest.param(
            _details(stat.S_IFIFO, 0o640), stat.S_IFREG, 0o640, "INTAKE_FILE", id="type-fifo"
        ),
        pytest.param(
            _details(stat.S_IFREG, 0o750), stat.S_IFDIR, 0o750, "INTAKE_PARENT", id="type-file"
        ),
        pytest.param(
            _details(stat.S_IFREG, 0o640, uid=1000),
            stat.S_IFREG,
            0o640,
            "INTAKE_FILE",
            id="owner-file",
        ),
        pytest.param(
            _details(stat.S_IFDIR, 0o750, uid=0, links=2),
            stat.S_IFDIR,
            0o750,
            "INTAKE_PARENT",
            id="owner-directory",
        ),
        pytest.param(
            _details(stat.S_IFREG, 0o640, gid=1003),
            stat.S_IFREG,
            0o640,
            "INTAKE_FILE",
            id="group-file",
        ),
        pytest.param(
            _details(stat.S_IFDIR, 0o750, gid=1003, links=2),
            stat.S_IFDIR,
            0o750,
            "INTAKE_PARENT",
            id="group-directory",
        ),
        pytest.param(
            _details(stat.S_IFREG, 0o644), stat.S_IFREG, 0o640, "INTAKE_FILE", id="mode-0644"
        ),
        pytest.param(
            _details(stat.S_IFREG, 0o600), stat.S_IFREG, 0o640, "INTAKE_FILE", id="mode-0600"
        ),
        pytest.param(
            _details(stat.S_IFDIR, 0o755, links=2),
            stat.S_IFDIR,
            0o750,
            "INTAKE_PARENT",
            id="mode-directory",
        ),
        pytest.param(
            _details(stat.S_IFREG, 0o640, links=2),
            stat.S_IFREG,
            0o640,
            "INTAKE_FILE",
            id="links-file",
        ),
    ],
)
def test_intake_entries_are_exactly_deploy_owned(
    details: os.stat_result, kind: int, mode: int, code: str | None
) -> None:
    # Mutants: drop the type, owner, group, mode or file-link clause of _deploy_owned (each
    # turns its own row RED), or apply the link clause to directories ("directory" RED).
    if code is None:
        install._deploy_owned(details, kind, mode, code="INTAKE_FILE")
        return
    with pytest.raises(install.CliInstallError) as caught:
        install._deploy_owned(details, kind, mode, code=code)
    assert caught.value.code == code


@pytest.mark.parametrize("site", ["open", "owner"])
def test_intake_directory_maps_open_and_owner_refusals(
    site: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Mutant: change either caller's code="INTAKE_PARENT" to another closed code.
    held: list[int] = []
    details = _details(stat.S_IFDIR, 0o750, uid=0)

    def opening(_name: str, _flags: int, *, dir_fd: int) -> int:
        assert dir_fd == 31
        if site == "open":
            raise OSError(errno.ENOENT, "synthetic missing directory")
        return 41

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", opening)
        patch.setattr(os, "fstat", lambda _descriptor: details)
        with pytest.raises(install.CliInstallError, match=r"^INTAKE_PARENT$") as caught:
            install._intake_directory(31, VERSION, held)
    assert caught.value.__cause__ is None
    assert held == ([] if site == "open" else [41])


@pytest.mark.parametrize("site", ["open", "owner"])
def test_intake_file_maps_open_and_owner_refusals(
    site: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Mutant: change either caller's code="INTAKE_FILE" to another closed code.
    closed: list[int] = []
    details = _details(stat.S_IFREG, 0o640, uid=0)

    def opening(_name: str, _flags: int, *, dir_fd: int) -> int:
        assert dir_fd == 31
        if site == "open":
            raise OSError(errno.ENOENT, "synthetic missing file")
        return 41

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", opening)
        patch.setattr(os, "fstat", lambda _descriptor: details)
        patch.setattr(os, "close", closed.append)
        with pytest.raises(install.CliInstallError, match=r"^INTAKE_FILE$") as caught:
            install._intake_file(31, install.CLI_RECORD, install._MAX_RECORD)
    assert caught.value.__cause__ is None
    assert closed == ([] if site == "open" else [41])


@pytest.mark.parametrize("site", ["walk", "owner", "read"])
def test_read_intake_maps_parent_and_read_refusals(
    built: Built, site: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Mutants: change the walk/release-owner code, or remove the OSError -> INTAKE_IO map.
    assert _row().tar_sha256 == built.report["tar_sha256"]
    closed: list[int] = []
    details = _details(stat.S_IFDIR, 0o755, uid=0 if site == "owner" else 1003)

    def walk(path: Path, *, code: str) -> int:
        assert path == install._RELEASES
        assert code == "INTAKE_PARENT"
        if site == "walk":
            raise install.CliInstallError(code)
        return 41

    def directory(parent: int, name: str, held: list[int]) -> int:
        assert parent == 41
        assert name in (install.CLI_INTAKE, PROVIDER, VERSION)
        assert held == [41]
        return 41

    def failing_read(directory: int, name: str, maximum: int) -> bytes:
        assert directory == 41
        assert name == install.CLI_RECORD
        assert maximum == install._MAX_RECORD
        raise OSError(errno.EIO, "synthetic read failure")

    expected = "INTAKE_IO" if site == "read" else "INTAKE_PARENT"
    with monkeypatch.context() as patch:
        patch.setattr(install, "_walk", walk)
        patch.setattr(install, "_intake_directory", directory)
        patch.setattr(install, "_intake_file", failing_read)
        patch.setattr(os, "fstat", lambda _descriptor: details)
        patch.setattr(os, "close", closed.append)
        with pytest.raises(install.CliInstallError, match=f"^{expected}$") as caught:
            install._read_intake(PROVIDER, VERSION, _row())
    assert caught.value.__cause__ is None
    assert closed == ([] if site == "walk" else [41])


def test_install_from_intake_refuses_nonroot_before_any_effect(tmp_path: Path) -> None:
    assert os.geteuid() == 1000
    before = sorted(path.name for path in tmp_path.iterdir())
    calls: list[str] = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(install, "_RELEASES", tmp_path / "releases")
        patch.setattr(install, "_BIN_ROOT", tmp_path / "bin")
        for name in _EFFECTS:
            patch.setattr(os, name, _recorder(calls, name, getattr(os, name)))
        patch.setattr(fcntl, "flock", _recorder(calls, "flock", fcntl.flock))
        # Mutant: call _root() after the intake read: os.open is recorded and the code is
        # INTAKE_PARENT; called after _approved, the second request refuses BUNDLE_NOT_APPROVED.
        for provider, version in ((PROVIDER, VERSION), ("agy_cli", VERSION)):
            with pytest.raises(install.CliInstallError, match=r"^INSTALL_NOT_ROOT$") as caught:
                install.install_from_intake(provider, version)
            assert caught.value.residue == ()
    assert calls == []
    assert sorted(path.name for path in tmp_path.iterdir()) == before


# Every closed code and the control that turns it RED when its guard is removed. Codes
# whose control needs actual root run in the native mode below (UNRUN on uid-1000 legs).
_ollama_transition_control = (
    ollama_controls.test_ollama_public_install_is_held_before_any_directory_effect
)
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
    "INSTALL_NOT_ROOT": "test_install_refuses_nonroot_before_any_filesystem_effect",
    "INSTALL_TRANSITION_HELD": "_ollama_transition_control",
    "INSTALL_PARENT": "_native_parent_refusals",
    "INSTALL_BUSY": "_native_busy_and_digest",
    "INSTALL_TARGET_DIFFERS": "_native_existing_target",
    "INSTALL_TREE_DIGEST": "_native_busy_and_digest",
    "INSTALL_TARGET_RACE": "test_publication_never_replaces_an_existing_name",
    "INSTALL_IO": "_native_io_cleanup",
    "LIST_PARENT": "test_listing_refuses_an_unprotected_bin_root",
    "INTAKE_PARENT": "test_intake_directory_maps_open_and_owner_refusals",
    "INTAKE_FILE": "test_intake_file_maps_open_and_owner_refusals",
    "INTAKE_SIZE": "_native_intake_read_refusals",
    "INTAKE_CHANGED": "_native_intake_read_refusals",
    "INTAKE_IO": "test_read_intake_maps_parent_and_read_refusals",
    "INTAKE_RECORD": "test_intake_record_is_closed_canonical_and_bound_to_the_request",
    "INTAKE_BYTES": "test_intake_binding_refuses_other_bytes",
    "INTAKE_DIGEST": "test_intake_binding_refuses_other_bytes",
}


def _raised_codes() -> set[str]:
    """Every literal refusal code in the module: CliInstallError arguments and code=."""
    tree = ast.parse(Path(install.__file__).read_text(encoding="utf-8"))
    codes: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id == "CliInstallError" and node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                codes.add(first.value)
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


def _assert_directory(path: Path, uid: int, mode: int) -> None:
    """Measured precondition: a real directory (never a link) with this owner and mode."""
    details = path.lstat()
    assert stat.S_ISDIR(details.st_mode), path
    assert (details.st_uid, stat.S_IMODE(details.st_mode)) == (uid, mode), path


def _parent_refused(bin_root: Path, verified: install.VerifiedBundle) -> None:
    """install refuses INSTALL_PARENT and the listing LIST_PARENT, both with zero effects:
    no entry created (not even created and removed again) and an empty residue."""
    entries = sorted(path.name for path in bin_root.iterdir())
    unchanged = bin_root.lstat().st_mtime_ns
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_PARENT$") as caught:
        install.install_tree(verified)
    assert caught.value.residue == ()
    with pytest.raises(install.CliInstallError, match=r"^LIST_PARENT$"):
        install.list_installed()
    assert sorted(path.name for path in bin_root.iterdir()) == entries
    assert bin_root.lstat().st_mtime_ns == unchanged


def _native_intermediate_ancestors(
    root: Path, bin_root: Path, verified: install.VerifiedBundle, patch: pytest.MonkeyPatch
) -> list[str]:
    """The bin root stays root 0755 while one intermediate ancestor is unsafe: only the
    walk's ancestor check (_walk's loop call of _check_directory) refuses before any effect.
    Without that call the walk passes, the provider and staging names are created, and the
    policy's own ancestor check (helper _ancestor_refusal, through tree_sha256) refuses
    only after them: INSTALL_TREE_DIGEST, and for the listing rows instead of LIST_PARENT."""
    _assert_directory(bin_root, 0, 0o755)
    assert list(bin_root.iterdir()) == []
    root.chmod(0o775)
    _assert_directory(root, 0, 0o775)
    _parent_refused(bin_root, verified)
    root.chmod(0o755)
    os.chown(root, 1000, 1000)
    _assert_directory(root, 1000, 0o755)
    _parent_refused(bin_root, verified)
    os.chown(root, 0, 0)
    _assert_directory(root, 0, 0o755)
    # A symlinked intermediate (the bin root's own link is _native_parent_refusals' case):
    # O_NOFOLLOW on every component refuses it; dropping O_NOFOLLOW follows it, stages under
    # the target and leaves the refusal to the policy's lstat ancestor check after effects.
    real = root / "real"
    real.mkdir(mode=0o755)
    real.chmod(0o755)
    (real / "bin").mkdir(mode=0o755)
    (real / "bin").chmod(0o755)
    via = root / "via"
    via.symlink_to(real, target_is_directory=True)
    patch.setattr(install, "_BIN_ROOT", via / "bin")
    _parent_refused(real / "bin", verified)
    # 0711 stays an admitted ANCESTOR mode (positive): the listing walks through it.
    patch.setattr(install, "_BIN_ROOT", real / "bin")
    real.chmod(0o711)
    _assert_directory(real, 0, 0o711)
    rows = install.list_installed()["rows"]
    assert rows == [_listing_row(real / "bin", "ABSENT", None)]
    patch.setattr(install, "_BIN_ROOT", bin_root)
    via.unlink()
    (real / "bin").rmdir()
    real.rmdir()
    assert list(bin_root.iterdir()) == []
    return [
        "actual_intermediate_ancestor_0775_refused_for_install_and_list",
        "actual_intermediate_ancestor_uid1000_refused_for_install_and_list",
        "actual_intermediate_ancestor_symlink_refused_for_install_and_list",
        "actual_intermediate_ancestor_0711_admitted_for_list",
    ]


def _native_regular_file_parents(
    root: Path, bin_root: Path, verified: install.VerifiedBundle, patch: pytest.MonkeyPatch
) -> list[str]:
    """O_DIRECTORY and the S_ISDIR clause of _check_directory overlap (lesson 46): each
    single deletion is equivalent, deleting both lets a root 0755 regular file pass as the
    bin root (install then fails INSTALL_IO, the listing returns a REFUSED row) or as the
    provider directory (INSTALL_IO)."""
    plain = root / "bin-file"
    plain.write_bytes(b"")
    plain.chmod(0o755)
    details = plain.lstat()
    assert stat.S_ISREG(details.st_mode)
    assert (details.st_uid, stat.S_IMODE(details.st_mode)) == (0, 0o755)
    patch.setattr(install, "_BIN_ROOT", plain)
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_PARENT$") as caught:
        install.install_tree(verified)
    assert caught.value.residue == ()
    with pytest.raises(install.CliInstallError, match=r"^LIST_PARENT$"):
        install.list_installed()
    assert plain.read_bytes() == b""
    patch.setattr(install, "_BIN_ROOT", bin_root)
    plain.unlink()
    provider = bin_root / PROVIDER
    provider.write_bytes(b"")
    provider.chmod(0o755)
    unchanged = bin_root.lstat().st_mtime_ns
    with pytest.raises(install.CliInstallError, match=r"^INSTALL_PARENT$") as caught:
        install.install_tree(verified)
    assert caught.value.residue == ()
    assert [path.name for path in bin_root.iterdir()] == [PROVIDER]
    assert stat.S_ISREG(provider.lstat().st_mode)
    assert provider.read_bytes() == b""
    assert bin_root.lstat().st_mtime_ns == unchanged
    provider.unlink()
    return [
        "actual_bin_root_regular_file_refused_for_install_and_list",
        "actual_provider_regular_file_refused",
    ]


def _native_parent_refusals(
    root: Path, bin_root: Path, verified: install.VerifiedBundle, patch: pytest.MonkeyPatch
) -> list[str]:
    provider = bin_root / PROVIDER
    controls = _native_exact_parent_mode(bin_root, verified)
    controls += _native_intermediate_ancestors(root, bin_root, verified, patch)
    controls += _native_regular_file_parents(root, bin_root, verified, patch)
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
    measured: list[str] = []

    def record(path: Path) -> str:
        measured.append(path.name)
        return original(path)

    with pytest.MonkeyPatch.context() as inner:
        inner.setattr(policy, "tree_sha256", record)
        report = install.install_tree(verified)
    # Mutant: measure the published tree again after the rename; a second name is recorded.
    assert report["status"] == "CLI_TREE_INSTALLED"
    assert report["installed_tree_sha256"] == _row().installed_tree_sha256
    assert len(measured) == 1
    assert measured[0].startswith(".staging-" + VERSION + "-")
    assert [path.name for path in provider.iterdir()] == [VERSION]
    shutil.rmtree(provider / VERSION)
    assert list(provider.iterdir()) == []
    return [
        "actual_concurrent_installer_busy_without_effect",
        "actual_staged_digest_mismatch_cleans_staging",
        "actual_staged_tree_measured_once_before_rename",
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


def _native_partial_provider(bin_root: Path, verified: install.VerifiedBundle) -> list[str]:
    """A provider whose creation fails after mkdir is removed again, or reported."""
    provider = bin_root / PROVIDER
    assert list(bin_root.iterdir()) == []
    rmdir = os.rmdir
    for refuse_rmdir in (False, True):
        created: list[bool] = []

        def refuse_mode(_descriptor: int, _mode: int, seen: list[bool] = created) -> None:
            # The run's first fchmod is the new provider's: mkdir has already made the name.
            seen.append(provider.is_dir())
            raise OSError(errno.EIO, "synthetic fchmod failure on the new provider")

        def remove(name: str, *, dir_fd: int | None = None) -> None:
            if name == PROVIDER:
                raise OSError(errno.EBUSY, "synthetic provider rmdir failure")
            rmdir(name, dir_fd=dir_fd)

        with pytest.MonkeyPatch.context() as inner:
            inner.setattr(os, "fchmod", refuse_mode)
            if refuse_rmdir:
                inner.setattr(os, "rmdir", remove)
            with pytest.raises(install.CliInstallError) as caught:
                install.install_tree(verified)
        # The code is asserted apart from the cleanup note: pytest's match also reads notes.
        assert caught.value.code == "INSTALL_IO"
        assert caught.value.args == ("INSTALL_IO",)
        assert created == [True]
        if refuse_rmdir:
            # The private leftover refuses every later install: visible debt, never silent.
            assert caught.value.residue == (PROVIDER,)
            assert _cleanup_debt(caught.value) == [PROVIDER]
            assert stat.S_IMODE(provider.lstat().st_mode) not in install._PARENT_MODES
            assert list(provider.iterdir()) == []
            provider.rmdir()
        else:
            # Mutant: drop the rmdir; a private provider then stays with no residue.
            assert caught.value.residue == ()
            assert _cleanup_debt(caught.value) == []
        assert list(bin_root.iterdir()) == []
    return [
        "actual_partial_provider_creation_removed_again",
        "actual_unremovable_partial_provider_reported_as_residue",
    ]


def _native_io_cleanup(bin_root: Path, verified: install.VerifiedBundle) -> list[str]:
    provider = bin_root / PROVIDER
    provider.rmdir()
    controls = _native_partial_provider(bin_root, verified)

    def failing_write(_descriptor: int, _data: bytes) -> None:
        raise OSError(errno.ENOSPC, "synthetic write failure")

    with pytest.MonkeyPatch.context() as inner:
        inner.setattr(install, "_write_all", failing_write)
        with pytest.raises(install.CliInstallError, match=r"^INSTALL_IO$") as caught:
            install.install_tree(verified)
    # Only the own staging directory is removed; the created provider is a durable parent.
    assert caught.value.residue == ()
    assert [path.name for path in bin_root.iterdir()] == [PROVIDER]
    assert stat.S_IMODE(provider.lstat().st_mode) == 0o755
    assert list(provider.iterdir()) == []

    def plant_then_fail(descriptor: int, _data: bytes) -> None:
        staged = Path(f"/proc/self/fd/{descriptor}").readlink()
        (staged.parent.parent / "foreign").write_bytes(b"foreign")
        raise OSError(errno.EIO, "synthetic failure after a foreign entry")

    with pytest.MonkeyPatch.context() as inner:
        inner.setattr(install, "_write_all", plant_then_fail)
        with pytest.raises(install.CliInstallError) as caught:
            install.install_tree(verified)
    assert caught.value.code == "INSTALL_IO"
    assert caught.value.args == ("INSTALL_IO",)
    residue = caught.value.residue
    assert len(residue) == 1
    assert residue[0].startswith(".staging-" + VERSION + "-")
    stage = provider / residue[0]
    # This run's own names are gone; the entry it did not create keeps the stage as debt.
    assert [path.name for path in stage.iterdir()] == ["foreign"]
    assert (stage / "foreign").read_bytes() == b"foreign"
    assert _cleanup_debt(caught.value) == list(residue)
    shutil.rmtree(stage)
    assert list(provider.iterdir()) == []
    return [
        *controls,
        "actual_io_failure_removes_own_staging_and_keeps_created_provider",
        "actual_foreign_staging_entry_never_removed_and_reported_as_residue",
    ]


def _native_cancel_cleanup(bin_root: Path, verified: install.VerifiedBundle) -> list[str]:
    provider = bin_root / PROVIDER
    unlink = os.unlink
    cancellation = _Cancelled("original cancellation")
    for refuse_unlink in (False, True):
        cancellation = _Cancelled("original cancellation")

        def cancel(_descriptor: int, _data: bytes, failure: BaseException = cancellation) -> None:
            raise failure

        def remove(name: str, *, dir_fd: int | None = None) -> None:
            if name == "claude":
                raise OSError(errno.EIO, "synthetic cleanup failure")
            unlink(name, dir_fd=dir_fd)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(install, "_write_all", cancel)
            if refuse_unlink:
                patch.setattr(os, "unlink", remove)
            with pytest.raises(_Cancelled) as caught:
                install.install_tree(verified)
        assert caught.value is cancellation
        debt = _cleanup_debt(cancellation)
        if refuse_unlink:
            assert len(debt) == 1
            assert debt[0].startswith(".staging-" + VERSION + "-")
            stage = provider / debt[0]
            assert (stage / "bin/claude").is_file()
            shutil.rmtree(stage)
        else:
            assert debt == []
        assert list(provider.iterdir()) == []
    return ["actual_cancellation_identity_preserved", "actual_cancellation_cleanup_debt_visible"]


def test_native_cleanup_helpers_keep_code_and_notes_on_actual_private_files(
    built: Built, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real cleanup-helper IO under declared ordinary-UID directory inputs, not Root proof."""
    assert os.geteuid() == 1000
    bin_root = tmp_path / "native-helper-bin"
    bin_root.mkdir(mode=0o755)
    bin_root.chmod(0o755)
    provider = bin_root / PROVIDER
    provider.mkdir(mode=0o755)
    provider.chmod(0o755)
    verified = install.verify_bundle(built.bundle, PROVIDER, VERSION)

    def walk(path: Path, *, code: str) -> int:
        assert path == bin_root
        assert code == "INSTALL_PARENT"
        return os.open(path, install._DIRECTORY_FLAGS)

    def directory(descriptor: int, modes: frozenset[int], *, code: str) -> None:
        details = os.fstat(descriptor)
        assert code == "INSTALL_PARENT"
        assert stat.S_ISDIR(details.st_mode)
        assert details.st_uid == os.geteuid()
        assert stat.S_IMODE(details.st_mode) in modes

    # Only Root/ancestry/owner input leaves are declared ordinary test DATA. Actual
    # file writes, own-staging cleanup, notes and first-error handling all run.
    monkeypatch.setattr(install, "_BIN_ROOT", bin_root)
    monkeypatch.setattr(install, "_root", lambda: None)
    monkeypatch.setattr(install, "_walk", walk)
    monkeypatch.setattr(install, "_check_directory", directory)
    assert _native_io_cleanup(bin_root, verified) == [
        "actual_partial_provider_creation_removed_again",
        "actual_unremovable_partial_provider_reported_as_residue",
        "actual_io_failure_removes_own_staging_and_keeps_created_provider",
        "actual_foreign_staging_entry_never_removed_and_reported_as_residue",
    ]
    assert list(provider.iterdir()) == []


def _native_postrename_cancellation(
    root: Path, bin_root: Path, verified: install.VerifiedBundle
) -> list[str]:
    """After the rename the measured tree is published, no longer this run's temporary
    name: a later failure keeps it, and a replacement at the target is never touched."""
    provider = bin_root / PROVIDER
    pin = _row().installed_tree_sha256
    rename = install._rename_new
    for replace_target in (False, True):
        cancellation = _Cancelled("original post-rename cancellation")
        moved = root / "renamed-owned-tree"

        def publish(
            directory: int,
            source: str,
            target: str,
            *,
            replace: bool = replace_target,
            moved_target: Path = moved,
            failure: BaseException = cancellation,
        ) -> None:
            rename(directory, source, target)
            if replace:
                (provider / VERSION).rename(moved_target)
                (provider / VERSION).mkdir(mode=0o755)
                (provider / VERSION / "foreign").write_bytes(b"foreign")
            raise failure

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(install, "_rename_new", publish)
            with pytest.raises(_Cancelled) as caught:
                install.install_tree(verified)
        assert caught.value is cancellation
        assert _cleanup_debt(cancellation) == []
        # Mutant: clean up by the published name; the tree (or the replacement) is removed.
        assert [path.name for path in provider.iterdir()] == [VERSION]
        if replace_target:
            assert (provider / VERSION / "foreign").read_bytes() == b"foreign"
            assert (moved / "bin/claude").is_file()
            shutil.rmtree(moved)
        else:
            assert policy.tree_sha256(provider / VERSION) == pin
            again = install.install_tree(verified)
            assert again["status"] == "CLI_TREE_ALREADY_INSTALLED"
        shutil.rmtree(provider / VERSION)
        assert list(provider.iterdir()) == []
    return [
        "actual_postrename_cancellation_keeps_published_tree",
        "actual_unrelated_final_preserved",
    ]


def _native_close_failure_retirement(bin_root: Path, verified: install.VerifiedBundle) -> list[str]:
    provider = bin_root / PROVIDER
    close = os.close
    descriptors: list[int] = []
    closed: list[int] = []
    cancellation = _Cancelled("original failure before retirement")

    def publish(
        root_fd: int,
        _verified: install.VerifiedBundle,
        _row: install.ApprovedBundle,
        state: install._Run,
    ) -> tuple[str, str]:
        descriptors.extend([os.dup(root_fd), os.dup(root_fd), root_fd])
        state.held.extend(descriptors[:2])
        raise cancellation

    def retire(descriptor: int) -> None:
        close(descriptor)
        if not descriptors:
            return
        closed.append(descriptor)
        if descriptor == descriptors[1]:
            raise OSError(errno.EIO, "synthetic close after first actual retirement")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(install, "_publish", publish)
        patch.setattr(os, "close", retire)
        with pytest.raises(_Cancelled) as caught:
            install.install_tree(verified)
    assert caught.value is cancellation
    assert closed == [descriptors[1], descriptors[0], descriptors[2]]
    assert caught.value.__notes__ == ["CLI_INSTALL_CLOSE_FAILED"]
    for descriptor in descriptors:
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)
    assert list(provider.iterdir()) == []
    return ["actual_failed_close_keeps_original_and_retires_all_descriptors"]


def _native_reinstall(bin_root: Path, verified: install.VerifiedBundle) -> list[str]:
    pin = _row().installed_tree_sha256
    report = install.install_tree(verified)
    assert report["status"] == "CLI_TREE_INSTALLED"
    assert report["installed_tree_sha256"] == pin
    assert install.list_installed()["rows"] == [_listing_row(bin_root, "INSTALLED", pin)]
    return ["actual_clean_reinstall_after_refusals"]


def _assert_deploy_entry(path: Path, kind: int, mode: int) -> None:
    """Measured precondition: exactly the entry the deploy intake producer writes."""
    details = path.lstat()
    assert stat.S_IFMT(details.st_mode) == kind, path
    assert (details.st_uid, details.st_gid) == (release.DEPLOY_UID, release.RELEASE_GROUP), path
    assert stat.S_IMODE(details.st_mode) == mode, path


def _intake_paths(releases: Path) -> tuple[Path, Path, Path, Path]:
    intake = releases / install.CLI_INTAKE
    version = intake / PROVIDER / VERSION
    return intake, version, version / install.CLI_BUNDLE, version / install.CLI_RECORD


def _assert_intake(releases: Path, bundle: bytes) -> None:
    intake, version, bundle_path, record_path = _intake_paths(releases)
    _assert_deploy_entry(releases, stat.S_IFDIR, 0o755)
    for directory in (intake, intake / PROVIDER, version):
        _assert_deploy_entry(directory, stat.S_IFDIR, 0o750)
    for path in (bundle_path, record_path):
        _assert_deploy_entry(path, stat.S_IFREG, 0o640)
        assert path.lstat().st_nlink == 1
    assert sorted(path.name for path in version.iterdir()) == [
        install.CLI_BUNDLE,
        install.CLI_RECORD,
    ]
    assert bundle_path.read_bytes() == bundle
    assert record_path.read_bytes() == _record_bytes(_record_fields(bundle))


def _native_produce_intake(root: Path, bundle: bytes, patch: pytest.MonkeyPatch) -> Path:
    """The real r4c producer writes the intake with the deploy owner, group and modes."""
    releases = root / "releases"
    releases.mkdir(mode=0o755)
    os.chown(releases, release.DEPLOY_UID, release.RELEASE_GROUP)
    releases.chmod(0o755)
    # The producer's transaction lock must already be the deploy's (deploy runs it natively).
    transaction = releases / ".transaction"
    os.close(os.open(transaction, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
    os.chown(transaction, release.DEPLOY_UID, release.RELEASE_GROUP)
    transaction.chmod(0o600)
    previous = os.umask(0o022)
    try:
        directory = release.Directory(releases, release.DEPLOY_UID, release.RELEASE_GROUP)
        try:
            receiver = release.Receiver(directory, _NoCommands(), None, None)
            result = receiver.cli_install(PROVIDER, VERSION, bundle)
        finally:
            directory.close()
    finally:
        os.umask(previous)
    assert result["intake"] == "RECEIVED"
    _assert_intake(releases, bundle)
    patch.setattr(install, "_RELEASES", releases)
    return releases


def _intake_stamps(releases: Path) -> list[tuple[object, ...]]:
    """Every entry of the intake tree by lstat, with the bytes of each regular file."""
    rows: list[tuple[object, ...]] = []
    for path in sorted([releases, *releases.rglob("*")]):
        details = path.lstat()
        content = path.read_bytes() if stat.S_ISREG(details.st_mode) else None
        rows.append((str(path), *_stamp_fields(details), content))
    return rows


def _stamp_fields(details: os.stat_result) -> tuple[int, ...]:
    return (
        details.st_ino,
        details.st_mode,
        details.st_uid,
        details.st_gid,
        details.st_nlink,
        details.st_size,
        details.st_mtime_ns,
        details.st_ctime_ns,
    )


def _intake_refused(releases: Path, bin_root: Path, code: str) -> None:
    """One refused intake read: exact code, no residue, nothing written into the intake
    and nothing installed (no entry in the bin root, its mtime unchanged)."""
    before = _intake_stamps(releases)
    unchanged = bin_root.lstat().st_mtime_ns
    with pytest.raises(install.CliInstallError) as caught:
        install.install_from_intake(PROVIDER, VERSION)
    assert caught.value.code == code, caught.value.code
    assert caught.value.residue == ()
    assert _intake_stamps(releases) == before
    assert list(bin_root.iterdir()) == []
    assert bin_root.lstat().st_mtime_ns == unchanged


@contextlib.contextmanager
def _open_watchdog() -> Iterator[None]:
    """A planted FIFO must be refused without blocking; a blocked open fails the control."""

    def expired(_signum: int, _frame: object) -> None:
        raise RuntimeError("INTAKE_FIFO_OPEN_BLOCKED")

    previous = signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, _FIFO_WATCHDOG_SECONDS)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _native_intake_parent_refusals(root: Path, releases: Path, bin_root: Path) -> list[str]:
    intake, version, _bundle, _record = _intake_paths(releases)
    # An intermediate root ancestor of /data/releases: _walk's ancestor check.
    root.chmod(0o775)
    _assert_directory(root, 0, 0o775)
    _intake_refused(releases, bin_root, "INTAKE_PARENT")
    root.chmod(0o755)
    # /data/releases not the deploy's: the _deploy_owned call on the releases descriptor.
    os.chown(releases, 1000, release.RELEASE_GROUP)
    _assert_directory(releases, 1000, 0o755)
    _intake_refused(releases, bin_root, "INTAKE_PARENT")
    os.chown(releases, release.DEPLOY_UID, release.RELEASE_GROUP)
    # A version directory widened to 0755: the _deploy_owned call in _intake_directory.
    version.chmod(0o755)
    _intake_refused(releases, bin_root, "INTAKE_PARENT")
    version.chmod(0o750)
    # The intake directory replaced by a link to a valid deploy-owned copy: O_NOFOLLOW.
    real = root / "intake-real"
    intake.rename(real)
    intake.symlink_to(real, target_is_directory=True)
    os.chown(intake, release.DEPLOY_UID, release.RELEASE_GROUP, follow_symlinks=False)
    _intake_refused(releases, bin_root, "INTAKE_PARENT")
    intake.unlink()
    real.rename(intake)
    # A version never received: the OSError mapping of _intake_open (else INTAKE_IO).
    aside = root / "version-aside"
    version.rename(aside)
    _intake_refused(releases, bin_root, "INTAKE_PARENT")
    aside.rename(version)
    _assert_directory(root, 0, 0o755)
    return [
        "actual_intake_intermediate_ancestor_0775_refused",
        "actual_intake_releases_foreign_owner_refused",
        "actual_intake_version_directory_0755_refused",
        "actual_intake_directory_symlink_refused",
        "actual_intake_version_missing_refused",
    ]


def _native_intake_file_refusals(root: Path, releases: Path, bin_root: Path) -> list[str]:
    _intake, _version, bundle, record = _intake_paths(releases)
    # The mode clause of _deploy_owned on the held file descriptor.
    bundle.chmod(0o644)
    _intake_refused(releases, bin_root, "INTAKE_FILE")
    bundle.chmod(0o640)
    # A second link: the file-link clause.
    second = root / "second-link"
    os.link(bundle, second)
    assert bundle.lstat().st_nlink == 2
    _intake_refused(releases, bin_root, "INTAKE_FILE")
    second.unlink()
    # A link to a valid deploy-owned bundle elsewhere: O_NOFOLLOW of _INTAKE_FILE_FLAGS.
    aside = root / "bundle-aside"
    bundle.rename(aside)
    _assert_deploy_entry(aside, stat.S_IFREG, 0o640)
    bundle.symlink_to(aside)
    os.chown(bundle, release.DEPLOY_UID, release.RELEASE_GROUP, follow_symlinks=False)
    _intake_refused(releases, bin_root, "INTAKE_FILE")
    bundle.unlink()
    # A FIFO with the deploy owner and file mode: the type clause; O_NONBLOCK keeps the
    # open from waiting for a writer (dropping it blocks until the watchdog fails the run).
    os.mkfifo(bundle, 0o640)
    os.chown(bundle, release.DEPLOY_UID, release.RELEASE_GROUP)
    bundle.chmod(0o640)
    _assert_deploy_entry(bundle, stat.S_IFIFO, 0o640)
    with _open_watchdog():
        _intake_refused(releases, bin_root, "INTAKE_FILE")
    bundle.unlink()
    aside.rename(bundle)
    # A record never written: the OSError mapping of _intake_open (else INTAKE_IO).
    kept = root / "record-aside"
    record.rename(kept)
    _intake_refused(releases, bin_root, "INTAKE_FILE")
    kept.rename(record)
    assert bundle.lstat().st_nlink == 1
    return [
        "actual_intake_bundle_mode_0644_refused",
        "actual_intake_bundle_second_link_refused",
        "actual_intake_bundle_symlink_refused",
        "actual_intake_bundle_fifo_refused_without_blocking",
        "actual_intake_record_missing_refused",
    ]


def _native_intake_read_refusals(releases: Path, bin_root: Path, built: Built) -> list[str]:
    _intake, _version, bundle, record = _intake_paths(releases)
    _assert_intake(releases, built.bundle)
    bound = install._bundle_bound(_row())
    # Over the row's bundle bound, the record unchanged. Without the bound the bound+1
    # bytes are read and the binding refuses INTAKE_BYTES instead.
    with bundle.open("ab") as stream:
        stream.write(bytes(bound + 1 - len(built.bundle)))
    assert bundle.lstat().st_size == bound + 1
    _intake_refused(releases, bin_root, "INTAKE_SIZE")
    os.truncate(bundle, len(built.bundle))
    # The same size, one byte changed: the record's SHA256 binding.
    with bundle.open("r+b") as edited:
        edited.seek(-1, os.SEEK_END)
        edited.write(bytes([built.bundle[-1] ^ 1]))
    _intake_refused(releases, bin_root, "INTAKE_DIGEST")
    with bundle.open("r+b") as restored:
        restored.seek(-1, os.SEEK_END)
        restored.write(built.bundle[-1:])
    # A canonical record of another state: the closed record parse.
    original = record.read_bytes()
    fields = _record_fields(built.bundle)
    fields["state"] = "INSTALLED"
    record.write_bytes(_record_bytes(fields))
    _intake_refused(releases, bin_root, "INTAKE_RECORD")
    record.write_bytes(original)
    _assert_intake(releases, built.bundle)
    reader = install._read_held

    def held_name(descriptor: int) -> str:
        return Path(f"/proc/self/fd/{descriptor}").readlink().name

    def grow(descriptor: int, size: int) -> bytes:
        if held_name(descriptor) == install.CLI_BUNDLE:
            with bundle.open("ab") as stream:
                stream.write(b"\0")
        return reader(descriptor, size)

    # Changed while read: without the stamp comparison size + 1 bytes are read and the
    # binding refuses INTAKE_BYTES instead.
    unchanged = bin_root.lstat().st_mtime_ns
    with pytest.MonkeyPatch.context() as inner:
        inner.setattr(install, "_read_held", grow)
        with pytest.raises(install.CliInstallError, match=r"^INTAKE_CHANGED$") as caught:
            install.install_from_intake(PROVIDER, VERSION)
    assert caught.value.residue == ()
    assert list(bin_root.iterdir()) == []
    assert bin_root.lstat().st_mtime_ns == unchanged
    assert bundle.lstat().st_size == len(built.bundle) + 1
    os.truncate(bundle, len(built.bundle))

    def failing(descriptor: int, size: int) -> bytes:
        if held_name(descriptor) == install.CLI_BUNDLE:
            raise OSError(errno.EIO, "synthetic read failure")
        return reader(descriptor, size)

    # A read failure on a held descriptor: without the mapping the raw OSError escapes.
    with pytest.MonkeyPatch.context() as inner:
        inner.setattr(install, "_read_held", failing)
        _intake_refused(releases, bin_root, "INTAKE_IO")
    _assert_intake(releases, built.bundle)
    return [
        "actual_intake_bundle_over_bound_refused",
        "actual_intake_bundle_changed_bytes_refused",
        "actual_intake_record_other_state_refused",
        "actual_intake_bundle_changed_while_read_refused",
        "actual_intake_read_failure_refused",
    ]


def _native_intake_record_size(releases: Path, bin_root: Path, built: Built) -> list[str]:
    # The record has its own cap. Removing its bound admits the bytes to the JSON
    # parser and changes the refusal to INTAKE_RECORD, so the code assertion bites.
    _intake, _version, _bundle, record = _intake_paths(releases)
    original = record.read_bytes()
    record.write_bytes(b" " * (install._MAX_RECORD + 1))
    assert record.lstat().st_size == install._MAX_RECORD + 1
    _intake_refused(releases, bin_root, "INTAKE_SIZE")
    record.write_bytes(original)
    _assert_intake(releases, built.bundle)
    return ["actual_intake_record_over_bound_refused"]


def _native_intake_install(releases: Path, bin_root: Path, built: Built) -> list[str]:
    pin = _row().installed_tree_sha256
    target = bin_root / PROVIDER / VERSION
    _assert_intake(releases, built.bundle)
    before = _intake_stamps(releases)
    report = install.install_from_intake(PROVIDER, VERSION)
    assert report["status"] == "CLI_TREE_INSTALLED"
    assert report["installed_tree_sha256"] == pin
    assert report["tar_sha256"] == built.report["tar_sha256"]
    assert (report["activated"], report["executed"]) == (False, False)
    assert (target / "bin/claude").read_bytes() == built.content
    assert policy.tree_sha256(target) == pin
    # The reader never writes, renames or removes anything of the intake.
    assert _intake_stamps(releases) == before
    again = install.install_from_intake(PROVIDER, VERSION)
    assert again["status"] == "CLI_TREE_ALREADY_INSTALLED"
    assert _intake_stamps(releases) == before
    assert install.list_installed()["rows"] == [_listing_row(bin_root, "INSTALLED", pin)]
    return [
        "actual_intake_producer_bytes_installed_and_measured",
        "actual_intake_never_written_by_the_reader",
        "actual_intake_rerun_idempotent",
    ]


def _native_cli_install_main() -> None:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise RuntimeError("ROOT_NATIVE_INFRA: actual Linux root required")
    # Measure the ambient ancestors before creating any fixture: the installer requires
    # both to be real root-owned directories at one of these two fixed modes.
    for ancestor in (Path("/"), Path("/run")):
        details = ancestor.lstat()
        if (
            not stat.S_ISDIR(details.st_mode)
            or details.st_uid != 0
            or stat.S_IMODE(details.st_mode) not in (0o711, 0o755)
        ):
            raise RuntimeError(f"ROOT_NATIVE_INFRA: unprotected ancestor {ancestor}")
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
            controls += _native_cancel_cleanup(bin_root, verified)
            controls += _native_postrename_cancellation(root, bin_root, verified)
            controls += _native_close_failure_retirement(bin_root, verified)
            controls += _native_reinstall(bin_root, verified)
            # The deploy intake path starts from an empty bin root again.
            shutil.rmtree(bin_root / PROVIDER)
            assert list(bin_root.iterdir()) == []
            releases = _native_produce_intake(root, built.bundle, patch)
            controls += _native_intake_parent_refusals(root, releases, bin_root)
            controls += _native_intake_file_refusals(root, releases, bin_root)
            controls += _native_intake_read_refusals(releases, bin_root, built)
            controls += _native_intake_record_size(releases, bin_root, built)
            controls += _native_intake_install(releases, bin_root, built)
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


def test_original_contract_constants_are_literal_pinned() -> None:
    """Keep fixture values independent of the subject code under test."""
    assert install.TREE_FORMAT == "brain.cli.tree.v1"
    assert builder.INSTALLED_TREE_FORMAT == "brain.cli.tree.v1"
    assert install.GZIP_HEADER == b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
    assert verifier.GZIP_HEADER == b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
    assert install.CLI_BUNDLE == "bundle.tar.gz"
    assert release.CLI_BUNDLE == "bundle.tar.gz"
    assert install.CLI_RECORD == "record.json"
    assert release.CLI_RECORD == "record.json"
    assert install.CLI_PENDING == "ROOT_INSTALL_PENDING"
    assert release.CLI_PENDING == "ROOT_INSTALL_PENDING"
    assert release.CLI_GZIP_HEADER == b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
    assert str(release.RELEASES) == "/data/releases"
    assert release.DEPLOY_UID == 1003
    assert release.RELEASE_GROUP == 1004
    assert builder.ARTIFACT_MEMBER == "artifact/claude_linux_arm64"
    assert builder.MANIFEST_MEMBER == "manifest.json"
    assert install.MANIFEST_MEMBER == "manifest.json"
    assert (
        builder.APPROVED_SHA256
        == "24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0"
    )
    assert builder.BUNDLE_FORMAT == "trader.cli-bundle.v1"
    assert install.BUNDLE_FORMAT == "trader.cli-bundle.v1"


# Independent tiny Ollama CPU fixture: original38 names/modes, synthetic DATA only.
_OLLAMA_FIXTURE_FILES = {
    "bin/ollama": 0o555,
    "lib/ollama/CPP_HTTPLIB_LICENSE": 0o444,
    "lib/ollama/GO_LICENSE": 0o444,
    "lib/ollama/LLAMA_CPP_LICENSE": 0o444,
    "lib/ollama/LLAMA_CPP_VENDORS_LICENSE": 0o444,
    "lib/ollama/libggml-base.so.0.25.3": 0o555,
    "lib/ollama/libggml-cpu-armv8.0_1.so": 0o444,
    "lib/ollama/libggml-cpu-armv8.2_1.so": 0o444,
    "lib/ollama/libggml-cpu-armv8.2_2.so": 0o444,
    "lib/ollama/libggml-cpu-armv8.2_3.so": 0o444,
    "lib/ollama/libggml-cpu-armv8.6_1.so": 0o444,
    "lib/ollama/libggml-cpu-armv8.6_2.so": 0o444,
    "lib/ollama/libggml-cpu-armv9.2_1.so": 0o444,
    "lib/ollama/libggml-cpu-armv9.2_2.so": 0o444,
    "lib/ollama/libggml.so.0.25.3": 0o555,
    "lib/ollama/libgomp.so.1.0.0": 0o555,
    "lib/ollama/libllama-common.so.0.5.0": 0o555,
    "lib/ollama/libllama-quantize-impl.so": 0o555,
    "lib/ollama/libllama-server-impl.so": 0o555,
    "lib/ollama/libllama.so.0.5.0": 0o555,
    "lib/ollama/libmtmd.so.0.5.0": 0o555,
    "lib/ollama/libomp.so": 0o555,
    "lib/ollama/llama-quantize": 0o555,
    "lib/ollama/llama-server": 0o555,
}
_OLLAMA_FIXTURE_LINKS = {
    "lib/ollama/libggml-base.so": "libggml-base.so.0",
    "lib/ollama/libggml-base.so.0": "libggml-base.so.0.25.3",
    "lib/ollama/libggml.so": "libggml.so.0",
    "lib/ollama/libggml.so.0": "libggml.so.0.25.3",
    "lib/ollama/libgomp.so.1": "libgomp.so.1.0.0",
    "lib/ollama/libllama-common.so": "libllama-common.so.0",
    "lib/ollama/libllama-common.so.0": "libllama-common.so.0.5.0",
    "lib/ollama/libllama.so": "libllama.so.0",
    "lib/ollama/libllama.so.0": "libllama.so.0.5.0",
    "lib/ollama/libmtmd.so": "libmtmd.so.0",
    "lib/ollama/libmtmd.so.0": "libmtmd.so.0.5.0",
}
_OLLAMA_FIXTURE_KEY = ("ollama", "0.40.3")


class OllamaBuilt(NamedTuple):
    bundle: bytes
    archive: bytes
    artifact: bytes
    manifest: dict[str, object]
    row: install.OllamaApprovedBundle


def _ollama_cpu_fixture(patch: pytest.MonkeyPatch) -> OllamaBuilt:
    payloads = {
        name: (b"synthetic licence " + name.encode("ascii"))
        if name.endswith("_LICENSE")
        else _elf() + bytes([index])
        for index, name in enumerate(sorted(_OLLAMA_FIXTURE_FILES))
    }
    paths = sorted({"bin", "lib", "lib/ollama"} | set(payloads) | set(_OLLAMA_FIXTURE_LINKS))
    members: list[Entry] = []
    inventory: list[dict[str, object]] = []
    installed_rows: list[list[object]] = []
    for path in paths:
        member = tarfile.TarInfo(path)
        payload = payloads.get(path, b"")
        target = _OLLAMA_FIXTURE_LINKS.get(path)
        if path in {"bin", "lib", "lib/ollama"}:
            kind, member.type, member.mode = "dir", tarfile.DIRTYPE, 0o555
        elif target is not None:
            kind, member.type, member.mode = "symlink", tarfile.SYMTYPE, 0o777
            member.linkname = target
        else:
            kind, member.type, member.mode = "file", tarfile.REGTYPE, _OLLAMA_FIXTURE_FILES[path]
        member.size = len(payload)
        members.append((member, payload))
        digest = hashlib.sha256(payload).hexdigest() if kind == "file" else None
        inventory.append(
            {
                "path": path,
                "kind": kind,
                "mode": f"{member.mode:04o}",
                "bytes": len(payload),
                "sha256": digest,
                "target": target,
            }
        )
        installed_rows.append([path, kind, member.mode, len(payload), digest, target])
    artifact = _pack(members)
    tree = hashlib.sha256(
        json.dumps(
            ["brain.cli.tree.v2", installed_rows], ensure_ascii=True, separators=(",", ":")
        ).encode("ascii")
    ).hexdigest()
    logical = _canonical({"format": "trader.cli-tree.v2", "entries": inventory})
    manifest: dict[str, object] = {
        "format": "trader.cli-bundle.v1",
        "provider": "ollama",
        "version": "0.40.3",
        "platform": "linux-arm64",
        "source_url": "https://github.com/ollama/ollama/releases/download/v0.40.3/ollama-linux-arm64.tar.zst",
        "artifact_path": "artifact/ollama-linux-arm64-cpu.tar",
        "artifact_format": "ollama-cpu-tar",
        "artifact_bytes": len(artifact),
        "artifact_sha256": hashlib.sha256(artifact).hexdigest(),
        "member_name": "bin/ollama",
        "binary_bytes": len(payloads["bin/ollama"]),
        "binary_sha256": hashlib.sha256(payloads["bin/ollama"]).hexdigest(),
        "tree_format": "trader.cli-tree.v2",
        "tree_inventory": inventory,
        "tree_sha256": hashlib.sha256(logical).hexdigest(),
        "installed_tree_format": "brain.cli.tree.v2",
        "candidate_installed_tree_inventory": installed_rows,
        "candidate_installed_tree_sha256": tree,
        "installed_tree_measured": False,
        "qualification": "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN",
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "vendor_archive_bytes": 123,
        "vendor_archive_sha256": "a" * 64,
    }
    archive = _pack(
        [
            _entry("artifact/ollama-linux-arm64-cpu.tar", artifact),
            _entry("manifest.json", _canonical(manifest)),
        ]
    )
    row = install.OllamaApprovedBundle(
        "artifact/ollama-linux-arm64-cpu.tar",
        "ollama",
        len(artifact),
        hashlib.sha256(artifact).hexdigest(),
        len(archive),
        hashlib.sha256(archive).hexdigest(),
        tree,
        123,
        "a" * 64,
    )
    patch.setattr(
        install, "_APPROVED", MappingProxyType({**install._APPROVED, _OLLAMA_FIXTURE_KEY: row})
    )
    return OllamaBuilt(builder._gzip(archive), archive, artifact, manifest, row)


def _ollama_repack(
    patch: pytest.MonkeyPatch,
    built: OllamaBuilt,
    *,
    artifact: bytes | None = None,
    manifest: dict[str, object] | None = None,
) -> bytes:
    content = built.artifact if artifact is None else artifact
    document = built.manifest if manifest is None else manifest
    archive = _pack(
        [
            _entry("artifact/ollama-linux-arm64-cpu.tar", content),
            _entry("manifest.json", _canonical(document)),
        ]
    )
    row = dataclasses.replace(
        built.row,
        artifact_bytes=len(content),
        artifact_sha256=hashlib.sha256(content).hexdigest(),
        tar_bytes=len(archive),
        tar_sha256=hashlib.sha256(archive).hexdigest(),
    )
    patch.setattr(
        install, "_APPROVED", MappingProxyType({**install._APPROVED, _OLLAMA_FIXTURE_KEY: row})
    )
    return builder._gzip(archive)


def test_ollama_v2_verifier_accepts_only_closed_complete_cpu_layout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built = _ollama_cpu_fixture(monkeypatch)
    verified = install.verify_bundle(built.bundle, "ollama", "0.40.3")
    assert verified.artifact == built.artifact
    assert len(verified.ollama_entries) == 38
    assert sum(entry.kind == "file" for entry in verified.ollama_entries) == 24
    assert sum(entry.kind == "symlink" for entry in verified.ollama_entries) == 11
    assert [entry.installed_row() for entry in verified.ollama_entries] == built.manifest[
        "candidate_installed_tree_inventory"
    ]
    assert install.TREE_FORMAT == "brain.cli.tree.v1"


@pytest.mark.parametrize("target", ["/outside", "../outside", "libggml.so", "foreign.so"])
def test_ollama_link_archive_refuses_escape_cycle_and_nonliteral_target(
    monkeypatch: pytest.MonkeyPatch,
    target: str,
) -> None:
    built = _ollama_cpu_fixture(monkeypatch)
    changed: list[Entry] = []
    with tarfile.open(fileobj=io.BytesIO(built.artifact), mode="r:") as archive:
        for member in archive:
            raw = archive.extractfile(member) if member.isfile() else None
            payload = raw.read() if raw is not None else b""
            if raw is not None:
                raw.close()
            if member.name == "lib/ollama/libggml.so":
                member.linkname = target
            changed.append((member, payload))
    bad = _ollama_repack(monkeypatch, built, artifact=_pack(changed))
    assert _refused(bad, "ollama", "0.40.3") == "TAR_MEMBER_META"


@pytest.mark.parametrize("change", ["hardlink", "writable-dir", "missing-licence", "empty-licence"])
def test_ollama_cpu_archive_preserves_closed_types_modes_and_licences(
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    built = _ollama_cpu_fixture(monkeypatch)
    changed: list[Entry] = []
    with tarfile.open(fileobj=io.BytesIO(built.artifact), mode="r:") as archive:
        for member in archive:
            raw = archive.extractfile(member) if member.isfile() else None
            payload = raw.read() if raw is not None else b""
            if raw is not None:
                raw.close()
            if member.name == "lib/ollama/libggml.so" and change == "hardlink":
                member.type = tarfile.LNKTYPE
            if member.name == "lib" and change == "writable-dir":
                member.mode = 0o755
            if member.name == "lib/ollama/GO_LICENSE":
                if change == "missing-licence":
                    continue
                if change == "empty-licence":
                    payload, member.size = b"", 0
            changed.append((member, payload))
    bad = _ollama_repack(monkeypatch, built, artifact=_pack(changed))
    assert _refused(bad, "ollama", "0.40.3") == "TAR_MEMBER_META"


@pytest.mark.parametrize("change", ["format", "target", "flag-type", "extra-key", "provenance"])
def test_ollama_manifest_is_exact_v2_data_bound_to_image_row(
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    built = _ollama_cpu_fixture(monkeypatch)
    document = json.loads(json.dumps(built.manifest))
    if change == "format":
        document["installed_tree_format"] = "brain.cli.tree.v1"
    elif change == "target":
        link = next(row for row in document["tree_inventory"] if row["kind"] == "symlink")
        link["target"] = "../outside"
    elif change == "flag-type":
        document["installed_tree_measured"] = 0
    elif change == "extra-key":
        document["v2"] = True
    else:
        document["vendor_archive_sha256"] = "0" * 64
    assert (
        _refused(_ollama_repack(monkeypatch, built, manifest=document), "ollama", "0.40.3")
        == "MANIFEST_BINDING"
    )


def test_ollama_approved_key_preserves_output_cap_and_never_guesses_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built = _ollama_cpu_fixture(monkeypatch)
    assert _refused(built.bundle, "ollama", "0.40.4") == "BUNDLE_NOT_APPROVED"
    row = dataclasses.replace(built.row, tar_bytes=512 * 1024 * 1024 + 1)
    monkeypatch.setattr(install, "_APPROVED", MappingProxyType({_OLLAMA_FIXTURE_KEY: row}))
    assert _refused(built.bundle, "ollama", "0.40.3") == "BUNDLE_NOT_APPROVED"
