"""Grok B13 pre-call controls: fabricated lstat metadata, never real login files."""

import ast
import builtins
import dataclasses
import io
import os
import stat
from pathlib import Path
from typing import Final

import pytest

from tests.architecture.rules import scope_brain
from trader_harness.providers.grok import prep

UID: Final = 1104
DIRECTORY: Final = prep.EntryView(
    exists=True, is_symlink=False, is_dir=True, is_file=False, mode=0o700, uid=UID
)
AUTH: Final = prep.EntryView(
    exists=True, is_symlink=False, is_dir=False, is_file=True, mode=0o600, uid=UID
)
MISSING: Final = prep.EntryView(
    exists=False, is_symlink=False, is_dir=False, is_file=False, mode=None, uid=None
)


def _stat(mode: int, uid: int = UID) -> os.stat_result:
    return os.stat_result((mode, 0, 0, 1, uid, uid, 0, 0, 0, 0))


def _forbid(*_args: object, **_kwargs: object) -> object:
    pytest.fail("prep must not open files, follow links, or start a process")


def test_captured_path_and_memory_contract() -> None:
    assert prep.ACCOUNT_DIR_NAME == ".grok"
    assert prep.AUTH_FILE_NAME == "auth.json"
    assert prep.ACCOUNT_DIR_MODE == 0o700
    assert frozenset({0o600, 0o400}) == prep.AUTH_FILE_MODES
    assert (prep.MEMORY_ENV_NAME, prep.MEMORY_ENV_VALUE) == ("GROK_MEMORY", "0")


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
def test_directory_kind_and_owner(view: prep.EntryView, reason: str | None) -> None:
    assert prep.account_dir_refusal(view, uid=UID) == reason


@pytest.mark.parametrize(
    "mode", [0, 0o400, 0o600, 0o701, 0o710, 0o750, 0o755, 0o770, 0o777, 0o1700]
)
def test_directory_mode_must_be_exactly_private(mode: int) -> None:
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
        (dataclasses.replace(AUTH, uid=1103), "auth_owner"),
        (dataclasses.replace(AUTH, mode=None), "auth_mode"),
    ],
)
def test_auth_kind_and_owner(view: prep.EntryView, reason: str | None) -> None:
    assert prep.auth_file_refusal(view, uid=UID) == reason


@pytest.mark.parametrize("mode", [0, 0o440, 0o444, 0o604, 0o640, 0o644, 0o660, 0o700, 0o1600])
def test_auth_refuses_broader_and_special_permissions(mode: int) -> None:
    assert prep.auth_file_refusal(dataclasses.replace(AUTH, mode=mode), uid=UID) == "auth_mode"


@pytest.mark.parametrize(
    "env", [{}, {"GROK_MEMORY": "1"}, {"GROK_MEMORY": "false"}, {"GROK_MEMORY": "00"}]
)
def test_memory_must_be_explicitly_disabled(env: dict[str, str]) -> None:
    assert prep.environment_refusal(env) == "memory_not_disabled"


@pytest.mark.parametrize("uid", [-1, True])
def test_invalid_identity_refuses_without_filesystem_access(
    monkeypatch: pytest.MonkeyPatch, uid: int
) -> None:
    monkeypatch.setattr(os, "lstat", _forbid)
    assert prep.call_refusal(Path("isolated-home"), uid=uid, env={"GROK_MEMORY": "0"}) == (
        "account_uid"
    )


def test_missing_memory_refuses_before_lstat(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROK_MEMORY", "0")
    monkeypatch.setattr(os, "lstat", _forbid)
    assert prep.call_refusal(Path("isolated-home"), uid=UID, env={}) == "memory_not_disabled"


@pytest.mark.parametrize("auth_mode", [0o600, 0o400])
def test_call_uses_only_two_exact_lstats_and_never_opens(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, auth_mode: int
) -> None:
    account_dir = tmp_path / ".grok"
    sign_in = account_dir / "auth.json"
    seen: list[Path] = []

    def lstat(path: Path) -> os.stat_result:
        seen.append(path)
        if path == account_dir:
            return _stat(stat.S_IFDIR | 0o700)
        assert path == sign_in
        return _stat(stat.S_IFREG | auth_mode)

    monkeypatch.setenv("GROK_MEMORY", "1")
    with monkeypatch.context() as guarded:
        guarded.setattr(os, "lstat", lstat)
        guarded.setattr(os, "stat", _forbid)
        guarded.setattr(os, "open", _forbid)
        guarded.setattr(builtins, "open", _forbid)
        guarded.setattr(io, "open", _forbid)
        guarded.setattr(Path, "open", _forbid)
        refusal = prep.call_refusal(tmp_path, uid=UID, env={"GROK_MEMORY": "0"})
    assert refusal is None
    assert seen == [account_dir, sign_in]


@pytest.mark.parametrize(
    ("directory_mode", "reason"),
    [(stat.S_IFLNK | 0o700, "account_dir_symlink"), (stat.S_IFREG | 0o700, "account_dir_not_dir")],
)
def test_directory_refusal_never_inspects_auth(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, directory_mode: int, reason: str
) -> None:
    seen: list[Path] = []

    def lstat(path: Path) -> os.stat_result:
        seen.append(path)
        return _stat(directory_mode)

    monkeypatch.setattr(os, "lstat", lstat)
    assert prep.call_refusal(tmp_path, uid=UID, env={"GROK_MEMORY": "0"}) == reason
    assert seen == [tmp_path / ".grok"]


@pytest.mark.parametrize("error", [FileNotFoundError, PermissionError, NotADirectoryError, OSError])
def test_inaccessible_lstat_refuses_without_echoing_os_error(
    monkeypatch: pytest.MonkeyPatch, error: type[OSError]
) -> None:
    def inaccessible(_path: Path) -> os.stat_result:
        raise error("untrusted diagnostic must not be returned")

    monkeypatch.setattr(os, "lstat", inaccessible)
    assert prep.view_of(Path("isolated-home")) == MISSING
    assert prep.call_refusal(Path("isolated-home"), uid=UID, env={"GROK_MEMORY": "0"}) == (
        "account_dir_missing"
    )


@pytest.mark.parametrize(
    ("mode", "is_dir", "is_file", "is_symlink"),
    [
        (stat.S_IFDIR | 0o700, True, False, False),
        (stat.S_IFREG | 0o400, False, True, False),
        (stat.S_IFLNK | 0o777, False, False, True),
        (stat.S_IFIFO | 0o600, False, False, False),
    ],
)
def test_lstat_metadata_preserves_kind_mode_and_owner(
    monkeypatch: pytest.MonkeyPatch, mode: int, is_dir: bool, is_file: bool, is_symlink: bool
) -> None:
    def lstat(_path: Path) -> os.stat_result:
        return _stat(mode)

    monkeypatch.setattr(os, "lstat", lstat)
    assert prep.view_of(Path("isolated-home")) == prep.EntryView(
        exists=True,
        is_symlink=is_symlink,
        is_dir=is_dir,
        is_file=is_file,
        mode=stat.S_IMODE(mode),
        uid=UID,
    )


def test_scope_keeps_the_approved_providers_and_exact_endpoint_grants() -> None:
    assert (
        frozenset(
            {
                "trader.agent.brain",
                "trader_harness.providers.chatgpt",
                "trader_harness.providers.claude",
                "trader_harness.providers.copilot",
                "trader_harness.providers.gemini",
                "trader_harness.providers.grok",
                "trader_harness.providers.kimi",
                "trader_harness.providers.local",
                "trader_harness.supervisor",
            }
        )
        == scope_brain.EARLY_BRAIN_PACKAGES
    )
    assert "trader_harness.providers.unknown" not in scope_brain.EARLY_BRAIN_PACKAGES
    assert tuple(
        (grant.path, grant.rule, grant.detail) for grant in scope_brain.EARLY_BRAIN_GRANTS
    ) == (
        ("src/trader_harness/providers/local/ollama.py", "SCOPE-NET", "imports httpx2"),
        ("src/trader_harness/providers/local/ollama.py", "SCOPE-STREAM", "literal 'POST'"),
        ("src/trader/sys/service/brain_account_operation.py", "SCOPE-NET", "imports socket"),
        ("src/trader_harness/supervisor/attest_client.py", "SCOPE-NET", "imports socket"),
        (
            "src/trader_harness/supervisor/attest_client.py",
            "SCOPE-NET",
            "calls open_unix_connection",
        ),
        ("src/trader_harness/supervisor/link.py", "SCOPE-NET", "imports socket"),
        (
            "src/trader_harness/supervisor/link.py",
            "SCOPE-NET",
            "calls open_unix_connection",
        ),
        (
            "src/trader_harness/supervisor/control_worker.py",
            "SCOPE-NET",
            "calls open_unix_connection",
        ),
        (
            "src/trader_harness/supervisor/account_control.py",
            "SCOPE-NET",
            "calls open_unix_connection",
        ),
        ("src/trader/sys/service/brain_status_rpc.py", "SCOPE-NET", "imports socket"),
        ("src/trader/sys/service/brain_status_rpc.py", "SCOPE-NET", "calls sock_accept"),
        ("src/trader/sys/service/brain_status_rpc.py", "SCOPE-NET", "calls sock_sendall"),
        ("src/trader/sys/service/brain_status_framing.py", "SCOPE-NET", "imports socket"),
        ("src/trader/sys/service/brain_status_listener.py", "SCOPE-NET", "imports socket"),
    )
    assert scope_brain.PINNED_BRAIN_RESTRICTED == (
        ("src/trader_harness/providers/local/ollama.py", "SCOPE-STREAM", "literal 'POST'"),
    )


def test_prep_has_no_environment_process_or_content_read_dependency() -> None:
    source = Path(prep.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert imported == {"os", "stat"}
    os_attributes = {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "os"
    }
    assert os_attributes == {"lstat"}
