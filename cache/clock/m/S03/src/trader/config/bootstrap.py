"""``bootstrap.toml``: the only configuration file (paths, dashboard port, IPC kind, release).

Owner document: DEPLOYMENT_DESKTOP.md section 6 and DP-05 ("read-only ``bootstrap.toml`` plus
    versioned, class-tagged rows in ``core.db``; no ``settings.yaml``"), GLOSSARY.md D-30,
    research/runtime.md 9.2 (database location), SECURITY.md SC-D11 (1) (loopback only).
Filled in: Phase 1 (AR-P-01, Step 1b). The installer writes the file in Phase 20; this module
    reads it. Marking it read-only and checking its ACL are installer and preflight duties.

Parser decision (the "YAML decision"): there is no YAML parser. The documents choose TOML for the
one file and JSON for stored values; PyYAML is listed as excluded (DEPLOYMENT_DESKTOP.md
section 2) and is not installed or locked. TOML has no implicit typing of ``NO`` or ``13:00``:
``NO`` outside quotes is a syntax error, ``"13:00"`` is the string it looks like, and an unquoted
``13:00:00`` is a TOML time value that this module refuses instead of converting.

Read rules: UTF-8 only, decoded and opened with an explicit encoding (the Windows default here is
cp1256); a byte-order mark is accepted because Windows editors write one; the file is bounded in
size and in nesting depth; every string AND every key name is scanned for secret patterns (a name
that looks like a secret is never echoed); unknown tables and keys are refused; the validation is
strict (no coercion); all problems are collected and raised together.

Path rules are text rules: this module never touches the file system, so it cannot see junctions,
symbolic links, ``subst`` drives or a OneDrive folder redirected under another name. Those need the
file system and belong to the Phase 20 preflight, which compares canonical paths
(``GetFinalPathNameByHandle``) and reads ``netsh int ipv4 show excludedportrange``; this module
supplies the pure half of the port check (``parse_excluded_port_ranges``,
``refuse_excluded_port``) so that the preflight stays a thin reader.
"""

import json
import math
import re
import tomllib
from collections.abc import Iterable
from pathlib import Path, PureWindowsPath
from typing import Annotated, Final

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError

from trader.config.errors import ConfigError, ConfigIssue, IssueKind, single_issue
from trader.config.registry import pydantic_issues
from trader.config.secret_scan import MAX_TREE_DEPTH, looks_like_secret
from trader.config.vocab import IpcKind

_FILE: Final = "<bootstrap>"
_NETSH: Final = "<netsh>"

# The file holds a handful of short lines; 64 KiB is far above any installer output and bounds
# what a hostile or corrupt file can make the parser do. No document id fixes it: accepted
# engineering bound EB-02 (docs/evidence/step-1b/config-deferred-keys-and-bounds.md).
MAX_BOOTSTRAP_BYTES: Final = 65_536

# Dashboard port: a registered "user" port (RFC 6335 section 6: 1024-49151). The app installs per
# user without administrator rights (DP-01), so a port below 1024 (system ports) is refused; the
# range 49152-65535 is the dynamic (ephemeral) range on Windows (the OS hands those ports to
# outgoing connections and Hyper-V/WinNAT reserve blocks in it), so a fixed dashboard port must not
# sit there. 0 means "any port" and cannot be bookmarked by `ctl open`.
DASHBOARD_PORT_MIN: Final = 1024
DASHBOARD_PORT_MAX: Final = 49_151
# A TCP port is a 16-bit field (RFC 9293 section 3.1); the bound for rows read from netsh.
TCP_PORT_MAX: Final = 65_535

# Windows MAX_PATH is 260 and LongPathsEnabled is 0 on this PC (docs/evidence/step-1b/
# environment.md). The longest file the Store puts in a directory is "market.db-shm" (13 chars)
# behind a separator; the margin below also covers log and backup file names. The 40 is accepted
# engineering bound EB-10 (docs/evidence/step-1b/config-deferred-keys-and-bounds.md).
WINDOWS_MAX_PATH: Final = 260
LONGEST_FILE_NAME_CHARS: Final = 40
MAX_DIRECTORY_CHARS: Final = WINDOWS_MAX_PATH - LONGEST_FILE_NAME_CHARS - 1

# Release pointer: a version label, never a path (the layout is releases\<version>\). The length
# bound {0,63} (64 characters in all) is accepted engineering bound EB-05.
RELEASE_RE: Final = r"^[0-9A-Za-z][0-9A-Za-z._+-]{0,63}$"

_DRIVE_RE: Final = re.compile(r"[A-Za-z]:")  # ASCII letter and colon: "C:"
_ILLEGAL_PART_CHARS: Final = frozenset('<>:"|?*')

# Win32 "Naming Files, Paths, and Namespaces": CON, PRN, AUX, NUL, COM0 to COM9 and LPT0 to LPT9
# (also with a superscript one, two or three as the digit), plus CONIN$ and CONOUT$ (also what
# `ntpath.isreserved` of the standard library refuses). A name is reserved with any extension
# ("NUL.txt") and with trailing spaces before the extension ("NUL .txt"). Refused conservatively:
# on this PC some of them open as ordinary files behind a directory prefix, but a version of
# Windows or a tool that treats them as devices must not be able to redirect a database path.
_DEVICE_DIGITS: Final = "0123456789¹²³"
_RESERVED_DEVICE_NAMES: Final = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        "conin$",
        "conout$",
        *(f"com{digit}" for digit in _DEVICE_DIGITS),
        *(f"lpt{digit}" for digit in _DEVICE_DIGITS),
    }
)
# An 8.3 short-name alias ("PROGRA~1", "NSDAA~1", "DOCUME~1.TXT"): up to six characters, a tilde
# and a number, an optional extension of up to three characters. An alias and the long name
# address the same directory, so the text comparison of the four directories cannot see the overlap
# between them; the installer writes long names (DP section 9), so aliases are refused.
_SHORT_NAME: Final = re.compile(r"^[^~]{1,6}~[0-9]+(?:\.[^.]{0,3})?$")
_EXTENDED_PREFIX: Final = "\\\\?\\"

# Folders whose content a sync client uploads, recalls or locks, or that the user's shell folders
# redirect into one. Exact names first, then brand prefixes ("Dropbox (Personal)", "iCloudDrive",
# "Google Drive (name)"). A heuristic over path text: the Phase 20 preflight checks the file system
# attributes (reparse points, cloud-file flags) that this module cannot see.
_SYNC_FOLDER_NAMES: Final = frozenset(
    {
        "documents",
        "desktop",
        "my drive",
        "shared drives",
        "box",
        "box sync",
        "mega",
        "megasync",
    }
)
_SYNC_FOLDER_PREFIXES: Final = (
    "onedrive",
    "dropbox",
    "google drive",
    "icloud",
    "nextcloud",
    "owncloud",
    "pcloud",
)
_UNC_UNCS: Final = ("unc\\", "unc/")
_CONTROL_LIMIT: Final = 32  # characters below this code point are control characters


def check_directory(text: str) -> str:
    """Accept an absolute local Windows directory in expanded form; refuse everything else."""
    if text != text.strip() or not text:
        raise ValueError("empty, or padded with whitespace")
    if any(ord(char) < _CONTROL_LIMIT for char in text):
        raise ValueError("contains a control character")
    if "%" in text:
        raise ValueError(
            "contains an unexpanded environment variable; the installer writes full paths"
        )
    if len(text) > MAX_DIRECTORY_CHARS:
        raise ValueError("too long for a path without long-path support")
    body = text.removeprefix(_EXTENDED_PREFIX)
    if body.startswith(("\\\\", "//")) or body.lower().startswith(_UNC_UNCS):
        raise ValueError(
            "network (UNC) and device paths are refused: SQLite WAL needs a local disk"
        )
    path = PureWindowsPath(body)
    if _DRIVE_RE.fullmatch(path.drive) is None:
        raise ValueError("needs a drive letter such as C:")
    if not path.root:
        raise ValueError("a drive-relative path is not absolute")
    # pathlib drops "." segments, so the raw text is checked for them (and for "..").
    if any(raw in {".", ".."} for raw in re.split(r"[\\/]+", body)):
        raise ValueError("'.' and '..' segments are refused")
    for part in path.parts[1:]:
        _check_part(part)
    return text


def _is_reserved_device(part: str) -> bool:
    """True for a Windows device name, with or without an extension or trailing spaces."""
    return part.partition(".")[0].rstrip(" ").casefold() in _RESERVED_DEVICE_NAMES


def _check_part(part: str) -> None:
    """Refuse a path segment that Windows would rewrite, redirect or read as something else."""
    if part.endswith((" ", ".")):
        raise ValueError("a segment ends with a space or dot, which Windows silently strips")
    if _ILLEGAL_PART_CHARS & set(part):
        raise ValueError("a segment contains a character Windows does not allow in a name")
    if _SHORT_NAME.match(part):
        raise ValueError(
            "a segment looks like an 8.3 short-name alias (NAME~1); write the long name"
        )
    if _is_reserved_device(part):
        raise ValueError("a segment is a reserved device name (CON, NUL, COM1, LPT1, CONIN$, ...)")


def check_not_sync_folder(text: str) -> str:
    """Refuse a directory inside Documents, Desktop or a cloud-sync folder (DB-09)."""
    for part in PureWindowsPath(text).parts[1:]:
        lowered = part.lower()
        if lowered in _SYNC_FOLDER_NAMES or lowered.startswith(_SYNC_FOLDER_PREFIXES):
            raise ValueError(
                "this directory holds database files or locks and must live on a local, "
                "non-synchronised path, not in Documents, Desktop or a cloud folder "
                "(research/runtime.md 9.2, DB-09)"
            )
    return text


def check_release(text: str) -> str:
    """The release label becomes the directory ``releases\\<label>\\``: it is a path segment."""
    _check_part(text)
    return text


Directory = Annotated[str, Field(strict=True), AfterValidator(check_directory)]
# The directories that hold database files and the process locks: never in a sync folder.
LocalOnlyDirectory = Annotated[
    str, Field(strict=True), AfterValidator(check_directory), AfterValidator(check_not_sync_folder)
]

_SECTION = ConfigDict(strict=True, extra="forbid", frozen=True)


class PathsSection(BaseModel):
    """``[paths]``: where the application keeps its files (DP section 9). All four are required."""

    model_config = _SECTION

    data_dir: LocalOnlyDirectory  # core.db and market.db
    backups_dir: Directory
    logs_dir: Directory
    run_dir: LocalOnlyDirectory  # single-instance lock, heartbeat, launch token


class DashboardSection(BaseModel):
    """``[dashboard]``: the port of the local web UI. The host is a code constant (127.0.0.1)."""

    model_config = _SECTION

    port: Annotated[int, Field(strict=True, ge=DASHBOARD_PORT_MIN, le=DASHBOARD_PORT_MAX)]


class IpcSection(BaseModel):
    """``[ipc]``: the kind of the local control channel (SECURITY.md SC-D01)."""

    model_config = _SECTION

    kind: IpcKind


class ReleaseSection(BaseModel):
    """``[release]``: the pointer to ``releases\\<version>\\``."""

    model_config = _SECTION

    current: Annotated[str, Field(strict=True, pattern=RELEASE_RE), AfterValidator(check_release)]


class BootstrapConfig(BaseModel):
    """The validated content of ``bootstrap.toml``. Nothing else lives in the file."""

    model_config = _SECTION

    paths: PathsSection
    dashboard: DashboardSection
    ipc: IpcSection
    release: ReleaseSection

    def data_path(self) -> Path:
        """``paths.data_dir`` as a ``Path``."""
        return Path(self.paths.data_dir)


# --- cross-field rules -----------------------------------------------------------------------
_DIRECTORY_FIELDS: Final = ("data_dir", "backups_dir", "logs_dir", "run_dir")


def _comparable(text: str) -> PureWindowsPath:
    """The path as compared: the extended-length prefix is only another spelling of the path."""
    return PureWindowsPath(text.removeprefix(_EXTENDED_PREFIX))


def _cross_checks(config: BootstrapConfig) -> list[ConfigIssue]:
    """The four directories are separate siblings: none equal to or inside another."""
    issues: list[ConfigIssue] = []
    paths = {name: _comparable(getattr(config.paths, name)) for name in _DIRECTORY_FIELDS}
    names = list(paths)
    for index, first in enumerate(names):
        for second in names[index + 1 :]:
            one, two = paths[first], paths[second]
            if one == two or one.is_relative_to(two) or two.is_relative_to(one):
                issues.append(
                    ConfigIssue(
                        IssueKind.CONTRADICTION,
                        f"paths.{first}",
                        f"paths.{first} and paths.{second} overlap; "
                        "the layout keeps them as siblings (DP section 9)",
                    )
                )
    return issues


# --- the dashboard port against the ranges the OS has excluded ---------------------------------
PortRange = tuple[int, int]
# `netsh int ipv4 show excludedportrange protocol=tcp` prints a header (localised), a rule of
# dashes under the column titles, and one row "<start> <end>" per range, a "*" marking an
# administered exclusion. Only digits and the rule are read, so the locale does not matter.
_NETSH_RULE: Final = re.compile(r"^\s*-+\s+-+\s*$")
_NETSH_ROW: Final = re.compile(r"^\s*([0-9]{1,5})\s+([0-9]{1,5})\s*\*?\s*$")


def parse_excluded_port_ranges(netsh_output: str) -> tuple[PortRange, ...]:
    """Read the ranges from the output of ``netsh int ipv4 show excludedportrange protocol=tcp``.

    The preflight runs the command (this package starts no process) and passes the text here.
    Hyper-V, WinNAT and Docker reserve different blocks after each reboot, so the answer is only
    valid for the boot it was read in.

    Raises:
        ConfigError: the text is not the table (no rule of dashes), a range runs backwards, or a
            number is above the largest TCP port. Unreadable output must not read as "no ranges".
    """
    lines = netsh_output.splitlines()
    if not any(_NETSH_RULE.match(line) for line in lines):
        raise single_issue(IssueKind.PARSE, _NETSH, "not the table that netsh prints")
    ranges: list[PortRange] = []
    for line in lines:
        row = _NETSH_ROW.match(line)
        if row is None:
            continue
        start, end = int(row.group(1)), int(row.group(2))
        if start > end or end > TCP_PORT_MAX:
            raise single_issue(IssueKind.PARSE, _NETSH, "a port range is not a valid TCP range")
        ranges.append((start, end))
    return tuple(ranges)


def refuse_excluded_port(port: int, excluded: Iterable[PortRange]) -> None:
    """Refuse a dashboard port that lies inside a range the OS excluded from use.

    Raises:
        ConfigError: ``INVALID_VALUE`` on ``dashboard.port``. The message names no number.
    """
    for start, end in excluded:
        if start <= port <= end:
            raise single_issue(
                IssueKind.INVALID_VALUE,
                "dashboard.port",
                "the port lies in a range the OS has excluded (netsh excludedportrange); "
                "the installer must choose another",
            )


# --- reading ---------------------------------------------------------------------------------
_Pending = tuple[object, str, int]


def _scan_leaf(node: object, where: str, issues: list[ConfigIssue]) -> None:
    """Refuse a secret-like string and the TOML-only types."""
    if isinstance(node, str):
        if looks_like_secret(node):
            issues.append(
                ConfigIssue(
                    IssueKind.CREDENTIAL_SHAPED,
                    where,
                    "value looks like a secret; bootstrap.toml holds no secrets (DP section 6)",
                )
            )
    elif isinstance(node, bool | int):
        return
    elif isinstance(node, float):
        if not math.isfinite(node):
            issues.append(ConfigIssue(IssueKind.WRONG_TYPE, where, "nan and inf are not accepted"))
    else:
        issues.append(
            ConfigIssue(
                IssueKind.WRONG_TYPE,
                where,
                "TOML date and time values are not accepted; quote the text if a string is meant",
            )
        )


def _scan_children(
    node: dict[str, object] | list[object], where: str, depth: int, issues: list[ConfigIssue]
) -> list[_Pending]:
    """The children of a container, in document order; a secret-like key name is an issue."""
    if isinstance(node, list):
        return [(child, f"{where}[{index}]", depth + 1) for index, child in enumerate(node)]
    children: list[_Pending] = []
    for name, child in node.items():
        path = f"{where}.{name}" if where else name
        if looks_like_secret(name):
            issues.append(
                ConfigIssue(
                    IssueKind.CREDENTIAL_SHAPED,
                    path,
                    "key name looks like a secret; bootstrap.toml holds no secrets (DP section 6)",
                )
            )
        children.append((child, path, depth + 1))
    return children


def _scan_tree(tree: dict[str, object]) -> list[ConfigIssue]:
    """Walk the parsed TOML (iteratively, to a bounded depth) and return the problems found.

    Refuses TOML-only types, secret-like strings and secret-like key names anywhere in the tree,
    and containers nested deeper than any bootstrap value.
    """
    issues: list[ConfigIssue] = []
    pending: list[_Pending] = [(tree, "", 0)]
    while pending:
        node, where, depth = pending.pop()
        if not isinstance(node, dict | list):
            _scan_leaf(node, where, issues)
            continue
        if depth >= MAX_TREE_DEPTH:
            issues.append(
                ConfigIssue(IssueKind.PARSE, where, "nested more deeply than any bootstrap value")
            )
            continue
        pending.extend(reversed(_scan_children(node, where, depth, issues)))
    return issues


def parse_bootstrap(text: str) -> BootstrapConfig:
    """Parse and validate the text of a ``bootstrap.toml``.

    Raises:
        ConfigError: the text is not valid TOML, holds an unknown or mistyped key, misses a
            required key, holds a secret-like value or key name, or the directories overlap.
    """
    if len(text) > MAX_BOOTSTRAP_BYTES:
        raise single_issue(IssueKind.PARSE, _FILE, "file is larger than any installer output")
    try:
        tree = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        # tomllib names the rule and the position; it does not quote the text.
        raise single_issue(IssueKind.PARSE, _FILE, f"not valid TOML: {exc}") from exc
    except RecursionError as exc:
        raise single_issue(IssueKind.PARSE, _FILE, "not valid TOML: nested too deeply") from exc
    issues = _scan_tree(tree)
    if issues:
        raise ConfigError(issues)
    try:
        config = BootstrapConfig.model_validate_json(json.dumps(tree, allow_nan=False), strict=True)
    except ValidationError as exc:
        raise ConfigError(pydantic_issues(exc, "")) from exc
    cross = _cross_checks(config)
    if cross:
        raise ConfigError(cross)
    return config


def load_bootstrap(path: Path) -> BootstrapConfig:
    """Read ``path`` as UTF-8 and return the validated bootstrap configuration.

    Raises:
        ConfigError: ``UNREADABLE`` (missing, not a file, too large, I/O error), ``PARSE`` (not
            UTF-8 or not TOML), or any issue of ``parse_bootstrap``.
    """
    try:
        if not path.is_file():
            raise single_issue(IssueKind.UNREADABLE, _FILE, f"{path.name} is not a regular file")
        if path.stat().st_size > MAX_BOOTSTRAP_BYTES:
            raise single_issue(
                IssueKind.UNREADABLE, _FILE, f"{path.name} is larger than any installer output"
            )
        raw = path.read_bytes()
    except OSError as exc:
        raise single_issue(
            IssueKind.UNREADABLE, _FILE, f"{path.name} cannot be read ({type(exc).__name__})"
        ) from exc
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise single_issue(IssueKind.PARSE, _FILE, "not valid UTF-8") from exc
    return parse_bootstrap(text)
