# ruff: noqa: INP001 -- Direct controls of the protected IMAGE implementation.
"""CPU private transactions and helper controls; synthetic DATA grants no root approval."""

from __future__ import annotations

import dataclasses
import hashlib
import inspect
import json
import os
import stat
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest
from deploy.router import brain_cli_install as install
from deploy.router import brain_ollama_server as server
from deploy.router import brain_root_policy as policy
from deploy.router import brain_spawn_helper as helper

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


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


@pytest.fixture
def private_cpu_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path]]:
    """Unit-owned Linux DATA with an explicit synthetic custody projection.

    Only custody metadata and the fixed root are injected. The v2 traversal, content
    hashes, modes, literal links, no-replace rename, fsync and cleanup are real. This
    neither proves uid0 custody nor admits a production/operational installation.
    """
    root = tmp_path / "bin"
    root.mkdir(mode=0o755)
    verified = _verified_stage()
    rows = [
        [entry.path, entry.kind, entry.mode, len(entry.content), entry.sha256, entry.target]
        for entry in sorted(verified.ollama_entries, key=lambda entry: entry.path)
    ]
    pin = hashlib.sha256(
        json.dumps(["brain.cli.tree.v2", rows], separators=(",", ":")).encode("ascii")
    ).hexdigest()
    row = install.OllamaApprovedBundle(
        "artifact/ollama-linux-arm64-cpu.tar",
        "ollama",
        1,
        "a" * 64,
        1,
        "b" * 64,
        pin,
        1,
        "c" * 64,
    )
    real_fstat, real_stat, real_lstat = os.fstat, os.stat, Path.lstat

    def projected(details: os.stat_result) -> os.stat_result:
        fields = {name: getattr(details, name) for name in dir(details) if name.startswith("st_")}
        fields.update(st_uid=0, st_gid=0)
        return cast("os.stat_result", SimpleNamespace(**fields))

    def fstat(descriptor: int) -> os.stat_result:
        return projected(real_fstat(descriptor))

    def details(*args: Any, **kwargs: Any) -> os.stat_result:
        return projected(real_stat(*args, **kwargs))

    def lstat(path: Path, **kwargs: Any) -> os.stat_result:
        return projected(real_lstat(path, **kwargs))

    def directory(path: Path, *, code: str) -> int:
        assert path == root
        assert code in {"INSTALL_PARENT", "LIST_PARENT"}
        return os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

    def parents(path: Path) -> None:
        assert path.parent == root / "ollama"

    monkeypatch.setattr(install, "_BIN_ROOT", root)
    monkeypatch.setattr(install, "_directory", directory)
    monkeypatch.setattr(install, "_APPROVED", {("ollama", "0.40.3"): row})
    monkeypatch.setattr(os, "fstat", fstat)
    monkeypatch.setattr(os, "stat", details)
    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(helper, "_root_parents", parents)
    target = root / "ollama/0.40.3"
    try:
        yield verified, row, target
    finally:
        # Pytest owns this entire synthetic namespace; make its dirs removable at teardown.
        for directory_name, _dirs, _files in os.walk(root, followlinks=False):
            Path(directory_name).chmod(0o700)


def _publication(error: BaseException) -> str:
    return next(
        note.removeprefix("CLI_INSTALL_OLLAMA_PUBLICATION:")
        for note in error.__notes__
        if note.startswith("CLI_INSTALL_OLLAMA_PUBLICATION:")
    )


def _completed(error: BaseException) -> dict[str, object] | None:
    for note in error.__notes__:
        if note.startswith("CLI_INSTALL_COMPLETED_RESULT:"):
            value = json.loads(note.removeprefix("CLI_INSTALL_COMPLETED_RESULT:"))
            assert isinstance(value, dict)
            return value
    return None


def test_private_cpu_publish_measures_v2_once_then_rechecks_existing_and_lists(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified, row, target = private_cpu_tree
    measure = policy.installed_tree_sha256
    measured: list[Path] = []

    def record(path: Path, provider: str, version: str) -> str:
        assert (provider, version) == ("ollama", "0.40.3")
        measured.append(path)
        return measure(path, provider, version)

    monkeypatch.setattr(policy, "installed_tree_sha256", record)
    first = install._tree_transaction(verified, row)
    assert first["status"] == "CLI_TREE_INSTALLED"
    assert first["installed_tree_format"] == "brain.cli.tree.v2"
    assert first["installed_tree_sha256"] == row.installed_tree_sha256
    assert first["installed_tree_measured"] is True
    assert first["activated"] is first["executed"] is False
    assert len(measured) == 1
    assert measured[0].name.startswith(".staging-0.40.3-")
    second = install._tree_transaction(verified, row)
    assert second == {**first, "status": "CLI_TREE_ALREADY_INSTALLED"}
    assert measured[1] == target
    listing = install.list_installed()
    assert listing["rows"] == [
        {
            "provider": "ollama",
            "version": "0.40.3",
            "target_root": str(target),
            "state": "INSTALLED",
            "installed_tree_sha256": row.installed_tree_sha256,
        }
    ]
    assert measured[2] == target
    assert sorted(path.name for path in target.parent.iterdir()) == ["0.40.3"]


def test_private_cpu_publish_preserves_a_different_existing_tree(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
) -> None:
    verified, row, target = private_cpu_tree
    install._tree_transaction(verified, row)
    binary = target / "bin/ollama"
    binary.chmod(0o755)
    binary.write_bytes(b"different synthetic payload")
    binary.chmod(0o555)
    with pytest.raises(install.CliInstallError) as caught:
        install._tree_transaction(verified, row)
    assert caught.value.code == "INSTALL_TARGET_DIFFERS"
    assert _publication(caught.value) == "NOT_PUBLISHED"
    assert binary.read_bytes() == b"different synthetic payload"
    assert install._listed_ollama(target, row)[0] == "DIFFERS"


def test_private_cpu_measurement_mapping_retains_policy_cleanup_debt(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _verified, row, target = private_cpu_tree
    primary = helper.HelperError("synthetic measurement failure")
    primary.add_note("OLLAMA_TREE_FD_CLOSE_UNCONFIRMED")

    def fail(_path: Path, _provider: str, _version: str) -> str:
        raise primary

    monkeypatch.setattr(policy, "installed_tree_sha256", fail)
    with pytest.raises(install.CliInstallError) as caught:
        install._measure_ollama(target, row, code="INSTALL_TREE_DIGEST")
    assert caught.value.code == "INSTALL_TREE_DIGEST"
    assert caught.value.__notes__ == ["OLLAMA_TREE_FD_CLOSE_UNCONFIRMED"]


def test_private_cpu_stage_digest_refusal_cleans_owned_stage(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
) -> None:
    verified, row, target = private_cpu_tree
    with pytest.raises(install.CliInstallError) as caught:
        install._tree_transaction(
            verified, dataclasses.replace(row, installed_tree_sha256="f" * 64)
        )
    assert caught.value.code == "INSTALL_TREE_DIGEST"
    assert _publication(caught.value) == "NOT_PUBLISHED"
    assert list(target.parent.iterdir()) == []
    assert install._listed_ollama(target, row) == ("ABSENT", None)


def test_private_cpu_no_replace_race_preserves_the_other_target(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified, row, target = private_cpu_tree
    rename = install._rename_new

    def race(directory: int, source: str, destination: str) -> None:
        target.mkdir(mode=0o700)
        (target / "foreign").write_bytes(b"other transaction")
        rename(directory, source, destination)

    monkeypatch.setattr(install, "_rename_new", race)
    with pytest.raises(install.CliInstallError) as caught:
        install._tree_transaction(verified, row)
    assert caught.value.code == "INSTALL_TARGET_RACE"
    assert _publication(caught.value) == "NOT_PUBLISHED"
    assert (target / "foreign").read_bytes() == b"other transaction"
    assert list(target.parent.iterdir()) == [target]


@pytest.mark.parametrize("failure", ["refusal", "error", "cancel"])
def test_private_cpu_rename_failure_or_ambiguous_result_keeps_owning_error(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    verified, row, target = private_cpu_tree
    rename = install._rename_new
    primary: BaseException = (
        install.CliInstallError("INSTALL_IO")
        if failure == "refusal"
        else OSError("synthetic post-rename fault")
        if failure == "error"
        else KeyboardInterrupt()
    )

    def fail(directory: int, source: str, destination: str) -> None:
        if failure != "refusal":
            rename(directory, source, destination)
        raise primary

    monkeypatch.setattr(install, "_rename_new", fail)
    expected = KeyboardInterrupt if failure == "cancel" else install.CliInstallError
    with pytest.raises(expected) as caught:
        install._tree_transaction(verified, row)
    if failure != "error":
        assert caught.value is primary
    assert _publication(caught.value) == (
        "NOT_PUBLISHED" if failure == "refusal" else "RENAME_UNCONFIRMED"
    )
    assert target.exists() is (failure != "refusal")
    assert not any(path.name.startswith(".staging-") for path in target.parent.iterdir())
    assert _completed(caught.value) is None


@pytest.mark.parametrize("failure", ["error", "cancel"])
@pytest.mark.parametrize("existing", [False, True])
def test_private_cpu_parent_sync_debt_preserves_tree_and_recheck_can_finish(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
    existing: bool,
) -> None:
    verified, row, target = private_cpu_tree
    if existing:
        install._tree_transaction(verified, row)
    sync = os.fsync
    failed = False
    primary = (
        OSError("synthetic parent sync failure") if failure == "error" else KeyboardInterrupt()
    )

    def fail(descriptor: int) -> None:
        nonlocal failed
        if target.exists() and not failed:
            failed = True
            raise primary
        sync(descriptor)

    monkeypatch.setattr(os, "fsync", fail)
    expected = install.CliInstallError if failure == "error" else KeyboardInterrupt
    with pytest.raises(expected) as caught:
        install._tree_transaction(verified, row)
    assert _publication(caught.value) == (
        "EXISTING_VERIFIED_UNCONFIRMED" if existing else "PUBLISHED_UNCONFIRMED"
    )
    assert _completed(caught.value) is None
    assert target.is_dir()
    assert policy.installed_tree_sha256(target, "ollama", "0.40.3") == row.installed_tree_sha256
    assert install._tree_transaction(verified, row)["status"] == "CLI_TREE_ALREADY_INSTALLED"


def test_private_cpu_primary_keeps_owned_cleanup_debt_without_removing_unknown_entry(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified, row, target = private_cpu_tree
    primary = install.CliInstallError("INSTALL_IO")
    stage: Path | None = None

    def fail(_directory: int, source: str, _destination: str) -> None:
        nonlocal stage
        stage = target.parent / source
        stage.chmod(0o700)
        (stage / "unknown").write_bytes(b"keep unknown DATA")
        raise primary

    monkeypatch.setattr(install, "_rename_new", fail)
    with pytest.raises(install.CliInstallError) as caught:
        install._tree_transaction(verified, row)
    assert caught.value is primary
    assert stage is not None
    assert caught.value.residue == (stage.name,)
    assert (stage / "unknown").read_bytes() == b"keep unknown DATA"
    assert not target.exists()


def test_private_cpu_primary_survives_cancelled_cleanup_close(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified, row, target = private_cpu_tree
    primary = install.CliInstallError("INSTALL_IO")
    close = os.close
    armed = False

    def fail(_directory: int, _source: str, _destination: str) -> None:
        nonlocal armed
        armed = True
        raise primary

    def cancelled_close(descriptor: int) -> None:
        nonlocal armed
        close(descriptor)
        if armed:
            armed = False
            raise KeyboardInterrupt

    monkeypatch.setattr(install, "_rename_new", fail)
    monkeypatch.setattr(os, "close", cancelled_close)
    with pytest.raises(install.CliInstallError) as caught:
        install._tree_transaction(verified, row)
    assert caught.value is primary
    assert caught.value.residue
    assert "CLI_INSTALL_REMOVE_FAILED" in caught.value.__notes__
    assert not target.exists()


@pytest.mark.parametrize("failure", ["error", "cancel"])
def test_private_cpu_completed_result_survives_postpublish_retirement_failure(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    verified, row, target = private_cpu_tree
    close = os.close
    armed = True
    failed_fds: list[int] = []
    primary = OSError("synthetic close failure") if failure == "error" else KeyboardInterrupt()

    def fail(descriptor: int) -> None:
        nonlocal armed
        close(descriptor)
        if target.exists() and armed:
            armed = False
            failed_fds.append(descriptor)
            raise primary

    monkeypatch.setattr(os, "close", fail)
    expected = install.CliInstallError if failure == "error" else KeyboardInterrupt
    with pytest.raises(expected) as caught:
        install._tree_transaction(verified, row)
    assert _publication(caught.value) == "DURABLE"
    result = _completed(caught.value)
    assert result is not None
    assert result["status"] == "CLI_TREE_INSTALLED"
    assert result["installed_tree_format"] == "brain.cli.tree.v2"
    assert result["installed_tree_sha256"] == row.installed_tree_sha256
    assert "CLI_INSTALL_CLOSE_FAILED" in caught.value.__notes__
    assert target.is_dir()
    assert failed_fds
    for descriptor in failed_fds:
        with pytest.raises(OSError) as closed:  # noqa: PT011 -- Exact errno below.
            os.fstat(descriptor)
        assert closed.value.errno == 9


def test_private_cpu_mechanics_do_not_weaken_actual_unit_uid_custody(tmp_path: Path) -> None:
    assert os.geteuid() == 1000
    target = tmp_path / "tree"
    target.mkdir(mode=0o555)
    try:
        with pytest.raises(helper.HelperError):
            policy.ollama_tree_sha256(target)
    finally:
        target.chmod(0o700)


def test_public_verifier_refuses_missing_approval_before_shared_payload_codec(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approved = install._APPROVED
    called = False

    def payload(
        _data: bytes, _provider: str, _version: str, _row: install.ApprovedBundle
    ) -> install.VerifiedBundle:
        nonlocal called
        called = True
        raise AssertionError("unapproved public bytes must not reach the codec")

    monkeypatch.setattr(install, "_verified_bundle_payload", payload)
    with pytest.raises(install.CliInstallError, match="BUNDLE_NOT_APPROVED"):
        install.verify_bundle(b"synthetic private bytes", "ollama", "0.40.3")
    assert not called
    assert install._APPROVED is approved


def test_private_fixed_envelope_delegates_to_the_same_codec_without_public_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = b"DOC synthetic codec delegation, never the retained vendor bundle"
    approved = install._APPROVED
    selected: list[tuple[bytes, str, str, install.ApprovedBundle]] = []
    returned = _verified_stage()

    def payload(
        raw: bytes, provider: str, version: str, row: install.ApprovedBundle
    ) -> install.VerifiedBundle:
        selected.append((raw, provider, version, row))
        return returned

    monkeypatch.setattr(install, "_PRIVATE_OLLAMA_BUNDLE_BYTES", len(data))
    monkeypatch.setattr(install, "_PRIVATE_OLLAMA_BUNDLE_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(install, "_verified_bundle_payload", payload)
    assert install._private_ollama_bundle(data) is returned
    assert selected == [(data, "ollama", "0.40.3", install._PRIVATE_OLLAMA_ROW)]
    assert install._APPROVED is approved
    assert ("ollama", "0.40.3") not in approved
    selected.clear()
    for changed in (data + b"different", data[:-1] + b"!"):
        with pytest.raises(install.CliInstallError, match="BUNDLE_INPUT"):
            install._private_ollama_bundle(changed)
    assert selected == []


def _unit_private_state(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[install.VerifiedBundle, install._Run, Path]:
    """Reuse the existing explicit synthetic custody projection; never Root/native evidence."""
    verified, row, target = private_cpu_tree
    monkeypatch.setattr(install, "_root", lambda: None)
    monkeypatch.setattr(install, "_APPROVED", {})
    monkeypatch.setattr(
        install, "_PRIVATE_OLLAMA_ROW", dataclasses.replace(row, tar_sha256=verified.tar_sha256)
    )
    return verified, install._Run(), target


def test_private_descriptor_binds_the_original_stage_inode_after_actual_rename_and_measure(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified, state, target = _unit_private_state(private_cpu_tree, monkeypatch)
    descriptor: install._PrivateOllamaDescriptor | None = None
    try:
        result = install._private_ollama_publish(verified, state)
        assert result[0] == "CLI_TREE_INSTALLED"
        retained = state.retained_ollama_stage_fd
        assert retained is not None
        assert state.stage is None
        assert state.ollama_publication == "DURABLE"
        stage_info, target_info = os.fstat(retained), target.lstat()
        assert (stage_info.st_dev, stage_info.st_ino) == (target_info.st_dev, target_info.st_ino)
        descriptor = install._private_ollama_descriptor(state, verified)
        compatible: server.InstalledDescriptor = descriptor
        compatible.check()
        assert compatible.command() == (str(target / "bin/ollama"), "serve")
        assert compatible.tree_sha256 == result[1]
        assert install._APPROVED == {}
        assert tuple(inspect.signature(install._private_ollama_descriptor).parameters) == (
            "state",
            "verified",
        )
        assert tuple(inspect.signature(install._private_ollama_bundle).parameters) == ("data",)
        assert tuple(inspect.signature(install._private_ollama_publish).parameters) == (
            "verified",
            "state",
        )
    finally:
        if descriptor is None:
            install._private_ollama_retire(state)
        else:
            descriptor.close()
    assert state.retained_ollama_stage_fd is None
    assert state.held == []
    assert state.ollama_retirement_attempted


def test_private_stage_birth_survives_interruption_before_held_append(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified, state, _target = _unit_private_state(private_cpu_tree, monkeypatch)
    cancellation, cause = KeyboardInterrupt("unit stage birth"), ValueError("unit birth cause")

    class InterruptedHeld(list[int]):
        __slots__ = ()

        def append(self, descriptor: int) -> None:
            if descriptor == state.retained_ollama_stage_fd:
                raise cancellation from cause
            super().append(descriptor)

    state.held = InterruptedHeld()
    with pytest.raises(KeyboardInterrupt) as caught:
        install._private_ollama_publish(verified, state)
    assert caught.value is cancellation
    assert cancellation.args == ("unit stage birth",)
    assert cancellation.__cause__ is cause
    retained = state.retained_ollama_stage_fd
    assert retained is not None
    assert retained not in state.held
    assert retained in state.ollama_fd_identities
    os.fstat(retained)
    install._private_ollama_retire(state, cancellation)
    assert state.retained_ollama_stage_fd is None
    assert state.held == []


def test_private_descriptor_refuses_correct_existing_target_without_own_stage_birth(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified, first, target = _unit_private_state(private_cpu_tree, monkeypatch)
    try:
        install._private_ollama_publish(verified, first)
    finally:
        install._private_ollama_retire(first)
    identity = target.lstat().st_ino
    second = install._Run()
    try:
        assert install._private_ollama_publish(verified, second)[0] == "CLI_TREE_ALREADY_INSTALLED"
        assert second.retained_ollama_stage_fd is None
        with pytest.raises(install.CliInstallError, match="INSTALL_TREE_DIGEST"):
            install._private_ollama_descriptor(second, verified)
    finally:
        install._private_ollama_retire(second)
    assert target.lstat().st_ino == identity


def test_private_descriptor_recheck_rejects_replaced_target_and_preserves_foreign_inode(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified, state, target = _unit_private_state(private_cpu_tree, monkeypatch)
    install._private_ollama_publish(verified, state)
    descriptor = install._private_ollama_descriptor(state, verified)
    original = target.with_name("retained-original")
    target.rename(original)
    target.mkdir()
    foreign = target.lstat().st_ino
    try:
        with pytest.raises(install.CliInstallError, match="INSTALL_TARGET_DIFFERS"):
            descriptor.check()
        assert target.lstat().st_ino == foreign
        assert original.is_dir()
    finally:
        descriptor.close()


def test_private_retirement_preserves_foreign_fd_added_after_the_original_run_capture(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified, state, _target = _unit_private_state(private_cpu_tree, monkeypatch)
    install._private_ollama_publish(verified, state)
    descriptor = install._private_ollama_descriptor(state, verified)
    reader, writer = os.pipe()
    state.held.append(reader)
    try:
        with pytest.raises(install.CliInstallError, match="INSTALL_IO") as caught:
            descriptor.close()
        assert "OLLAMA_PRIVATE_RUN_DESCRIPTORS_UNCONFIRMED" in caught.value.__notes__
        os.fstat(reader)
        with pytest.raises(install.CliInstallError, match="INSTALL_IO") as repeated:
            descriptor.close()
        assert repeated.value is caught.value
        os.fstat(reader)
    finally:
        os.close(reader)
        os.close(writer)


def test_private_stage_close_failure_keeps_exact_cancellation_and_never_retries_reused_fd(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified, state, _target = _unit_private_state(private_cpu_tree, monkeypatch)
    install._private_ollama_publish(verified, state)
    descriptor = install._private_ollama_descriptor(state, verified)
    retained = state.retained_ollama_stage_fd
    assert retained is not None
    close = install._close_all
    original, cause = KeyboardInterrupt("unit stage close"), ValueError("unit close cause")
    attempts: list[tuple[int, ...]] = []

    def closing(
        descriptors: tuple[int, ...],
        *,
        original: BaseException | None = None,
        code: str = "INSTALL_IO",
    ) -> None:
        attempts.append(descriptors)
        close(descriptors, original=original, code=code)
        if descriptors == (retained,):
            raise cancellation from cause

    cancellation = original
    monkeypatch.setattr(install, "_close_all", closing)
    with pytest.raises(BaseExceptionGroup) as caught:
        descriptor.close()
    assert caught.value.exceptions[0] is cancellation
    assert cancellation.args == ("unit stage close",)
    assert cancellation.__cause__ is cause
    assert state.retained_ollama_stage_fd == retained
    assert attempts.count((retained,)) == 1
    reader, writer = os.pipe()
    os.dup2(reader, retained, inheritable=False)
    before = tuple(attempts)
    try:
        with pytest.raises(BaseExceptionGroup) as repeated:
            descriptor.close()
        assert repeated.value is caught.value
        assert tuple(attempts) == before
        os.fstat(retained)
    finally:
        for owned in {reader, writer, retained}:
            os.close(owned)


def test_private_duplicate_close_failure_still_retires_all_original_run_fds(
    private_cpu_tree: tuple[install.VerifiedBundle, install.OllamaApprovedBundle, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified, state, _target = _unit_private_state(private_cpu_tree, monkeypatch)
    install._private_ollama_publish(verified, state)
    descriptor = install._private_ollama_descriptor(state, verified)
    duplicates = tuple(reversed(descriptor._owned))
    close = install._close_all
    cancellation, cause = (
        KeyboardInterrupt("unit duplicate close"),
        ValueError("unit duplicate cause"),
    )
    attempts: list[tuple[int, ...]] = []

    def closing(
        descriptors: tuple[int, ...],
        *,
        original: BaseException | None = None,
        code: str = "INSTALL_IO",
    ) -> None:
        attempts.append(descriptors)
        close(descriptors, original=original, code=code)
        if descriptors == duplicates:
            raise cancellation from cause

    monkeypatch.setattr(install, "_close_all", closing)
    with pytest.raises(KeyboardInterrupt) as caught:
        descriptor.close()
    assert caught.value is cancellation
    assert cancellation.args == ("unit duplicate close",)
    assert cancellation.__cause__ is cause
    assert state.retained_ollama_stage_fd is None
    assert state.held == []
    before = tuple(attempts)
    with pytest.raises(KeyboardInterrupt) as repeated:
        descriptor.close()
    assert repeated.value is cancellation
    assert tuple(attempts) == before
