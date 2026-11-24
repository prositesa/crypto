"""Independent CLI oracles over actual synthetic native Linux vault operations.

No filesystem/crypto owner algorithm is copied into this suite. Only the
documented seven verbs and their recovery confirmations are tested.
"""

import base64
import errno
import hashlib
import io
import os
import stat
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest

from tests.unit.vault.support import FakeConsole
from trader.admin.vault import filevault as owner
from trader.admin.vault import production
from trader.admin.vault.commands import command_registry, run_command
from trader.admin.vault.errors import (
    VaultCommittedCleanupError,
    VaultCommitUncertainError,
    VaultUnavailableError,
)
from trader.admin.vault.fileformat import FileKeys, derive
from trader.admin.vault.filevault import FileVault, VaultState
from trader.admin.vault.scrub import Masker
from trader.admin.vault.secret import Secret
from trader.admin.vault.vaultkey import IntakeProblem, VaultKey
from trader_domain.clock import Clock, ManualClock

NAMESPACE = "trader-test-cli"
VAULT_VERBS = {"new-key", "init", "status", "check", "rotate", "backup", "restore"}


def _keys(value: int, next_value: int | None = None) -> FileKeys:
    current = VaultKey(bytes([value]) * 32)
    next_key = None if next_value is None else VaultKey(bytes([next_value]) * 32)
    try:
        return FileKeys(derive(current), None if next_key is None else derive(next_key), ())
    finally:
        current.wipe()
        if next_key is not None:
            next_key.wipe()


@dataclass
class World:
    directory: Path
    bundle: production.ProductionVault
    context: production.VaultCommandContext
    out: io.StringIO
    err: io.StringIO

    @property
    def vault(self) -> FileVault:
        assert isinstance(self.context.vault, FileVault)
        return self.context.vault

    def run(self, *words: str) -> int:
        self.out.seek(0)
        self.out.truncate()
        self.err.seek(0)
        self.err.truncate()
        return run_command(self.context, ["vault", *words])

    def initialize(self) -> None:
        assert self.run("init") == 0

    def store(self, value: bytes) -> None:
        with Secret(value) as secret:
            self.context.vault.store("alpha", secret)

    def fetch(self) -> bytes:
        with self.context.vault.fetch("alpha") as secret:
            return secret.reveal()


@pytest.fixture
def world(tmp_path: Path) -> World:
    assert os.getuid() == tmp_path.stat().st_uid == 1000
    assert stat.S_IMODE(tmp_path.stat().st_mode) == 0o700
    directory = tmp_path / "vault"
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    clock, keys, mask = ManualClock(100), _keys(17, 18), Masker()
    vault = FileVault(
        str(directory), keys, expected_uid=os.getuid(), namespace=NAMESPACE, clock=clock
    )
    bundle = production.ProductionVault(
        vault, mask, keys, str(directory), os.getuid(), NAMESPACE, clock
    )
    out, err = io.StringIO(), io.StringIO()
    context = production.create_context(bundle, FakeConsole(), out, err)
    return World(directory, bundle, context, out, err)


def test_exact_seven_vault_verbs_do_not_add_a_plaintext_private_export() -> None:
    assert {name for group, name in command_registry() if group == "vault"} == VAULT_VERBS
    original = {name for group, name in command_registry() if group in {"key", "secret"}}
    assert not {"export", "private", "show-private", "backup", "dump", "reveal", "get"} & original
    assert not {"export-key", "private", "dump", "get", "reveal"} & VAULT_VERBS


def test_new_key_prints_exactly_one_independently_checked_envelope_and_writes_nothing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*_: object, **__: object) -> Any:
        raise AssertionError("new-key accessed the storage owner")

    for method in ("create", "open", "status", "store", "fetch", "backup", "rotate", "restore"):
        monkeypatch.setattr(FileVault, method, forbidden)
    assert world.run("new-key") == 0
    assert world.err.getvalue() == ""
    lines = world.out.getvalue().splitlines()
    assert len(lines) == 1
    prefix, encoded, check = lines[0].split(".")
    assert prefix == "tvk1"
    assert len(encoded) == 43
    assert len(check) == 6
    raw = base64.urlsafe_b64decode(encoded + "=")
    expected = (
        base64.urlsafe_b64encode(hashlib.sha256(b"trader-vault/1/check" + raw).digest()[:4])
        .rstrip(b"=")
        .decode("ascii")
    )
    assert len(raw) == 32
    assert check == expected
    assert list(world.directory.iterdir()) == []


def test_new_key_without_a_person_neither_generates_nor_prints(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden() -> Any:
        raise AssertionError("a key was generated without the console gate")

    monkeypatch.setattr(VaultKey, "generate", forbidden)
    context = production.create_context(
        world.bundle, FakeConsole(interactive=False), world.out, world.err
    )
    assert run_command(context, ["vault", "new-key"]) == 1
    assert world.out.getvalue() == ""
    assert "interactive console" in world.err.getvalue()
    assert list(world.directory.iterdir()) == []


def test_init_uses_delivered_key_and_never_replaces_existing_data(world: World) -> None:
    world.initialize()
    assert world.out.getvalue() == "vault initialized\n"
    assert world.vault.status().state is VaultState.OPEN
    primary = world.directory / "vault.tv1"
    before = primary.read_bytes()
    assert world.run("init") == 1
    assert world.err.getvalue() == "error: EXISTS\n"
    assert primary.read_bytes() == before
    assert world.run("init", "--replace-unknown") == 2
    assert primary.read_bytes() == before


def test_init_without_a_delivered_key_does_not_create_a_vault(world: World) -> None:
    keys = FileKeys(None, None, (IntakeProblem.KEY_MISSING,))
    vault = FileVault(
        str(world.directory),
        keys,
        expected_uid=os.getuid(),
        namespace=NAMESPACE,
        clock=world.bundle.clock,
    )
    bundle = replace(world.bundle, vault=vault, file_keys=keys)
    context = production.create_context(bundle, FakeConsole(), world.out, world.err)
    assert run_command(context, ["vault", "init"]) == 1
    assert "KEY_MISSING" in world.err.getvalue()
    assert not (world.directory / "vault.tv1").exists()


@pytest.mark.parametrize("state", list(VaultState))
def test_status_reports_actual_state_and_zero_only_for_two_authenticated_states(
    world: World, state: VaultState, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.initialize()
    keys, uid = world.bundle.file_keys, os.getuid()
    primary = world.directory / "vault.tv1"
    if state is VaultState.ABSENT:
        primary.unlink()
    elif state is VaultState.KEY_MISSING:
        keys = FileKeys(None, None, (IntakeProblem.KEY_MISSING,))
    elif state is VaultState.KEY_MALFORMED:
        keys = FileKeys(None, None, (IntakeProblem.KEY_MALFORMED,))
    elif state is VaultState.KEY_WRONG:
        keys = _keys(19)
    elif state in (VaultState.FILE_CORRUPT, VaultState.FORMAT_UNSUPPORTED):
        raw = bytearray(primary.read_bytes())
        raw[-1 if state is VaultState.FILE_CORRUPT else 0] ^= 1
        primary.unlink()
        primary.write_bytes(raw)
        primary.chmod(0o600)
    elif state is VaultState.PERMISSIONS:
        uid += 1
    elif state is VaultState.STORAGE_UNAVAILABLE:

        def unavailable(*_: object, **__: object) -> int:
            raise OSError(errno.EIO, "synthetic-hidden-fault")

        monkeypatch.setattr(owner, "_open", unavailable)
    elif state is VaultState.OPEN_UNDER_NEXT_KEY:
        keys = FileKeys(None, keys.current, ())
    vault = FileVault(
        str(world.directory), keys, expected_uid=uid, namespace=NAMESPACE, clock=world.bundle.clock
    )
    bundle = replace(world.bundle, vault=vault, file_keys=keys, expected_uid=uid)
    context = production.create_context(bundle, FakeConsole(), world.out, world.err)
    world.out.seek(0)
    world.out.truncate()
    code = run_command(context, ["vault", "status"])
    assert code == (0 if state in (VaultState.OPEN, VaultState.OPEN_UNDER_NEXT_KEY) else 1)
    assert world.out.getvalue().splitlines()[0] == f"vault state: {state.value}"
    assert "synthetic-hidden-fault" not in world.out.getvalue() + world.err.getvalue()


def test_check_authenticates_entries_without_showing_them(world: World) -> None:
    world.initialize()
    world.store(b"synthetic-secret-value-unchanged")
    assert world.run("check") == 0
    assert world.out.getvalue() == "vault checked: 1 entries\n"
    assert "synthetic-secret" not in world.out.getvalue() + world.err.getvalue()


def test_backup_is_exact_ciphertext_and_restore_uses_managed_generation(world: World) -> None:
    world.initialize()
    world.store(b"OLD-synthetic-secret-value")
    old_ciphertext = (world.directory / "vault.tv1").read_bytes()
    assert world.run("backup") == 0
    backup = world.directory / "backup" / "vault.tv1.g000000000002"
    assert backup.read_bytes() == old_ciphertext
    assert b"OLD-synthetic-secret-value" not in backup.read_bytes()
    world.store(b"NEW-synthetic-secret-value")
    world.context = production.create_context(
        world.bundle, FakeConsole(visible=["RESTORE"]), world.out, world.err
    )
    assert world.run("restore", "2") == 0
    assert world.fetch() == b"OLD-synthetic-secret-value"
    assert "generation 4" in world.out.getvalue()
    assert "synthetic-secret" not in world.out.getvalue() + world.err.getvalue()


def test_export_is_same_uid_ciphertext_and_will_not_overwrite(world: World, tmp_path: Path) -> None:
    world.initialize()
    world.store(b"synthetic-secret-export-refusal")
    destination = tmp_path / "export"
    destination.mkdir(mode=0o700)
    destination.chmod(0o700)
    assert world.run("backup", "--export", str(destination)) == 0
    target = destination / "vault.tv1.g000000000002"
    assert target.read_bytes() == (world.directory / "vault.tv1").read_bytes()
    assert b"synthetic-secret-export-refusal" not in target.read_bytes()
    before = target.read_bytes()
    assert world.run("backup", "--export", str(destination)) == 1
    assert target.read_bytes() == before


def test_rotate_uses_delivered_next_and_carries_truthful_generation(world: World) -> None:
    world.initialize()
    world.store(b"synthetic-rotation-value")
    assert world.run("rotate") == 0
    assert "generation 3; committed=True" in world.out.getvalue()
    assert world.vault.status().state is VaultState.OPEN_UNDER_NEXT_KEY
    assert world.fetch() == b"synthetic-rotation-value"


@pytest.mark.parametrize("verb", ["check", "rotate", "backup"])
def test_locked_vault_only_offers_documented_status_or_recovery(world: World, verb: str) -> None:
    assert world.run(verb) == 1
    assert "vault is locked" in world.err.getvalue()
    assert not (world.directory / "vault.tv1").exists()


def test_export_rejects_an_unsafe_directory_without_writing(world: World, tmp_path: Path) -> None:
    world.initialize()
    unsafe = tmp_path / "unsafe-export"
    unsafe.mkdir(mode=0o700)
    unsafe.chmod(0o777)  # Deliberately invalid child, never chmod a trusted ancestor.
    assert world.run("backup", "--export", str(unsafe)) == 1
    assert list(unsafe.iterdir()) == []
    assert "PERMISSIONS" in world.err.getvalue()


@pytest.mark.parametrize("fault", ["oversized", "symlink"])
def test_unsupported_unsafe_current_restore_is_a_real_refusal_not_a_success(
    world: World, fault: str
) -> None:
    world.initialize()
    assert world.run("backup") == 0
    backup = world.directory / "backup" / "vault.tv1.g000000000001"
    primary = world.directory / "vault.tv1"
    primary.unlink()
    if fault == "oversized":
        primary.write_bytes(b"x" * (1024 * 1024 + 1))
        primary.chmod(0o600)
    else:
        primary.symlink_to(backup)
    before = backup.read_bytes()
    world.context = production.create_context(
        world.bundle, FakeConsole(visible=["RESTORE"]), world.out, world.err
    )
    assert world.run("restore", "1") == 1
    assert backup.read_bytes() == before
    assert "restore complete" not in world.out.getvalue()
    assert primary.is_symlink() if fault == "symlink" else primary.stat().st_size > 1024 * 1024


@pytest.mark.parametrize("error_type", [VaultCommitUncertainError, VaultCommittedCleanupError])
def test_postpublication_refusal_is_not_reported_as_unchanged_or_retried(
    world: World, monkeypatch: pytest.MonkeyPatch, error_type: type[VaultUnavailableError]
) -> None:
    world.initialize()
    actual = FileVault.rotate
    called = 0

    def published(self: FileVault) -> Any:
        nonlocal called
        called += 1
        actual(self)
        raise error_type

    monkeypatch.setattr(FileVault, "rotate", published)
    assert world.run("rotate") == 1
    assert called == 1
    assert world.vault.status().state is VaultState.OPEN_UNDER_NEXT_KEY
    assert str(error_type()) in world.err.getvalue()
    assert "nothing was changed" not in world.err.getvalue()
    assert "rotation complete" not in world.out.getvalue()


@pytest.mark.parametrize(
    "bad", ["-1", "+2", "2.0", "../vault.tv1", "SECRET-NEVER-ECHO", "18446744073709551616"]
)
def test_restore_rejects_nonmanaged_or_unbounded_selector_without_echo_or_write(
    world: World, bad: str
) -> None:
    world.initialize()
    before = (world.directory / "vault.tv1").read_bytes()
    assert world.run("restore", bad) == 2
    assert (world.directory / "vault.tv1").read_bytes() == before
    assert bad not in world.out.getvalue() + world.err.getvalue()


@pytest.mark.parametrize(
    ("interactive", "answers"),
    [
        (False, ["RESTORE"]),
        (True, []),
        (True, ["restore"]),
        (True, ["RESTORE "]),
        (True, [" RESTORE"]),
        (True, ["SYNTHETIC-UNCONFIRMED-ANSWER"]),
    ],
)
def test_restore_requires_exact_visible_confirmation_before_any_native_operation(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    interactive: bool,
    answers: list[str],
) -> None:
    world.initialize()
    world.store(b"synthetic-confirmation-original")
    assert world.run("backup") == 0
    world.store(b"synthetic-confirmation-current")
    before = {
        str(path.relative_to(world.directory)): path.read_bytes()
        for path in world.directory.rglob("*")
        if path.is_file()
    }
    calls = 0

    def forbidden(_self: FileVault, _selector: owner.BackupSelector) -> Any:
        nonlocal calls
        calls += 1
        raise AssertionError("restore reached its owner before exact confirmation")

    monkeypatch.setattr(FileVault, "restore", forbidden)
    console = FakeConsole(visible=list(answers), interactive=interactive)
    world.context = production.create_context(world.bundle, console, world.out, world.err)
    assert world.run("restore", "2") == 1
    assert calls == 0
    assert len(console.interactive_checks) == 1
    assert console.prompts == (
        [("visible", "Type RESTORE to restore the selected backup: ")] if interactive else []
    )
    after = {
        str(path.relative_to(world.directory)): path.read_bytes()
        for path in world.directory.rglob("*")
        if path.is_file()
    }
    assert after == before
    assert "restore complete" not in world.out.getvalue()
    assert "SYNTHETIC-UNCONFIRMED-ANSWER" not in world.out.getvalue() + world.err.getvalue()


def test_restore_prev_confirmation_precedes_actual_authenticated_recovery(world: World) -> None:
    world.initialize()
    world.store(b"synthetic-previous-recovery-value")
    world.store(b"synthetic-current-recovery-value")
    console = FakeConsole(visible=["RESTORE"])
    world.context = production.create_context(world.bundle, console, world.out, world.err)
    assert world.run("restore", "prev") == 0
    assert world.fetch() == b"synthetic-previous-recovery-value"
    assert len(console.interactive_checks) == 1
    assert console.prompts == [("visible", "Type RESTORE to restore the selected backup: ")]
    assert "vault restore complete:" in world.out.getvalue()
    assert "committed=True" in world.out.getvalue()
    assert "synthetic-" not in world.out.getvalue() + world.err.getvalue()


@pytest.mark.parametrize("error_type", [VaultCommitUncertainError, VaultCommittedCleanupError])
def test_restore_postpublication_error_is_unverified_and_never_retried(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    error_type: type[VaultUnavailableError],
) -> None:
    world.initialize()
    world.store(b"synthetic-before-restore")
    assert world.run("backup") == 0
    world.store(b"synthetic-after-backup")
    actual = FileVault.restore
    calls = 0

    def published(self: FileVault, selector: owner.BackupSelector) -> Any:
        nonlocal calls
        calls += 1
        actual(self, selector)
        raise error_type

    monkeypatch.setattr(FileVault, "restore", published)
    console = FakeConsole(visible=["RESTORE"])
    world.context = production.create_context(world.bundle, console, world.out, world.err)
    assert world.run("restore", "2") == 1
    assert calls == 1
    assert world.fetch() == b"synthetic-before-restore"
    assert str(error_type()) in world.err.getvalue()
    assert "restore complete" not in world.out.getvalue()
    assert "nothing was changed" not in world.err.getvalue()


@pytest.mark.parametrize(
    ("interactive", "answers"),
    [
        (False, ["REPLACE"]),
        (True, []),
        (True, ["replace"]),
        (True, ["REPLACE "]),
        (True, [" REPLACE"]),
        (True, ["SYNTHETIC-UNCONFIRMED-REPLACEMENT"]),
    ],
)
def test_init_replace_requires_exact_visible_confirmation_before_native_reinitialize(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    interactive: bool,
    answers: list[str],
) -> None:
    world.initialize()
    world.store(b"synthetic-reinitialize-original")
    before = {
        str(path.relative_to(world.directory)): path.read_bytes()
        for path in world.directory.rglob("*")
        if path.is_file()
    }
    calls = 0

    def forbidden(*_args: object, **_kwargs: object) -> Any:
        nonlocal calls
        calls += 1
        raise AssertionError("reinitialize reached its owner before exact confirmation")

    monkeypatch.setattr(FileVault, "reinitialize", forbidden)
    console = FakeConsole(visible=list(answers), interactive=interactive)
    world.context = production.create_context(world.bundle, console, world.out, world.err)
    assert world.run("init", "--replace") == 1
    assert calls == 0
    assert len(console.interactive_checks) == 1
    assert console.prompts == (
        [("visible", "Type REPLACE to archive and replace the vault: ")] if interactive else []
    )
    after = {
        str(path.relative_to(world.directory)): path.read_bytes()
        for path in world.directory.rglob("*")
        if path.is_file()
    }
    assert after == before
    assert not (world.directory / "lost").exists()
    assert "vault initialized" not in world.out.getvalue()
    assert "SYNTHETIC-UNCONFIRMED-REPLACEMENT" not in world.out.getvalue() + world.err.getvalue()


def test_init_replace_delivers_new_current_key_and_retains_old_ciphertext(world: World) -> None:
    world.initialize()
    world.store(b"synthetic-lost-key-original")
    primary = world.directory / "vault.tv1"
    old_ciphertext = primary.read_bytes()
    keys = _keys(31)
    vault = FileVault(
        str(world.directory),
        keys,
        expected_uid=os.getuid(),
        namespace=NAMESPACE,
        clock=world.bundle.clock,
    )
    bundle = replace(world.bundle, vault=vault, file_keys=keys)
    console = FakeConsole(visible=["REPLACE"])
    world.context = production.create_context(bundle, console, world.out, world.err)
    assert world.vault.status().state is VaultState.KEY_WRONG
    assert world.run("init", "--replace") == 0
    assert world.vault.status().state is VaultState.OPEN
    assert world.vault.check().entry_count == 0
    assert world.vault.status().generation == 1
    assert primary.read_bytes() != old_ciphertext
    archives = list((world.directory / "lost").iterdir())
    assert len(archives) == 1
    assert (archives[0] / "vault.tv1").read_bytes() == old_ciphertext
    assert console.prompts == [("visible", "Type REPLACE to archive and replace the vault: ")]
    assert len(console.interactive_checks) == 1
    assert world.out.getvalue() == (
        "vault initialized; previous encrypted data retained under lost/\n"
    )
    assert world.err.getvalue() == ""
    assert "synthetic-lost-key" not in world.out.getvalue() + world.err.getvalue()


@pytest.mark.parametrize("next_only", [False, True])
def test_init_replace_requires_delivered_current_key_even_after_confirmation(
    world: World, next_only: bool
) -> None:
    world.initialize()
    world.store(b"synthetic-current-key-required")
    before = {
        str(path.relative_to(world.directory)): path.read_bytes()
        for path in world.directory.rglob("*")
        if path.is_file()
    }
    keys = (
        FileKeys(None, world.bundle.file_keys.current, ())
        if next_only
        else FileKeys(None, None, (IntakeProblem.KEY_MISSING,))
    )
    vault = FileVault(
        str(world.directory),
        keys,
        expected_uid=os.getuid(),
        namespace=NAMESPACE,
        clock=world.bundle.clock,
    )
    bundle = replace(world.bundle, vault=vault, file_keys=keys)
    world.context = production.create_context(
        bundle, FakeConsole(visible=["REPLACE"]), world.out, world.err
    )
    assert world.run("init", "--replace") == 1
    assert {
        str(path.relative_to(world.directory)): path.read_bytes()
        for path in world.directory.rglob("*")
        if path.is_file()
    } == before
    assert not (world.directory / "lost").exists()
    assert "vault initialized" not in world.out.getvalue()
    assert world.err.getvalue().startswith("error: ")


@pytest.mark.parametrize("error_type", [VaultCommitUncertainError, VaultCommittedCleanupError])
def test_init_replace_postpublication_error_is_unverified_and_never_retried(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    error_type: type[VaultUnavailableError],
) -> None:
    world.initialize()
    world.store(b"synthetic-before-reinitialize")
    before = (world.directory / "vault.tv1").read_bytes()
    actual = FileVault.reinitialize
    calls = 0

    def published(
        _cls: type[FileVault],
        directory: str,
        keys: FileKeys,
        *,
        expected_uid: int,
        namespace: str,
        clock: Clock,
    ) -> FileVault:
        nonlocal calls
        calls += 1
        actual(directory, keys, expected_uid=expected_uid, namespace=namespace, clock=clock)
        raise error_type

    monkeypatch.setattr(FileVault, "reinitialize", classmethod(published))
    world.context = production.create_context(
        world.bundle, FakeConsole(visible=["REPLACE"]), world.out, world.err
    )
    assert world.run("init", "--replace") == 1
    assert calls == 1
    assert world.vault.status().state is VaultState.OPEN
    assert world.vault.check().entry_count == 0
    archives = list((world.directory / "lost").iterdir())
    assert len(archives) == 1
    assert (archives[0] / "vault.tv1").read_bytes() == before
    assert str(error_type()) in world.err.getvalue()
    assert "vault initialized" not in world.out.getvalue()
    assert "nothing was changed" not in world.err.getvalue()


@pytest.mark.parametrize(
    "arguments", [("--replace", "extra"), ("--replace", "--replace"), ("--unknown",)]
)
def test_init_rejects_unsupported_arguments_without_prompt_or_native_operation(
    world: World, monkeypatch: pytest.MonkeyPatch, arguments: tuple[str, ...]
) -> None:
    world.initialize()
    before = (world.directory / "vault.tv1").read_bytes()

    def forbidden(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("an invalid init argument reached the native owner")

    monkeypatch.setattr(FileVault, "create", forbidden)
    monkeypatch.setattr(FileVault, "reinitialize", forbidden)
    console = FakeConsole(visible=["REPLACE"])
    world.context = production.create_context(world.bundle, console, world.out, world.err)
    assert world.run("init", *arguments) == 2
    assert console.interactive_checks == []
    assert console.prompts == []
    assert (world.directory / "vault.tv1").read_bytes() == before


def test_real_cli_private_source_preparation_reuses_seven_verbs_and_ciphertext(
    world: World,
) -> None:
    world.initialize()
    world.store(b"public CLI source fixture")
    primary = world.directory / "vault.tv1"
    before, image = primary.stat(), primary.read_bytes()
    assert before.st_nlink > 1
    assert world.run("backup", "--prepare-sbox-import") == 0
    assert world.out.getvalue() == "vault source prepared: generation 2; changed=True\n"
    assert world.err.getvalue() == ""
    assert primary.read_bytes() == image
    assert primary.stat().st_nlink == 1
    assert world.fetch() == b"public CLI source fixture"
    assert {name for group, name in command_registry() if group == "vault"} == VAULT_VERBS
    assert world.run("backup", "--prepare-sbox-import") == 0
    assert world.out.getvalue() == "vault source prepared: generation 2; changed=False\n"


def test_private_source_preparation_option_refuses_ambiguous_extra_arguments(world: World) -> None:
    world.initialize()
    primary = world.directory / "vault.tv1"
    before, image = primary.stat(), primary.read_bytes()
    assert world.run("backup", "--prepare-sbox-import", "--export", "/public-DATA") == 2
    assert primary.stat() == before
    assert primary.read_bytes() == image
