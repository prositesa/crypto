"""L8 selfcheck proves metadata only: process guard, bootstrap and its Unix IPC path.

P6R-08 (SI9 single key custody): Core holds no key, vault or signing path, so the selfcheck looks
for no vault. A keyless install passes without any vault directory, and a key descriptor is still
refused.
"""

import inspect
from pathlib import Path

import pytest

from tests.unit.service.test_app import settings_at
from trader.sys.service import selfcheck
from trader.sys.service.process_guard import ProcessGuardError

FORMER_VAULT = "/data/vault"
"""Where the retired Core vault lived; a keyless selfcheck never looks there."""


def _guarded(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    guarded: list[bool] = []
    monkeypatch.setattr(selfcheck, "guard_process", lambda: guarded.append(True))
    return guarded


def test_the_check_takes_the_settings_alone_and_no_vault_location() -> None:
    assert list(inspect.signature(selfcheck.check).parameters) == ["settings"]
    assert not hasattr(selfcheck, "_vault_metadata")


def test_selfcheck_passes_on_a_keyless_install(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings_at(tmp_path)
    guarded = _guarded(monkeypatch)
    original = Path.lstat

    def lstat(path: Path) -> object:
        assert not path.as_posix().startswith(FORMER_VAULT), "selfcheck must not look for a vault"
        return original(path)

    monkeypatch.setattr(Path, "lstat", lstat)
    assert selfcheck.main(("--bootstrap", str(tmp_path / "bootstrap.toml"))) == 0
    assert '"state":"PASS"' in capsys.readouterr().out
    assert guarded == [True]


def test_selfcheck_cli_is_guarded_and_accepts_no_key_descriptor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings_at(tmp_path)
    guarded = _guarded(monkeypatch)
    args = ("--bootstrap", str(tmp_path / "bootstrap.toml"))
    assert selfcheck.main(args) == 0
    assert '"state":"PASS"' in capsys.readouterr().out
    assert selfcheck.main((*args, "--vault-key-fd", "3")) == 1
    assert '"state":"REFUSED"' in capsys.readouterr().out
    assert selfcheck.main(("--vault-key-fd", "3", *args)) == 1
    assert '"state":"REFUSED"' in capsys.readouterr().out
    assert guarded == [True, True, True]


def test_a_refused_process_guard_refuses_the_selfcheck(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings_at(tmp_path)

    def refused() -> None:
        raise ProcessGuardError("synthetic refusal")

    monkeypatch.setattr(selfcheck, "guard_process", refused)
    assert selfcheck.main(("--bootstrap", str(tmp_path / "bootstrap.toml"))) == 1
    output = capsys.readouterr().out
    assert '"state":"REFUSED"' in output
    assert "synthetic refusal" not in output


def test_selfcheck_bad_bootstrap_does_not_echo_foreign_text(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _guarded(monkeypatch)
    assert selfcheck.main(("--bootstrap", "/missing/private-diagnostic-marker")) == 1
    output = capsys.readouterr().out
    assert "private-diagnostic-marker" not in output
    assert '"state":"REFUSED"' in output
