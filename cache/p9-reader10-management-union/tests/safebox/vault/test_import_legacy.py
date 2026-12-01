"""Synthetic ciphertext with actual Linux FileVault ownership; no Root admission proof."""

import multiprocessing
import os
from pathlib import Path

import pytest

from tests.safebox.vault.writer_support import ManualClock
from trader_safebox.vault import filevault as storage
from trader_safebox.vault.errors import VaultExistsError, VaultStorageError, VaultUnavailableError
from trader_safebox.vault.filekeys import FileKeys
from trader_safebox.vault.filevault import FileVault
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.subkeys import derive
from trader_safebox.vault.vaultkey import VaultKey


def keys() -> FileKeys:
    master = VaultKey(b"I" * 32)
    try:
        return FileKeys(derive(master), None, ())
    finally:
        master.wipe()


def owner(path: Path, material: FileKeys, *, create: bool = False) -> FileVault:
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    factory = FileVault.create if create else FileVault
    return factory(
        str(path), material, expected_uid=os.getuid(), namespace="trader", clock=ManualClock(100)
    )


def source(path: Path, material: FileKeys) -> bytes:
    vault = owner(path, material, create=True)
    with Secret(b"synthetic public fixture") as value:
        vault.store("example", value)
    return (path / "vault.tv1").read_bytes()


def test_import_preserves_exact_ciphertext_generation_and_all_entries(tmp_path: Path) -> None:
    material = keys()
    image = source(tmp_path / "source", material)
    target = owner(tmp_path / "target", material)
    receipt = target.import_image(image)
    assert receipt.committed
    assert receipt.generation == 2
    assert (tmp_path / "target/vault.tv1").read_bytes() == image
    assert target.generation() == 2
    assert target.check().entry_count == 1
    with target.fetch("example") as value:
        assert value.reveal() == b"synthetic public fixture"
    assert not (tmp_path / "target/sbox.db").exists()


def census(directory: Path) -> dict[str, tuple[tuple[int, ...], bytes]]:
    result: dict[str, tuple[tuple[int, ...], bytes]] = {}
    for item in directory.iterdir():
        info = item.stat()
        result[item.name] = (
            (
                info.st_dev,
                info.st_ino,
                info.st_mode,
                info.st_uid,
                info.st_gid,
                info.st_nlink,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            ),
            item.read_bytes(),
        )
    return result


def test_identical_retry_preserves_native_inode_and_ciphertext(tmp_path: Path) -> None:
    material = keys()
    image = source(tmp_path / "source", material)
    directory = tmp_path / "target"
    target = owner(directory, material)
    target.import_image(image)
    before = census(directory)
    receipt = target.import_image(image)
    after = census(directory)
    assert not receipt.committed
    assert receipt.generation == 2
    assert before == after


def test_different_valid_target_is_not_overwritten(tmp_path: Path) -> None:
    material = keys()
    image = source(tmp_path / "source", material)
    directory = tmp_path / "target"
    target = owner(directory, material, create=True)
    before = (directory / "vault.tv1").read_bytes()
    with pytest.raises(VaultExistsError):
        target.import_image(image)
    assert (directory / "vault.tv1").read_bytes() == before
    assert target.generation() == 1
    assert target.names() == ()


@pytest.mark.parametrize("damage", ["empty", "truncated", "tag", "wrong-key"])
def test_invalid_ciphertext_cannot_publish_a_primary(tmp_path: Path, damage: str) -> None:
    material = keys()
    image = source(tmp_path / "source", material)
    if damage == "empty":
        image = b""
    elif damage == "truncated":
        image = image[:-1]
    elif damage == "tag":
        image = image[:-1] + bytes([image[-1] ^ 1])
    else:
        master = VaultKey(b"J" * 32)
        try:
            material = FileKeys(derive(master), None, ())
        finally:
            master.wipe()
    directory = tmp_path / "target"
    target = owner(directory, material)
    with pytest.raises(VaultUnavailableError):
        target.import_image(image)
    assert tuple(directory.iterdir()) == ()


def test_native_close_uncertainty_cannot_become_a_clean_different_target_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Original native close still runs; injected failure metadata is DATA only."""
    material = keys()
    image = source(tmp_path / "source", material)
    directory = tmp_path / "target"
    target = owner(directory, material, create=True)
    before = (directory / "vault.tv1").read_bytes()
    native_close = storage._close_once
    calls = 0

    def uncertain_close(descriptors: list[int], *, unwinding: bool = False) -> bool:
        nonlocal calls
        calls += 1
        native_close(descriptors, unwinding=unwinding)
        return True

    with monkeypatch.context() as patch:
        patch.setattr(storage, "_close_once", uncertain_close)
        with pytest.raises(VaultStorageError):
            target.import_image(image)
    assert calls == 1
    assert (directory / "vault.tv1").read_bytes() == before
    assert target.generation() == 1
    assert target.names() == ()


def crash_import(directory: str, image: bytes, phase: str) -> None:
    """Child-only controlled death around the real native no-replace publisher."""
    material = keys()
    vault = FileVault(
        directory, material, expected_uid=os.getuid(), namespace="trader", clock=ManualClock(100)
    )
    publish = storage._publish

    def crash(ctx: storage._OwnerContext, data: bytes, generation: int) -> None:
        if phase == "after-publication":
            publish(ctx, data, generation)
        os._exit(17)

    storage._publish = crash
    vault.import_image(image)
    raise AssertionError("native storage crash point was not reached")


@pytest.mark.parametrize("phase", ["before-publication", "after-publication"])
def test_process_death_has_no_receipt_and_fresh_storage_reauthenticates_exact_ciphertext(
    tmp_path: Path, phase: str
) -> None:
    """Native storage-only crash witness, not Root lookup/automatic RUN retry approval."""
    material = keys()
    image = source(tmp_path / "source", material)
    directory = tmp_path / "target"
    directory.mkdir(mode=0o700)
    child = multiprocessing.get_context("spawn").Process(
        target=crash_import, args=(str(directory), image, phase)
    )
    child.start()
    try:
        child.join(timeout=10)
        assert not child.is_alive()
        assert child.exitcode == 17
    finally:
        if child.is_alive():
            child.kill()
            child.join(timeout=10)
        child.close()
    primary = directory / "vault.tv1"
    if phase == "after-publication":
        assert primary.read_bytes() == image
        before = primary.stat()
    else:
        assert not primary.exists()
        before = None
    fresh = FileVault(
        str(directory),
        material,
        expected_uid=os.getuid(),
        namespace="trader",
        clock=ManualClock(100),
    )
    receipt = fresh.import_image(image)
    assert receipt.committed == (phase == "before-publication")
    assert receipt.generation == 2
    assert fresh.check().entry_count == 1
    assert primary.read_bytes() == image
    if before is not None:
        assert primary.stat().st_ino == before.st_ino
        assert primary.stat().st_mtime_ns == before.st_mtime_ns


def test_single_link_public_input_preparation_keeps_original_managed_backups(
    tmp_path: Path,
) -> None:
    """Preparatory DATA only; no private Core migration/export producer is implemented."""
    material = keys()
    original = tmp_path / "source"
    image = source(original, material)
    primary = original / "vault.tv1"
    before = primary.stat()
    assert before.st_nlink > 1
    prepared = tmp_path / "public-single-link"
    prepared.mkdir(mode=0o700)
    copy = prepared / "vault.tv1"
    with copy.open("xb") as output:
        output.write(image)
    copy.chmod(0o600)
    assert copy.stat().st_nlink == 1
    assert copy.stat().st_ino != before.st_ino
    assert copy.read_bytes() == image
    assert primary.stat().st_nlink == before.st_nlink
    assert primary.stat().st_ino == before.st_ino
    assert primary.read_bytes() == image
    target = owner(tmp_path / "target", material)
    receipt = target.import_image(copy.read_bytes())
    assert receipt.committed
    assert receipt.generation == 2
    assert target.check().entry_count == 1
    assert (tmp_path / "target/vault.tv1").read_bytes() == image
