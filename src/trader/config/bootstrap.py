"""``bootstrap.toml``: the only configuration file (paths, dashboard endpoint, IPC kind, release).

Owner document: DEPLOYMENT_DESKTOP.md section 6 and DP-05 ("read-only ``bootstrap.toml`` plus
    versioned, class-tagged rows in ``core.db``; no ``settings.yaml``"), GLOSSARY.md D-30,
    research/runtime.md 9.2 (database location), SECURITY.md SC-D11 (1) (legacy loopback),
    Linux plan L9 (the pinned router container address for the HTTPS portal).
Filled in: Phase 1 (AR-P-01, Step 1b). The Linux port (task L5, 2026-10-15; the user dropped
    Windows, spec/readme-answers.md "Windows dropped") replaced the Windows path and port rules by
    POSIX ones. The router image provides the file (``/etc/trader/bootstrap.toml``, deploy/router);
    this module reads it. Making it read-only is the image's duty.

Parser decision (the "YAML decision"): there is no YAML parser. The documents choose TOML for the
one file and JSON for stored values; PyYAML is listed as excluded (DEPLOYMENT_DESKTOP.md
section 2) and is not installed or locked. TOML has no implicit typing of ``NO`` or ``13:00``:
``NO`` outside quotes is a syntax error, ``"13:00"`` is the string it looks like, and an unquoted
``13:00:00`` is a TOML time value that this module refuses instead of converting.

Read rules: UTF-8 only, decoded with an explicit encoding (never the locale's: leg A of the Linux
gate runs with ``LC_ALL=C``); a byte-order mark is accepted because an editor may write one; the
file is bounded in size and in nesting depth; every string AND every key name is scanned for secret
patterns (a name that looks like a secret is never echoed); unknown tables and keys are refused;
the validation is strict (no coercion); all problems are collected and raised together.

Path rules are text rules on absolute POSIX paths. A directory must already be in its one
canonical spelling (no ``.`` or ``..`` segment, no doubled or trailing ``/``), so two directories
are compared exactly, case-sensitively, as the kernel compares names. No directory of the program
may lie in ``/home/trader``, the home of the account that runs the AI command-line tools (Linux port
plan, section 0): those tools can write there. This module never touches the file system, so it
cannot see symbolic links, bind mounts or the disk under a path; the Store checks those when it
opens a database (``trader.store.database_file``, ``trader.store.volume``). The kernel's port ranges
are read by the caller through an injected reader (``read_ephemeral_ports``), so this module stays
pure.
"""

import json
import math
import re
import tomllib
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Annotated, Final

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError

from trader.config.errors import ConfigError, ConfigIssue, IssueKind, single_issue
from trader.config.registry import pydantic_issues
from trader.config.secret_scan import MAX_TREE_DEPTH, looks_like_secret
from trader.config.vocab import IpcKind

_FILE: Final = "<bootstrap>"
_PROC: Final = "<proc>"

# The file holds a handful of short lines; 64 KiB is far above any installer output and bounds
# what a hostile or corrupt file can make the parser do. No document id fixes it: accepted
# engineering bound EB-02 (docs/evidence/step-1b/config-deferred-keys-and-bounds.md).
MAX_BOOTSTRAP_BYTES: Final = 65_536

# Dashboard port: a registered "user" port (RFC 6335 section 6: 1024-49151). A port below 1024 is a
# system port, and 49152-65535 is the IANA dynamic range, which an OS may hand to outgoing
# connections, so a fixed dashboard port must not sit there. 0 means "any port" and cannot be
# bookmarked. Linux has an ephemeral range of its own (``ip_local_port_range``, 32768-60999 by
# default); it is a kernel setting, not a text rule, so the caller reads it
# (``read_ephemeral_ports``) and ``refuse_ephemeral_port`` judges the port against it.
DASHBOARD_PORT_MIN: Final = 1024
DASHBOARD_PORT_MAX: Final = 49_151
# A TCP port is a 16-bit field (RFC 9293 section 3.1); the bound for the ranges read from /proc.
TCP_PORT_MAX: Final = 65_535

# <linux/limits.h>: PATH_MAX is the bytes of a path INCLUDING the terminating NUL; NAME_MAX the
# bytes of one component. The Store names the same two values (trader.store.constants); a test
# keeps them equal. The longest file the program puts in a configured directory is short
# ("market.db-shm", 13 characters); 40 is the margin, accepted engineering bound EB-10
# (docs/evidence/step-1b/config-deferred-keys-and-bounds.md). A directory leaves room for the
# separator, that file name and the NUL.
PATH_MAX: Final = 4096
NAME_MAX: Final = 255
LONGEST_FILE_NAME_CHARS: Final = 40
MAX_DIRECTORY_BYTES: Final = PATH_MAX - 1 - 1 - LONGEST_FILE_NAME_CHARS

# unix(7): ``sun_path`` of ``struct sockaddr_un`` holds 108 bytes, the terminating NUL included.
# A longer socket path fails only at bind(); with ``[ipc] kind = "unix_socket"`` it is refused at
# load.
SUN_PATH_MAX: Final = 108
# The control socket of the core process lives in run_dir under this name (Linux port plan, task
# L8: "an asyncio Unix socket server at run_dir/core.sock").
IPC_SOCKET_NAME: Final = "core.sock"

# The account that runs the AI command-line tools on the router and its home directory (Linux port
# plan, section 0: trader, uid 1000; code never goes to /home/trader). The defaults of
# ``runtime.harness.identity`` and ``runtime.harness.root`` (trader.config.keys) are these values.
HARNESS_ACCOUNT: Final = "trader"
HARNESS_HOME: Final = "/home/trader"

# Release pointer: a version label, never a path (the layout is releases/<version>/). The length
# bound {0,63} (64 characters in all) is accepted engineering bound EB-05. The character class
# keeps "/", NUL, a leading "." and therefore "." and ".." out.
RELEASE_RE: Final = r"^[0-9A-Za-z][0-9A-Za-z._+-]{0,63}$"

_SEPARATOR: Final = "/"
_DOT_SEGMENTS: Final = frozenset({".", ".."})
_CONTROL_CATEGORY: Final = "Cc"  # Unicode general category of C0, DEL and C1 control characters


def _utf8(text: str) -> bytes:
    """The bytes the kernel sees; a lone surrogate (no UTF-8 form) is refused, never echoed."""
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("not valid text (a lone surrogate has no UTF-8 form)") from None


def check_directory(text: str) -> str:
    """Accept an absolute POSIX directory in its canonical spelling; refuse everything else.

    Raises:
        ValueError: the rule that failed. The message never contains the text.
    """
    if not text or text != text.strip():
        raise ValueError("empty, or padded with whitespace")
    if any(unicodedata.category(char) == _CONTROL_CATEGORY for char in text):
        raise ValueError("contains NUL or another control character")
    encoded = _utf8(text)
    if "\\" in text:
        raise ValueError("contains a backslash, the Windows separator; Linux paths use '/'")
    if not text.startswith(_SEPARATOR):
        raise ValueError("not absolute: a directory starts with '/'")
    if text == _SEPARATOR:
        raise ValueError("the root directory itself is not a directory of the program")
    segments = text[1:].split(_SEPARATOR)
    if "" in segments:
        raise ValueError("a doubled or trailing '/' is refused; write the canonical path")
    if any(segment in _DOT_SEGMENTS for segment in segments):
        raise ValueError("'.' and '..' segments are refused")
    if any(len(_utf8(segment)) > NAME_MAX for segment in segments):
        raise ValueError(f"a segment is longer than NAME_MAX ({NAME_MAX} bytes)")
    if len(encoded) > MAX_DIRECTORY_BYTES:
        raise ValueError(
            f"too long: the directory and a file name behind it must fit PATH_MAX ({PATH_MAX} "
            "bytes)"
        )
    return text


def is_within(directory: str, root: str) -> bool:
    """True when ``directory`` is ``root`` or lies under it, compared exactly segment by segment.

    Both are canonical absolute paths (``check_directory``), so the text comparison is the
    kernel's: ``/home/trader2`` is not under ``/home/trader`` and ``/home/Trader`` is another name.
    """
    path, base = PurePosixPath(directory), PurePosixPath(root)
    return path == base or path.is_relative_to(base)


def check_not_in_harness_home(text: str) -> str:
    """Refuse a directory equal to or under ``/home/trader``, which the AI tools can write."""
    if is_within(text, HARNESS_HOME):
        raise ValueError(
            "lies in /home/trader, the home of the account that runs the AI tools, which they can "
            "write; the program's files must stay out of their reach (Linux port plan, section 0)"
        )
    return text


# Every directory of the program: canonical, absolute, never in the AI tools' home. The rule that
# replaced the Windows sync-folder rule covers all four, because a writer of the log or run
# directory could forge a log line, a heartbeat or the control socket.
Directory = Annotated[
    str,
    Field(strict=True),
    AfterValidator(check_directory),
    AfterValidator(check_not_in_harness_home),
]

_CORE_PEER_UIDS: Final = frozenset({0, 1002, 1003})


def _core_peer_uids(value: tuple[int, ...]) -> tuple[int, ...]:
    if not value or len(set(value)) != len(value) or not set(value) <= _CORE_PEER_UIDS:
        raise ValueError("core peers must be a nonempty unique subset of 0, 1002 and 1003")
    return value


# The after-validator owns nonempty/unique/allowed semantics after strict item parsing.
# Generic min_length also emits too_short when every supplied item fails int_type;
# retain truthful minItems metadata without adding a derived empty-list error.
CorePeerUids = Annotated[
    tuple[Annotated[int, Field(strict=True)], ...],
    Field(json_schema_extra={"minItems": 1}),
    AfterValidator(_core_peer_uids),
]


_SECTION = ConfigDict(strict=True, extra="forbid", frozen=True)


class PathsSection(BaseModel):
    """``[paths]``: where the application keeps its files (DP section 9). All four are required."""

    model_config = _SECTION

    data_dir: Directory  # core.db and market.db
    backups_dir: Directory
    logs_dir: Directory
    run_dir: Directory  # single-instance lock, heartbeat, the core.sock control socket


def _dashboard_host(value: str) -> str:
    if value not in {"127.0.0.1", "172.31.0.2"}:
        raise ValueError("dashboard host must be a declared local endpoint")
    return value


class DashboardSection(BaseModel):
    """Local UI endpoint: legacy loopback or the L9 router container's pinned address.

    L9 supplies host172.31.0.2 in the image bootstrap. Absence retains the old
    loopback constant; wildcard, foreign and DNS binds are not configuration.
    This data model neither opens a listener nor establishes portal/TLS readiness.
    """

    model_config = _SECTION

    port: Annotated[int, Field(strict=True, ge=DASHBOARD_PORT_MIN, le=DASHBOARD_PORT_MAX)]
    host: Annotated[str, Field(strict=True), AfterValidator(_dashboard_host)] = "127.0.0.1"


class IpcSection(BaseModel):
    """``[ipc]``: the kind of the local control channel (SECURITY.md SC-D01).

    Optional ``socket_path`` is an absolute canonical file below actual ``run_dir``; its
    default is ``run_dir/core.sock`` (``BootstrapConfig.ipc_socket_path``). Optional
    ``allowed_peer_uids`` defaults to ``(0, 1002, 1003)`` and accepts only a nonempty unique
    subset of those root/portal/deploy identities (L8). Text checks never follow symlinks.
    ``loopback_tcp``: a token-protected TCP port on 127.0.0.1.
    """

    model_config = _SECTION

    kind: IpcKind
    socket_path: Directory | None = None
    allowed_peer_uids: CorePeerUids = (0, 1002, 1003)


class ServiceSection(BaseModel):
    """Optional ``[service]``: ``shutdown_timeout_s`` is a strict integer in 1..20, default20.

    Absence keeps the legacy four-table bootstrap valid; the model is always available and
    frozen. This startup timeout is not a mutable market, risk or live-trading setting.
    """

    model_config = _SECTION

    shutdown_timeout_s: Annotated[int, Field(strict=True, gt=0, le=20)] = 20


class ReleaseSection(BaseModel):
    """``[release]``: the pointer to ``releases/<version>/``."""

    model_config = _SECTION

    current: Annotated[str, Field(strict=True, pattern=RELEASE_RE)]


class BootstrapConfig(BaseModel):
    """The validated content of ``bootstrap.toml``. Nothing else lives in the file."""

    model_config = _SECTION

    paths: PathsSection
    dashboard: DashboardSection
    ipc: IpcSection
    release: ReleaseSection
    service: ServiceSection = Field(default_factory=ServiceSection)

    def data_path(self) -> Path:
        """``paths.data_dir`` as a ``Path``."""
        return Path(self.paths.data_dir)

    def ipc_socket_path(self) -> Path | None:
        """The validated Unix endpoint, defaulting to ``run_dir/core.sock``; None for TCP."""
        if self.ipc.kind is not IpcKind.UNIX_SOCKET:
            return None
        if self.ipc.socket_path is not None:
            return Path(self.ipc.socket_path)
        return Path(self.paths.run_dir) / IPC_SOCKET_NAME

    def tool_socket_path(self) -> Path | None:
        """Dedicated searchable TOOL parent; the private Core endpoint is untouched."""
        core = self.ipc_socket_path()
        return (
            None if core is None else Path(self.paths.run_dir).parent / "trader-tool" / "tool.sock"
        )


# --- cross-field rules -----------------------------------------------------------------------
_DIRECTORY_FIELDS: Final = ("data_dir", "backups_dir", "logs_dir", "run_dir")


def _overlaps(config: BootstrapConfig) -> list[ConfigIssue]:
    """The four directories are separate siblings: none equal to or inside another."""
    issues: list[ConfigIssue] = []
    for index, first in enumerate(_DIRECTORY_FIELDS):
        for second in _DIRECTORY_FIELDS[index + 1 :]:
            one, two = getattr(config.paths, first), getattr(config.paths, second)
            if is_within(one, two) or is_within(two, one):
                issues.append(
                    ConfigIssue(
                        IssueKind.CONTRADICTION,
                        f"paths.{first}",
                        f"paths.{first} and paths.{second} overlap; "
                        "the layout keeps them as siblings (DP section 9)",
                    )
                )
    return issues


def _socket_context(config: BootstrapConfig) -> list[ConfigIssue]:
    socket = config.ipc.socket_path
    if socket is None:
        return []
    if config.ipc.kind is not IpcKind.UNIX_SOCKET:
        return [
            ConfigIssue(
                IssueKind.CONTRADICTION,
                "ipc.socket_path",
                "an explicit socket_path belongs only to unix_socket IPC",
            )
        ]
    if socket == config.paths.run_dir or not is_within(socket, config.paths.run_dir):
        return [
            ConfigIssue(
                IssueKind.CONTRADICTION,
                "ipc.socket_path",
                "the Unix socket file must be below the actual paths.run_dir",
            )
        ]
    return []


def _socket_fits(config: BootstrapConfig) -> list[ConfigIssue]:
    """The explicit or default Unix endpoint and its NUL fit ``sun_path`` (unix(7))."""
    if config.ipc.kind is not IpcKind.UNIX_SOCKET:
        return []
    socket = config.ipc.socket_path
    field = "ipc.socket_path" if socket is not None else "paths.run_dir"
    text = (
        socket if socket is not None else str(PurePosixPath(config.paths.run_dir) / IPC_SOCKET_NAME)
    )
    if len(_utf8(text)) < SUN_PATH_MAX:
        return []
    return [
        ConfigIssue(
            IssueKind.CONTRADICTION,
            field,
            f"the Unix socket path and its NUL must fit {SUN_PATH_MAX} bytes of sun_path (unix(7))",
        )
    ]


def _cross_checks(config: BootstrapConfig) -> list[ConfigIssue]:
    return _overlaps(config) + _socket_context(config) + _socket_fits(config)


def directories_within(config: BootstrapConfig, root: object) -> list[ConfigIssue]:
    """One issue per directory of ``config`` equal to or under ``root``, the harness directory.

    ``runtime.harness.root`` (a configuration key, the AI tools' directory) can name another
    directory than ``/home/trader``; the settings loader calls this with its value, so the rule
    follows the key. ``root`` that is not a canonical directory text is judged by the key's own
    check, not here.
    """
    if not isinstance(root, str):
        return []
    try:
        check_directory(root)
    except ValueError:
        return []
    return [
        ConfigIssue(
            IssueKind.CONTRADICTION,
            f"paths.{name}",
            f"paths.{name} lies in runtime.harness.root, the directory the AI tools can write",
        )
        for name in _DIRECTORY_FIELDS
        if is_within(getattr(config.paths, name), root)
    ]


# --- the dashboard port against the kernel's ephemeral range ------------------------------------
PortRange = tuple[int, int]
ProcReader = Callable[[str], str]
"""Reads the text of a /proc file by its path; may raise ``OSError``. Injected by the caller."""

# ip(7) "/proc interfaces": the range the kernel hands to outgoing connections, and the ports it
# keeps out of that range.
LOCAL_PORT_RANGE_PATH: Final = "/proc/sys/net/ipv4/ip_local_port_range"
RESERVED_PORTS_PATH: Final = "/proc/sys/net/ipv4/ip_local_reserved_ports"
# ip_local_port_range: two numbers separated by white space ("32768\t60999\n"). Digits are ASCII.
_LOCAL_RANGE_TEXT: Final = re.compile(r"[ \t]*([0-9]{1,5})[ \t]+([0-9]{1,5})[ \t]*\n?")
# ip_local_reserved_ports: comma separated ports and ranges ("8080,9000-9100\n"), or an empty line.
_RESERVED_ITEM: Final = re.compile(r"([0-9]{1,5})(?:-([0-9]{1,5}))?")


@dataclass(frozen=True, slots=True)
class EphemeralPorts:
    """The kernel's ephemeral port range and the ports reserved out of it (ip(7))."""

    local_range: PortRange
    reserved: tuple[PortRange, ...]

    def hands_out(self, port: int) -> bool:
        """True when the kernel may give ``port`` to an outgoing connection."""
        start, end = self.local_range
        if not start <= port <= end:
            return False
        return not any(low <= port <= high for low, high in self.reserved)


def _port_range(low: int, high: int, where: str) -> PortRange:
    if low > high or high > TCP_PORT_MAX:
        raise single_issue(
            IssueKind.PARSE, _PROC, f"{where}: a port range is not a valid TCP range"
        )
    return (low, high)


def parse_local_port_range(text: str) -> PortRange:
    """Read the text of ``ip_local_port_range``.

    Raises:
        ConfigError: ``PARSE`` when the text is not two port numbers in order. Unreadable output
            must not read as "no range".
    """
    match = _LOCAL_RANGE_TEXT.fullmatch(text)
    if match is None:
        raise single_issue(IssueKind.PARSE, _PROC, "ip_local_port_range is not two port numbers")
    return _port_range(int(match.group(1)), int(match.group(2)), "ip_local_port_range")


def parse_reserved_ports(text: str) -> tuple[PortRange, ...]:
    """Read the text of ``ip_local_reserved_ports``; an empty line means none is reserved.

    Raises:
        ConfigError: ``PARSE`` when an item is not a port or a ``low-high`` range in order.
    """
    body = text.removesuffix("\n")
    if not body:
        return ()
    ranges: list[PortRange] = []
    for item in body.split(","):
        match = _RESERVED_ITEM.fullmatch(item)
        if match is None:
            raise single_issue(
                IssueKind.PARSE, _PROC, "ip_local_reserved_ports holds an item that is not a port"
            )
        low = int(match.group(1))
        high = int(match.group(2)) if match.group(2) is not None else low
        ranges.append(_port_range(low, high, "ip_local_reserved_ports"))
    return tuple(ranges)


def read_ephemeral_ports(reader: ProcReader) -> EphemeralPorts:
    """Read both /proc files through ``reader`` and parse them.

    Raises:
        ConfigError: ``UNREADABLE`` when a file cannot be read (the path and the error type are
            named), ``PARSE`` when its text is not what the kernel prints.
    """
    texts: dict[str, str] = {}
    for path in (LOCAL_PORT_RANGE_PATH, RESERVED_PORTS_PATH):
        try:
            texts[path] = reader(path)
        except OSError as exc:
            raise single_issue(
                IssueKind.UNREADABLE, _PROC, f"{path} cannot be read ({type(exc).__name__})"
            ) from exc
    return EphemeralPorts(
        local_range=parse_local_port_range(texts[LOCAL_PORT_RANGE_PATH]),
        reserved=parse_reserved_ports(texts[RESERVED_PORTS_PATH]),
    )


def refuse_ephemeral_port(port: int, ports: EphemeralPorts) -> None:
    """Refuse a dashboard port that the kernel may hand to an outgoing connection.

    Raises:
        ConfigError: ``INVALID_VALUE`` on ``dashboard.port``. The message names no number.
    """
    if ports.hands_out(port):
        raise single_issue(
            IssueKind.INVALID_VALUE,
            "dashboard.port",
            "the port lies in the kernel's ephemeral range (ip_local_port_range) and is not "
            "reserved (ip_local_reserved_ports): an outgoing connection may hold it; choose "
            "another port or reserve it",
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
