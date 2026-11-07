"""Grok pre-call assertions (brain plan B13 and B6), using lstat only.

The captured installation inventory (.cache/brain-design/provider-status-20261024.md)
names ``<account home>/.grok/auth.json`` with owner-only permissions. The B6 directory
rule is 0700; the existing provider prep policy permits 0600 or 0400 for the regular
sign-in file. Neither its contents nor any other account file is opened here.

B13 requires ``GROK_MEMORY=0``. It is checked in the explicitly supplied child
environment; this module never reads the parent environment, starts a process, or
changes login state. Passing these local checks does not prove a working subscription.
"""

import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

ACCOUNT_DIR_NAME: Final = ".grok"
AUTH_FILE_NAME: Final = "auth.json"
ACCOUNT_DIR_MODE: Final = 0o700
AUTH_FILE_MODES: Final = frozenset({0o600, 0o400})
MEMORY_ENV_NAME: Final = "GROK_MEMORY"
MEMORY_ENV_VALUE: Final = "0"


@dataclass(frozen=True, slots=True)
class EntryView:
    """A single lstat result, without following links or opening the entry."""

    exists: bool
    is_symlink: bool
    is_dir: bool
    is_file: bool
    mode: int | None
    uid: int | None


def view_of(path: Path) -> EntryView:
    """Missing and inaccessible entries refuse equally; no OS error is echoed."""
    try:
        info = os.lstat(path)
    except OSError:
        return EntryView(
            exists=False,
            is_symlink=False,
            is_dir=False,
            is_file=False,
            mode=None,
            uid=None,
        )
    uid: int | None = getattr(info, "st_uid", None)
    return EntryView(
        exists=True,
        is_symlink=stat.S_ISLNK(info.st_mode),
        is_dir=stat.S_ISDIR(info.st_mode),
        is_file=stat.S_ISREG(info.st_mode),
        mode=stat.S_IMODE(info.st_mode),
        uid=uid,
    )


def account_dir_refusal(view: EntryView, *, uid: int) -> str | None:
    """Require an owned 0700 directory, never a symlink or an unknown owner."""
    if not view.exists:
        return "account_dir_missing"
    if view.is_symlink:
        return "account_dir_symlink"
    if not view.is_dir or view.is_file:
        return "account_dir_not_dir"
    if view.mode != ACCOUNT_DIR_MODE:
        return "account_dir_mode"
    if view.uid is None or view.uid != uid:
        return "account_dir_owner"
    return None


def auth_file_refusal(view: EntryView, *, uid: int) -> str | None:
    """Require an owned regular 0600/0400 entry, without reading its contents."""
    if not view.exists:
        return "auth_missing"
    if view.is_symlink:
        return "auth_symlink"
    if not view.is_file or view.is_dir:
        return "auth_not_file"
    if view.mode not in AUTH_FILE_MODES:
        return "auth_mode"
    if view.uid is None or view.uid != uid:
        return "auth_owner"
    return None


def environment_refusal(env: Mapping[str, str]) -> str | None:
    """B13 requires memory disabled in the supplied child environment."""
    if env.get(MEMORY_ENV_NAME) != MEMORY_ENV_VALUE:
        return "memory_not_disabled"
    return None


def call_refusal(home: Path, *, uid: int, env: Mapping[str, str]) -> str | None:
    """Check explicit ownership/environment, then the directory and sign-in entry.

    A refused environment or directory stops before any further filesystem access.
    The caller supplies the isolated account home and the final rendered environment.
    """
    if type(uid) is not int or uid < 0:
        return "account_uid"
    refusal = environment_refusal(env)
    if refusal is not None:
        return refusal
    account_dir = home / ACCOUNT_DIR_NAME
    refusal = account_dir_refusal(view_of(account_dir), uid=uid)
    if refusal is not None:
        return refusal
    return auth_file_refusal(view_of(account_dir / AUTH_FILE_NAME), uid=uid)
