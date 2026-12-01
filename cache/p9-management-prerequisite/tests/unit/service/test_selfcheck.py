"""L8 selfcheck proves metadata only, never vault authentication or key availability."""

import os
from pathlib import Path

import pytest

from tests.unit.service.test_app import settings_at
from trader.admin.vault import process_guard, production
from trader.sys.service import selfcheck


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    directory = tmp_path / "vault"
    directory.mkdir(mode=0o700)
    primary = directory / "vault.tv1"
    primary.write_bytes(b"opaque synthetic content: selfcheck does not authenticate")
    primary.chmod(0o600)
    return directory


def test_selfcheck_validates_metadata_without_opening_content(
    tmp_path: Path,
    vault: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = settings_at(tmp_path)
    original = Path.read_bytes

    def read(path: Path) -> bytes:
        assert path != vault / "vault.tv1", "selfcheck must not read vault content"
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    assert selfcheck.check(settings, vault_directory=vault)


@pytest.mark.parametrize("attack", ["absent", "symlink", "hardlink", "file_mode", "directory_mode"])
def test_selfcheck_refuses_unsafe_or_absent_primary(
    tmp_path: Path, vault: Path, attack: str
) -> None:
    settings = settings_at(tmp_path)
    primary = vault / "vault.tv1"
    if attack in {"absent", "symlink"}:
        primary.unlink()
        if attack == "symlink":
            primary.symlink_to(tmp_path / "foreign")
    elif attack == "hardlink":
        os.link(primary, vault / "alias")
    elif attack == "file_mode":
        primary.chmod(0o644)
    else:
        vault.chmod(0o755)
    assert not selfcheck.check(settings, vault_directory=vault)


def test_selfcheck_cli_is_guarded_and_accepts_no_key_descriptor(
    tmp_path: Path,
    vault: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings_at(tmp_path)
    guarded: list[bool] = []
    monkeypatch.setattr(process_guard, "guard_process", lambda: guarded.append(True))
    monkeypatch.setattr(production, "VAULT_DIRECTORY", str(vault))
    args = ("--bootstrap", str(tmp_path / "bootstrap.toml"))
    assert selfcheck.main(args) == 0
    assert '"state":"PASS"' in capsys.readouterr().out
    assert selfcheck.main((*args, "--vault-key-fd", "3")) == 1
    assert '"state":"REFUSED"' in capsys.readouterr().out
    assert guarded == [True, True]


def test_selfcheck_bad_bootstrap_does_not_echo_foreign_text(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(process_guard, "guard_process", lambda: None)
    assert selfcheck.main(("--bootstrap", "/missing/private-diagnostic-marker")) == 1
    output = capsys.readouterr().out
    assert "private-diagnostic-marker" not in output
    assert '"state":"REFUSED"' in output
