"""Pre-call file assertions of the ChatGPT (codex_cli) provider (brain plan task B13).

Before the runner (task B6) spawns a call, this module judges the account's ``CODEX_HOME``
(``<account home>/.codex``) and its ``auth.json`` by ``os.lstat`` alone: existence, kind,
ownership and mode. No file is ever OPENED here (task B6, test T-S6: a call, a probe or a
sign-in never opens a credential path), and the content of ``auth.json`` is never read anywhere
in the program. One account runs one call at a time (``MAX_PARALLEL`` is 1: a parallel second
call would race the same ``auth.json`` rotation, brain plan B13 citing the vendor's CI/CD auth
document through the provider runtime report).

Owner document: the brain plan of 2026-10-15, task B13 (the Codex slice), section 5.1
    (per-provider pre-call file assertions only; no process), B6 (account directories 0700 and
    owned, checked with lstat only); the ai-tools runbook, sign-in step 3 (``auth.json`` mode
    0600, a 0600 backup before any re-login); the O2 captures of 2026-10-15 (``CODEX_HOME`` is
    ``{home}/.codex``).

No environment is read here (the child environment comes from ``brain_specs.render_env`` only),
and no process is started (contract AR-B-11-SPAWN lands with task B6).
"""

import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Final

MAX_PARALLEL: Final = 1
"""Brain plan B13: one call per account (``auth.json``), never two in parallel."""
ACCOUNT_DIR_NAME: Final = ".codex"
"""The provider's home directory under the account home (``CODEX_HOME``; O2 captures)."""
AUTH_FILE_NAME: Final = "auth.json"
"""The sign-in file the account holds (ai-tools runbook step 3). Its NAME only: never opened."""
ACCOUNT_DIR_MODE: Final = 0o700
"""Brain plan B6: account directories are 0700."""
AUTH_FILE_MODES: Final = frozenset({0o600, 0o400})
"""Ai-tools runbook step 3 (0600) and its probe (0600 or 0400 pass, anything wider is warned)."""


@dataclass(frozen=True, slots=True)
class EntryView:
    """What one ``os.lstat`` says about a path, never following a link.

    ``mode`` is the permission bits (``stat.S_IMODE``) and ``uid`` the owner; both are ``None``
    when the path does not exist or the platform has no owner field.
    """

    exists: bool
    is_symlink: bool
    is_dir: bool
    is_file: bool
    mode: int | None
    uid: int | None


def view_of(path: Path) -> EntryView:
    """The ``os.lstat`` view of ``path``; a missing or unreadable path is ``exists=False``."""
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
    """Why a ``CODEX_HOME`` view refuses a call, or ``None`` (lstat-only; brain plan B6)."""
    if not view.exists:
        return "account_dir_missing"
    if view.is_symlink:
        return "account_dir_symlink"
    if not view.is_dir:
        return "account_dir_not_dir"
    if view.mode != ACCOUNT_DIR_MODE:
        return "account_dir_mode"
    if view.uid is not None and view.uid != uid:
        return "account_dir_owner"
    return None


def auth_file_refusal(view: EntryView, *, uid: int) -> str | None:
    """Why an ``auth.json`` view refuses a call, or ``None``: a regular file, never a link,
    owner-only (0600 or 0400), owned by the account; the file is never opened."""
    if not view.exists:
        return "auth_missing"
    if view.is_symlink:
        return "auth_symlink"
    if not view.is_file:
        return "auth_not_file"
    if view.mode not in AUTH_FILE_MODES:
        return "auth_mode"
    if view.uid is not None and view.uid != uid:
        return "auth_owner"
    return None


def call_refusal(home: Path, *, uid: int) -> str | None:
    """The pre-call refusal of the account whose home is ``home``, or ``None``.

    The account directory is judged first; its ``auth.json`` only when the directory passes.
    """
    account_dir = home / ACCOUNT_DIR_NAME
    refusal = account_dir_refusal(view_of(account_dir), uid=uid)
    if refusal is not None:
        return refusal
    return auth_file_refusal(view_of(account_dir / AUTH_FILE_NAME), uid=uid)
