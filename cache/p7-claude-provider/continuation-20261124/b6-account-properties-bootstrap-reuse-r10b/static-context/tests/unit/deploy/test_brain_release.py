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
import secrets
import stat
import sys
import tarfile
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Self

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from deploy.router import brain_release as owner
from tests.safebox.attestd.test_export import manifest_for, sample_archive, signed, tar_for
from tests.safebox.vault.test_keys import SEED
from tests.safebox.vault.test_writer_runtime import NAMESPACE, World, synthetic_keys, world
from tests.safebox.vault.writer_support import ManualClock

from trader_safebox.approve.keys import ApprovalKeyProducer
from trader_safebox.attestd.export import canonical_statement, create_signed_export
from trader_safebox.vault.filevault import FileVault
from trader_safebox.vault.keys import KeyManager

if TYPE_CHECKING:
    from collections.abc import Callable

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


def test_recovery_identity_fence_refuses_replaced_name_without_overwriting(tmp_path: Path) -> None:
    original = tmp_path / "entry"
    original.write_bytes(b"original")
    details = original.lstat()
    replacement = tmp_path / "replacement"
    replacement.write_bytes(b"replacement")
    replacement.replace(original)
    directory = owner._directory_fd(tmp_path)
    try:
        with pytest.raises(owner.ReleaseError):
            owner._same_entry(directory, "entry", details)
        assert original.read_bytes() == b"replacement"
    finally:
        os.close(directory)


def test_recovery_private_transition_never_repins_or_drops_highwater() -> None:
    with pytest.raises(owner.ReleaseError, match="approval key changed"):
        owner._private_transition("approval.pin", b"new", b"old")
    current = canonical_statement("fixture-2", "a" * 64, 2)
    lower = canonical_statement("fixture-1", "b" * 64, 1)
    with pytest.raises(owner.ReleaseError, match="sequence refused"):
        owner._private_transition("release.highwater", lower, current)
    owner._private_transition("release.highwater", current, lower)
    with pytest.raises(owner.ReleaseError):
        owner._private_transition("unknown", b"data", None)


def test_root_recovery_command_refuses_official_nonroot_before_files() -> None:
    assert os.geteuid() == 1000
    with pytest.raises(owner.ReleaseError, match="IMAGE root required"):
        _root_recovery_controls()


def _root_snapshot(sv: str = "fixture-1", sequence: int = 1) -> owner.ExportSnapshot:
    """Public RFC8032 fixture in memory; no account/key file or production key is read."""
    archive, manifest = sample_archive()
    private = Ed25519PrivateKey.from_private_bytes(SEED)
    public = private.public_key()
    der = public.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    statement = canonical_statement(sv, hashlib.sha256(archive).hexdigest(), sequence)
    return owner.ExportSnapshot(
        archive,
        manifest,
        statement,
        private.sign(statement),
        public.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo),
        (hashlib.sha256(der).hexdigest() + "\n").encode("ascii"),
    )


class _RootCase:
    """Supplemental real-root fixture in its own /run subtree; all failure bytes retained."""

    def __init__(self, base: Path, label: str) -> None:
        self.root = base / label
        self.root.mkdir(mode=0o755)
        self.root.chmod(0o755)
        self.brain = self.root / "brain"
        self.brain.mkdir(mode=0o700)
        self.brain.chmod(0o700)
        self.trust = self.brain / "trust"
        self.trust.mkdir(mode=0o700)
        self.trust.chmod(0o700)
        self.install = self.root / "install"
        self.install.mkdir(mode=0o755)
        self.install.chmod(0o755)
        self.patch = pytest.MonkeyPatch()
        self.patch.setattr(owner, "TRUST_ROOT", self.trust)
        self.patch.setattr(owner, "INSTALL_ROOT", self.install)
        self.snapshot = _root_snapshot()
        self.verified = owner.verify_snapshot(self.snapshot)  # Real OpenSSL signature verification.

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        self.patch.undo()

    def pin(self) -> None:
        owner._pin_and_sequence(self.verified)

    def slot(self, copied: owner.ExportSnapshot | None = None) -> tuple[Path, owner._Verified]:
        copied = self.snapshot if copied is None else copied
        verified = owner.verify_snapshot(copied)
        slot = self.install / verified.sv
        owner._make_directory(slot)
        owner._write_contents(slot, verified, copied)
        owner._new_file(slot / "root.trust.json", owner._receipt(verified))
        return slot, verified


def _must_hold(operation: Callable[[], object]) -> None:
    with pytest.raises((owner.ReleaseError, OSError)):
        operation()


class _ReachedExportError(RuntimeError):
    """Stop before external producer input; never a mocked successful verification."""


def _root_export_stop() -> owner.ExportSnapshot:
    raise _ReachedExportError("actual root custody reached export boundary")


def _root_pin_controls(base: Path) -> list[str]:
    results: list[str] = []
    for mode in (0o400, 0o600):
        with _RootCase(base, f"pin-{mode:o}") as case:
            pending = case.trust / ".approval.pin.pending"
            owner._new_file(pending, case.snapshot.fingerprint, mode)
            inode = pending.lstat().st_ino
            case.pin()
            assert (case.trust / "approval.pin").lstat().st_ino == inode
            assert stat.S_IMODE((case.trust / "approval.pin").lstat().st_mode) == 0o400
            assert (case.trust / "approval.pin").read_bytes() == case.snapshot.fingerprint
            assert not pending.exists()
            results.append(f"legacy-pin-complete-{mode:o}")
    with _RootCase(base, "private-layout") as case:
        owner._private_directory(case.trust)
        _must_hold(lambda: owner._root_directory(case.trust))
        case.pin()
        assert stat.S_IMODE(case.brain.lstat().st_mode) == 0o700
        assert stat.S_IMODE(case.trust.lstat().st_mode) == 0o700
        case.patch.setattr(owner, "read_export", _root_export_stop)
        with pytest.raises(_ReachedExportError, match="reached export boundary"):
            owner.load_verified_release()
        results.append("IR05-actual-root0700-private-layout-public-policy-held")
    with _RootCase(base, "unique-partial") as case:
        partial = case.trust / (".approval.pin." + "a" * 32 + ".pending")
        owner._new_file(partial, b"partial", 0o600)
        inode = partial.lstat().st_ino
        case.pin()
        assert partial.read_bytes() == b"partial"
        assert partial.lstat().st_ino == inode
        results.append("future-unique-partial-retained-new-verified-write")
    return results


def _root_pin_negatives(base: Path) -> list[str]:
    results: list[str] = []
    for fault in ("mismatch", "partial", "symlink", "hardlink", "writable", "nonroot"):
        with _RootCase(base, "pin-negative-" + fault) as case:
            pending = case.trust / ".approval.pin.pending"
            data = (
                b"other\n"
                if fault == "mismatch"
                else (b"partial" if fault == "partial" else case.snapshot.fingerprint)
            )
            if fault == "symlink":
                pending.symlink_to("missing")
            else:
                owner._new_file(pending, data)
                if fault == "hardlink":
                    (case.trust / "second-link").hardlink_to(pending)
                elif fault == "writable":
                    pending.chmod(0o666)
                elif fault == "nonroot":
                    os.chown(pending, 1000, 1000)
            before = pending.lstat()
            _must_hold(case.pin)
            assert pending.lstat().st_ino == before.st_ino
            assert not (case.trust / "approval.pin").exists()
            if fault != "symlink":
                assert pending.read_bytes() == data
            results.append("legacy-pin-" + fault + "-HELD-retained")
    return results


def _root_activation_controls(base: Path) -> list[str]:
    results: list[str] = []
    for pending_kind in ("highwater", "current"):
        with _RootCase(base, "activate-" + pending_kind) as case:
            case.pin()
            case.slot()
            pending = (
                case.trust / ".release.highwater.pending"
                if pending_kind == "highwater"
                else case.install / ".current.pending"
            )
            if pending_kind == "highwater":
                owner._new_file(pending, case.snapshot.statement, 0o400)
            else:
                pending.symlink_to(case.verified.sv)
            inode = pending.lstat().st_ino
            owner._activate(case.verified)
            final = (
                case.trust / "release.highwater"
                if pending_kind == "highwater"
                else case.install / "current"
            )
            assert final.lstat().st_ino == inode
            assert not pending.exists()
            current_inode = (case.install / "current").lstat().st_ino
            owner._activate(case.verified)
            assert (case.install / "current").lstat().st_ino == current_inode
            assert (case.trust / "release.highwater").read_bytes() == case.snapshot.statement
            results.append("legacy-" + pending_kind + "-resume-idempotent")
    with _RootCase(base, "after-highwater-before-current") as case:
        case.pin()
        _, old = case.slot()
        owner._activate(old)
        copied = _root_snapshot("fixture-2", 2)
        _, newer = case.slot(copied)
        owner._atomic_private("release.highwater", copied.statement)
        (case.install / ".current.pending").symlink_to(newer.sv)
        owner._activate(newer)
        assert (case.install / "current").readlink() == Path(newer.sv)
        assert (case.trust / "release.highwater").read_bytes() == copied.statement
        _must_hold(lambda: owner._pin_and_sequence(old))
        results.append("after-highwater-before-current-resume-no-downgrade")
    return results


def _root_activation_negatives(base: Path) -> list[str]:
    results: list[str] = []
    for fault in (
        "current-file",
        "current-dangling",
        "pending-other",
        "pending-file",
        "highwater-partial",
    ):
        with _RootCase(base, "activate-negative-" + fault) as case:
            case.pin()
            case.slot()
            path = case.install / ("current" if fault.startswith("current") else ".current.pending")
            if fault == "highwater-partial":
                path = case.trust / ".release.highwater.pending"
                owner._new_file(path, b"partial", 0o400)
            elif fault.endswith("file"):
                owner._new_file(path, b"unknown object")
            else:
                path.symlink_to("unlisted-slot")
            inode = path.lstat().st_ino
            _must_hold(lambda: owner._activate(case.verified))
            assert path.lstat().st_ino == inode
            assert not (case.trust / "release.highwater").exists()
            results.append(fault + "-HELD-retained")
    return results


def _root_receipt_controls(base: Path) -> list[str]:
    results: list[str] = []
    for fault in ("complete", "partial"):
        with _RootCase(base, "receipt-" + fault) as case:
            slot, _ = case.slot()
            verified = owner.verify_snapshot(_root_snapshot(sequence=2))
            desired = owner._receipt(verified)
            pending = slot / ".root.trust.json.pending"
            data = desired if fault == "complete" else b"partial"
            owner._new_file(pending, data)
            inode = pending.lstat().st_ino
            directory = owner._protected_fd(slot)
            try:
                previous = owner._owned_at(directory, "root.trust.json", frozenset({0o444}))
                assert previous is not None
                if fault == "complete":
                    owner._publish_owned(directory, "root.trust.json", desired, 0o444, previous)
                    assert (slot / "root.trust.json").lstat().st_ino == inode
                    assert (slot / "root.trust.json").read_bytes() == desired
                else:
                    with pytest.raises(owner.ReleaseError):
                        owner._publish_owned(directory, "root.trust.json", desired, 0o444, previous)
                    assert pending.read_bytes() == data
                    assert pending.lstat().st_ino == inode
                    assert (slot / "root.trust.json").read_bytes() == previous[0]
            finally:
                os.close(directory)
            results.append("receipt-refresh-" + fault)
    return results


def _root_stage_controls(base: Path) -> list[str]:
    with _RootCase(base, "partial-stage") as case:
        stage = case.install / (".staging-" + case.verified.sv)
        owner._make_directory(stage)
        owner._write_contents(stage, case.verified, case.snapshot)
        (stage / "venv").mkdir(mode=0o755)
        (stage / "venv/lib").mkdir(mode=0o755)
        (stage / "venv/lib64").symlink_to("lib")
        owner._new_file(stage / "venv/pyvenv.cfg", b"unqualified partial runtime", 0o600)
        inode = stage.lstat().st_ino
        owner._prepare_stage(stage, case.verified, case.snapshot)
        assert not list(stage.iterdir())
        assert stage.lstat().st_ino != inode
        retained = next(case.install.glob(".recovery-*"))
        assert (retained / "stage").lstat().st_ino == inode
        assert (retained / "stage/venv/pyvenv.cfg").read_bytes() == b"unqualified partial runtime"
        assert (retained / "stage/venv/lib64").readlink() == Path("lib")
        identity = json.loads((retained / "identity.json").read_text(encoding="utf-8"))
        assert identity["bundle_sha256"] == case.verified.bundle_sha256
        assert identity["runtime"] == "UNQUALIFIED_NOT_REUSED"
        assert identity["source_inode"] == inode
    return ["partial-stage-custody-quarantine-original-bytes-no-runtime-reuse"]


def _root_stage_negatives(base: Path) -> list[str]:
    results: list[str] = []
    for fault in ("wrong-signed-file", "unlisted", "symlink", "hardlink", "writable"):
        with _RootCase(base, "stage-negative-" + fault) as case:
            stage = case.install / (".staging-" + case.verified.sv)
            owner._make_directory(stage)
            owner._write_contents(stage, case.verified, case.snapshot)
            if fault == "wrong-signed-file":
                (stage / owner.TABLE_PATH).write_bytes(b"corrupt")
            elif fault == "unlisted":
                owner._new_file(stage / "unlisted", b"unlisted")
            elif fault == "symlink":
                (stage / "unknown-link").symlink_to("missing")
            elif fault == "hardlink":
                (stage / "second-link").hardlink_to(stage / owner.TABLE_PATH)
            else:
                (stage / owner.TABLE_PATH).chmod(0o666)
            inode = stage.lstat().st_ino
            with pytest.raises((owner.ReleaseError, OSError)):
                owner._prepare_stage(stage, case.verified, case.snapshot)
            assert stage.lstat().st_ino == inode
            assert not list(case.install.glob(".recovery-*"))
            results.append("stage-" + fault + "-HELD-retained")
    return results


def _root_recovery_controls() -> dict[str, object]:
    """Explicit ROOT-only command; no skip/uid bypass in the official pytest cohort.

    This checks recovery filesystem/crypto custody, not an offline venv build,
    complete load_verified_release acceptance, RouterOS or phase completion.
    Every synthetic fixture, quarantine and identity record stays in /run.
    """
    owner._root()
    base = Path("/run") / ("trader-brain-release-recovery-" + secrets.token_hex(16))
    base.mkdir(mode=0o755)
    base.chmod(0o755)
    results = [
        name
        for suite in (
            _root_pin_controls,
            _root_pin_negatives,
            _root_activation_controls,
            _root_activation_negatives,
            _root_receipt_controls,
            _root_stage_controls,
            _root_stage_negatives,
        )
        for name in suite(base)
    ]
    return {
        "status": "PASS",
        "scope": "IR02_IR05_RECOVERY_ONLY",
        "controls": results,
        "count": len(results),
        "retained_fixture": str(base),
        "runtime_build": "UNRUN",
    }


if __name__ == "__main__":
    if sys.argv[1:] != ["--root-recovery"]:
        raise SystemExit("explicit --root-recovery required")
    print(json.dumps(_root_recovery_controls(), sort_keys=True))  # noqa: T201 - explicit native receipt.
