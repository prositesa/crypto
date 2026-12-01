"""Gemini preparation controls use invented metadata and in-memory settings only."""

import builtins
import dataclasses
import io
import os
import stat
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final, cast

import pytest

from trader_harness.providers.gemini import prep

UID: Final = 1102
OTHER_UID: Final = 1103
DIRECTORY: Final = prep.EntryView(
    exists=True, is_symlink=False, is_dir=True, is_file=False, mode=0o700, uid=UID
)
AUTH: Final = prep.EntryView(
    exists=True, is_symlink=False, is_dir=False, is_file=True, mode=0o600, uid=UID
)
MISSING: Final = prep.EntryView(
    exists=False, is_symlink=False, is_dir=False, is_file=False, mode=None, uid=None
)
ENV: Final = MappingProxyType({"AGY_CLI_DISABLE_AUTO_UPDATE": "1"})
SETTINGS: Final[Mapping[str, object]] = MappingProxyType(
    {"enableTelemetry": False, "toolPermission": "strict", "useG1Credits": False}
)


def _stat(mode: int, uid: int = UID) -> os.stat_result:
    return os.stat_result((mode, 0, 0, 1, uid, uid, 0, 0, 0, 0))


def _forbid(*_args: object, **_kwargs: object) -> object:
    pytest.fail("preparation must not open content, follow links, or start a process")


def test_declared_google_path_and_controls() -> None:
    assert prep.ACCOUNT_DIR_PARTS == (".gemini", "antigravity-cli")
    assert prep.AUTH_FILE_NAME == "antigravity-oauth-token"
    assert prep.ACCOUNT_DIR_MODE == 0o700
    assert frozenset({0o600, 0o400}) == prep.AUTH_FILE_MODES
    assert (prep.UPDATE_ENV_NAME, prep.UPDATE_ENV_VALUE) == ("AGY_CLI_DISABLE_AUTO_UPDATE", "1")
    assert dict(prep.SETTINGS_OVERRIDES) == SETTINGS


@pytest.mark.parametrize(
    ("view", "reason"),
    [
        (DIRECTORY, None),
        (MISSING, "account_dir_missing"),
        (dataclasses.replace(DIRECTORY, is_symlink=True), "account_dir_symlink"),
        (dataclasses.replace(DIRECTORY, is_dir=False), "account_dir_not_dir"),
        (dataclasses.replace(DIRECTORY, is_file=True), "account_dir_not_dir"),
        (dataclasses.replace(DIRECTORY, uid=None), "account_dir_owner"),
        (dataclasses.replace(DIRECTORY, uid=OTHER_UID), "account_dir_owner"),
        (dataclasses.replace(DIRECTORY, mode=None), "account_dir_mode"),
    ],
)
def test_directory_observations_refuse_unproven_privacy(
    view: prep.EntryView, reason: str | None
) -> None:
    assert prep.account_dir_refusal(view, uid=UID) == reason


@pytest.mark.parametrize("mode", [0, 0o400, 0o600, 0o701, 0o710, 0o750, 0o755, 0o770, 0o1700])
def test_directory_permissions_are_exact(mode: int) -> None:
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
        (dataclasses.replace(AUTH, uid=OTHER_UID), "auth_owner"),
        (dataclasses.replace(AUTH, mode=None), "auth_mode"),
    ],
)
def test_oauth_observations_refuse_unproven_privacy(
    view: prep.EntryView, reason: str | None
) -> None:
    assert prep.auth_file_refusal(view, uid=UID) == reason


@pytest.mark.parametrize("mode", [0, 0o440, 0o444, 0o604, 0o640, 0o644, 0o660, 0o700, 0o1600])
def test_oauth_permissions_refuse_broad_and_special_modes(mode: int) -> None:
    assert prep.auth_file_refusal(dataclasses.replace(AUTH, mode=mode), uid=UID) == "auth_mode"


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"AGY_CLI_DISABLE_AUTO_UPDATE": "0"},
        {"AGY_CLI_DISABLE_AUTO_UPDATE": "true"},
        {"AGY_CLI_DISABLE_AUTO_UPDATE": "01"},
    ],
)
def test_disabled_auto_update_is_explicit(env: dict[str, str]) -> None:
    assert prep.environment_refusal(env) == "auto_update_not_disabled"


@pytest.mark.parametrize("uid", [-1, 0, True])
def test_invalid_identity_refuses_before_filesystem(
    monkeypatch: pytest.MonkeyPatch, uid: int
) -> None:
    monkeypatch.setattr(os, "lstat", _forbid)
    assert prep.call_refusal(Path("invented-home"), uid=uid, env=ENV) == "account_uid"


def test_parent_environment_cannot_supply_the_required_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AGY_CLI_DISABLE_AUTO_UPDATE", "1")
    monkeypatch.setattr(os, "lstat", _forbid)
    assert prep.call_refusal(Path("invented-home"), uid=UID, env={}) == ("auto_update_not_disabled")


@pytest.mark.parametrize("auth_mode", [0o600, 0o400])
def test_exact_three_lstats_never_open_content(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, auth_mode: int
) -> None:
    outer = tmp_path / ".gemini"
    inner = outer / "antigravity-cli"
    sign_in = inner / "antigravity-oauth-token"
    seen: list[Path] = []

    def lstat(path: Path) -> os.stat_result:
        seen.append(path)
        if path in (outer, inner):
            return _stat(stat.S_IFDIR | 0o700)
        assert path == sign_in
        return _stat(stat.S_IFREG | auth_mode)

    monkeypatch.setenv("AGY_CLI_DISABLE_AUTO_UPDATE", "0")
    with monkeypatch.context() as guarded:
        guarded.setattr(os, "lstat", lstat)
        guarded.setattr(os, "stat", _forbid)
        guarded.setattr(os, "open", _forbid)
        guarded.setattr(builtins, "open", _forbid)
        guarded.setattr(io, "open", _forbid)
        guarded.setattr(Path, "open", _forbid)
        refusal = prep.call_refusal(tmp_path, uid=UID, env=ENV)
    assert refusal is None
    assert seen == [outer, inner, sign_in]


@pytest.mark.parametrize("bad_parent", [0, 1])
@pytest.mark.parametrize(
    ("mode", "reason"),
    [
        (stat.S_IFLNK | 0o700, "account_dir_symlink"),
        (stat.S_IFREG | 0o700, "account_dir_not_dir"),
        (stat.S_IFDIR | 0o755, "account_dir_mode"),
    ],
)
def test_each_refused_parent_stops_before_any_child(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, bad_parent: int, mode: int, reason: str
) -> None:
    parents = [tmp_path / ".gemini", tmp_path / ".gemini" / "antigravity-cli"]
    seen: list[Path] = []

    def lstat(path: Path) -> os.stat_result:
        seen.append(path)
        assert path in parents
        return _stat(mode if path == parents[bad_parent] else stat.S_IFDIR | 0o700)

    monkeypatch.setattr(os, "lstat", lstat)
    assert prep.call_refusal(tmp_path, uid=UID, env=ENV) == reason
    assert seen == parents[: bad_parent + 1]


@pytest.mark.parametrize("error", [FileNotFoundError, PermissionError, NotADirectoryError, OSError])
def test_unreadable_metadata_is_refused_without_diagnostic_echo(
    monkeypatch: pytest.MonkeyPatch, error: type[OSError]
) -> None:
    def inaccessible(_path: Path) -> os.stat_result:
        raise error("invented untrusted diagnostic")

    monkeypatch.setattr(os, "lstat", inaccessible)
    assert prep.view_of(Path("invented-home")) == MISSING
    assert prep.call_refusal(Path("invented-home"), uid=UID, env=ENV) == "account_dir_missing"


@pytest.mark.parametrize(
    ("mode", "is_dir", "is_file", "is_symlink"),
    [
        (stat.S_IFDIR | 0o700, True, False, False),
        (stat.S_IFREG | 0o600, False, True, False),
        (stat.S_IFLNK | 0o777, False, False, True),
        (stat.S_IFIFO | 0o600, False, False, False),
    ],
)
def test_lstat_wrapper_preserves_kind_mode_owner(
    monkeypatch: pytest.MonkeyPatch, mode: int, is_dir: bool, is_file: bool, is_symlink: bool
) -> None:
    monkeypatch.setattr(os, "lstat", lambda _path: _stat(mode))
    assert prep.view_of(Path("invented-home")) == prep.EntryView(
        exists=True,
        is_symlink=is_symlink,
        is_dir=is_dir,
        is_file=is_file,
        mode=stat.S_IMODE(mode),
        uid=UID,
    )


def test_settings_merge_preserves_unrelated_values_and_does_not_mutate_input() -> None:
    unrelated: dict[str, object] = {"theme": "light", "scale": 1.25}
    original: dict[str, object] = {
        "enableTelemetry": True,
        "toolPermission": "ask",
        "useG1Credits": True,
        "unrelated": unrelated,
    }
    prepared = prep.merge_settings(MappingProxyType(original))
    assert original == {
        "enableTelemetry": True,
        "toolPermission": "ask",
        "useG1Credits": True,
        "unrelated": {"theme": "light", "scale": 1.25},
    }
    assert prepared == {**SETTINGS, "unrelated": unrelated}
    assert prep.settings_refusal(prepared) is None
    assert prep.merge_settings(prepared) == prepared


def test_missing_settings_are_completed_without_io(monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as guarded:
        guarded.setattr(os, "lstat", _forbid)
        guarded.setattr(os, "open", _forbid)
        guarded.setattr(builtins, "open", _forbid)
        guarded.setattr(io, "open", _forbid)
        guarded.setattr(Path, "open", _forbid)
        prepared = prep.merge_settings({})
        refusal = prep.settings_refusal(prepared)
    assert prepared == SETTINGS
    assert refusal is None


@pytest.mark.parametrize(
    ("key", "value", "reason"),
    [
        ("enableTelemetry", True, "settings_telemetry"),
        ("enableTelemetry", 0, "settings_telemetry"),
        ("enableTelemetry", "false", "settings_telemetry"),
        ("enableTelemetry", None, "settings_telemetry"),
        ("toolPermission", "ask", "settings_tool_permission"),
        ("toolPermission", "STRICT", "settings_tool_permission"),
        ("toolPermission", False, "settings_tool_permission"),
        ("useG1Credits", True, "settings_credits"),
        ("useG1Credits", 0, "settings_credits"),
        ("useG1Credits", "false", "settings_credits"),
        ("useG1Credits", None, "settings_credits"),
    ],
)
def test_settings_must_contain_the_exact_declared_scalar(
    key: str, value: object, reason: str
) -> None:
    settings = {**SETTINGS, key: value}
    assert prep.settings_refusal(settings) == reason


@pytest.mark.parametrize(
    ("key", "reason"),
    [
        ("enableTelemetry", "settings_telemetry"),
        ("toolPermission", "settings_tool_permission"),
        ("useG1Credits", "settings_credits"),
    ],
)
def test_each_required_setting_must_exist(key: str, reason: str) -> None:
    settings = dict(SETTINGS)
    del settings[key]
    assert prep.settings_refusal(settings) == reason


def test_settings_merge_refuses_non_text_keys_without_echo() -> None:
    invalid = cast("Mapping[str, object]", {1: "invented untrusted value"})
    with pytest.raises(ValueError, match=r"^settings_key$"):
        prep.merge_settings(invalid)
