# ruff: noqa: INP001 -- Direct controls of the protected IMAGE implementation.
"""CPU stage/cleanup and helper metadata controls; synthetic DATA grants no root approval."""

from __future__ import annotations

import dataclasses
import hashlib
import os
import stat
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from deploy.router import brain_cli_install as install
from deploy.router import brain_root_policy as policy
from deploy.router import brain_spawn_helper as helper

if TYPE_CHECKING:
    from collections.abc import Callable


def test_ollama_file_close_failure_ignores_unrelated_outer_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "payload"
    source.write_bytes(b"synthetic CPU payload")
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    real_close = os.close
    close_error = OSError("synthetic close failure")

    def fail_close(descriptor: int) -> None:
        real_close(descriptor)
        raise close_error

    try:
        monkeypatch.setattr(os, "close", fail_close)
        try:
            raise ValueError("unrelated caller exception")  # noqa: TRY301 -- Regression context.
        except ValueError:
            with pytest.raises(OSError) as caught:  # noqa: PT011 -- Exact instance below.
                policy._ollama_file(parent, source.name, source.lstat())
        assert caught.value is close_error
    finally:
        real_close(parent)


def test_ollama_file_primary_survives_cancelled_close_with_cleanup_debt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "payload"
    source.write_bytes(b"synthetic CPU payload")
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    real_close = os.close
    primary = helper.HelperError("synthetic read failure")

    def fail_read(_descriptor: int, _count: int) -> bytes:
        raise primary

    def cancel_close(descriptor: int) -> None:
        real_close(descriptor)
        raise KeyboardInterrupt

    try:
        monkeypatch.setattr(os, "read", fail_read)
        monkeypatch.setattr(os, "close", cancel_close)
        with pytest.raises(helper.HelperError) as caught:
            policy._ollama_file(parent, source.name, source.lstat())
        assert caught.value is primary
        assert caught.value.__notes__ == ["OLLAMA_TREE_FD_CLOSE_UNCONFIRMED"]
    finally:
        real_close(parent)


def test_ollama_close_without_primary_propagates_cancellation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cancellation = KeyboardInterrupt()

    def cancel_close(_descriptor: int) -> None:
        raise cancellation

    monkeypatch.setattr(os, "close", cancel_close)
    with pytest.raises(KeyboardInterrupt) as caught:
        policy._ollama_close(-1, None)
    assert caught.value is cancellation


class _TreePolicy:
    """Injected metadata-test port; it never establishes a production installation."""

    def __init__(self, failure: BaseException | None = None) -> None:
        self.checked: list[helper.Launch] = []
        self.failure = failure

    def verify_tree(self, launch: helper.Launch) -> None:
        self.checked.append(launch)
        if self.failure is not None:
            raise self.failure

    def resolve(self, _request: bytes) -> helper.Launch:
        raise AssertionError("metadata fixture cannot resolve requests")

    def render(self, _launch: helper.Launch, _paths: helper.RunPaths) -> helper.Invocation:
        raise AssertionError("metadata fixture cannot execute a CLI")


def _launch() -> helper.Launch:
    return helper.Launch(
        "ollama",
        1109,
        Path("/data/bin/ollama/0.40.3/bin/ollama"),
        Path("/data/homes/ollama"),
        "a" * 64,
        1000,
    )


def _metadata(
    monkeypatch: pytest.MonkeyPatch,
    *,
    change: Path | None = None,
    mode: int | None = None,
    uid: int = 0,
    links: int = 1,
) -> list[Path]:
    launch = _launch()
    checked: list[Path] = []

    def details(path: Path) -> os.stat_result:
        checked.append(path)
        kind = stat.S_IFREG if path == launch.binary else stat.S_IFDIR
        selected = (
            0o555
            if path
            in {
                launch.binary,
                launch.binary.parent,
                launch.binary.parent.parent,
            }
            else 0o755
        )
        if path == change:
            selected = selected if mode is None else mode
            kind = stat.S_IFLNK if selected == 0o777 else kind
        return os.stat_result(
            (
                kind | selected,
                1,
                1,
                links if path == change else 1,
                uid if path == change else 0,
                0,
                1,
                0,
                0,
                0,
            )
        )

    monkeypatch.setattr(Path, "lstat", details)
    return checked


def test_ollama_0555_metadata_requires_actual_policy_port_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launch = _launch()
    checked = _metadata(monkeypatch)
    with pytest.raises(helper.HeldError) as caught:
        helper._launch_selection(launch)
    assert caught.value.args == ("Ollama installed tree proof required",)
    assert checked == []
    failure = helper.HeldError("synthetic unavailable tree proof")
    selected = _TreePolicy(failure)
    with pytest.raises(helper.HeldError) as caught:
        helper._launch_selection(launch, policy=selected)
    assert caught.value is failure
    assert selected.checked == [launch]
    assert checked == []


def test_ollama_0555_metadata_accepts_only_closed_cli_ancestors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launch = _launch()
    checked = _metadata(monkeypatch)
    selected = _TreePolicy()
    assert helper._launch_selection(launch, policy=selected) == 1000
    assert selected.checked == [launch]
    assert checked == [*reversed(launch.binary.parents), launch.binary]
    # The ordinary IMAGE custody path still refuses 0555; no general ancestor relaxation.
    with pytest.raises(helper.HelperError) as caught:
        helper._root_file(launch.binary)
    assert caught.value.args == ("unprotected IMAGE ancestor",)


@pytest.mark.parametrize(
    ("path", "mode", "uid", "links"),
    [
        ("/data", 0o710, 0, 1),
        ("/data/bin", 0o555, 0, 1),
        ("/data/bin/ollama", 0o775, 0, 1),
        ("/data/bin/ollama/0.40.3", 0o555, 1000, 1),
        ("/data/bin/ollama/0.40.3", 0o755, 0, 1),
        ("/data/bin/ollama/0.40.3/bin", 0o710, 0, 1),
        ("/data/bin/ollama/0.40.3/bin", 0o777, 0, 1),
        ("/data/bin/ollama/0.40.3/bin/ollama", 0o555, 1000, 1),
        ("/data/bin/ollama/0.40.3/bin/ollama", 0o755, 0, 1),
        ("/data/bin/ollama/0.40.3/bin/ollama", 0o555, 0, 2),
    ],
)
def test_ollama_0555_metadata_preserves_custody_and_isolation_refusals(
    monkeypatch: pytest.MonkeyPatch, path: str, mode: int, uid: int, links: int
) -> None:
    _metadata(monkeypatch, change=Path(path), mode=mode, uid=uid, links=links)
    with pytest.raises(helper.HelperError):
        helper._launch_selection(_launch(), policy=_TreePolicy())


def test_ollama_0555_exception_does_not_cover_other_provider_or_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checked: list[Path] = []

    def legacy(path: Path) -> None:
        checked.append(path)
        raise helper.HelperError("legacy custody required")

    monkeypatch.setattr(helper, "_root_file", legacy)
    for launch in (
        dataclasses.replace(_launch(), provider="claude_cli", cli_uid=1101),
        dataclasses.replace(_launch(), binary=Path("/data/bin/ollama/0.40.4/bin/ollama")),
    ):
        with pytest.raises(helper.HelperError) as caught:
            helper._launch_selection(launch, policy=_TreePolicy())
        assert caught.value.args == ("legacy custody required",)
        assert checked[-1] == launch.binary


def test_ollama_prepare_launch_passes_policy_before_0555_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _metadata(monkeypatch)
    launch = _launch()
    selected = _TreePolicy()
    monkeypatch.setattr(helper, "_require_home", lambda _launch: None)
    monkeypatch.setattr(helper, "_require_account", lambda _launch: None)
    monkeypatch.setattr(helper, "_sweep_orphans", lambda _uid, _clock: None)
    assert (
        helper._prepare_launch(launch, selected, helper.MonotonicClock(), helper._Exchange(0))
        == 1000
    )
    assert selected.checked == [launch]


def _verified_stage() -> install.VerifiedBundle:
    entries = [
        install._OllamaEntry(path, "dir", 0o555, b"") for path in policy.OLLAMA_CPU_DIRECTORIES
    ]
    for path, mode in policy.OLLAMA_CPU_FILES.items():
        payload = b"synthetic stage DATA: " + path.encode("ascii")
        entries.append(
            install._OllamaEntry(
                path,
                "file",
                mode,
                payload,
                sha256=hashlib.sha256(payload).hexdigest(),
            )
        )
    for path, target in policy.OLLAMA_CPU_LINKS.items():
        entries.append(install._OllamaEntry(path, "symlink", 0o777, b"", target))
    return install.VerifiedBundle("ollama", "0.40.3", "a" * 64, b"", tuple(entries))


def _with_stage(tmp_path: Path, action: Callable[[Path, install._Run, int], None]) -> None:
    provider = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    state = install._Run()
    try:
        install._stage_ollama(provider, ".staging-fixture", _verified_stage(), state)
        action(tmp_path / ".staging-fixture", state, provider)
    finally:
        # No production custody or publication claim: this fixture owns only uid1000 temp DATA.
        if state.stage is not None:
            install._remove_ollama_stage(provider, state.stage)
        install._close_all((*reversed(state.held), provider))


def test_ollama_private_stage_preserves_all_payloads_modes_and_literal_links(
    tmp_path: Path,
) -> None:
    def check(tree: Path, _state: install._Run, _provider: int) -> None:
        expected = _verified_stage()
        assert stat.S_IMODE(tree.lstat().st_mode) == 0o555
        actual = {path.relative_to(tree).as_posix() for path in tree.rglob("*")}
        assert actual == {entry.path for entry in expected.ollama_entries}
        for entry in expected.ollama_entries:
            path = tree / entry.path
            assert stat.S_IMODE(path.lstat().st_mode) == entry.mode
            if entry.kind == "file":
                assert path.read_bytes() == entry.content
            elif entry.kind == "symlink":
                assert path.is_symlink()
                assert str(path.readlink()) == entry.target

    _with_stage(tmp_path, check)
    assert list(tmp_path.iterdir()) == []


def test_ollama_private_stage_cleanup_keeps_unknown_entry_as_visible_debt(tmp_path: Path) -> None:
    def check(tree: Path, state: install._Run, _provider: int) -> None:
        tree.chmod(0o700)
        foreign = tree / "foreign-entry"
        foreign.write_bytes(b"not created by this transaction")
        primary = OSError("synthetic stage failure")
        assert install._cleanup(state, "ollama", primary) == (tree.name,)
        assert foreign.read_bytes() == b"not created by this transaction"
        foreign.unlink()

    _with_stage(tmp_path, check)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("failure", ["write", "fsync", "symlink", "cancel"])
def test_ollama_partial_stage_failure_removes_only_owned_files_and_keeps_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    provider = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    state = install._Run()
    primary: BaseException = KeyboardInterrupt() if failure == "cancel" else OSError("fixture")
    called = False
    write_all, fsync, symlink = install._write_all, os.fsync, os.symlink

    def write_then_fail(descriptor: int, data: bytes) -> None:
        write_all(descriptor, data)
        raise primary

    def sync_then_fail(descriptor: int) -> None:
        nonlocal called
        fsync(descriptor)
        if not called:
            called = True
            raise primary

    def link_then_fail(target: str, name: str, *, dir_fd: int) -> None:
        symlink(target, name, dir_fd=dir_fd)
        raise primary

    if failure == "write":
        monkeypatch.setattr(install, "_write_all", write_then_fail)
    elif failure == "fsync":
        monkeypatch.setattr(os, "fsync", sync_then_fail)
    else:
        monkeypatch.setattr(os, "symlink", link_then_fail)
    try:
        with pytest.raises(type(primary)) as caught:
            install._stage_ollama(provider, ".staging-partial", _verified_stage(), state)
        assert caught.value is primary
        assert install._cleanup(state, "ollama", primary) == ()
        assert list(tmp_path.iterdir()) == []
    finally:
        install._close_all((*reversed(state.held), provider), original=primary)


def test_ollama_public_install_is_held_before_any_directory_effect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified = _verified_stage()
    row = install.OllamaApprovedBundle(
        "fixture", "ollama", 1, "a" * 64, 1, "b" * 64, "c" * 64, 1, "d" * 64
    )
    monkeypatch.setattr(install, "_APPROVED", {("ollama", "0.40.3"): row})
    monkeypatch.setattr(install, "_root", lambda: None)

    def refuse_directory(*_args: object, **_kwargs: object) -> int:
        raise AssertionError("held transition must not open /data/bin")

    monkeypatch.setattr(install, "_directory", refuse_directory)
    with pytest.raises(install.CliInstallError) as caught:
        install.install_tree(verified)
    assert caught.value.code == "INSTALL_TRANSITION_HELD"
