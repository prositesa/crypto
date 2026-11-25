"""Step-8 primitives use a real isolated FileVault/Ed25519 producer, never an approval flag."""

from __future__ import annotations

import hashlib
import io
import json
import tarfile
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox.vault.test_keys import FINGERPRINT, known
from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.approve.keys import ApprovalKeyProducer
from trader_safebox.attestd import export as owner
from trader_safebox.vault.errors import KeyNotFoundError
from trader_safebox.vault.keys import KeyManager

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ("world",)


def manifest_for(files: dict[str, bytes]) -> bytes:
    return (
        "format = 1\n\n"
        + "\n".join(
            "[[file]]\n"
            f"path = {json.dumps(name)}\n"
            'kind = "FILE"\n'
            f'sha256 = "{hashlib.sha256(data).hexdigest()}"\n'
            for name, data in sorted(files.items())
        )
    ).encode("ascii")


def tar_for(files: dict[str, bytes]) -> bytes:
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:", format=tarfile.USTAR_FORMAT) as archive:
        for name, data in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    return stream.getvalue()


def sample_archive() -> tuple[bytes, bytes]:
    files = {
        owner.TABLE_PATH: b"format = 1\n# synthetic table, never a production profile\n",
        "src/trader_safebox/__init__.py": b'"""Synthetic package."""\n',
    }
    manifest = manifest_for(files)
    return tar_for({**files, owner.MANIFEST_PATH: manifest}), manifest


def signed(world: World, monkeypatch: pytest.MonkeyPatch) -> owner.SignedExport:
    archive, manifest = sample_archive()
    producer = ApprovalKeyProducer(known(world, monkeypatch))
    producer.create()
    return owner.create_signed_export(
        archive, manifest, sv="fixture-1", sequence=1, producer=producer
    )


def test_actual_approval_signer_canonical_wire_and_der_fingerprint(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = signed(world, monkeypatch)
    assert result.statement == (
        '{"bundle_sha256":"'
        + hashlib.sha256(result.archive).hexdigest()
        + '","seq":1,"sv":"fixture-1"}\n'
    ).encode("ascii")
    assert result.fingerprint == (FINGERPRINT + "\n").encode("ascii")
    public = load_pem_public_key(result.public_key_pem)
    assert isinstance(public, Ed25519PublicKey)
    public.verify(result.signature, result.statement)
    assert len(result.signature) == 64
    assert world.vault.names() == ("key_approval_meta", "key_approval_private")


def test_sign_export_never_creates_missing_approval_key(world: World) -> None:
    archive, manifest = sample_archive()
    before = (world.directory / "vault.tv1").read_bytes()
    with pytest.raises(KeyNotFoundError):
        owner.create_signed_export(
            archive,
            manifest,
            sv="fixture-1",
            sequence=1,
            producer=ApprovalKeyProducer(KeyManager(world.vault, world.clock)),
        )
    assert (world.directory / "vault.tv1").read_bytes() == before
    assert world.vault.names() == ()


@pytest.mark.parametrize("sequence", [True, False, 0, -1, 2**63])
def test_canonical_statement_refuses_non_monotonic_domain(sequence: int) -> None:
    with pytest.raises(owner.ExportError, match="SAFEBOX_EXPORT_REFUSED"):
        owner.canonical_statement("fixture-1", "a" * 64, sequence)


@pytest.mark.parametrize("sv", ["", ".", "..", "../one", "/one", "two\\one", "عربي", "a" * 65])
def test_canonical_statement_refuses_non_flat_version(sv: str) -> None:
    with pytest.raises(owner.ExportError):
        owner.canonical_statement(sv, "a" * 64, 1)


def test_all_manifest_files_and_exact_intrinsic_manifest_are_checked() -> None:
    archive, manifest = sample_archive()
    result = dict(owner.validate_archive(archive, manifest))
    assert result[owner.MANIFEST_PATH] == manifest
    assert set(result) == {owner.MANIFEST_PATH, owner.TABLE_PATH, "src/trader_safebox/__init__.py"}
    with pytest.raises(owner.ExportError):
        owner.validate_archive(archive, manifest + b"\n")


@pytest.mark.parametrize(
    "fault", ["extra", "missing", "wrong_hash", "duplicate_row", "self_row", "extra_dir"]
)
def test_archive_closed_set_and_manifest_refusals(fault: str) -> None:
    files = {owner.TABLE_PATH: b"synthetic"}
    manifest = manifest_for(files)
    entries = {**files, owner.MANIFEST_PATH: manifest}
    if fault == "extra":
        entries["unexpected.py"] = b"unlisted"
    elif fault == "missing":
        del entries[owner.TABLE_PATH]
    elif fault == "wrong_hash":
        entries[owner.TABLE_PATH] = b"changed"
    elif fault == "duplicate_row":
        manifest += manifest.split(b"\n\n", 1)[1]
        entries[owner.MANIFEST_PATH] = manifest
    elif fault == "self_row":
        manifest = manifest_for({**files, owner.MANIFEST_PATH: b"cannot hash itself"})
        entries[owner.MANIFEST_PATH] = manifest
    else:
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:", format=tarfile.USTAR_FORMAT) as opened:
            for name, data in entries.items():
                member = tarfile.TarInfo(name)
                member.size = len(data)
                opened.addfile(member, io.BytesIO(data))
            directory = tarfile.TarInfo("unlisted_directory")
            directory.type = tarfile.DIRTYPE
            opened.addfile(directory)
        with pytest.raises(owner.ExportError):
            owner.validate_archive(stream.getvalue(), manifest)
        return
    with pytest.raises(owner.ExportError):
        owner.validate_archive(tar_for(entries), manifest)


@pytest.mark.parametrize(
    "member_type", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.CHRTYPE]
)
def test_links_special_members_and_duplicate_names_are_refused(member_type: bytes) -> None:
    archive, manifest = sample_archive()
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:", format=tarfile.USTAR_FORMAT) as opened:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as source:
            for member in source:
                opened.addfile(member, source.extractfile(member))
        member = tarfile.TarInfo(owner.TABLE_PATH)
        member.type = member_type
        member.linkname = "../outside"
        opened.addfile(member)
    with pytest.raises(owner.ExportError):
        owner.validate_archive(stream.getvalue(), manifest)


def test_exact_publisher_uses_sf1_and_keeps_source_bytes(
    world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result = signed(world, monkeypatch)
    events: list[str] = []
    outcomes = owner.publish_export(tmp_path, result, nonce="a" * 32, security_event=events.append)
    assert len(outcomes) == 6
    assert all(outcome.published is True and outcome.directory_synced for outcome in outcomes)
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir() if path.is_file()} == dict(
        result.files()
    )
    assert not events


def test_failed_publisher_stops_before_statement_marker_and_retains_partial_bytes(
    world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result = signed(world, monkeypatch)
    # Native SF1 collision, not a mocked success or injected approval result.
    collision = tmp_path / (".export-" + "b" * 32 + "-MANIFEST.toml")
    collision.write_bytes(b"original interrupted bytes")
    with pytest.raises(ValueError, match="SF1_TEMP_COLLISION"):
        owner.publish_export(tmp_path, result, nonce="b" * 32, security_event=lambda _: None)
    assert collision.read_bytes() == b"original interrupted bytes"
    assert (tmp_path / "release.tar").read_bytes() == result.archive
    assert not (tmp_path / "statement.json").exists()


def test_changed_statement_cannot_reuse_original_signature(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = signed(world, monkeypatch)
    changed = replace(result, statement=result.statement.replace(b'"seq":1', b'"seq":2'))
    public = load_pem_public_key(changed.public_key_pem)
    assert isinstance(public, Ed25519PublicKey)
    with pytest.raises(InvalidSignature):
        public.verify(changed.signature, changed.statement)


@pytest.mark.parametrize(
    "fault",
    [
        "checksum",
        "name_nul_tail",
        "magic",
        "data_padding",
        "header_padding",
        "base256",
        "short_end",
    ],
)
def test_strict_ustar_rejects_ambiguous_headers_padding_and_truncation(fault: str) -> None:
    archive, manifest = sample_archive()
    altered = bytearray(archive)
    if fault == "checksum":
        altered[100] ^= 1
    elif fault == "name_nul_tail":
        end = altered[:100].index(0)
        altered[end + 1] = ord("x")
    elif fault == "magic":
        altered[257] = ord("x")
    elif fault == "data_padding":
        size = int(bytes(altered[124:136]).rstrip(b"\x00 "), 8)
        assert size % 512
        altered[512 + size] = 1
    elif fault == "header_padding":
        altered[501] = 1
    elif fault == "base256":
        altered[124] = 0x80
    else:
        assert altered[-1024:] == bytes(1024)
        altered = altered[:512]
    if fault not in {"checksum", "data_padding", "short_end"}:
        altered[148:156] = b" " * 8
        altered[148:156] = f"{sum(altered[:512]):06o}\0 ".encode("ascii")
    with pytest.raises(owner.ExportError):
        owner.validate_archive(bytes(altered), manifest)


def test_ustar_prefix_and_listed_directory_preserve_exact_payload() -> None:
    name = "src/trader_safebox/" + "nested/" * 12 + "entry.py"
    files = {owner.TABLE_PATH: b"synthetic table", name: b"synthetic source"}
    manifest = manifest_for(files)
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:", format=tarfile.USTAR_FORMAT) as archive:
        directory = tarfile.TarInfo("src/trader_safebox/")
        directory.type = tarfile.DIRTYPE
        archive.addfile(directory)
        for path, content in {**files, owner.MANIFEST_PATH: manifest}.items():
            entry = tarfile.TarInfo(path)
            entry.size = len(content)
            archive.addfile(entry, io.BytesIO(content))
    assert dict(owner.validate_archive(stream.getvalue(), manifest)) == {
        **files,
        owner.MANIFEST_PATH: manifest,
    }
