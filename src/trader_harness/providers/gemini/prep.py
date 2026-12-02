"""Bounded Gemini pre-call assessment (brain plan B6 and AMENDMENT 6).

The retained, sanitized provider-status-20261024 inventory declares the relative
OAuth entry below; only its name and lstat metadata are used. No account file is
opened. Both private parent directories must pass before inspecting the next entry.
These observations are not a race-free open, proof of sign-in, or runtime authority.

The explicit child environment must disable agy auto-update. Settings operations
are pure transformations of an explicitly supplied object: no settings file is read
or written, and their result does not prove agy honors them or disables its tools.
Applying settings and enforcing isolation remain privileged attestd/IMAGE work;
the runner neither imports this module nor gains access to the AI-owned home.
"""

import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

ACCOUNT_DIR_PARTS: Final = (".gemini", "antigravity-cli")
AUTH_FILE_NAME: Final = "antigravity-oauth-token"
ACCOUNT_DIR_MODE: Final = 0o700
AUTH_FILE_MODES: Final = frozenset({0o600, 0o400})
ROOT_UID: Final = 0
"""The declared account owner is the agy CLI uid (1102), never root (as for Claude)."""
UPDATE_ENV_NAME: Final = "AGY_CLI_DISABLE_AUTO_UPDATE"
UPDATE_ENV_VALUE: Final = "1"
SETTINGS_OVERRIDES: Final[tuple[tuple[str, bool | str], ...]] = (
    ("enableTelemetry", False),
    ("toolPermission", "strict"),
    ("useG1Credits", False),
)
_SETTINGS_REFUSALS: Final = (
    "settings_telemetry",
    "settings_tool_permission",
    "settings_credits",
)


@dataclass(frozen=True, slots=True)
class EntryView:
    """One lstat observation; no followed link or opened file."""

    exists: bool
    is_symlink: bool
    is_dir: bool
    is_file: bool
    mode: int | None
    uid: int | None


def view_of(path: Path) -> EntryView:
    """Refuse inaccessible entries without exposing an OS diagnostic."""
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
    """Each declared parent must be an owned 0700 directory."""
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
    """Assess regular, owner-only metadata; never inspect OAuth contents."""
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
    """Judge only the caller-supplied child environment, never the parent."""
    if env.get(UPDATE_ENV_NAME) != UPDATE_ENV_VALUE:
        return "auto_update_not_disabled"
    return None


def call_refusal(home: Path, *, uid: int, env: Mapping[str, str]) -> str | None:
    """Assess explicit identity/environment and the three declared path entries.

    None means only that these observations passed; it is not a launch capability,
    authenticated status, settings application, or completion of pre-call checks.
    The privileged caller owns the trusted home/uid binding and subsequent access.
    """
    if type(uid) is not int or uid <= ROOT_UID:
        return "account_uid"
    refusal = environment_refusal(env)
    if refusal is not None:
        return refusal
    account_dir = home
    for part in ACCOUNT_DIR_PARTS:
        account_dir /= part
        refusal = account_dir_refusal(view_of(account_dir), uid=uid)
        if refusal is not None:
            return refusal
    return auth_file_refusal(view_of(account_dir / AUTH_FILE_NAME), uid=uid)


def merge_settings(existing: Mapping[str, object]) -> dict[str, object]:
    """Return the B6 overrides without changing the supplied settings object.

    Unknown keys and values are preserved. This is not a JSON parser, a filesystem
    writer, or evidence that the vendor applied these values.
    """
    if any(type(key) is not str for key in existing):
        raise ValueError("settings_key")
    merged = dict(existing)
    merged.update(SETTINGS_OVERRIDES)
    return merged


def settings_refusal(settings: Mapping[str, object]) -> str | None:
    """Require the exact declared scalars: integer zero is not boolean false."""
    for (name, expected), refusal in zip(SETTINGS_OVERRIDES, _SETTINGS_REFUSALS, strict=True):
        value = settings.get(name)
        if type(value) is not type(expected) or value != expected:
            return refusal
    return None
