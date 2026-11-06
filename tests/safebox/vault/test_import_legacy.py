"""Synthetic ciphertext with actual Linux FileVault ownership; no Root admission proof."""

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
