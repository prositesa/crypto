"""The ChatGPT (codex_cli) pre-call file assertions (brain plan task B13; lstat only, nothing is
opened, one call per ``auth.json``).

The judgment functions are pure and take a fabricated ``EntryView``, so every POSIX rule is
exercised on every platform; the ``os.lstat`` wrapper itself is covered for the existence edge
only (the Linux gate covers its POSIX modes and owners).
"""

import dataclasses
from pathlib import Path
from typing import Final

from trader_harness.providers.chatgpt.prep import (
    ACCOUNT_DIR_MODE,
    ACCOUNT_DIR_NAME,
    AUTH_FILE_MODES,
    AUTH_FILE_NAME,
    MAX_PARALLEL,
    EntryView,
    account_dir_refusal,
    auth_file_refusal,
    call_refusal,
    view_of,
)

UID: Final = 1103  # ai-codex (brain plan C23)


def _dir(mode: int = ACCOUNT_DIR_MODE, uid: int | None = UID) -> EntryView:
    return EntryView(exists=True, is_symlink=False, is_dir=True, is_file=False, mode=mode, uid=uid)


def _auth(mode: int = 0o600, uid: int | None = UID) -> EntryView:
    return EntryView(exists=True, is_symlink=False, is_dir=False, is_file=True, mode=mode, uid=uid)


def _patch(view: EntryView, **changes: object) -> EntryView:
    return dataclasses.replace(view, **changes)  # type: ignore[arg-type]


def test_one_call_per_auth_file() -> None:
    """B13: max_parallel is fixed at 1 (a second call would race the same auth.json)."""
    assert MAX_PARALLEL == 1
    assert ACCOUNT_DIR_NAME == ".codex"
    assert AUTH_FILE_NAME == "auth.json"
    assert frozenset({0o600, 0o400}) == AUTH_FILE_MODES


def test_a_passing_account_directory() -> None:
    assert account_dir_refusal(_dir(), uid=UID) is None
    # a platform without an owner field cannot prove ownership but is not refused for it
    assert account_dir_refusal(_dir(uid=None), uid=UID) is None


def test_the_account_directory_refusals() -> None:
    missing = EntryView(
        exists=False, is_symlink=False, is_dir=False, is_file=False, mode=None, uid=None
    )
    assert account_dir_refusal(missing, uid=UID) == "account_dir_missing"
    assert account_dir_refusal(_patch(_dir(), is_symlink=True), uid=UID) == "account_dir_symlink"
    assert account_dir_refusal(_patch(_dir(), is_dir=False, is_file=True), uid=UID) == (
        "account_dir_not_dir"
    )
    for mode in (0o755, 0o770, 0o600, 0o777):
        assert account_dir_refusal(_dir(mode=mode), uid=UID) == "account_dir_mode", oct(mode)
    assert account_dir_refusal(_dir(uid=1101), uid=UID) == "account_dir_owner"


def test_a_passing_auth_file() -> None:
    for mode in sorted(AUTH_FILE_MODES):
        assert auth_file_refusal(_auth(mode=mode), uid=UID) is None, oct(mode)


def test_the_auth_file_refusals() -> None:
    missing = EntryView(
        exists=False, is_symlink=False, is_dir=False, is_file=False, mode=None, uid=None
    )
    assert auth_file_refusal(missing, uid=UID) == "auth_missing"
    assert auth_file_refusal(_patch(_auth(), is_symlink=True), uid=UID) == "auth_symlink"
    assert auth_file_refusal(_patch(_auth(), is_file=False, is_dir=True), uid=UID) == (
        "auth_not_file"
    )
    for mode in (0o644, 0o660, 0o640, 0o700, 0o000):
        assert auth_file_refusal(_auth(mode=mode), uid=UID) == "auth_mode", oct(mode)
    assert auth_file_refusal(_auth(uid=0), uid=UID) == "auth_owner"


def test_the_wrapper_judges_the_directory_before_the_file(tmp_path: Path) -> None:
    assert call_refusal(tmp_path, uid=UID) == "account_dir_missing"
    account_dir = tmp_path / ACCOUNT_DIR_NAME
    account_dir.mkdir()
    # on this platform the fresh directory's mode/owner may differ from the POSIX pin; the pure
    # rules above own the mode/owner verdicts, the wrapper must reach the file check or refuse
    # the directory, never crash and never open anything
    verdict = call_refusal(tmp_path, uid=UID)
    assert verdict in {"account_dir_mode", "account_dir_owner", "auth_missing"}


def test_view_of_a_missing_path_and_a_real_directory(tmp_path: Path) -> None:
    missing = view_of(tmp_path / "nope")
    assert not missing.exists
    assert not missing.is_symlink
    assert not missing.is_dir
    assert not missing.is_file
    found = view_of(tmp_path)
    assert (found.exists, found.is_dir, found.is_file, found.is_symlink) == (
        True,
        True,
        False,
        False,
    )
    file_view = view_of(tmp_path / "f.txt")
    assert not file_view.exists
