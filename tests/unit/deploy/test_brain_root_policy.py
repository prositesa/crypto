# ruff: noqa: INP001
"""Pure IMAGE policy controls; fixture trust is explicitly injected, never vendor approval."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
from pathlib import Path

import pytest
from deploy.router import brain_root_policy as policy
from deploy.router import brain_spawn_helper as helper


@pytest.fixture
def installed_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    root = tmp_path / "releases"
    release = root / "sv_fixture"
    table = release / "trader_safebox/attestd/data/deciders.toml"
    table.parent.mkdir(parents=True)
    original = Path("src/trader_safebox/attestd/data/deciders.toml").read_bytes()
    table.write_bytes(
        original.replace(b'tree_sha256 = ""', b'tree_sha256 = "' + b"a" * 64 + b'"', 1)
    )
    _receipt(release, table)
    monkeypatch.setattr(policy, "_RELEASE_ROOT", root)
    # Only this pure table fixture replaces root custody. Native tests use the real checker.
    monkeypatch.setattr(policy, "_protected_bytes", lambda path, _limit: path.read_bytes())
    return release, table


def _receipt(release: Path, table: Path) -> None:
    (release / "root.trust.json").write_text(
        json.dumps(
            {
                "format": 1,
                "sv": release.name,
                "seq": 1,
                "bundle_sha256": "b" * 64,
                "table_sha256": hashlib.sha256(table.read_bytes()).hexdigest(),
            }
        ),
        encoding="utf-8",
    )


def _call(**changes: object) -> bytes:
    value: dict[str, object] = {
        "helper_mode": "CALL",
        "provider": "claude_cli",
        "kind": "FINAL",
        "model": "sonnet",
        "system": "actual charter\n\nrole",
        "prompt": "actual prompt",
        "schema_id": "brain.decision.v1",
        "schema": '{"type":"object","properties":{"ratio":{"minimum":0.5}}}',
    }
    value.update(changes)
    return json.dumps(value, ensure_ascii=True).encode("ascii")


def test_real_protected_reader_refuses_non_root_or_writable_source(tmp_path: Path) -> None:
    source = tmp_path / "root.trust.json"
    source.write_text("{}", encoding="utf-8")
    with pytest.raises(helper.HelperError):
        policy._protected_bytes(source, 4096)


def test_signed_installer_receipt_is_required_before_table_parse(
    installed_table: tuple[Path, Path],
) -> None:
    release, _ = installed_table
    (release / "root.trust.json").unlink()
    with pytest.raises(helper.HeldError, match="approved installed release is absent"):
        policy.RootPolicy.from_paths(release)


def test_arbitrary_remote_receipt_path_cannot_select_a_table(tmp_path: Path) -> None:
    with pytest.raises(helper.HelperError, match="installed release path"):
        policy.RootPolicy.from_paths(tmp_path)


def test_table_mutation_without_installer_receipt_refuses(
    installed_table: tuple[Path, Path],
) -> None:
    release, table = installed_table
    loaded = policy.RootPolicy.from_paths(release)
    table.write_bytes(table.read_bytes() + b"\n# changed after install\n")
    with pytest.raises(helper.HelperError, match="table digest changed"):
        loaded.resolve(_call())


def test_even_new_valid_receipt_cannot_replace_active_release(
    installed_table: tuple[Path, Path],
) -> None:
    release, table = installed_table
    loaded = policy.RootPolicy.from_paths(release)
    table.write_bytes(table.read_bytes() + b"\n# installed successor\n")
    _receipt(release, table)
    with pytest.raises(helper.HelperError, match="release changed"):
        loaded.resolve(_call())


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("uid", 0),
        ("argv", ["/bin/sh"]),
        ("env", {"LD_PRELOAD": "x"}),
        ("home", "/"),
        ("trusted", True),
    ],
)
def test_request_never_supplies_privileged_fields(
    installed_table: tuple[Path, Path], field: str, value: object
) -> None:
    loaded = policy.RootPolicy.from_paths(installed_table[0])
    with pytest.raises(helper.HelperError, match="unknown policy field"):
        loaded.resolve(_call(**{field: value}))


def test_empty_cli_pin_never_becomes_a_trusted_launch(installed_table: tuple[Path, Path]) -> None:
    loaded = policy.RootPolicy.from_paths(installed_table[0])
    with pytest.raises(helper.HeldError, match="tree or timeout remains unknown"):
        loaded.resolve(_call(provider="agy_cli", model="gemini-pro"))


def test_final_timeout_can_only_narrow_trusted_role_limit(
    installed_table: tuple[Path, Path],
) -> None:
    loaded = policy.RootPolicy.from_paths(installed_table[0])
    assert loaded.resolve(_call(timeout_ms=300000)).timeout_ms == 210000
    assert loaded.resolve(_call(timeout_ms=17)).timeout_ms == 17
    with pytest.raises(helper.HelperError, match="bounded policy integer"):
        loaded.resolve(_call(timeout_ms=True))


def test_login_does_not_require_an_auth_file_and_cannot_override_home(
    installed_table: tuple[Path, Path],
) -> None:
    loaded = policy.RootPolicy.from_paths(installed_table[0])
    launch = loaded.resolve(b'{"helper_mode":"LOGIN","provider":"claude_cli"}')
    assert launch.account == ()
    assert launch.home == Path("/home/ai/claude")
    assert launch.timeout_ms == helper.SIGN_IN_TTL_MS
    assert launch.cli_uid == 1101
    with pytest.raises(helper.HelperError):
        loaded.resolve(b'{"helper_mode":"LOGIN","provider":"claude_cli","timeout_ms":1}')


def test_uncaptured_device_login_and_menu_logout_remain_held(
    installed_table: tuple[Path, Path],
) -> None:
    release, table = installed_table
    table.write_bytes(
        table.read_bytes().replace(b'tree_sha256 = ""', b'tree_sha256 = "' + b"a" * 64 + b'"')
    )
    _receipt(release, table)
    loaded = policy.RootPolicy.from_paths(release)
    for provider_name, mode in (("codex_cli", "LOGIN"), ("agy_cli", "REMOVE")):
        with pytest.raises(helper.HeldError, match="command is absent or uncaptured"):
            loaded.resolve(
                json.dumps({"helper_mode": mode, "provider": provider_name}).encode("ascii")
            )


def test_render_uses_frozen_rows_and_literal_json_braces(
    installed_table: tuple[Path, Path], tmp_path: Path
) -> None:
    loaded = policy.RootPolicy.from_paths(installed_table[0])
    launch = loaded.resolve(_call())
    paths = helper.RunPaths(tmp_path, tmp_path / "in", tmp_path / "tmp", tmp_path / "cwd")
    rendered = loaded.render(launch, paths)
    assert rendered.argv[rendered.argv.index("--tools") + 1] == ""
    assert rendered.argv[rendered.argv.index("--disallowedTools") + 1] == "mcp__*"
    assert (
        rendered.argv[rendered.argv.index("--settings") + 1]
        == '{"disableAllHooks":true,"disableClaudeAiConnectors":true}'
    )
    assert rendered.argv[rendered.argv.index("--system-prompt-file") + 1] == str(
        paths.inputs / "system.txt"
    )
    assert "--bare" not in rendered.argv
    assert dict(rendered.env)["HOME"] == "/home/ai/claude"
    assert dict(rendered.env)["DISABLE_AUTOUPDATER"] == "1"
    assert rendered.prompt == b"actual prompt"


def test_login_render_uses_pty_term_and_frozen_command(
    installed_table: tuple[Path, Path], tmp_path: Path
) -> None:
    loaded = policy.RootPolicy.from_paths(installed_table[0])
    launch = loaded.resolve(b'{"helper_mode":"LOGIN","provider":"claude_cli"}')
    rendered = loaded.render(
        launch, helper.RunPaths(tmp_path, tmp_path / "in", tmp_path / "tmp", tmp_path / "cwd")
    )
    assert rendered.argv == ("auth", "login")
    assert dict(rendered.env)["TERM"] == "xterm-256color"
    assert rendered.system == rendered.prompt == rendered.schema == b""


@pytest.mark.parametrize(
    "changes",
    [
        {"schema_id": "brain.forecast.v1"},
        {"schema": '{"x":1,"x":2}'},
        {"schema": "{" * 33 + "}" * 33},
        {"schema": '{"x":NaN}'},
        {"system": "x" * (65538 + 1)},
        {"schema": "x" * (32768 + 1)},
    ],
)
def test_schema_and_rendered_byte_limits_refuse_before_spawn(
    installed_table: tuple[Path, Path], changes: dict[str, object]
) -> None:
    loaded = policy.RootPolicy.from_paths(installed_table[0])
    with pytest.raises(helper.HelperError):
        loaded.resolve(_call(**changes))


def test_version_never_receives_prompt_or_schema(installed_table: tuple[Path, Path]) -> None:
    loaded = policy.RootPolicy.from_paths(installed_table[0])
    with pytest.raises(helper.HelperError, match="frozen probe carries data"):
        loaded.resolve(_call(kind="VERSION"))
    launch = loaded.resolve(_call(kind="VERSION", system="", prompt="", schema_id="", schema=""))
    assert launch.account == ()


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'DISABLE_AUTOUPDATER", "1"', b'DISABLE_AUTOUPDATER", "0"'),
        (b"cli_uid = 1101", b"cli_uid = 1102"),
        (b"max_concurrent = 3", b"max_concurrent = 4"),
        (b'LANG", "C.UTF-8"', b'OPENAI_FORGED", "x"'),
    ],
)
def test_unsafe_signed_table_still_refuses_image_constraints(
    installed_table: tuple[Path, Path], old: bytes, new: bytes
) -> None:
    release, table = installed_table
    assert old in table.read_bytes()
    table.write_bytes(table.read_bytes().replace(old, new, 1))
    _receipt(release, table)
    with pytest.raises(helper.HelperError):
        policy.RootPolicy.from_paths(release)


def test_forged_launch_binary_never_passes_table_binding(
    installed_table: tuple[Path, Path],
) -> None:
    loaded = policy.RootPolicy.from_paths(installed_table[0])
    launch = loaded.resolve(_call())
    with pytest.raises(helper.HelperError, match="approved profile"):
        loaded.verify_tree(dataclasses.replace(launch, binary=Path("/bin/sh")))


def test_tree_walk_refuses_foreign_ownership_before_reading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(helper, "_root_parents", lambda _path: None)
    tree = tmp_path / "cli"
    tree.mkdir(mode=0o755)
    (tree / "binary").write_bytes(b"fixture")
    assert tree.stat().st_uid == os.geteuid() == 1000
    with pytest.raises(helper.HelperError, match="foreign-owned"):
        policy.tree_sha256(tree)
