"""Native CLI/factory composition with synthetic keys; never a user's vault.

The ordinary Linux gate supplies /scratch/basetemp; pytest's owned0700
tmp_path contains each vault. No mount, ancestor mode repair, skip or Windows
stand-in turns a custody failure into a pass.
"""

import errno
import io
import os
import stat
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any

import pytest

from tests.unit.vault.support import FakeConsole
from trader.admin.ctl import entry
from trader.admin.vault import __main__ as vault_entry
from trader.admin.vault import process_guard as guard_owner
from trader.admin.vault import production
from trader.admin.vault.commands import CommandContext, run_command
from trader.admin.vault.errors import VaultUnavailableError
from trader.admin.vault.fileformat import FileKeys, derive_intake
from trader.admin.vault.filevault import FileVault, VaultState
from trader.admin.vault.keypairs import KeyManager
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.process_guard import ProcessGuardError
from trader.admin.vault.scrub import Masker
from trader.admin.vault.vaultkey import KeyIntake, VaultKey, read_key_intake
from trader_domain.clock import ManualClock


@pytest.fixture
def directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    assert os.getuid() == tmp_path.stat().st_uid == 1000
    assert stat.S_IMODE(tmp_path.stat().st_mode) == 0o700
    target = tmp_path / "vault"
    target.mkdir(mode=0o700)
    target.chmod(0o700)
    monkeypatch.setattr(production, "VAULT_DIRECTORY", str(target))
    return target


def _pipe(current: str, next_key: str = "") -> int:
    reader, writer = os.pipe()
    try:
        os.write(writer, f"current={current}\nnext={next_key}\n".encode("ascii"))
    finally:
        os.close(writer)
    return reader


@pytest.mark.parametrize(
    "arguments",
    [
        ["--vault-key-fd"],
        ["--vault-key-fd", ""],
        ["--vault-key-fd", "-1"],
        ["--vault-key-fd", "+3"],
        ["--vault-key-fd", "3.0"],
        ["--vault-key-fd", " 3"],
        ["--vault-key-fd", "٣"],
        ["--vault-key-fd", "2147483648"],
        ["--vault-key-fd", "9" * 100],
        ["--vault-key-fd", "SECRET-INPUT-NEVER-ECHO"],
        ["--vault-key-fd", "3", "--vault-key-fd", "4"],
        ["key", "list", "--vault-key-fd", "3"],
        ["--vault-key-fd=3", "key", "list"],
    ],
)
def test_descriptor_metadata_is_bounded_and_never_echoed(arguments: list[str]) -> None:
    with pytest.raises(production.KeyFdUsageError) as caught:
        production.parse_key_fd(arguments)
    assert str(caught.value) == "invalid vault descriptor arguments"
    assert "SECRET-INPUT" not in str(caught.value)


@pytest.mark.parametrize("number", ["0", "3", "0003", "2147483647"])
def test_descriptor_parser_preserves_old_words_and_does_no_io(
    number: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*_: object) -> Any:
        raise AssertionError("descriptor parser touched the OS")

    monkeypatch.setattr(os, "read", forbidden)
    monkeypatch.setattr(os, "fstat", forbidden)
    monkeypatch.setattr(os, "close", forbidden)
    parsed = production.parse_key_fd(["--vault-key-fd", number, "key", "list"])
    assert parsed.key_fd == int(number)
    assert parsed.words == ("key", "list")
    assert production.parse_key_fd(["secret", "list"]).key_fd is None


def test_real_fifo_factory_closes_fd_wipes_both_masters_and_never_initializes(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    current = VaultKey(bytes(range(32)))
    next_key = VaultKey(bytes(reversed(range(32))))
    try:
        current_text, next_text = current.render_text(), next_key.render_text()
    finally:
        current.wipe()
        next_key.wipe()
    observed: list[KeyIntake] = []
    actual = read_key_intake

    def intake(fd: int) -> KeyIntake:
        result = actual(fd)
        observed.append(result)
        return result

    monkeypatch.setattr(production, "read_key_intake", intake)
    descriptor = _pipe(current_text, next_text)
    composed = production.production_vault(ManualClock(10), key_fd=descriptor)
    with pytest.raises(OSError, match=r"\[Errno 9\]") as closed:
        os.fstat(descriptor)
    assert closed.value.errno == errno.EBADF
    assert type(composed.vault) is FileVault
    assert observed[0].current is not None
    assert observed[0].current.is_wiped
    assert observed[0].next is not None
    assert observed[0].next.is_wiped
    assert composed.file_keys.current is not None
    assert composed.file_keys.next is not None
    assert composed.masker.mask(current_text) == "***"
    assert composed.masker.mask(next_text) == "***"
    assert not (directory / "vault.tv1").exists()
    assert composed.vault.status().state is VaultState.ABSENT
    assert current_text not in repr(composed)


def test_factory_failure_clears_masters_and_foreign_exception_frames(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del directory
    master = VaultKey(bytes(range(32)))
    text = master.render_text()
    monkeypatch.setattr(production, "read_key_intake", lambda _fd: KeyIntake(master, None, ()))

    def refused(_intake: KeyIntake) -> FileKeys:
        raise ValueError(text)

    monkeypatch.setattr(production, "derive_intake", refused)
    with pytest.raises(VaultUnavailableError) as caught:
        production.production_vault(ManualClock(0), key_fd=3)
    assert master.is_wiped
    assert str(caught.value) == "vault composition refused"
    assert caught.value.__context__ is None
    # The caller's deliberately retained `text` is outside composition ownership.
    own = [
        frame
        for frame in traceback.walk_tb(caught.value.__traceback__)
        if frame[0].f_code.co_filename.endswith("production.py")
    ]
    assert own
    assert all(text not in repr(frame.f_locals) for frame, _ in own)
    assert caught.value.__cause__ is None


def test_registered_masker_is_the_context_and_keymanager_output_owner(directory: Path) -> None:
    del directory
    master = VaultKey(bytes(range(32)))
    try:
        text = master.render_text()
    finally:
        master.wipe()
    composed = production.production_vault(ManualClock(0), key_fd=_pipe(text))
    out, err = io.StringIO(), io.StringIO()
    context = production.create_context(composed, FakeConsole(), out, err)
    assert context.masker is composed.masker
    assert context.vault is composed.vault
    context.out.line(text)
    context.err.line(text)
    assert out.getvalue() == err.getvalue() == "***\n"


def test_optional_masker_keeps_original_default_and_observer_contract() -> None:
    out, err = io.StringIO(), io.StringIO()
    original = CommandContext.create(InMemoryVault(), ManualClock(0), FakeConsole(), out, err)
    mask = Masker()
    mask.add("synthetic-master-must-mask")
    supplied = CommandContext.create(
        InMemoryVault(), ManualClock(0), FakeConsole(), out, err, masker=mask
    )
    assert type(original.masker) is Masker
    assert original.masker is not supplied.masker
    assert supplied.masker is mask
    supplied.out.line("synthetic-master-must-mask")
    assert out.getvalue() == "***\n"


@pytest.mark.parametrize("root_name", ["ctl", "vault"])
def test_guard_refusal_prevents_all_actual_custody_operations(
    root_name: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[str] = []

    def guard() -> None:
        calls.append("guard")
        raise ProcessGuardError

    def forbidden(*_: object, **__: object) -> Any:
        raise AssertionError("custody operation ran after rejected guard")

    root = entry if root_name == "ctl" else vault_entry
    monkeypatch.setattr(guard_owner, "guard_process", guard)
    monkeypatch.setattr(root, "production_vault", forbidden)
    monkeypatch.setattr(production, "read_key_intake", forbidden)
    monkeypatch.setattr(production, "derive_intake", forbidden)
    monkeypatch.setattr(FileVault, "__init__", forbidden)
    monkeypatch.setattr(VaultKey, "generate", forbidden)
    monkeypatch.setattr(KeyManager, "generate", forbidden)
    monkeypatch.setattr(KeyManager, "signer", forbidden)
    assert root.main(["--vault-key-fd", "3", "vault", "new-key"]) == (
        4 if root_name == "ctl" else 1
    )
    assert calls == ["guard"]
    assert capsys.readouterr().out == ""


def test_actual_ctl_factory_routes_guard_then_fifo_then_native_initialization(
    directory: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    order: list[str] = []
    master = VaultKey(bytes(range(32)))
    try:
        text = master.render_text()
    finally:
        master.wipe()
    actual_intake = read_key_intake
    actual_derive = derive_intake
    actual_init = FileVault.__init__

    def guarded() -> None:
        order.append("guard")

    def intake(fd: int) -> KeyIntake:
        order.append("intake")
        return actual_intake(fd)

    def derive_keys(value: KeyIntake) -> FileKeys:
        order.append("derive")
        return actual_derive(value)

    def initialized(self: FileVault, *args: Any, **kwargs: Any) -> None:
        order.append("vault")
        actual_init(self, *args, **kwargs)

    monkeypatch.setattr(guard_owner, "guard_process", guarded)
    monkeypatch.setattr(production, "read_key_intake", intake)
    monkeypatch.setattr(production, "derive_intake", derive_keys)
    monkeypatch.setattr(FileVault, "__init__", initialized)
    descriptor = _pipe(text)
    assert entry.main(["--vault-key-fd", str(descriptor), "vault", "init"]) == 0
    assert (directory / "vault.tv1").is_file()
    assert order[0] == "guard"
    assert order.count("intake") == order.count("derive") == 1
    assert (
        order.index("guard") < order.index("intake") < order.index("derive") < order.index("vault")
    )
    captured = capsys.readouterr()
    assert captured.out == "vault initialized\n"
    assert captured.err == ""
    assert text not in captured.out + captured.err


@pytest.mark.parametrize("group", ["market", "risk"])
def test_public_prefix_refusal_keeps_key_fd_owned_by_caller(
    group: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def forbidden(*_: object, **__: object) -> Any:
        raise AssertionError("public route entered custody")

    monkeypatch.setattr(entry, "guard_process", forbidden)
    monkeypatch.setattr(entry, "production_vault", forbidden)
    reader, writer = os.pipe()
    try:
        assert entry.main(["--vault-key-fd", str(reader), group, "limits"]) == 2
        os.fstat(reader)
        assert capsys.readouterr().out == ""
    finally:
        os.close(reader)
        os.close(writer)


@pytest.mark.parametrize(
    "published", [False, True], ids=["before-publication", "after-publication"]
)
def test_native_interruption_does_not_invent_a_write_outcome(
    directory: Path, monkeypatch: pytest.MonkeyPatch, published: bool
) -> None:
    del directory
    master = VaultKey(bytes(range(32)))
    try:
        text = master.render_text()
    finally:
        master.wipe()
    composed = production.production_vault(ManualClock(10), key_fd=_pipe(text))
    out, err = io.StringIO(), io.StringIO()
    context = production.create_context(composed, FakeConsole(), out, err)
    actual = FileVault.create

    def interrupted(*args: Any, **kwargs: Any) -> Any:
        if published:
            actual(*args, **kwargs)
        raise KeyboardInterrupt

    monkeypatch.setattr(FileVault, "create", interrupted)
    assert run_command(context, ["vault", "init"]) == 1
    assert isinstance(context.vault, FileVault)
    assert context.vault.status().state is (VaultState.OPEN if published else VaultState.ABSENT)
    assert "outcome is unverified" in err.getvalue()
    assert "nothing was changed" not in err.getvalue()
    assert "vault initialized" not in out.getvalue()


@pytest.mark.parametrize("derive_fails", [False, True], ids=["returned", "refused"])
def test_derivation_cannot_swap_which_original_masters_are_registered_and_wiped(
    directory: Path, monkeypatch: pytest.MonkeyPatch, derive_fails: bool
) -> None:
    del directory
    current = VaultKey(bytes(range(32)))
    next_key = VaultKey(bytes(reversed(range(32))))
    replacement = VaultKey(b"R" * 32)
    current_text, next_text = current.render_text(), next_key.render_text()
    replacement_text = replacement.render_text()
    intake = KeyIntake(current, next_key, ())
    native_masker = Masker()
    actual_derive = derive_intake
    monkeypatch.setattr(production, "read_key_intake", lambda _fd: intake)
    monkeypatch.setattr(production, "Masker", lambda: native_masker)

    def changed(value: KeyIntake) -> FileKeys:
        derived = actual_derive(value)
        object.__setattr__(value, "current", None)
        object.__setattr__(value, "next", replacement)
        if derive_fails:
            raise ValueError("synthetic callback refused after changing roles")
        return derived

    monkeypatch.setattr(production, "derive_intake", changed)
    try:
        if derive_fails:
            with pytest.raises(VaultUnavailableError, match="vault composition refused") as caught:
                production.production_vault(ManualClock(0), key_fd=3)
            assert caught.value.__context__ is None
        else:
            composed = production.production_vault(ManualClock(0), key_fd=3)
            assert composed.masker is native_masker
            assert composed.file_keys.current is not None
            assert composed.file_keys.next is not None
        assert current.is_wiped
        assert next_key.is_wiped
        assert not replacement.is_wiped
        assert native_masker.mask(current_text) == "***"
        assert native_masker.mask(next_text) == "***"
        assert native_masker.mask(replacement_text) == replacement_text
    finally:
        current.wipe()
        next_key.wipe()
        replacement.wipe()


def test_private_source_cli_uses_actual_guard_fifo_and_filevault_in_child(directory: Path) -> None:
    """Native local test UID DATA, not installed Root/uid1001 migration authority."""
    master = VaultKey(b"M" * 32)
    try:
        text = master.render_text()
    finally:
        master.wipe()
    composed = production.production_vault(ManualClock(10), key_fd=_pipe(text))
    FileVault.create(
        str(directory),
        composed.file_keys,
        expected_uid=os.getuid(),
        namespace=composed.namespace,
        clock=composed.clock,
    )
    primary = directory / "vault.tv1"
    image = primary.read_bytes()
    assert primary.stat().st_nlink > 1
    descriptor = _pipe(text)
    program = """
import errno, os, sys
from trader.admin.vault import production
from trader.admin.vault import __main__ as entry
production.VAULT_DIRECTORY = sys.argv[1]  # Public private pytest path only.
fd = int(sys.argv[2])
result = entry.main(['--vault-key-fd', str(fd), 'vault', 'backup', '--prepare-sbox-import'])
try:
    os.fstat(fd)
except OSError as error:
    assert error.errno == errno.EBADF
else:
    raise AssertionError('original key intake did not retire FIFO')
raise SystemExit(result)
"""
    try:
        run = subprocess.run(
            (sys.executable, "-I", "-c", program, str(directory), str(descriptor)),
            pass_fds=(descriptor,),
            capture_output=True,
            check=False,
            timeout=30,
        )
    finally:
        os.close(descriptor)
    assert run.returncode == 0, run.stderr.decode("utf-8", errors="replace")
    assert run.stdout == b"vault source prepared: generation 1; changed=True\n"
    assert run.stderr == b""
    assert text.encode("ascii") not in run.stdout + run.stderr
    assert primary.stat().st_nlink == 1
    assert primary.read_bytes() == image
    assert isinstance(composed.vault, FileVault)
    assert composed.vault.generation() == 1
