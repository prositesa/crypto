"""Gemini account-metadata checks on real Linux files owned by the test uid."""

import os
import sys
from pathlib import Path
from typing import Final

import pytest

from trader_harness.providers.gemini import prep as gemini_prep

LINUX: Final = sys.platform == "linux"
ONLY_LINUX: Final = pytest.mark.skipif(not LINUX, reason="real lstat owners and modes")


def _tree(base: Path, parts: tuple[str, ...], auth_name: str) -> tuple[Path, list[Path], Path]:
    home = base / "home"
    home.mkdir()
    home.chmod(0o700)
    directories = []
    current = home
    for part in parts:
        current /= part
        current.mkdir()
        current.chmod(0o700)
        directories.append(current)
    auth = current / auth_name
    auth.write_bytes(b"")
    auth.chmod(0o600)
    return home, directories, auth


def _test_uid() -> int:
    uid = os.getuid()  # type: ignore[attr-defined,unused-ignore]
    if uid == 0:
        pytest.skip("the account owner is never root; run as an ordinary uid")
    assert isinstance(uid, int)
    return uid


@ONLY_LINUX
def test_gemini_call_refusal_order_on_a_real_tree(tmp_path: Path) -> None:
    uid = _test_uid()
    env = {gemini_prep.UPDATE_ENV_NAME: gemini_prep.UPDATE_ENV_VALUE}
    home, (gemini, agy), auth = _tree(
        tmp_path, gemini_prep.ACCOUNT_DIR_PARTS, gemini_prep.AUTH_FILE_NAME
    )
    assert gemini_prep.call_refusal(home, uid=uid, env=env) is None
    auth.chmod(0o644)
    assert gemini_prep.call_refusal(home, uid=uid, env=env) == "auth_mode"
    auth.unlink()
    assert gemini_prep.call_refusal(home, uid=uid, env=env) == "auth_missing"
    agy.chmod(0o755)
    assert gemini_prep.call_refusal(home, uid=uid, env=env) == "account_dir_mode"
    real = tmp_path / "elsewhere"
    gemini.rename(real)
    gemini.symlink_to(real, target_is_directory=True)
    assert gemini_prep.call_refusal(home, uid=uid, env=env) == "account_dir_symlink"
    assert gemini_prep.call_refusal(home, uid=uid + 1, env=env) == "account_dir_symlink"
    gemini.unlink()
    assert gemini_prep.call_refusal(home, uid=uid, env=env) == "account_dir_missing"


@ONLY_LINUX
def test_gemini_refuses_an_entry_another_uid_owns_on_a_real_tree(tmp_path: Path) -> None:
    uid = _test_uid()
    env = {gemini_prep.UPDATE_ENV_NAME: gemini_prep.UPDATE_ENV_VALUE}
    home, _, _ = _tree(tmp_path, gemini_prep.ACCOUNT_DIR_PARTS, gemini_prep.AUTH_FILE_NAME)
    assert gemini_prep.call_refusal(home, uid=uid + 1, env=env) == "account_dir_owner"
