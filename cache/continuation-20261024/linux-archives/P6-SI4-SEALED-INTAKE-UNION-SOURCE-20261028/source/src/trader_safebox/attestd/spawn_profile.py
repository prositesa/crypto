"""Pure SAFE_BOX launch-profile admission (.cache/si-design/PLAN.md 4.7, SI6A; Phase 6).

Brain AMENDMENT 6 moves launch policy out of bot-owned runners. These functions accept bytes
already authenticated by the future release loader; they do not authenticate a release, read a
file, build a process, consume a slot or attest output. Missing release/tree/timeout facts stay
held. The future server/helper must enforce these same limits on the bytes/process it owns.
"""

import re
import tomllib
from dataclasses import dataclass
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Final, cast

MAX_PROFILE_BYTES: Final = 64 * 1024
ARGV_PROMPT_LIMIT_BYTES: Final = 131_072 - 4_096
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
_OPTIONAL_FIELDS: Final = frozenset({"tree_sha256", "outer_timeout_ms"})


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
        if (
            _ENV_NAME.fullmatch(name) is None
            or name in names
            or name in _FORBIDDEN_ENV
            or name.endswith(("_API_KEY", "_TOKEN"))
        ):
            raise ProfileError("forbidden or duplicate environment name")
        names.add(name)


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


@dataclass(frozen=True, slots=True)
class ProfileTable:
    """Immutable profiles and AMEND6 limits, without a slot counter or execution backend."""

    profiles: tuple[LaunchProfile, ...]
    limits: tuple[tuple[str, int], ...]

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
        providers: set[str] = set()
        for profile in self.profiles:
            if type(profile) is not LaunchProfile:
                raise ProfileError("invalid profile type")
            profile.__post_init__()
            if profile.provider in providers:
                raise ProfileError("duplicate provider")
            providers.add(profile.provider)

    def for_peer(self, peer_uid: int) -> LaunchProfile:
        """Select only by the externally authenticated uid, never by a request field."""
        self.__post_init__()
        _integer(peer_uid)
        for profile in self.profiles:
            if profile.runner_uid == peer_uid:
                profile.require_ready()
                return profile
        raise ProfileError("unknown runner peer")


def _profile(value: object) -> LaunchProfile:
    row = _mapping(value, _PROFILE_FIELDS, _OPTIONAL_FIELDS)
    pin = _text(row.get("tree_sha256", "")) or None
    timeout = row.get("outer_timeout_ms")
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
    )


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
    row = _mapping(value, frozenset({"format", "limits", "profiles"}))
    if _integer(row["format"]) != 1:
        raise ProfileError("unknown profile format")
    limits = _mapping(row["limits"], frozenset(_LIMITS))
    profiles = row["profiles"]
    if type(profiles) is not list:
        raise ProfileError("invalid profiles array")
    return ProfileTable(
        tuple(_profile(item) for item in profiles),
        tuple((name, _integer(limits[name])) for name in sorted(limits)),
    )
