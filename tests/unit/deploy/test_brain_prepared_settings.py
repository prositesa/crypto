# ruff: noqa: INP001
"""Synthetic IMAGE policy/custody projection, never an installed or admitted provider."""

from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from deploy.router import brain_root_policy as policy
from deploy.router import brain_spawn_helper as helper

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

_TOOLS = (
    "Bash",
    "Write",
    "Edit",
    "Read",
    "Grep",
    "Glob",
    "ReadMediaFile",
    "WebSearch",
    "FetchURL",
    "Agent",
    "AgentSwarm",
    "Skill",
    "CronCreate",
    "CronDelete",
    "TaskStop",
)


@dataclass
class _UnitCustody:
    home: Path
    cli_uid: int
    checks: int = 0
    closed: bool = False

    def check(self) -> None:
        if self.closed:
            raise ValueError("synthetic HOME custody closed")
        self.checks += 1
        info = self.home.lstat()
        if info.st_uid != self.cli_uid or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("synthetic HOME custody changed")


    def close(self) -> None:
        self.closed = True

@dataclass(frozen=True)
class PreparedFixture:
    launch: helper.Launch
    tag: str
    env: tuple[tuple[str, str], ...]
    config: Path
    module: ModuleType


def _write(home: Path, relative: str, raw: bytes) -> Path:
    path = home
    for name in Path(relative).parts[:-1]:
        path /= name
        path.mkdir(mode=0o700, exist_ok=True)
    path /= Path(relative).name
    path.write_bytes(raw)
    path.chmod(0o600)
    return path


def _kimi_config(*, conditional: bool = False, hooks: str = "[]") -> bytes:
    text = "telemetry = false\nhooks = " + hooks + "\nunused_float = 0.25\n"
    for tool in _TOOLS:
        text += '\n[[permission.rules]]\ndecision = "deny"\npattern = ' + json.dumps(tool) + "\n"
        if tool == "Read" and conditional:
            text += 'condition = "partial"\n'
    return (text + '\n[providers.synthetic]\napi_key = "unit-sentinel-do-not-export"\n').encode()


@pytest.fixture
def prepared(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> PreparedFixture:
    provider = str(getattr(request, "param", "kimi_cli"))
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    custody = _UnitCustody(home, os.geteuid())
    launch = helper.Launch(
        provider,
        os.geteuid(),
        tmp_path / "unused",
        home,
        "a" * 64,
        1000,
        model="synthetic",
        home_custody=custody,
    )
    tag = "kimi.pre-call.v1" if provider == "kimi_cli" else "copilot.pre-call.v1"
    image = tmp_path / "image"
    image.mkdir()
    root = Path(__file__).resolve().parents[3]
    for name, source in (
        ("brain_kimi_prep.py", "src/trader_harness/providers/kimi/prep.py"),
        ("brain_copilot_prep.py", "src/trader_harness/providers/copilot/prep.py"),
    ):
        (image / name).write_bytes((root / source).read_bytes())
        (image / name).chmod(0o444)
    monkeypatch.setattr(policy, "__file__", str(image / "brain_root_policy.py"))
    monkeypatch.setattr(policy, "_PREP_MODULES", {})

    def unit_image_file(path: Path) -> None:
        # Only custody is projected in this unit. The loader still executes the
        # canonical sibling bytes; no Core/release search path is supplied.
        assert path.parent == image
        assert path.name in {"brain_kimi_prep.py", "brain_copilot_prep.py"}
        assert stat.S_IMODE(path.lstat().st_mode) == 0o444

    monkeypatch.setattr(helper, "_root_file", unit_image_file)
    module = policy._prepared_module(tag)
    env = {"HOME": str(home), "TMPDIR": str(tmp_path / "tmp")}
    if provider == "kimi_cli":
        env.update(KIMI_CODE_NO_AUTO_UPDATE="1", KIMI_DISABLE_TELEMETRY="1", KIMI_DISABLE_CRON="1")
        config = _write(home, ".kimi-code/config.toml", _kimi_config())
    else:
        env.update(COPILOT_HOME=str(home / ".copilot"), COPILOT_AUTO_UPDATE="false")
        config = _write(home, ".copilot/settings.json", b'{"autoUpdate":false,"unused_float":0.25}')
    return PreparedFixture(launch, tag, tuple(env.items()), config, module)


def _check(fixture: PreparedFixture) -> None:
    policy._prepared_settings(
        fixture.launch, policy._ReadonlySettingsPolicy(fixture.tag), fixture.env
    )


@pytest.mark.parametrize("prepared", ["kimi_cli", "copilot_cli"], indirect=True)
def test_actual_file_read_is_readonly_and_uses_the_canonical_pure_policy(
    prepared: PreparedFixture,
) -> None:
    before = prepared.config.read_bytes(), prepared.config.lstat().st_mtime_ns
    _check(prepared)
    assert (prepared.config.read_bytes(), prepared.config.lstat().st_mtime_ns) == before
    custody = prepared.launch.home_custody
    assert isinstance(custody, _UnitCustody)
    assert custody.checks == 2


@pytest.mark.parametrize("prepared", ["kimi_cli", "copilot_cli"], indirect=True)
def test_missing_account_settings_are_held_without_creating_files(
    prepared: PreparedFixture,
) -> None:
    prepared.config.unlink()
    with pytest.raises(helper.HeldError, match="PRECALL_POLICY"):
        _check(prepared)
    assert not prepared.config.exists()


@pytest.mark.parametrize("mutation", ["symlink", "hardlink", "mode", "oversize", "invalid"])
@pytest.mark.parametrize("prepared", ["kimi_cli", "copilot_cli"], indirect=True)
def test_invalid_source_cannot_become_a_policy_pass(
    prepared: PreparedFixture, mutation: str
) -> None:
    if mutation in {"symlink", "hardlink"}:
        target = prepared.config.with_name("synthetic-sentinel")
        prepared.config.rename(target)
        if mutation == "symlink":
            prepared.config.symlink_to(target)
        else:
            os.link(target, prepared.config)
    elif mutation == "mode":
        prepared.config.chmod(0o644)
    elif mutation == "oversize":
        prepared.config.write_bytes(b" " * (64 * 1024 + 1))
    else:
        prepared.config.write_bytes(b"{not-valid")
    with pytest.raises(helper.HeldError, match="PRECALL_POLICY"):
        _check(prepared)


@pytest.mark.parametrize("prepared", ["kimi_cli", "copilot_cli"], indirect=True)
def test_source_change_after_parsing_is_rechecked(
    prepared: PreparedFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    original: Callable[..., str | None] = prepared.module.call_refusal

    def changed(*args: object, **kwargs: object) -> str | None:
        result = original(*args, **kwargs)
        prepared.config.write_bytes(prepared.config.read_bytes() + b"\n ")
        return result

    monkeypatch.setattr(prepared.module, "call_refusal", changed)
    with pytest.raises(helper.HeldError, match="PRECALL_POLICY"):
        _check(prepared)


@pytest.mark.parametrize("conditional", [False, True])
def test_kimi_conditional_policy_and_missing_plugin_evidence(
    prepared: PreparedFixture, conditional: bool
) -> None:
    prepared.config.write_bytes(_kimi_config(conditional=conditional))
    if conditional:
        with pytest.raises(helper.HeldError, match="PRECALL_POLICY"):
            _check(prepared)
    else:
        _check(prepared)  # named plugin-store absence is the vendor EMPTY case


def test_kimi_named_absence_is_rechecked_after_the_pure_check(
    prepared: PreparedFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    original: Callable[..., str | None] = prepared.module.call_refusal

    def appeared(*args: object, **kwargs: object) -> str | None:
        result = original(*args, **kwargs)
        _write(
            prepared.launch.home,
            ".kimi-code/plugins/installed.json",
            b'{"plugins":[{"enabled":true}]}',
        )
        return result

    monkeypatch.setattr(prepared.module, "call_refusal", appeared)
    with pytest.raises(helper.HeldError, match="PRECALL_POLICY"):
        _check(prepared)


@pytest.mark.parametrize("provider", ["kimi_cli", "copilot_cli"])
def test_only_unbound_version_bypasses_account_policy_reads(
    provider: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    launch = helper.Launch(
        provider,
        1106 if provider == "kimi_cli" else 1105,
        Path("/unused"),
        Path("/uncreated"),
        "a" * 64,
        1000,
        kind="VERSION",
    )

    def forbidden(*_args: object, **_kwargs: object) -> None:
        pytest.fail("VERSION attempted an account read")

    monkeypatch.setattr(policy, "_policy_document", forbidden)
    policy._prepared_settings(launch, None, ())
    with pytest.raises(helper.HeldError):
        policy._prepared_settings(replace(launch, mode="LOGIN"), None, ())


@pytest.mark.parametrize(
    ("tag", "provider", "version"),
    [("kimi.pre-call.v1", "kimi_cli", "2.1.1"), ("copilot.pre-call.v1", "copilot_cli", "1.0.95")],
)
def test_root_policy_tag_has_no_free_fields(tag: str, provider: str, version: str) -> None:
    row = policy._settings_row({"policy": tag}, provider, version=version)
    assert isinstance(row, policy._ReadonlySettingsPolicy)
    assert row.policy == tag
    for changed in ({"policy": tag, "path": "/foreign"}, {"policy": tag, "overrides": {}}):
        with pytest.raises(helper.HelperError):
            policy._settings_row(changed, provider, version=version)
    with pytest.raises(helper.HelperError):
        policy._settings_row({"policy": tag}, provider, version="foreign")
