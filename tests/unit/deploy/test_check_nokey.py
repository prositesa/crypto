# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""C-SB2 ``trader-vps-check-nokey`` (P6R-08): names and presence only, never a value.

The basis is V0 (2026-11-30): /data/vault absent and the vps env list holding only
AUTHORIZED_KEY. Synthetic environ DATA here proves the closed verdict and the no-echo rule;
the installed observation on the recreated trader-vps is the visit-A witness.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from deploy.router import supervisor_image as image

ROOT = Path(__file__).resolve().parents[3]
DEPLOY = ROOT / "deploy/router"
SYNTHETIC_VALUE = "tvk1.synthetic-value-that-must-never-appear"
# The pinned base config plus the Dockerfile ENV, read from the production image config.
IMAGE_NAMES = (b"PATH", b"PYTHON_VERSION", b"PYTHON_SHA256", b"TZ", b"LANG", b"PYTHONUTF8")


def test_v0_environment_and_absent_vault_are_ok() -> None:
    assert image.nokey_findings((*IMAGE_NAMES, b"AUTHORIZED_KEY"), vault_present=False) == ()


def test_the_v6_public_deploy_key_and_runtime_names_stay_ok() -> None:
    names = (*IMAGE_NAMES, b"AUTHORIZED_KEY", b"DEPLOY_KEY", b"HOSTNAME", b"HOME", b"ROLE")
    assert image.nokey_findings(names, vault_present=False) == ()


def test_a_product_vault_directory_fails() -> None:
    assert image.nokey_findings(IMAGE_NAMES, vault_present=True) == ("VAULT_PRESENT /data/vault",)


@pytest.mark.parametrize("name", [b"TRADER_VAULT_KEY", b"TRADER_VAULT_KEY_NEXT"])
def test_a_vault_key_name_fails(name: bytes) -> None:
    findings = image.nokey_findings((*IMAGE_NAMES, name), vault_present=False)
    assert findings == ("VAULT_KEY_ENV_PRESENT " + name.decode(),)


@pytest.mark.parametrize(
    "name", [b"BINANCE_API_KEY", b"BINANCE_API_SECRET", b"OKX_PASSPHRASE", b"SECRET"]
)
def test_any_other_name_fails_closed(name: bytes) -> None:
    findings = image.nokey_findings((*IMAGE_NAMES, name), vault_present=False)
    assert findings == ("UNEXPECTED_ENV_NAME " + name.decode(),)


@pytest.mark.parametrize("name", [b"", b"1BAD", b"BAD NAME", b"N\xc3\xa4ME", b"A" * 129])
def test_an_unprintable_name_is_reported_without_its_bytes(name: bytes) -> None:
    findings = image.nokey_findings((name,), vault_present=False)
    assert findings == ("UNEXPECTED_ENV_NAME <unprintable>",)


def test_environment_names_return_names_only_and_wipe_the_block() -> None:
    raw = b"AUTHORIZED_KEY=ssh-ed25519 AAAA\x00TRADER_VAULT_KEY=" + SYNTHETIC_VALUE.encode()
    block = bytearray(raw + b"\x00NOVALUE\x00\x00")
    assert image.environment_names(block) == (b"AUTHORIZED_KEY", b"TRADER_VAULT_KEY", b"NOVALUE")
    assert block == bytearray()


def test_an_oversized_environment_is_refused_and_still_wiped() -> None:
    assert image.MAX_ENV == 1048576  # The existing 1 MiB environ bound, pinned independently.
    block = bytearray(b"A" * (image.MAX_ENV + 1))
    with pytest.raises(image.ImageError, match="limit"):
        image.environment_names(block)
    assert block == bytearray()


@pytest.mark.parametrize(
    ("names", "vault", "state", "code"),
    [
        ((*IMAGE_NAMES, b"AUTHORIZED_KEY"), False, "OK", 0),
        ((*IMAGE_NAMES, b"AUTHORIZED_KEY", b"TRADER_VAULT_KEY"), False, "FAIL", 1),
        ((*IMAGE_NAMES, b"AUTHORIZED_KEY"), True, "FAIL", 1),
    ],
)
def test_the_cli_prints_one_closed_record_and_never_a_value(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    names: tuple[bytes, ...],
    *,
    vault: bool,
    state: str,
    code: int,
) -> None:
    def names_data() -> tuple[bytes, ...]:
        # The real reader returns names only; the synthetic value exists only in this DATA.
        block = bytearray(b"\x00".join(name + b"=" + SYNTHETIC_VALUE.encode() for name in names))
        return image.environment_names(block)

    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "_pid1_environment_names", names_data)
    monkeypatch.setattr(image, "_vault_present", lambda: vault)

    def forbidden() -> None:
        raise AssertionError("the nokey check loads no kernel, release or key")

    monkeypatch.setattr(image, "load_kernel", forbidden)
    assert image.main(("--check-nokey",)) == code
    output = capsys.readouterr()
    record = json.loads(output.out)
    assert record["check"] == "trader-vps-check-nokey"
    assert record["state"] == state
    assert (record["findings"] == []) == (state == "OK")
    assert SYNTHETIC_VALUE not in output.out + output.err


def test_an_unreadable_environment_is_unknown_never_ok(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refused() -> tuple[bytes, ...]:
        raise PermissionError("DATA refusal")

    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "_pid1_environment_names", refused)
    monkeypatch.setattr(image, "_vault_present", lambda: False)
    assert image.main(("--check-nokey",)) == 78
    assert json.loads(capsys.readouterr().out)["state"] == "UNKNOWN"


def test_extra_words_are_refused(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refused() -> None:
        raise image.ImageError("IMAGE kernel DATA refusal")

    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "load_kernel", refused)
    monkeypatch.setattr(image, "check_nokey", lambda: pytest.fail("extra words reached the check"))
    assert image.main(("--check-nokey", "--values")) == 78
    assert capsys.readouterr().err == "IMAGE operation refused\n"


def test_nonroot_cannot_read_pid1(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    with pytest.raises(image.ImageError, match="root"):
        image._pid1_environment_names()


def test_the_command_is_registered_as_the_same_root_only_wrapper() -> None:
    wrappers = (DEPLOY / "wrappers.sh").read_text(encoding="utf-8")
    assert "    trader-vps-check-nokey) mode=--check-nokey ;;\n" in wrappers
    docker = (DEPLOY / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY --chmod=0700 wrappers.sh /usr/local/sbin/trader-vps-check-nokey\n" in docker
