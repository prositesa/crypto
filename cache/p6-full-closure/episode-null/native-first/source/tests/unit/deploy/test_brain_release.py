# Existing deploy tests use namespace imports without a test package initializer.
# ruff: noqa: INP001
"""IMAGE reader controls with REAL existing-vault Ed25519 signatures and OpenSSL.

Ordinary tests run as the official UID1000, never rewrite production roots, read
credentials, fake signature verification, invoke providers or download wheels.
Actual root+read-only mount/offline install/restart checks remain native IMAGE
acceptance; these tests do not relabel those obligations as passed.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import tarfile
from dataclasses import replace
from pathlib import Path

import pytest
from deploy.router import brain_release as owner
from tests.safebox.attestd.test_export import manifest_for, sample_archive, signed, tar_for
from tests.safebox.vault.test_writer_runtime import NAMESPACE, World, synthetic_keys, world
from tests.safebox.vault.writer_support import ManualClock

from trader_safebox.approve.keys import ApprovalKeyProducer
from trader_safebox.attestd.export import canonical_statement, create_signed_export
from trader_safebox.vault.filevault import FileVault
from trader_safebox.vault.keys import KeyManager

__all__ = ("world",)


def snapshot(world: World, monkeypatch: pytest.MonkeyPatch) -> owner.ExportSnapshot:
    result = signed(world, monkeypatch)
    return owner.ExportSnapshot(
        result.archive,
        result.manifest,
        result.statement,
        result.signature,
        result.public_key_pem,
        result.fingerprint,
    )


def test_existing_producer_and_standalone_image_verify_same_wire_and_real_signature(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    copied = snapshot(world, monkeypatch)
    verified = owner.verify_snapshot(copied)
    assert verified.sv == "fixture-1"
    assert verified.sequence == 1
    assert verified.bundle_sha256 == hashlib.sha256(copied.archive).hexdigest()
    assert (
        verified.table_sha256
        == hashlib.sha256(dict(verified.contents)[owner.TABLE_PATH]).hexdigest()
    )
    assert owner._statement(copied.statement) == (
        verified.sv,
        verified.bundle_sha256,
        verified.sequence,
    )
    assert copied.statement == canonical_statement(
        verified.sv, verified.bundle_sha256, verified.sequence
    )


@pytest.mark.parametrize(
    "field", ["signature", "statement", "archive", "manifest", "fingerprint", "public_key_pem"]
)
def test_any_changed_shared_copy_is_refused_by_real_verifier(
    world: World, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    copied = snapshot(world, monkeypatch)
    original = getattr(copied, field)
    changed = bytes([original[0] ^ 1]) + original[1:]
    with pytest.raises(owner.ReleaseError):
        owner.verify_snapshot(replace(copied, **{field: changed}))
    assert getattr(copied, field) == original


@pytest.mark.parametrize(
    "mutation", ["duplicate", "extra", "noncanonical", "bool", "lower_hex", "missing_lf"]
)
def test_statement_is_closed_and_exactly_canonical(
    world: World, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    copied = snapshot(world, monkeypatch)
    data = json.loads(copied.statement)
    if mutation == "duplicate":
        statement = copied.statement.replace(b'{"bundle', b'{"seq":1,"bundle')
    elif mutation == "extra":
        statement = copied.statement.replace(b"}\n", b',"verified":true}\n')
    elif mutation == "noncanonical":
        statement = json.dumps(data, sort_keys=True).encode("ascii") + b"\n"
    elif mutation == "bool":
        statement = copied.statement.replace(b'"seq":1', b'"seq":true')
    elif mutation == "lower_hex":
        statement = copied.statement.replace(data["bundle_sha256"].encode("ascii"), b"A" * 64)
    else:
        statement = copied.statement.removesuffix(b"\n")
    with pytest.raises(owner.ReleaseError):
        owner.verify_snapshot(replace(copied, statement=statement))


def test_valid_second_vault_key_is_genuine_but_not_the_same_identity(
    world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    copied = snapshot(world, monkeypatch)
    verified = owner.verify_snapshot(copied)
    # Remove the RFC8032 generator override before creating a second real pair.
    monkeypatch.undo()
    # A different fixed producer label may not replace 'approval'; rotate via an
    # isolated second vault, not via a public-key-shaped string or approval flag.
    directory = tmp_path / "second-vault"
    directory.mkdir(mode=0o700)
    clock = ManualClock(100)
    vault = FileVault.create(
        str(directory), synthetic_keys(), expected_uid=os.getuid(), namespace=NAMESPACE, clock=clock
    )
    producer = ApprovalKeyProducer(KeyManager(vault, clock))
    producer.create()
    second = create_signed_export(
        copied.archive, copied.manifest, sv="fixture-1", sequence=2, producer=producer
    )
    changed = owner.ExportSnapshot(
        second.archive,
        second.manifest,
        second.statement,
        second.signature,
        second.public_key_pem,
        second.fingerprint,
    )
    assert owner.verify_snapshot(changed).fingerprint != verified.fingerprint


def test_archive_rejects_valid_hash_for_traversal_or_unlisted_payload() -> None:
    for name in ("../outside", "/absolute", "src\\bad.py", "src//bad.py", "unlisted.py"):
        files = {owner.TABLE_PATH: b"table"}
        manifest = manifest_for(files)
        archive = tar_for({**files, owner.MANIFEST_PATH: manifest, name: b"bad"})
        with pytest.raises(owner.ReleaseError):
            owner._archive(archive, manifest)


@pytest.mark.parametrize(
    "fault", ["duplicate", "symlink", "pax", "trailing", "missing", "extra_directory"]
)
def test_archive_rejects_ambiguous_or_hidden_members(fault: str) -> None:
    original, manifest = sample_archive()
    if fault == "trailing":
        candidate = original + original
    else:
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:", format=tarfile.PAX_FORMAT) as opened:
            with tarfile.open(fileobj=io.BytesIO(original), mode="r:") as source:
                for member in source:
                    if fault == "missing" and member.name == owner.TABLE_PATH:
                        continue
                    opened.addfile(member, source.extractfile(member))
            if fault != "missing":
                member = tarfile.TarInfo(owner.TABLE_PATH if fault == "duplicate" else "extra")
                if fault == "symlink":
                    member.type, member.linkname = tarfile.SYMTYPE, "../outside"
                elif fault == "pax":
                    member.pax_headers = {"comment": "hidden metadata"}
                elif fault == "extra_directory":
                    member.type = tarfile.DIRTYPE
                opened.addfile(member)
        candidate = stream.getvalue()
    with pytest.raises(owner.ReleaseError):
        owner._archive(candidate, manifest)


def test_image_reader_refuses_nonroot_before_any_shared_or_private_read() -> None:
    assert os.geteuid() == 1000
    with pytest.raises(owner.ReleaseError, match="IMAGE root required"):
        owner.load_verified_release()
    with pytest.raises(owner.ReleaseError, match="IMAGE root required"):
        owner.read_export()


@pytest.mark.parametrize("fault", ["symlink", "hardlink", "fifo", "too_large"])
def test_bounded_sf1_copy_refuses_native_special_entries(tmp_path: Path, fault: str) -> None:
    path = tmp_path / "candidate"
    if fault == "symlink":
        (tmp_path / "target").write_bytes(b"target")
        path.symlink_to("target")
    elif fault == "hardlink":
        (tmp_path / "target").write_bytes(b"target")
        path.hardlink_to(tmp_path / "target")
    elif fault == "fifo":
        os.mkfifo(path)
    else:
        path.write_bytes(b"over-cap")
    directory = owner._directory_fd(tmp_path)
    try:
        with pytest.raises((owner.ReleaseError, OSError)):
            owner._copy_at(directory, "candidate", 1)
    finally:
        os.close(directory)


def test_fd_snapshot_does_not_reopen_replaced_shared_name(tmp_path: Path) -> None:
    original = tmp_path / "entry"
    original.write_bytes(b"copied")
    directory = owner._directory_fd(tmp_path)
    try:
        copied = owner._copy_at(directory, "entry", 64)
        original.write_bytes(b"replacement")
        assert copied == b"copied"
        assert original.read_bytes() == b"replacement"
    finally:
        os.close(directory)


def test_actual_safebox_lock_has_only_four_runtime_dependencies() -> None:
    lock = Path(__file__).resolve().parents[3] / "deps/locks/safebox.lock"
    assert owner._dependencies(lock.read_bytes()) == {
        "cffi": "2.1.1",
        "cryptography": "50.0.2",
        "pycparser": "3.0",
        "websockets": "17.2",
    }
    with pytest.raises(owner.ReleaseError):
        owner._dependencies(lock.read_bytes() + b"https://untrusted.invalid/a.whl\n")


def test_real_signed_sequence_refuses_downgrade_and_equal_sequence_different_bundle(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    copied = snapshot(world, monkeypatch)
    verified = owner.verify_snapshot(copied)
    owner._check_sequence(verified, copied.statement)
    newer = canonical_statement(verified.sv, verified.bundle_sha256, verified.sequence + 1)
    with pytest.raises(owner.ReleaseError, match="SAFEBOX release sequence refused"):
        owner._check_sequence(verified, newer)
    collision = canonical_statement(verified.sv, "0" * 64, verified.sequence)
    with pytest.raises(owner.ReleaseError, match="SAFEBOX release sequence refused"):
        owner._check_sequence(verified, collision)
    other_version = canonical_statement("another-slot", verified.bundle_sha256, verified.sequence)
    with pytest.raises(owner.ReleaseError, match="SAFEBOX release sequence refused"):
        owner._check_sequence(verified, other_version)


def test_higher_sequence_allows_parent_version_only_under_real_new_signature(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    copied = snapshot(world, monkeypatch)
    producer = ApprovalKeyProducer(KeyManager(world.vault, world.clock))
    signed_parent = create_signed_export(
        copied.archive, copied.manifest, sv="parent-slot", sequence=2, producer=producer
    )
    parent = owner.verify_snapshot(
        owner.ExportSnapshot(
            signed_parent.archive,
            signed_parent.manifest,
            signed_parent.statement,
            signed_parent.signature,
            signed_parent.public_key_pem,
            signed_parent.fingerprint,
        )
    )
    owner._check_sequence(parent, copied.statement)
    assert parent.sv == "parent-slot"
    assert parent.sequence == 2


def test_manifest_lock_rows_match_the_actual_signed_lock_hashes() -> None:
    root = Path(__file__).resolve().parents[3]
    manifest = (root / "src/trader_safebox/data/MANIFEST.toml").read_bytes()
    lock = (root / owner.LOCK_PATH).read_bytes()
    owner._check_lock_rows({owner.LOCK_PATH: lock}, manifest)
    changed = lock.replace(b"cffi==2.1.1", b"cffi==2.1.2")
    with pytest.raises(owner.ReleaseError):
        owner._check_lock_rows({owner.LOCK_PATH: changed}, manifest)


def test_receipt_schema_matches_helper_and_is_only_internal_result(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    verified = owner.verify_snapshot(snapshot(world, monkeypatch))
    receipt = json.loads(owner._receipt(verified))
    assert receipt == {
        "format": 1,
        "sv": verified.sv,
        "seq": verified.sequence,
        "bundle_sha256": verified.bundle_sha256,
        "table_sha256": verified.table_sha256,
    }
    with pytest.raises(owner.ReleaseError):
        owner.verify_snapshot(
            owner.ExportSnapshot(b"", b"", owner._receipt(verified), b"", b"", b"")
        )
