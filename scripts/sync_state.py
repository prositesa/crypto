"""Three-way sync of the project: the laptop, GitHub and the router (task SYNC, 2026-10-17).

The user works on this project from the Windows laptop, from cloud sessions and, later, from
several AIs at once. Every version made anywhere must reach GitHub, every change on GitHub must
reach every place, and nothing may ever be lost. This script, standard library only, runs on
CPython 3.13 and 3.14, on Windows (Git for Windows) and on Linux::

    python -I scripts/sync_state.py sync            # also: pull, push
    python -I scripts/sync_state.py status          # read-only: what sync would do
    python -I scripts/sync_state.py hook start|stop # Claude Code hooks, always exit 0
    python -I scripts/sync_state.py deploy [--yes] [--dry-run] [--only NAME ...]
    python -I scripts/sync_state.py router inventory
    python -I scripts/sync_state.py watch [--interval 120]
    python -I scripts/sync_state.py install-task | uninstall-task   # Windows Task Scheduler

It also runs from a copy outside the tree (``--repo PATH``; the default is the repository of the
current directory).

What it does on every ``sync``:

* Code (tracked files) moves with ordinary git: ``git fetch``, then, unless an operation is in
  progress or tracked files are modified, ``origin/<branch>``, ``origin/main`` and the published
  commit of every other machine are merged into the current branch (fast-forward, else a merge
  commit; a conflict aborts the merge and is reported; never a rebase, a reset or a force; a
  merge that would overwrite an untracked or ignored local file is not started). The branch is
  pushed when origin's is an ancestor (else HEAD goes to ``sync-backup/<machine>/<branch>``);
  every dirty worktree is snapshotted to ``sync-wip/<machine>/<name>`` through a temporary index
  (the real index and working tree are untouched) and every local-only branch to
  ``sync-backup/<machine>/<branch>``.
* The git-ignored working folders (``.cache/``, ``_wf/``, the Claude Code memory of the project
  and ``.cache/sync-router/``) are mirrored into the orphan branch ``sync-state`` with a per-file
  three-way merge against the state this clone last synced (``<git-common-dir>/sync-state/``).
  A conflict keeps the local file and writes the other version beside it; a remote deletion moves
  the local file to a trash folder; nothing is overwritten that changed locally (a file is read
  again before it is replaced). When origin's state no longer holds the commit this clone last
  synced (rewritten or deleted), the merge runs without a base, so nothing is overwritten or
  trashed, and the old commit stays a parent. Secrets are kept out by name, directory and
  content, large and generated files by size, suffix and directory; every skipped item is
  reported in ``machines/<machine>.json``, never silently.
* Where the router answers, its file inventory (paths and hashes only) goes into the state too.

Every git operation on mirrored data is byte exact (``fast-import`` blobs, a temporary index,
``write-tree``, ``commit-tree``, a fast-forward-only push). Every child process goes through one
injectable runner, so the tests fake ssh, scp and schtasks. No clock is read (the clock rule):
waits use ``threading.Event().wait``.

The hook runs within a time budget (no network call starts after HOOK_BUDGET_S) and skips the
router, because an AI session waits for it.

Exit codes: 0 completed (conflicts and skips are reported, not failures), 1 a step failed, 2 usage.
"""

import argparse
import contextlib
import ctypes
import dataclasses
import errno
import fnmatch
import hashlib
import html
import json
import math
import os
import platform
import re
import shlex
import shutil
import stat
import subprocess
import sys
import threading
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Final, Protocol

# --- exit codes and limits ---------------------------------------------------------------------
EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
EXIT_USAGE: Final = 2
FORMAT: Final = 1
# Bumped whenever the selection filter changes: the stat cache of an older filter is discarded,
# so every file is scanned again under the new rules.
FILTER_VERSION: Final = 3

MIB: Final = 1024 * 1024
MAX_FILE_BYTES: Final = 25 * MIB
TEXT_SNIFF_BYTES: Final = 8192
BLOB_BATCH_BYTES: Final = 64 * MIB
PUSH_ROUNDS: Final = 3
# A file whose mtime is this close to the last save of the stat cache is hashed again (racy git).
RACY_MARGIN_NS: Final = 3_000_000_000
# More deletions than this in one run (local deletions going up, or remote deletions moving local
# files to the trash) are refused unless --allow-deletions is given.
MAX_LOCAL_DELETIONS: Final = 100
SHORT_SHA: Final = 8
DETAIL_CHARS: Final = 200
LONG_PATH_CHARS: Final = 240
# The longest file name (one path part) in bytes on Linux; Windows counts UTF-16 units, which a
# UTF-8 byte count never undercounts, so a name within this limit fits both.
NAME_MAX_BYTES: Final = 255

LOCK_WAIT_S: Final = 60.0
HOOK_LOCK_WAIT_S: Final = 20.0
LOCK_POLL_S: Final = 1.0
# An elapsed lock budget can overrun only by one in-flight liveness probe, plus local I/O.
LOCK_PROBE_TIMEOUT_S: Final = 5.0
# A lock file that stays unreadable for this many polls was left by a crash during its creation.
CORRUPT_LOCK_POLLS: Final = 3
# Takeovers of a stale (or vanishing) lock per acquisition, so two takers cannot loop forever.
LOCK_RETRIES: Final = 5
BOOT_ID_FILE: Final = "/proc/sys/kernel/random/boot_id"
# /proc/<pid>/stat: field 22 (starttime) is index 19 of the fields after the command name.
PROC_START_INDEX: Final = 19
REPLACE_ATTEMPTS: Final = 5
# Windows' ERROR_NOT_SAME_DEVICE: a rename across drives.
NOT_SAME_DEVICE: Final = 17
REPLACE_RETRY_S: Final = 0.2
WATCH_INTERVAL_S: Final = 120.0
LOG_ROTATE_BYTES: Final = MIB
LOG_KEEP: Final = 2
HOOK_MAX_LINES: Final = 25
REPORT_DETAIL_LINES: Final = 12
# The hook holds an AI session's start and every reply: after HOOK_BUDGET_S (lock wait included)
# no further network call is started, and each one is cut after HOOK_NETWORK_TIMEOUT_S, so a
# stalled remote costs well under a minute. Local git work is never cut short (a killed merge
# would leave the repository half merged).
HOOK_BUDGET_S: Final = 35.0
HOOK_NETWORK_TIMEOUT_S: Final = 15.0

QUICK_TIMEOUT_S: Final = 120.0
NETWORK_TIMEOUT_S: Final = 600.0
SSH_TIMEOUT_S: Final = 120.0
TEST_TIMEOUT_S: Final = 600.0
MISSING_TOOL_CODE: Final = 127
TIMEOUT_CODE: Final = 124
NETWORK_TOOLS: Final = frozenset({"ssh", "scp"})
NETWORK_GIT_COMMANDS: Final = frozenset({"fetch", "push"})
GIT_VALUE_OPTIONS: Final = frozenset({"-c", "-C"})
NO_WINDOW: Final = int(getattr(subprocess, "CREATE_NO_WINDOW", 0))

# --- names --------------------------------------------------------------------------------------
GIT: Final = "git"
ORIGIN: Final = "origin"
STATE_BRANCH: Final = "sync-state"
REMOTE_STATE: Final = f"refs/remotes/{ORIGIN}/{STATE_BRANCH}"
WIP_PREFIX: Final = "sync-wip"
BACKUP_PREFIX: Final = "sync-backup"
SYNC_BRANCH_PREFIXES: Final = (STATE_BRANCH, f"{WIP_PREFIX}/", f"{BACKUP_PREFIX}/")
FETCH_REFSPEC: Final = f"+refs/heads/*:refs/remotes/{ORIGIN}/*"
# "[remote rejected]" reasons that mean another push held the ref at that moment.
BUSY_MARKS: Final = ("failed to update ref", "cannot lock ref", "lock")
STATE_DIR_NAME: Final = "sync-state"
BASE_FILE: Final = "base.json"
MACHINE_FILE: Final = "machine"
LOCK_FILE: Final = "lock"
TRASH_DIR: Final = "trash"
WATCH_LOG: Final = "watch.log"
TMP_SUFFIX: Final = ".sync-tmp"
CONFLICT_MARK: Final = ".sync-conflict-"
README_PATH: Final = "README.md"
MACHINES_DIR: Final = "machines"
MODE_FILE: Final = "100644"
MODE_EXEC: Final = "100755"
REGULAR_MODES: Final = frozenset({MODE_FILE, MODE_EXEC})
EXEC_BITS: Final = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
MACHINE_RE: Final = re.compile(r"[^a-z0-9-]+")
SHA_RE: Final = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
REF_UNSAFE_RE: Final = re.compile(r"[^A-Za-z0-9._/-]+")
MEMORY_KEY_RE: Final = re.compile(r"[^A-Za-z0-9]")
OS_PREFIXES: Final = {"Windows": "win-", "Linux": "linux-", "Darwin": "mac-"}
CASE_INSENSITIVE_SYSTEMS: Final = frozenset({"Windows", "Darwin"})
SCRUBBED_ENV: Final = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_COMMON_DIR",
    "GIT_NAMESPACE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_PREFIX",
)
OPERATION_MARKERS: Final = (
    ("MERGE_HEAD", "merge in progress"),
    ("REBASE_HEAD", "rebase in progress"),
    ("rebase-merge", "rebase in progress"),
    ("rebase-apply", "rebase or am in progress"),
    ("CHERRY_PICK_HEAD", "cherry-pick in progress"),
    ("REVERT_HEAD", "revert in progress"),
    ("BISECT_LOG", "bisect in progress"),
)
HOOK_REMINDER: Final = "sync: read AGENTS.md and docs/HANDOFF.md before other work"
ROUTER_NOT_CHECKED: Final = "not checked by the hook"
TASK_NAME: Final = "CRYPTO sync"
STARTUP_DIR_PARTS: Final = ("Microsoft", "Windows", "Start Menu", "Programs", "Startup")
STARTUP_FILE: Final = "CRYPTO sync.cmd"
TASK_XML_FILE: Final = "task.xml"
TASK_XML: Final = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>CRYPTO sync (scripts/sync_state.py watch)</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>{account}</UserId>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{account}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
    <RestartOnFailure>
      <Interval>PT1M</Interval>
      <Count>999</Count>
    </RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{command}</Command>
      <Arguments>{arguments}</Arguments>
    </Exec>
  </Actions>
</Task>
"""

# --- the selection filter -----------------------------------------------------------------------
EXCLUDED_DIRS: Final = frozenset(
    {
        "venv", ".venv", "venv-private", "clean-venv", "private-runtime", "site-packages",
        "__pycache__", "node_modules", ".hypothesis", "hypothesis", ".mypy_cache", ".ruff_cache",
        ".pytest_cache", ".import_linter_cache", ".git", ".tox", ".nox",
        "pt-tmp", "basetemp",
    }
)  # fmt: skip
# A directory beside an archive of the same name (``source/`` next to ``source.zip``) is an
# extracted copy of that archive: the archive and its manifest already hold it, so the copy is
# never mirrored.
EXTRACTED_ARCHIVE_SUFFIX: Final = ".zip"
# The secret directories of the project's .gitignore (``secrets/``, ``secret/``), at any depth.
SECRET_DIRS: Final = frozenset({"secrets", "secret"})
# Tool caches at the top of .cache/ (mypy, ruff, import-linter, hypothesis and their variants).
CACHE_TOP_EXCLUDED: Final = re.compile(r"^(mypy|ruff|import-linter|hypothesis)([-_].*)?$")
ROUTER_DIR: Final = "sync-router"
EXCLUDED_SUFFIXES: Final = (
    ".tar", ".tgz", ".gz", ".bz2", ".xz", ".zst", ".zip", ".7z", ".rar", ".whl", ".egg", ".dll",
    ".exe", ".pyd", ".so", ".dylib", ".lib", ".obj", ".pdb", ".pyc", ".pyo", ".db", ".db-wal",
    ".db-shm", ".db-journal", ".sqlite", ".sqlite3", ".msi", ".iso", ".img", ".qcow2", ".vhd",
    ".vhdx",
)  # fmt: skip
TRANSCRIPT_SUFFIX: Final = ".jsonl"
# The secret-name rules of the project's .gitignore, matched on the lowercased basename.
SECRET_NAMES: Final = (
    ".env", ".env.*", "*.env", "*.pem", "*.key", "*.p8", "*.p12", "*.pfx", "*.der", "*.crt",
    "*.cer", "*.jks", "*.kdbx", "id_rsa*", "id_ed25519*", "id_ecdsa*", "*.ppk",
    "credentials*.json", "auth.json", "token*.json", "*.token", "*.secret", "*.keystore",
    "*secret*.[jtyic]*", "*api_key*.[jtyic]*", "*api-key*.[jtyic]*", "*apikey*.[jtyic]*",
    "*password*.[jtyic]*", "*passwd*.[jtyic]*", "*credential*.[jtyic]*", "token.[jtyic]*",
    "tokens.[jtyic]*", "bootstrap.toml",
)  # fmt: skip
# High-precision content patterns only; a hit names the pattern, never the matched text.
SECRET_PATTERNS: Final = (
    ("private key", re.compile(rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    (
        "wireguard key",
        re.compile(
            rb"^\s*(PrivateKey|PresharedKey)\s*=\s*[A-Za-z0-9+/]{42,43}=",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
    ("github token", re.compile(rb"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("github token", re.compile(rb"github_pat_[A-Za-z0-9_]{40,}")),
    ("anthropic key", re.compile(rb"sk-ant-[A-Za-z0-9_-]{20,}")),
    # Do not treat the ending of an identifier (for example risk-instrument-...) as a key.
    ("openai key", re.compile(rb"(?<![A-Za-z0-9_])sk-(?:proj-)?[A-Za-z0-9_-]{32,}")),
    ("aws key", re.compile(rb"AKIA[0-9A-Z]{16}")),
    ("google key", re.compile(rb"AIza[0-9A-Za-z_-]{35}")),
    ("slack token", re.compile(rb"xox[abprs]-[A-Za-z0-9-]{10,}")),
)
# Files new in a WIP snapshot (untracked, which a plain push would never publish) are also
# screened for a key-like value assigned to a key-like name, the shape exchange keys (Kraken,
# OKX, Binance) have: no prefix a high-precision pattern could match. A false hit only keeps
# that file out of the snapshot, reported in skipped.
ASSIGNED_SECRET_PATTERNS: Final = (
    (
        "secret assignment",
        re.compile(
            rb"(?:key|secret|passphrase|password|passwd|token)[\"']?\s*[:=]\s*[\"']"
            rb"(?=[A-Za-z+/=-]*[0-9])[A-Za-z0-9+/=-]{20,}[\"']",
            re.IGNORECASE,
        ),
    ),
    (
        "secret assignment",
        re.compile(
            rb"^\s*(?:export\s+)?[A-Za-z0-9_]*(?:key|secret|passphrase|password|passwd|token)"
            rb"\s*=\s*(?=[A-Za-z+/=-]*[0-9])[A-Za-z0-9+/=-]{20,}\s*$",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
)
CREDENTIAL_URL_RE: Final = re.compile(r"://[^/@\s]+@")
WINDOWS_RESERVED: Final = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$", re.IGNORECASE)
WINDOWS_BAD_CHARS: Final = re.compile(r'[<>:"|?*\x00-\x1f\\]')
# A state path component that could lead a local write out of its mirrored folder or into a git
# directory, on any OS: empty, "." or "..", ".git" in any case or as its 8.3 short name, and
# anything holding a backslash, a colon (drive letter, alternate data stream) or a NUL.
UNSAFE_PART: Final = re.compile(r"^(?:\.{0,2}|\.git|git~[0-9]+)$|[\\:\x00]", re.IGNORECASE)

# --- the router -----------------------------------------------------------------------------------
MANIFEST_PATH: Final = "router/manifest.json"
INVENTORY_PATH: Final = "router/inventory.json"
SSH_CONNECT_TIMEOUT: Final = 8
# ssh exits 255 for its own errors; any other status is the remote command's (xargs exits 123
# when one file could not be hashed, which still is an answer from the router).
SSH_ERROR_CODE: Final = 255
NOT_CONNECTED_CODES: Final = frozenset({SSH_ERROR_CODE, MISSING_TOOL_CODE, TIMEOUT_CODE})
SSH_OPTIONS: Final = (
    "-o",
    "BatchMode=yes",
    "-o",
    f"ConnectTimeout={SSH_CONNECT_TIMEOUT}",
    "-o",
    "StrictHostKeyChecking=accept-new",
)
# On Windows the router key (passphrase-protected) is held by the Windows ssh-agent service, and
# only the Windows OpenSSH build reaches that agent. Git Bash puts Git's own ssh first on PATH, and
# that one cannot use it, so ssh and scp are taken from <SystemRoot>\System32\OpenSSH.
WINDOWS_OPENSSH_DIR: Final = ("System32", "OpenSSH")
SYSTEM_ROOT_NAMES: Final = ("SystemRoot", "SYSTEMROOT")
DST_RE: Final = re.compile(r"^/[A-Za-z0-9._/-]+$")
# Neither the user nor the host may start with "-": ssh would read either as an option.
HOST_RE: Final = re.compile(r"^(?:[A-Za-z0-9_][A-Za-z0-9._-]*@)?[A-Za-z0-9][A-Za-z0-9._-]*$")
FILE_MODE_RE: Final = re.compile(r"^0?[0-7]{3}$")
MAX_PORT: Final = 65535
PYTHON_PLACEHOLDER: Final = "{python}"
SHA256_HEX: Final = 64
SHA1_HEX: Final = 40
INVENTORY_NAMES: Final = ("*.py", "*.sh", "*.json", "*.toml", "*.conf", "*.service")
INVENTORY_PRUNE: Final = (".*", "venv", "node_modules", "tape", "archive", "__pycache__")
INVENTORY_MAX_SIZE: Final = "-2048k"
SKELETON_MANIFEST: Final = {
    "format": FORMAT,
    "host": "trader@172.31.0.2",
    "port": 22,
    "identity": "~/.ssh/trader_vps_ed25519",
    "auto_deploy": False,
    "inventory_roots": ["/home/trader", "/data"],
    "entries": [],
}
SRC_PREFIXES: Final = {"cache/": (".cache",), "wf/": ("_wf",), "repo/": ()}

README_TEXT: Final = """# sync-state

This orphan branch is written by `scripts/sync_state.py` only. It mirrors the git-ignored
working folders of the project between the machines that work on it (the laptop, cloud
sessions, other AIs):

- `cache/`         = `<repo>/.cache/` (without `.cache/sync-router/` and the tool caches)
- `wf/`            = `<repo>/_wf/`
- `router/`        = `<repo>/.cache/sync-router/` (deploy manifest, router inventory)
- `claude-memory/` = the Claude Code memory folder of the project (never the transcripts)
- `machines/<machine>.json` = what each machine saw on its last sync (written by that machine)

NEVER merge this branch into `main` or any code branch and never check it out in the project
working tree: it shares no history with the code. Every earlier version of every file stays in
the history of this branch.

Use: `python -I scripts/sync_state.py sync` (or `status`, `deploy`, `watch`); the docstring of
the script explains every command.
"""


# --- the process runner -------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Done:
    """The outcome of one child process: the exit code and the raw bytes of both streams."""

    code: int
    out: bytes = b""
    err: bytes = b""

    @property
    def ok(self) -> bool:
        """True when the process exited with status 0."""
        return self.code == 0

    def text(self) -> str:
        """Standard output as text (UTF-8; undecodable bytes kept as surrogates)."""
        return self.out.decode("utf-8", "surrogateescape")

    def detail(self) -> str:
        """The last non-empty line of the error (or output) stream, scrubbed, for a report."""
        for stream in (self.err, self.out):
            lines = [line.strip() for line in stream.decode("utf-8", "replace").splitlines()]
            lines = [line for line in lines if line]
            if lines:
                return scrub(lines[-1])[:DETAIL_CHARS]
        return f"exit status {self.code}"


class Runner(Protocol):
    """Runs one child process; the only way this module starts a process."""

    def __call__(
        self,
        argv: Sequence[str],
        *,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
        stdin: bytes | None = None,
        timeout: float = QUICK_TIMEOUT_S,
    ) -> Done:
        """Run ``argv`` (no shell) and return its outcome; never raises for a failing child."""
        ...


def run_process(
    argv: Sequence[str],
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    stdin: bytes | None = None,
    timeout: float = QUICK_TIMEOUT_S,
) -> Done:
    """The real runner: bytes in, bytes out, no console window under pythonw, bounded time."""
    try:
        done = subprocess.run(
            list(argv),
            cwd=cwd,
            env=None if env is None else dict(env),
            input=b"" if stdin is None else stdin,
            capture_output=True,
            check=False,
            timeout=timeout,
            creationflags=NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return Done(TIMEOUT_CODE, b"", f"{argv[0]}: timed out after {timeout:.0f} s".encode())
    except OSError as exc:
        return Done(MISSING_TOOL_CODE, b"", f"{argv[0]}: {type(exc).__name__}: {exc}".encode())
    return Done(done.returncode, done.stdout, done.stderr)


def git_subcommand(argv: Sequence[str]) -> str:
    """The subcommand of a git command line ("" when none), past the global options."""
    position = 1
    while position < len(argv):
        item = argv[position]
        if item in GIT_VALUE_OPTIONS:
            position += len(("option", "value"))
        elif item.startswith("-"):
            position += 1
        else:
            return item
    return ""


def is_network_call(argv: Sequence[str]) -> bool:
    """True for a child that talks to another machine: ssh, scp, git fetch and git push."""
    tool = Path(argv[0]).name.lower().removesuffix(".exe")
    if tool in NETWORK_TOOLS:
        return True
    return tool == GIT and git_subcommand(argv) in NETWORK_GIT_COMMANDS


@dataclass(frozen=True, slots=True)
class BudgetRunner:
    """The hook's runner: each network call is cut short, none starts once ``spent`` is set."""

    inner: Runner
    spent: threading.Event
    network_timeout: float = HOOK_NETWORK_TIMEOUT_S

    def __call__(
        self,
        argv: Sequence[str],
        *,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
        stdin: bytes | None = None,
        timeout: float = QUICK_TIMEOUT_S,
    ) -> Done:
        """Run ``argv`` through the inner runner within the hook's time budget."""
        if is_network_call(argv):
            if self.spent.is_set():
                return Done(TIMEOUT_CODE, b"", b"not started: the hook's time budget is used up")
            timeout = min(timeout, self.network_timeout)
        return self.inner(argv, cwd=cwd, env=env, stdin=stdin, timeout=timeout)


def emit(line: str) -> None:
    """Print one line in what the stream can encode (a cp1252 or ASCII pipe never crashes us)."""
    stream = sys.stdout
    if stream is None:
        return
    encoding = getattr(stream, "encoding", None) or "utf-8"
    print(line.encode(encoding, "backslashreplace").decode(encoding, "replace"))


def scrub(text: str) -> str:
    """Remove credentials from a message: user:token@ in URLs and anything a secret pattern hits."""
    text = CREDENTIAL_URL_RE.sub("://***@", text)
    raw = text.encode("utf-8", "surrogateescape")
    for _, pattern in SECRET_PATTERNS:
        raw = pattern.sub(b"[redacted]", raw)
    return raw.decode("utf-8", "replace")


class SyncError(Exception):
    """A step failed (network, git, file system); the command exits with status 1."""


class WorktreePrivacyError(SyncError):
    """Metadata cannot qualify this worktree for any physical Git operation."""


class LockBusyError(SyncError):
    """Another sync of this clone holds the lock."""


class UsageError(Exception):
    """The command line or the platform does not allow the command; exit status 2."""


# --- git ----------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Git:
    """git in one directory, through the runner, with paths quoted off."""

    root: Path
    runner: Runner
    env: Mapping[str, str]

    def run(
        self,
        *args: str,
        stdin: bytes | None = None,
        index: Path | None = None,
        timeout: float = QUICK_TIMEOUT_S,
    ) -> Done:
        """Run one git command; ``index`` points GIT_INDEX_FILE at a temporary index."""
        env = dict(self.env)
        if index is not None:
            env["GIT_INDEX_FILE"] = str(index)
        argv = [GIT, "-c", "core.quotepath=off", "-C", str(self.root), *args]
        return self.runner(argv, env=env, stdin=stdin, timeout=timeout)

    def must(
        self,
        *args: str,
        stdin: bytes | None = None,
        index: Path | None = None,
        timeout: float = QUICK_TIMEOUT_S,
    ) -> bytes:
        """Run one git command and return its output; a failure raises SyncError."""
        done = self.run(*args, stdin=stdin, index=index, timeout=timeout)
        if not done.ok:
            raise SyncError(f"git {args[0]} failed: {done.detail()}")
        return done.out

    def line(self, *args: str) -> str:
        """The trimmed text output of one git command."""
        return self.must(*args).decode("utf-8", "surrogateescape").strip()

    def rev(self, name: str, kind: str = "commit") -> str | None:
        """The object id of ``name`` peeled to ``kind``, or None when it does not exist."""
        done = self.run("rev-parse", "--verify", "--quiet", f"{name}^{{{kind}}}")
        text = done.text().strip()
        return text if done.ok and SHA_RE.match(text) else None

    def is_ancestor(self, older: str, newer: str) -> bool:
        """True when ``older`` is an ancestor of (or equal to) ``newer``."""
        done = self.run("merge-base", "--is-ancestor", older, newer)
        if done.code in {0, 1}:
            return done.code == 0
        raise SyncError(f"git merge-base failed: {done.detail()}")


def child_environment(environ: Mapping[str, str]) -> dict[str, str]:
    """The environment of every child: no inherited repository overrides, no prompts."""
    env = {key: value for key, value in environ.items() if key not in SCRUBBED_ENV}
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    return env


def split_z(data: bytes) -> list[str]:
    """The fields of a NUL-separated git output, decoded with surrogates for odd bytes."""
    return [item.decode("utf-8", "surrogateescape") for item in data.split(b"\0") if item]


def encode_path(path: str) -> bytes:
    """The exact bytes of a repository path (the inverse of the surrogateescape decode)."""
    return path.encode("utf-8", "surrogateescape")


# --- the context of one run ---------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Context:
    """Where everything is for one run, and the injected runner."""

    repo: Path
    git_dir: Path
    common: Path
    home: Path
    machine: str
    runner: Runner
    env: Mapping[str, str]
    system: str
    algo: str
    trailers: tuple[str, ...] = ()
    allow_deletions: bool = False
    # fnmatch patterns of state paths whose local deletions this run propagates past the mass guard.
    retire: tuple[str, ...] = ()
    # Set (by a timer) when the hook's time budget is used up; None outside the hook.
    budget: threading.Event | None = None

    @property
    def git(self) -> Git:
        """git in the repository's top level."""
        return Git(self.repo, self.runner, self.env)

    @property
    def windows(self) -> bool:
        """True on Windows: modes come from the state, long paths get the extended prefix."""
        return self.system == "Windows"

    @property
    def case_insensitive(self) -> bool:
        """True where the file system folds case (Windows, macOS)."""
        return self.system in CASE_INSENSITIVE_SYSTEMS

    @property
    def state_dir(self) -> Path:
        """``<git-common-dir>/sync-state``: base, stat cache, lock, trash, log."""
        return self.common / STATE_DIR_NAME


def find_repository(start: Path, runner: Runner, env: Mapping[str, str]) -> tuple[Path, Path, Path]:
    """The top level, this worktree's git dir and the common dir of the repository at ``start``."""
    git = Git(start, runner, env)
    top = git.line("rev-parse", "--show-toplevel")
    git = Git(Path(top), runner, env)
    lines = git.line(
        "rev-parse", "--path-format=absolute", "--absolute-git-dir", "--git-common-dir"
    ).splitlines()
    return Path(top), Path(lines[0]), Path(lines[-1])


def sanitize_machine(name: str) -> str:
    """Lowercase, ``[a-z0-9-]`` only, never empty."""
    cleaned = MACHINE_RE.sub("-", name.lower()).strip("-")
    return cleaned or "unknown"


def machine_name(state_dir: Path, environ: Mapping[str, str], system: str, *, create: bool) -> str:
    """SYNC_MACHINE, else the stored name, else a new one from the host name (stored if create)."""
    given = environ.get("SYNC_MACHINE", "").strip()
    if given:
        return sanitize_machine(given)
    stored = state_dir / MACHINE_FILE
    with contextlib.suppress(OSError):
        text = stored.read_text(encoding="utf-8").strip()
        if text:
            return sanitize_machine(text)
    name = OS_PREFIXES.get(system, "") + sanitize_machine(platform.node())
    if create:
        state_dir.mkdir(parents=True, exist_ok=True)
        stored.write_text(name + "\n", encoding="utf-8")
    return name


def trailers_of(environ: Mapping[str, str]) -> tuple[str, ...]:
    """The trailer lines of SYNC_COMMIT_TRAILERS (a literal backslash-n separates them)."""
    raw = environ.get("SYNC_COMMIT_TRAILERS", "")
    return tuple(line.strip() for line in raw.split("\\n") if line.strip())


def make_context(
    repo: Path | None,
    *,
    runner: Runner,
    environ: Mapping[str, str],
    home: Path,
    system: str,
    create: bool = True,
    allow_deletions: bool = False,
) -> Context:
    """Resolve the repository and the machine name; ``create`` stores a new machine name."""
    env = child_environment(environ)
    top, git_dir, common = find_repository(repo or Path.cwd(), runner, env)
    # All linked checkouts share enrollment/lock state. They must also share the ORIGINAL
    # cache and Claude memory, rather than restoring thousands of files into every Copilot
    # prewarm/worktree. WIP publication still inspects every registered worktree below.
    if common.name == ".git" and top != common.parent:
        original, original_dir, original_common = find_repository(common.parent, runner, env)
        if original != common.parent or original_common != common:
            raise SyncError("the original shared checkout could not be verified")
        top, git_dir = original, original_dir
    git = Git(top, runner, env)
    done = git.run("rev-parse", "--show-object-format")
    algo = done.text().strip() if done.ok and done.text().strip() else "sha1"
    state_dir = common / STATE_DIR_NAME
    return Context(
        repo=top,
        git_dir=git_dir,
        common=common,
        home=home,
        machine=machine_name(state_dir, environ, system, create=create),
        runner=runner,
        env=env,
        system=system,
        algo=algo,
        trailers=trailers_of(environ),
        allow_deletions=allow_deletions,
    )


def commit_message(subject: str, trailers: Sequence[str]) -> bytes:
    """A commit message with the trailer lines as the last paragraph."""
    body = subject + "\n"
    if trailers:
        body += "\n" + "\n".join(trailers) + "\n"
    return body.encode("utf-8")


# --- the lock -------------------------------------------------------------------------------------
def pid_alive(ctx: Context, pid: int, image: str = "", *, timeout: float = QUICK_TIMEOUT_S) -> bool:
    """True when process ``pid`` exists (running ``image``, on Windows, when one is given); an
    unanswerable question counts as alive (fail safe)."""
    if ctx.windows:
        done = ctx.runner(["tasklist", "/FI", f"PID eq {pid}", "/NH"], env=ctx.env, timeout=timeout)
        if not done.ok:
            return True
        text = done.text()
        found = re.search(rf"\b{pid}\b", text) is not None
        return found and (not image or image.lower() in text.lower())
    proc = Path("/proc")
    if proc.is_dir():
        return (proc / str(pid)).exists()
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def process_start(pid: int) -> str:
    """Linux: the boot id and the start time (in clock ticks after boot) of process ``pid``, which
    tell a lock holder from a later process that got the same pid; "" where unknown."""
    try:
        boot = Path(BOOT_ID_FILE).read_text(encoding="utf-8").strip()
        status = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    # The command name (field 2) may hold spaces and parentheses: count after its last ")".
    fields = status.rpartition(")")[2].split()
    if len(fields) <= PROC_START_INDEX:
        return ""
    return f"{boot}:{fields[PROC_START_INDEX]}"


def holder_alive(
    ctx: Context, holder: Mapping[str, object], *, timeout: float = QUICK_TIMEOUT_S
) -> bool:
    """True while the process that wrote the lock still runs.

    A lock is never nested, so one that names this very process is left over from an earlier
    hold whose removal failed (Windows refuses to delete a file another process is reading). A
    pid whose start time differs from the recorded one was reused after a crash or a reboot.
    """
    pid = holder.get("pid")
    if not isinstance(pid, int) or isinstance(pid, bool):
        return True
    if pid == os.getpid():
        return False
    image = holder.get("image")
    if not pid_alive(
        ctx, pid, image if isinstance(image, str) and ctx.windows else "", timeout=timeout
    ):
        return False
    start = holder.get("start")
    if ctx.windows or not isinstance(start, str) or not start:
        return True
    now = process_start(pid)
    return not now or now == start


def _create_lock(path: Path, payload: bytes) -> bool:
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except (FileExistsError, PermissionError):
        return False
    try:
        os.write(descriptor, payload)
    finally:
        os.close(descriptor)
    return True


def _lock_holder(path: Path) -> dict[str, object] | None:
    """The lock's content; raises FileNotFoundError when it vanished, None when unreadable."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise
    except (OSError, ValueError):
        return None
    return document if isinstance(document, dict) else None


def _take_over(path: Path, holder: dict[str, object] | None, token: str) -> None:
    """Remove a stale lock without removing a fresh one another process took meanwhile: the lock
    is renamed to a name of our own first (atomic), and put back when it is not the holder that
    was judged stale."""
    aside = path.with_name(f"{path.name}.stale-{token}")
    try:
        path.rename(aside)
    except OSError:
        return
    try:
        moved = _lock_holder(aside)
    except FileNotFoundError:
        return
    if moved != holder:
        with contextlib.suppress(OSError):
            os.link(aside, path)
    aside.unlink(missing_ok=True)


def acquire_lock(ctx: Context, wait_s: float) -> str:
    """Take the original exclusive lock, waiting an elapsed polling budget, not a poll count.

    A positive budget can overrun by one bounded liveness probe and local I/O/scheduling.
    Zero still performs the immediate attempt and bounded original stale-lock checks, without
    waiting for a live holder. This is neither a hard deadline nor a FIFO reservation.
    """
    if (
        isinstance(wait_s, bool)
        or not math.isfinite(wait_s)
        or wait_s < 0
        or wait_s > threading.TIMEOUT_MAX
    ):
        raise UsageError("lock wait must be finite and nonnegative within threading.TIMEOUT_MAX")
    ctx.state_dir.mkdir(parents=True, exist_ok=True)
    path = ctx.state_dir / LOCK_FILE
    token = os.urandom(SHORT_SHA).hex()
    me = {
        "pid": os.getpid(),
        "machine": ctx.machine,
        "token": token,
        "start": process_start(os.getpid()),
        "image": Path(sys.executable).name,
    }
    payload = json.dumps(me).encode()
    spent = threading.Event()
    timer = threading.Timer(wait_s, spent.set) if wait_s > 0 else None
    timer_started = False
    unreadable = 0
    retries = 0
    try:
        if timer is not None:
            timer.daemon = True
            timer.start()
            timer_started = True
        while not spent.is_set():
            if _create_lock(path, payload):
                return token
            try:
                holder = _lock_holder(path)
            except FileNotFoundError:
                holder = {}
            unreadable = unreadable + 1 if holder is None else 0
            stale = holder == {} or unreadable >= CORRUPT_LOCK_POLLS
            stale = stale or (
                not spent.is_set()
                and holder is not None
                and not holder_alive(ctx, holder, timeout=LOCK_PROBE_TIMEOUT_S)
            )
            if spent.is_set():
                break
            if stale and retries < LOCK_RETRIES:
                retries += 1
                if holder != {}:  # {}: the lock vanished by itself; just try to create it again
                    _take_over(path, holder, token)
                continue
            if wait_s == 0:
                break
            spent.wait(LOCK_POLL_S)
    finally:
        if timer is not None:
            timer.cancel()
            if timer_started:
                timer.join()
    raise LockBusyError(f"the sync lock is held ({path})")


def release_lock(ctx: Context, token: str) -> None:
    """Remove the lock if it is still ours (retried: a reader may hold it open on Windows)."""
    path = ctx.state_dir / LOCK_FILE
    waiter = threading.Event()
    with contextlib.suppress(OSError, ValueError):
        holder = _lock_holder(path)
        if holder is None or holder.get("token") != token:
            return
        for attempt in range(REPLACE_ATTEMPTS):
            try:
                path.unlink(missing_ok=True)
            except PermissionError:
                if attempt == REPLACE_ATTEMPTS - 1:
                    raise
                waiter.wait(REPLACE_RETRY_S)
            else:
                return


@contextlib.contextmanager
def held_lock(ctx: Context, wait_s: float, *, break_lock: bool = False) -> Iterator[None]:
    """Hold the clone's lock for the body; ``break_lock`` removes any existing lock first."""
    if break_lock:
        (ctx.state_dir / LOCK_FILE).unlink(missing_ok=True)
    token = acquire_lock(ctx, wait_s)
    try:
        yield
    finally:
        release_lock(ctx, token)


# --- file system helpers --------------------------------------------------------------------------
def io_path(path: Path, *, windows: bool) -> Path:
    """The path to hand to the OS: long Windows paths get the extended-length prefix."""
    text = str(path)
    if windows and len(text) >= LONG_PATH_CHARS and not text.startswith("\\\\"):
        return Path("\\\\?\\" + text)
    return path


def process_cwd(path: Path, *, windows: bool) -> Path:
    """Use an existing same-directory short name for Windows' bounded process cwd.

    Extended paths work for file IO, but CreateProcess still rejects a deep cwd.
    No alias is created and no filesystem or Windows setting is changed. A volume
    without a usable short name is refused before launching the process.
    """
    if not windows or len(str(path)) < LONG_PATH_CHARS:
        return path
    if sys.platform == "win32":
        original = io_path(path, windows=True)
        query = ctypes.WinDLL("kernel32", use_last_error=True).GetShortPathNameW
        query.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
        query.restype = ctypes.c_uint32
        buffer = ctypes.create_unicode_buffer(32768)
        count = query(str(original), buffer, len(buffer))
        if not 0 < count < len(buffer):
            raise SyncError("Windows process directory has no usable short name")
        text = buffer.value
        text = (
            "\\\\" + text[8:] if text.startswith("\\\\?\\UNC\\") else text.removeprefix("\\\\?\\")
        )
        short = Path(text)
        if len(text) >= LONG_PATH_CHARS or not short.is_absolute() or not short.samefile(original):
            raise SyncError("Windows process directory short name is unusable or changed")
        return short
    else:  # noqa: RET505 -- Keep native platform branches explicit for both type-check targets.
        raise SyncError("Windows process directory query requires Windows")


def state_name(name: str) -> str:
    """A local file name as it is spelled in the state (UTF-8 bytes, surrogates for the rest)."""
    return os.fsencode(name).decode("utf-8", "surrogateescape")


def local_name(name: str) -> str:
    """A state file name as the local file system spells it."""
    return os.fsdecode(encode_path(name))


def replace_file(source: Path, target: Path) -> None:
    """os.replace with a few retries (a virus scanner may hold the target on Windows)."""
    waiter = threading.Event()
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            source.replace(target)
        except PermissionError:
            if attempt == REPLACE_ATTEMPTS - 1:
                raise
            waiter.wait(REPLACE_RETRY_S)
        else:
            return


def temporary_name(name: str) -> str:
    """The temporary sibling of a file name, ``.<hash8>.sync-tmp``: short, because a name near
    the file system's limit plus a suffix would pass it (the file could never be written)."""
    digest = hashlib.sha256(name.encode("utf-8", "surrogatepass")).hexdigest()
    return f".{digest[:SHORT_SHA]}{TMP_SUFFIX}"


def write_atomic(target: Path, data: bytes, *, executable: bool | None, windows: bool) -> None:
    """Write a temporary sibling and replace the target with it; creates the directories."""
    target = io_path(target, windows=windows)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(temporary_name(target.name))
    with temporary.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    if executable is not None and not windows:
        mode = temporary.stat().st_mode
        readable = (mode & 0o444) >> 2
        temporary.chmod((mode | readable) if executable else (mode & ~EXEC_BITS))
    replace_file(temporary, target)


def move_file(source: Path, destination: Path) -> None:
    """Move a file by renaming it, so a failure leaves nothing behind (a copy that could not
    remove its source would add one more copy on every retry). Only across volumes (the Claude
    memory can be on another drive than the repository) is it copied, and the copy is removed
    again when the source cannot be."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        source.rename(destination)
    except OSError as exc:
        if exc.errno != errno.EXDEV and getattr(exc, "winerror", None) != NOT_SAME_DEVICE:
            raise
    else:
        return
    shutil.copy2(source, destination)
    try:
        source.unlink()
    except OSError:
        destination.unlink(missing_ok=True)
        raise


def save_json(path: Path, document: object) -> None:
    """Write a JSON document atomically (sorted keys, indent 1, trailing newline)."""
    data = (json.dumps(document, sort_keys=True, indent=1) + "\n").encode("utf-8")
    write_atomic(path, data, executable=None, windows=False)


def json_bytes(document: object) -> bytes:
    """The canonical bytes of a state JSON document."""
    return (json.dumps(document, sort_keys=True, indent=1) + "\n").encode("utf-8")


# --- the selection filter -------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Skip:
    """One item that was not taken, and why."""

    path: str
    size: int
    reason: str

    def document(self) -> dict[str, object]:
        """The machines/<m>.json form."""
        return {"path": self.path, "bytes": self.size, "reason": self.reason}


def name_reason(name: str, *, memory: bool = False) -> str | None:
    """Why a file name is not taken (unsafe, secret name, suffix, transcript), or None."""
    # A copied worktree holds a regular FILE named ".git" (its gitdir pointer). Taken, its state
    # path would fail ``Folder.local`` and stop the whole state round, so it is skipped here.
    if UNSAFE_PART.search(name):
        return "unsafe name"
    lower = name.lower()
    if any(fnmatch.fnmatchcase(lower, pattern) for pattern in SECRET_NAMES):
        return "secret name"
    if lower.endswith(EXCLUDED_SUFFIXES):
        return "excluded suffix"
    if memory and lower.endswith(TRANSCRIPT_SUFFIX):
        return "transcript (.jsonl)"
    return None


def _scan_forms(data: bytes) -> list[bytes]:
    """The byte forms a secret scan reads: the raw bytes always (a PEM block can follow binary
    bytes), plus the UTF-8 form of UTF-16 text (a NUL in every other byte hides it from a byte
    pattern)."""
    forms = [data]
    if b"\0" in data[:TEXT_SNIFF_BYTES]:
        # Without a BOM either byte order decodes without error (into garbage for the wrong
        # one), so both are scanned.
        for codec in ("utf-16-le", "utf-16-be"):
            with contextlib.suppress(UnicodeDecodeError):
                forms.append(data.decode(codec).encode("utf-8", "surrogatepass"))
    return forms


def content_reason(data: bytes, *, assignments: bool = False) -> str | None:
    """``possible secret (<pattern>)`` for a file that a secret pattern hits, else None;
    ``assignments`` adds the key-like assignment patterns (state files and files new in a WIP
    snapshot: an exchange key has no prefix a high-precision pattern could match)."""
    patterns = SECRET_PATTERNS + (ASSIGNED_SECRET_PATTERNS if assignments else ())
    for form in _scan_forms(data):
        for label, pattern in patterns:
            if pattern.search(form):
                return f"possible secret ({label})"
    return None


def dir_reason(name: str, *, top_of_cache: bool) -> str | None:
    """Why a directory is never mirrored (a secret directory, an excluded one, an unsafe name), or
    None."""
    lower = name.lower()
    if lower in SECRET_DIRS:
        return "secret directory"
    if lower in EXCLUDED_DIRS or (top_of_cache and CACHE_TOP_EXCLUDED.match(lower) is not None):
        return "excluded directory"
    if UNSAFE_PART.search(name):
        return "unsafe name"
    return None


def path_reason(path: str) -> str | None:
    """Why a repository path (of a WIP snapshot) is not taken, by its directories and name."""
    parts = path.split("/")
    for part in parts[:-1]:
        reason = dir_reason(part, top_of_cache=False)
        if reason is not None:
            return reason
    if parts[-1].lower().endswith(TMP_SUFFIX):
        return "sync temporary file"
    return name_reason(parts[-1])


@dataclass(frozen=True, slots=True)
class Folder:
    """One mirrored folder: the state prefix and the local directory."""

    prefix: str
    root: Path
    is_cache: bool = False
    memory: bool = False

    def local(self, relative: str) -> Path:
        """The local path of a path relative to the folder (state spelling). A component that
        could leave the folder or reach a git directory is refused (``unsafe_path``)."""
        if unsafe_path(relative):
            raise SyncError(f"refused an unsafe state path under {self.prefix}")
        return self.root.joinpath(*(local_name(part) for part in relative.split("/")))


@dataclass(frozen=True, slots=True)
class Seen:
    """A local file that passed the name, directory and size rules."""

    path: str
    local: Path
    size: int
    mtime_ns: int
    executable: bool


@dataclass(slots=True)
class Walk:
    """What a walk of the mirrored folders found."""

    seen: list[Seen] = field(default_factory=list)
    skipped: list[Skip] = field(default_factory=list)


def _visit(folder: Folder, entry: os.DirEntry[str], relative: str, walk: Walk) -> str | None:
    """Classify one directory entry; returns the relative path of a directory to descend into."""
    state_path = f"{folder.prefix}/{relative}"
    if windows_name_problem(entry.name):
        walk.skipped.append(Skip(state_path, 0, "unrepresentable Windows name"))
        return None
    reason = name_reason(entry.name, memory=folder.memory)
    if entry.name.lower() in SECRET_DIRS:
        walk.skipped.append(Skip(state_path + "/", 0, "secret directory"))
        return None
    if reason == "secret name":
        walk.skipped.append(Skip(state_path, 0, reason))
        return None
    if entry.is_symlink() or entry.is_junction():
        walk.skipped.append(Skip(state_path, 0, "symlink"))
        return None
    if entry.is_dir(follow_symlinks=False):
        return _visit_directory(folder, entry.name, relative, walk)
    if not entry.is_file(follow_symlinks=False):
        walk.skipped.append(Skip(state_path, 0, "not a regular file"))
    elif not entry.name.lower().endswith(TMP_SUFFIX):
        _visit_file(folder, entry, state_path, walk)
    return None


def _visit_directory(folder: Folder, name: str, relative: str, walk: Walk) -> str | None:
    top = "/" not in relative
    if folder.is_cache and top and name == ROUTER_DIR:
        return None
    reason = dir_reason(name, top_of_cache=folder.is_cache and top)
    if reason is None and folder.is_cache and _beside_its_archive(folder, relative):
        reason = "extracted archive copy"
    if reason is not None:
        walk.skipped.append(Skip(f"{folder.prefix}/{relative}/", 0, reason))
        return None
    return relative


def _beside_its_archive(folder: Folder, relative: str) -> bool:
    """Whether ``<relative>.zip`` exists as a regular file beside the directory ``relative``."""
    parts = relative.split("/")
    sibling = folder.root.joinpath(*parts[:-1], parts[-1] + EXTRACTED_ARCHIVE_SUFFIX)
    try:
        return sibling.is_file()
    except OSError:
        return False


def _visit_file(folder: Folder, entry: os.DirEntry[str], state_path: str, walk: Walk) -> None:
    info = entry.stat(follow_symlinks=False)
    reason = name_reason(entry.name, memory=folder.memory)
    if reason is None and info.st_size > MAX_FILE_BYTES:
        reason = "too large"
    if reason is not None:
        walk.skipped.append(Skip(state_path, info.st_size, reason))
        return
    executable = bool(info.st_mode & stat.S_IXUSR)
    walk.seen.append(Seen(state_path, Path(entry.path), info.st_size, info.st_mtime_ns, executable))


def walk_folder(folder: Folder, walk: Walk, *, windows: bool) -> None:
    """Every candidate file below the folder; excluded directories are reported once."""
    pending = [""]
    while pending:
        relative = pending.pop()
        directory = folder.local(relative) if relative else folder.root
        try:
            with os.scandir(io_path(directory, windows=windows)) as entries:
                listed = sorted(entries, key=lambda item: item.name)
        except OSError as exc:
            label = f"{folder.prefix}/{relative}/" if relative else f"{folder.prefix}/"
            walk.skipped.append(Skip(label, 0, type(exc).__name__))
            continue
        for entry in listed:
            child = f"{relative}/{state_name(entry.name)}" if relative else state_name(entry.name)
            try:
                descend = _visit(folder, entry, child, walk)
            except OSError as exc:
                walk.skipped.append(Skip(f"{folder.prefix}/{child}", 0, type(exc).__name__))
                continue
            if descend is not None:
                pending.append(descend)


def folders_of(ctx: Context, known: Iterable[str]) -> list[Folder]:
    """The mirrored folders; the Claude Code memory only if it exists or the state has it."""
    key = MEMORY_KEY_RE.sub("-", str(ctx.repo.resolve()))
    memory_root = ctx.home / ".claude" / "projects" / key / "memory"
    found = [
        Folder("cache", ctx.repo / ".cache", is_cache=True),
        Folder("wf", ctx.repo / "_wf"),
        Folder("router", ctx.repo / ".cache" / ROUTER_DIR),
    ]
    if memory_root.is_dir() or any(path.startswith("claude-memory/") for path in known):
        found.append(Folder("claude-memory", memory_root, memory=True))
    return found


def folder_of(folders: Sequence[Folder], path: str) -> Folder | None:
    """The mirrored folder that owns a state path, or None."""
    prefix = path.split("/", 1)[0]
    return next((folder for folder in folders if folder.prefix == prefix), None)


# --- blobs, trees, commits ------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Version:
    """One version of a file: git mode and blob id."""

    mode: str
    sha: str


@dataclass(frozen=True, slots=True)
class TreeEntry:
    """One entry of ``git ls-tree -r -l``."""

    mode: str
    kind: str
    sha: str
    size: int


def blob_id(data: bytes, algo: str) -> str:
    """The git blob id of ``data`` (sha1 or sha256 repositories)."""
    digest = hashlib.new(algo, usedforsecurity=False)
    digest.update(b"blob %d\0" % len(data))
    digest.update(data)
    return digest.hexdigest()


def list_tree(git: Git, commit: str | None) -> dict[str, TreeEntry]:
    """Every path of a commit's tree (empty for None)."""
    if commit is None:
        return {}
    entries: dict[str, TreeEntry] = {}
    for record in split_z(git.must("ls-tree", "-r", "-z", "-l", "--full-tree", commit)):
        meta, path = record.split("\t", 1)
        mode, kind, sha, size = meta.split()
        entries[path] = TreeEntry(mode, kind, sha, int(size) if size.isdigit() else 0)
    return entries


def missing_objects(git: Git, shas: Iterable[str]) -> set[str]:
    """The ids among ``shas`` that the object database does not hold."""
    wanted = sorted(set(shas))
    if not wanted:
        return set()
    out = git.must("cat-file", "--batch-check", stdin="\n".join(wanted).encode() + b"\n")
    return {line.split()[0] for line in out.decode().splitlines() if line.endswith(" missing")}


def write_blobs(git: Git, blobs: Sequence[bytes]) -> None:
    """Store blobs byte-exactly (no filters) with one ``git fast-import``."""
    if blobs:
        stream = b"".join(b"blob\ndata %d\n%s\n" % (len(data), data) for data in blobs)
        git.must("fast-import", "--quiet", stdin=stream, timeout=NETWORK_TIMEOUT_S)


def read_blobs(git: Git, shas: Sequence[str]) -> dict[str, bytes]:
    """The contents of blobs, from one ``git cat-file --batch``."""
    if not shas:
        return {}
    out = git.must("cat-file", "--batch", stdin="\n".join(shas).encode() + b"\n")
    contents: dict[str, bytes] = {}
    position = 0
    while position < len(out):
        header_end = out.index(b"\n", position)
        header = out[position:header_end].decode().split()
        position = header_end + 1
        if len(header) < len(("sha", "type", "size")):
            continue
        size = int(header[2])
        contents[header[0]] = out[position : position + size]
        position += size + 1
    return contents


def read_blobs_batched(git: Git, sizes: Mapping[str, int]) -> Iterator[dict[str, bytes]]:
    """Blob contents in batches of at most BLOB_BATCH_BYTES (memory stays bounded)."""
    batch: list[str] = []
    total = 0
    for sha, size in sizes.items():
        if batch and total + size > BLOB_BATCH_BYTES:
            yield read_blobs(git, batch)
            batch, total = [], 0
        batch.append(sha)
        total += size
    if batch:
        yield read_blobs(git, batch)


def parent_dirs(paths: Iterable[str]) -> set[str]:
    """Every directory that holds one of ``paths`` (``a`` and ``a/b`` for ``a/b/c``)."""
    found: set[str] = set()
    for path in paths:
        head = path.rpartition("/")[0]
        while head and head not in found:
            found.add(head)
            head = head.rpartition("/")[0]
    return found


def make_tree(ctx: Context, entries: Mapping[str, Version]) -> str:
    """A tree object of exactly ``entries``, built in a temporary index.

    ``update-index --index-info`` silently drops a file when a later entry needs its name as a
    directory (and the reverse), so such a set is refused here instead of losing a file.
    """
    clashes = sorted(set(entries) & parent_dirs(entries))
    if clashes:
        raise SyncError(f"the state would hold a file and a directory named {clashes[0]}")
    index = ctx.state_dir / f"index-{os.getpid()}.tmp"
    index.unlink(missing_ok=True)
    records = b"".join(
        f"{version.mode} {version.sha}\t".encode() + encode_path(path) + b"\0"
        for path, version in sorted(entries.items())
    )
    try:
        ctx.git.must("update-index", "-z", "--index-info", stdin=records, index=index)
        return ctx.git.must("write-tree", index=index).decode().strip()
    finally:
        index.unlink(missing_ok=True)


def identity_env(ctx: Context) -> dict[str, str]:
    """The environment for commit-tree: a fallback identity when git has none configured."""
    env = dict(ctx.env)
    if not ctx.git.run("var", "GIT_COMMITTER_IDENT").ok:
        for role in ("AUTHOR", "COMMITTER"):
            env.setdefault(f"GIT_{role}_NAME", f"sync {ctx.machine}")
            env.setdefault(f"GIT_{role}_EMAIL", f"sync@{ctx.machine}.invalid")
    return env


def commit_tree(git: Git, tree: str, parents: Sequence[str], message: bytes) -> str:
    """A commit of ``tree`` with ``parents`` (no parent: an orphan root)."""
    args = ["commit-tree", tree]
    for parent in parents:
        args += ["-p", parent]
    return git.must(*args, "-F", "-", stdin=message).decode().strip()


# --- pushing --------------------------------------------------------------------------------------
class PushStatus(StrEnum):
    """The outcome of one ref of a push."""

    OK = "ok"
    REJECTED = "rejected"
    # The remote could not lock or update the ref because another push was writing it: the
    # same as a rejection for the state (fetch and merge again), transient for code.
    BUSY = "busy"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class PushResult:
    """What happened to one destination ref."""

    status: PushStatus
    detail: str = ""


def push_status(summary: str) -> PushStatus:
    """The status of one ``!`` line of ``git push --porcelain``."""
    if summary.startswith("[rejected]"):
        return PushStatus.REJECTED
    lower = summary.lower()
    if summary.startswith("[remote rejected]") and any(mark in lower for mark in BUSY_MARKS):
        return PushStatus.BUSY
    return PushStatus.FAILED


def push_refs(git: Git, updates: Sequence[tuple[str, str]]) -> dict[str, PushResult]:
    """Push ``(object id, destination ref)`` pairs to origin, never forced; per-ref outcome.

    A push that fails as a whole (git refuses it before any ref is tried) is repeated one ref
    at a time, so one bad ref cannot hold back the others.
    """
    if not updates:
        return {}
    specs = [f"{sha}:{destination}" for sha, destination in updates]
    done = git.run(
        "-c",
        "pack.window=0",
        "push",
        "--no-thin",
        "--porcelain",
        ORIGIN,
        *specs,
        timeout=NETWORK_TIMEOUT_S,
    )
    results: dict[str, PushResult] = {}
    for line in done.text().splitlines():
        parts = line.split("\t")
        if len(parts) < len(("flag", "refs", "summary")) or ":" not in parts[1]:
            continue
        destination = parts[1].split(":", 1)[1]
        summary = parts[2].strip()
        if parts[0] != "!":
            results[destination] = PushResult(PushStatus.OK, summary)
        else:
            results[destination] = PushResult(push_status(summary), scrub(summary))
    if not results and done.code not in {0, TIMEOUT_CODE} and len(updates) > 1:
        for update in updates:
            results.update(push_refs(git, [update]))
        return results
    for _, destination in updates:
        results.setdefault(destination, PushResult(PushStatus.FAILED, push_detail(done)))
    return results


def push_detail(done: Done) -> str:
    """Why a whole push failed: git's first error line (the last one only says it failed)."""
    for line in done.err.decode("utf-8", "replace").splitlines():
        if line.startswith(("error:", "fatal:")) and "failed to push some refs" not in line:
            return scrub(line.strip())[:DETAIL_CHARS]
    return done.detail()


# --- the report -----------------------------------------------------------------------------------
@dataclass(slots=True)
class RouterStatus:
    """Whether the router answered and how far it drifts from the manifest."""

    reachable: bool = False
    detail: str = "no manifest"
    drift: int = 0


@dataclass(slots=True)
class Report:
    """Everything one sync did and saw; printed for people and stored for other machines."""

    machine: str
    branch: str = ""
    head: str = ""
    busy: str = ""
    dirty: bool | None = False
    wip_complete: bool = True
    integrated: list[str] = field(default_factory=list)
    code_conflict: str = ""
    pushed: list[str] = field(default_factory=list)
    wip_refs: list[str] = field(default_factory=list)
    backup_refs: list[str] = field(default_factory=list)
    worktrees: list[dict[str, object]] = field(default_factory=list)
    up: int = 0
    down: int = 0
    conflicts: list[dict[str, str | None]] = field(default_factory=list)
    skipped: list[Skip] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    router: RouterStatus = field(default_factory=RouterStatus)

    def lines(self) -> list[str]:
        """The short human report."""
        code = ", ".join(self.integrated) or "nothing"
        busy = f"; busy: {self.busy}" if self.busy else ""
        pushed = ", ".join(self.pushed) or "nothing"
        wip = f"wip {len(self.wip_refs)}; backup {len(self.backup_refs)}"
        state = f"up {self.up}, down {self.down}, conflicts {len(self.conflicts)}"
        lines = [
            f"sync {self.machine}: {self.branch or 'detached HEAD'} at {self.head[:SHORT_SHA]}",
            f"code: integrated {code}; pushed {pushed}; {wip}{busy}",
            f"state: {state}, skipped {len(self.skipped)}",
            self.router_line(),
        ]
        if not self.wip_complete or any("UNQUALIFIED" in item for item in self.failures):
            lines.append("sync: PARTIAL; privacy or WIP continuity remains UNQUALIFIED")
        if self.skipped:
            reasons = Counter(skip.reason for skip in self.skipped)
            summary = ", ".join(f"{count} {reason}" for reason, count in reasons.most_common())
            lines.append(f"skipped: {summary}")
        if self.code_conflict:
            lines.append(f"code conflict (merge aborted): {self.code_conflict}")
        lines += [f"conflict: {item['path']} -> {item['copy']}" for item in self.conflicts]
        lines += [f"failed: {failure}" for failure in self.failures]
        lines += self.notes[:REPORT_DETAIL_LINES]
        return lines

    def router_line(self) -> str:
        """The router line of the report."""
        if self.router.reachable:
            return f"router: reachable, drift {self.router.drift} files"
        if self.router.detail == ROUTER_NOT_CHECKED:
            return f"router: {ROUTER_NOT_CHECKED}"
        return f"router: not reachable ({self.router.detail})"


# --- state: base, stat cache, plan ----------------------------------------------------------------
@dataclass(slots=True)
class Base:
    """``base.json``: what this clone last agreed with the state, per path, and the stat cache."""

    entries: dict[str, Version] = field(default_factory=dict)
    stat: dict[str, tuple[int, int, str]] = field(default_factory=dict)
    commit: str = ""
    saved_ns: int = 0


def load_base(ctx: Context) -> Base:
    """The stored base; a missing or unreadable file is an empty base (nothing is deleted then)."""
    path = ctx.state_dir / BASE_FILE
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        saved_ns = path.stat().st_mtime_ns
    except (OSError, ValueError):
        return Base()
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        return Base()
    try:
        entries = {
            str(key): Version(*_strings(value, len(("mode", "sha"))))
            for key, value in _mapping(document.get("entries", {})).items()
        }
        cache: dict[str, tuple[int, int, str]] = {}
        if document.get("filter") == FILTER_VERSION:
            cache = {
                str(key): _stat_entry(value)
                for key, value in _mapping(document.get("stat", {})).items()
            }
    except (TypeError, ValueError):
        return Base()
    commit = document.get("commit", "")
    return Base(entries, cache, commit if isinstance(commit, str) else "", saved_ns)


def _mapping(value: object) -> dict[object, object]:
    if not isinstance(value, dict):
        raise TypeError("not an object")
    return dict(value)


def _strings(value: object, count: int) -> list[str]:
    if not isinstance(value, list) or len(value) != count:
        raise TypeError("not a list of the expected length")
    if not all(isinstance(item, str) for item in value):
        raise TypeError("not strings")
    return [str(item) for item in value]


def _stat_entry(value: object) -> tuple[int, int, str]:
    if not isinstance(value, list) or len(value) != len(("size", "mtime", "sha")):
        raise TypeError("not a stat entry")
    size, mtime, sha = value
    if not isinstance(size, int) or not isinstance(mtime, int) or not isinstance(sha, str):
        raise TypeError("not a stat entry")
    return (size, mtime, sha)


def store_base(ctx: Context, base: Base) -> None:
    """Write ``base.json`` atomically."""
    save_json(
        ctx.state_dir / BASE_FILE,
        {
            "format": FORMAT,
            "filter": FILTER_VERSION,
            "commit": base.commit,
            "entries": {key: [value.mode, value.sha] for key, value in base.entries.items()},
            "stat": {key: list(value) for key, value in base.stat.items()},
        },
    )


class Act(StrEnum):
    """What the three-way merge does with one path."""

    SAME = "same"
    DOWN = "down"
    TRASH = "trash"
    UP = "up"
    DROP = "drop"
    KEEP = "keep"
    RESURRECT = "resurrect"
    CONFLICT = "conflict"
    # The name is a file on one side and a directory on the other (see separate_names): the
    # directory keeps the name, the file goes to its conflict name, locally (ASIDE: the local
    # file is renamed) or from the state (DIVERT: the remote file is written under it).
    ASIDE = "aside"
    DIVERT = "divert"


DISK_DIRECTORY: Final = "directory"
DISK_OTHER: Final = "other"


def decide(
    local: Version | None, remote: Version | None, base: Version | None, *, on_disk: bool
) -> Act:
    """The per-file three-way decision (``on_disk``: a local file exists that was not taken)."""
    if local is None and on_disk:
        return Act.KEEP
    if local == remote:
        return Act.SAME
    if local == base:
        return Act.DOWN if remote is not None else Act.TRASH
    if remote == base:
        return Act.UP if local is not None else Act.DROP
    if local is None:
        return Act.DOWN
    return Act.RESURRECT if remote is None else Act.CONFLICT


@dataclass(frozen=True, slots=True)
class Item:
    """One path of the plan with its three versions."""

    path: str
    act: Act
    local: Version | None
    remote: Version | None
    base: Version | None


@dataclass(slots=True)
class Local:
    """The selected local files: versions, where they are, their stat, data to store."""

    versions: dict[str, Version] = field(default_factory=dict)
    seen: dict[str, Seen] = field(default_factory=dict)
    stat: dict[str, tuple[int, int, str]] = field(default_factory=dict)
    skipped: list[Skip] = field(default_factory=list)
    # The paths whose version came from the stat cache, not from reading the file.
    cached: set[str] = field(default_factory=set)


def _local_mode(seen: Seen, ctx: Context, known: Version | None) -> str:
    if ctx.windows:
        return known.mode if known is not None else MODE_FILE
    return MODE_EXEC if seen.executable else MODE_FILE


class ChangedWhileReadingError(OSError):
    """The file changed between its stat and its read; it is taken on the next run."""


def _read_checked(seen: Seen, *, windows: bool) -> bytes:
    """The bytes of a candidate file; raises OSError when it changed while it was read."""
    path = io_path(seen.local, windows=windows)
    data = path.read_bytes()
    info = path.stat()
    if info.st_size != seen.size or info.st_mtime_ns != seen.mtime_ns or len(data) != seen.size:
        raise ChangedWhileReadingError(seen.path)
    return data


def _cached_sha(seen: Seen, base: Base) -> str | None:
    cached = base.stat.get(seen.path)
    if cached is None or cached[0] != seen.size or cached[1] != seen.mtime_ns:
        return None
    if base.saved_ns and seen.mtime_ns >= base.saved_ns - RACY_MARGIN_NS:
        return None
    return cached[2]


def select_local(
    ctx: Context,
    walk: Walk,
    base: Base,
    known: Mapping[str, Version],
    *,
    store: bool,
) -> Local:
    """Hash (and with ``store`` write to git) every candidate; content secrets are skipped."""
    local = Local(skipped=list(walk.skipped))
    cached = {seen.path: _cached_sha(seen, base) for seen in walk.seen}
    if store:
        absent = missing_objects(ctx.git, [sha for sha in cached.values() if sha])
        cached = {path: (None if sha in absent else sha) for path, sha in cached.items()}
    local.cached = {path for path, sha in cached.items() if sha is not None}
    _take(ctx, local, [(seen.path, seen) for seen in walk.seen], cached, known, store=store)
    return local


def rehash(
    ctx: Context, local: Local, paths: Iterable[str], known: Mapping[str, Version], *, store: bool
) -> None:
    """Read again the files of ``paths`` whose version came from the stat cache.

    The cache trusts size and mtime, and a rewrite of the same size that keeps (or forges) the
    mtime is invisible to it, so no local file is overwritten or trashed on a cached version.
    """
    again = [(path, local.seen[path]) for path in paths if path in local.cached]
    for path, _ in again:
        local.cached.discard(path)
        local.versions.pop(path, None)
        local.stat.pop(path, None)
        local.seen.pop(path, None)
    _take(ctx, local, again, {}, known, store=store)


def _take(
    ctx: Context,
    local: Local,
    candidates: Sequence[tuple[str, Seen]],
    cached: Mapping[str, str | None],
    known: Mapping[str, Version],
    *,
    store: bool,
) -> None:
    """Add each candidate (state path, scan) to ``local``, reading it unless ``cached`` has it."""
    pending: list[bytes] = []
    pending_bytes = 0
    for path, seen in candidates:
        sha = cached.get(path)
        if sha is None:
            try:
                data = _read_checked(seen, windows=ctx.windows)
            except OSError as exc:
                local.skipped.append(Skip(seen.path, seen.size, type(exc).__name__))
                continue
            reason = content_reason(data, assignments=True)
            if reason is not None:
                local.skipped.append(Skip(seen.path, seen.size, reason))
                continue
            sha = blob_id(data, ctx.algo)
            if store:
                pending.append(data)
                pending_bytes += len(data)
            if pending_bytes > BLOB_BATCH_BYTES:
                write_blobs(ctx.git, pending)
                pending, pending_bytes = [], 0
        local.versions[path] = Version(_local_mode(seen, ctx, known.get(path)), sha)
        local.seen[path] = seen
        local.stat[path] = (seen.size, seen.mtime_ns, sha)
    if store:
        write_blobs(ctx.git, pending)


def unsafe_path(path: str) -> bool:
    """True when a path (state spelling) has a component that ``UNSAFE_PART`` refuses."""
    return any(UNSAFE_PART.search(part) for part in path.split("/"))


def windows_name_problem(path: str) -> bool:
    """True for a state path that Windows cannot hold (reserved names, bad characters)."""
    for part in path.split("/"):
        if WINDOWS_RESERVED.match(part) or WINDOWS_BAD_CHARS.search(part):
            return True
        if part.endswith((".", " ")):
            return True
    return False


def windows_spellable(path: str) -> bool:
    """True when Windows can spell a state path: its bytes decode the way Windows decodes file
    names (UTF-8 with lone surrogates allowed); a Latin-1 name made on Linux does not."""
    try:
        encode_path(path).decode("utf-8", "surrogatepass")
    except UnicodeDecodeError:
        return False
    return True


def blocked_paths(
    ctx: Context, remote: Mapping[str, TreeEntry], owned: Callable[[str], bool]
) -> dict[str, str]:
    """State paths this machine must leave alone, with the reason (kept unchanged in the state)."""
    blocked: dict[str, str] = {}
    folded: dict[str, list[str]] = {}
    for path, entry in remote.items():
        if not owned(path):
            continue
        if unsafe_path(path):
            blocked[path] = "unsafe path (., .., .git, backslash, colon or NUL)"
        elif entry.mode not in REGULAR_MODES:
            blocked[path] = "not a regular file in the state"
        elif ctx.windows and not windows_spellable(path):
            blocked[path] = "name not valid UTF-8 (cannot exist on Windows)"
        elif ctx.windows and windows_name_problem(path):
            blocked[path] = "name not allowed on Windows"
        folded.setdefault(path.casefold(), []).append(path)
    if ctx.case_insensitive:
        for group in folded.values():
            if len(group) > 1:
                blocked.update(dict.fromkeys(group, "case collision"))
    return blocked


def fold_local_case(local: Local, known: Iterable[str]) -> None:
    """On a case-folding file system, spell local paths like the state does."""
    spelling: dict[str, str] = {}
    for path in known:
        spelling.setdefault(path.casefold(), path)
    for path in list(local.versions):
        target = spelling.get(path.casefold(), path)
        if target != path and target not in local.versions:
            local.versions[target] = local.versions.pop(path)
            local.seen[target] = local.seen.pop(path)
            local.stat[target] = local.stat.pop(path)
            if path in local.cached:
                local.cached.discard(path)
                local.cached.add(target)


@dataclass(slots=True)
class Plan:
    """The three-way plan of every owned path."""

    items: list[Item] = field(default_factory=list)
    refused_deletions: int = 0
    refused_trash: int = 0
    retired: int = 0


def make_plan(
    ctx: Context,
    folders: Sequence[Folder],
    local: Local,
    remote: Mapping[str, Version],
    base: Mapping[str, Version],
    fixed: Iterable[str] = (),
) -> Plan:
    """Decide every path of L, R and B; a missing folder root is restored, never deleted.

    ``fixed`` are the state paths kept unchanged (blocked here); mass deletions in either
    direction are refused, and a name that is a file on one side and a directory on the other
    keeps both (separate_names).
    """
    plan = Plan()
    missing_roots = {
        folder.prefix
        for folder in folders
        if not io_path(folder.root, windows=ctx.windows).is_dir()
    }
    local_dirs: set[str] = set()
    for path in sorted(set(local.versions) | set(remote) | set(base)):
        folder = folder_of(folders, path)
        if folder is None:
            continue
        base_version = None if folder.prefix in missing_roots else base.get(path)
        kind = None if path in local.versions else _disk_kind(folder, path, windows=ctx.windows)
        if kind == DISK_DIRECTORY:
            local_dirs.add(path)
        on_disk = kind == DISK_OTHER
        act = decide(local.versions.get(path), remote.get(path), base_version, on_disk=on_disk)
        plan.items.append(Item(path, act, local.versions.get(path), remote.get(path), base_version))
    if not ctx.allow_deletions:
        plan.retired = sum(
            1 for item in plan.items if item.act is Act.DROP and _retired(ctx, item.path)
        )
        plan.refused_deletions = _refuse_mass(plan, Act.DROP, lambda path: _retired(ctx, path))
        plan.refused_trash = _refuse_mass(plan, Act.TRASH)
    plan.items = separate_names(plan.items, [*fixed, *(f"{path}/" for path in local_dirs)])
    return plan


def _retired(ctx: Context, path: str) -> bool:
    """Whether a local deletion of ``path`` was named by a ``--retire`` pattern of this run."""
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in ctx.retire)


def _refuse_mass(plan: Plan, act: Act, exempt: Callable[[str], bool] = lambda _path: False) -> int:
    """Turn more than MAX_LOCAL_DELETIONS items of ``act`` into KEEP; returns how many.

    ``exempt`` paths (the local deletions a ``--retire`` pattern names) neither count nor turn."""
    count = sum(1 for item in plan.items if item.act is act and not exempt(item.path))
    if count <= MAX_LOCAL_DELETIONS:
        return 0
    plan.items = [
        Item(item.path, Act.KEEP, item.local, item.remote, item.base)
        if item.act is act and not exempt(item.path)
        else item
        for item in plan.items
    ]
    return count


def _new_version(item: Item) -> Version | None:
    """The version the new state holds at the item's path, as decided."""
    if item.act in {Act.UP, Act.RESURRECT, Act.CONFLICT}:
        return item.local
    if item.act in {Act.SAME, Act.DOWN, Act.KEEP}:
        return item.remote
    return None


def separate_names(items: Sequence[Item], fixed: Iterable[str]) -> list[Item]:
    """Keep both sides of a name that is a file on one and a directory on the other.

    A tree cannot hold both, and neither can a disk: git would silently drop the file and a
    download into the directory would fail. The directory keeps the name; the file moves to
    its conflict name: the local file is renamed (ASIDE), or the remote one is written there
    (DIVERT). Every machine decides the same, so they converge.
    """
    named = [item.path for item in items if _new_version(item) is not None]
    copies = [
        conflict_name(item.path, item.remote.sha)
        for item in items
        if item.act is Act.CONFLICT and item.remote is not None
    ]
    directories = parent_dirs([*named, *copies, *fixed])
    return [
        Item(
            item.path,
            Act.ASIDE if item.local is not None else Act.DIVERT,
            item.local,
            item.remote,
            item.base,
        )
        if item.path in directories and _new_version(item) is not None
        else item
        for item in items
    ]


def _disk_kind(folder: Folder, path: str, *, windows: bool) -> str | None:
    """What holds the local name of a path that was not taken: a directory (the file was
    replaced by one), something else (a file the filter refused), or nothing (None)."""
    relative = path.split("/", 1)[1] if "/" in path else ""
    if not relative:
        return None
    local = io_path(folder.local(relative), windows=windows)
    if not local.exists(follow_symlinks=False):
        return None
    return DISK_DIRECTORY if local.is_dir(follow_symlinks=False) else DISK_OTHER


# --- state: applying the plan ---------------------------------------------------------------------
@dataclass(slots=True)
class Outcome:
    """The new state entries and the base, after the local side of the plan ran."""

    new: dict[str, Version] = field(default_factory=dict)
    interim: dict[str, Version] = field(default_factory=dict)
    final: dict[str, Version] = field(default_factory=dict)
    up: int = 0
    down: int = 0
    conflicts: list[dict[str, str | None]] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)


def conflict_name(path: str, sha: str) -> str:
    """``<stem>.sync-conflict-<sha8><suffix>`` beside ``path``, shortened to fit the name limit
    (the stem loses its end; a suffix too long to keep is part of the stem)."""
    head, _, name = path.rpartition("/")
    stem, dot, suffix = name.rpartition(".")
    if not stem:
        stem, dot, suffix = name, "", ""
    tail = f"{CONFLICT_MARK}{sha[:SHORT_SHA]}{dot}{suffix}"
    if len(encode_path(tail)) >= NAME_MAX_BYTES:
        stem, tail = name, f"{CONFLICT_MARK}{sha[:SHORT_SHA]}"
    room = NAME_MAX_BYTES - len(encode_path(tail))
    while len(encode_path(stem)) > room:
        stem = stem[:-1]
    copy = f"{stem}{tail}"
    return f"{head}/{copy}" if head else copy


def _unchanged_since_scan(target: Path, seen: Seen | None, *, windows: bool) -> bool:
    """True when the local file is still what the scan saw (absent when there was none)."""
    path = io_path(target, windows=windows)
    if seen is None:
        return not path.exists(follow_symlinks=False)
    try:
        info = path.stat(follow_symlinks=False)
    except OSError:
        return False
    return info.st_size == seen.size and info.st_mtime_ns == seen.mtime_ns


class Applier:
    """Runs the local side of a plan: downloads, trash moves, conflict copies."""

    def __init__(
        self, ctx: Context, folders: Sequence[Folder], local: Local, remote_commit: str | None
    ) -> None:
        """Bind the run's context, folders, local scan and the remote state commit."""
        self.ctx = ctx
        self.folders = folders
        self.local = local
        self.trash = ctx.state_dir / TRASH_DIR / (remote_commit or "none")[:SHORT_SHA]
        self.blobs: dict[str, bytes] = {}
        self.outcome = Outcome()

    def target(self, path: str) -> Path:
        """The local file of a state path."""
        folder = folder_of(self.folders, path)
        if folder is None:
            raise SyncError(f"no mirrored folder owns {path}")
        return folder.local(path.split("/", 1)[1])

    def write(self, path: str, version: Version, seen: Seen | None) -> str | None:
        """Write a state version to the local file; None on success, else the reason."""
        target = self.target(path)
        if not _unchanged_since_scan(target, seen, windows=self.ctx.windows):
            return "changed during the sync"
        try:
            write_atomic(
                target,
                self.blobs[version.sha],
                executable=version.mode == MODE_EXEC,
                windows=self.ctx.windows,
            )
        except (OSError, KeyError) as exc:
            return type(exc).__name__
        return None

    def to_trash(self, path: str, seen: Seen | None) -> str | None:
        """Move a local file into the trash (recoverable); None on success, else the reason."""
        source = self.target(path)
        if seen is None or not _unchanged_since_scan(source, seen, windows=self.ctx.windows):
            return "changed during the sync"
        parts = [local_name(part) for part in path.split("/")]
        # An earlier file of the same name keeps its place: the next free trash folder is used
        # (a longer file name could pass the name limit).
        number = 1
        destination = self.trash.joinpath(*parts)
        while destination.exists(follow_symlinks=False):
            number += 1
            destination = self.trash.with_name(f"{self.trash.name}~{number}").joinpath(*parts)
        try:
            move_file(
                io_path(source, windows=self.ctx.windows),
                io_path(destination, windows=self.ctx.windows),
            )
        except OSError as exc:
            return type(exc).__name__
        return None

    def aside(self, path: str, copy: str) -> str | None:
        """Rename a local file to its conflict name; None on success, else the reason."""
        source = self.target(path)
        if not _unchanged_since_scan(source, self.local.seen.get(path), windows=self.ctx.windows):
            return "changed during the sync"
        destination = io_path(self.target(copy), windows=self.ctx.windows)
        if destination.exists(follow_symlinks=False):
            return f"{copy} exists"
        try:
            io_path(source, windows=self.ctx.windows).rename(destination)
        except OSError as exc:
            return type(exc).__name__
        return None

    def apply(self, item: Item) -> None:
        """Run one item and record the new state entry and the bases."""
        handler = {
            Act.SAME: self._same,
            Act.DOWN: self._down,
            Act.TRASH: self._trash,
            Act.UP: self._up,
            Act.DROP: self._drop,
            Act.KEEP: self._keep,
            Act.RESURRECT: self._resurrect,
            Act.CONFLICT: self._conflict,
            Act.ASIDE: self._aside,
            Act.DIVERT: self._divert,
        }[item.act]
        handler(item)

    def _set(self, mapping: dict[str, Version], path: str, version: Version | None) -> None:
        if version is None:
            mapping.pop(path, None)
        else:
            mapping[path] = version

    def _record(
        self, item: Item, new: Version | None, interim: Version | None, final: Version | None
    ) -> None:
        self._set(self.outcome.new, item.path, new)
        self._set(self.outcome.interim, item.path, interim)
        self._set(self.outcome.final, item.path, final)

    def _same(self, item: Item) -> None:
        self._record(item, item.remote, item.remote, item.remote)

    def _keep(self, item: Item) -> None:
        self._record(item, item.remote, item.base, item.base)

    def _up(self, item: Item) -> None:
        self.outcome.up += 1
        self._record(item, item.local, item.base, item.local)

    def _drop(self, item: Item) -> None:
        self.outcome.up += 1
        self._record(item, None, item.base, None)

    def _resurrect(self, item: Item) -> None:
        self.outcome.conflicts.append({"path": item.path, "copy": None})
        self._up(item)

    def _down(self, item: Item) -> None:
        if item.remote is None:
            self._keep(item)
            return
        problem = self.write(item.path, item.remote, self.local.seen.get(item.path))
        if problem is None:
            self.outcome.down += 1
            self._record(item, item.remote, item.remote, item.remote)
        else:
            self.outcome.failures.append(f"{item.path}: not written ({problem})")
            self._record(item, item.remote, item.base, item.base)

    def _trash(self, item: Item) -> None:
        problem = self.to_trash(item.path, self.local.seen.get(item.path))
        if problem is None:
            self.outcome.down += 1
            self._record(item, None, None, None)
        else:
            self.outcome.failures.append(f"{item.path}: not moved to the trash ({problem})")
            self._record(item, None, item.base, item.base)

    def _conflict(self, item: Item) -> None:
        if item.remote is None:
            self._keep(item)
            return
        copy = conflict_name(item.path, item.remote.sha)
        problem = None
        existing = self.local.versions.get(copy)
        if existing is not None and existing.sha != item.remote.sha:
            problem = f"{copy} exists with other content"
        elif existing is None:
            problem = self.write(copy, item.remote, None)
        if problem is not None:
            self.outcome.failures.append(f"{item.path}: conflict copy not written ({problem})")
            self._record(item, item.remote, item.base, item.base)
            return
        self.outcome.up += 1
        self.outcome.conflicts.append({"path": item.path, "copy": copy})
        self._record(item, item.local, item.base, item.local)
        self.outcome.new[copy] = item.remote
        self.outcome.final[copy] = item.remote

    def _aside(self, item: Item) -> None:
        """The local file's name is a directory in the new state: rename the file to its
        conflict name. Its version goes up under that name even when the rename fails."""
        if item.local is None:
            self._keep(item)
            return
        copy = conflict_name(item.path, item.local.sha)
        occupied = self.local.versions.get(copy)
        if occupied is not None and occupied != item.local:
            self.outcome.failures.append(f"{item.path}: not renamed, {copy} holds other content")
            self._record(item, None, item.base, item.base)
            return
        if occupied is None:
            problem = self.aside(item.path, copy)
        else:
            # The copy already holds these bytes (the state brought an earlier rename back).
            problem = self.to_trash(item.path, self.local.seen.get(item.path))
        self.outcome.up += 1
        self.outcome.conflicts.append({"path": item.path, "copy": copy})
        self.outcome.new[copy] = item.local
        if problem is None:
            self._record(item, None, item.base, None)
            self.outcome.final[copy] = item.local
        else:
            self.outcome.failures.append(f"{item.path}: not renamed to {copy} ({problem})")
            self._record(item, None, item.base, item.base)

    def _divert(self, item: Item) -> None:
        """The remote file's name is a directory here: write the file under its conflict name.
        The state keeps that version under the new name even when the write fails."""
        if item.remote is None:
            self._keep(item)
            return
        copy = conflict_name(item.path, item.remote.sha)
        existing = self.local.versions.get(copy)
        if existing is not None and existing.sha != item.remote.sha:
            self.outcome.failures.append(
                f"{item.path}: not written, {copy} holds other content (the remote version"
                " stays in the history of the state)"
            )
            self._record(item, None, item.base, item.base)
            return
        problem = self.write(copy, item.remote, None) if existing is None else None
        self.outcome.conflicts.append({"path": item.path, "copy": copy})
        self.outcome.new[copy] = item.remote
        if problem is None:
            self.outcome.down += 1
            self._record(item, None, item.base, None)
            self.outcome.final[copy] = item.remote
        else:
            self.outcome.failures.append(f"{item.path}: not written as {copy} ({problem})")
            self._record(item, None, item.base, item.base)


DOWNLOADS: Final = frozenset({Act.DOWN, Act.CONFLICT, Act.DIVERT})


def apply_plan(
    ctx: Context,
    folders: Sequence[Folder],
    local: Local,
    plan: Plan,
    remote_commit: str | None,
) -> Outcome:
    """Run the plan on the local side; downloads are read from git in bounded batches."""
    applier = Applier(ctx, folders, local, remote_commit)
    needs = {
        item.remote.sha: 0
        for item in plan.items
        if item.remote is not None and item.act in DOWNLOADS
    }
    sizes = _blob_sizes(ctx.git, needs)
    downloads = [item for item in plan.items if item.act in DOWNLOADS]
    for item in plan.items:
        if item.act not in DOWNLOADS:
            applier.apply(item)
    applied: set[str] = set()
    for blobs in read_blobs_batched(ctx.git, sizes):
        applier.blobs = blobs
        for item in downloads:
            if item.remote is not None and item.remote.sha in blobs:
                applier.apply(item)
                applied.add(item.path)
    applier.blobs = {}
    for item in downloads:
        if item.path not in applied:
            applier.apply(item)
    return applier.outcome


def _blob_sizes(git: Git, shas: Mapping[str, int]) -> dict[str, int]:
    if not shas:
        return {}
    out = git.must("cat-file", "--batch-check", stdin="\n".join(shas).encode() + b"\n")
    sizes: dict[str, int] = {}
    for line in out.decode().splitlines():
        parts = line.split()
        if len(parts) == len(("sha", "type", "size")) and parts[2].isdigit():
            sizes[parts[0]] = int(parts[2])
    return sizes


# --- state: one round ----------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Remote:
    """origin's sync-state: its commit and tree."""

    commit: str | None
    tree: dict[str, TreeEntry]

    def versions(self, keep: Callable[[str], bool]) -> dict[str, Version]:
        """The regular-file versions of the paths ``keep`` accepts."""
        return {
            path: Version(entry.mode, entry.sha)
            for path, entry in self.tree.items()
            if keep(path) and entry.mode in REGULAR_MODES
        }


def read_remote(ctx: Context) -> Remote:
    """origin/sync-state after the last fetch."""
    commit = ctx.git.rev(REMOTE_STATE)
    return Remote(commit, list_tree(ctx.git, commit))


def ensure_manifest(ctx: Context, remote: Remote, base: Base) -> None:
    """Write the skeleton deploy manifest when it is missing everywhere."""
    local = ctx.repo / ".cache" / ROUTER_DIR / "manifest.json"
    if MANIFEST_PATH in remote.tree or MANIFEST_PATH in base.entries:
        return
    if not local.exists():
        write_atomic(local, json_bytes(SKELETON_MANIFEST), executable=None, windows=ctx.windows)


@dataclass(slots=True)
class Scan:
    """Everything one round knows before it writes anything."""

    remote: Remote
    folders: list[Folder]
    local: Local
    plan: Plan
    blocked: dict[str, str]
    # The history of origin's state no longer holds the commit this clone last synced
    # (rewritten or deleted): the merge ran without a base.
    lost_base: bool = False
    # That commit, when it still exists here: a parent of the next commit, so its versions stay
    # in the history of the state.
    extra_parent: str | None = None


def base_in_history(ctx: Context, base: Base, remote: Remote) -> tuple[bool, str | None]:
    """Whether origin's state still descends from the base commit, and the base commit when it
    does not but exists here.

    A forced push to an older commit, or a deleted branch, would otherwise read as remote edits
    and deletions: every newer local file overwritten with an older version or trashed.
    """
    if not base.commit:
        return True, None
    known = ctx.git.rev(base.commit)
    if (
        known is not None
        and remote.commit is not None
        and ctx.git.is_ancestor(known, remote.commit)
    ):
        return True, None
    return False, known


def scan_state(ctx: Context, base: Base, *, store: bool) -> Scan:
    """Read origin's state, walk and hash the local folders and plan the merge."""
    remote = read_remote(ctx)
    folders = folders_of(ctx, [*remote.tree, *base.entries])

    def owned(path: str) -> bool:
        return folder_of(folders, path) is not None

    blocked = blocked_paths(ctx, remote.tree, owned)
    walk = Walk()
    for folder in folders:
        if io_path(folder.root, windows=ctx.windows).is_dir():
            walk_folder(folder, walk, windows=ctx.windows)
    remote_versions = remote.versions(lambda path: owned(path) and path not in blocked)
    # An unsafe base path (an older filter took a copied worktree's ".git" file; git never
    # stored it in the state) is in neither side: it is dropped, so the next base forgets it.
    unblocked = {
        key: value
        for key, value in base.entries.items()
        if key not in blocked and not unsafe_path(key)
    }
    # A base the remote history no longer holds is not a common ancestor: without one, a
    # difference is a conflict (both kept), never an overwrite or a trash move.
    in_history, extra_parent = base_in_history(ctx, base, remote)
    base_versions = unblocked if in_history else {}
    known = {**unblocked, **remote_versions}
    local = select_local(ctx, walk, base, known, store=store)
    if ctx.case_insensitive:
        fold_local_case(local, [*remote_versions, *base_versions])
    for path in [path for path in local.versions if path in blocked]:
        local.versions.pop(path)
    plan = make_plan(ctx, folders, local, remote_versions, base_versions, blocked)
    suspects = [item.path for item in plan.items if item.act in {Act.DOWN, Act.TRASH}]
    if local.cached.intersection(suspects):
        rehash(ctx, local, suspects, known, store=store)
        plan = make_plan(ctx, folders, local, remote_versions, base_versions, blocked)
    local.skipped += [Skip(path, remote.tree[path].size, why) for path, why in blocked.items()]
    return Scan(remote, folders, local, plan, blocked, not in_history, extra_parent)


def build_state_tree(
    ctx: Context, scan: Scan, outcome: Outcome, machine_doc: bytes
) -> dict[str, Version]:
    """N: the owned folders, this machine's file, the README, every other path of R unchanged."""
    entries: dict[str, Version] = {}
    for path, entry in scan.remote.tree.items():
        if folder_of(scan.folders, path) is None or path in scan.blocked:
            entries[path] = Version(entry.mode, entry.sha)
    entries.update(outcome.new)
    written = {f"{MACHINES_DIR}/{ctx.machine}.json": machine_doc}
    if scan.remote.commit is None:
        written[README_PATH] = README_TEXT.encode("utf-8")
    write_blobs(ctx.git, list(written.values()))
    for path, data in written.items():
        entries[path] = Version(MODE_FILE, blob_id(data, ctx.algo))
    return entries


def machine_document(ctx: Context, report: Report) -> bytes:
    """``machines/<machine>.json``: what this machine is and saw (no timestamps)."""
    return json_bytes(
        {
            "format": FORMAT,
            "machine": ctx.machine,
            "os": ctx.system.lower(),
            "repo": str(ctx.repo),
            "branch": report.branch,
            "commit": report.head,
            "publish": True,
            "dirty": report.dirty,
            "busy_reason": report.busy,
            "wip_refs": sorted(report.wip_refs),
            "backup_refs": sorted(report.backup_refs),
            "worktrees": report.worktrees,
            "wip_complete": report.wip_complete,
            "skipped": [skip.document() for skip in sorted(report.skipped, key=_skip_key)],
            "conflicts": report.conflicts,
            "router": {"reachable": report.router.reachable, "detail": report.router.detail},
        }
    )


def _skip_key(skip: Skip) -> tuple[str, str]:
    return (skip.path, skip.reason)


def state_round(ctx: Context, base: Base, report: Report) -> PushStatus:
    """One merge-commit-push round of the state; returns how the push went."""
    scan = scan_state(ctx, base, store=True)
    outcome = apply_plan(ctx, scan.folders, scan.local, scan.plan, scan.remote.commit)
    kept = {path: version for path, version in base.entries.items() if path in scan.blocked}
    outcome.interim.update(kept)
    outcome.final.update(kept)
    base.entries = dict(outcome.interim)
    base.stat = scan.local.stat
    store_base(ctx, base)
    report.up = outcome.up
    report.down += outcome.down
    report.conflicts = outcome.conflicts
    report.skipped = [*report.skipped, *scan.local.skipped]
    report.failures += outcome.failures
    report.notes += plan_notes(scan)
    entries = build_state_tree(ctx, scan, outcome, machine_document(ctx, report))
    remote_now = {path: Version(e.mode, e.sha) for path, e in scan.remote.tree.items()}
    if scan.remote.commit is not None and entries == remote_now and scan.extra_parent is None:
        _finish_base(ctx, base, outcome, scan.remote.commit)
        return PushStatus.OK
    changed = sum(
        1 for path in {*entries, *remote_now} if entries.get(path) != remote_now.get(path)
    )
    subject = f"sync-state: {ctx.machine} ({changed} changed, {len(outcome.conflicts)} conflicts)"
    tree = make_tree(ctx, entries)
    parents = [sha for sha in (scan.remote.commit, scan.extra_parent) if sha]
    commit = commit_tree(
        Git(ctx.repo, ctx.runner, identity_env(ctx)),
        tree,
        parents,
        commit_message(subject, ctx.trailers),
    )
    result = push_refs(ctx.git, [(commit, f"refs/heads/{STATE_BRANCH}")])
    status = result[f"refs/heads/{STATE_BRANCH}"]
    if status.status is PushStatus.OK:
        _finish_base(ctx, base, outcome, commit)
    elif status.status is PushStatus.FAILED:
        report.failures.append(f"push of {STATE_BRANCH} failed: {status.detail}")
    return status.status


def plan_notes(scan: Scan) -> list[str]:
    """The report lines about what the plan refused or could not trust."""
    notes: list[str] = []
    if scan.lost_base:
        notes.append(
            f"{ORIGIN}/{STATE_BRANCH} no longer holds the state this clone last synced"
            " (history rewritten or branch deleted): merged without a base, nothing overwritten"
            " or trashed; differing files became conflict copies"
        )
    refusals = (
        (scan.plan.refused_deletions, "local deletions", "propagate"),
        (scan.plan.refused_trash, "remote deletions", "apply"),
    )
    notes += [
        f"refused {count} {what} (more than {MAX_LOCAL_DELETIONS}); run sync --allow-deletions"
        f" to {verb} them"
        for count, what, verb in refusals
        if count
    ]
    if scan.plan.retired:
        notes.append(f"retired {scan.plan.retired} local deletions named by --retire")
    return notes


def _finish_base(ctx: Context, base: Base, outcome: Outcome, commit: str) -> None:
    base.entries = outcome.final
    base.commit = commit
    store_base(ctx, base)
    ctx.git.run("update-ref", "refs/sync-state/base", commit)


def fetch_state(ctx: Context) -> None:
    """Fetch only origin's sync-state (between push rounds)."""
    spec = f"+refs/heads/{STATE_BRANCH}:{REMOTE_STATE}"
    done = ctx.git.run("fetch", ORIGIN, spec, timeout=NETWORK_TIMEOUT_S)
    if not done.ok:
        raise SyncError(f"fetch of {STATE_BRANCH} failed: {done.detail()}")


def sync_state(ctx: Context, report: Report) -> None:
    """The state folders' two-way merge, up to PUSH_ROUNDS rounds when pushes race."""
    base = load_base(ctx)
    for attempt in range(PUSH_ROUNDS):
        if attempt:
            fetch_state(ctx)
            report.skipped = [skip for skip in report.skipped if skip.path.startswith("wip/")]
        status = state_round(ctx, base, report)
        if status not in {PushStatus.REJECTED, PushStatus.BUSY}:
            return
        report.notes.append(
            f"push of {STATE_BRANCH} {status.value} (another machine pushed); retrying"
        )
    report.failures.append(f"push of {STATE_BRANCH} rejected {PUSH_ROUNDS} times")


# --- code: fetch, busy, integrate -----------------------------------------------------------------
def fetch_all(ctx: Context) -> None:
    """``git fetch origin --prune`` of every branch (brings sync-state, sync-wip, sync-backup)."""
    done = ctx.git.run("fetch", "--prune", ORIGIN, FETCH_REFSPEC, timeout=NETWORK_TIMEOUT_S)
    if not done.ok:
        raise SyncError(f"git fetch failed: {done.detail()}")


def current_branch(git: Git) -> str:
    """The checked-out branch, or "" for a detached HEAD."""
    done = git.run("symbolic-ref", "--quiet", "--short", "HEAD")
    return done.text().strip() if done.ok else ""


def busy_reason(git: Git, git_dir: Path) -> str:
    """Why integration must wait: an operation in progress or modified tracked files."""
    screen_worktree(git)
    _untracked_public_paths(git)
    for marker, reason in OPERATION_MARKERS:
        if (git_dir / marker).exists():
            return reason
    if git.must(
        "-c", "core.fsmonitor=false", "status", "--porcelain=v1", "-z", "--untracked-files=no"
    ):
        return "modified tracked files"
    return ""


@dataclass(frozen=True, slots=True)
class Target:
    """One commit to integrate, with the name the report uses."""

    label: str
    sha: str
    peer: bool = False


def other_machines(ctx: Context, remote: Remote, notes: list[str]) -> list[Target]:
    """The published commit of every other machine, when origin's branch of that machine holds
    it: a commit that left that branch (history rewritten, for example to remove a leaked
    secret) or never reached it is not merged back from a stale machine file (a note says so)."""
    shas = {
        path: entry.sha
        for path, entry in remote.tree.items()
        if path.startswith(f"{MACHINES_DIR}/")
        and path.endswith(".json")
        and path != f"{MACHINES_DIR}/{ctx.machine}.json"
    }
    contents = read_blobs(ctx.git, sorted(set(shas.values())))
    targets: list[Target] = []
    for path, sha in sorted(shas.items()):
        try:
            document = json.loads(contents.get(sha, b"").decode("utf-8"))
        except ValueError:
            continue
        if not isinstance(document, dict) or document.get("publish") is not True:
            continue
        commit = str(document.get("commit", ""))
        if not SHA_RE.match(commit) or ctx.git.rev(commit) is None:
            continue
        if ctx.git.is_ancestor(commit, "HEAD"):
            continue
        name = sanitize_machine(path.removeprefix(f"{MACHINES_DIR}/").removesuffix(".json"))
        branch = str(document.get("branch", ""))
        published = ctx.git.rev(f"refs/remotes/{ORIGIN}/{branch}") if branch else None
        if published is None or not ctx.git.is_ancestor(commit, published):
            notes.append(
                f"{name} {commit[:SHORT_SHA]} is not on {ORIGIN}/{branch or '(detached)'}"
                " (rewritten or not published): not merged"
            )
            continue
        targets.append(Target(name, commit, peer=True))
    return targets


def integration_targets(
    ctx: Context, branch: str, remote: Remote, notes: list[str]
) -> list[Target]:
    """origin/<branch>, origin/main and the other machines' commits, without repeats."""
    targets: list[Target] = []
    for name in (branch, "main"):
        sha = ctx.git.rev(f"refs/remotes/{ORIGIN}/{name}")
        if sha is not None:
            targets.append(Target(f"{ORIGIN}/{name}", sha))
    targets += other_machines(ctx, remote, notes)
    unique: dict[str, Target] = {}
    for target in targets:
        unique.setdefault(target.sha, target)
    return list(unique.values())


def integrate(ctx: Context, branch: str, targets: Sequence[Target], report: Report) -> None:
    """Merge each target into the branch; a failure aborts that merge and stops the round."""
    git = Git(ctx.repo, ctx.runner, identity_env(ctx))
    for target in targets:
        if git.is_ancestor(target.sha, "HEAD") or _same_content(git, target):
            continue
        # git counts ignored files as expendable and overwrites one that a merged commit tracks
        # (a mirrored .cache/ file another machine force-added). Its --no-overwrite-ignore
        # guards only a fast-forward (git 2.43) and refuses identical bytes too, so the script
        # checks every path the merge adds instead.
        _screen_merge_history(git, target.sha)
        blocking = untracked_in_the_way(ctx, git, target.sha)
        if blocking:
            more = f" and {len(blocking) - 1} more" if len(blocking) > 1 else ""
            report.code_conflict = (
                f"{target.label} {target.sha[:SHORT_SHA]}: it would overwrite local untracked"
                f" or ignored files (kept): {blocking[0]}{more}"
            )
            return
        if git.is_ancestor("HEAD", target.sha):
            args = ["merge", "--ff-only"]
            # untracked_in_the_way screened the target's tree: a fast-forward writes exactly it.
            target_tree = git.rev(target.sha, "tree")
            if target_tree is None:
                raise WorktreePrivacyError("UNQUALIFIED: missing tree identity")
            predicted = target_tree
        else:
            subject = f"sync: merge {target.label} {target.sha[:SHORT_SHA]} into {branch}"
            args = ["merge", "--no-ff", "--no-edit", "-m", subject]
            if ctx.trailers:
                args += ["-m", "\n".join(ctx.trailers)]
            prediction = git.run(
                "merge-tree", "--write-tree", "-z", "--no-messages", "HEAD", target.sha
            )
            if prediction.code not in {0, 1}:
                # The merge cannot start (unrelated histories, for one): it is not attempted.
                report.code_conflict = (
                    f"{target.label} {target.sha[:SHORT_SHA]}: {prediction.detail()}"
                )
                return
            predicted = _screen_merge_result(git, prediction.out)
        done = git.run(*args, target.sha, timeout=NETWORK_TIMEOUT_S)
        if done.ok:
            report.integrated.append(f"{target.label} {target.sha[:SHORT_SHA]}")
            if git.rev("HEAD", "tree") != predicted:
                raise WorktreePrivacyError(
                    "UNQUALIFIED: merged tree differs from its screened prediction"
                )
            continue
        if (ctx.git_dir / "MERGE_HEAD").exists():
            git.run("merge", "--abort")
        report.code_conflict = f"{target.label} {target.sha[:SHORT_SHA]}: {done.detail()}"
        return


# A merge of a criss-cross history first merges its merge bases, with their own merge bases;
# the history fence screens that whole closure and refuses a larger one rather than read it.
MAX_MERGE_BASES: Final = 64
# The raw diff statuses of a tree diff without rename or copy detection.
HISTORY_STATUSES: Final = frozenset({"A", "D", "M", "T"})
MODE_RE: Final = re.compile(r"^[0-7]{6}$")
PROTECTED_HISTORY: Final = "UNQUALIFIED: protected merge history requires separate review"


def _screen_merge_history(git: Git, target: str) -> None:
    """Fence what a merge of ``target`` reads and adds, by object names and tree metadata only.

    The repository's own history may hold a protected object (main's does, in commits of
    2026-11-08 to 2026-11-17); screening all of it refused every integration, so it is not
    screened again. Screened instead: every change of the commits new to this repository
    (reachable from ``target``, not from HEAD or a local branch), whatever object or name it
    adds, and every merge base the merge can read, with the merge bases of merge bases that a
    criss-cross merge combines first. The final tree is screened before the merge writes it
    (``_screen_merge_result``), and the target's tree in ``untracked_in_the_way``."""
    if not SHA_RE.fullmatch(target):
        raise WorktreePrivacyError("UNQUALIFIED: missing commit identity")
    _screen_incoming_changes(git, target)
    for base in _merge_base_closure(git, target):
        _screen_history_tree(git, base)


def _screen_incoming_changes(git: Git, target: str) -> None:
    """Refuse incoming commits that add a protected object or name (tree diffs, no blob read)."""
    raw = git.must("rev-list", target, "--not", "HEAD", "--branches")
    commits = raw.decode("ascii", "replace").split()
    if any(not SHA_RE.fullmatch(commit) for commit in commits):
        raise WorktreePrivacyError("UNQUALIFIED: malformed merge history metadata")
    if not commits:
        return
    changes = git.must(
        "diff-tree",
        "--stdin",
        "-r",
        "-z",
        "--no-renames",
        "--no-abbrev",
        "--no-commit-id",
        "-m",
        "--root",
        stdin="".join(f"{commit}\n" for commit in commits).encode("ascii"),
    )
    for oid, name in _history_changes(changes):
        if oid in PROTECTED_WORKTREE_OIDS or _protected_name(name):
            raise WorktreePrivacyError(PROTECTED_HISTORY)


def _history_changes(raw: bytes) -> list[tuple[str, str]]:
    """The (object, path) of every complete raw diff record that adds or changes a path; a
    deletion adds nothing. Anything but complete NUL-framed header/path pairs is UNQUALIFIED."""
    if raw and not raw.endswith(b"\0"):
        raise WorktreePrivacyError("UNQUALIFIED: truncated merge history metadata")
    fields = raw[:-1].split(b"\0") if raw else []
    if len(fields) % 2 or any(not item for item in fields):
        raise WorktreePrivacyError("UNQUALIFIED: malformed merge history metadata")
    added: list[tuple[str, str]] = []
    for header, path in zip(fields[::2], fields[1::2], strict=True):
        parts = header.decode("ascii", "replace").split(" ")
        if (
            len(parts) != len(("src_mode", "dst_mode", "src", "dst", "status"))
            or not parts[0].startswith(":")
            or not MODE_RE.fullmatch(parts[0][1:])
            or not MODE_RE.fullmatch(parts[1])
            or not all(SHA_RE.fullmatch(oid) for oid in parts[2:4])
            or parts[4] not in HISTORY_STATUSES
        ):
            raise WorktreePrivacyError("UNQUALIFIED: malformed merge history metadata")
        if parts[4] == "D":
            continue
        if set(parts[3]) == {"0"}:
            raise WorktreePrivacyError("UNQUALIFIED: malformed merge history metadata")
        added.append((parts[3], path.decode("utf-8", "surrogateescape")))
    return added


def _merge_bases(git: Git, left: str, right: str) -> list[str]:
    """``git merge-base --all``; none for unrelated histories (the merge refuses those)."""
    done = git.run("merge-base", "--all", left, right)
    if done.code == 1 and not done.out:
        return []
    if not done.ok:
        raise WorktreePrivacyError("UNQUALIFIED: merge base query failed")
    bases = done.out.decode("ascii", "replace").split()
    if not bases or any(not SHA_RE.fullmatch(base) for base in bases):
        raise WorktreePrivacyError("UNQUALIFIED: malformed merge history metadata")
    return bases


def _merge_base_closure(git: Git, target: str) -> list[str]:
    """Every merge base a merge of ``target`` into HEAD can read: the merge bases of the two
    and, to a fixed point, the merge bases of every pair of them (a criss-cross merge builds
    its virtual base from those)."""
    found = list(dict.fromkeys(_merge_bases(git, "HEAD", target)))
    checked = 0
    while True:
        if len(found) > MAX_MERGE_BASES:
            raise WorktreePrivacyError("UNQUALIFIED: too many merge bases to screen")
        if checked == len(found):
            return found
        newest = found[checked]
        for older in found[:checked]:
            for base in _merge_bases(git, older, newest):
                if base not in found:
                    found.append(base)
        checked += 1


def _screen_history_tree(git: Git, commit: str) -> None:
    """Refuse a protected object or name anywhere in a tree the merge can read (no sizes)."""
    raw = git.must("ls-tree", "-r", "-z", "--full-tree", commit)
    if raw and not raw.endswith(b"\0"):
        raise WorktreePrivacyError("UNQUALIFIED: truncated merge history metadata")
    records = raw[:-1].split(b"\0") if raw else []
    seen: set[str] = set()
    for encoded in records:
        header, separator, name = encoded.decode("utf-8", "surrogateescape").partition("\t")
        fields = header.split()
        if (
            not separator
            or not name
            or name in seen
            or len(fields) != len(("mode", "type", "object"))
            or not SHA_RE.fullmatch(fields[2])
        ):
            raise WorktreePrivacyError("UNQUALIFIED: malformed merge history metadata")
        seen.add(name)
        if fields[2] in PROTECTED_WORKTREE_OIDS or _protected_name(name):
            raise WorktreePrivacyError(PROTECTED_HISTORY)


def _screen_merge_result(git: Git, prediction: bytes) -> str:
    """The tree ``git merge-tree --write-tree -z`` predicts, screened like a worktree's tree
    before the merge writes it to the working tree."""
    tree = prediction.split(b"\0", 1)[0].decode("ascii", "replace")
    if not SHA_RE.fullmatch(tree):
        raise WorktreePrivacyError("UNQUALIFIED: malformed merge result metadata")
    try:
        screen_worktree_tree(git, tree)
    except WorktreePrivacyError as exc:
        detail = str(exc).removeprefix("UNQUALIFIED: ")
        raise WorktreePrivacyError(
            f"UNQUALIFIED: protected merge result requires separate review ({detail})"
        ) from exc
    return tree


def untracked_in_the_way(ctx: Context, git: Git, target: str) -> list[str]:
    """The paths a merge of ``target`` adds where this working tree has something git does not
    track (an ignored or untracked file, or a file where the merge needs a directory), unless
    it holds exactly the bytes the merge would write there."""
    screen_worktree(git)
    screen_worktree_tree(git, target)
    added = split_z(
        git.must("diff", "--name-only", "-z", "--no-renames", "--diff-filter=A", "HEAD", target)
    )
    found: list[str] = []
    for path in added:
        parts = [local_name(part) for part in path.split("/")]
        local = io_path(ctx.repo.joinpath(*parts), windows=ctx.windows)
        parents = [ctx.repo.joinpath(*parts[:count]) for count in range(1, len(parts))]
        if local.exists(follow_symlinks=False) or any(
            parent.exists(follow_symlinks=False) and not parent.is_dir() for parent in parents
        ):
            found.append(path)
    if not found:
        return []
    tree = list_tree(git, target)
    return [path for path in found if not _holds(ctx, path, tree.get(path))]


def _holds(ctx: Context, path: str, entry: TreeEntry | None) -> bool:
    """True when the local file of a repository path has the blob of ``entry`` already."""
    local = io_path(ctx.repo.joinpath(*map(local_name, path.split("/"))), windows=ctx.windows)
    if entry is None or entry.mode not in REGULAR_MODES or not local.is_file(follow_symlinks=False):
        return False
    try:
        return blob_id(local.read_bytes(), ctx.algo) == entry.sha
    except OSError:
        return False


def _same_content(git: Git, target: Target) -> bool:
    """A peer commit with HEAD's tree adds nothing; merging it would only start a merge
    ping-pong between two machines that integrated each other at the same time."""
    return target.peer and git.rev(target.sha, "tree") == git.rev("HEAD", "tree")


# --- code: worktrees, WIP snapshots, backups, publish ---------------------------------------------
@dataclass(frozen=True, slots=True)
class Worktree:
    """One worktree of the repository."""

    path: Path
    head: str
    branch: str


def list_worktrees(git: Git) -> list[Worktree]:
    """Every usable worktree (not bare, not prunable, with a commit)."""
    out = git.must("worktree", "list", "--porcelain", "-z")
    found: list[Worktree] = []
    for block in out.split(b"\0\0"):
        fields = split_z(block)
        values = {item.split(" ", 1)[0]: item.partition(" ")[2] for item in fields}
        if "worktree" not in values or "bare" in values or "prunable" in values:
            continue
        head = values.get("HEAD", "")
        if not SHA_RE.match(head) or set(head) == {"0"}:
            continue
        branch = values.get("branch", "").removeprefix("refs/heads/")
        found.append(Worktree(Path(values["worktree"]), head, branch))
    return found


# A historical protected object also appeared under a public-looking alias. This is an
# opaque metadata identifier, never a request to read, size, hash or repair that object.
PROTECTED_WORKTREE_OIDS: Final = frozenset({"007735c8c2f6a76bc7e5788597dbf8b32228b47f"})


def _protected_name(name: str) -> bool:
    """A secret, unsafe or Windows-aliasing repository path name; no file is touched."""
    reason = path_reason(name)
    return (
        unsafe_path(name)
        or windows_name_problem(name)
        or reason in {"secret name", "secret directory"}
    )


def _screen_worktree_records(raw: bytes, *, index: bool) -> set[str]:
    """Reject protected/unsupported NAME and OID metadata without touching file paths."""
    if raw and not raw.endswith(b"\0"):
        raise WorktreePrivacyError("UNQUALIFIED: truncated Git metadata")
    records = raw[:-1].split(b"\0") if raw else []
    if any(not record for record in records):
        raise WorktreePrivacyError("UNQUALIFIED: empty Git metadata record")
    seen: set[str] = set()
    for encoded in records:
        record = encoded.decode("utf-8", "surrogateescape")
        header, separator, name = record.partition("\t")
        fields = header.split()
        if (
            not separator
            or len(fields) != len(("mode", "object", "stage_or_name"))
            or not name
            or name in seen
        ):
            raise WorktreePrivacyError("UNQUALIFIED: malformed Git metadata")
        seen.add(name)
        mode, middle, last = fields
        kind, oid = ("blob", middle) if index else (middle, last)
        if not SHA_RE.fullmatch(oid) or set(oid) == {"0"}:
            raise WorktreePrivacyError("UNQUALIFIED: unsupported object identity")
        if oid in PROTECTED_WORKTREE_OIDS:
            raise WorktreePrivacyError("UNQUALIFIED: protected object identity")
        if _protected_name(name):
            raise WorktreePrivacyError("UNQUALIFIED: protected or unsafe path name")
        if mode not in REGULAR_MODES or kind != "blob" or (index and last != "0"):
            raise WorktreePrivacyError("UNQUALIFIED: unsupported Git entry")
    return seen


def screen_worktree_tree(git: Git, head: str) -> None:
    """Inspect only raw tree metadata; unlike list_tree, do not request blob sizes."""
    if not SHA_RE.fullmatch(head):
        raise WorktreePrivacyError("UNQUALIFIED: missing commit identity")
    raw = git.must("ls-tree", "-r", "-z", "--full-tree", head)
    _screen_worktree_records(raw, index=False)


def screen_worktree(git: Git, expected_head: str | None = None) -> str:
    """Fence physical status/add/read-tree behind a current HEAD and raw index screen.

    This detects known metadata aliases, not unknown physical copies. It never discovers
    aliases by hashing files. Unsupported/unmerged entries fail closed, preserving WIP.
    """
    head = git.rev("HEAD")
    if head is None or (expected_head is not None and head != expected_head):
        raise WorktreePrivacyError("UNQUALIFIED: worktree HEAD changed or is absent")
    screen_worktree_tree(git, head)
    _screen_worktree_records(git.must("ls-files", "--stage", "-z"), index=True)
    if git.rev("HEAD") != head:
        raise WorktreePrivacyError("UNQUALIFIED: worktree HEAD changed during metadata screen")
    return head


def _public_directory_entries(
    git: Git, relative: str, tracked: set[str], parents: set[str]
) -> dict[str, os.DirEntry[str]]:
    """Read names first, applying the original name policy before any entry query."""
    directory = git.root if not relative else git.root.joinpath(*relative.split("/"))
    try:
        with os.scandir(directory) as entries:
            listed = sorted(entries, key=lambda entry: entry.name)
    except OSError as exc:
        raise WorktreePrivacyError("UNQUALIFIED: public directory enumeration failed") from exc
    candidates: dict[str, os.DirEntry[str]] = {}
    for entry in listed:
        name = state_name(entry.name)
        path = f"{relative}/{name}" if relative else name
        if windows_name_problem(path):
            raise WorktreePrivacyError("UNQUALIFIED: unrepresentable Windows path name")
        if path_reason(path) is not None or name.lower() in SECRET_DIRS:
            if path in tracked or path in parents:
                raise WorktreePrivacyError("UNQUALIFIED: excluded tracked path")
            continue
        candidates[path] = entry
    return candidates


def _ignored_public_paths(git: Git, candidates: Mapping[str, os.DirEntry[str]]) -> set[str]:
    """Ask Git's original ignore policy about already screened NAME strings only."""
    if not candidates:
        return set()
    ignored = git.run(
        "check-ignore",
        "--stdin",
        "-z",
        stdin=b"\0".join(encode_path(path) for path in candidates) + b"\0",
    )
    if ignored.code not in {0, 1}:
        raise WorktreePrivacyError("UNQUALIFIED: Git ignore query failed")
    if ignored.code == 1:
        if ignored.out:
            raise WorktreePrivacyError("UNQUALIFIED: contradictory Git ignore metadata")
        return set()
    if not ignored.out or not ignored.out.endswith(b"\0"):
        raise WorktreePrivacyError("UNQUALIFIED: truncated Git ignore metadata")
    records = ignored.out[:-1].split(b"\0")
    paths = set(split_z(ignored.out))
    if not all(records) or len(records) != len(paths) or not paths <= candidates.keys():
        raise WorktreePrivacyError("UNQUALIFIED: malformed Git ignore metadata")
    return paths


def _public_entry_is_directory(entry: os.DirEntry[str]) -> bool:
    """Refuse unpreserved links and unreadable/nonregular public entries explicitly."""
    try:
        linked = entry.is_symlink() or entry.is_junction()
        directory = False if linked else entry.is_dir(follow_symlinks=False)
        regular = False if linked or directory else entry.is_file(follow_symlinks=False)
    except OSError as exc:
        raise WorktreePrivacyError("UNQUALIFIED: public entry metadata failed") from exc
    if linked:
        raise WorktreePrivacyError("UNQUALIFIED: public link requires separate preservation")
    if not directory and not regular:
        raise WorktreePrivacyError("UNQUALIFIED: public nonregular entry")
    return directory


def _untracked_public_paths(git: Git) -> list[str]:
    """Discover public leaves by NAME first; never ask Git to walk untracked files."""
    tracked = _screen_worktree_records(git.must("ls-files", "--stage", "-z"), index=True)
    parents = {
        path[:position] for path in tracked for position, char in enumerate(path) if char == "/"
    }
    pending = [""]
    found: list[str] = []
    while pending:
        candidates = _public_directory_entries(git, pending.pop(), tracked, parents)
        ignored = _ignored_public_paths(git, candidates)
        for path, entry in candidates.items():
            if path in ignored and path not in tracked and path not in parents:
                continue
            if _public_entry_is_directory(entry):
                if path in tracked:
                    raise WorktreePrivacyError("UNQUALIFIED: tracked file became a directory")
                if dir_reason(entry.name, top_of_cache=False) is None or path in parents:
                    pending.append(path)
            elif path not in tracked:
                found.append(path)
    return found


def changed_paths(git: Git) -> list[str]:
    """Tracked status plus safely enumerated, Git-eligible public untracked leaves."""
    head = screen_worktree(git)
    untracked = _untracked_public_paths(git)
    screen_worktree(git, head)
    fields = split_z(
        git.must(
            "-c", "core.fsmonitor=false", "status", "--porcelain=v1", "-z", "--untracked-files=no"
        )
    )
    paths: list[str] = []
    expect_origin = False
    for item in fields:
        if expect_origin:
            paths.append(item)
            expect_origin = False
            continue
        paths.append(item[len("XY ") :])
        expect_origin = "R" in item[:2] or "C" in item[:2]
    return list(dict.fromkeys([*paths, *untracked]))


def ref_name(name: str) -> str:
    """A safe component for a ref name."""
    cleaned = REF_UNSAFE_RE.sub("-", name).strip("/.")
    cleaned = re.sub(r"\.\.+", ".", cleaned).removesuffix(".lock")
    return cleaned or "unnamed"


@dataclass(frozen=True, slots=True)
class Change:
    """One entry of ``git diff-index --raw``."""

    old_mode: str
    new_mode: str
    old_sha: str
    new_sha: str
    status: str
    path: str


def diff_index(git: Git, head: str, index: Path) -> list[Change]:
    """The changes of a temporary index against HEAD."""
    fields = split_z(
        git.must("diff-index", "--cached", "-z", "--no-renames", "--no-abbrev", head, index=index)
    )
    changes: list[Change] = []
    for meta, path in zip(fields[0::2], fields[1::2], strict=False):
        old_mode, new_mode, old_sha, new_sha, status = meta.lstrip(":").split()
        changes.append(Change(old_mode, new_mode, old_sha, new_sha, status[0], path))
    return changes


def screen_changes(
    git: Git, changes: Sequence[Change], label: str
) -> tuple[list[Change], list[Skip]]:
    """The added or modified blobs that the selection filter refuses (name, size, content)."""
    refused: list[Change] = []
    skipped: list[Skip] = []
    candidates = [
        change for change in changes if change.status in "AMT" and change.new_mode in REGULAR_MODES
    ]
    sizes = _blob_sizes(git, {change.new_sha: 0 for change in candidates})
    readable: dict[str, int] = {}
    for change in candidates:
        size = sizes.get(change.new_sha, 0)
        reason = path_reason(change.path)
        if reason is None and size > MAX_FILE_BYTES:
            reason = "too large"
        if reason is not None:
            refused.append(change)
            skipped.append(Skip(f"{label}/{change.path}", size, reason))
        else:
            readable[change.new_sha] = size
    # A new file (untracked, or staged but never committed) is screened for key-like
    # assignments too: a plain push would never have published it.
    new_files = {change.new_sha for change in candidates if change.status == "A"}
    flagged: dict[str, str] = {}
    for blobs in read_blobs_batched(git, readable):
        for sha, data in blobs.items():
            reason = content_reason(data, assignments=sha in new_files)
            if reason is not None:
                flagged[sha] = reason
    for change in candidates:
        if change.new_sha in flagged and change not in refused:
            refused.append(change)
            skipped.append(
                Skip(
                    f"{label}/{change.path}", sizes.get(change.new_sha, 0), flagged[change.new_sha]
                )
            )
    return refused, skipped


def _revert_records(changes: Sequence[Change], algo: str) -> bytes:
    zero = "0" * (SHA256_HEX if algo == "sha256" else SHA1_HEX)
    records = b""
    for change in changes:
        if change.status == "A":
            records += f"0 {zero}\t".encode() + encode_path(change.path) + b"\0"
        else:
            records += (
                f"{change.old_mode} {change.old_sha}\t".encode() + encode_path(change.path) + b"\0"
            )
    return records


def wip_tree(
    ctx: Context, worktree: Worktree, paths: Sequence[str], name: str, report: Report
) -> str | None:
    """The tree of a worktree's files in a temporary index; None when it equals HEAD's."""
    git = Git(worktree.path, ctx.runner, ctx.env)
    label = f"wip/{name}"
    screen_worktree(git, worktree.head)
    public_paths: list[str] = []
    for path in paths:
        reason = path_reason(path)
        if reason is None:
            public_paths.append(path)
        else:
            report.skipped.append(Skip(f"{label}/{path}", 0, reason))
    paths = public_paths
    tracked = set(
        split_z(git.must("ls-tree", "-r", "-z", "--name-only", "--full-tree", worktree.head))
    )
    checked_paths: list[str] = []
    for path in paths:
        local = worktree.path / local_name(path)
        try:
            mode = local.lstat().st_mode
        except FileNotFoundError:
            if path not in tracked:
                raise WorktreePrivacyError(
                    "UNQUALIFIED: untracked public file disappeared"
                ) from None
        except OSError as exc:
            raise WorktreePrivacyError("UNQUALIFIED: public file metadata failed") from exc
        else:
            if not stat.S_ISREG(mode):
                raise WorktreePrivacyError("UNQUALIFIED: public path is no longer a regular file")
        checked_paths.append(path)
    paths = checked_paths
    index = ctx.state_dir / f"wip-index-{os.getpid()}.tmp"
    index.unlink(missing_ok=True)
    try:
        git.must("read-tree", worktree.head, index=index)
        if paths:
            git.must(
                "--literal-pathspecs",
                "add",
                "-A",
                "--pathspec-from-file=-",
                "--pathspec-file-nul",
                stdin=b"\0".join(encode_path(path) for path in paths) + b"\0",
                index=index,
                timeout=NETWORK_TIMEOUT_S,
            )
        refused, skipped = screen_changes(git, diff_index(git, worktree.head, index), label)
        report.skipped += skipped
        if refused:
            git.must(
                "update-index",
                "-z",
                "--index-info",
                stdin=_revert_records(refused, ctx.algo),
                index=index,
            )
        tree = git.must("write-tree", index=index).decode().strip()
    finally:
        index.unlink(missing_ok=True)
    return None if tree == git.rev(worktree.head, "tree") else tree


def wip_names(ctx: Context, worktrees: Sequence[Worktree]) -> dict[Path, str]:
    """The WIP ref name of each worktree: its branch or its directory name.

    A name two worktrees share (two detached worktrees in folders of the same name) gets a
    hash of the worktree's path, except for the main worktree: git refuses a whole push that
    sends two commits to one ref, the current branch with it.
    """
    plain = {tree.path: ref_name(tree.branch or tree.path.name) for tree in worktrees}
    counts = Counter(plain.values())
    main = ctx.repo.resolve()
    names: dict[Path, str] = {}
    for tree in worktrees:
        name = plain[tree.path]
        if counts[name] > 1 and tree.path.resolve() != main:
            digest = hashlib.sha256(str(tree.path).encode("utf-8", "surrogatepass")).hexdigest()
            name = f"{name}-{digest[:SHORT_SHA]}"
        names[tree.path] = name
    return names


def snapshot_worktree(
    ctx: Context, worktree: Worktree, name: str, report: Report
) -> tuple[str, str] | None:
    """Record one worktree in the report; the WIP snapshot commit and ref when it is dirty."""
    try:
        screen_worktree(Git(worktree.path, ctx.runner, ctx.env), worktree.head)
        paths = changed_paths(Git(worktree.path, ctx.runner, ctx.env))
    except WorktreePrivacyError as exc:
        report.wip_complete = False
        report.worktrees.append(
            {
                "path": str(worktree.path),
                "branch": worktree.branch,
                "commit": worktree.head,
                "dirty": None,
                "privacy": "UNQUALIFIED",
                "reason": str(exc),
            }
        )
        if worktree.path == ctx.repo:
            report.dirty = None
        raise
    report.worktrees.append(
        {
            "path": str(worktree.path),
            "branch": worktree.branch,
            "commit": worktree.head,
            "dirty": bool(paths),
        }
    )
    if worktree.path.resolve() == ctx.repo.resolve():
        report.dirty = bool(paths)
    if not paths:
        return None
    destination = f"refs/heads/{WIP_PREFIX}/{ctx.machine}/{name}"
    tree = wip_tree(ctx, worktree, paths, name, report)
    if tree is None:
        return None
    previous = ctx.git.rev(f"refs/remotes/{ORIGIN}/{WIP_PREFIX}/{ctx.machine}/{name}")
    if previous is not None:
        same_tree = ctx.git.rev(previous, "tree") == tree
        if same_tree and ctx.git.rev(f"{previous}^1") == worktree.head:
            report.wip_refs.append(destination.removeprefix("refs/heads/"))
            return None
    parents = [worktree.head] + ([previous] if previous else [])
    subject = f"sync-wip: {ctx.machine} {name}"
    git = Git(worktree.path, ctx.runner, identity_env(ctx))
    commit = commit_tree(git, tree, parents, commit_message(subject, ctx.trailers))
    return commit, destination


def backup_update(ctx: Context, branch: str, sha: str) -> tuple[str, str]:
    """``(sha, ref)``: the push of ``sha`` to ``sync-backup/<machine>/<branch>``, or to
    ``.../<branch>-<sha8>`` when the backup there is no ancestor (never forced); the sha is ""
    when origin holds it there already."""
    destination = f"{BACKUP_PREFIX}/{ctx.machine}/{ref_name(branch)}"
    previous = ctx.git.rev(f"refs/remotes/{ORIGIN}/{destination}")
    if previous is not None and not ctx.git.is_ancestor(previous, sha):
        destination = f"{destination}-{sha[:SHORT_SHA]}"
        previous = ctx.git.rev(f"refs/remotes/{ORIGIN}/{destination}")
    return ("" if previous == sha else sha), f"refs/heads/{destination}"


def backup_updates(ctx: Context, current: str) -> list[tuple[str, str]]:
    """Every local-only branch other than the current one, to sync-backup/<machine>/<branch>."""
    out = ctx.git.must("for-each-ref", "--format=%(refname)%00%(objectname)", "refs/heads")
    updates: list[tuple[str, str]] = []
    for line in out.decode("utf-8", "surrogateescape").splitlines():
        ref, _, sha = line.partition("\0")
        name = ref.removeprefix("refs/heads/")
        if name == current or name.startswith(SYNC_BRANCH_PREFIXES):
            continue
        if ctx.git.rev(f"refs/remotes/{ORIGIN}/{name}") is not None:
            continue
        updates.append(backup_update(ctx, name, sha))
    return updates


def branch_update(ctx: Context, branch: str, head: str, report: Report) -> list[tuple[str, str]]:
    """The push of the current branch when origin lacks it or is behind (never forced).

    When origin's branch has commits this one lacks and the merge did not happen (a conflict),
    HEAD goes to the branch's sync-backup ref instead, so its commits reach GitHub anyway.
    """
    remote = ctx.git.rev(f"refs/remotes/{ORIGIN}/{branch}")
    if remote == head:
        return []
    if remote is None or ctx.git.is_ancestor(remote, head):
        return [(head, f"refs/heads/{branch}")]
    if ctx.git.is_ancestor(head, remote):
        report.notes.append(f"{ORIGIN}/{branch} is ahead of this branch (not merged yet)")
        return []
    update = backup_update(ctx, branch, head)
    backup = update[1].removeprefix("refs/heads/")
    report.notes.append(
        f"{ORIGIN}/{branch} has commits this branch lacks: HEAD is kept in {backup} until they"
        " are merged"
    )
    return [update]


def publish(ctx: Context, report: Report) -> None:
    """Step 5: the branch (unless busy), WIP snapshots of every worktree, local-only branches."""
    updates: list[tuple[str, str]] = []
    if report.branch and not report.busy:
        updates += branch_update(ctx, report.branch, report.head, report)
    worktrees = list_worktrees(ctx.git)
    names = wip_names(ctx, worktrees)
    for worktree in worktrees:
        try:
            update = snapshot_worktree(ctx, worktree, names[worktree.path], report)
        except SyncError as exc:
            if isinstance(exc, WorktreePrivacyError):
                report.wip_complete = False
                for item in report.worktrees:
                    if item["path"] == str(worktree.path):
                        item.update(privacy="UNQUALIFIED", reason=str(exc))
            report.failures.append(f"wip of {worktree.path}: {exc}")
            continue
        if update is not None:
            updates.append(update)
    updates += backup_updates(ctx, report.branch)
    # A backup origin already holds is listed without a push.
    report.backup_refs += [ref.removeprefix("refs/heads/") for sha, ref in updates if not sha]
    _push_code(ctx, [update for update in updates if update[0]], report)


def _screen_code_push(git: Git, sha: str) -> None:
    """Refuse known protected outgoing identities before starting a code push."""
    screen_worktree_tree(git, sha)
    outgoing = (
        git.must("rev-list", "--objects", "--no-object-names", sha, "--not", "--remotes=origin")
        .decode("ascii", "replace")
        .splitlines()
    )
    if any(not SHA_RE.fullmatch(oid) for oid in outgoing):
        raise WorktreePrivacyError("UNQUALIFIED: malformed outgoing object metadata")
    if any(oid in PROTECTED_WORKTREE_OIDS for oid in outgoing):
        raise WorktreePrivacyError("UNQUALIFIED: protected outgoing object identity")


def _push_code(ctx: Context, updates: Sequence[tuple[str, str]], report: Report) -> None:
    qualified: list[tuple[str, str]] = []
    for sha, destination in updates:
        try:
            _screen_code_push(ctx.git, sha)
        except WorktreePrivacyError as exc:
            report.wip_complete = False
            report.failures.append(f"publish {destination}: {exc}")
            continue
        qualified.append((sha, destination))
    updates = qualified
    results = push_refs(ctx.git, updates)
    retry: list[tuple[str, str]] = []
    for sha, destination in updates:
        result = results[destination]
        short = destination.removeprefix("refs/heads/")
        if result.status is PushStatus.OK:
            _record_push(report, short)
        elif short.startswith(f"{BACKUP_PREFIX}/") and result.status is PushStatus.REJECTED:
            retry.append((sha, f"{destination}-{sha[:SHORT_SHA]}"))
        else:
            _push_problem(report, short, result)
    for sha, destination in retry:
        result = push_refs(ctx.git, [(sha, destination)])[destination]
        short = destination.removeprefix("refs/heads/")
        if result.status is PushStatus.OK:
            _record_push(report, short)
        else:
            _push_problem(report, short, result)


def _record_push(report: Report, short: str) -> None:
    if short.startswith(f"{WIP_PREFIX}/"):
        report.wip_refs.append(short)
    elif short.startswith(f"{BACKUP_PREFIX}/"):
        report.backup_refs.append(short)
    else:
        report.pushed.append(short)


def _push_problem(report: Report, short: str, result: PushResult) -> None:
    """A push that failed is a failed step (exit 1); a rejected or busy one waits for the next
    round (the merge, or the other push, comes first)."""
    line = f"push of {short} {result.status.value}: {result.detail}"
    if result.status is PushStatus.FAILED:
        report.failures.append(line)
    else:
        report.notes.append(line)


# --- the router -----------------------------------------------------------------------------------
class ManifestError(ValueError):
    """The deploy manifest is not usable."""


@dataclass(frozen=True, slots=True)
class TestSpec:
    """A local test run before a deploy: directory (state spelling) and argv."""

    cwd: str
    argv: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Entry:
    """One deploy entry of the manifest."""

    name: str
    src: str
    dst: str
    mode: str
    test: TestSpec | None
    after: tuple[str, ...] | None
    restart: tuple[str, ...] | None


@dataclass(frozen=True, slots=True)
class Manifest:
    """The deploy manifest, validated; refused entries are listed with their reason."""

    host: str
    port: int
    identity: str
    auto_deploy: bool
    roots: tuple[str, ...]
    entries: tuple[Entry, ...]
    refused: tuple[str, ...]


def _argv(value: object, what: str) -> tuple[str, ...] | None:
    if value is None:
        return None
    if not isinstance(value, list) or not value or not all(isinstance(item, str) for item in value):
        raise ManifestError(f"{what} must be a non-empty list of strings or null")
    return tuple(value)


def valid_dst(dst: object) -> bool:
    """An absolute POSIX path of safe characters without ``..``."""
    return isinstance(dst, str) and DST_RE.match(dst) is not None and ".." not in dst


def src_path(repo: Path, src: str) -> Path:
    """The local file of a manifest ``src`` (cache/, wf/ or repo/ prefix), inside its folder.

    Every part is a plain name on every system: no backslash, drive colon or other character
    Windows reads as a separator (``cache/..\\..\\.ssh\\key`` would leave the repository there),
    and the resolved path (symbolic links followed) stays inside the prefix's folder.
    """
    for prefix, base in SRC_PREFIXES.items():
        if src.startswith(prefix):
            parts = src.removeprefix(prefix).split("/")
            if any(part in {"", ".", ".."} for part in parts) or windows_name_problem(src):
                break
            folder = repo.joinpath(*base)
            path = folder.joinpath(*parts)
            if not path.resolve().is_relative_to(folder.resolve()):
                break
            return path
    raise ManifestError(f"src {src!r} must start with cache/, wf/ or repo/ and stay inside")


def parse_entry(raw: object, repo: Path) -> Entry:
    """One manifest entry; raises ManifestError with the reason."""
    if not isinstance(raw, dict):
        raise ManifestError("an entry must be an object")
    name, src, dst = raw.get("name"), raw.get("src"), raw.get("dst")
    mode = raw.get("mode", "0644")
    if not isinstance(name, str) or not name or not isinstance(src, str):
        raise ManifestError("name and src must be strings")
    if not valid_dst(dst) or not isinstance(dst, str):
        raise ManifestError(f"dst {dst!r} must be an absolute path of [A-Za-z0-9._/-] without ..")
    if not isinstance(mode, str) or not FILE_MODE_RE.match(mode):
        raise ManifestError(f"mode {mode!r} must be octal like 0644")
    src_path(repo, src)
    test = raw.get("test")
    spec = None
    if test is not None:
        if not isinstance(test, dict) or not isinstance(test.get("cwd"), str):
            raise ManifestError("test must be an object with cwd and argv")
        argv = _argv(test.get("argv"), "test.argv")
        spec = TestSpec(str(test["cwd"]), argv or ())
        src_path(repo, spec.cwd)
    return Entry(
        name,
        src,
        dst,
        mode,
        spec,
        _argv(raw.get("after"), "after"),
        _argv(raw.get("restart"), "restart"),
    )


def parse_manifest(document: object, repo: Path) -> Manifest:
    """The validated manifest; a bad host, port or root refuses the whole file."""
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise ManifestError("the manifest must be an object with format 1")
    host, port = document.get("host"), document.get("port", SKELETON_MANIFEST["port"])
    identity = document.get("identity", "")
    if not isinstance(host, str) or not HOST_RE.match(host):
        raise ManifestError(f"host {host!r} is not user@host")
    if not isinstance(port, int) or isinstance(port, bool) or not 0 < port <= MAX_PORT:
        raise ManifestError(f"port {port!r} is not a TCP port")
    roots = document.get("inventory_roots", [])
    if not isinstance(roots, list) or not roots or not all(valid_dst(root) for root in roots):
        # An empty list would make find scan the remote home directory.
        raise ManifestError(
            "inventory_roots must be absolute paths of [A-Za-z0-9._/-] (one or more)"
        )
    raw_entries = document.get("entries", [])
    if not isinstance(raw_entries, list):
        raise ManifestError("entries must be a list")
    entries: list[Entry] = []
    refused: list[str] = []
    for position, raw in enumerate(raw_entries):
        try:
            entries.append(parse_entry(raw, repo))
        except ManifestError as exc:
            label = raw.get("name") if isinstance(raw, dict) else None
            refused.append(f"{label or f'entry {position}'}: {exc}")
    return Manifest(
        host,
        port,
        str(identity),
        document.get("auto_deploy") is True,
        tuple(str(root) for root in roots),
        tuple(entries),
        tuple(refused),
    )


def manifest_file(ctx: Context) -> Path:
    """The local deploy manifest."""
    return ctx.repo / ".cache" / ROUTER_DIR / "manifest.json"


def selected_manifest_file(ctx: Context, selected: str | None) -> Path:
    """An explicit deploy JSON inside the canonical checkout's router cache only.

    Unsafe spellings are rejected before filesystem inspection. The selection
    belongs to one deploy invocation; it never replaces the default manifest.
    """
    if selected is None:
        return manifest_file(ctx)
    if type(selected) is not str:
        raise ManifestError("deploy manifest must be a JSON path under .cache/sync-router")
    raw = selected.replace("\\", "/")
    prefix = f"{ctx.repo.as_posix().rstrip('/')}/.cache/{ROUTER_DIR}/"
    compare, expected = (
        (raw.casefold(), prefix.casefold()) if ctx.case_insensitive else (raw, prefix)
    )
    if compare.startswith(expected):
        relative = raw[len(prefix) :]
    elif raw.startswith(f".cache/{ROUTER_DIR}/"):
        relative = raw.removeprefix(f".cache/{ROUTER_DIR}/")
    else:
        raise ManifestError("deploy manifest must be a JSON path under .cache/sync-router")
    parts = relative.split("/")
    if (
        not relative.endswith(".json")
        or any(part in {"", ".", ".."} for part in parts)
        or windows_name_problem(relative)
    ):
        raise ManifestError("deploy manifest must be a JSON path under .cache/sync-router")
    folder = ctx.repo / ".cache" / ROUTER_DIR
    try:
        component = ctx.repo
        for name in (".cache", ROUTER_DIR, *parts):
            component = component / name
            if component.is_symlink() or component.is_junction():
                raise ManifestError("deploy manifest must stay inside canonical .cache/sync-router")
        anchor = ctx.repo.resolve() / ".cache" / ROUTER_DIR
        path = folder.joinpath(*parts).resolve()
        if folder.resolve() != anchor or not path.is_relative_to(anchor):
            raise ManifestError("deploy manifest must stay inside canonical .cache/sync-router")
    except OSError as exc:
        raise ManifestError("deploy manifest path could not be verified") from exc
    return path


def load_manifest(ctx: Context, selected: str | None = None) -> Manifest | None:
    """The manifest, or None when the file does not exist; an invalid file raises ManifestError."""
    path = selected_manifest_file(ctx, selected)
    if not path.is_file():
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ManifestError(f"{path.name}: {type(exc).__name__}") from exc
    return parse_manifest(document, ctx.repo)


def quote_argv(argv: Sequence[str]) -> str:
    """A remote command line: every element shell-quoted, never a raw string."""
    return " ".join(shlex.quote(item) for item in argv)


def identity_path(manifest: Manifest, home: Path) -> Path:
    """The SSH key, ``~`` expanded against ``home``."""
    raw = manifest.identity
    if raw.startswith("~/"):
        return home.joinpath(*raw[2:].split("/"))
    return Path(raw)


def openssh_tool(ctx: Context, name: str) -> str:
    """``ssh`` or ``scp`` to run: on Windows the System32 OpenSSH build when it exists."""
    if not ctx.windows:
        return name
    for variable in SYSTEM_ROOT_NAMES:
        root = ctx.env.get(variable)
        if root:
            candidate = Path(root).joinpath(*WINDOWS_OPENSSH_DIR, f"{name}.exe")
            if candidate.is_file():
                return str(candidate)
    return name


def ssh_argv(manifest: Manifest, home: Path, command: str, tool: str = "ssh") -> list[str]:
    """``ssh`` with the key, the port and the batch options; ``--`` ends the options."""
    key = str(identity_path(manifest, home))
    return [tool, "-i", key, "-p", str(manifest.port), *SSH_OPTIONS, "--", manifest.host, command]


def scp_argv(
    manifest: Manifest, home: Path, source_name: str, destination: str, tool: str = "scp"
) -> list[str]:
    """``scp`` of ``./<name>``, run in the file's directory: a drive letter is never a host."""
    key = str(identity_path(manifest, home))
    return [
        tool,
        "-i",
        key,
        "-P",
        str(manifest.port),
        *SSH_OPTIONS,
        "--",
        f"./{source_name}",
        f"{manifest.host}:{destination}",
    ]


def inventory_command(roots: Sequence[str]) -> str:
    """The one remote command of the inventory: paths and sha256 of small text files."""
    prune = " -o ".join(f"-name {shlex.quote(name)}" for name in INVENTORY_PRUNE)
    names = " -o ".join(f"-name {shlex.quote(name)}" for name in INVENTORY_NAMES)
    quoted = " ".join(shlex.quote(root) for root in roots)
    return (
        f"find {quoted} -xdev \\( {prune} \\) -prune -o -type f \\( {names} \\)"
        f" -size {INVENTORY_MAX_SIZE} -print0 | xargs -0 -r sha256sum"
    )


def parse_sha256sum(text: str) -> dict[str, str]:
    """``{path: sha256}`` from sha256sum output (escaped names unescaped)."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        escaped = line.startswith("\\")
        body = line[1:] if escaped else line
        digest, _, path = body.partition("  ")
        if len(digest) != SHA256_HEX or not path:
            continue
        if escaped:
            path = path.replace("\\n", "\n").replace("\\\\", "\\")
        found[path] = digest
    return found


def router_call(ctx: Context, manifest: Manifest, command: str) -> Done:
    """One ssh call to the router; a missing key answers like an unreachable router."""
    if not identity_path(manifest, ctx.home).is_file():
        return Done(MISSING_TOOL_CODE, b"", b"identity file missing")
    argv = ssh_argv(manifest, ctx.home, command, openssh_tool(ctx, "ssh"))
    return ctx.runner(argv, env=ctx.env, timeout=SSH_TIMEOUT_S)


def local_sha256(path: Path) -> str | None:
    """The sha256 of a local file, or None when it cannot be read."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def router_inventory(ctx: Context, manifest: Manifest, *, write: bool) -> RouterStatus:
    """Read the router's inventory; with ``write`` store it as router/inventory.json."""
    done = router_call(ctx, manifest, inventory_command(manifest.roots))
    if done.code in NOT_CONNECTED_CODES:
        return RouterStatus(reachable=False, detail=done.detail())
    files = parse_sha256sum(done.text())
    if write:
        target = ctx.repo / ".cache" / ROUTER_DIR / "inventory.json"
        document = json_bytes({"format": FORMAT, "host": manifest.host, "files": files})
        if not target.is_file() or target.read_bytes() != document:
            write_atomic(target, document, executable=None, windows=ctx.windows)
    drift = sum(
        1
        for entry in manifest.entries
        if local_sha256(io_path(src_path(ctx.repo, entry.src), windows=ctx.windows))
        != files.get(entry.dst)
    )
    partial = "" if done.ok else f", partial (exit {done.code})"
    return RouterStatus(reachable=True, detail=f"{len(files)} files{partial}", drift=drift)


def router_step(ctx: Context, *, write: bool) -> RouterStatus:
    """Step 6: the inventory where the manifest exists and the router answers."""
    try:
        manifest = load_manifest(ctx)
    except ManifestError as exc:
        return RouterStatus(reachable=False, detail=f"manifest refused: {exc}")
    if manifest is None:
        return RouterStatus()
    return router_inventory(ctx, manifest, write=write)


# --- deploy ---------------------------------------------------------------------------------------
@dataclass(slots=True)
class DeployPlan:
    """The entries to deploy and what was refused on the way."""

    changed: list[Entry] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)


def remote_hashes(ctx: Context, manifest: Manifest, entries: Sequence[Entry]) -> dict[str, str]:
    """The router's sha256 of every dst, in one ssh call; raises SyncError when unreachable."""
    if not entries:
        return {}
    command = f"sha256sum -- {quote_argv([entry.dst for entry in entries])} 2>/dev/null; true"
    done = router_call(ctx, manifest, command)
    if not done.ok:
        raise SyncError(f"router not reachable: {done.detail()}")
    return parse_sha256sum(done.text())


def run_tests(ctx: Context, entries: Sequence[Entry]) -> dict[TestSpec, str]:
    """Each distinct test once, locally; the failing ones with a reason."""
    failed: dict[TestSpec, str] = {}
    specs = [entry.test for entry in entries if entry.test is not None]
    for spec in dict.fromkeys(specs):
        argv = [sys.executable if item == PYTHON_PLACEHOLDER else item for item in spec.argv]
        cwd = process_cwd(src_path(ctx.repo, spec.cwd), windows=ctx.windows)
        done = ctx.runner(argv, cwd=cwd, env=ctx.env, timeout=TEST_TIMEOUT_S)
        if not done.ok:
            failed[spec] = f"test failed: {done.detail()}"
    return failed


def deploy_plan(ctx: Context, manifest: Manifest, only: Sequence[str]) -> DeployPlan:
    """The changed entries whose test passed; everything else refused with a reason."""
    plan = DeployPlan(refused=list(manifest.refused))
    wanted = [entry for entry in manifest.entries if not only or entry.name in only]
    plan.refused += [
        f"{name}: no such entry" for name in only if name not in {e.name for e in manifest.entries}
    ]
    local: dict[str, str] = {}
    for entry in wanted:
        digest = local_sha256(io_path(src_path(ctx.repo, entry.src), windows=ctx.windows))
        if digest is None:
            plan.refused.append(f"{entry.name}: src {entry.src} cannot be read")
        else:
            local[entry.name] = digest
    present = [entry for entry in wanted if entry.name in local]
    remote = remote_hashes(ctx, manifest, present)
    changed = [entry for entry in present if remote.get(entry.dst) != local[entry.name]]
    failed = run_tests(ctx, changed)
    for entry in changed:
        if entry.test is not None and entry.test in failed:
            plan.refused.append(f"{entry.name}: {failed[entry.test]}")
        else:
            plan.changed.append(entry)
    return plan


def install_command(entry: Entry) -> str:
    """Keep the previous file as .sync-prev, move the new one in place, set its mode."""
    dst, new, prev = (shlex.quote(entry.dst + suffix) for suffix in ("", ".sync-new", ".sync-prev"))
    keep = f"rm -f {prev} && if [ -e {dst} ]; then cp -p {dst} {prev}; fi"
    return f"{keep} && mv {new} {dst} && chmod {shlex.quote(entry.mode)} {dst}"


def rollback_command(entry: Entry) -> str:
    """Put the previous file back, or remove the new one when there was none."""
    dst, prev = shlex.quote(entry.dst), shlex.quote(entry.dst + ".sync-prev")
    return f"if [ -e {prev} ]; then mv {prev} {dst}; else rm -f {dst}; fi"


def deploy_entry(ctx: Context, manifest: Manifest, entry: Entry) -> tuple[bool, str]:
    """Copy, install, check (``after``, with rollback on failure), restart; ok and a line."""
    source = io_path(src_path(ctx.repo, entry.src), windows=ctx.windows)
    copy = ctx.runner(
        scp_argv(
            manifest, ctx.home, source.name, entry.dst + ".sync-new", openssh_tool(ctx, "scp")
        ),
        cwd=process_cwd(source.parent, windows=ctx.windows),
        env=ctx.env,
        timeout=SSH_TIMEOUT_S,
    )
    if not copy.ok:
        return False, f"{entry.name}: copy failed: {copy.detail()}"
    installed = router_call(ctx, manifest, install_command(entry))
    if not installed.ok:
        return False, f"{entry.name}: install failed: {installed.detail()}"
    if entry.after is not None:
        checked = router_call(ctx, manifest, quote_argv(entry.after))
        if not checked.ok:
            rolled = router_call(ctx, manifest, rollback_command(entry))
            state = "rolled back" if rolled.ok else f"ROLLBACK FAILED: {rolled.detail()}"
            return False, f"{entry.name}: check failed ({checked.detail()}); {state}"
    if entry.restart is not None:
        restarted = router_call(ctx, manifest, quote_argv(entry.restart))
        if not restarted.ok:
            return False, f"{entry.name}: deployed, restart failed: {restarted.detail()}"
    return True, f"{entry.name}: deployed to {entry.dst}"


Confirm = Callable[[str], bool]


def ask_terminal(question: str) -> bool:
    """Ask on a terminal; no terminal means no."""
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    return input(f"{question} [y/N] ").strip().lower() in {"y", "yes"}


@dataclass(frozen=True, slots=True)
class DeployOptions:
    """The deploy command line."""

    yes: bool = False
    dry_run: bool = False
    only: tuple[str, ...] = ()
    manifest: str | None = None


def deploy(ctx: Context, options: DeployOptions, confirm: Confirm) -> tuple[int, list[str]]:
    """The deploy command (inside the lock): plan, confirm, deploy each entry, then sync."""
    manifest = load_manifest(ctx, options.manifest)
    if manifest is None:
        return EXIT_FAILED, [
            f"deploy: no manifest at {selected_manifest_file(ctx, options.manifest)}"
        ]
    plan = deploy_plan(ctx, manifest, options.only)
    lines = [f"refused: {reason}" for reason in plan.refused]
    lines += [
        f"plan: {entry.src} -> {manifest.host}:{entry.dst} ({entry.mode})" for entry in plan.changed
    ]
    if not plan.changed:
        return (EXIT_FAILED if plan.refused else EXIT_OK), [*lines, "deploy: nothing to deploy"]
    if options.dry_run:
        return EXIT_OK, [*lines, "deploy: dry run, nothing changed"]
    question = f"Deploy {len(plan.changed)} file(s) to {manifest.host}?"
    if not options.yes and not confirm(question):
        return EXIT_FAILED, [*lines, "deploy: not confirmed, nothing changed"]
    results = deploy_entries(ctx, manifest, plan.changed)
    failed = not all(ok for ok, _ in results) or bool(plan.refused)
    report = run_sync(ctx)
    code = EXIT_FAILED if failed or report.failures else EXIT_OK
    return code, [*lines, *(line for _, line in results), *report.lines()]


def deploy_entries(
    ctx: Context, manifest: Manifest, entries: Sequence[Entry]
) -> list[tuple[bool, str]]:
    """Deploy the entries in order; the first failure stops the run (a failed check or rollback
    may have left the router broken, and the next file must not land on top of that)."""
    results: list[tuple[bool, str]] = []
    for position, entry in enumerate(entries):
        ok, line = deploy_entry(ctx, manifest, entry)
        results.append((ok, line))
        if not ok:
            results += [(False, f"{rest.name}: not attempted") for rest in entries[position + 1 :]]
            break
    return results


# --- commands -------------------------------------------------------------------------------------
def run_sync(ctx: Context) -> Report:
    """One full sync (the caller holds the lock)."""
    report = Report(ctx.machine)
    fetch_all(ctx)
    remote = read_remote(ctx)
    report.branch = current_branch(ctx.git)
    try:
        report.busy = busy_reason(ctx.git, ctx.git_dir)
    except WorktreePrivacyError as exc:
        report.busy = "privacy UNQUALIFIED"
        report.wip_complete = False
        report.dirty = None
        report.failures.append(f"integration: {exc}")
    if ctx.budget is not None and ctx.budget.is_set():
        report.notes.append("the hook's time budget is used up: integration skipped")
    elif report.branch and not report.busy:
        branch = report.branch
        _step(
            report,
            "integrate",
            lambda: integrate(
                ctx, branch, integration_targets(ctx, branch, remote, report.notes), report
            ),
        )
    report.head = ctx.git.rev("HEAD") or ""
    _step(report, "publish", lambda: publish(ctx, report))
    ensure_manifest(ctx, remote, load_base(ctx))
    if ctx.budget is None:
        report.router = router_step(ctx, write=True)
    else:
        report.router = RouterStatus(detail=ROUTER_NOT_CHECKED)
    _step(report, "state", lambda: sync_state(ctx, report))
    return report


def _step(report: Report, name: str, action: Callable[[], None]) -> None:
    try:
        action()
    except SyncError as exc:
        report.failures.append(f"{name}: {exc}")


def status_lines(ctx: Context) -> list[str]:
    """What sync would do: ahead/behind, state differences, router drift. Changes nothing."""
    fetch_all(ctx)
    branch = current_branch(ctx.git)
    lines = [f"status {ctx.machine}: {branch or 'detached HEAD'}"]
    for name in dict.fromkeys([branch, "main"]):
        ref = f"refs/remotes/{ORIGIN}/{name}"
        if name and ctx.git.rev(ref) is not None:
            ahead, behind = ctx.git.line(
                "rev-list", "--left-right", "--count", f"HEAD...{ref}"
            ).split()
            lines.append(f"code: ahead {ahead}, behind {behind} of {ORIGIN}/{name}")
    busy = busy_reason(ctx.git, ctx.git_dir)
    if busy:
        lines.append(f"code: busy ({busy}), sync would not integrate")
    scan = scan_state(ctx, load_base(ctx), store=False)
    ups = [
        item.path
        for item in scan.plan.items
        if item.act in {Act.UP, Act.DROP, Act.RESURRECT, Act.CONFLICT, Act.ASIDE}
    ]
    downs = [item.path for item in scan.plan.items if item.act in {Act.DOWN, Act.TRASH, Act.DIVERT}]
    conflicts = [
        item.path for item in scan.plan.items if item.act in {Act.CONFLICT, Act.ASIDE, Act.DIVERT}
    ]
    counts = f"up {len(ups)}, down {len(downs)}, conflicts {len(conflicts)}"
    lines.append(f"state: {counts}, skipped {len(scan.local.skipped)}")
    lines += [f"  up: {path}" for path in ups[:REPORT_DETAIL_LINES]]
    lines += [f"  down: {path}" for path in downs[:REPORT_DETAIL_LINES]]
    router = router_step(ctx, write=False)
    lines.append(Report(ctx.machine, router=router).router_line())
    return lines


def hook_lines(ctx: Context, phase: str, *, break_lock: bool) -> list[str]:
    """The hook's output: a trimmed report, at most HOOK_MAX_LINES lines.

    The hook runs within a time budget (HOOK_BUDGET_S, see BudgetRunner) and leaves the router
    to ``sync`` and ``watch``: an AI session waits for it.
    """
    spent = threading.Event()
    timer = threading.Timer(HOOK_BUDGET_S, spent.set)
    timer.daemon = True
    timer.start()
    # Git Credential Manager would open a login window that nobody answers in a hook.
    env = {**ctx.env, "GCM_INTERACTIVE": "never"}
    ctx = dataclasses.replace(ctx, runner=BudgetRunner(ctx.runner, spent), budget=spent, env=env)
    try:
        with held_lock(ctx, HOOK_LOCK_WAIT_S, break_lock=break_lock):
            report = run_sync(ctx)
    except LockBusyError:
        lines = ["sync: daemon busy, skipped"]
    except SyncError as exc:
        lines = [f"sync: failed: {exc}"]
    else:
        lines = report.lines()
    finally:
        timer.cancel()
    limit = HOOK_MAX_LINES - (1 if phase == "start" else 0)
    lines = lines[:limit]
    if phase == "start":
        lines.append(HOOK_REMINDER)
    return lines


class WatchLog:
    """Lines to stdout and to watch.log, rotated at LOG_ROTATE_BYTES, LOG_KEEP old files kept."""

    def __init__(self, path: Path) -> None:
        """Log to ``path``."""
        self.path = path

    def rotate(self) -> None:
        """Shift watch.log -> .1 -> .2 when it is too big."""
        with contextlib.suppress(OSError):
            if self.path.stat().st_size < LOG_ROTATE_BYTES:
                return
            for number in range(LOG_KEEP, 0, -1):
                older = self.path.with_name(f"{self.path.name}.{number}")
                newer = (
                    self.path
                    if number == 1
                    else self.path.with_name(f"{self.path.name}.{number - 1}")
                )
                if newer.exists():
                    newer.replace(older)

    def write(self, line: str) -> None:
        """One line to both places; a failing log file never stops the loop."""
        emit(line)
        self.rotate()
        with contextlib.suppress(OSError), self.path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def watch(
    ctx: Context, interval: float, stop: threading.Event, max_rounds: int | None = None
) -> int:
    """Loop: sync, deploy --yes when auto_deploy, wait. Errors are logged; the loop goes on."""
    log = WatchLog(ctx.state_dir / WATCH_LOG)
    rounds = 0
    while not stop.is_set():
        rounds += 1
        try:
            with held_lock(ctx, LOCK_WAIT_S):
                lines = run_sync(ctx).lines()
                manifest = load_manifest(ctx)
                if manifest is not None and manifest.auto_deploy:
                    lines += deploy(ctx, DeployOptions(yes=True), ask_terminal)[1]
        except Exception as exc:  # noqa: BLE001 - the daemon logs every failure and goes on
            lines = [f"error: {type(exc).__name__}: {scrub(str(exc))[:DETAIL_CHARS]}"]
        for line in lines:
            log.write(f"[round {rounds}] {line}")
        if max_rounds is not None and rounds >= max_rounds:
            break
        stop.wait(interval)
    return EXIT_OK


def windows_quote(value: str) -> str:
    """A double-quoted argument of the task's command line (a trailing backslash is defused)."""
    if '"' in value:
        raise UsageError(f"a path with a double quote cannot be scheduled: {value}")
    if value.endswith("\\"):
        value += "."
    return f'"{value}"'


def task_parts(ctx: Context, python: Path) -> tuple[str, str]:
    """The scheduled program (pythonw.exe beside ``python``, else ``python``) and its arguments:
    ``-I "<script in the repo>" watch --repo "<repo>"``."""
    pythonw = python.with_name("pythonw.exe")
    executable = pythonw if pythonw.exists() else python
    script = ctx.repo / "scripts" / "sync_state.py"
    arguments = f"-I {windows_quote(str(script))} watch --repo {windows_quote(str(ctx.repo))}"
    return str(executable), arguments


def task_command(ctx: Context, python: Path) -> str:
    """The whole command line (the Startup folder entry runs it)."""
    executable, arguments = task_parts(ctx, python)
    return f"{windows_quote(executable)} {arguments}"


def task_xml(ctx: Context, python: Path) -> str:
    """The Task Scheduler definition. Unlike ``schtasks /Create /SC ONLOGON`` it keeps running on
    battery (the default stops a task when a laptop leaves the charger), has no time limit, and
    is restarted a minute after it ends with an error."""
    executable, arguments = task_parts(ctx, python)
    domain, user = ctx.env.get("USERDOMAIN", ""), ctx.env.get("USERNAME", "")
    account = html.escape(f"{domain}\\{user}" if domain else user)
    return TASK_XML.format(
        account=account, command=html.escape(executable), arguments=html.escape(arguments)
    )


def startup_file(ctx: Context) -> Path:
    """The per-user Startup folder entry, the fallback when Task Scheduler refuses the task
    (creating a logon task usually needs an elevated prompt; this needs no rights at all)."""
    appdata = ctx.env.get("APPDATA") or str(ctx.home / "AppData" / "Roaming")
    return Path(appdata).joinpath(*STARTUP_DIR_PARTS, STARTUP_FILE)


def _install_startup(ctx: Context, command: str, refusal: str) -> tuple[int, list[str]]:
    """Write the Startup entry and start the loop now through it."""
    entry = startup_file(ctx)
    try:
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.write_bytes(f'@echo off\r\nstart "" {command}\r\n'.encode())
    except OSError as exc:
        return EXIT_FAILED, [
            f"install-task: schtasks /Create failed: {refusal}",
            f"install-task: the Startup folder entry could not be written either ({exc})",
        ]
    started = ctx.runner(["cmd", "/c", str(entry)], env=ctx.env)
    return (EXIT_OK if started.ok else EXIT_FAILED), [
        f"install-task: Task Scheduler refused ({refusal}); using the Startup folder instead",
        f"install-task: {entry} runs {command} at every logon",
        f"install-task: start: {started.detail()}",
    ]


def install_task(ctx: Context, *, remove: bool) -> tuple[int, list[str]]:
    """Create (or delete) the logon task of the current user and start it; when Task Scheduler
    refuses (no elevated rights), a Startup folder entry does the same."""
    if not ctx.windows:
        return EXIT_USAGE, [
            "install-task works on Windows only. Elsewhere run the loop yourself, for example",
            f"  python3 -I {ctx.repo / 'scripts' / 'sync_state.py'} watch --repo {ctx.repo}",
            "from a systemd user service, cron @reboot or a terminal multiplexer.",
        ]
    if remove:
        ctx.runner(["schtasks", "/End", "/TN", TASK_NAME], env=ctx.env)
        done = ctx.runner(["schtasks", "/Delete", "/F", "/TN", TASK_NAME], env=ctx.env)
        entry = startup_file(ctx)
        removed = entry.exists()
        entry.unlink(missing_ok=True)
        lines = [f"uninstall-task: {done.detail()}"]
        if removed:
            lines.append(f"uninstall-task: removed {entry} (a running loop ends at logoff)")
        return (EXIT_OK if done.ok or removed else EXIT_FAILED), lines
    if not (ctx.repo / "scripts" / "sync_state.py").is_file():
        return EXIT_FAILED, [
            "install-task: scripts/sync_state.py is not in this tree yet (the code was not",
            "integrated: see the sync report); run sync again once it is, then install-task.",
        ]
    command = task_command(ctx, Path(sys.executable))
    definition = ctx.state_dir / TASK_XML_FILE
    ctx.state_dir.mkdir(parents=True, exist_ok=True)
    # Task Scheduler reads the definition as UTF-16 (the encoding its own export writes); the
    # bytes are encoded here, so no text file is opened in a non-UTF-8 encoding (rule ENC-3).
    definition.write_bytes(task_xml(ctx, Path(sys.executable)).encode("utf-16"))
    create = ["schtasks", "/Create", "/F", "/TN", TASK_NAME, "/XML", str(definition)]
    done = ctx.runner(create, env=ctx.env)
    if not done.ok:
        return _install_startup(ctx, command, done.detail())
    started = ctx.runner(["schtasks", "/Run", "/TN", TASK_NAME], env=ctx.env)
    return (EXIT_OK if started.ok else EXIT_FAILED), [
        f"install-task: {TASK_NAME!r} runs {command}",
        f"install-task: start: {started.detail()}",
    ]


# --- the command line -----------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    """The command line; the common options are accepted after every subcommand."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--repo", type=Path, default=None, help="the repository (default: the current one)"
    )
    common.add_argument("--break-lock", action="store_true", help="remove the sync lock first")
    common.add_argument(
        "--allow-deletions",
        action="store_true",
        help=f"propagate more than {MAX_LOCAL_DELETIONS} local deletions",
    )
    common.add_argument(
        "--retire",
        action="append",
        default=[],
        metavar="PATTERN",
        help="propagate the local deletions of state paths matching this fnmatch pattern"
        " (e.g. 'cache/a/*/source/*') past the mass-deletion guard; other deletions stay guarded",
    )
    parser = argparse.ArgumentParser(
        prog="sync_state.py",
        description="Sync the project between the laptop, GitHub and the router.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sync", aliases=["pull", "push"], parents=[common], help="sync once")
    commands.add_parser("status", parents=[common], help="what sync would do (read-only)")
    hook = commands.add_parser(
        "hook", parents=[common], help="sync for a Claude Code hook (always exit 0)"
    )
    hook.add_argument("phase", choices=["start", "stop"])
    deploy_parser = commands.add_parser(
        "deploy", parents=[common], help="deploy changed router files"
    )
    deploy_parser.add_argument("--yes", action="store_true")
    deploy_parser.add_argument("--dry-run", action="store_true")
    deploy_parser.add_argument("--only", nargs="+", default=[], metavar="NAME")
    deploy_parser.add_argument(
        "--manifest", help="deploy JSON under the canonical repository's .cache/sync-router"
    )
    router = commands.add_parser("router", parents=[common], help="router commands")
    router.add_argument("action", choices=["inventory"])
    watch_parser = commands.add_parser("watch", parents=[common], help="sync in a loop")
    watch_parser.add_argument("--interval", type=float, default=WATCH_INTERVAL_S)
    commands.add_parser("install-task", parents=[common], help="Windows: start watch at logon")
    commands.add_parser("uninstall-task", parents=[common], help="Windows: remove the task")
    return parser


@dataclass(frozen=True, slots=True)
class Host:
    """What main() takes from its surroundings (the tests replace every part)."""

    runner: Runner = run_process
    environ: Mapping[str, str] = field(default_factory=lambda: dict(os.environ))
    home: Path = field(default_factory=Path.home)
    system: str = field(default_factory=platform.system)
    confirm: Confirm = ask_terminal
    stop: threading.Event = field(default_factory=threading.Event)
    max_rounds: int | None = None


def dispatch(args: argparse.Namespace, host: Host) -> tuple[int, list[str]]:
    """Run one parsed command; returns the exit status and the lines to print."""
    read_only = args.command == "status"
    ctx = make_context(
        args.repo,
        runner=host.runner,
        environ=host.environ,
        home=host.home,
        system=host.system,
        create=not read_only,
        allow_deletions=args.allow_deletions,
    )
    ctx = dataclasses.replace(ctx, retire=tuple(args.retire))
    if args.command in {"install-task", "uninstall-task"}:
        return install_task(ctx, remove=args.command == "uninstall-task")
    if args.command == "hook":
        return EXIT_OK, hook_lines(ctx, args.phase, break_lock=args.break_lock)
    if args.command == "watch":
        return watch(ctx, args.interval, host.stop, host.max_rounds), []
    with held_lock(ctx, LOCK_WAIT_S, break_lock=args.break_lock):
        return locked_command(ctx, args, host)


def locked_command(ctx: Context, args: argparse.Namespace, host: Host) -> tuple[int, list[str]]:
    """The commands that run inside the lock: status, deploy, router inventory, sync."""
    if args.command == "status":
        return EXIT_OK, status_lines(ctx)
    if args.command == "deploy":
        return deploy(
            ctx,
            DeployOptions(args.yes, args.dry_run, tuple(args.only), args.manifest),
            host.confirm,
        )
    if args.command == "router":
        router = router_step(ctx, write=True)
        line = Report(ctx.machine, router=router).router_line()
        return (EXIT_OK if router.reachable else EXIT_FAILED), [line]
    report = run_sync(ctx)
    return (EXIT_FAILED if report.failures else EXIT_OK), report.lines()


def main(argv: Sequence[str] | None = None, host: Host | None = None) -> int:
    """Entry point; ``hook`` always returns 0, whatever happens."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    hook = bool(arguments) and arguments[0] == "hook"
    try:
        args = build_parser().parse_args(arguments)
    except SystemExit as exc:
        return EXIT_OK if hook else (exc.code if isinstance(exc.code, int) else EXIT_USAGE)
    try:
        code, lines = dispatch(args, host or Host())
    except KeyboardInterrupt:
        return EXIT_OK
    except (SyncError, ManifestError, UsageError) as exc:
        code = EXIT_USAGE if isinstance(exc, UsageError) else EXIT_FAILED
        lines = [f"sync: {exc}"]
        if hook:
            code, lines = EXIT_OK, [f"sync: failed: {exc}"]
    except Exception as exc:
        if not hook:
            raise
        code, lines = (
            EXIT_OK,
            [f"sync: failed: {type(exc).__name__}: {scrub(str(exc))[:DETAIL_CHARS]}"],
        )
    for line in lines[:HOOK_MAX_LINES] if hook else lines:
        emit(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
