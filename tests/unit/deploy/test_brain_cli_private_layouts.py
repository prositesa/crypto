# ruff: noqa: INP001 -- Direct DATA controls of the existing IMAGE installer.
"""Synthetic closed layouts exercise bytes only; none approves or executes a vendor CLI."""

from __future__ import annotations

import dataclasses
import gzip
import hashlib
import io
import json
import struct
import tarfile
from typing import Literal, cast

import pytest
from deploy.router import brain_cli_install as install

_LayoutKind = Literal["flat", "grok"]
_Entry = tuple[tarfile.TarInfo, bytes]


@dataclasses.dataclass(frozen=True)
class _Fixture:
    layout: install._PreparedLayout
    binary: bytes
    manifest: dict[str, object]
    entries: tuple[_Entry, ...]
    archive: bytes

    @property
    def bundle(self) -> bytes:
        return gzip.compress(self.archive, mtime=0)


def _sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _elf() -> bytes:
    content = bytearray(128)
    content[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", content, 16, 2, 183, 1)
    struct.pack_into("<H", content, 52, 64)
    return bytes(content)


def _entry(name: str, content: bytes) -> _Entry:
    header = tarfile.TarInfo(name)
    header.mode = 0o644
    header.size = len(content)
    return header, content


def _tar(entries: tuple[_Entry, ...], *, vendor: bool = False) -> bytes:
    output = io.BytesIO()
    with tarfile.open(
        fileobj=output, mode="w", format=tarfile.GNU_FORMAT if vendor else tarfile.USTAR_FORMAT
    ) as archive:
        for header, content in entries:
            archive.addfile(header, io.BytesIO(content))
    return output.getvalue()


def _repack(fixture: _Fixture, entries: tuple[_Entry, ...]) -> _Fixture:
    archive = _tar(entries)
    row = dataclasses.replace(
        fixture.layout.bundle, tar_bytes=len(archive), tar_sha256=_sha(archive)
    )
    return dataclasses.replace(
        fixture,
        entries=entries,
        archive=archive,
        layout=dataclasses.replace(fixture.layout, bundle=row),
    )


def _changed_manifest(fixture: _Fixture, manifest: dict[str, object]) -> _Fixture:
    entries = tuple(
        _entry(header.name, _json(manifest))
        if header.name == "manifest.json"
        else (header, content)
        for header, content in fixture.entries
    )
    return _repack(dataclasses.replace(fixture, manifest=manifest), entries)


def _fixture(kind: _LayoutKind) -> _Fixture:
    key = ("grok_cli", "1.0.52") if kind == "grok" else ("kimi_cli", "2.1.1")
    original = install._PREPARED_LAYOUTS[key]
    binary = _elf()
    binary_sha = _sha(binary)
    if kind == "flat":
        metadata = original.vendor_header
        assert metadata is not None
        header, _ = _entry(original.binary_member, binary)
        header.mode = 0o755
        header.uid, header.gid, header.mtime = metadata.uid, metadata.gid, metadata.mtime
        header.uname, header.gname = metadata.uname, metadata.gname
        artifact = gzip.compress(_tar(((header, binary),), vendor=True), mtime=0)
        wrapper = None
    else:
        artifact = b"synthetic npm platform archive"
        wrapper = install._LayoutMember("artifact/grok-1.0.52.tgz", 13, _sha(b"npm wrapper 1"))
    path = f"bin/{original.bundle.binary_name}"
    inventory = [{"path": path, "bytes": len(binary), "mode": "0555", "sha256": binary_sha}]
    rows: list[list[object]] = [
        ["bin", "dir", 0o755, 0, None],
        [path, "file", 0o555, len(binary), binary_sha],
    ]
    row = dataclasses.replace(
        original.bundle,
        artifact_bytes=len(artifact),
        artifact_sha256=_sha(artifact),
        installed_tree_sha256=_sha(_json(["brain.cli.tree.v1", rows])),
    )
    layout = dataclasses.replace(
        original, bundle=row, binary_bytes=len(binary), binary_sha256=binary_sha, wrapper=wrapper
    )
    manifest: dict[str, object] = {
        "format": "trader.cli-bundle.v1",
        "provider": layout.provider,
        "version": layout.version,
        "platform": "linux-arm64",
        "artifact_path": row.artifact_member,
        "artifact_format": layout.artifact_format,
        "artifact_bytes": len(artifact),
        "artifact_sha256": _sha(artifact),
        "tree_format": "trader.cli-tree.v1",
        "tree_inventory": inventory,
        "tree_sha256": _sha(_json({"format": "trader.cli-tree.v1", "files": inventory}) + b"\n"),
        "installed_tree_format": "brain.cli.tree.v1",
        "candidate_installed_tree_inventory": rows,
        "candidate_installed_tree_sha256": row.installed_tree_sha256,
        "qualification": "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN",
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }
    entries = [_entry(row.artifact_member, artifact)]
    if wrapper is None:
        manifest.update(
            member_name=layout.binary_member, binary_bytes=len(binary), binary_sha256=binary_sha
        )
    else:
        manifest.update(
            decoded_binary_path=layout.binary_member,
            decoded_binary_bytes=len(binary),
            decoded_binary_sha256=binary_sha,
            decoded_binary_measured=True,
            artifact_preparation_complete=True,
            decoded_provenance="HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX",
            payload_encoding="brotli",
            installable=False,
            open_reason="INSTALLATION_AND_RUNTIME_OPEN",
            npm_packages=[
                {
                    "artifact_path": wrapper.name,
                    "bytes": wrapper.size,
                    "sha256": wrapper.sha256,
                    "integrity_verified": True,
                    "role": "wrapper",
                },
                {
                    "artifact_path": row.artifact_member,
                    "bytes": len(artifact),
                    "sha256": _sha(artifact),
                    "integrity_verified": True,
                    "role": "platform",
                },
            ],
        )
        entries.extend(
            (_entry(wrapper.name, b"npm wrapper 1"), _entry(layout.binary_member, binary))
        )
    entries.append(_entry("manifest.json", _json(manifest)))
    fixture = _Fixture(layout, binary, manifest, (), b"")
    return _repack(fixture, tuple(sorted(entries, key=lambda entry: entry[0].name)))


def _decode(fixture: _Fixture, monkeypatch: pytest.MonkeyPatch) -> tuple[str, bytes]:
    layout = fixture.layout
    monkeypatch.setattr(install, "_PREPARED_LAYOUTS", {(layout.provider, layout.version): layout})
    return install._private_layout_data(fixture.bundle, layout.provider, layout.version)


@pytest.mark.parametrize("kind", ["flat", "grok"])
def test_private_layout_decodes_only_data(
    kind: _LayoutKind, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _fixture(kind)
    assert _decode(fixture, monkeypatch) == (_sha(fixture.archive), fixture.binary)
    assert fixture.manifest["installed_tree_measured"] is False
    assert fixture.manifest["signature_verified"] is False
    assert fixture.manifest["installed"] is False
    assert fixture.manifest["executed"] is False
    with pytest.raises(install.CliInstallError, match=r"^BUNDLE_NOT_APPROVED$"):
        install.verify_bundle(fixture.bundle, fixture.layout.provider, fixture.layout.version)


@pytest.mark.parametrize("key", list(install._PREPARED_LAYOUTS))
def test_public_approval_precedes_every_prepared_codec(
    key: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*_args: object) -> bytes:
        pytest.fail("unapproved provider reached a codec")

    monkeypatch.setattr(install, "_gunzip", forbidden)
    monkeypatch.setattr(install, "_private_layout_data", forbidden)
    with pytest.raises(install.CliInstallError, match=r"^BUNDLE_NOT_APPROVED$"):
        install.verify_bundle(b"not even gzip", *key)
    assert set(install._APPROVED) == {("claude_cli", "2.1.292")}


def test_public_mismatched_row_refuses_before_codec(monkeypatch: pytest.MonkeyPatch) -> None:
    fixture = _fixture("flat")
    key = (fixture.layout.provider, fixture.layout.version)
    monkeypatch.setattr(install, "_PREPARED_LAYOUTS", {key: fixture.layout})
    monkeypatch.setattr(
        install, "_APPROVED", {key: dataclasses.replace(fixture.layout.bundle, tar_sha256="0" * 64)}
    )

    def forbidden(*_args: object) -> bytes:
        pytest.fail("mismatched IMAGE row reached codec")

    monkeypatch.setattr(install, "_private_layout_data", forbidden)
    with pytest.raises(install.CliInstallError, match=r"^BUNDLE_NOT_APPROVED$"):
        install.verify_bundle(fixture.bundle, *key)


def test_public_matching_grok_row_remains_data_only(monkeypatch: pytest.MonkeyPatch) -> None:
    fixture = _fixture("grok")
    key = (fixture.layout.provider, fixture.layout.version)
    monkeypatch.setattr(install, "_PREPARED_LAYOUTS", {key: fixture.layout})
    monkeypatch.setattr(install, "_APPROVED", {key: fixture.layout.bundle})

    def forbidden(*_args: object) -> None:
        pytest.fail("HOST_DATA_ONLY reached codec or VerifiedBundle")

    monkeypatch.setattr(install, "_gunzip", forbidden)
    monkeypatch.setattr(install, "_private_layout_data", forbidden)
    monkeypatch.setattr(install, "VerifiedBundle", forbidden)
    with pytest.raises(install.CliInstallError) as caught:
        install.verify_bundle(fixture.bundle, *key)
    assert caught.value.code == "BUNDLE_NOT_APPROVED"


@pytest.mark.parametrize("key", [("kimi_cli", "unknown"), ("unknown", "2.1.1")])
def test_private_unknown_descriptor_refuses(key: tuple[str, str]) -> None:
    with pytest.raises(install.CliInstallError, match=r"^BUNDLE_NOT_APPROVED$"):
        install._private_layout_data(b"unparsed", *key)


@pytest.mark.parametrize("kind", ["flat", "grok"])
@pytest.mark.parametrize(
    ("change", "code"),
    [
        ("name", "TAR_MEMBER_SET"),
        ("duplicate", "TAR_MEMBER_SET"),
        ("extra", "TAR_MEMBER_SET"),
        ("missing", "TAR_MEMBER_SET"),
        ("type", "TAR_MEMBER_TYPE"),
        ("mode", "TAR_MEMBER_META"),
        ("uid", "TAR_MEMBER_META"),
        ("gid", "TAR_MEMBER_META"),
        ("mtime", "TAR_MEMBER_META"),
        ("uname", "TAR_MEMBER_META"),
    ],
)
def test_private_outer_members_keep_existing_guards(
    kind: _LayoutKind, change: str, code: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _fixture(kind)
    entries = list(fixture.entries)
    header, content = entries[0]
    header = header.replace()
    if change == "name":
        header.name = "../escape"
    elif change == "duplicate":
        entries.insert(1, entries[0])
    elif change == "extra":
        entries.append(_entry("extra", b"extra"))
    elif change == "missing":
        entries.pop()
    elif change == "type":
        header.type, header.linkname = tarfile.SYMTYPE, "/outside"
    elif change == "uname":
        header.uname = "foreign"
    else:
        setattr(header, change, 1)
    entries[0] = header, content
    with pytest.raises(install.CliInstallError, match=f"^{code}$"):
        _decode(_repack(fixture, tuple(entries)), monkeypatch)


@pytest.mark.parametrize("kind", ["flat", "grok"])
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider", "other"),
        ("version", "other"),
        ("artifact_sha256", "0" * 64),
        ("tree_sha256", "0" * 64),
        ("installed_tree_measured", True),
        ("signature_verified", True),
        ("installed", True),
        ("executed", True),
        ("tree_inventory", []),
        ("candidate_installed_tree_inventory", []),
        ("installable", True),
        ("executed", 0),
    ],
)
def test_private_manifest_binding_and_false_runtime_claims(
    kind: _LayoutKind, field: str, value: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _fixture(kind)
    altered = _changed_manifest(fixture, {**fixture.manifest, field: value})
    with pytest.raises(install.CliInstallError, match=r"^MANIFEST_BINDING$"):
        _decode(altered, monkeypatch)


@pytest.mark.parametrize("field", ["decoded_provenance", "payload_encoding", "open_reason"])
def test_grok_retains_host_data_provenance(field: str, monkeypatch: pytest.MonkeyPatch) -> None:
    fixture = _fixture("grok")
    altered = _changed_manifest(fixture, {**fixture.manifest, field: "Linux qualified"})
    with pytest.raises(install.CliInstallError, match=r"^MANIFEST_BINDING$"):
        _decode(altered, monkeypatch)


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize(
    ("field", "value"),
    [("sha256", "0" * 64), ("bytes", 1), ("integrity_verified", False), ("role", "other")],
)
def test_grok_binds_both_npm_input_identities(
    index: int, field: str, value: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _fixture("grok")
    packages = [
        dict(row) for row in cast("list[dict[str, object]]", fixture.manifest["npm_packages"])
    ]
    packages[index][field] = value
    altered = _changed_manifest(fixture, {**fixture.manifest, "npm_packages": packages})
    with pytest.raises(install.CliInstallError, match=r"^MANIFEST_BINDING$"):
        _decode(altered, monkeypatch)


@pytest.mark.parametrize("member", ["wrapper", "platform", "decoded"])
def test_grok_hashes_every_payload(member: str, monkeypatch: pytest.MonkeyPatch) -> None:
    fixture = _fixture("grok")
    layout = fixture.layout
    assert layout.wrapper is not None
    selected = {
        "wrapper": layout.wrapper.name,
        "platform": layout.bundle.artifact_member,
        "decoded": layout.binary_member,
    }[member]
    entries = tuple(
        _entry(header.name, bytes([content[0] ^ 1]) + content[1:])
        if header.name == selected
        else (header, content)
        for header, content in fixture.entries
    )
    with pytest.raises(install.CliInstallError, match=r"^ARTIFACT_DIGEST$"):
        _decode(_repack(fixture, entries), monkeypatch)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ("uid", "TAR_MEMBER_META"),
        ("type", "TAR_MEMBER_META"),
        ("name", "TAR_MEMBER_META"),
        ("extra", "TAR_TRAILING_DATA"),
        ("second-gzip", "GZIP_SECOND_MEMBER"),
        ("tail", "GZIP_TRAILING_BYTES"),
        ("truncated", "GZIP_TRUNCATED"),
    ],
)
def test_flat_vendor_single_member_is_literal_and_bounded(
    change: str, code: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _fixture("flat")
    artifact = fixture.entries[0][1]
    if change in {"uid", "type", "name", "extra"}:
        with tarfile.open(fileobj=io.BytesIO(artifact), mode="r:gz") as source:
            header = source.getmembers()[0]
        if change == "uid":
            header.uid += 1
        elif change == "name":
            header.name = "../escape"
        elif change == "type":
            header.type, header.linkname = tarfile.SYMTYPE, "/outside"
        members = [(header, fixture.binary)]
        if change == "extra":
            members.append(_entry("unlisted", b"extra"))
        artifact = gzip.compress(_tar(tuple(members), vendor=True), mtime=0)
    elif change == "second-gzip":
        artifact += gzip.compress(b"second", mtime=0)
    elif change == "tail":
        artifact += b"not gzip"
    else:
        artifact = artifact[:-5]
    row = dataclasses.replace(
        fixture.layout.bundle, artifact_bytes=len(artifact), artifact_sha256=_sha(artifact)
    )
    fixture = dataclasses.replace(fixture, layout=dataclasses.replace(fixture.layout, bundle=row))
    entries = (_entry(row.artifact_member, artifact), fixture.entries[1])
    with pytest.raises(install.CliInstallError, match=f"^{code}$"):
        _decode(_repack(fixture, entries), monkeypatch)


def test_private_tar_identity_refuses_before_member_codec(monkeypatch: pytest.MonkeyPatch) -> None:
    fixture = _fixture("flat")
    archive = fixture.archive[:-1] + b"x"
    altered = dataclasses.replace(fixture, archive=archive)
    with pytest.raises(install.CliInstallError, match=r"^TAR_DIGEST$"):
        _decode(altered, monkeypatch)
