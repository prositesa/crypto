# ruff: noqa: INP001
"""Pure IMAGE policy controls; fixture trust is explicitly injected, never vendor approval."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Self

import pytest
from deploy.router import brain_account_homes as homes
from deploy.router import brain_root_policy as policy
from deploy.router import brain_spawn_helper as helper

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


@pytest.fixture
def installed_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    root = tmp_path / "releases"
    release = root / "sv_fixture"
    table = release / "trader_safebox/attestd/data/deciders.toml"
    table.parent.mkdir(parents=True)
    for parent in table.parents:
        if parent == root:
            break
        parent.chmod(0o755)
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


_TABLE_ACCOUNT = "acc_" + "0" * 26
_TABLE_BOOT = "01234567-89ab-cdef-0123-456789abcdef"


def _table_context_row(mode: str) -> dict[str, object]:
    # Closed DATA only. This fixture never supplies HOME custody or spawns a CLI.
    shared: dict[str, object] = {
        "provider_id": "claude_cli",
        "runner_uid": 1131,
        "account_id": _TABLE_ACCOUNT,
        "boot_id": _TABLE_BOOT,
        "time_namespace": "time:[7]",
        "issued_mono_ns": 1,
        "expires_mono_ns": 100,
        "start_nonce": "a" * 32,
    }
    if mode == "LOGIN":
        return shared | {
            "format": "brain.account-login-context.v1",
            "core_signin_session_id": "sgn_" + "0" * 26,
            "account_add_record_hash": "b" * 64,
            "signin_admin_record_hash": "c" * 64,
        }
    return shared | {
        "format": "brain.account-call-context.v1",
        "call_id": "cal_" + "0" * 26,
        "call_payload_sha256": "d" * 64,
        "kind": "FINAL",
        "model": "sonnet",
        "episode_id": "epi_" + "0" * 26,
        "request_sha256": "e" * 64,
        "dispatch_record_hash": "f" * 64,
        "invocation_record_hash": "a" * 64,
    }


def _table_context_bytes(mode: str) -> bytes:
    return (
        json.dumps(_table_context_row(mode), sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("ascii")


def _table_context_ref(mode: str) -> str:
    return (
        "login/claude_cli.json"
        if mode == "LOGIN"
        else "calls/cal_" + "0" * 26 + "." + "d" * 64 + ".json"
    )


def _table_request(mode: str = "CALL", **changes: object) -> bytes:
    value = (
        json.loads(_call()) if mode == "CALL" else {"helper_mode": mode, "provider": "claude_cli"}
    )
    value.update(
        {
            "helper_version": 2,
            "account_id": _TABLE_ACCOUNT,
            "context_ref": _table_context_ref(mode),
            "context_sha256": hashlib.sha256(_table_context_bytes(mode)).hexdigest(),
        }
    )
    value.update(changes)
    return json.dumps(value, ensure_ascii=True).encode("ascii")


class _TableContextData:
    """Only the context-source seam of the old pure table fixture, never AccountHomes."""

    def __init__(self) -> None:
        self.issued: list[homes.AccountContext] = []

    def resolve(
        self,
        provider: str,
        account_id: str,
        mode: str,
        kind: str,
        model: str,
        reference: str,
        sha256: str,
    ) -> homes.AccountContext:
        result = homes.decode_context(
            _table_context_bytes(mode),
            provider=provider,
            account_id=account_id,
            mode=mode,
            kind=kind,
            model=model,
            reference=reference,
            sha256=sha256,
            stamp=homes.KernelStamp(_TABLE_BOOT, "time:[7]", 10),
        )
        self.issued.append(result)
        return result

    def check_context(self, context: homes.AccountContext) -> None:
        assert any(context is issued for issued in self.issued)


def _table_bound_policy(
    installed: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> policy.RootPolicy:
    loaded = policy.RootPolicy.from_paths(installed[0])
    # Original production path really refuses the old unbound request first.
    with pytest.raises(helper.HeldError, match="version2"):
        loaded.resolve(_call())
    monkeypatch.setattr(loaded, "account_homes", _TableContextData())
    return loaded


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
        ("protocol_version", 0),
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
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded = _table_bound_policy(installed_table, monkeypatch)
    assert loaded.resolve(_table_request(timeout_ms=300000)).timeout_ms == 210000
    assert loaded.resolve(_table_request(timeout_ms=17)).timeout_ms == 17
    with pytest.raises(helper.HelperError, match="bounded policy integer"):
        loaded.resolve(_table_request(timeout_ms=True))


def test_login_does_not_require_an_auth_file_and_cannot_override_home(
    installed_table: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded = _table_bound_policy(installed_table, monkeypatch)
    launch = loaded.resolve(_table_request("LOGIN"))
    assert launch.account == ()
    assert type(launch.account_context) is homes.AccountContext
    assert launch.home_custody is None  # Pure decoded DATA is not native HOME custody.
    assert launch.home == Path("/home/ai/claude/accounts") / _TABLE_ACCOUNT / "home"
    assert launch.timeout_ms == helper.SIGN_IN_TTL_MS
    assert launch.cli_uid == 1101
    assert launch.protocol_version == 1
    assert loaded.protocol_version == 1
    with pytest.raises(helper.HelperError):
        loaded.resolve(b'{"helper_mode":"LOGIN","provider":"claude_cli","timeout_ms":1}')
    with pytest.raises(helper.HelperError, match="invalid account request fields"):
        loaded.resolve(_table_request("LOGIN", timeout_ms=1))


def test_uncaptured_device_login_and_menu_logout_remain_held(
    installed_table: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release, table = installed_table
    table.write_bytes(
        table.read_bytes().replace(b'tree_sha256 = ""', b'tree_sha256 = "' + b"a" * 64 + b'"')
    )
    _receipt(release, table)
    loaded = _table_bound_policy((release, table), monkeypatch)
    for provider_name, mode in (("codex_cli", "LOGIN"), ("agy_cli", "REMOVE")):
        reason = (
            "command is absent or uncaptured"
            if mode == "LOGIN"
            else "genuine logout operation context unavailable"
        )
        with pytest.raises(helper.HeldError, match=reason):
            loaded.resolve(_table_request(mode, provider=provider_name))


def test_render_uses_frozen_rows_and_literal_json_braces(
    installed_table: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    loaded = _table_bound_policy(installed_table, monkeypatch)
    launch = loaded.resolve(_table_request())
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
    assert dict(rendered.env)["HOME"] == str(
        Path("/home/ai/claude/accounts") / _TABLE_ACCOUNT / "home"
    )
    assert dict(rendered.env)["DISABLE_AUTOUPDATER"] == "1"
    assert rendered.prompt == b"actual prompt"


def test_actual_final_review_schema_resolves_only_for_approved_kind(
    installed_table: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    loaded = _table_bound_policy(installed_table, monkeypatch)
    assert loaded.schemas["FINAL"] == ("brain.decision.v1", "review.v2")
    launch = loaded.resolve(_table_request(schema_id="review.v2"))
    assert launch.kind == "FINAL"
    assert launch.schema == b'{"type":"object","properties":{"ratio":{"minimum":0.5}}}'

    with pytest.raises(helper.HelperError, match="prompt or admitted schema absent"):
        loaded.resolve(_table_request(kind="ADVISOR", schema_id="review.v2"))
    with pytest.raises(helper.HelperError, match="prompt or admitted schema absent"):
        loaded.resolve(_table_request(schema_id="review.v1"))


@pytest.mark.parametrize("unapproved", ["review.v1", "review.v20", "reviewxv2", "xreview.v2"])
def test_unapproved_review_schema_in_installed_table_is_refused(
    installed_table: tuple[Path, Path], unapproved: str
) -> None:
    release, table = installed_table
    original = table.read_bytes()
    assert original.count(b'"review.v2"') == 1
    table.write_bytes(original.replace(b'"review.v2"', f'"{unapproved}"'.encode("ascii")))
    _receipt(release, table)
    with pytest.raises(helper.HelperError, match="approved schema rows refused"):
        policy.RootPolicy.from_paths(release)


def test_login_render_uses_pty_term_and_frozen_command(
    installed_table: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    loaded = _table_bound_policy(installed_table, monkeypatch)
    launch = loaded.resolve(_table_request("LOGIN"))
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
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded = _table_bound_policy(installed_table, monkeypatch)
    launch = loaded.resolve(_table_request())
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


@pytest.mark.parametrize("content", [b"[]", b'{"x":1,"x":2}', b'{"x":NaN}', b"x" * 65537])
def test_settings_reader_refuses_malformed_or_oversized_object(
    tmp_path: Path, content: bytes
) -> None:
    path = tmp_path / "settings.json"
    path.write_bytes(content)
    path.chmod(0o600)
    descriptor = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises(helper.HelperError):
            policy._settings_read(descriptor, "settings.json", os.geteuid())
    finally:
        os.close(descriptor)


def test_settings_read_preserves_unicode_user_keys_and_finite_numbers(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text('{"user":"اختبار","ratio":0.5,"enableTelemetry":true}', encoding="utf-8")
    path.chmod(0o600)
    descriptor = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        assert policy._settings_read(descriptor, "settings.json", os.geteuid()) == {
            "user": "اختبار",
            "ratio": 0.5,
            "enableTelemetry": True,
        }
    finally:
        os.close(descriptor)


def test_settings_reader_never_follows_a_symlink_or_accepts_a_hardlink(tmp_path: Path) -> None:
    target = tmp_path / "auth-fixture-do-not-read"
    target.write_bytes(b"not JSON and not a real credential")
    target.chmod(0o600)
    path = tmp_path / "settings.json"
    path.symlink_to(target)
    descriptor = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises(OSError, match="Too many levels"):
            policy._settings_read(descriptor, "settings.json", os.geteuid())
        path.unlink()
        os.link(target, path)
        with pytest.raises(helper.HelperError, match="SETTINGS_REFUSED"):
            policy._settings_read(descriptor, "settings.json", os.geteuid())
    finally:
        os.close(descriptor)


def test_agy_settings_metadata_requires_exact_paths_values_and_types() -> None:
    row = {
        "path": ".gemini/antigravity-cli/settings.json",
        "overrides": {"enableTelemetry": False, "toolPermission": "strict", "useG1Credits": False},
    }
    assert policy._settings_row(row, "agy_cli") == row["path"]
    for changed in (
        {**row, "path": ".gemini/antigravity-cli/antigravity-oauth-token"},
        {
            **row,
            "overrides": {"enableTelemetry": 0, "toolPermission": "strict", "useG1Credits": False},
        },
    ):
        with pytest.raises(helper.HelperError):
            policy._settings_row(changed, "agy_cli")


def test_unpinned_profiles_are_not_enumerated_as_installed(
    installed_table: tuple[Path, Path],
) -> None:
    release, table = installed_table
    table.write_bytes(
        table.read_bytes().replace(b'tree_sha256 = "' + b"a" * 64 + b'"', b'tree_sha256 = ""')
    )
    _receipt(release, table)
    assert policy.RootPolicy.from_paths(release).installed_providers() == ()


def test_tree_file_own_read_allows_access_time_update(tmp_path: Path) -> None:
    # This is the descriptor/hash leaf, using a real tester-owned file, not root admission.
    path = tmp_path / "immutable-tree-file"
    payload = b"frozen CLI tree fixture\n"
    path.write_bytes(payload)
    path.chmod(0o444)
    original = path.lstat()
    os.utime(path, ns=(0, original.st_mtime_ns))
    staged = path.lstat()
    assert staged.st_atime_ns == 0
    assert staged.st_mtime_ns == original.st_mtime_ns
    assert stat.S_IMODE(staged.st_mode) == 0o444
    assert staged.st_uid == os.geteuid()

    measured = policy._tree_file(path)

    assert measured == (len(payload), hashlib.sha256(payload).hexdigest())
    after = path.lstat()
    assert after.st_mtime_ns == staged.st_mtime_ns
    assert after.st_mode == staged.st_mode
    assert after.st_uid == staged.st_uid


@pytest.mark.parametrize("mutation", ["content", "metadata"])
def test_tree_file_mutation_during_actual_read_still_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    path = tmp_path / "changing-tree-file"
    path.write_bytes(b"initial CLI fixture\n")
    path.chmod(0o444)
    before = path.lstat()
    fdopen = os.fdopen
    mutated = False

    def reader(descriptor: int, mode: str, *, closefd: bool) -> object:
        details = os.fstat(descriptor)
        if (details.st_dev, details.st_ino) != (before.st_dev, before.st_ino):
            return fdopen(descriptor, mode, closefd=closefd)
        assert mode == "rb"
        stream = fdopen(descriptor, "rb", closefd=closefd)

        class MutatingReader:
            def __enter__(self) -> Self:
                return self

            def __exit__(self, *_args: object) -> None:
                stream.close()

            def read(self, count: int) -> bytes:
                nonlocal mutated
                data = stream.read(count)
                if data and not mutated:
                    mutated = True
                    if mutation == "content":
                        path.chmod(0o644)
                        with path.open("ab") as writer:
                            writer.write(b"actual appended mutation\n")
                        path.chmod(0o444)
                    else:
                        path.chmod(0o400)
                return data

        return MutatingReader()

    monkeypatch.setattr(os, "fdopen", reader)
    with pytest.raises(helper.HelperError, match=r"^CLI file changed$"):
        policy._tree_file(path)
    assert mutated is True
    after = path.lstat()
    assert after.st_ino == before.st_ino
    assert after.st_uid == before.st_uid
    if mutation == "content":
        assert after.st_size > before.st_size
        assert after.st_mode == before.st_mode
    else:
        assert stat.S_IMODE(after.st_mode) == 0o400
        assert after.st_size == before.st_size


@contextmanager
def _during_actual_read(path: Path, mutate: Callable[[], None]) -> Iterator[None]:
    before = path.lstat()
    fdopen = os.fdopen
    mutated = False

    def reader(descriptor: int, mode: str, *, closefd: bool) -> object:
        details = os.fstat(descriptor)
        if (details.st_dev, details.st_ino) != (before.st_dev, before.st_ino):
            return fdopen(descriptor, mode, closefd=closefd)
        assert mode == "rb"
        stream = fdopen(descriptor, "rb", closefd=closefd)

        class MutatingReader:
            def __enter__(self) -> Self:
                return self

            def __exit__(self, *_args: object) -> None:
                stream.close()

            def read(self, count: int) -> bytes:
                nonlocal mutated
                data = stream.read(count)
                if data and not mutated:
                    mutated = True
                    mutate()
                return data

        return MutatingReader()

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(os, "fdopen", reader)
        yield
    assert mutated is True


@pytest.mark.parametrize("mutation", ["content", "metadata", "replacement"])
def test_settings_file_mutation_during_actual_read_still_refuses(
    tmp_path: Path, mutation: str
) -> None:
    path = tmp_path / "settings.json"
    payload = b'{"user":"preserved"}'
    path.write_bytes(payload)
    path.chmod(0o600)
    before = path.lstat()

    def mutate() -> None:
        if mutation == "content":
            # Still valid JSON: a byte-level mutation must fail before parsing.
            with path.open("ab") as stream:
                stream.write(b" ")
        elif mutation == "metadata":
            path.chmod(0o400)
        else:
            path.rename(tmp_path / "original-settings.json")
            path.write_bytes(payload)
            path.chmod(0o600)

    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        with (
            _during_actual_read(path, mutate),
            pytest.raises(helper.HelperError, match=r"^SETTINGS_REFUSED$"),
        ):
            policy._settings_read(parent, path.name, os.geteuid())
    finally:
        os.close(parent)
    after = path.lstat()
    assert after.st_uid == before.st_uid == os.geteuid()
    if mutation == "content":
        assert after.st_size == before.st_size + 1
        assert after.st_mode == before.st_mode
    elif mutation == "metadata":
        assert stat.S_IMODE(after.st_mode) == 0o400
        assert after.st_size == before.st_size
    else:
        assert after.st_ino != before.st_ino
        assert after.st_size == before.st_size
        assert after.st_mode == before.st_mode
        assert path.read_bytes() == payload
        assert (tmp_path / "original-settings.json").lstat().st_ino == before.st_ino


def test_settings_reader_correlates_path_after_actual_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "settings.json"
    payload = b'{"user":"preserved"}'
    path.write_bytes(payload)
    path.chmod(0o600)
    original = tmp_path / "original-settings.json"
    open_file = os.open
    parent = open_file(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    switched = False

    def swap_after_open(name: str, flags: int, *, dir_fd: int | None = None) -> int:
        nonlocal switched
        descriptor = open_file(name, flags, dir_fd=dir_fd)
        assert name == path.name
        assert dir_fd == parent
        path.rename(original)
        path.write_bytes(payload)
        path.chmod(0o600)
        held = os.fstat(descriptor)
        replacement = path.lstat()
        assert held.st_ino == original.lstat().st_ino != replacement.st_ino
        assert held.st_nlink == replacement.st_nlink == 1
        assert held.st_mode == replacement.st_mode
        assert held.st_size == replacement.st_size
        assert held.st_uid == replacement.st_uid == os.geteuid()
        switched = True
        return descriptor

    def refuse_read(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("a path/descriptor mismatch reached content reading")

    monkeypatch.setattr(os, "open", swap_after_open)
    monkeypatch.setattr(os, "fdopen", refuse_read)
    try:
        with pytest.raises(helper.HelperError, match=r"^SETTINGS_REFUSED$"):
            policy._settings_read(parent, path.name, os.geteuid())
    finally:
        os.close(parent)
    assert switched is True
    assert path.read_bytes() == original.read_bytes() == payload


def _native_protected_read_fences(root: Path) -> None:
    path = root / "protected-read.json"
    for mutation in ("content", "metadata"):
        path.write_bytes(b'{"value":"fixture"}')
        path.chmod(0o444)
        before = path.lstat()
        assert before.st_uid == before.st_gid == 0
        assert before.st_nlink == 1

        def mutate(kind: str = mutation) -> None:
            if kind == "content":
                path.chmod(0o644)
                with path.open("ab") as stream:
                    stream.write(b" ")
                path.chmod(0o444)
            else:
                path.chmod(0o400)

        with (
            _during_actual_read(path, mutate),
            pytest.raises(helper.HelperError, match=r"^approved file changed$"),
        ):
            policy._protected_bytes(path, 4096)
        after = path.lstat()
        assert after.st_ino == before.st_ino
        assert after.st_uid == after.st_gid == 0
        if mutation == "content":
            assert after.st_size == before.st_size + 1
            assert after.st_mode == before.st_mode
        else:
            assert stat.S_IMODE(after.st_mode) == 0o400
            assert after.st_size == before.st_size
    path.unlink()


def _native_policy_tree(root: Path) -> tuple[Path, Path]:
    binary = root / "bin/claude_cli/2.1.292/bin/claude"
    binary.parent.mkdir(parents=True)
    for path in (root / "bin", *binary.parents):
        if path == root:
            break
        path.chmod(0o755)
    binary.write_bytes(b"#!/bin/sh\nexit 0\n")
    binary.chmod(0o555)
    tree = binary.parent.parent
    actual = policy.tree_sha256(tree)
    (tree / "link").symlink_to(binary)
    try:
        link = (tree / "link").lstat()
        assert stat.S_ISLNK(link.st_mode)
        assert link.st_uid == 0
        assert stat.S_IMODE(link.st_mode) == 0o777
        # The actual Linux symlink's 0777 metadata fails the preceding custody
        # guard. The later entry-kind guard is not the branch this fixture reaches.
        with pytest.raises(helper.HelperError, match=r"^CLI tree is mutable or foreign-owned$"):
            policy.tree_sha256(tree)
    finally:
        (tree / "link").unlink()
    os.link(binary, tree / "hardlink")
    try:
        with pytest.raises(helper.HelperError, match="CLI file identity refused"):
            policy.tree_sha256(tree)
    finally:
        (tree / "hardlink").unlink()
    os.chown(binary, 1102, 1102)
    try:
        with pytest.raises(helper.HelperError, match="foreign-owned"):
            policy.tree_sha256(tree)
    finally:
        os.chown(binary, 0, 0)
    assert policy.tree_sha256(tree) == actual
    return binary, tree


def _native_installed_policy(root: Path, binary: Path, tree: Path) -> None:
    release = root / "releases/sv_fixture"
    table = release / "trader_safebox/attestd/data/deciders.toml"
    table.parent.mkdir(parents=True)
    for parent in table.parents:
        if parent == root:
            break
        parent.chmod(0o755)
    source = Path("src/trader_safebox/attestd/data/deciders.toml").read_bytes()
    source = source.replace(
        b'tree_sha256 = ""', b'tree_sha256 = "' + policy.tree_sha256(tree).encode("ascii") + b'"', 1
    )
    source = source.replace(
        b"/data/bin/claude_cli/2.1.292/bin/claude", str(binary).encode("utf-8"), 1
    )
    source = source.replace(b"/data/bin/", (str(root / "bin") + "/").encode("utf-8"))
    table.write_bytes(source)
    table.chmod(0o444)
    _receipt(release, table)
    (release / "root.trust.json").chmod(0o444)
    protected = (table, release / "root.trust.json")
    original_times = {path: path.lstat().st_mtime_ns for path in protected}
    for path in protected:
        os.utime(path, ns=(0, original_times[path]))
        staged = path.lstat()
        assert staged.st_atime_ns == 0
        assert staged.st_mtime_ns == original_times[path]
        assert staged.st_uid == staged.st_gid == 0
        assert stat.S_IMODE(staged.st_mode) == 0o444
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(policy, "_RELEASE_ROOT", root / "releases")
        patch.setattr(policy, "_BIN_ROOT", root / "bin")
        loaded = policy.RootPolicy.from_paths(release)
        launch = loaded.resolve(_call())
        loaded.verify_tree(launch)
        for path in protected:
            after = path.lstat()
            assert after.st_mtime_ns == original_times[path]
            assert after.st_uid == after.st_gid == 0
            assert stat.S_IMODE(after.st_mode) == 0o444
        binary.write_bytes(b"#!/bin/sh\nexit 1\n")
        with pytest.raises(helper.HelperError, match="differs from approved pin"):
            loaded.verify_tree(launch)
        table.write_bytes(table.read_bytes() + b"\n# tampered\n")
        with pytest.raises(helper.HelperError, match="table digest changed"):
            loaded.resolve(_call())


def _native_settings(root: Path) -> None:
    home = root / "homes/agy"
    home.mkdir(parents=True, mode=0o700)
    os.chown(home, 1102, 1102)
    launch = helper.Launch("agy_cli", 1102, root / "unused-binary", home, "a" * 64, 1000)
    relative = ".gemini/antigravity-cli/settings.json"
    policy._write_settings(launch, relative)
    path = home / relative
    assert path.stat().st_uid == 1102
    assert path.stat().st_mode & 0o777 == 0o600
    value = json.loads(path.read_bytes())
    assert value == {"enableTelemetry": False, "toolPermission": "strict", "useG1Credits": False}
    value["user_key"] = "محفوظ"
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    policy._write_settings(launch, relative)
    assert json.loads(path.read_bytes())["user_key"] == "محفوظ"
    original_mtime = path.lstat().st_mtime_ns
    os.utime(path, ns=(0, original_mtime))
    staged = path.lstat()
    assert staged.st_atime_ns == 0
    assert staged.st_uid == staged.st_gid == 1102
    assert staged.st_mtime_ns == original_mtime
    assert stat.S_IMODE(staged.st_mode) == 0o600
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        assert policy._settings_read(parent, path.name, 1102) == value
    finally:
        os.close(parent)
    after = path.lstat()
    assert after.st_mtime_ns == original_mtime
    assert after.st_uid == after.st_gid == 1102
    assert stat.S_IMODE(after.st_mode) == 0o600
    before = path.read_bytes()

    def refuse_replace(*_args: object, **_kwargs: object) -> None:
        raise OSError("synthetic rename failure")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(os, "replace", refuse_replace)
        with pytest.raises(OSError, match="synthetic rename failure"):
            policy._write_settings(launch, relative)
    assert path.read_bytes() == before
    assert not list(path.parent.glob(".settings-*"))
    path.unlink()
    sentinel = path.parent / "auth-fixture-do-not-read"
    sentinel.write_bytes(b"synthetic authentication sentinel")
    sentinel.chmod(0o600)
    os.chown(sentinel, 1102, 1102)
    path.symlink_to(sentinel)
    with pytest.raises(OSError, match="Too many levels"):
        policy._write_settings(launch, relative)
    assert sentinel.read_bytes() == b"synthetic authentication sentinel"


def _native_policy_main() -> None:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise RuntimeError("ROOT_NATIVE_INFRA: actual Linux root required")
    root = Path(tempfile.mkdtemp(prefix="brain-policy-fixture-", dir="/run"))
    root.chmod(0o755)
    try:
        _native_protected_read_fences(root)
        binary, tree = _native_policy_tree(root)
        _native_installed_policy(root, binary, tree)
        _native_settings(root)
        print(  # noqa: T201 - explicit supplemental native report.
            json.dumps(
                {
                    "status": "ROOT_POLICY_FIXTURE_PASS",
                    "controls": [
                        "actual_root_tree_positive",
                        "actual_symlink_hardlink_foreign_uid_refused",
                        "actual_tree_and_table_mutation_refused",
                        "actual_agy_settings_private_chain_owner_mode_unicode_merge",
                        "actual_rename_failure_keeps_previous_and_cleans_temp",
                        "actual_settings_symlink_does_not_read_auth",
                        "actual_protected_receipt_table_old_atime_positive",
                        "actual_settings_old_atime_positive",
                        "actual_protected_read_content_mutation_refused",
                        "actual_protected_read_metadata_mutation_refused",
                    ],
                    "production_release_accepted": False,
                }
            )
        )
    finally:
        shutil.rmtree(root)


if __name__ == "__main__":
    if sys.argv[1:] != ["--root-native-policy"]:
        raise RuntimeError("explicit --root-native-policy fixture mode required")
    _native_policy_main()


@pytest.mark.parametrize(
    ("path", "target", "leaf"),
    [
        ("lib/ollama/libggml.so", "libggml.so.0", "lib/ollama/libggml.so.0.25.3"),
        ("lib/ollama/libllama.so", "libllama.so.0", "lib/ollama/libllama.so.0.5.0"),
        ("lib/ollama/libgomp.so.1", "libgomp.so.1.0.0", "lib/ollama/libgomp.so.1.0.0"),
    ],
)
def test_ollama_v2_original_link_chains_end_at_regular_cpu_file(
    path: str, target: str, leaf: str
) -> None:
    assert policy.ollama_link_leaf(path, target) == leaf


@pytest.mark.parametrize("target", ["/outside", "../outside", "libggml.so", "foreign.so"])
def test_ollama_v2_link_target_is_literal_and_never_followed(target: str) -> None:
    with pytest.raises(helper.HelperError) as error:
        policy.ollama_link_leaf("lib/ollama/libggml.so", target)
    assert error.value.args == ("Ollama literal link target refused",)


def test_installed_tree_format_is_selected_by_closed_provider_version(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected: list[str] = []

    def legacy(_root: Path) -> str:
        selected.append("v1")
        return "a" * 64

    def ollama(_root: Path) -> str:
        selected.append("v2")
        return "b" * 64

    monkeypatch.setattr(policy, "tree_sha256", legacy)
    monkeypatch.setattr(policy, "ollama_tree_sha256", ollama)
    assert policy.installed_tree_sha256(tmp_path, "claude_cli", "2.1.292") == "a" * 64
    assert policy.installed_tree_sha256(tmp_path, "ollama", "0.40.4") == "a" * 64
    assert policy.installed_tree_sha256(tmp_path, "ollama", "0.40.3") == "b" * 64
    assert selected == ["v1", "v1", "v2"]


def test_ollama_v2_measurement_refuses_actual_foreign_tree_before_reading(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(helper, "_root_parents", lambda _root: None)
    tree = tmp_path / "ollama"
    tree.mkdir(mode=0o555)
    assert tree.stat().st_uid == os.geteuid() == 1000
    with pytest.raises(helper.HelperError) as error:
        policy.ollama_tree_sha256(tree)
    assert error.value.args == ("Ollama immutable directory refused",)
