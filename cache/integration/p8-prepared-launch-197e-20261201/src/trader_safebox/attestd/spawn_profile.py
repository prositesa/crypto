"""Pure SAFE_BOX launch-profile admission (.cache/si-design/PLAN.md 4.7, SI6A; Phase 6).

Brain AMENDMENT 6 moves launch policy out of bot-owned runners. These functions accept bytes
already authenticated by the future release loader; they do not authenticate a release, read a
file, build a process, consume a slot or attest output. Missing release/tree/timeout facts stay
held. The future server/helper must enforce these same limits on the bytes/process it owns.

P78-2 R3 adds per-profile rows that the IMAGE helper and attestd will use: the frozen status,
version, sign-in and sign-out commands, the account entries the root helper checks with
``lstat`` (D1: custody facts, never a credential read here), the stderr cap, and the table of
schema ids each call kind may carry (G3 placement S2: core supplies the schema id and bytes,
attestd only admits the ids listed here and binds the bytes it writes). Credential file names
live only in the data table, never as literals in this module. P78-2 R4 adds the five forbidden
environment prefixes of brain plan 5.2 (B5) and keeps the stricter ``_TOKEN`` and upper-case
rules.
"""

import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Final, cast

from trader_safebox import wire

MAX_PROFILE_BYTES: Final = 64 * 1024
ARGV_PROMPT_LIMIT_BYTES: Final = 131_072 - 4_096
STDERR_CAP_BYTES: Final = 256 * 1024
"""Brain plan 5.2: stderr is capped at 256 KiB (stdout 4 MiB is ``raw_output_cap_bytes``)."""
SIGN_IN_TTL_MS: Final = 900_000
SIGN_IN_IDLE_MS: Final = 600_000
"""Brain plan B6: a sign-in session lives at most 900 s and 600 s without output."""
MAX_ACCOUNT_ENTRIES: Final = 4
ACCOUNT_DIR_MODE: Final = 0o700
ACCOUNT_FILE_MODES: Final = frozenset({0o600, 0o400})
_MAX_TEXT: Final = 16 * 1024
_MAX_PATTERN: Final = 1024
_MAX_INTEGER: Final = 2**63 - 1
_PAIR_SIZE: Final = 2
_DEADLINE_MARGIN_MS: Final = 2_000
_CLOUD_CEILING_MS: Final = 300_000
_ROLE_TIMEOUT_MS: Final = MappingProxyType(
    {"FORECASTER": 150_000, "ADVISOR": 150_000, "FINAL": 210_000}
)
_PIN: Final = re.compile(r"[0-9a-f]{64}")
_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_ENV_NAME: Final = re.compile(r"[A-Z][A-Z0-9_]*")
_PLACEHOLDER: Final = re.compile(r"\{[a-z][a-z0-9_]*\}")
_LABEL: Final = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_HOST: Final = re.compile(rf"{_LABEL}(?:\.{_LABEL})+")
_MODE: Final = re.compile(r"0[0-7]{3}")
SCHEMA_ID: Final = re.compile(r"(?:brain\.[a-z][a-z0-9_]{0,62}\.v[1-9][0-9]{0,3}|review\.v2)")
_PATH_PART: Final = re.compile(r"[A-Za-z0-9._-]{1,128}")
# Brain C23 and AMEND6: preserve the provider order; brn uid is the ai uid plus30.
_UIDS: Final = MappingProxyType(
    {
        "claude_cli": (1131, 1101),
        "agy_cli": (1132, 1102),
        "codex_cli": (1133, 1103),
        "grok_cli": (1134, 1104),
        "copilot_cli": (1135, 1105),
        "kimi_cli": (1136, 1106),
        "vibe_cli": (1137, 1107),
        "ollama": (1139, 1109),
    }
)
_LIMITS: Final = MappingProxyType(
    {
        "max_concurrent": 3,
        "per_provider": 1,
        "rss_cap_mib": 1536,
        "raw_output_cap_bytes": 4 * 1024 * 1024,
        "answer_cap_bytes": 64 * 1024,
        "argv_prompt_limit_bytes": ARGV_PROMPT_LIMIT_BYTES,
    }
)
_FORBIDDEN_ENV: Final = frozenset(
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
_FORBIDDEN_ENV_PREFIXES: Final = (
    "ANTHROPIC_",
    "OPENAI_",
    "CLAUDE_CODE_USE_",
    "XDG_",
    "TRADER_VAULT_KEY",
)
"""Brain plan 5.2 (B5): ``ANTHROPIC_*``, ``OPENAI_*``, ``CLAUDE_CODE_USE_*``, ``XDG_*``,
``TRADER_VAULT_KEY*`` (P78-2 R4, one-way parity with ``trader_domain.brain_specs``)."""
_FORBIDDEN_ENV_SUFFIXES: Final = ("_API_KEY", "_TOKEN")
"""Stricter than B5 (which forbids only ``_AUTH_TOKEN``/``_OAUTH_TOKEN``): every ``*_TOKEN``."""
_FORBIDDEN_LOGIN_ARGS: Final = frozenset({"setup-token", "--console"})
"""Brain plan B6/C17: ``claude setup-token`` and ``--console`` are never used."""
_PROFILE_FIELDS: Final = frozenset(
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
_ACCOUNT_OPERATION_MAX_MS: Final = 300000

_OPTIONAL_FIELDS: Final = frozenset(
    {
        "account_operation_timeout_ms",
        "account_operation_registration",
        "tree_sha256",
        "outer_timeout_ms",
        "stderr_cap_bytes",
        "version_argv",
        "status_argv",
        "account",
        "login",
        "logout",
        "sign_in_prompts",
        "settings",
    }
)
_LOGIN_FIELDS: Final = frozenset(
    {"argv", "kind", "ttl_ms", "idle_ms", "url_hosts", "code_regex", "menu_keys", "paste_prompts"}
)
_ACCOUNT_FIELDS: Final = frozenset({"kind", "path", "modes"})


class RunKind(StrEnum):
    """Non-attested ``call.run`` kinds (P78-2 R1); never members of ``wire.CallKind``.

    FORECASTER and ADVISOR (PORTFOLIO) answers, the canary PROBE, the L1 STATUS probe and the
    static VERSION probe run through attestd like decisions, but sbox never sees an attest frame
    for them, so none of them can ever become brain authority.
    """

    FORECASTER = "FORECASTER"
    ADVISOR = "ADVISOR"
    PROBE = "PROBE"
    STATUS = "STATUS"
    VERSION = "VERSION"


ATTESTED_KIND_NAMES: Final = frozenset(kind.value for kind in wire.CallKind)
RUN_KIND_NAMES: Final = frozenset(kind.value for kind in RunKind)
ALL_KIND_NAMES: Final = ATTESTED_KIND_NAMES | RUN_KIND_NAMES
SCHEMALESS_KIND_NAMES: Final = frozenset({RunKind.STATUS.value, RunKind.VERSION.value})
"""STATUS and VERSION run frozen argv rows only: no schema, no prompt reaches the CLI."""


class LoginKind(StrEnum):
    """How the official sign-in hands the user's approval back (B5 ``LoginKind``)."""

    PASTE_CODE = "PASTE_CODE"
    DEVICE_CODE = "DEVICE_CODE"


class AccountEntryKind(StrEnum):
    """One account entry the root helper checks with ``lstat`` only (P78-2 D1)."""

    DIR = "dir"
    FILE = "file"


class ProfileError(ValueError):
    """Invalid or unknown profile metadata; never includes call text or environment values."""


class ProfileHeldError(ProfileError):
    """The trusted table has not pinned all launch prerequisites."""


def _text(value: object, limit: int = _MAX_TEXT) -> str:
    if type(value) is not str or "\x00" in value:
        raise ProfileError("invalid profile text")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeError:
        raise ProfileError("invalid profile UTF-8") from None
    if size > limit:
        raise ProfileError("profile text exceeds its bound")
    return value


def _token(value: object) -> str:
    text = _text(value)
    if _TOKEN.fullmatch(text) is None:
        raise ProfileError("invalid profile token")
    return text


def _integer(value: object) -> int:
    if type(value) is not int or not 0 < value <= _MAX_INTEGER:
        raise ProfileError("invalid profile integer")
    return value


def _pattern(value: object) -> str:
    pattern = _text(value, _MAX_PATTERN)
    try:
        re.compile(pattern)
    except re.error:
        raise ProfileError("invalid profile pattern") from None
    return pattern


def _mapping(
    value: object, required: frozenset[str], optional: frozenset[str] = frozenset()
) -> dict[str, object]:
    if type(value) is not dict or not required <= set(value) <= required | optional:
        raise ProfileError("missing or unknown profile field")
    return cast("dict[str, object]", value)


def _strings(value: object) -> tuple[str, ...]:
    if type(value) is not list:
        raise ProfileError("invalid profile array")
    return tuple(_text(item) for item in value)


def _environment(value: object) -> tuple[tuple[str, str], ...]:
    if type(value) is not list:
        raise ProfileError("invalid environment array")
    result: list[tuple[str, str]] = []
    for pair in value:
        if type(pair) is not list or len(pair) != _PAIR_SIZE:
            raise ProfileError("invalid environment pair")
        result.append((_text(pair[0]), _text(pair[1])))
    return tuple(result)


def env_name_refused(name: object) -> bool:
    """True if attestd refuses a child environment name (a superset of B5's forbidden names).

    Not upper case, an exact name of brain plan 5.2, a B5 prefix, or a ``_API_KEY``/``_TOKEN``
    suffix is refused; the name is never echoed.
    """
    if type(name) is not str:
        return True
    return (
        _ENV_NAME.fullmatch(name) is None
        or name in _FORBIDDEN_ENV
        or name.startswith(_FORBIDDEN_ENV_PREFIXES)
        or name.endswith(_FORBIDDEN_ENV_SUFFIXES)
    )


def _check_environment(env: tuple[tuple[str, str], ...]) -> None:
    if type(env) is not tuple or not env:
        raise ProfileError("invalid environment")
    names: set[str] = set()
    for pair in env:
        if type(pair) is not tuple or len(pair) != _PAIR_SIZE:
            raise ProfileError("invalid environment pair")
        name, value = pair
        _text(name)
        _text(value)
        if env_name_refused(name) or name in names:
            raise ProfileError("forbidden or duplicate environment name")
        names.add(name)


def _frozen_argv(value: object, *, empty: bool = False) -> tuple[str, ...]:
    """A fixed command row: plain tokens, no placeholder a caller could fill."""
    if type(value) is not tuple or (not value and not empty):
        raise ProfileError("invalid frozen argv")
    for arg in value:
        if not _text(arg) or _PLACEHOLDER.search(arg) is not None:
            raise ProfileError("frozen argv holds an empty or placeholder token")
    return value


def _patterns(value: object) -> tuple[str, ...]:
    if type(value) is not tuple:
        raise ProfileError("invalid pattern list")
    for item in value:
        if not _pattern(item):
            raise ProfileError("empty profile pattern")
    return value


@dataclass(frozen=True, slots=True)
class LoginRow:
    """The frozen official sign-in of one provider (brain plan B6; P78-2 R3).

    An empty host set and a never-matching code pattern are the fail-closed values of a sign-in
    screen no capture shows yet (codex and grok device-auth): every URL is refused and no code is
    ever relayed until a real capture replaces them in a reviewed table change.
    """

    argv: tuple[str, ...]
    kind: LoginKind
    ttl_ms: int
    idle_ms: int
    url_hosts: tuple[str, ...]
    code_regex: str
    menu_keys: tuple[str, ...]
    paste_prompts: tuple[str, ...]
    success_detector: str | None = None

    def __post_init__(self) -> None:
        _frozen_argv(self.argv, empty=True)
        if any(arg in _FORBIDDEN_LOGIN_ARGS or arg.startswith("--console=") for arg in self.argv):
            raise ProfileError("forbidden sign-in argument")
        if type(self.kind) is not LoginKind:
            raise ProfileError("unknown sign-in kind")
        if (_integer(self.ttl_ms), _integer(self.idle_ms)) != (SIGN_IN_TTL_MS, SIGN_IN_IDLE_MS):
            raise ProfileError("sign-in ceilings differ from the pinned B6 values")
        if type(self.url_hosts) is not tuple or list(self.url_hosts) != sorted(set(self.url_hosts)):
            raise ProfileError("sign-in hosts must be sorted and unique")
        for host in self.url_hosts:
            if _HOST.fullmatch(_text(host)) is None:
                raise ProfileError("invalid sign-in host")
        if not _pattern(self.code_regex):
            raise ProfileError("empty sign-in code pattern")
        if type(self.menu_keys) is not tuple:
            raise ProfileError("invalid sign-in menu keys")
        for key in self.menu_keys:
            if not _text(key):
                raise ProfileError("empty sign-in menu key")
        _patterns(self.paste_prompts)
        if self.success_detector is not None and not _pattern(self.success_detector):
            raise ProfileError("empty sign-in success pattern")


@dataclass(frozen=True, slots=True)
class LogoutRow:
    """The official sign-out: a frozen argv or one fixed PTY menu key, never both."""

    argv: tuple[str, ...] | None = None
    menu_key: str | None = None

    def __post_init__(self) -> None:
        if (self.argv is None) == (self.menu_key is None):
            raise ProfileError("sign-out needs exactly one of argv or menu key")
        if self.argv is not None:
            _frozen_argv(self.argv)
        if self.menu_key is not None and not _text(self.menu_key):
            raise ProfileError("empty sign-out menu key")


@dataclass(frozen=True, slots=True)
class AccountEntry:
    """One entry below ``/home/ai/<id>`` that the root helper judges with ``lstat`` (D1).

    Owner of every entry is the profile's ``cli_uid`` (never root); this record holds only the
    relative path, its kind and the accepted permission modes. Nothing here opens or reads it.
    """

    kind: AccountEntryKind
    path: str
    modes: frozenset[int]

    def __post_init__(self) -> None:
        if type(self.kind) is not AccountEntryKind:
            raise ProfileError("unknown account entry kind")
        path = PurePosixPath(_text(self.path))
        parts = self.path.split("/")
        if (
            path.is_absolute()
            or str(path) != self.path
            or not all(_PATH_PART.fullmatch(part) for part in parts)
            or any(part in {".", ".."} for part in parts)
        ):
            raise ProfileError("account entry path must be plain and relative")
        if type(self.modes) is not frozenset or not self.modes:
            raise ProfileError("invalid account entry modes")
        allowed = (
            frozenset({ACCOUNT_DIR_MODE})
            if self.kind is AccountEntryKind.DIR
            else ACCOUNT_FILE_MODES
        )
        if any(type(mode) is not int for mode in self.modes) or not self.modes <= allowed:
            raise ProfileError("account entry mode is wider than the pinned custody modes")


def _check_account(entries: tuple[AccountEntry, ...]) -> None:
    """At most four entries: each one directly inside the one before it (the first directly in
    the home), every entry a directory except the one auth file at the end of the chain."""
    if type(entries) is not tuple or not 0 < len(entries) <= MAX_ACCOUNT_ENTRIES:
        raise ProfileError("invalid account entry list")
    parent = "."
    for index, entry in enumerate(entries):
        if type(entry) is not AccountEntry:
            raise ProfileError("invalid account entry type")
        entry.__post_init__()
        last = index == len(entries) - 1
        if (entry.kind is AccountEntryKind.FILE) != last:
            raise ProfileError("the account auth file must be the one last entry")
        if str(PurePosixPath(entry.path).parent) != parent:
            raise ProfileError("account entries must form one chain from the home")
        parent = entry.path


@dataclass(frozen=True, slots=True)
class SettingsRow:
    """The three B6 agy overrides, applied only by IMAGE to its owned settings file."""

    path: str
    overrides: tuple[tuple[str, bool | str], ...]

    def __post_init__(self) -> None:
        if self.path != ".gemini/antigravity-cli/settings.json":
            raise ProfileError("settings path differs from the pinned B6 path")
        expected: tuple[tuple[str, bool | str], ...] = (
            ("enableTelemetry", False),
            ("toolPermission", "strict"),
            ("useG1Credits", False),
        )
        if type(self.overrides) is not tuple or len(self.overrides) != len(expected):
            raise ProfileError("settings overrides differ from B6")
        for pair, pinned in zip(cast("tuple[object, ...]", self.overrides), expected, strict=True):
            if (
                type(pair) is not tuple
                or len(pair) != _PAIR_SIZE
                or pair[0] != pinned[0]
                or type(pair[1]) is not type(pinned[1])
                or pair[1] != pinned[1]
            ):
                raise ProfileError("settings overrides differ from B6")


_READONLY_SETTINGS_POLICIES: Final = MappingProxyType(
    {
        "kimi.pre-call.v1": ("kimi_cli", "2.1.1"),
        "copilot.pre-call.v1": ("copilot_cli", "1.0.95"),
    }
)


@dataclass(frozen=True, slots=True)
class ReadonlySettingsPolicy:
    """A closed account-policy selector; never a path, override or execution grant.

    Copilot's row covers HOME, automatic updates and the configured disable-hooks
    flag. Actual native/managed hook and MCP conformance remains unproved.
    """

    policy: str

    def __post_init__(self) -> None:
        if _text(self.policy) not in _READONLY_SETTINGS_POLICIES:
            raise ProfileError("unknown readonly settings policy")


@dataclass(frozen=True, slots=True)
class LaunchProfile:
    """Trusted table metadata only. A complete pin is not a runtime digest attestation."""

    provider: str
    runner_uid: int
    cli_uid: int
    binary: str
    version: str
    argv: tuple[str, ...]
    env: tuple[tuple[str, str], ...]
    prompt_via: str
    system_via: str
    model_pattern: str
    tree_sha256: str | None = None
    outer_timeout_ms: int | None = None
    stderr_cap_bytes: int | None = None
    version_argv: tuple[str, ...] | None = None
    status_argv: tuple[str, ...] | None = None
    account: tuple[AccountEntry, ...] | None = None
    login: LoginRow | None = None
    logout: LogoutRow | None = None
    sign_in_prompts: tuple[str, ...] = ()
    settings: SettingsRow | ReadonlySettingsPolicy | None = None
    account_operation_timeout_ms: int | None = None
    account_operation_registration: "AccountOperationRegistration | None" = None

    def __post_init__(self) -> None:
        provider = _token(self.provider)
        pair = (_integer(self.runner_uid), _integer(self.cli_uid))
        if _UIDS.get(provider) != pair:
            raise ProfileError("unknown provider or wrong uid binding")
        _token(self.version)
        binary = _text(self.binary)
        path = PurePosixPath(binary)
        expected = PurePosixPath("/data/bin") / provider / self.version / "bin"
        if path.parent != expected or path.name in {"", ".", ".."} or str(path) != binary:
            raise ProfileError("binary is outside its pinned provider/version directory")
        if type(self.argv) is not tuple or not self.argv:
            raise ProfileError("invalid argv template")
        for arg in self.argv:
            _text(arg)
        if provider == "codex_cli" and any(
            arg.startswith(("-o", "--output-last-message")) or arg == "{last_file}"
            for arg in self.argv
        ):
            raise ProfileError("Codex answer must come from its owned pipe")
        _check_environment(self.env)
        if _text(self.prompt_via) not in {"STDIN", "ARGV"} or _text(self.system_via) not in {
            "FILE",
            "PROMPT",
        }:
            raise ProfileError("unknown prompt transport")
        pattern = _text(self.model_pattern, _MAX_PATTERN)
        try:
            re.compile(pattern)
        except re.error:
            raise ProfileError("invalid model pattern") from None
        if self.tree_sha256 is not None and _PIN.fullmatch(_text(self.tree_sha256)) is None:
            raise ProfileError("invalid tree pin")
        if (
            self.outer_timeout_ms is not None
            and _integer(self.outer_timeout_ms) > _CLOUD_CEILING_MS
        ):
            raise ProfileError("cloud timeout exceeds C9 ceiling")
        self._check_rows()

    def _check_rows(self) -> None:  # noqa: C901, PLR0912 - Optional captured operation rows preserve all legacy row checks.
        """P78-2 R3 rows; each is optional, and a missing row keeps its use HELD."""
        if self.settings is not None:
            if type(self.settings) is SettingsRow:
                if self.provider != "agy_cli":
                    raise ProfileError("settings overrides belong only to agy")
            elif type(self.settings) is ReadonlySettingsPolicy:
                if _READONLY_SETTINGS_POLICIES.get(self.settings.policy) != (
                    self.provider,
                    self.version,
                ):
                    raise ProfileError("readonly settings policy provider/version differs")
            else:
                raise ProfileError("unknown settings row type")
            self.settings.__post_init__()
        if self.stderr_cap_bytes is not None and _integer(self.stderr_cap_bytes) != (
            STDERR_CAP_BYTES
        ):
            raise ProfileError("stderr cap differs from the pinned 5.2 value")
        for argv in (self.version_argv, self.status_argv):
            if argv is not None:
                _frozen_argv(argv)
        if self.account is not None:
            _check_account(self.account)
        if self.login is not None:
            if type(self.login) is not LoginRow:
                raise ProfileError("invalid sign-in row type")
            self.login.__post_init__()
        if self.logout is not None:
            if type(self.logout) is not LogoutRow:
                raise ProfileError("invalid sign-out row type")
            self.logout.__post_init__()
        _patterns(self.sign_in_prompts)
        if (
            self.account_operation_timeout_ms is not None
            and _integer(self.account_operation_timeout_ms) > _ACCOUNT_OPERATION_MAX_MS
        ):
            raise ProfileError("account operation budget exceeds approved bound")
        if self.account_operation_registration is not None:
            if type(self.account_operation_registration) is not AccountOperationRegistration:
                raise ProfileError("account operation registration type refused")
            self.account_operation_registration.check(self)

    def require_ready(self) -> None:
        """Refuse unknown pins without inventing release or timeout facts."""
        self.__post_init__()
        if self.tree_sha256 is None or self.outer_timeout_ms is None:
            raise ProfileHeldError("release tree or outer timeout is not pinned")

    def check_model(self, model: str) -> None:
        self.require_ready()
        if re.fullmatch(self.model_pattern, _token(model)) is None:
            raise ProfileError("model is outside its pinned profile")

    def check_prompt(self, rendered_prompt: bytes) -> None:
        """Check the final templated bytes; this function does not claim byte custody."""
        self.require_ready()
        if type(rendered_prompt) is not bytes:
            raise ProfileError("rendered prompt must be bytes")
        try:
            rendered_prompt.decode("utf-8")
        except UnicodeError:
            raise ProfileError("invalid prompt UTF-8") from None
        if self.prompt_via == "ARGV" and len(rendered_prompt) >= ARGV_PROMPT_LIMIT_BYTES:
            raise ProfileError("PROMPT_TOO_LARGE")

    def frozen_command(self, kind: str) -> tuple[str, ...]:
        """The frozen argv of a STATUS or VERSION run; a missing row is HELD, never guessed."""
        self.require_ready()
        if kind == RunKind.STATUS.value:
            row = self.status_argv
        elif kind == RunKind.VERSION.value:
            row = self.version_argv
        else:
            raise ProfileError("kind has no frozen command row")
        if row is None:
            raise ProfileHeldError("frozen command row is not pinned")
        return row

    def timeout_budget_ms(self, *, category: str, remaining_ms: int) -> int:
        """C9 cloud budget from explicit role category, with no clock read or guessed mapping.

        CODE_REVIEW/ENGINEERING are not silently assigned an advisor/final budget. This method
        computes a budget only; the real server/helper still has to enforce it and cancellation.
        """
        self.require_ready()
        role_limit = _ROLE_TIMEOUT_MS.get(_token(category))
        if role_limit is None:
            raise ProfileHeldError("timeout category has no pinned C9 mapping")
        remaining = _integer(remaining_ms) - _DEADLINE_MARGIN_MS
        if remaining <= 0:
            raise ProfileError("no positive timeout budget remains")
        timeout = self.outer_timeout_ms
        if timeout is None:
            raise ProfileHeldError("outer timeout is not pinned")
        return min(role_limit, timeout, remaining)


def _check_schemas(schemas: tuple[tuple[str, tuple[str, ...]], ...]) -> None:
    """Empty (no schema admitted) or one row per call kind; STATUS/VERSION never list one."""
    if type(schemas) is not tuple:
        raise ProfileError("invalid schema table type")
    if not schemas:
        return
    kinds: list[str] = []
    for row in cast("tuple[object, ...]", schemas):
        if type(row) is not tuple or len(row) != _PAIR_SIZE or type(row[1]) is not tuple:
            raise ProfileError("invalid schema table row")
        kind, ids = cast("tuple[str, tuple[str, ...]]", row)
        kinds.append(_text(kind))
        if list(ids) != sorted(set(ids)):
            raise ProfileError("schema ids must be sorted and unique")
        for schema_id in ids:
            if SCHEMA_ID.fullmatch(_text(schema_id)) is None:
                raise ProfileError("invalid schema id")
        if kind in SCHEMALESS_KIND_NAMES and ids:
            raise ProfileError("a frozen command kind cannot carry a schema")
    if kinds != sorted(ALL_KIND_NAMES):
        raise ProfileError("schema table must list every call kind once")


@dataclass(frozen=True, slots=True)
class ProfileTable:
    """Immutable profiles and AMEND6 limits, without a slot counter or execution backend."""

    profiles: tuple[LaunchProfile, ...]
    limits: tuple[tuple[str, int], ...]
    schemas: tuple[tuple[str, tuple[str, ...]], ...] = ()

    def __post_init__(self) -> None:
        if type(self.profiles) is not tuple or type(self.limits) is not tuple:
            raise ProfileError("invalid table type")
        for pair in self.limits:
            if type(pair) is not tuple or len(pair) != _PAIR_SIZE:
                raise ProfileError("invalid limit pair")
            _text(pair[0])
            _integer(pair[1])
        if len(self.limits) != len(_LIMITS) or dict(self.limits) != _LIMITS:
            raise ProfileError("resource limits differ from the pinned AMEND6 table")
        for _, value in self.limits:
            _integer(value)
        _check_schemas(self.schemas)
        providers: set[str] = set()
        for profile in self.profiles:
            if type(profile) is not LaunchProfile:
                raise ProfileError("invalid profile type")
            profile.__post_init__()
            if profile.provider in providers:
                raise ProfileError("duplicate provider")
            providers.add(profile.provider)

    def listed_peer(self, peer_uid: int) -> LaunchProfile:
        """The table row of an authenticated runner uid for a refusal reply, ready or HELD."""
        self.__post_init__()
        _integer(peer_uid)
        for profile in self.profiles:
            if profile.runner_uid == peer_uid:
                return profile
        raise ProfileError("unknown runner peer")

    def for_peer(self, peer_uid: int) -> LaunchProfile:
        """Select only by the externally authenticated uid, never by a request field."""
        profile = self.listed_peer(peer_uid)
        profile.require_ready()
        return profile

    def account_operation_profile(self, provider: str) -> "RegisteredAccountOperationProfile":
        self.__post_init__()
        for profile in self.profiles:
            if profile.provider == provider:
                profile.require_ready()
                registration = profile.account_operation_registration
                timeout = profile.account_operation_timeout_ms
                if registration is None or timeout is None:
                    raise ProfileHeldError("captured account operation registration unavailable")
                registration.check(profile)
                return RegisteredAccountOperationProfile(profile, registration, timeout)
        raise ProfileHeldError("account operation provider unavailable")

    def allowed_schemas(self, kind: str) -> tuple[str, ...]:
        """The schema ids a call kind may carry; an unknown kind or an empty table admits none."""
        self.__post_init__()
        if _text(kind) not in ALL_KIND_NAMES:
            raise ProfileError("unknown call kind")
        for name, ids in self.schemas:
            if name == kind:
                return ids
        return ()


def _optional_argv(row: dict[str, object], name: str) -> tuple[str, ...] | None:
    return None if name not in row else _strings(row[name])


def _login(value: object) -> LoginRow:
    row = _mapping(value, _LOGIN_FIELDS, frozenset({"success_detector"}))
    try:
        kind = LoginKind(_text(row["kind"]))
    except ValueError:
        raise ProfileError("unknown sign-in kind") from None
    detector = row.get("success_detector")
    return LoginRow(
        _strings(row["argv"]),
        kind,
        _integer(row["ttl_ms"]),
        _integer(row["idle_ms"]),
        _strings(row["url_hosts"]),
        _text(row["code_regex"], _MAX_PATTERN),
        _strings(row["menu_keys"]),
        _strings(row["paste_prompts"]),
        None if detector is None else _text(detector, _MAX_PATTERN),
    )


def _logout(value: object) -> LogoutRow:
    row = _mapping(value, frozenset(), frozenset({"argv", "menu_key"}))
    key = row.get("menu_key")
    return LogoutRow(_optional_argv(row, "argv"), None if key is None else _text(key))


def _account(value: object) -> tuple[AccountEntry, ...]:
    if type(value) is not list:
        raise ProfileError("invalid account entry list")
    entries: list[AccountEntry] = []
    for item in value:
        row = _mapping(item, _ACCOUNT_FIELDS)
        try:
            kind = AccountEntryKind(_text(row["kind"]))
        except ValueError:
            raise ProfileError("unknown account entry kind") from None
        modes = _strings(row["modes"])
        if len(set(modes)) != len(modes) or any(_MODE.fullmatch(mode) is None for mode in modes):
            raise ProfileError("invalid account entry mode")
        entries.append(AccountEntry(kind, _text(row["path"]), frozenset(int(m, 8) for m in modes)))
    return tuple(entries)


def _settings(value: object) -> SettingsRow | ReadonlySettingsPolicy:
    if type(value) is dict and "policy" in value:
        policy = _mapping(value, frozenset({"policy"}))
        return ReadonlySettingsPolicy(_text(policy["policy"]))
    row = _mapping(value, frozenset({"path", "overrides"}))
    overrides = _mapping(
        row["overrides"], frozenset({"enableTelemetry", "toolPermission", "useG1Credits"})
    )
    if (
        type(overrides["enableTelemetry"]) is not bool
        or type(overrides["useG1Credits"]) is not bool
    ):
        raise ProfileError("settings switches must be booleans")
    return SettingsRow(
        _text(row["path"]),
        (
            ("enableTelemetry", overrides["enableTelemetry"]),
            ("toolPermission", _text(overrides["toolPermission"])),
            ("useG1Credits", overrides["useG1Credits"]),
        ),
    )


def _profile(value: object) -> LaunchProfile:
    row = _mapping(value, _PROFILE_FIELDS, _OPTIONAL_FIELDS)
    pin = _text(row.get("tree_sha256", "")) or None
    timeout = row.get("outer_timeout_ms")
    stderr_cap = row.get("stderr_cap_bytes")
    return LaunchProfile(
        _token(row["provider"]),
        _integer(row["runner_uid"]),
        _integer(row["cli_uid"]),
        _text(row["binary"]),
        _token(row["version"]),
        _strings(row["argv"]),
        _environment(row["env"]),
        _text(row["prompt_via"]),
        _text(row["system_via"]),
        _text(row["model_pattern"]),
        pin,
        None if timeout is None else _integer(timeout),
        None if stderr_cap is None else _integer(stderr_cap),
        _optional_argv(row, "version_argv"),
        _optional_argv(row, "status_argv"),
        _account(row["account"]) if "account" in row else None,
        _login(row["login"]) if "login" in row else None,
        _logout(row["logout"]) if "logout" in row else None,
        _strings(row.get("sign_in_prompts", [])),
        _settings(row["settings"]) if "settings" in row else None,
        _integer(row["account_operation_timeout_ms"])
        if "account_operation_timeout_ms" in row
        else None,
        _operation_registration(row["account_operation_registration"])
        if "account_operation_registration" in row
        else None,
    )


def _schemas(value: object) -> tuple[tuple[str, tuple[str, ...]], ...]:
    row = _mapping(value, ALL_KIND_NAMES)
    return tuple((kind, _strings(row[kind])) for kind in sorted(row))


def _no_float(_text: str) -> object:
    raise ProfileError("floats are not profile facts")


def load_profiles(data: bytes) -> ProfileTable:
    """Parse supplied release data; no filesystem access or implied signature check."""
    if type(data) is not bytes or not data or len(data) > MAX_PROFILE_BYTES:
        raise ProfileError("invalid profile bytes")
    try:
        value: object = tomllib.loads(data.decode("utf-8"), parse_float=_no_float)
    except (UnicodeError, tomllib.TOMLDecodeError, RecursionError):
        raise ProfileError("invalid profile TOML") from None
    row = _mapping(value, frozenset({"format", "limits", "profiles", "schemas"}))
    if _integer(row["format"]) != 1:
        raise ProfileError("unknown profile format")
    limits = _mapping(row["limits"], frozenset(_LIMITS))
    profiles = row["profiles"]
    if type(profiles) is not list:
        raise ProfileError("invalid profiles array")
    return ProfileTable(
        tuple(_profile(item) for item in profiles),
        tuple((name, _integer(limits[name])) for name in sorted(limits)),
        _schemas(row["schemas"]),
    )


@dataclass(frozen=True, slots=True)
class AccountOperationRegistration:
    """Protected reviewed capture metadata, never a measured installation or native effect."""

    purposes: tuple[str, ...]
    cli_version: str
    logout_argv: tuple[str, ...]
    logout_capture_sha256: str
    parser_id: str
    status_argv: tuple[str, ...]
    stream: str
    signed_out_wait_status: int
    verifier_capture_sha256: str
    parser_source_sha256: str

    def check(self, profile: LaunchProfile) -> None:
        expected = {
            "claude_cli": ("CLAUDE_AUTH_STATUS_JSON_V1", "STDOUT", 256),
            "codex_cli": ("CODEX_LOGIN_STATUS_TEXT_V1", "STDERR", 256),
            "grok_cli": ("GROK_MODELS_TEXT_V1", "STDOUT", 0),
        }
        if (
            type(self.purposes) is not tuple
            or not self.purposes
            or tuple(p for p in ("LOGOUT", "REMOVE") if p in self.purposes) != self.purposes
            or self.cli_version != profile.version
            or profile.logout is None
            or profile.logout.argv != self.logout_argv
            or profile.status_argv != self.status_argv
            or (self.parser_id, self.stream, self.signed_out_wait_status)
            != expected.get(profile.provider)
            or type(self.signed_out_wait_status) is not int
        ):
            raise ProfileError("account operation captured rows differ")
        _frozen_argv(self.logout_argv)
        _frozen_argv(self.status_argv)
        for value in (
            self.logout_capture_sha256,
            self.verifier_capture_sha256,
            self.parser_source_sha256,
        ):
            if _PIN.fullmatch(_text(value)) is None:
                raise ProfileError("account operation capture pin refused")

    @property
    def logout_registration_sha256(self) -> str:
        return _operation_digest(
            {"argv": list(self.logout_argv), "capture_sha256": self.logout_capture_sha256}
        )

    @property
    def verifier_registration_sha256(self) -> str:
        return _operation_digest(
            {
                "parser_id": self.parser_id,
                "status_argv": list(self.status_argv),
                "stream": self.stream,
                "signed_out_wait_status": self.signed_out_wait_status,
                "capture_sha256": self.verifier_capture_sha256,
                "parser_source_sha256": self.parser_source_sha256,
            }
        )


@dataclass(frozen=True, slots=True)
class RegisteredAccountOperationProfile:
    profile: LaunchProfile
    registration: AccountOperationRegistration
    timeout_ms: int


def _operation_digest(value: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()


def _operation_registration(value: object) -> AccountOperationRegistration:
    row = _mapping(value, frozenset({"purposes", "cli_version", "logout", "verifier"}))
    logout = _mapping(row["logout"], frozenset({"argv", "capture_sha256"}))
    verifier = _mapping(
        row["verifier"],
        frozenset(
            {
                "parser_id",
                "status_argv",
                "stream",
                "signed_out_wait_status",
                "capture_sha256",
                "parser_source_sha256",
            }
        ),
    )
    status = verifier["signed_out_wait_status"]
    if type(status) is not int or status not in {0, 256}:
        raise ProfileError("account operation raw signed-out status refused")
    return AccountOperationRegistration(
        _strings(row["purposes"]),
        _token(row["cli_version"]),
        _strings(logout["argv"]),
        _text(logout["capture_sha256"]),
        _token(verifier["parser_id"]),
        _strings(verifier["status_argv"]),
        _token(verifier["stream"]),
        status,
        _text(verifier["capture_sha256"]),
        _text(verifier["parser_source_sha256"]),
    )
