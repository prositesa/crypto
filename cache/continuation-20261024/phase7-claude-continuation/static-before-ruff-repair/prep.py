"""Claude B6/Phase 7 pre-call metadata and explicit environment checks.

The privileged caller supplies the expected CLI owner and final child environment.
Neither value authenticates that caller. Brain AMENDMENT 6 keeps actual execution,
profile/tree verification, file custody, timeouts and attestation in attestd/IMAGE;
this module does not install a backend or produce authentication/readiness proof.

Only os.lstat is used: ancestors, the account home, its private .claude directory,
then the captured sign-in filename. No credential content, settings or instruction
file is opened, modified, copied or followed. A passing result describes metadata
at check time only; it does not close a filesystem race or prove a valid sign-in.

Owner: .cache/brain-design/PLAN.md B6 and AMENDMENT 6; provider-status-20261024.md
records the filename and owner-only mode. The retained B5 spec owns the environment.
"""

import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from trader_domain.brain_specs import CLAUDE_SPEC, env_name_forbidden

ACCOUNT_DIR_NAME: Final = ".claude"
AUTH_FILE_NAME: Final = ".credentials.json"
ACCOUNT_DIR_MODE: Final = 0o700
AUTH_FILE_MODES: Final = frozenset({0o600, 0o400})
ANCESTOR_WRITABLE: Final = 0o022
SPECIAL_MODE_BITS: Final = 0o7000
ROOT_UID: Final = 0
OWNER_EXECUTE: Final = 0o100
OTHER_EXECUTE: Final = 0o001
STATIC_ENV: Final = tuple(
    (name, value) for name, value in CLAUDE_SPEC.env_required if "{" not in value
)
"""The pinned static toggles, reused from B5; dynamic deadlines remain backend-owned."""


@dataclass(frozen=True, slots=True)
class EntryView:
    """Metadata for one lstat entry; missing or unreadable ownership never passes."""

    exists: bool
    is_symlink: bool
    is_dir: bool
    is_file: bool
    mode: int | None
    uid: int | None


def view_of(path: Path) -> EntryView:
    """Do not follow the final entry, open it, or echo an OS diagnostic."""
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
    return EntryView(
        exists=True,
        is_symlink=stat.S_ISLNK(info.st_mode),
        is_dir=stat.S_ISDIR(info.st_mode),
        is_file=stat.S_ISREG(info.st_mode),
        mode=stat.S_IMODE(info.st_mode),
        uid=getattr(info, "st_uid", None),
    )


def ancestor_refusal(view: EntryView, *, uid: int) -> str | None:
    """Ancestors must be directories owned by root or the declared account owner."""
    if not view.exists:
        return "ancestor_missing"
    if view.is_symlink:
        return "ancestor_symlink"
    if not view.is_dir or view.is_file:
        return "ancestor_not_dir"
    if view.uid is None or view.uid not in {ROOT_UID, uid}:
        return "ancestor_owner"
    if view.mode is None or view.mode & (ANCESTOR_WRITABLE | SPECIAL_MODE_BITS):
        return "ancestor_mode"
    execute = OWNER_EXECUTE if view.uid == uid else OTHER_EXECUTE
    if not view.mode & execute:
        return "ancestor_mode"
    return None


def account_dir_refusal(view: EntryView, *, uid: int) -> str | None:
    """The account home and Claude config directory require owned private metadata."""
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
    """Judge a regular owned 0600/0400 entry without opening or validating its bytes."""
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


def environment_refusal(home: Path, env: Mapping[str, str]) -> str | None:
    """Check only the supplied environment, using B5's forbidden-name predicate."""
    if any(env_name_forbidden(name) for name in env):
        return "environment_forbidden"
    if env.get("HOME") != str(home) or env.get("CLAUDE_CONFIG_DIR") != f"{home}/.claude":
        return "environment_home"
    if any(env.get(name) != value for name, value in STATIC_ENV):
        return "environment_toggle"
    return None


def call_refusal(home: Path, *, uid: int, env: Mapping[str, str]) -> str | None:
    """Stop before descending below any refused ancestor or opening any file.

    The caller's owner is an expectation, not an authenticated peer identity.
    Missing/insecure metadata refuses; None grants no authority or sign-in status.
    """
    if type(uid) is not int or uid <= ROOT_UID:
        return "account_uid"
    if (
        not home.is_absolute()
        or home == Path(home.anchor)
        or ".." in home.parts
        or "\x00" in str(home)
    ):
        return "account_home"
    refusal = environment_refusal(home, env)
    if refusal is not None:
        return refusal
    for ancestor in reversed(home.parents):
        refusal = ancestor_refusal(view_of(ancestor), uid=uid)
        if refusal is not None:
            return refusal
    for directory in (home, home / ACCOUNT_DIR_NAME):
        refusal = account_dir_refusal(view_of(directory), uid=uid)
        if refusal is not None:
            return refusal
    return auth_file_refusal(view_of(home / ACCOUNT_DIR_NAME / AUTH_FILE_NAME), uid=uid)
