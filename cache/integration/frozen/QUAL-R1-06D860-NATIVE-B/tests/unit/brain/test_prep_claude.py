"""Claude pre-call security checks using fabricated lstat metadata only.

No real provider home or credential file is accessed. Path-order tests prohibit
file opens and symlink-following calls while exercising ancestor and env refusal.
These checks do not claim caller authentication, runtime custody or a valid login.
"""

import builtins
import dataclasses
import io
import os
import stat
from pathlib import Path
from typing import Final

import pytest

from trader_domain.brain_specs import CLAUDE_SPEC, env_name_forbidden
from trader_harness.providers.claude import prep
from trader_harness.supervisor.env import build_env

UID: Final = 1101
DIRECTORY: Final = prep.EntryView(
    exists=True, is_symlink=False, is_dir=True, is_file=False, mode=0o700, uid=UID
)
ANCESTOR: Final = dataclasses.replace(DIRECTORY, mode=0o755, uid=0)
AUTH: Final = prep.EntryView(
    exists=True, is_symlink=False, is_dir=False, is_file=True, mode=0o600, uid=UID
)
MISSING: Final = prep.EntryView(
    exists=False, is_symlink=False, is_dir=False, is_file=False, mode=None, uid=None
)


@dataclasses.dataclass(frozen=True, slots=True)
class _StatMetadata:
    st_mode: int
    st_uid: int | None


def _stat(mode: int, uid: int | None = UID) -> _StatMetadata:
    return _StatMetadata(mode, uid)


def _env(home: Path) -> dict[str, str]:
    return build_env(CLAUDE_SPEC, home, home / "runs" / "one", api_timeout_ms=290_000)


def _forbid(*_args: object, **_kwargs: object) -> object:
    pytest.fail("metadata prep must not open, follow, change or execute a file")


def _metadata(home: Path, auth_mode: int = 0o600) -> dict[Path, _StatMetadata]:
    result = dict.fromkeys(home.parents, _stat(stat.S_IFDIR | 0o755, uid=0))
    result[home] = _stat(stat.S_IFDIR | 0o700)
    result[home / ".claude"] = _stat(stat.S_IFDIR | 0o700)
    result[home / ".claude" / ".credentials.json"] = _stat(stat.S_IFREG | auth_mode)
    return result


def test_reuses_captured_path_and_the_pinned_b5_static_environment() -> None:
    assert (prep.ACCOUNT_DIR_NAME, prep.AUTH_FILE_NAME) == (".claude", ".credentials.json")
    assert prep.ACCOUNT_DIR_MODE == 0o700
    assert frozenset({0o600, 0o400}) == prep.AUTH_FILE_MODES
    assert dict(prep.STATIC_ENV) == {
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "DISABLE_AUTOUPDATER": "1",
        "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
        "CLAUDE_CODE_MAX_RETRIES": "2",
    }


@pytest.mark.parametrize(
    ("view", "reason"),
    [
        (ANCESTOR, None),
        (dataclasses.replace(ANCESTOR, uid=UID), None),
        (MISSING, "ancestor_missing"),
        (dataclasses.replace(ANCESTOR, is_symlink=True), "ancestor_symlink"),
        (dataclasses.replace(ANCESTOR, is_dir=False), "ancestor_not_dir"),
        (dataclasses.replace(ANCESTOR, is_file=True), "ancestor_not_dir"),
        (dataclasses.replace(ANCESTOR, uid=None), "ancestor_owner"),
        (dataclasses.replace(ANCESTOR, uid=1102), "ancestor_owner"),
        (dataclasses.replace(ANCESTOR, mode=None), "ancestor_mode"),
    ],
)
def test_ancestor_kind_and_known_owner(view: prep.EntryView, reason: str | None) -> None:
    assert prep.ancestor_refusal(view, uid=UID) == reason


@pytest.mark.parametrize("mode", [0o702, 0o720, 0o722, 0o777, 0o1700, 0o2700, 0o4700])
def test_untrusted_writable_or_special_ancestor_is_refused(mode: int) -> None:
    assert prep.ancestor_refusal(dataclasses.replace(ANCESTOR, mode=mode), uid=UID) == (
        "ancestor_mode"
    )


@pytest.mark.parametrize(
    ("owner", "mode"),
    [
        (0, 0o1755),
        (0, 0o2755),
        (0, 0o4755),
        (UID, 0o1700),
        (UID, 0o2700),
        (UID, 0o4700),
    ],
)
def test_a_special_bit_refuses_a_traversable_ancestor(owner: int, mode: int) -> None:
    """Sticky, setgid and setuid bits refuse even when the traverse bit the owner needs is set."""
    traversable = dataclasses.replace(ANCESTOR, uid=owner, mode=mode & ~prep.SPECIAL_MODE_BITS)
    assert prep.ancestor_refusal(traversable, uid=UID) is None
    view = dataclasses.replace(ANCESTOR, uid=owner, mode=mode)
    assert prep.ancestor_refusal(view, uid=UID) == "ancestor_mode"


@pytest.mark.parametrize(
    ("view", "reason"),
    [
        (DIRECTORY, None),
        (MISSING, "account_dir_missing"),
        (dataclasses.replace(DIRECTORY, is_symlink=True), "account_dir_symlink"),
        (dataclasses.replace(DIRECTORY, is_dir=False), "account_dir_not_dir"),
        (dataclasses.replace(DIRECTORY, is_file=True), "account_dir_not_dir"),
        (dataclasses.replace(DIRECTORY, uid=None), "account_dir_owner"),
        (dataclasses.replace(DIRECTORY, uid=0), "account_dir_owner"),
        (dataclasses.replace(DIRECTORY, mode=None), "account_dir_mode"),
    ],
)
def test_private_directory_kind_and_known_owner(view: prep.EntryView, reason: str | None) -> None:
    assert prep.account_dir_refusal(view, uid=UID) == reason


@pytest.mark.parametrize("mode", [0, 0o400, 0o600, 0o701, 0o710, 0o750, 0o755, 0o770, 0o1700])
def test_account_directories_require_exact_private_mode(mode: int) -> None:
    assert prep.account_dir_refusal(dataclasses.replace(DIRECTORY, mode=mode), uid=UID) == (
        "account_dir_mode"
    )


@pytest.mark.parametrize(
    ("view", "reason"),
    [
        (AUTH, None),
        (dataclasses.replace(AUTH, mode=0o400), None),
        (MISSING, "auth_missing"),
        (dataclasses.replace(AUTH, is_symlink=True), "auth_symlink"),
        (dataclasses.replace(AUTH, is_file=False), "auth_not_file"),
        (dataclasses.replace(AUTH, is_dir=True), "auth_not_file"),
        (dataclasses.replace(AUTH, uid=None), "auth_owner"),
        (dataclasses.replace(AUTH, uid=0), "auth_owner"),
        (dataclasses.replace(AUTH, mode=None), "auth_mode"),
    ],
)
def test_sign_in_entry_kind_and_known_owner(view: prep.EntryView, reason: str | None) -> None:
    assert prep.auth_file_refusal(view, uid=UID) == reason


@pytest.mark.parametrize("mode", [0, 0o440, 0o444, 0o604, 0o640, 0o644, 0o660, 0o700, 0o1600])
def test_sign_in_entry_never_accepts_extra_permissions(mode: int) -> None:
    assert prep.auth_file_refusal(dataclasses.replace(AUTH, mode=mode), uid=UID) == "auth_mode"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", None),
        ("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "0"),
        ("DISABLE_AUTOUPDATER", None),
        ("DISABLE_AUTOUPDATER", "false"),
        ("ENABLE_CLAUDEAI_MCP_SERVERS", None),
        ("ENABLE_CLAUDEAI_MCP_SERVERS", "true"),
        ("CLAUDE_CODE_MAX_RETRIES", None),
        ("CLAUDE_CODE_MAX_RETRIES", "3"),
    ],
)
def test_static_toggle_refuses_before_lstat(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str, value: str | None
) -> None:
    env = _env(tmp_path)
    if value is None:
        del env[name]
    else:
        env[name] = value
    monkeypatch.setenv(name, dict(prep.STATIC_ENV)[name])
    monkeypatch.setattr(os, "lstat", _forbid)
    assert prep.call_refusal(tmp_path, uid=UID, env=env) == "environment_toggle"


@pytest.mark.parametrize("name", ["HOME", "CLAUDE_CONFIG_DIR"])
@pytest.mark.parametrize("value", [None, "", "/foreign-home"])
def test_environment_must_name_the_explicit_account_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str, value: str | None
) -> None:
    env = _env(tmp_path)
    if value is None:
        del env[name]
    else:
        env[name] = value
    monkeypatch.setattr(os, "lstat", _forbid)
    assert prep.call_refusal(tmp_path, uid=UID, env=env) == "environment_home"


@pytest.mark.parametrize(
    "name",
    [
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_BASE_URL",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "CLAUDE_CODE_USE_BEDROCK",
        "https_proxy",
        "LD_PRELOAD",
        "NODE_OPTIONS",
    ],
)
def test_reuses_forbidden_environment_rule_without_echoing_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str
) -> None:
    env = _env(tmp_path)
    env[name] = "untrusted-content-never-returned"
    assert env_name_forbidden(name)
    monkeypatch.setattr(os, "lstat", _forbid)
    assert prep.call_refusal(tmp_path, uid=UID, env=env) == "environment_forbidden"


@pytest.mark.parametrize("uid", [0, -1, True])
def test_invalid_declared_owner_refuses_before_lstat(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, uid: int
) -> None:
    monkeypatch.setattr(os, "lstat", _forbid)
    assert prep.call_refusal(tmp_path, uid=uid, env=_env(tmp_path)) == "account_uid"


@pytest.mark.parametrize("suffix", ["relative-home", "..", "nested/../home"])
def test_relative_root_and_traversal_home_refuse_before_lstat(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, suffix: str
) -> None:
    home = Path(suffix) if suffix == "relative-home" else tmp_path / suffix
    monkeypatch.setattr(os, "lstat", _forbid)
    assert prep.call_refusal(home, uid=UID, env={}) == "account_home"


def test_root_home_refuses_before_lstat(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(os, "lstat", _forbid)
    assert prep.call_refusal(Path(tmp_path.anchor), uid=UID, env={}) == "account_home"


@pytest.mark.parametrize("auth_mode", [0o600, 0o400])
def test_only_lstats_in_trusted_path_order_and_never_opens_or_follows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, auth_mode: int
) -> None:
    home = tmp_path / "ai-claude"
    metadata = _metadata(home, auth_mode)
    seen: list[Path] = []
    env = _env(home)

    def lstat(path: Path) -> _StatMetadata:
        seen.append(path)
        return metadata[path]

    monkeypatch.setenv("ANTHROPIC_API_KEY", "parent-environment-is-ignored")
    with monkeypatch.context() as guarded:
        guarded.setattr(os, "lstat", lstat)
        guarded.setattr(os, "stat", _forbid)
        guarded.setattr(os, "open", _forbid)
        guarded.setattr(builtins, "open", _forbid)
        guarded.setattr(io, "open", _forbid)
        guarded.setattr(Path, "open", _forbid)
        guarded.setattr(Path, "resolve", _forbid)
        assert prep.call_refusal(home, uid=UID, env=env) is None
    assert seen == [
        *reversed(home.parents),
        home,
        home / ".claude",
        home / ".claude" / ".credentials.json",
    ]


@pytest.mark.parametrize(
    ("level", "mode", "uid", "reason"),
    [
        ("ancestor", stat.S_IFLNK | 0o755, 0, "ancestor_symlink"),
        ("ancestor", stat.S_IFREG | 0o755, 0, "ancestor_not_dir"),
        ("ancestor", stat.S_IFDIR | 0o755, 1102, "ancestor_owner"),
        ("ancestor", stat.S_IFDIR | 0o777, 0, "ancestor_mode"),
        ("home", stat.S_IFLNK | 0o700, UID, "account_dir_symlink"),
        ("home", stat.S_IFDIR | 0o700, 0, "account_dir_owner"),
        ("config", stat.S_IFLNK | 0o700, UID, "account_dir_symlink"),
        ("config", stat.S_IFREG | 0o700, UID, "account_dir_not_dir"),
        ("config", stat.S_IFDIR | 0o755, UID, "account_dir_mode"),
        ("config", stat.S_IFDIR | 0o700, None, "account_dir_owner"),
        ("auth", stat.S_IFLNK | 0o600, UID, "auth_symlink"),
        ("auth", stat.S_IFIFO | 0o600, UID, "auth_not_file"),
        ("auth", stat.S_IFREG | 0o644, UID, "auth_mode"),
        ("auth", stat.S_IFREG | 0o600, None, "auth_owner"),
    ],
)
def test_no_descendant_access_beyond_the_first_refused_entry(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    level: str,
    mode: int,
    uid: int | None,
    reason: str,
) -> None:
    home = tmp_path / "ai-claude"
    metadata = _metadata(home)
    path = {
        "ancestor": home.parent,
        "home": home,
        "config": home / ".claude",
        "auth": home / ".claude" / ".credentials.json",
    }[level]
    metadata[path] = _stat(mode, uid)
    seen: list[Path] = []

    def lstat(entry: Path) -> _StatMetadata:
        seen.append(entry)
        if path in seen[:-1]:
            pytest.fail("a refused entry must stop traversal immediately")
        return metadata[entry]

    monkeypatch.setattr(os, "lstat", lstat)
    assert prep.call_refusal(home, uid=UID, env=_env(home)) == reason
    assert seen[-1] == path


@pytest.mark.parametrize("error", [FileNotFoundError, PermissionError, NotADirectoryError, OSError])
def test_unavailable_metadata_refuses_without_echoing_diagnostics(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, error: type[OSError]
) -> None:
    def inaccessible(_path: Path) -> _StatMetadata:
        raise error("untrusted diagnostic must not escape")

    monkeypatch.setattr(os, "lstat", inaccessible)
    assert prep.view_of(tmp_path) == MISSING
    assert prep.call_refusal(tmp_path, uid=UID, env=_env(tmp_path)) == "ancestor_missing"


@pytest.mark.parametrize(
    ("mode", "is_dir", "is_file", "is_symlink"),
    [
        (stat.S_IFDIR | 0o700, True, False, False),
        (stat.S_IFREG | 0o400, False, True, False),
        (stat.S_IFLNK | 0o777, False, False, True),
        (stat.S_IFIFO | 0o600, False, False, False),
    ],
)
def test_lstat_preserves_entry_kind_mode_and_owner(
    monkeypatch: pytest.MonkeyPatch, mode: int, is_dir: bool, is_file: bool, is_symlink: bool
) -> None:
    def lstat(_path: Path) -> _StatMetadata:
        return _stat(mode)

    monkeypatch.setattr(os, "lstat", lstat)
    assert prep.view_of(Path("fabricated-home")) == prep.EntryView(
        exists=True,
        is_symlink=is_symlink,
        is_dir=is_dir,
        is_file=is_file,
        mode=stat.S_IMODE(mode),
        uid=UID,
    )


@pytest.mark.parametrize(
    ("owner", "mode", "reason"),
    [
        (0, 0o711, None),
        (0, 0o750, "ancestor_mode"),
        (0, 0o700, "ancestor_mode"),
        (0, 0o744, "ancestor_mode"),
        (UID, 0o700, None),
        (UID, 0o500, None),
        (UID, 0o600, "ancestor_mode"),
    ],
)
def test_ancestor_traversal_does_not_assume_unverified_group_membership(
    owner: int, mode: int, reason: str | None
) -> None:
    view = dataclasses.replace(ANCESTOR, uid=owner, mode=mode)
    assert prep.ancestor_refusal(view, uid=UID) == reason


def test_nul_home_refuses_before_lstat(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(os, "lstat", _forbid)
    assert prep.call_refusal(tmp_path / "nul\x00home", uid=UID, env={}) == "account_home"
