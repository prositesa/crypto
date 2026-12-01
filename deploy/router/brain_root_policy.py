# IMAGE is a standalone, stdlib-only script namespace.
# ruff: noqa: INP001
"""IMAGE root projection of an already installed, approved SAFE_BOX release.

The IMAGE SF1/signature installer alone creates root.trust.json in /opt/brain-sb/<sv>.
This module never turns a remote manifest, caller flag or populated CLI pin into approval.
It rechecks that protected receipt and its table digest on every launch. Missing receipts,
uninstalled CLI trees and unknown pins refuse. SAFE_BOX owns prompt/charter composition;
only authenticated uid1120 may submit its bounded rendered bytes to the helper.

CLI tree hash v1 is SHA256(canonical ASCII JSON ["brain.cli.tree.v1", rows]); rows, sorted
by relative POSIX path, are [path, "dir"|"file", mode, size, content_sha256|null]. The root
directory is not a row. Symlinks, hardlinks, special files and writable/non-root entries
refuse. The bundle producer and installer must use this exact versioned algorithm.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import secrets
import stat
import sys
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import TYPE_CHECKING, Final, Protocol, cast


def _load_kernel() -> None:
    """Load only this IMAGE file's protected sibling, without a module search path."""
    path = Path(__file__).absolute().with_name("brain_spawn_helper.py")
    for parent in reversed(path.parents):
        details = parent.lstat()
        if not stat.S_ISDIR(details.st_mode) or details.st_uid != 0 or details.st_mode & 0o022:
            raise RuntimeError("unprotected IMAGE kernel ancestor")
    details = path.lstat()
    if (
        not stat.S_ISREG(details.st_mode)
        or details.st_uid != 0
        or details.st_mode & 0o022
        or details.st_nlink != 1
    ):
        raise RuntimeError("unprotected IMAGE kernel")
    specification = importlib.util.spec_from_file_location("brain_spawn_helper", path)
    if specification is None or specification.loader is None:
        raise RuntimeError("IMAGE kernel loader unavailable")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)


if __package__ != "deploy.router" and "brain_spawn_helper" not in sys.modules:
    _load_kernel()

if "brain_spawn_helper" in sys.modules:
    import brain_spawn_helper as helper  # type: ignore[import-not-found]
else:
    from deploy.router import brain_spawn_helper as helper


def _load_accounts() -> None:
    path = Path(__file__).absolute().with_name("brain_account_homes.py")
    helper._root_file(path)  # noqa: SLF001 - fixed IMAGE sibling, never an IPC path.
    specification = importlib.util.spec_from_file_location("brain_account_homes", path)
    if specification is None or specification.loader is None:
        raise helper.HeldError("IMAGE account owner loader unavailable")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)


if __package__ != "deploy.router" and "brain_account_homes" not in sys.modules:
    _load_accounts()

if "brain_account_homes" in sys.modules:
    import brain_account_homes as accounts  # type: ignore[import-not-found]
else:
    from deploy.router import brain_account_homes as accounts

if TYPE_CHECKING:
    from deploy.router import brain_account_operations as operations

_ACCOUNT_OPERATION_MAX_MS: Final = 300000
_OPERATION_SOURCE_MODE: Final = 0o644
_RELEASE_ROOT: Final = Path("/opt/brain-sb")
_BIN_ROOT: Final = Path("/data/bin")
_HOME_ROOT: Final = Path("/home/ai")
_PRODUCTION_HOME_FILE: Final = Path("/usr/local/lib/trader-vps/brain_account_homes.py")
_PRODUCTION_HOME_SHA: Final = "1764b7a80251c7f4c377bcf7128c2201ee29dfbf349fc2fe5c4cd714a9aac9e8"
_PRODUCTION_PROBE_FILE: Final = Path("/usr/local/lib/trader-vps/brain_clock_probe.py")
_PRODUCTION_PROBE_SHA: Final = "591f89c453aaae165759a8f8b759b02efd4d6304f7db64e1a61c22ed996787b1"
_PRODUCTION_MODULE_MODE: Final = 0o555
_PRODUCTION_MODULE_CAP: Final = 1024 * 1024
_TABLE: Final = Path("trader_safebox/attestd/data/deciders.toml")
_MAX_TABLE: Final = 64 * 1024
_CLOCK_POLICY_MODE: Final = 0o444
_CLOCK_POLICY_DIRECTORY_MODE: Final = 0o711
_MAX_RECEIPT: Final = 4096
_MAX_TREE_ENTRIES: Final = 100000
_READ_CHUNK: Final = 1024 * 1024
_MAX_SCHEMA: Final = 32 * 1024
_MAX_SYSTEM: Final = 64 * 1024 + 2
_MAX_PROMPT: Final = 160 * 1024 + 4
_MAX_DEPTH: Final = 32
_MAX_SETTINGS: Final = 64 * 1024
_SETTINGS_OVERRIDES: Final = {
    "enableTelemetry": False,
    "toolPermission": "strict",
    "useG1Credits": False,
}
_ROOT_DIRECTORY_MODE: Final = 0o755
_PAIR: Final = 2
_SIGN_IN_IDLE_MS: Final = 600000
_PRIVATE_MODE: Final = 0o700
_SETTINGS_MODE: Final = 0o600
_AGY_UID: Final = 1102
_STDERR_CAP: Final = 256 * 1024
_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_PIN: Final = re.compile(r"[0-9a-f]{64}")
_ENV: Final = re.compile(r"[A-Z][A-Z0-9_]*")
_SUBSTITUTION: Final = re.compile(r"\{([a-z][a-z0-9_]*)\}")
_SCHEMA: Final = re.compile(r"(?:brain\.[a-z][a-z0-9_]{0,62}\.v[1-9][0-9]{0,3}|review\.v2)")
_JSON_STRING: Final = re.compile(r'"(?:[^"\\]++|\\.)*+"', re.DOTALL)
_FORBIDDEN: Final = frozenset(
    {
        "NODE_OPTIONS",
        "LD_PRELOAD",
        "LD_LIBRARY_PATH",
        "PYTHONPATH",
        "SSH_AUTH_SOCK",
        "DISPLAY",
        "DBUS_SESSION_BUS_ADDRESS",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "ANTHROPIC_BASE_URL",
        "OPENAI_BASE_URL",
    }
)
_ENV_PREFIXES: Final = (
    "LD_",
    "PYTHON",
    "ANTHROPIC_",
    "OPENAI_",
    "CLAUDE_CODE_USE_",
    "XDG_",
    "TRADER_VAULT_KEY",
)
_KINDS: Final = frozenset(
    {
        "FINAL",
        "RISK",
        "BULL",
        "BEAR",
        "ARMING",
        "DRILL_CONSENT",
        "CODE_REVIEW",
        "FORECASTER",
        "ADVISOR",
        "PROBE",
        "STATUS",
        "VERSION",
    }
)
_ACCOUNT_SELECTOR: Final = frozenset(
    {"helper_version", "account_id", "context_ref", "context_sha256"}
)
_PRIVATE_HELPER_VERSION: Final = 2
_LIMITS: Final = {
    "max_concurrent": 3,
    "per_provider": 1,
    "rss_cap_mib": 1536,
    "raw_output_cap_bytes": 4194304,
    "answer_cap_bytes": 65536,
    "argv_prompt_limit_bytes": 126976,
}
_PROFILES: Final = frozenset(
    {
        "provider",
        "runner_uid",
        "cli_uid",
        "binary",
        "version",
        "argv",
        "env",
        "prompt_via",
        "system_via",
        "model_pattern",
    }
)
_OPTIONAL: Final = frozenset(
    {
        "tree_sha256",
        "outer_timeout_ms",
        "stderr_cap_bytes",
        "version_argv",
        "status_argv",
        "account",
        "login",
        "logout",
        "account_operation_timeout_ms",
        "account_operation_registration",
        "sign_in_prompts",
        "settings",
    }
)
_STATIC_ENV: Final = {
    "claude_cli": {
        "DISABLE_AUTOUPDATER": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
        "CLAUDE_CODE_MAX_RETRIES": "2",
    },
    "agy_cli": {"AGY_CLI_DISABLE_AUTO_UPDATE": "1"},
    "grok_cli": {"GROK_DISABLE_AUTOUPDATER": "1", "GROK_MEMORY": "0"},
    "kimi_cli": {
        "KIMI_CODE_NO_AUTO_UPDATE": "1",
        "KIMI_DISABLE_TELEMETRY": "1",
        "KIMI_DISABLE_CRON": "1",
    },
    "copilot_cli": {"COPILOT_AUTO_UPDATE": "false"},
}


def _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in rows:
        if name in result:
            raise helper.HelperError("duplicate policy field")
        result[name] = value
    return result


def _no_float(_value: str) -> object:
    raise helper.HelperError("non-finite or floating policy value")


def _json(data: bytes) -> object:
    try:
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_float=_no_float,
            parse_constant=_no_float,
        )
    except (UnicodeError, ValueError, RecursionError):
        raise helper.HelperError("invalid policy JSON") from None


def _mapping(
    value: object, required: frozenset[str], optional: frozenset[str] = frozenset()
) -> dict[str, object]:
    if type(value) is not dict or not required <= set(value) <= required | optional:
        raise helper.HelperError("missing or unknown policy field")
    return cast("dict[str, object]", value)


def _text(value: object, limit: int = helper.MAX_REQUEST_BYTES) -> str:
    if type(value) is not str or "\x00" in value:
        raise helper.HelperError("invalid policy text")
    try:
        if len(value.encode("utf-8")) > limit:
            raise helper.HelperError("policy text exceeds bound")
    except UnicodeError:
        raise helper.HelperError("invalid policy UTF-8") from None
    return value


def _token(value: object) -> str:
    text = _text(value)
    if _TOKEN.fullmatch(text) is None:
        raise helper.HelperError("invalid policy token")
    return text


def _integer(value: object, ceiling: int) -> int:
    if type(value) is not int or not 0 < value <= ceiling:
        raise helper.HelperError("invalid bounded policy integer")
    return value


def _argv(value: object, *, frozen: bool = False) -> tuple[str, ...]:
    if type(value) is not list:
        raise helper.HelperError("invalid frozen command")
    result = tuple(_text(item, helper.ARG_BYTES_LIMIT - 1) for item in value)
    if frozen and any(
        _SUBSTITUTION.search(arg) or arg in {"setup-token", "--console"} for arg in result
    ):
        raise helper.HelperError("unfrozen account command")
    return result


def _file_identity(details: os.stat_result) -> tuple[int, ...]:
    """Reading may update atime; every custody/content identity field stays fixed."""
    return (
        details.st_dev,
        details.st_ino,
        details.st_uid,
        details.st_gid,
        details.st_mode,
        details.st_nlink,
        details.st_size,
        details.st_mtime_ns,
        details.st_ctime_ns,
    )


def _protected_bytes(path: Path, limit: int) -> bytes:
    helper._root_file(path)  # noqa: SLF001 - same IMAGE custody implementation.
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        before = os.fstat(descriptor)
        identity = _file_identity(before)
        if (
            identity != _file_identity(path.lstat())
            or before.st_mode & 0o222
            or before.st_size > limit
        ):
            raise helper.HelperError("mutable or oversized approved file")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(limit + 1)
        if (
            identity != _file_identity(os.fstat(descriptor))
            or identity != _file_identity(path.lstat())
            or len(data) > limit
        ):
            raise helper.HelperError("approved file changed")
        return data
    finally:
        os.close(descriptor)


def _tree_file(path: Path) -> tuple[int, str]:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        before = os.fstat(descriptor)
        identity = _file_identity(before)
        if (
            identity != _file_identity(path.lstat())
            or not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
        ):
            raise helper.HelperError("CLI file identity refused")
        digest = hashlib.sha256()
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            while chunk := stream.read(_READ_CHUNK):
                digest.update(chunk)
        if identity != _file_identity(os.fstat(descriptor)) or identity != _file_identity(
            path.lstat()
        ):
            raise helper.HelperError("CLI file changed")
        return before.st_size, digest.hexdigest()
    finally:
        os.close(descriptor)


def tree_sha256(root: Path) -> str:
    """Measure an immutable IMAGE CLI tree using the versioned algorithm above."""
    helper._root_parents(root)  # noqa: SLF001 - same IMAGE custody implementation.
    rows: list[list[object]] = []
    pending = [root]
    while pending:
        path = pending.pop()
        details = path.lstat()
        mode = stat.S_IMODE(details.st_mode)
        if details.st_uid != 0 or mode & 0o022:
            raise helper.HelperError("CLI tree is mutable or foreign-owned")
        if stat.S_ISDIR(details.st_mode):
            if mode != _ROOT_DIRECTORY_MODE:
                raise helper.HelperError("CLI directory mode refused")
            if path != root:
                rows.append([path.relative_to(root).as_posix(), "dir", mode, 0, None])
            pending.extend(sorted(path.iterdir(), reverse=True))
        elif stat.S_ISREG(details.st_mode) and mode in {0o444, 0o555}:
            size, digest = _tree_file(path)
            rows.append([path.relative_to(root).as_posix(), "file", mode, size, digest])
        else:
            raise helper.HelperError("CLI tree entry refused")
        if len(rows) + len(pending) > _MAX_TREE_ENTRIES:
            raise helper.HelperError("CLI tree exceeds entry bound")
    rows.sort(key=lambda row: cast("str", row[0]))
    data = json.dumps(["brain.cli.tree.v1", rows], ensure_ascii=True, separators=(",", ":")).encode(
        "ascii"
    )
    return hashlib.sha256(data).hexdigest()


_READONLY_SETTINGS_POLICIES: Final = {
    "kimi.pre-call.v1": ("kimi_cli", "2.1.1"),
    "copilot.pre-call.v1": ("copilot_cli", "1.0.95"),
}
_PREP_SIBLINGS: Final = {
    "kimi.pre-call.v1": "brain_kimi_prep.py",
    "copilot.pre-call.v1": "brain_copilot_prep.py",
}
_PREP_MODULES: Final[dict[str, ModuleType]] = {}
_POLICY_FILES: Final = {
    ("kimi.pre-call.v1", "config"): (".kimi-code", "config.toml"),
    ("kimi.pre-call.v1", "plugins"): (".kimi-code", "plugins", "installed.json"),
    ("copilot.pre-call.v1", "config"): (".copilot", "settings.json"),
}


@dataclass(frozen=True, slots=True)
class _ReadonlySettingsPolicy:
    policy: str

    def __post_init__(self) -> None:
        if self.policy not in _READONLY_SETTINGS_POLICIES:
            raise helper.HelperError("unknown readonly settings policy")


@dataclass(frozen=True, slots=True)
class _Profile:
    provider: str
    uid: int
    binary: Path
    version: str
    pin: str | None
    timeout: int | None
    argv: tuple[str, ...]
    env: tuple[tuple[str, str], ...]
    model_pattern: str
    prompt_via: str
    account: tuple[helper.AccountEntry, ...]
    commands: tuple[tuple[str, tuple[str, ...]], ...]
    settings: str | _ReadonlySettingsPolicy | None


def _account(value: object) -> tuple[helper.AccountEntry, ...]:
    if type(value) is not list or len(value) > helper.MAX_ACCOUNT_ENTRIES:
        raise helper.HelperError("invalid account rows")
    result: list[helper.AccountEntry] = []
    for item in value:
        row = _mapping(item, frozenset({"kind", "path", "modes"}))
        modes = _argv(row["modes"])
        if not modes or any(re.fullmatch(r"0[0-7]{3}", mode) is None for mode in modes):
            raise helper.HelperError("invalid account modes")
        result.append(
            helper.AccountEntry(
                _text(row["kind"]), _text(row["path"]), frozenset(int(mode, 8) for mode in modes)
            )
        )
    if not result:
        raise helper.HeldError("account custody rows absent")
    parent = "."
    for index, entry in enumerate(result):
        if (entry.kind == "file") != (index == len(result) - 1) or str(
            Path(entry.path).parent
        ) != parent:
            raise helper.HelperError("invalid account custody chain")
        parent = entry.path
    return tuple(result)


def _environment(value: object, provider: str) -> tuple[tuple[str, str], ...]:
    if type(value) is not list:
        raise helper.HelperError("invalid profile environment")
    pairs: list[tuple[str, str]] = []
    for item in value:
        if type(item) is not list or len(item) != _PAIR:
            raise helper.HelperError("invalid environment pair")
        name, text = _text(item[0]), _text(item[1])
        if (
            _ENV.fullmatch(name) is None
            or name in _FORBIDDEN
            or (name.startswith(_ENV_PREFIXES) and name != "PYTHONUTF8")
            or name.endswith(("_API_KEY", "_TOKEN"))
        ):
            raise helper.HelperError("forbidden profile environment")
        pairs.append((name, text))
    env = dict(pairs)
    if len(env) != len(pairs) or any(
        env.get(key) != val for key, val in _STATIC_ENV.get(provider, {}).items()
    ):
        raise helper.HelperError("duplicate or unsafe environment toggle")
    if env.get("HOME") != "{home}" or env.get("TMPDIR") != "{tmp}":
        raise helper.HelperError("profile environment path refused")
    if "PYTHONUTF8" in env and env["PYTHONUTF8"] != "1":
        raise helper.HelperError("profile UTF-8 toggle refused")
    expected = {
        "claude_cli": ("CLAUDE_CONFIG_DIR", "{home}/.claude"),
        "codex_cli": ("CODEX_HOME", "{home}/.codex"),
        "copilot_cli": ("COPILOT_HOME", "{home}/.copilot"),
    }.get(provider)
    if expected is not None and env.get(expected[0]) != expected[1]:
        raise helper.HelperError("profile config directory refused")
    if provider == "kimi_cli" and env.get("KIMI_CODE_HOME", "{home}/.kimi-code") != (
        "{home}/.kimi-code"
    ):
        raise helper.HelperError("profile config directory refused")
    return tuple(pairs)


def _commands(row: dict[str, object]) -> tuple[tuple[str, tuple[str, ...]], ...]:
    result: list[tuple[str, tuple[str, ...]]] = []
    for mode, key in (("VERSION", "version_argv"), ("STATUS", "status_argv")):
        if key in row:
            result.append((mode, _argv(row[key], frozen=True)))
    if "login" in row:
        login = _mapping(
            row["login"],
            frozenset(
                {
                    "argv",
                    "kind",
                    "ttl_ms",
                    "idle_ms",
                    "url_hosts",
                    "code_regex",
                    "menu_keys",
                    "paste_prompts",
                }
            ),
            frozenset({"success_detector"}),
        )
        if login["ttl_ms"] != helper.SIGN_IN_TTL_MS or login["idle_ms"] != _SIGN_IN_IDLE_MS:
            raise helper.HelperError("sign-in limits differ from B6")
        # Uncaptured device-auth rows remain held even when a CLI artifact is installed.
        if login["url_hosts"]:
            result.append(("LOGIN", _argv(login["argv"], frozen=True)))
    if "logout" in row:
        logout = _mapping(row["logout"], frozenset(), frozenset({"argv", "menu_key"}))
        if "argv" in logout and "menu_key" not in logout:
            argv = _argv(logout["argv"], frozen=True)
            result.extend((("LOGOUT", argv), ("REMOVE", argv)))
    return tuple(result)


def _profile(value: object) -> _Profile:
    row = _mapping(value, _PROFILES, _OPTIONAL)
    if "stderr_cap_bytes" in row and (
        type(row["stderr_cap_bytes"]) is not int or row["stderr_cap_bytes"] != _STDERR_CAP
    ):
        raise helper.HelperError("profile stderr cap differs from B6")
    provider = _token(row["provider"])
    uid = helper._UIDS.get(provider)  # noqa: SLF001 - same IMAGE uid table, no duplicate authority.
    if (
        uid is None
        or type(row["cli_uid"]) is not int
        or row["cli_uid"] != uid
        or row["runner_uid"] != uid + 30
    ):
        raise helper.HelperError("profile uid binding refused")
    version = _token(row["version"])
    binary = Path(_text(row["binary"]))
    if (
        binary.parent != _BIN_ROOT / provider / version / "bin"
        or _TOKEN.fullmatch(binary.name) is None
    ):
        raise helper.HelperError("profile binary path refused")
    pattern = _text(row["model_pattern"], 1024)
    try:
        re.compile(pattern)
    except re.error:
        raise helper.HelperError("profile model pattern refused") from None
    pin = _text(row.get("tree_sha256", "")) or None
    if pin is not None and _PIN.fullmatch(pin) is None:
        raise helper.HelperError("profile tree pin refused")
    timeout = row.get("outer_timeout_ms")
    if row["prompt_via"] not in {"STDIN", "ARGV"} or row["system_via"] not in {"FILE", "PROMPT"}:
        raise helper.HelperError("profile prompt mode refused")
    return _Profile(
        provider,
        uid,
        binary,
        version,
        pin,
        None if timeout is None else _integer(timeout, helper.CLOUD_CEILING_MS),
        _argv(row["argv"]),
        _environment(row["env"], provider),
        pattern,
        _text(row["prompt_via"]),
        _account(row.get("account", [])),
        _commands(row),
        _settings_row(row.get("settings"), provider, version=version),
    )


def _settings_row(
    value: object, provider: str, *, version: str | None = None
) -> str | _ReadonlySettingsPolicy | None:
    if value is None:
        return None
    if type(value) is dict and "policy" in value:
        tagged = _mapping(value, frozenset({"policy"}))
        tag = _text(tagged["policy"])
        if _READONLY_SETTINGS_POLICIES.get(tag) != (provider, version):
            raise helper.HelperError("readonly settings policy provider/version differs")
        return _ReadonlySettingsPolicy(tag)
    row = _mapping(value, frozenset({"path", "overrides"}))
    if (
        provider != "agy_cli"
        or row["path"] != ".gemini/antigravity-cli/settings.json"
        or row["overrides"] != _SETTINGS_OVERRIDES
    ):
        raise helper.HelperError("settings policy differs from B6 overrides")
    overrides = _mapping(row["overrides"], frozenset(_SETTINGS_OVERRIDES))
    if any(
        type(overrides[key]) is not type(expected) for key, expected in _SETTINGS_OVERRIDES.items()
    ):
        raise helper.HelperError("settings override types refused")
    return _text(row["path"])


class _NativeStamp(Protocol):
    boot_id: str
    time_namespace: str
    monotonic_ns: int


class _NativePeerStamp(_NativeStamp, Protocol):
    peer_pid: int
    peer_uid: int
    peer_start_ticks: int
    peer_proc_dev: int
    peer_proc_ino: int
    peer_ns_dev: int
    peer_ns_ino: int


class _NativeProbe(Protocol):
    def measure(self) -> _NativeStamp: ...

    def observe_peer(self, pid: int, uid: int, gid: int) -> _NativePeerStamp: ...
    def begin_peer(
        self, pid: int, uid: int, gid: int, *, deadline_ns: int, cleanup_deadline_ns: int
    ) -> _NativePeerOperation: ...


def _factory_module_bytes(path: Path, expected_sha256: str) -> bytes:
    """Read fixed IMAGE code once; compile these held verified bytes, never re-open it."""
    descriptors: list[int] = []
    identities: list[tuple[int, ...]] = []
    paths = [Path("/")]
    try:
        descriptors.append(
            os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        )
        for name in path.parent.parts[1:]:
            descriptors.append(
                os.open(
                    name,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=descriptors[-1],
                )
            )
            paths.append(paths[-1] / name)
        for descriptor, named in zip(descriptors, paths, strict=True):
            info = os.fstat(descriptor)
            identity = (info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode)
            if (
                not stat.S_ISDIR(info.st_mode)
                or info.st_uid != 0
                or info.st_gid != 0
                or info.st_mode & 0o022
                or identity != _factory_directory_identity(named.lstat())
            ):
                raise helper.HeldError("protected IMAGE factory ancestor refused")
            identities.append(identity)
        data = _factory_file_bytes(descriptors[-1], path.name)
        if hashlib.sha256(data).hexdigest() != expected_sha256:
            raise helper.HeldError("protected IMAGE factory source differs")
        for descriptor, named, expected_identity in zip(
            descriptors, paths, identities, strict=True
        ):
            if (
                _factory_directory_identity(os.fstat(descriptor)) != expected_identity
                or _factory_directory_identity(named.lstat()) != expected_identity
            ):
                raise helper.HeldError("protected IMAGE factory ancestor changed")
        return data
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


def _factory_directory_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode


def _factory_file_bytes(parent: int, name: str) -> bytes:
    before = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if (
        not stat.S_ISREG(before.st_mode)
        or before.st_uid != 0
        or before.st_gid != 0
        or stat.S_IMODE(before.st_mode) != _PRODUCTION_MODULE_MODE
        or before.st_nlink != 1
        or not 0 < before.st_size <= _PRODUCTION_MODULE_CAP
    ):
        raise helper.HeldError("protected IMAGE factory module refused")
    descriptor = os.open(
        name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=parent
    )
    try:
        identity = _file_identity(before)
        if _file_identity(os.fstat(descriptor)) != identity:
            raise helper.HeldError("protected IMAGE factory module changed")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(_PRODUCTION_MODULE_CAP + 1)
        if (
            len(data) != before.st_size
            or _file_identity(os.fstat(descriptor)) != identity
            or _file_identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != identity
        ):
            raise helper.HeldError("protected IMAGE factory module changed")
        return data
    finally:
        os.close(descriptor)


def _production_probe() -> _NativeProbe:
    # Use the existing already-loaded Home module. Loading another copy would
    # create distinct AccountHomes/KernelStamp identities at the root boundary.
    if Path(accounts.__file__).absolute() != _PRODUCTION_HOME_FILE:
        raise helper.HeldError("fixed IMAGE account module required")
    _factory_module_bytes(_PRODUCTION_HOME_FILE, _PRODUCTION_HOME_SHA)
    data = _factory_module_bytes(_PRODUCTION_PROBE_FILE, _PRODUCTION_PROBE_SHA)
    name = "_brain_root_account_clock_probe"
    specification = importlib.util.spec_from_file_location(name, _PRODUCTION_PROBE_FILE)
    if specification is None or specification.loader is None:
        raise helper.HeldError("native IMAGE clock probe loader unavailable")
    module = importlib.util.module_from_spec(specification)
    sys.modules[name] = module
    exec(compile(data, str(_PRODUCTION_PROBE_FILE), "exec"), module.__dict__)  # noqa: S102 -- Fixed protected hash-pinned IMAGE bytes only.
    return cast("_NativeProbe", module.ClockProbe())


class _AccountMeasurements:
    """One actual ClockProbe; retain native values and the Home module's exact types."""

    def __init__(self) -> None:
        self.probe = _production_probe()

    def measure(self) -> accounts.KernelStamp:
        accounts.require_root()
        try:
            stamp = self.probe.measure()
            return accounts.KernelStamp(stamp.boot_id, stamp.time_namespace, stamp.monotonic_ns)
        except (
            OSError,
            RuntimeError,
            ValueError,
            TypeError,
            AttributeError,
            ImportError,
            OverflowError,
        ):
            raise accounts.AccountHeldError("ACCOUNT_NATIVE_CLOCK_UNAVAILABLE") from None

    def observe_peer(self, pid: int, uid: int, gid: int) -> accounts.PeerKernelStamp:
        accounts.require_root()
        try:
            # The pinned native owner proves own/peer domain equality and liveness.
            # No second clock or caller namespace is substituted by this adapter.
            stamp = self.probe.observe_peer(pid, uid, gid)
            return accounts.PeerKernelStamp(
                stamp.boot_id,
                stamp.time_namespace,
                stamp.monotonic_ns,
                stamp.peer_pid,
                stamp.peer_uid,
                stamp.peer_start_ticks,
                stamp.peer_proc_dev,
                stamp.peer_proc_ino,
                stamp.peer_ns_dev,
                stamp.peer_ns_ino,
            )
        except (
            OSError,
            RuntimeError,
            ValueError,
            TypeError,
            AttributeError,
            ImportError,
            OverflowError,
        ):
            raise accounts.AccountHeldError("ACCOUNT_NATIVE_PEER_CLOCK_UNAVAILABLE") from None

    def begin_peer(
        self, pid: int, uid: int, gid: int, *, deadline_ns: int, cleanup_deadline_ns: int
    ) -> _AccountPeerOperation:
        accounts.require_root()
        return _AccountPeerOperation(
            self.probe.begin_peer(
                pid, uid, gid, deadline_ns=deadline_ns, cleanup_deadline_ns=cleanup_deadline_ns
            )
        )


class _NativePeerOperation(Protocol):
    closed: bool

    @property
    def descriptors(self) -> tuple[int, ...]: ...
    def abort(self) -> None: ...
    def poll(self) -> _NativePeerStamp | None: ...


class _AccountPeerOperation:
    def __init__(self, native: _NativePeerOperation) -> None:
        self.native = native

    @property
    def closed(self) -> bool:
        return self.native.closed

    @property
    def descriptors(self) -> tuple[int, ...]:
        return self.native.descriptors

    def abort(self) -> None:
        self.native.abort()

    def poll(self) -> accounts.PeerKernelStamp | None:
        accounts.require_root()
        stamp = self.native.poll()
        if stamp is None:
            return None
        return accounts.PeerKernelStamp(
            stamp.boot_id,
            stamp.time_namespace,
            stamp.monotonic_ns,
            stamp.peer_pid,
            stamp.peer_uid,
            stamp.peer_start_ticks,
            stamp.peer_proc_dev,
            stamp.peer_proc_ino,
            stamp.peer_ns_dev,
            stamp.peer_ns_ino,
        )


class _ClockReplyOperation:
    def __init__(self, operation: accounts.PeerMeasurementOperation, nonce: str) -> None:
        self.operation, self.nonce = operation, nonce

    @property
    def closed(self) -> bool:
        return cast("bool", self.operation.closed)

    @property
    def descriptors(self) -> tuple[int, ...]:
        return cast("tuple[int, ...]", self.operation.descriptors)

    def abort(self) -> None:
        self.operation.abort()

    def poll(self) -> helper.ClockObservation | None:
        stamp = self.operation.poll()
        if stamp is None:
            return None
        if type(stamp) is not accounts.PeerKernelStamp:
            raise helper.HeldError("native IMAGE peer type unavailable")
        return helper.ClockObservation(
            self.nonce,
            stamp.peer_pid,
            stamp.peer_uid,
            stamp.peer_start_ticks,
            stamp.boot_id,
            stamp.time_namespace,
            stamp.monotonic_ns,
            stamp.peer_proc_dev,
            stamp.peer_proc_ino,
            stamp.peer_ns_dev,
            stamp.peer_ns_ino,
        )


def _decode_clock_budgets(data: bytes) -> tuple[int, int]:
    value = _json(data)
    names = {
        "core_frame_timeout_ms",
        "attest_exchange_timeout_ms",
        "cancel_timeout_ms",
        "control_queue_size",
        "observation_max_age_ms",
        "attestd_frame_timeout_ms",
        "helper_cleanup_timeout_ms",
        "version_timeout_ms",
        "version_frame_timeout_ms",
        "version_cleanup_timeout_ms",
    }
    if (
        type(value) is not dict
        or set(value) != names | {"format"}
        or value["format"] != "brain.runtime-policy.v1"
        or (
            json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
        ).encode("ascii")
        != data
    ):
        raise helper.HeldError("protected clock budget schema unavailable")
    bounded = {
        "attestd_frame_timeout_ms",
        "helper_cleanup_timeout_ms",
        "version_timeout_ms",
        "version_frame_timeout_ms",
        "version_cleanup_timeout_ms",
    }
    for name in names:
        if type(value[name]) is not int or not 1 <= value[name] <= (
            300000 if name in bounded else 2**63 - 1
        ):
            raise helper.HeldError("protected clock budget value unavailable")
    return value["attestd_frame_timeout_ms"], value["helper_cleanup_timeout_ms"]


def _clock_budgets() -> tuple[int, int]:
    """Existing protected RuntimePolicy DATA only; no imported mutable code/defaults."""
    path = Path("/run/brain/runtime-policy.json")
    descriptors: list[int] = []
    identities: list[tuple[int, ...]] = []
    paths = [Path("/")]
    try:
        descriptors.append(
            os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        )
        for name in path.parent.parts[1:]:
            descriptors.append(
                os.open(
                    name,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=descriptors[-1],
                )
            )
            paths.append(paths[-1] / name)
        for descriptor, named in zip(descriptors, paths, strict=True):
            info = os.fstat(descriptor)
            identity = _factory_directory_identity(info)
            if (
                not stat.S_ISDIR(info.st_mode)
                or info.st_uid != 0
                or info.st_gid != 0
                or info.st_mode & 0o022
                or (
                    named == path.parent
                    and stat.S_IMODE(info.st_mode) != _CLOCK_POLICY_DIRECTORY_MODE
                )
                or identity != _factory_directory_identity(named.lstat())
            ):
                raise helper.HeldError("protected clock budget ancestry unavailable")
            identities.append(identity)
        before = os.stat(path.name, dir_fd=descriptors[-1], follow_symlinks=False)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != 0
            or before.st_gid != 0
            or stat.S_IMODE(before.st_mode) != _CLOCK_POLICY_MODE
            or before.st_nlink != 1
            or not 0 < before.st_size <= _MAX_RECEIPT
        ):
            raise helper.HeldError("protected clock budget unavailable")
        fd = os.open(
            path.name,
            os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=descriptors[-1],
        )
        try:
            if _file_identity(os.fstat(fd)) != _file_identity(before):
                raise helper.HeldError("protected clock budget changed")
            data = os.read(fd, _MAX_RECEIPT + 1)
            if (
                len(data) != before.st_size
                or os.read(fd, 1)
                or _file_identity(os.fstat(fd)) != _file_identity(before)
                or _file_identity(path.lstat()) != _file_identity(before)
            ):
                raise helper.HeldError("protected clock budget changed")
        finally:
            os.close(fd)
        for descriptor, named, identity in zip(descriptors, paths, identities, strict=True):
            if (
                _factory_directory_identity(os.fstat(descriptor)) != identity
                or _factory_directory_identity(named.lstat()) != identity
            ):
                raise helper.HeldError("protected clock budget ancestor changed")
        return _decode_clock_budgets(data)
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


class RootPolicy:
    """Concrete IMAGE policy; a protected installed receipt is its sole table authority."""

    protocol_version: Final = 1

    def __init__(
        self, trusted_release: Path, *, account_homes: accounts.AccountHomes | None = None
    ) -> None:
        if (
            trusted_release.parent != _RELEASE_ROOT
            or _TOKEN.fullmatch(trusted_release.name) is None
        ):
            raise helper.HelperError("installed release path refused")
        self.release = trusted_release
        if account_homes is not None and type(account_homes) is not accounts.AccountHomes:
            raise helper.HeldError("native IMAGE account owner required")
        self.account_homes = account_homes
        self.clock_limits: tuple[int, int] | None = None
        self._receipt, self._table = self._approved_bytes()
        try:
            value = tomllib.loads(self._table.decode("utf-8"), parse_float=_no_float)
        except (UnicodeError, tomllib.TOMLDecodeError, RecursionError):
            raise helper.HelperError("invalid approved profile table") from None
        table = _mapping(value, frozenset({"format", "limits", "profiles", "schemas"}))
        if (
            type(table["format"]) is not int
            or table["format"] != 1
            or table["limits"] != _LIMITS
            or any(
                type(item) is not int
                for item in cast("dict[str, object]", table["limits"]).values()
            )
        ):
            raise helper.HelperError("profile format or limits refused")
        profiles = table["profiles"]
        if type(profiles) is not list or not profiles:
            raise helper.HeldError("no approved launch profiles")
        self.profiles = tuple(_profile(row) for row in profiles)
        if len({row.provider for row in self.profiles}) != len(self.profiles):
            raise helper.HelperError("duplicate approved provider")
        schemas = _mapping(table["schemas"], _KINDS)
        self.schemas = {name: _argv(ids) for name, ids in schemas.items()}
        if any(list(ids) != sorted(set(ids)) for ids in self.schemas.values()):
            raise helper.HelperError("approved schema ids must be sorted and unique")
        if any(
            _SCHEMA.fullmatch(item) is None for ids in self.schemas.values() for item in ids
        ) or any(self.schemas[name] for name in ("STATUS", "VERSION")):
            raise helper.HelperError("approved schema rows refused")

    @classmethod
    def from_paths(
        cls, trusted_release: Path, *, account_homes: accounts.AccountHomes | None = None
    ) -> RootPolicy:
        """Load only the IMAGE installer's fixed receipt/table inside its immutable release."""
        return cls(trusted_release, account_homes=account_homes)

    @classmethod
    def production_from_paths(cls, trusted_release: Path) -> RootPolicy:
        """Actual helper composition; no caller-selectable probe, clock or HOME owner."""
        try:
            accounts.require_root()
            owner = accounts.AccountHomes(_AccountMeasurements())
            policy = cls.from_paths(trusted_release, account_homes=owner)
            policy.clock_limits = _clock_budgets()
        except (accounts.AccountError, OSError, RuntimeError, ImportError):
            raise helper.HeldError("production IMAGE account factory unavailable") from None
        else:
            return policy

    def _approved_bytes(self) -> tuple[bytes, bytes]:
        try:
            receipt_bytes = _protected_bytes(self.release / "root.trust.json", _MAX_RECEIPT)
            row = _mapping(
                _json(receipt_bytes),
                frozenset({"format", "sv", "seq", "bundle_sha256", "table_sha256"}),
            )
            if (
                type(row["format"]) is not int
                or row["format"] != 1
                or row["sv"] != self.release.name
            ):
                raise helper.HelperError("installed receipt identity refused")
            _integer(row["seq"], 2**63 - 1)
            if any(
                _PIN.fullmatch(_text(row[name])) is None
                for name in ("bundle_sha256", "table_sha256")
            ):
                raise helper.HelperError("installed receipt digest refused")
            table = _protected_bytes(self.release / _TABLE, _MAX_TABLE)
        except FileNotFoundError:
            raise helper.HeldError("approved installed release is absent") from None
        if hashlib.sha256(table).hexdigest() != row["table_sha256"]:
            raise helper.HelperError("approved table digest changed")
        return receipt_bytes, table

    def _current(self) -> None:
        if self._approved_bytes() != (self._receipt, self._table):
            raise helper.HelperError("approved release changed during helper lifetime")

    def _selected(self, provider: str) -> _Profile:
        for row in self.profiles:
            if row.provider == provider:
                if row.pin is None or row.timeout is None:
                    raise helper.HeldError("approved CLI tree or timeout remains unknown")
                return row
        raise helper.HelperError("unlisted provider")

    def installed_providers(self) -> tuple[str, ...]:
        """Enumerate only measured installed profiles; never read an auth file."""
        self._current()
        result: list[str] = []
        for row in self.profiles:
            if row.pin is None or row.timeout is None:
                continue
            launch = helper.Launch(
                row.provider,
                row.uid,
                row.binary,
                _HOME_ROOT / row.provider.removesuffix("_cli"),
                row.pin,
                row.timeout,
                kind="VERSION",
                protocol_version=self.protocol_version,
            )
            self.verify_tree(launch)
            helper._directory(launch.home, launch.cli_uid, 0o700)  # noqa: SLF001 - shared IMAGE check.
            result.append(row.provider)
        return tuple(result)

    def resolve(self, request: bytes) -> helper.Launch:
        self._current()
        if type(request) is not bytes or not 0 < len(request) <= helper.MAX_REQUEST_BYTES:
            raise helper.HelperError("invalid helper request size")
        value = _mapping(
            _json(request),
            frozenset({"helper_mode", "provider"}),
            frozenset({"kind", "model", "system", "prompt", "schema_id", "schema", "timeout_ms"})
            | _ACCOUNT_SELECTOR,
        )
        row = self._selected(_token(value["provider"]))
        mode = _text(value["helper_mode"])
        if mode == "CALL":
            fields = {name: item for name, item in value.items() if name not in _ACCOUNT_SELECTOR}
            if fields.get("kind") == "STATUS":
                _status_request(request, value)
                return self._bound_launch(value, self._status(fields, row))
            launch = self._call(fields, row)
            if launch.kind == "VERSION":
                if set(value) & _ACCOUNT_SELECTOR:
                    raise helper.HelperError("installation probe carries account selector")
                return launch
            if launch.kind == "STATUS":
                raise helper.HeldError("genuine STATUS operation context unavailable")
            return self._bound_launch(value, launch)
        if mode in {"LOGOUT", "REMOVE"}:
            raise helper.HeldError("genuine logout operation context unavailable")
        if mode != "LOGIN" or set(value) != {"helper_mode", "provider"} | _ACCOUNT_SELECTOR:
            raise helper.HelperError("invalid account request fields")
        if mode not in dict(row.commands):
            raise helper.HeldError("frozen account command is absent or uncaptured")
        account = () if mode == "LOGIN" else row.account
        launch = helper.Launch(
            row.provider,
            row.uid,
            row.binary,
            _HOME_ROOT / row.provider.removesuffix("_cli"),
            row.pin,
            helper.SIGN_IN_TTL_MS,
            account,
            mode,
            protocol_version=self.protocol_version,
        )
        return self._bound_launch(value, launch)

    def _bound_launch(self, value: dict[str, object], launch: helper.Launch) -> helper.Launch:
        if (
            not set(value) >= _ACCOUNT_SELECTOR
            or type(value["helper_version"]) is not int
            or value["helper_version"] != _PRIVATE_HELPER_VERSION
        ):
            raise helper.HeldError("Core-bound private helper version2 required")
        owner = self.account_homes
        if owner is None:
            raise helper.HeldError("native IMAGE account owner unavailable")
        try:
            context = owner.resolve(
                launch.provider,
                _text(value["account_id"]),
                launch.mode,
                "" if launch.mode == "LOGIN" else launch.kind,
                "" if launch.mode == "LOGIN" else launch.model,
                _text(value["context_ref"]),
                _text(value["context_sha256"]),
            )
        except accounts.AccountHeldError:
            raise helper.HeldError("Core account operation unavailable") from None
        except (accounts.AccountError, OSError):
            raise helper.AccountMetadataRefusedError(
                "Core account context custody refused"
            ) from None
        home = (
            _HOME_ROOT
            / launch.provider.removesuffix("_cli")
            / "accounts"
            / context.account_id
            / "home"
        )
        return replace(launch, home=home, account_context=context)

    def prepare_account(self, launch: helper.Launch, lease_fd: int) -> helper.Launch:
        """Only _LeasedPolicy calls this after UID ACK and orphan sweep."""
        owner, context = self.account_homes, launch.account_context
        if owner is None or type(context) is not accounts.AccountContext:
            raise helper.HeldError("leased native account context required")
        try:
            custody = (
                owner.prepare_login(context, lease_fd)
                if launch.mode == "LOGIN"
                else owner.open_existing(context, lease_fd)
            )
        except accounts.AccountHeldError:
            raise helper.HeldError("account HOME or one-shot operation unavailable") from None
        except (accounts.AccountError, OSError):
            raise helper.AccountMetadataRefusedError("account HOME custody refused") from None
        return replace(launch, home=custody.home, home_custody=custody)

    def clock_observation(self, peer: tuple[int, int, int], nonce: str) -> helper.ClockObservation:
        owner = self.account_homes
        if owner is None:
            raise helper.HeldError("native IMAGE clock observation owner unavailable")
        try:
            measured = owner.measure_peer(*peer)
        except (accounts.AccountError, OSError, ValueError):
            raise helper.HeldError("native IMAGE clock observation unavailable") from None
        return helper.ClockObservation(
            nonce=nonce,
            peer_pid=measured.peer_pid,
            peer_uid=measured.peer_uid,
            peer_start_ticks=measured.peer_start_ticks,
            boot_id=measured.boot_id,
            time_namespace=measured.time_namespace,
            measured_mono_ns=measured.monotonic_ns,
            peer_proc_dev=measured.peer_proc_dev,
            peer_proc_ino=measured.peer_proc_ino,
            peer_ns_dev=measured.peer_ns_dev,
            peer_ns_ino=measured.peer_ns_ino,
        )

    def begin_clock_observation(
        self, peer: tuple[int, int, int], nonce: str, *, deadline_ns: int, cleanup_deadline_ns: int
    ) -> _ClockReplyOperation:
        if self.account_homes is None or self.clock_limits is None:
            raise helper.HeldError("native IMAGE clock composition unavailable")
        operation = self.account_homes.begin_measure_peer(
            *peer, deadline_ns=deadline_ns, cleanup_deadline_ns=cleanup_deadline_ns
        )
        return _ClockReplyOperation(operation, nonce)

    def _status(self, value: dict[str, object], row: _Profile) -> helper.Launch:
        value = _mapping(
            value,
            frozenset(
                {
                    "helper_mode",
                    "provider",
                    "kind",
                    "system",
                    "prompt",
                    "schema_id",
                    "schema",
                    "timeout_ms",
                }
            ),
        )
        if (
            value["helper_mode"] != "CALL"
            or value["kind"] != "STATUS"
            or any(_text(value[name]) for name in ("system", "prompt", "schema_id", "schema"))
        ):
            raise helper.HelperError("frozen STATUS carries data")
        argv = dict(row.commands).get("STATUS")
        if not argv or any(
            "model" in _SUBSTITUTION.findall(text)
            for text in (*argv, *(text for _name, text in row.env))
        ):
            raise helper.HeldError("model-free frozen STATUS command unavailable")
        timeout = min(
            cast("int", row.timeout),
            helper.CLOUD_CEILING_MS,
            _integer(value["timeout_ms"], helper.CLOUD_CEILING_MS),
        )
        return helper.Launch(
            row.provider,
            row.uid,
            row.binary,
            _HOME_ROOT / row.provider.removesuffix("_cli"),
            row.pin,
            timeout,
            row.account,
            "CALL",
            "STATUS",
            protocol_version=self.protocol_version,
        )

    def status_timeout(self, launch: helper.Launch) -> int:
        owner, context = self.account_homes, launch.account_context
        if (
            owner is None
            or type(context) is not accounts.AccountContext
            or launch.mode != "CALL"
            or launch.kind != "STATUS"
            or launch.model
        ):
            raise helper.HeldError("native STATUS account owner required")
        try:
            remaining = owner.status_remaining_ms(context)
        except (accounts.AccountError, OSError):
            raise helper.HeldError("STATUS context unavailable before spawn") from None
        return min(
            _integer(launch.timeout_ms, helper.CLOUD_CEILING_MS),
            cast("int", self._selected(launch.provider).timeout),
            _integer(remaining, helper.CLOUD_CEILING_MS),
        )

    def status_fence(self, launch: helper.Launch) -> None:
        # Called after process/UID/stage cleanup but before a successful STATUS
        # receipt, while the acknowledged lease and actual custody FDs remain held.
        owner, context, custody = self.account_homes, launch.account_context, launch.home_custody
        if (
            owner is None
            or type(context) is not accounts.AccountContext
            or not isinstance(custody, accounts.HomeIdentity)
        ):
            raise helper.HeldError("native STATUS custody required")
        self.verify_tree(launch)
        try:
            owner.check_status(context, custody)
        except (accounts.AccountError, OSError):
            raise helper.HeldError("STATUS post-run context or claim changed") from None
        helper._require_home(launch)  # noqa: SLF001 -- same IMAGE custody judge.
        helper._require_account(launch)  # noqa: SLF001 -- metadata only, never reads credentials.

    def _call(self, value: dict[str, object], row: _Profile) -> helper.Launch:
        required = frozenset(
            {"helper_mode", "provider", "kind", "model", "system", "prompt", "schema_id", "schema"}
        )
        if value.get("kind") == "VERSION" and "model" not in value:
            # Local installation facts need no HUMAN model choice. Only this exact
            # private frozen-command shape may omit the field; no fallback model.
            value = _mapping(value, required - {"model"}, frozenset({"timeout_ms"}))
            kind, model = "VERSION", ""
        else:
            value = _mapping(value, required, frozenset({"timeout_ms"}))
            kind, model = _text(value["kind"]), _token(value["model"])
            if kind not in _KINDS or re.fullmatch(row.model_pattern, model) is None:
                raise helper.HelperError("call kind or model refused")
        system = _text(value["system"], _MAX_SYSTEM).encode("utf-8")
        prompt = _text(value["prompt"], _MAX_PROMPT).encode("utf-8")
        schema = _text(value["schema"], _MAX_SCHEMA).encode("utf-8")
        schema_id = _text(value["schema_id"])
        if kind in {"STATUS", "VERSION"}:
            if system or prompt or schema or schema_id or kind not in dict(row.commands):
                raise helper.HelperError("frozen probe carries data or lacks a command")
            if kind == "VERSION" and any(
                "model" in _SUBSTITUTION.findall(text)
                for text in (
                    *dict(row.commands)[kind],
                    *(text for _name, text in row.env),
                )
            ):
                raise helper.HelperError("frozen VERSION depends on a model")
        else:
            if not prompt or not system or schema_id not in self.schemas[kind]:
                raise helper.HelperError("prompt or admitted schema absent")
            _schema_bytes(schema)
            if row.prompt_via == "ARGV" and len(prompt) >= helper.ARG_BYTES_LIMIT:
                raise helper.HelperError("PROMPT_TOO_LARGE")
        ceiling = {"FORECASTER": 150000, "ADVISOR": 150000, "FINAL": 210000}.get(
            kind, helper.CLOUD_CEILING_MS
        )
        timeout = min(cast("int", row.timeout), ceiling)
        if "timeout_ms" in value:
            timeout = min(timeout, _integer(value["timeout_ms"], helper.CLOUD_CEILING_MS))
        account = () if kind in {"STATUS", "VERSION"} else row.account
        return helper.Launch(
            row.provider,
            row.uid,
            row.binary,
            _HOME_ROOT / row.provider.removesuffix("_cli"),
            row.pin,
            timeout,
            account,
            "CALL",
            kind,
            model,
            system,
            prompt,
            schema,
            protocol_version=self.protocol_version,
        )

    def verify_tree(self, launch: helper.Launch) -> None:
        self._current()
        row = self._selected(launch.provider)
        home = _HOME_ROOT / row.provider.removesuffix("_cli")
        if launch.account_context is not None:
            context = launch.account_context
            if self.account_homes is None or type(context) is not accounts.AccountContext:
                raise helper.HeldError("native account operation owner unavailable")
            try:
                self.account_homes.check_context(context)
                if launch.home_custody is not None:
                    launch.home_custody.check()
            except accounts.AccountHeldError:
                raise helper.HeldError("Core account operation unavailable") from None
            except (accounts.AccountError, OSError):
                raise helper.AccountMetadataRefusedError("account operation changed") from None
            home = home / "accounts" / context.account_id / "home"
            if (
                context.provider != launch.provider
                or context.mode != launch.mode
                or (
                    launch.mode == "CALL"
                    and (context.kind, context.model) != (launch.kind, launch.model)
                )
            ):
                raise helper.HelperError("launch account context differs")
        elif launch.mode != "CALL" or launch.kind != "VERSION":
            raise helper.HeldError("unbound credential launch refused")
        if (
            launch.binary != row.binary
            or launch.cli_uid != row.uid
            or launch.tree_sha256 != row.pin
            or launch.home != home
        ):
            raise helper.HelperError("launch no longer matches approved profile")
        if (
            tree_sha256(row.binary.parent.parent) != row.pin
            or not row.binary.lstat().st_mode & 0o111
        ):
            raise helper.HelperError("installed CLI tree differs from approved pin")

    def render(self, launch: helper.Launch, paths: helper.RunPaths) -> helper.Invocation:
        self._current()
        row = self._selected(launch.provider)
        if launch.provider == "agy_cli":
            if not isinstance(row.settings, str):
                raise helper.HeldError("approved agy settings row absent")
            try:
                _write_settings(launch, row.settings)
            except (OSError, helper.HelperError, ValueError):
                raise helper.HelperError("SETTINGS_REFUSED") from None
        timeout = cast("int", launch.timeout_ms)
        values = {
            "provider": row.provider,
            "version": row.version,
            "home": str(launch.home),
            "tmp": str(paths.temporary),
            "cwd": str(paths.cwd),
            "model": launch.model,
            "prompt": launch.prompt.decode("utf-8"),
            "system_file": str(paths.inputs / "system.txt"),
            "schema_file": str(paths.inputs / "schema.json"),
            "schema_json": launch.schema.decode("ascii"),
            "api_timeout_ms": str(max(1, timeout - 2000)),
            "print_timeout": str(max(1, timeout // 1000 - 2)),
        }
        command = (
            launch.kind
            if launch.mode == "CALL" and launch.kind in {"STATUS", "VERSION"}
            else launch.mode
        )
        argv = row.argv if command == "CALL" else dict(row.commands).get(command)
        if argv is None:
            raise helper.HeldError("frozen command unavailable")
        env = tuple((name, _render(text, values)) for name, text in row.env)
        if launch.mode != "CALL":
            env = tuple((name, "xterm-256color" if name == "TERM" else text) for name, text in env)
        if launch.mode == "LOGIN" and launch.provider in {"kimi_cli", "copilot_cli"}:
            _initialize_prepared_settings(launch, row.settings)
        _prepared_settings(launch, row.settings, env)
        return helper.Invocation(
            tuple(_render(arg, values) for arg in argv),
            env,
            launch.system,
            launch.prompt,
            launch.schema,
        )

    @property
    def helper_module(self) -> ModuleType:
        return cast("ModuleType", helper)

    @property
    def accounts_module(self) -> ModuleType:
        return cast("ModuleType", accounts)

    @property
    def operation_module(self) -> ModuleType:
        name = "brain_account_operations"
        if name not in sys.modules:
            path = Path(__file__).absolute().with_name(name + ".py")
            helper._root_file(path)  # noqa: SLF001 -- Same protected IMAGE sibling loader.
            specification = importlib.util.spec_from_file_location(name, path)
            if specification is None or specification.loader is None:
                raise helper.HeldError("Root account operation loader unavailable")
            module = importlib.util.module_from_spec(specification)
            sys.modules[name] = module
            try:
                specification.loader.exec_module(module)
            except BaseException:
                sys.modules.pop(name, None)
                raise
        return sys.modules[name]

    def account_operation_approved_tree_pin(self, provider: str) -> str:
        """Approved expected pin from this same verified release; not an observation."""
        self._current()
        return cast("str", self._selected(provider).pin)

    def account_operation_profile(
        self, provider: str
    ) -> operations.RegisteredAccountOperationProfile | None:
        self._current()
        matches = [item for item in self.profiles if item.provider == provider]
        if len(matches) != 1:
            raise helper.HelperError("unknown account operation provider")
        selected = matches[0]
        table = tomllib.loads(self._table.decode("utf-8"), parse_float=_no_float)
        row = next(item for item in table["profiles"] if item["provider"] == provider)
        if "account_operation_timeout_ms" in row:
            timeout = row["account_operation_timeout_ms"]
            if type(timeout) is not int or not 1 <= timeout <= _ACCOUNT_OPERATION_MAX_MS:
                raise helper.HelperError("malformed approved account operation budget")
        if "account_operation_registration" not in row:
            return None
        module = self.operation_module
        registration = row["account_operation_registration"]
        if type(registration) is not dict:
            raise helper.HelperError("malformed approved account operation registration")
        captured_version = registration.get("cli_version")
        # Validate the complete old capture on its OWN version before compatibility.
        _purposes, logout, verifier = module.validated_registration(
            provider, captured_version, registration
        )
        # Missing budget cannot hide a present registration's unapproved command.
        if tuple(logout["argv"]) != dict(selected.commands).get("LOGOUT") or tuple(
            verifier["status_argv"]
        ) != dict(selected.commands).get("STATUS"):
            raise helper.HeldError("captured account commands differ from installed table")
        if "account_operation_timeout_ms" not in row:
            return None
        profile = module.registered_profile(provider, captured_version, row)
        current_source = self._operation_source_sha256()
        if (
            captured_version != selected.version
            or profile.verifier["parser_source_sha256"] != current_source
        ):
            return None
        return cast("operations.RegisteredAccountOperationProfile", profile)

    def _operation_source_sha256(self) -> str:
        """Hash only actual protected sibling bytes; a supplied digest is not authority."""
        module = self.operation_module
        path = Path(__file__).absolute().with_name("brain_account_operations.py")
        if module.__file__ != str(path):
            raise helper.HeldError("Root verifier source path refused")
        helper._root_file(path)  # noqa: SLF001 -- Existing protected IMAGE source guard.
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            before = os.fstat(descriptor)
            identity = _file_identity(before)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != 0
                or before.st_gid != 0
                or before.st_nlink != 1
                or stat.S_IMODE(before.st_mode) != _OPERATION_SOURCE_MODE
                or identity != _file_identity(path.lstat())
            ):
                raise helper.HeldError("Root verifier source custody refused")
            result = hashlib.sha256()
            while part := os.read(descriptor, _READ_CHUNK):
                result.update(part)
            if (
                _file_identity(os.fstat(descriptor)) != identity
                or _file_identity(path.lstat()) != identity
            ):
                raise helper.HeldError("Root verifier source changed during read")
            helper._root_file(path)  # noqa: SLF001 -- Retain protected ancestry after read.
            return result.hexdigest()
        finally:
            os.close(descriptor)

    def require_account_operation_profile(
        self, provider: str
    ) -> operations.RegisteredAccountOperationProfile:
        profile = self.account_operation_profile(provider)
        if profile is None:
            raise helper.HeldError("approved captured account operation unavailable")
        self._selected(provider)
        return profile

    def resolve_account_operation(
        self, value: Mapping[str, object]
    ) -> operations.OwnedAccountOperationLaunch:
        self._current()
        module = self.operation_module
        if (
            type(value) is not dict
            or set(value) != {"format", "request", "core_dispatch_claim_sha256"}
            or value["format"] != "helper.account-operation.request.v1"
        ):
            raise helper.HelperError("invalid Root account operation request")
        request = module.request(value["request"])
        claim = value["core_dispatch_claim_sha256"]
        if type(claim) is not str or _PIN.fullmatch(claim) is None:
            raise helper.HelperError("invalid Core dispatch claim")
        try:
            profile = self.require_account_operation_profile(request["provider_id"])
        except (module.OperationRefusedError, helper.HeldError):
            profile = None
        if profile is not None and request["purpose"] not in profile.purposes:
            profile = None
        return cast(
            "operations.OwnedAccountOperationLaunch",
            module.OwnedAccountOperationLaunch(self, MappingProxyType(request), claim, profile),
        )

    def account_operation_not_started(
        self, value: Mapping[str, object], reason: str
    ) -> dict[str, object]:
        """Only the native Root dispatcher's pre-child refusal uses this DATA encoder."""
        helper._root_main()  # noqa: SLF001 -- Existing native Root/main-thread guard.
        if reason not in {"ACCOUNT_BUSY", "PROFILE_HELD"}:
            raise helper.HelperError("unknown pre-child refusal")
        module = self.operation_module
        request = module.request(value["request"])
        claim = value["core_dispatch_claim_sha256"]
        if type(claim) is not str or _PIN.fullmatch(claim) is None:
            raise helper.HelperError("invalid refused dispatch claim")
        terminal = {
            k: v
            for k, v in request.items()
            if k
            not in {
                "account_operation_version",
                "action",
                "boot_id",
                "time_namespace",
                "issued_mono_ns",
                "expires_mono_ns",
            }
        }
        terminal.update(
            format="helper.account-operation.exit.v1",
            core_dispatch_claim_sha256=claim,
            root_claim_id=None,
            root_claim_sha256=None,
            disposition="REFUSED",
            effect="NONE_PROVEN",
            cleanup="NOT_STARTED",
            reason=reason,
            phases=[],
            home_custody_sha256=None,
            home_outcome="UNCHANGED",
        )
        return cast("dict[str, object]", terminal)

    def _operation_public_bytes(self, name: str) -> bytes:
        if name not in {"providers.json", "account-operation-policy.json"}:
            raise helper.HeldError("unregistered account policy path")
        path = Path("/run/trader-brain-installed")
        parent = accounts._open_root(path, 0o755)  # noqa: SLF001 -- Reuse native Root directory custody.
        try:
            before = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != 0
                or before.st_gid != 0
                or stat.S_IMODE(before.st_mode) != accounts._IMMUTABLE_MODE  # noqa: SLF001 -- Existing immutable-file mode.
                or before.st_nlink != 1
            ):
                raise helper.HeldError("account policy public file custody refused")
            raw = _protected_bytes(path / name, 65536)
            if _file_identity(before) != _file_identity(
                os.stat(name, dir_fd=parent, follow_symlinks=False)
            ) or accounts._directory_identity(path.lstat()) != accounts._directory_identity(  # noqa: SLF001 -- Same native directory identity.
                os.fstat(parent)
            ):
                raise helper.HeldError("account policy directory or file changed")
            return raw
        finally:
            os.close(parent)

    def validate_operation_policy(  # noqa: C901, PLR0912, PLR0915 -- One native two-file installation/policy fence.
        self,
        launch: operations.OwnedAccountOperationLaunch,
        context: Mapping[str, object],
        stamp: accounts.KernelStamp,
    ) -> None:
        self._current()
        module = self.operation_module
        profile = self.require_account_operation_profile(cast("str", launch.request["provider_id"]))
        if profile != launch.profile:
            raise helper.HeldError("account operation registration changed")
        installation = self._operation_public_bytes("providers.json")
        raw = self._operation_public_bytes("account-operation-policy.json")
        if self._operation_public_bytes("providers.json") != installation:
            raise helper.HeldError("installation changed during account policy read")
        envelope = module.decode(raw)
        if (
            set(envelope)
            != {
                "format",
                "boot_id",
                "time_namespace",
                "published_mono_ns",
                "installation_projection_sha256",
                "policy",
                "policy_sha256",
            }
            or envelope["format"] != "brain.account-operation.policy.v1"
        ):
            raise helper.HeldError("account policy envelope refused")
        observed = module.decode(installation)
        if observed.get("format") != "brain.installation.v1" or envelope[
            "installation_projection_sha256"
        ] != module.digest(installation):
            raise helper.HeldError("account policy installation binding refused")
        for document in (observed, envelope):
            published = document.get("published_mono_ns")
            if (
                (document.get("boot_id"), document.get("time_namespace"))
                != (stamp.boot_id, stamp.time_namespace)
                or type(published) is not int
                or not 0 <= published <= stamp.monotonic_ns
            ):
                raise helper.HeldError("account policy clock refused")
            age = observed.get("observation_max_age_ms")
            if (
                type(age) is not int
                or not 1 <= age <= 2**63 - 1
                or stamp.monotonic_ns - published > age * 1000000
            ):
                raise helper.HeldError("account policy stale")
        body = envelope["policy"]
        if (
            type(body) is not dict
            or set(body) != {"format", "release", "providers"}
            or body["format"] != "brain.account-operation.policy-body.v1"
            or module.digest(module.canonical(body)) != envelope["policy_sha256"]
            or envelope["policy_sha256"] != context["budget_policy_sha256"]
        ):
            raise helper.HeldError("account policy body refused")
        receipt = cast("dict[str, object]", _json(self._receipt))
        release = body["release"]
        expected = {k: v for k, v in receipt.items() if k != "format"}
        expected["receipt_sha256"] = module.digest(self._receipt)
        if release != expected or observed.get("release") != release:
            raise helper.HeldError("account policy release changed")
        rows, observations = body["providers"], observed.get("observations")
        if type(rows) is not list or type(observations) is not list:
            raise helper.HeldError("account policy provider rows refused")
        provider = cast("str", launch.request["provider_id"])
        selected = self._selected(provider)
        matches = [row for row in rows if type(row) is dict and row.get("provider_id") == provider]
        measured = [
            row for row in observations if type(row) is dict and row.get("provider_id") == provider
        ]
        if len(matches) != 1 or len(measured) != 1:
            raise helper.HeldError("account policy provider missing")
        row, native = matches[0], measured[0]
        sampled = native.get("measured_mono_ns")
        published = observed["published_mono_ns"]
        age = observed["observation_max_age_ms"]
        if (
            native.get("format") != "brain.startup.v1"
            or any(native.get(k) != v for k, v in expected.items())
            or type(sampled) is not int
            or not 0 <= sampled <= published
            or published - sampled > age * 1000000
        ):
            raise helper.HeldError("account policy observation stale or foreign")
        expected_row = {
            "provider_id": provider,
            "runner_uid": selected.uid + 30,
            "cli_uid": selected.uid,
            "cli_version": selected.version,
            "tree_pin_sha256": selected.pin,
            "tree_sha256": selected.pin,
            "purposes": list(profile.purposes),
            "account_operation_timeout_ms": profile.timeout_ms,
            "logout_registration_sha256": profile.logout_sha256,
            "verifier_registration_sha256": profile.verifier_sha256,
        }
        if row != expected_row or any(
            native.get(k) != expected_row[k]
            for k in (
                "provider_id",
                "runner_uid",
                "cli_uid",
                "cli_version",
                "tree_pin_sha256",
                "tree_sha256",
            )
        ):
            raise helper.HeldError("account policy observed identity changed")
        if context["cli_version"] != selected.version or context["tree_sha256"] != selected.pin:
            raise helper.HeldError("account operation installation changed")
        launch_check = helper.Launch(
            provider,
            selected.uid,
            selected.binary,
            _HOME_ROOT / provider.removesuffix("_cli"),
            selected.pin,
            profile.timeout_ms,
            kind="VERSION",
        )
        self.verify_tree(launch_check)


def _status_request(request: bytes, value: dict[str, object]) -> None:
    expected = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    if not 0 < len(request) <= accounts.CONTEXT_CAP or request != expected:
        raise helper.HelperError("STATUS requires bounded canonical metadata")


def _render(template: str, values: dict[str, str]) -> str:
    def substitute(match: re.Match[str]) -> str:
        if match[1] not in values:
            raise helper.HelperError("unresolved approved template")
        return values[match[1]]

    return _SUBSTITUTION.sub(substitute, template)


def _schema_bytes(data: bytes) -> None:
    if not data or not data.isascii():
        raise helper.HelperError("schema must be an ASCII JSON object")
    _json_object(data)


def _json_object(data: bytes) -> dict[str, object]:
    depth = 0
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        raise helper.HelperError("invalid JSON UTF-8") from None
    for character in _JSON_STRING.sub("", text):
        if character in "[{":
            depth += 1
            if depth > _MAX_DEPTH:
                raise helper.HelperError("schema nesting exceeds bound")
        elif character in "]}":
            depth -= 1
    try:
        value: object = json.loads(data, object_pairs_hook=_pairs, parse_constant=_no_float)
    except (ValueError, RecursionError):
        raise helper.HelperError("invalid schema JSON") from None
    if type(value) is not dict:
        raise helper.HelperError("schema must be an object")
    return cast("dict[str, object]", value)


def _private_directory(descriptor: int, uid: int) -> None:
    details = os.fstat(descriptor)
    if (
        not stat.S_ISDIR(details.st_mode)
        or details.st_uid != uid
        or stat.S_IMODE(details.st_mode) != _PRIVATE_MODE
    ):
        raise helper.HelperError("SETTINGS_REFUSED")


def _settings_path_matches(parent: int, name: str, identity: tuple[int, ...]) -> bool:
    try:
        details = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except OSError:
        return False
    return identity == _file_identity(details)


def _settings_open(parent: int, name: str, uid: int) -> tuple[int, tuple[int, ...]] | None:
    """One shared metadata/custody verifier; callers own the returned descriptor."""
    try:
        descriptor = os.open(
            name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=parent
        )
    except FileNotFoundError:
        return None
    try:
        before = os.fstat(descriptor)
        identity = _file_identity(before)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != uid
            or before.st_nlink != 1
            or stat.S_IMODE(before.st_mode) != _SETTINGS_MODE
            or before.st_size > _MAX_SETTINGS
            or not _settings_path_matches(parent, name, identity)
        ):
            raise helper.HelperError("SETTINGS_REFUSED")  # noqa: TRY301 - close the owned FD on every validation failure.
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor, identity


def _settings_bytes(parent: int, name: str, uid: int) -> bytes | None:
    opened = _settings_open(parent, name, uid)
    if opened is None:
        return None
    descriptor, identity = opened
    try:
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(_MAX_SETTINGS + 1)
        if (
            identity != _file_identity(os.fstat(descriptor))
            or not _settings_path_matches(parent, name, identity)
            or len(data) > _MAX_SETTINGS
        ):
            raise helper.HelperError("SETTINGS_REFUSED")
        return data
    finally:
        os.close(descriptor)


def _settings_read(parent: int, name: str, uid: int) -> dict[str, object]:
    data = _settings_bytes(parent, name, uid)
    return {} if data is None else _json_object(data)


def _prepared_module(tag: str) -> ModuleType:
    """Load the canonical pure policy from a fixed protected IMAGE sibling only."""
    if tag in _PREP_MODULES:
        return _PREP_MODULES[tag]
    name = _PREP_SIBLINGS[tag]
    path = Path(__file__).absolute().with_name(name)
    helper._root_file(path)  # noqa: SLF001 - same fixed IMAGE sibling custody as _load_accounts.
    specification = importlib.util.spec_from_file_location(name.removesuffix(".py"), path)
    if specification is None or specification.loader is None:
        raise helper.HeldError("PRECALL_POLICY_UNAVAILABLE")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    _PREP_MODULES[tag] = module
    return module


def _policy_identity(parent: int, name: str) -> tuple[int, ...] | None:
    try:
        return _file_identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
    except FileNotFoundError:
        return None


def _policy_document(
    launch: helper.Launch,
    tag: str,
    member: str,
    owned: list[int],
    observations: list[tuple[int, str, tuple[int, ...] | None]],
) -> bytes | None:
    """Read one fixed source, retaining anchored identities and ENOENT observations."""
    parts = _POLICY_FILES[tag, member]
    parent = os.open(launch.home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    owned.append(parent)
    _private_directory(parent, launch.cli_uid)
    for name in parts[:-1]:
        identity = _policy_identity(parent, name)
        try:
            child = os.open(
                name,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=parent,
            )
        except FileNotFoundError:
            if identity is not None:
                raise helper.HeldError("PRECALL_POLICY_CHANGED") from None
            observations.append((parent, name, None))
            return None
        owned.append(child)
        _private_directory(child, launch.cli_uid)
        if identity != _file_identity(os.fstat(child)):
            raise helper.HeldError("PRECALL_POLICY_CHANGED")
        observations.append((parent, name, identity))
        parent = child
    name = parts[-1]
    identity = _policy_identity(parent, name)
    data = _settings_bytes(parent, name, launch.cli_uid)
    if (data is None) != (identity is None) or _policy_identity(parent, name) != identity:
        raise helper.HeldError("PRECALL_POLICY_CHANGED")
    observations.append((parent, name, identity))
    return data


def _plugin_projection(raw: dict[str, object]) -> dict[str, object]:
    if "plugins" not in raw:
        return {}
    plugins = raw["plugins"]
    if not isinstance(plugins, list):
        return {"plugins": plugins}
    projected: list[object] = []
    for entry in plugins:
        if isinstance(entry, Mapping):
            projected.append({"enabled": entry["enabled"]} if "enabled" in entry else {})
        else:
            projected.append(entry)
    return {"plugins": projected}


def _initial_settings_bytes(tag: str) -> bytes:
    """New-file policy constants only; never serialize an existing account config."""
    module = _prepared_module(tag)
    if tag == "kimi.pre-call.v1":
        lines = ["telemetry = false", "hooks = []"]
        for tool in sorted(module._REQUIRED_DENIALS):  # noqa: SLF001 - canonical pure policy is the deny-set authority.
            lines.extend(
                ("", "[[permission.rules]]", 'decision = "deny"', "pattern = " + json.dumps(tool))
            )
        data = ("\n".join(lines) + "\n").encode("ascii")
    else:
        data = (
            json.dumps(dict(module.REQUIRED_SETTINGS), sort_keys=True, separators=(",", ":")) + "\n"
        ).encode("ascii")
    if len(data) > _MAX_SETTINGS:
        raise helper.HeldError("PRECALL_POLICY_TOO_LARGE")
    return data


def _publish_initial_policy(parent: int, temporary: str, name: str) -> bool:
    """Distinguish only the existing primitive's actual NOREPLACE collision."""
    try:
        accounts._rename_new(parent, temporary, name)  # noqa: SLF001 - reuse the existing NOREPLACE primitive.
    except accounts.AccountHeldError as error:
        if error.args == ("ACCOUNT_RECORD_ALREADY_EXISTS",):
            return False
        raise
    return True


def _sync_existing_policy(parent: int, name: str, uid: int) -> None:
    """Settle current inode durability by metadata only, without reading its bytes."""
    opened = _settings_open(parent, name, uid)
    if opened is None:
        raise helper.HeldError("PRECALL_POLICY_CHANGED")
    descriptor, identity = opened
    try:
        os.fsync(descriptor)
        if _file_identity(os.fstat(descriptor)) != identity or not _settings_path_matches(
            parent, name, identity
        ):
            raise helper.HeldError("PRECALL_POLICY_CHANGED")
    finally:
        try:
            os.close(descriptor)
        except OSError as error:
            raise helper.CleanupFailedError("PRECALL_POLICY_CLEANUP_UNCONFIRMED") from error


def _initialization_cleanup(
    owned: list[int],
    descriptor: int | None,
    parent: int | None,
    temporary: str | None,
    primary: BaseException | None,
) -> None:
    failures: list[BaseException] = []
    if temporary is not None and parent is not None and descriptor is not None:
        try:
            named = os.stat(temporary, dir_fd=parent, follow_symlinks=False)
            opened = os.fstat(descriptor)
            if (named.st_dev, named.st_ino) != (opened.st_dev, opened.st_ino):
                failures.append(helper.HelperError("PRECALL_POLICY_TEMPORARY_CHANGED"))
            else:
                os.unlink(temporary, dir_fd=parent)
                os.fsync(parent)
        except BaseException as error:  # noqa: BLE001 - finish all owned closes even after repeated cancellation.
            failures.append(error)
    descriptors = ([descriptor] if descriptor is not None else []) + list(reversed(owned))
    for item in descriptors:
        try:
            os.close(item)
        except BaseException as error:  # noqa: BLE001 - cancellation cannot skip remaining owned closes.
            failures.append(error)
    if failures:
        causes = ([primary] if primary is not None else []) + failures
        raise helper.CleanupFailedError(
            "PRECALL_POLICY_CLEANUP_UNCONFIRMED"
        ) from BaseExceptionGroup("owned policy initialization cleanup failed", causes)


def _initialize_prepared_settings(
    launch: helper.Launch, selected: str | _ReadonlySettingsPolicy | None
) -> None:
    """LOGIN only: create absent policy without replacing or reading existing config."""
    if launch.mode != "LOGIN" or not isinstance(selected, _ReadonlySettingsPolicy):
        raise helper.HeldError("PRECALL_POLICY_UNAVAILABLE")
    owned: list[int] = []
    descriptor: int | None = None
    parent: int | None = None
    temporary: str | None = None
    published = False
    primary: BaseException | None = None
    try:
        helper._require_home(launch)  # noqa: SLF001 - actual lease owner already retained custody.
        relative = "/".join(_POLICY_FILES[selected.policy, "config"])
        parent = _settings_parent(launch, relative, owned)
        name = Path(relative).name
        if _policy_identity(parent, name) is not None:
            _sync_existing_policy(parent, name, launch.cli_uid)
        else:
            data = _initial_settings_bytes(selected.policy)
            temporary = ".prepared-policy-" + secrets.token_hex(16)
            descriptor = os.open(
                temporary,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,
                dir_fd=parent,
            )
            os.fchown(descriptor, launch.cli_uid, launch.cli_uid)
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "wb", closefd=False) as stream:
                stream.write(data)
                stream.flush()
            os.fsync(descriptor)
            if _publish_initial_policy(parent, temporary, name):
                temporary = None
                published = True
                if _policy_identity(parent, name) != _file_identity(os.fstat(descriptor)):
                    raise helper.HeldError("PRECALL_POLICY_CHANGED")  # noqa: TRY301 - retain postpublication debt and owned cleanup.
            else:
                _sync_existing_policy(parent, name, launch.cli_uid)
        for item in reversed(owned):
            os.fsync(item)
        helper._require_home(launch)  # noqa: SLF001 - verify the same account after publication/fsync.
    except BaseException as error:
        primary = error
        if isinstance(error, helper.CleanupFailedError):
            raise
        if published:
            raise helper.CleanupFailedError("PRECALL_POLICY_DURABILITY_UNCONFIRMED") from error
        if isinstance(error, (OSError, ValueError, helper.HelperError, AttributeError)):
            raise helper.HeldError("PRECALL_POLICY_INITIALIZATION_REFUSED") from None
        raise
    finally:
        _initialization_cleanup(owned, descriptor, parent, temporary, primary)


def _prepared_settings(
    launch: helper.Launch,
    selected: str | _ReadonlySettingsPolicy | None,
    env: tuple[tuple[str, str], ...],
) -> None:
    """Account policy only; no capture, hook-conformance or execution-admission claim."""
    if launch.provider not in {"kimi_cli", "copilot_cli"}:
        return
    # VERSION is the original unbound bootstrap probe. Frozen env is still enforced
    # by _environment; actual pinned --version behavior remains unqualified.
    if launch.mode == "CALL" and launch.kind == "VERSION":
        return
    if not isinstance(selected, _ReadonlySettingsPolicy):
        raise helper.HeldError("PRECALL_POLICY_UNAVAILABLE")
    owned: list[int] = []
    observations: list[tuple[int, str, tuple[int, ...] | None]] = []
    try:
        helper._require_home(launch)  # noqa: SLF001 - reuse actual leased HOME custody.
        raw = _policy_document(launch, selected.policy, "config", owned, observations)
        if raw is None:
            raise helper.HeldError("PRECALL_POLICY_UNAVAILABLE")
        module = _prepared_module(selected.policy)
        settings: dict[str, object]
        if launch.provider == "kimi_cli":
            loaded = tomllib.loads(raw.decode("utf-8"))
            settings = {
                name: loaded[name]
                for name in ("telemetry", "permission", "hooks")
                if name in loaded
            }
            plugin_raw = _policy_document(launch, selected.policy, "plugins", owned, observations)
            plugin_store = (
                {"version": 1, "plugins": []}
                if plugin_raw is None
                else _plugin_projection(_json_object(plugin_raw))
            )
            refusal: object = module.call_refusal(
                settings, home=launch.home, plugin_store=plugin_store, env=dict(env)
            )
        else:
            loaded = _json_object(raw)
            settings = {
                name: loaded[name] for name in ("autoUpdate", "disableAllHooks") if name in loaded
            }
            refusal = module.call_refusal(launch.home, settings, env=dict(env))
        if refusal is not None:
            raise helper.HeldError("PRECALL_POLICY_REFUSED")
        for parent, name, identity in observations:
            if _policy_identity(parent, name) != identity:
                raise helper.HeldError("PRECALL_POLICY_CHANGED")
        helper._require_home(launch)  # noqa: SLF001 - source absence and custody recheck together.
    except (OSError, ValueError, RecursionError, helper.HelperError):
        raise helper.HeldError("PRECALL_POLICY_REFUSED") from None
    finally:
        helper._close(owned)  # noqa: SLF001 - existing bounded owned-FD cleanup.


def _settings_parent(launch: helper.Launch, relative: str, owned: list[int]) -> int:
    parent = os.open(launch.home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    owned.append(parent)
    _private_directory(parent, launch.cli_uid)
    for part in Path(relative).parts[:-1]:
        try:
            os.mkdir(part, mode=_PRIVATE_MODE, dir_fd=parent)
            created = True
        except FileExistsError:
            created = False
        child = os.open(
            part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
        )
        owned.append(child)
        if created:
            os.fchown(child, launch.cli_uid, launch.cli_uid)
            os.fchmod(child, _PRIVATE_MODE)
        _private_directory(child, launch.cli_uid)
        parent = child
    return parent


def _write_settings(launch: helper.Launch, relative: str) -> None:
    """Only agy's declared settings file; never opens its authentication file."""
    if (
        launch.provider != "agy_cli"
        or launch.cli_uid != _AGY_UID
        or relative != ".gemini/antigravity-cli/settings.json"
    ):
        raise helper.HelperError("SETTINGS_REFUSED")
    helper._require_home(launch)  # noqa: SLF001 - shared IMAGE custody, including bound HOME.
    owned: list[int] = []
    temporary: str | None = None
    try:
        parent = _settings_parent(launch, relative, owned)
        name = Path(relative).name
        value = _settings_read(parent, name, launch.cli_uid)
        value.update(_SETTINGS_OVERRIDES)
        data = json.dumps(
            value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("ascii")
        if len(data) > _MAX_SETTINGS:
            raise helper.HelperError("SETTINGS_REFUSED")
        candidate = ".settings-" + secrets.token_hex(16)
        descriptor = os.open(
            candidate,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=parent,
        )
        temporary = candidate
        owned.append(descriptor)
        os.fchown(descriptor, launch.cli_uid, launch.cli_uid)
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(data)
            stream.flush()
            os.fsync(descriptor)
        os.replace(temporary, name, src_dir_fd=parent, dst_dir_fd=parent)
        temporary = None
        os.fsync(parent)
        if _settings_read(parent, name, launch.cli_uid) != value:
            raise helper.HelperError("SETTINGS_REFUSED")
    finally:
        try:
            if temporary is not None:
                os.unlink(temporary, dir_fd=parent)
        finally:
            helper._close(owned)  # noqa: SLF001 - shared IMAGE owned-descriptor cleanup.
