# Standalone deploy tests retain the accepted namespace convention.
# ruff: noqa: INP001
"""Actual temporary artifact IO with declared synthetic command/fact/broker ports.

No pip/interpreter/selfcheck/service is executed. Synthetic UID observations are
not native identity proofs and never qualify installed image/runtime acceptance.
"""

from __future__ import annotations

import errno
import io
import json
import os
import subprocess
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest
from deploy.router import release_manifest as rm
from deploy.router import trader_release as release
from scripts.deploy import build_bundle as build
from tests.unit.deploy.test_bundle import TARGET, bundle, inputs

if TYPE_CHECKING:
    from collections.abc import Iterator

PYTHON_BYTES = b"synthetic-unit-interpreter-never-executed\n"
PYTHON_HASH = rm.digest(PYTHON_BYTES)


class UnitCommands:
    def __init__(self, fail: int = 0) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.fail = fail

    def run(self, argv: tuple[str, ...], directory: Path) -> object:
        self.calls.append(argv)
        if self.fail == len(self.calls):
            return release.CommandResult(78)
        if argv[1:5] == ("-I", "-m", "venv", "--copies"):
            root = Path(argv[-1])
            (root / "bin").mkdir(parents=True)
            (root / "lib/python3.14/site-packages").mkdir(parents=True)
            (root / "bin/python").write_bytes(PYTHON_BYTES)
            (root / "bin/python").chmod(0o755)
        assert directory.is_dir()
        return release.CommandResult(0)


class UnitFacts:
    def __init__(self, **changes: Any) -> None:
        self.changes = changes

    def observe(self, bundle_sha256: str) -> object:
        return release.PlatformFacts(
            **{
                "observer_uid": 0,
                "bundle_sha256": bundle_sha256,
                "image": "0.2.0",
                "target": TARGET,
                "schemas": (("core.db", 0), ("market.db", 0)),
                "live_authorized": False,
                "python_sha256": PYTHON_HASH,
                **self.changes,
            }
        )


class UnitBroker:
    def __init__(self, **changes: Any) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.changes = changes

    def selfcheck(self, argv: tuple[str, ...], bundle_sha256: str) -> object:
        self.calls.append(argv)
        return release.CheckObservation(
            **{
                "observer_uid": 0,
                "uid": 1001,
                "bundle_sha256": bundle_sha256,
                "argv_sha256": release.argv_hash(argv),
                "executable_sha256": PYTHON_HASH,
                "state": "PASS",
                "exit_code": 0,
                **self.changes,
            }
        )


@pytest.fixture
def root(tmp_path: Path) -> Iterator[release.Directory]:
    path = tmp_path / "releases"
    path.mkdir(mode=0o750)
    directory = release.Directory(path, os.getuid(), os.getgid())
    try:
        yield directory
    finally:
        directory.close()


@pytest.mark.parametrize(
    "text",
    [
        "",
        " install",
        "install ",
        "install\n",
        "install;id",
        "have a",
        "status x",
        "activate ../x",
        "install --path /tmp",
        "have " + "a" * 64 + "\t",
        "prune --keep 0",
    ],
)
def test_original_command_has_closed_non_shell_grammar(text: str) -> None:
    with pytest.raises((release.ReleaseError, rm.BundleError)):
        release.command(text)


@pytest.mark.parametrize(
    "text",
    [
        "status",
        "list",
        "install",
        "have " + "a" * 64,
        "activate 1.0.0",
        "rollback",
        "prune --keep 3",
        "logs",
        "backup",
        "pair",
    ],
)
def test_known_grammar_does_not_activate_unsupported_verbs(text: str) -> None:
    assert release.command(text) == tuple(text.split(" "))


def test_stdin_limit_bites_before_bundle_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rm, "MAX_BUNDLE", 8)
    assert release.read_bundle(io.BytesIO(b"12345678")) == b"12345678"
    with pytest.raises(release.ReleaseError, match="INPUT_LIMIT"):
        release.read_bundle(io.BytesIO(b"123456789"))


@pytest.mark.parametrize("payload", [b"", b"not a tar", b"x" * 1024])
def test_invalid_bundle_cannot_create_any_staging(root: release.Directory, payload: bytes) -> None:
    with pytest.raises(rm.BundleError):
        release.Receiver(root, UnitCommands(), None, None).install(payload)
    assert root.names() == []


def test_unknown_facts_retain_only_verified_artifact_stage_and_no_commands(
    root: release.Directory,
) -> None:
    commands = UnitCommands()
    result = release.Receiver(root, commands, None, None).install(bundle())
    assert result["state"] == "STAGED"
    assert result["runtime"] == result["active"] == "UNKNOWN"
    assert result["reason"] == "FACTS_UNKNOWN"
    assert commands.calls == []
    assert not (root.path / "0.0.0.dev0").exists()
    assert len([name for name in root.names() if name.startswith("stage-")]) == 1


@pytest.mark.parametrize(
    ("facts", "broker", "reason"),
    [
        (UnitFacts(), None, "BROKER_UNKNOWN"),
        (UnitFacts(live_authorized=True), UnitBroker(), "LIVE_HELD"),
    ],
)
def test_missing_broker_or_actual_live_never_runs_candidate(
    root: release.Directory, facts: UnitFacts, broker: UnitBroker | None, reason: str
) -> None:
    commands = UnitCommands()
    result = release.Receiver(root, commands, facts, broker).install(bundle())
    assert (result["state"], result["reason"]) == ("STAGED", reason)
    assert commands.calls == []


@pytest.mark.parametrize(
    "changes",
    [
        {"image": "0.1.0"},
        {"schemas": ()},
        {"schemas": (("core.db", 99), ("market.db", 0))},
        {"live_authorized": 0},
        {"observer_uid": 1003},
        {"bundle_sha256": "f" * 64},
    ],
)
def test_missing_incompatible_or_wrong_owner_facts_have_no_install_effect(
    root: release.Directory, changes: dict[str, object]
) -> None:
    commands = UnitCommands()
    with pytest.raises((release.ReleaseError, rm.BundleError)):
        release.Receiver(root, commands, UnitFacts(**changes), UnitBroker()).install(bundle())
    assert commands.calls == []
    assert not (root.path / "0.0.0.dev0").exists()


def test_synthetic_success_is_one_hash_install_then_compile_and_atomic_record(
    root: release.Directory,
) -> None:
    data = bundle()
    manifest = rm.validate_bundle(data)
    commands, broker = UnitCommands(), UnitBroker()
    receiver = release.Receiver(root, commands, UnitFacts(), broker)
    result = receiver.install(data)
    final = root.path / manifest.spec.version
    assert result["state"] == "INSTALLED"
    assert result["active"] == result["runtime"] == "UNKNOWN"
    assert final.is_dir()
    assert not any(name.startswith("stage-") for name in root.names())
    assert len(commands.calls) == 4
    assert commands.calls[0][:5] == (release.PYTHON, "-I", "-m", "venv", "--copies")
    pip = [argv for argv in commands.calls if "pip" in argv]
    assert len(pip) == 1
    for option in (
        "--isolated",
        "--no-index",
        "--only-binary=:all:",
        "--require-hashes",
        "--no-deps",
        "--no-cache-dir",
    ):
        assert option in pip[0]
    assert "compileall" in commands.calls[2]
    assert commands.calls[3][0] == str(final / "venv/bin/python")
    assert commands.calls[3][-1] == str(final / "venv")
    lock = (final / "packages" / rm.LOCK_NAME).read_bytes()
    requirements = (final / "install.requirements").read_bytes()
    assert requirements.startswith(lock)
    project_pin = (
        manifest.spec.project_name
        + "=="
        + manifest.spec.version
        + " --hash=sha256:"
        + manifest.project.sha256
    ).encode("ascii")
    assert requirements.count(project_pin) == 1
    assert len(broker.calls) == 1
    assert broker.calls[0][1:] == (
        "-I",
        "-B",
        "-m",
        "trader.sys.service.selfcheck",
        "--bootstrap",
        release.BOOTSTRAP,
    )
    assert "--vault-key-fd" not in broker.calls[0]
    assert json.loads((final / "receipt.json").read_bytes())["state"] == "INSTALLED"


def test_prior_stage_can_resume_after_real_composition_becomes_available(
    root: release.Directory,
) -> None:
    data = bundle()
    assert release.Receiver(root, UnitCommands(), None, None).install(data)["state"] == "STAGED"
    assert (
        release.Receiver(root, UnitCommands(), UnitFacts(), UnitBroker()).install(data)["state"]
        == "INSTALLED"
    )
    again = UnitCommands()
    assert release.Receiver(root, again, None, None).install(data)["state"] == "HOLD"
    assert again.calls == []


@pytest.mark.parametrize(
    "changes",
    [
        {"uid": 0},
        {"uid": True},
        {"observer_uid": 1003},
        {"bundle_sha256": "a" * 64},
        {"argv_sha256": "a" * 64},
        {"executable_sha256": "a" * 64},
        {"exit_code": False},
    ],
)
def test_spoofed_selfcheck_observations_cannot_publish(
    root: release.Directory, changes: dict[str, object]
) -> None:
    with pytest.raises(release.ReleaseError):
        release.Receiver(root, UnitCommands(), UnitFacts(), UnitBroker(**changes)).install(bundle())
    assert not (root.path / "0.0.0.dev0").exists()
    assert not any(name.startswith("stage-") for name in root.names())


def test_refused_selfcheck_preserves_stage_without_publishing(root: release.Directory) -> None:
    result = release.Receiver(
        root, UnitCommands(), UnitFacts(), UnitBroker(state="REFUSED", exit_code=1)
    ).install(bundle())
    assert (result["state"], result["reason"]) == ("STAGED", "CHECK_REFUSED")
    assert not (root.path / "0.0.0.dev0").exists()
    assert len([name for name in root.names() if name.startswith("stage-")]) == 1
    # The retry starts a new venv rather than trusting the previous partial environment.
    assert (
        release.Receiver(root, UnitCommands(), UnitFacts(), UnitBroker()).install(bundle())["state"]
        == "INSTALLED"
    )


@pytest.mark.parametrize("step", [1, 2, 3, 4])
def test_command_failure_removes_only_owned_candidate_and_keeps_current(
    root: release.Directory, step: int
) -> None:
    (root.path / "current").symlink_to("original-unmodified-selection")
    with pytest.raises(release.ReleaseError):
        release.Receiver(root, UnitCommands(step), UnitFacts(), UnitBroker()).install(bundle())
    assert (root.path / "current").readlink() == Path("original-unmodified-selection")
    assert not (root.path / "0.0.0.dev0").exists()
    assert not any(name.startswith("stage-") for name in root.names())


def test_version_collision_does_not_overwrite_previous_verified_bytes(
    root: release.Directory,
) -> None:
    receiver = release.Receiver(root, UnitCommands(), UnitFacts(), UnitBroker())
    receiver.install(bundle())
    original = (root.path / "0.0.0.dev0/bundle.tar").read_bytes()
    spec, snapshot, project, lock, wheels = inputs()
    changed = build.pack_bundle(
        replace(spec, source_date_epoch=spec.source_date_epoch + 1), snapshot, project, lock, wheels
    )
    with pytest.raises(release.ReleaseError, match="VERSION_COLLISION"):
        receiver.install(changed)
    assert (root.path / "0.0.0.dev0/bundle.tar").read_bytes() == original


def test_atomic_publish_failure_cannot_remove_a_competing_directory(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    def collision(directory: release.Directory, _old: str, new: str) -> None:
        foreign = directory.path / new
        foreign.mkdir()
        (foreign / "foreign").write_bytes(b"must survive")
        raise release.ReleaseError("VERSION_COLLISION")

    monkeypatch.setattr(release, "_rename_new", collision)
    with pytest.raises(release.ReleaseError, match="VERSION_COLLISION"):
        release.Receiver(root, UnitCommands(), UnitFacts(), UnitBroker()).install(bundle())
    assert (root.path / "0.0.0.dev0/foreign").read_bytes() == b"must survive"
    assert not any(name.startswith("stage-") for name in root.names())


def test_staged_artifact_tampering_never_reaches_a_command(root: release.Directory) -> None:
    data = bundle()
    receiver = release.Receiver(root, UnitCommands(), None, None)
    receiver.install(data)
    stage = next(root.path / name for name in root.names() if name.startswith("stage-"))
    manifest = rm.validate_bundle(data)
    (stage / "packages" / manifest.project.name).write_bytes(b"tampered")
    commands = UnitCommands()
    with pytest.raises(release.ReleaseError, match="STAGED_ARTIFACT_CHANGED"):
        release.Receiver(root, commands, UnitFacts(), UnitBroker()).install(data)
    assert commands.calls == []
    assert not stage.exists()


def test_status_list_and_have_are_artifact_facts_not_runtime_readiness(
    root: release.Directory,
) -> None:
    data = bundle()
    receiver = release.Receiver(root, UnitCommands(), None, None)
    receiver.install(data)
    listing = receiver.listing()
    assert listing["active"] == listing["runtime"] == "UNKNOWN"
    assert cast("list[dict[str, object]]", listing["releases"])[0]["state"] == "STAGED"
    manifest = rm.validate_bundle(data)
    observed = receiver.have((manifest.project.sha256, "f" * 64))
    assert observed == {
        "have": {manifest.project.sha256: True, "f" * 64: False},
        "scope": "ARTIFACT_BYTES_ONLY",
    }


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "fifo"])
def test_owned_file_reader_refuses_links_and_fifo_without_reading(
    root: release.Directory, kind: str
) -> None:
    path = root.path / "fixture"
    if kind == "fifo":
        os.mkfifo(path)
    else:
        actual = root.path / "actual"
        actual.write_bytes(b"synthetic private fixture")
        actual.chmod(0o640)
        if kind == "symlink":
            path.symlink_to(actual)
        else:
            path.hardlink_to(actual)
    with pytest.raises((release.ReleaseError, OSError)):
        root.read("fixture", 100)


def test_native_command_port_has_clean_environment_closed_fds_and_no_output(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    observed: list[dict[str, Any]] = []

    def fake(_argv: tuple[str, ...], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        observed.append(kwargs)
        return subprocess.CompletedProcess((), 0)

    monkeypatch.setattr(subprocess, "run", fake)
    result = release.NativeCommands.run(("synthetic",), root.path)
    assert result == release.CommandResult(0)
    call = observed[0]
    assert call["close_fds"] is True
    assert call["stdin"] == call["stdout"] == call["stderr"] == subprocess.DEVNULL
    assert set(call["env"]) == {"PATH", "LANG"}
    assert call["timeout"] == release.PROCESS_SECONDS
    assert call.get("shell", False) is False


def test_cli_unimplemented_runtime_verbs_stay_hold(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", "activate 1.0.0")
    monkeypatch.setattr(release, "native_root", lambda: root)
    assert release.main() == 78
    assert json.loads(capsys.readouterr().out) == {
        "state": "HOLD",
        "reason": "NATIVE_RUNTIME_VERB_UNAVAILABLE",
    }


def test_failed_stage_open_does_not_poison_subsequent_install(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = release.Directory.child
    failed = False

    def fail_once(
        directory: release.Directory, name: str, *, group: int | None = None
    ) -> release.Directory:
        nonlocal failed
        if directory is root and name.startswith("stage-") and not failed:
            failed = True
            raise OSError(errno.EMFILE, "synthetic stage-open failure")
        return original(directory, name, group=group)

    monkeypatch.setattr(release.Directory, "child", fail_once)
    receiver = release.Receiver(root, UnitCommands(), None, None)
    data = bundle()
    with pytest.raises(OSError, match="synthetic stage-open failure"):
        receiver.install(data)
    monkeypatch.setattr(release.Directory, "child", original)
    observed = None
    with suppress(OSError):
        observed = receiver.install(data)
    assert observed is not None, "failed stage creation left an inventory-poisoning orphan"
    assert observed["state"] == "STAGED"


def test_failed_stage_chown_does_not_poison_subsequent_install(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = os.chown
    failed = False

    def fail_once(
        path: int | str | bytes | os.PathLike[str] | os.PathLike[bytes],
        uid: int,
        gid: int,
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> None:
        nonlocal failed
        if isinstance(path, str) and path.startswith("stage-") and not failed:
            failed = True
            raise OSError(errno.EPERM, "synthetic stage-chown failure")
        original(path, uid, gid, dir_fd=dir_fd, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(os, "chown", fail_once)
    receiver = release.Receiver(root, UnitCommands(), None, None)
    data = bundle()
    with pytest.raises(OSError, match="synthetic stage-chown failure"):
        receiver.install(data)
    monkeypatch.setattr(os, "chown", original)
    assert receiver.install(data)["state"] == "STAGED"


def test_failed_create_never_removes_replacement_directory(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = release.Directory.child
    name = "stage-owned-creation"

    def replace_then_fail(
        directory: release.Directory, child_name: str, *, group: int | None = None
    ) -> release.Directory:
        if directory is root and child_name == name:
            os.rename(name, "retained-original", src_dir_fd=root.fd, dst_dir_fd=root.fd)
            os.mkdir(name, 0o750, dir_fd=root.fd)
            (root.path / name / "foreign-marker").write_bytes(b"retained")
            raise OSError(errno.EMFILE, "synthetic replacement")
        return original(directory, child_name, group=group)

    monkeypatch.setattr(release.Directory, "child", replace_then_fail)
    with pytest.raises(release.ReleaseError, match="CLEANUP_IDENTITY_REFUSED"):
        root.create(name)
    assert (root.path / name / "foreign-marker").read_bytes() == b"retained"
    assert (root.path / "retained-original").is_dir()


def test_failed_first_stage_stat_preserves_unknown_inode_without_poisoning_next_install(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = os.stat
    created: list[tuple[str, tuple[int, int]]] = []

    def fail_once(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        if (
            isinstance(path, str)
            and path.startswith("stage-")
            and kwargs.get("dir_fd") == root.fd
            and not created
        ):
            observed = original(path, *args, **kwargs)
            created.append((path, (observed.st_dev, observed.st_ino)))
            raise OSError(errno.EIO, "synthetic first-stage-stat refusal")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", fail_once)
    receiver = release.Receiver(root, UnitCommands(), None, None)
    data = bundle()
    with pytest.raises(OSError, match="synthetic first-stage-stat refusal"):
        receiver.install(data)
    monkeypatch.setattr(os, "stat", original)
    assert len(created) == 1
    name, identity = created[0]
    outcome = None
    with suppress(OSError):
        outcome = receiver.install(data)
    assert outcome is not None, "unreceipted empty stage poisoned the next artifact install"
    assert outcome["state"] == "STAGED"
    held = (root.path / name).lstat()
    assert (held.st_dev, held.st_ino) == identity
    assert list((root.path / name).iterdir()) == []
    assert receiver.listing()["incomplete_staging"] == [
        {"name": name, "state": "HOLD", "reason": "EMPTY_UNRECEIPTED"}
    ]


def test_unknown_empty_stage_is_explicitly_held_and_never_adopted_or_removed(
    root: release.Directory,
) -> None:
    name = "stage-" + "f" * 32
    directory = root.create(name)
    identity = directory.identity
    directory.close()
    receiver = release.Receiver(root, UnitCommands(), None, None)
    listing = None
    with suppress(OSError):
        listing = receiver.listing()
    assert listing is not None, "unknown empty stage was mistaken for an accepted release"
    assert listing["releases"] == []
    assert listing["incomplete_staging"] == [
        {"name": name, "state": "HOLD", "reason": "EMPTY_UNRECEIPTED"}
    ]
    assert receiver.install(bundle())["state"] == "STAGED"
    held = (root.path / name).lstat()
    assert (held.st_dev, held.st_ino) == identity
    assert list((root.path / name).iterdir()) == []


@pytest.mark.parametrize("kind", ["nonempty-unreceipted", "malformed-receipt", "empty-version"])
def test_empty_stage_recovery_never_masks_other_unqualified_release_directories(
    root: release.Directory, kind: str
) -> None:
    name = "1.2.3" if kind == "empty-version" else "stage-" + "a" * 32
    directory = root.create(name)
    identity = directory.identity
    try:
        if kind == "nonempty-unreceipted":
            directory.write("untracked", b"foreign fixture must survive")
        elif kind == "malformed-receipt":
            directory.write("receipt.json", b"{}")
    finally:
        directory.close()
    commands = UnitCommands()
    receiver = release.Receiver(root, commands, None, None)
    with pytest.raises((OSError, release.ReleaseError)):
        receiver.listing()
    with pytest.raises((OSError, release.ReleaseError)):
        receiver.install(bundle())
    held = (root.path / name).lstat()
    assert (held.st_dev, held.st_ino) == identity
    assert commands.calls == []


def _native_response_data() -> tuple[dict[str, object], tuple[str, str, str, str]]:
    key = ("a" * 32, "observe", "stage-" + "b" * 32, "c" * 64)
    document: dict[str, object] = dict(
        zip(("request_id", "operation", "candidate", "bundle_sha256"), key, strict=True)
    )
    document.update(
        {
            "format": "trader.native-release.v1",
            "state": "HOLD",
            "reason": "SCHEMA_EXPORTS_UNAVAILABLE",
            "observation": None,
        }
    )
    return document, key


def test_native_release_wire_preserves_correlated_hold_without_fabricating_facts() -> None:
    document, key = _native_response_data()
    payload = json.dumps(document, separators=(",", ":")).encode("ascii")
    answer = release._native_reply(payload, key)
    assert answer == document
    assert answer["state"] == "HOLD"
    assert answer["observation"] is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("format", "foreign.v1"),
        ("request_id", "d" * 32),
        ("operation", "selfcheck"),
        ("candidate", "1.0.0"),
        ("bundle_sha256", "d" * 64),
        ("state", True),
        ("state", "READY"),
        ("reason", "lowercase"),
        ("reason", "SCHEMA_EXPORTS_UNAVAILABLE\n"),
        ("reason", "X" * 65),
    ],
)
def test_native_release_reply_rejects_wrong_owner_operation_or_binding_data(
    field: str, value: object
) -> None:
    document, key = _native_response_data()
    healthy = json.dumps(document, separators=(",", ":")).encode("ascii")
    assert release._native_reply(healthy, key)["state"] == "HOLD"
    altered = json.dumps({**document, field: value}, separators=(",", ":")).encode("ascii")
    with pytest.raises(release.ReleaseError, match="NATIVE_REPLY_BINDING_REFUSED"):
        release._native_reply(altered, key)
    assert release._native_reply(healthy, key)["state"] == "HOLD"


@pytest.mark.parametrize(
    "field",
    [
        "format",
        "request_id",
        "operation",
        "candidate",
        "bundle_sha256",
        "state",
        "reason",
        "observation",
    ],
)
def test_native_release_reply_requires_every_field_and_no_extra_authority(field: str) -> None:
    document, key = _native_response_data()
    missing = dict(document)
    del missing[field]
    with pytest.raises(release.ReleaseError, match="NATIVE_REPLY_BINDING_REFUSED"):
        release._native_reply(json.dumps(missing).encode("ascii"), key)
    with pytest.raises(release.ReleaseError, match="NATIVE_REPLY_BINDING_REFUSED"):
        release._native_reply(json.dumps({**document, "uid": 0}).encode("ascii"), key)
    assert release._native_reply(json.dumps(document).encode("ascii"), key)["state"] == "HOLD"


@pytest.mark.parametrize("shape", ["duplicate", "array", "null"])
def test_native_release_reply_rejects_ambiguous_json_before_decoding_observation(
    shape: str,
) -> None:
    document, key = _native_response_data()
    healthy = json.dumps(document, separators=(",", ":")).encode("ascii")
    assert release._native_reply(healthy, key)["state"] == "HOLD"
    if shape == "duplicate":
        altered = healthy.replace(b'"state":"HOLD"', b'"state":"HOLD","state":"PASS"', 1)
    elif shape == "array":
        altered = b"[]"
    else:
        altered = b"null"
    with pytest.raises(release.ReleaseError):
        release._native_reply(altered, key)
    assert release._native_reply(healthy, key)["observation"] is None


@pytest.mark.parametrize(
    "name", ["__init__", "_candidate", "_frame", "_exchange", "observe", "selfcheck"]
)
def test_native_release_declaring_method_substitution_never_calls_a_foreign_donor(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    calls: list[str] = []

    def foreign(*_args: object, **_kwargs: object) -> object:
        calls.append(name)
        raise AssertionError("foreign native release method executed")

    release._native_source_check()
    with monkeypatch.context() as patch:
        patch.setattr(release.NativeReleasePorts, name, foreign)
        with pytest.raises(release.ReleaseError, match="NATIVE_DECLARING_SOURCE_REFUSED"):
            release._native_source_check()
    assert calls == []
    release._native_source_check()


@pytest.mark.parametrize("name", ["_native_object", "_native_reply", "_native_endpoint"])
def test_native_release_declaring_function_substitution_is_zero_foreign_call(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    calls: list[str] = []

    def foreign(*_args: object, **_kwargs: object) -> object:
        calls.append(name)
        raise AssertionError("foreign native release function executed")

    release._native_source_check()
    with monkeypatch.context() as patch:
        patch.setattr(release, name, foreign)
        with pytest.raises(release.ReleaseError, match="NATIVE_DECLARING_SOURCE_REFUSED"):
            release._native_source_check()
    assert calls == []
    release._native_source_check()


def test_native_observe_cannot_adopt_canned_schema_or_uid_through_an_exchange_donor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # No fake native constructor, Root UID or endpoint: only the guard-before-port refusal.
    ports = object.__new__(release.NativeReleasePorts)
    original_observe = release.NativeReleasePorts.observe
    calls: list[str] = []

    def foreign(_self: object, _operation: str, _digest: str) -> dict[str, object]:
        calls.append("exchange")
        raise AssertionError("canned schema/native donor executed")

    release._native_source_check()
    with monkeypatch.context() as patch:
        patch.setattr(release.NativeReleasePorts, "_exchange", foreign)
        with pytest.raises(release.ReleaseError, match="NATIVE_DECLARING_SOURCE_REFUSED"):
            original_observe(ports, "c" * 64)
    assert calls == []
    release._native_source_check()


def test_native_ports_refuse_actual_unit_artifact_directory_as_a_native_release_root(
    root: release.Directory,
) -> None:
    assert root.path != release.RELEASES
    with pytest.raises(release.ReleaseError, match="NATIVE_ROOT_BINDING_REFUSED"):
        release.NativeReleasePorts(root)


def _native_foreign_declaring_code(*_args: object, **_kwargs: object) -> object:
    raise AssertionError("foreign native release declaring code executed")


@pytest.mark.parametrize("name", ["_native_source_check", "_exchange"])
def test_native_observe_checks_retained_guard_and_exchange_code_before_any_port_call(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    ports = object.__new__(release.NativeReleasePorts)
    observe = release.NativeReleasePorts.observe
    release._native_source_check()
    function = (
        release._native_source_check
        if name == "_native_source_check"
        else release.NativeReleasePorts._exchange
    )
    with monkeypatch.context() as patch:
        patch.setattr(function, "__code__", _native_foreign_declaring_code.__code__)
        with pytest.raises(release.ReleaseError, match="NATIVE_DECLARING_SOURCE_REFUSED"):
            observe(ports, "c" * 64)
    release._native_source_check()


class _NonNativeUnavailableFacts(UnitFacts):
    def __init__(self, reason: str | None) -> None:
        super().__init__()
        self.reason = reason

    def observe(self, bundle_sha256: str) -> object:
        if self.reason is None:
            return None
        return release.NativeFactsUnavailable(bundle_sha256, self.reason)


@pytest.mark.parametrize(
    "reason", [None, "SCHEMA_EXPORTS_UNAVAILABLE", "ROOT_OBSERVATION_UNAVAILABLE"]
)
def test_generic_fact_port_keeps_original_none_and_foreign_native_token_refusal(
    root: release.Directory, reason: str | None
) -> None:
    commands = UnitCommands()
    receiver = release.Receiver(root, commands, _NonNativeUnavailableFacts(reason), UnitBroker())
    before = root.names()
    with pytest.raises(release.ReleaseError, match="FACT_TYPES_REFUSED"):
        receiver._facts("c" * 64)
    assert commands.calls == []
    assert root.names() == before
    release._native_source_check()


@pytest.mark.parametrize("reason", ["SCHEMA_EXPORTS_UNAVAILABLE", "ROOT_OBSERVATION_UNAVAILABLE"])
def test_native_unavailable_token_is_only_bound_missing_information_without_platform_facts(
    reason: str,
) -> None:
    token = release.NativeFactsUnavailable("c" * 64, reason)
    assert token.bundle_sha256 == "c" * 64
    assert token.reason == reason
    assert not hasattr(token, "observer_uid")
    assert not hasattr(token, "image")
    assert not hasattr(token, "target")
    assert not hasattr(token, "schemas")
    assert not hasattr(token, "live_authorized")
    assert not hasattr(token, "python_sha256")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("bundle_sha256", "c" * 63),
        ("bundle_sha256", "C" * 64),
        ("bundle_sha256", ["c" * 64]),
        ("bundle_sha256", True),
        ("reason", "PASS"),
        ("reason", "SCHEMA_EXPORTS_UNAVAILABLE\n"),
        ("reason", None),
        ("reason", ["SCHEMA_EXPORTS_UNAVAILABLE"]),
        ("reason", True),
    ],
)
def test_native_unavailable_token_refuses_hash_coercion_or_foreign_reason(
    field: str, value: object
) -> None:
    healthy = release.NativeFactsUnavailable("c" * 64, "SCHEMA_EXPORTS_UNAVAILABLE")
    with pytest.raises(release.ReleaseError):
        replace(healthy, **{field: cast("str", value)})
    assert healthy.bundle_sha256 == "c" * 64
    assert healthy.reason == "SCHEMA_EXPORTS_UNAVAILABLE"


def test_native_unavailable_declaring_alias_substitution_is_zero_foreign_constructor_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token_type = release.NativeFactsUnavailable
    healthy = token_type("c" * 64, "SCHEMA_EXPORTS_UNAVAILABLE")
    release._native_source_check()
    calls: list[str] = []

    def foreign(*_args: object, **_kwargs: object) -> object:
        calls.append("constructor")
        raise AssertionError("foreign unavailability constructor executed")

    with monkeypatch.context() as patch:
        patch.setattr(release, "NativeFactsUnavailable", foreign)
        with pytest.raises(release.ReleaseError, match="NATIVE_DECLARING_SOURCE_REFUSED"):
            release._native_source_check()
    assert calls == []
    release._native_source_check()
    assert token_type("c" * 64, "SCHEMA_EXPORTS_UNAVAILABLE") == healthy


@pytest.mark.parametrize("method", ["__init__", "__post_init__"])
def test_native_unavailable_constructor_source_refuses_before_foreign_callback(
    monkeypatch: pytest.MonkeyPatch, method: str
) -> None:
    healthy = release.NativeFactsUnavailable("c" * 64, "ROOT_OBSERVATION_UNAVAILABLE")
    release._native_source_check()
    calls: list[str] = []

    def foreign(*_args: object, **_kwargs: object) -> object:
        calls.append(method)
        raise AssertionError("foreign unavailability source executed")

    with monkeypatch.context() as patch:
        patch.setattr(release.NativeFactsUnavailable, method, foreign)
        with pytest.raises(release.ReleaseError, match="NATIVE_DECLARING_SOURCE_REFUSED"):
            release._native_source_check()
    assert calls == []
    release._native_source_check()
    assert release.NativeFactsUnavailable("c" * 64, "ROOT_OBSERVATION_UNAVAILABLE") == healthy


def test_native_unavailable_same_post_init_function_rejects_changed_declaring_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    healthy = release.NativeFactsUnavailable("c" * 64, "SCHEMA_EXPORTS_UNAVAILABLE")
    function = release.NativeFactsUnavailable.__post_init__
    release._native_source_check()
    with monkeypatch.context() as patch:
        patch.setattr(function, "__code__", _native_foreign_declaring_code.__code__)
        with pytest.raises(release.ReleaseError, match="NATIVE_DECLARING_SOURCE_REFUSED"):
            release._native_source_check()
    release._native_source_check()
    assert release.NativeFactsUnavailable("c" * 64, "SCHEMA_EXPORTS_UNAVAILABLE") == healthy


def test_native_port_slots_refuse_ordinary_instance_delegate_shadowing_without_dispatch() -> None:
    # Structural DATA only: this uninitialized value is never passed as a healthy native producer.
    ports = object.__new__(release.NativeReleasePorts)
    assert not hasattr(ports, "__dict__")
    calls: list[str] = []

    def foreign(*_args: object, **_kwargs: object) -> object:
        calls.append("delegate")
        raise AssertionError("foreign native instance delegate executed")

    for name in ("observe", "selfcheck", "_exchange", "_candidate", "_frame", "root"):
        with pytest.raises(AttributeError):
            setattr(ports, name, foreign)
    assert calls == []
    release._native_source_check()


@pytest.mark.parametrize("fault", ["namespace", "same_object_code"])
def test_receiver_checks_retained_native_instance_fence_before_any_fact_port_dispatch(
    monkeypatch: pytest.MonkeyPatch, root: release.Directory, fault: str
) -> None:
    # Source-only negative on an uninitialized exact type; genuine Root partial-HOLD remains UNRUN.
    ports = object.__new__(release.NativeReleasePorts)
    commands = UnitCommands()
    receiver = release.Receiver(root, commands, ports, UnitBroker())
    original = release._native_instance_check
    calls: list[str] = []

    def foreign(*_args: object, **_kwargs: object) -> object:
        calls.append("instance fence")
        raise AssertionError("foreign native instance fence executed")

    release._native_source_check()
    before = root.names()
    with monkeypatch.context() as patch:
        if fault == "namespace":
            patch.setattr(release, "_native_instance_check", foreign)
        else:
            patch.setattr(original, "__code__", _native_foreign_declaring_code.__code__)
        with pytest.raises(release.ReleaseError, match="NATIVE_DECLARING_SOURCE_REFUSED"):
            receiver._facts("c" * 64)
    assert calls == []
    assert commands.calls == []
    assert root.names() == before
    release._native_source_check()


def test_release_tool_pins_its_subject_constants() -> None:
    assert Path("/data/releases") == release.RELEASES
