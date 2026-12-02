"""Read-only retained P6 engine partial using the original Root custody program."""

import hashlib
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from scripts import linux_gate as gate

_RUN = "DIAG-P6-NATIVE-ENGINE-CONTROL--role-" + "a" * 32
_LEAF = "p6-engine-prerequisite.partial.json"


def _report() -> bytes:
    return (
        json.dumps(
            {
                "format": "linux-gate.root-control.p6-native-engine-prerequisite.v1",
                "case": "p6-native-engine-prerequisite",
                "source_sha256": {"linux_gate.py": "a" * 64},
                "root_uid": [0, 0, 0],
                "root_gid": [0, 0, 0],
                "machine": "aarch64",
                "python_version": "3.14.8",
                "observations": {
                    "cleanup": "DEBT",
                    "cleanup_errors": [
                        {"type": "OSError", "message": "actual owned cleanup error"}
                    ],
                },
            },
            indent=1,
        )
        + "\n"
    ).encode("utf-8")


def _stat_root(value: os.stat_result, *, foreign: bool = False) -> Any:
    fields = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")
    return SimpleNamespace(
        **{field: getattr(value, field) for field in fields},
        st_uid=1000 if foreign else 0,
        st_gid=0,
    )


@pytest.mark.parametrize(
    "case",
    [
        "ok600",
        "ok644",
        "ok640",
        "ok604",
        "ok400",
        "symlink",
        "hardlink",
        "foreign",
        "writable",
        "oversize",
        "identity",
        "complete",
    ],
)
def test_original_program_observes_only_stable_owned_partial(  # noqa: PLR0915 -- One actual FD/owner lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    root = tmp_path / "root"
    run = root / "scratch" / "linux-gate-installed-role" / _RUN
    run.mkdir(parents=True, mode=0o700)
    run.parent.chmod(0o700)
    partial = run / _LEAF
    data = _report()
    if case == "complete":
        data = data.replace(b'"DEBT"', b'"COMPLETE"')
    if case == "oversize":
        data = b"x" * 65537
    if case == "symlink":
        outside = tmp_path / "outside"
        outside.write_bytes(data)
        partial.symlink_to(outside)
    else:
        partial.write_bytes(data)
        modes = {"ok600": 0o600, "ok644": 0o644, "ok640": 0o640, "ok604": 0o604, "ok400": 0o400}
        partial.chmod(modes.get(case, 0o644))
        if case == "hardlink":
            os.link(partial, tmp_path / "second-link")
        if case == "writable":
            partial.chmod(0o666)
    marker = run / "uncertainty.json"
    marker.write_bytes(b"preserve uncertainty")
    before = run.stat()
    expected_ino = before.st_ino + int(case == "identity")
    real_open, real_fstat, real_stat = os.open, os.fstat, os.stat

    def open_scoped(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        return real_open(root if path == "/" else path, flags, *args, **kwargs)

    def fstat_root(fd: int) -> Any:
        value = real_fstat(fd)
        return _stat_root(
            value, foreign=case == "foreign" and value.st_ino == partial.lstat().st_ino
        )

    def stat_root(path: Any, *args: Any, **kwargs: Any) -> Any:
        value = real_stat(path, *args, **kwargs)
        return _stat_root(
            value, foreign=case == "foreign" and value.st_ino == partial.lstat().st_ino
        )

    program = compile(gate._ROOT_ROLE_CLEAN, "<actual-root-role-program>", "exec")
    descriptors_before = {entry.name for entry in Path("/proc/self/fd").iterdir()}

    def mutation_forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("observation attempted a mutation")

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", open_scoped)
        patch.setattr(os, "fstat", fstat_root)
        patch.setattr(os, "stat", stat_root)
        patch.setattr(os, "getresuid", lambda: (0, 0, 0))
        patch.setattr(os, "getresgid", lambda: (0, 0, 0))
        for name in ("unlink", "rmdir", "fchmod", "fsync"):
            patch.setattr(os, name, mutation_forbidden)
        patch.setattr(
            sys,
            "argv",
            ["control", _RUN, str(before.st_dev), str(expected_ino), "0" * 64, "observe-p6-engine"],
        )
        with pytest.raises((SystemExit, OSError, ValueError)) as ended:
            exec(program, {})  # noqa: S102 -- Existing actual program compiled above.
    assert {entry.name for entry in Path("/proc/self/fd").iterdir()} == descriptors_before
    output = capsys.readouterr().out
    if case in {"ok600", "ok644", "ok640", "ok604", "ok400"}:
        assert isinstance(ended.value, SystemExit)
        assert ended.value.code == 0
        (line,) = output.splitlines()
        assert line.startswith("P6-ENGINE-PARTIAL ")
        body = json.loads(line.removeprefix("P6-ENGINE-PARTIAL "))
        assert body["report_raw"].encode("utf-8") == data
        assert body["report_sha256"] == hashlib.sha256(data).hexdigest()
        assert body["namespace_removed"] == "UNPROVEN"
        assert body["qualification"] == "OBSERVATION_ONLY"
    else:
        assert not output
    assert marker.read_bytes() == b"preserve uncertainty"
    assert partial.is_symlink() if case == "symlink" else partial.read_bytes() == data
    assert not (run / "namespace-census.json").exists()


def test_partial_command_is_closed_to_engine_run_and_original_creation_identity() -> None:
    assert "observe-p6-engine" in gate.root_role_observe_p6_engine_command(_RUN, 19, 42)
    for run, dev, ino in (("OTHER--role-" + "a" * 32, 19, 42), (_RUN, True, 42), (_RUN, 19, 0)):
        with pytest.raises(gate.UsageError):
            gate.root_role_observe_p6_engine_command(run, dev, ino)


@pytest.mark.parametrize("case", ["valid", "hash", "duplicate", "exit", "wrong-target"])
def test_partial_transport_requires_one_bound_original_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    raw = _report().decode("utf-8")
    body = {
        "format": "linux-gate.p6-engine-partial-observation.v1",
        "run": _RUN,
        "dev": 19,
        "ino": 42,
        "report_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "report_raw": raw,
        "namespace_removed": "UNPROVEN",
        "qualification": "OBSERVATION_ONLY",
    }
    if case == "hash":
        body["report_sha256"] = "0" * 64
    line = "P6-ENGINE-PARTIAL " + json.dumps(body)
    output = line + "\n" + (line + "\n" if case == "duplicate" else "")
    target = SimpleNamespace(name="test")
    calls: list[str] = []

    class Link:
        def __init__(self) -> None:
            self.target = SimpleNamespace(name="test2") if case == "wrong-target" else target

        def remote(self, command: str, *, cwd: Path) -> tuple[int, str]:
            assert cwd == tmp_path
            calls.append(command)
            return (1 if case == "exit" else 0), output

    def target_for(*, name: str) -> object:
        assert name == "test"
        return target

    def check_target(link: object, cwd: Path) -> None:
        assert link is not None
        assert cwd == tmp_path

    monkeypatch.setattr(gate, "router_target", target_for)
    monkeypatch.setattr(gate, "check_target", check_target)
    link = cast("gate.RouterLink", Link())
    if case == "valid":
        result = gate.observe_p6_engine_partial(link, _RUN, 19, 42, cwd=tmp_path)
        assert result == body
        assert len(calls) == 1
    else:
        with pytest.raises((gate.InfraError, gate.UsageError)):
            gate.observe_p6_engine_partial(link, _RUN, 19, 42, cwd=tmp_path)
        assert len(calls) == (0 if case == "wrong-target" else 1)


@pytest.mark.parametrize(
    "case", ["ok", "parent_changed", "group_changed", "intent_changed", "owner_symlink", "oversize"]
)
def test_cgroup_observer_reuses_owner_record_and_real_open_fds(  # noqa: C901, PLR0915 -- One real FD lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    root = tmp_path / "root"
    run = root / "scratch" / "linux-gate-installed-role" / _RUN
    run.mkdir(parents=True, mode=0o700)
    run.parent.chmod(0o700)
    cgroot = tmp_path / "cgroup"
    parent = cgroot / "delegated"
    name = "p6-engine-" + _RUN[-32:]
    group = parent / name
    group.mkdir(parents=True)
    (group / "child.scope").mkdir()
    (group / "cgroup.procs").write_text("12\n34\n", encoding="ascii")
    (group / "cgroup.events").write_text("populated 1\nfrozen 0\n", encoding="ascii")
    if case == "oversize":
        (group / "cgroup.procs").write_bytes(b"x" * 4097)

    def ident(path: Path) -> list[int]:
        info = path.stat()
        return [info.st_dev, info.st_ino, info.st_mode, 0, 0]

    owner: dict[str, Any] = {
        "format": "p6.engine-cgroup-owner.v2",
        "run": _RUN,
        "name": name,
        "parent": ident(parent),
        "parent_components": ["delegated"],
        "group": ident(group),
    }
    intent: dict[str, Any] = {
        "format": "p6.engine-cgroup-intent.v2",
        "run": _RUN,
        "name": name,
        "parent": ident(parent),
        "parent_components": ["delegated"],
    }
    if case == "parent_changed":
        owner["parent"][1] += 1  # Actual record mismatch.
        intent["parent"][1] += 1  # Preserve intent binding.
    if case == "group_changed":
        owner["group"][1] += 1  # Actual record mismatch.
    if case == "intent_changed":
        intent["parent_components"] = ["other"]
    for filename, body in (
        ("p6-engine-cgroup-owner.json", owner),
        ("p6-engine-cgroup-intent.json", intent),
    ):
        path = run / filename
        path.write_text(json.dumps(body, sort_keys=True, separators=(",", ":")), encoding="ascii")
        path.chmod(0o444)
    if case == "owner_symlink":
        path = run / "p6-engine-cgroup-owner.json"
        moved = tmp_path / "outside-owner"
        path.rename(moved)
        path.symlink_to(moved)

    run_info = run.stat()
    real_open, real_fstat, real_stat, real_scandir = os.open, os.fstat, os.stat, os.scandir

    def scoped_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        return real_open(
            root if path == "/" else cgroot if path == "/sys/fs/cgroup" else path,
            flags,
            *args,
            **kwargs,
        )

    def fstat_root(fd: int) -> Any:
        return _stat_root(real_fstat(fd))

    def stat_root(path: Any, *args: Any, **kwargs: Any) -> Any:
        return _stat_root(real_stat(path, *args, **kwargs))

    class Entry:
        def __init__(self, wrapped: Any) -> None:
            self.wrapped = wrapped
            self.name = wrapped.name

        def stat(self, *, follow_symlinks: bool) -> Any:
            return _stat_root(self.wrapped.stat(follow_symlinks=follow_symlinks))

    class Scandir:
        def __init__(self, directory: Any) -> None:
            self.inner = real_scandir(directory)

        def __enter__(self) -> Any:
            self.inner.__enter__()
            return (Entry(entry) for entry in self.inner)

        def __exit__(self, *args: object) -> Any:
            return self.inner.__exit__(*args)

    program = compile(gate._p6_engine_cgroup_observer_program(), "<cgroup>", "exec")
    descriptors_before = {entry.name for entry in Path("/proc/self/fd").iterdir()}

    def mutation_forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("observation attempted a mutation")

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", scoped_open)
        patch.setattr(os, "fstat", fstat_root)
        patch.setattr(os, "stat", stat_root)
        patch.setattr(os, "scandir", Scandir)
        patch.setattr(os, "getresuid", lambda: (0, 0, 0))
        patch.setattr(os, "getresgid", lambda: (0, 0, 0))
        for syscall in ("unlink", "rmdir", "fchmod", "fsync"):
            patch.setattr(os, syscall, mutation_forbidden)
        patch.setattr(
            sys,
            "argv",
            [
                "control",
                _RUN,
                str(run_info.st_dev),
                str(run_info.st_ino),
                "0" * 64,
                "observe-p6-cgroup",
            ],
        )
        with pytest.raises((SystemExit, OSError)) as ended:
            exec(program, {})  # noqa: S102 -- Existing custody program compiled above.
    assert {entry.name for entry in Path("/proc/self/fd").iterdir()} == descriptors_before
    output = capsys.readouterr().out
    if case == "ok":
        assert isinstance(ended.value, SystemExit)
        assert ended.value.code == 0
        body = json.loads(output.removeprefix("P6-ENGINE-CGROUP "))
        assert body["owner"] == owner
        assert body["procs"] == "12\n34\n"
        assert body["events"] == "populated 1\nfrozen 0\n"
        assert [entry["name"] for entry in body["children"]] == ["child.scope"]
        assert body["qualification"] == "OBSERVATION_ONLY"
    else:
        assert not output
    assert group.is_dir()


def test_cgroup_command_requires_original_engine_identity() -> None:
    command = gate.root_role_observe_p6_cgroup_command(_RUN, 19, 42)
    assert "observe-p6-cgroup" in command
    for run, dev, ino in (("OTHER--role-" + "a" * 32, 19, 42), (_RUN, True, 42), (_RUN, 19, 0)):
        with pytest.raises(gate.UsageError):
            gate.root_role_observe_p6_cgroup_command(run, dev, ino)


@pytest.mark.parametrize("case", ["valid", "duplicate", "exit", "wrong-target", "wrong-run"])
def test_cgroup_transport_accepts_only_bound_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    owner = {
        "format": "p6.engine-cgroup-owner.v2",
        "run": _RUN,
        "name": "p6-engine-" + _RUN[-32:],
        "parent": [1, 2, 3, 0, 0],
        "parent_components": ["delegated"],
        "group": [1, 4, 3, 0, 0],
    }
    body = {
        "format": "linux-gate.p6-engine-cgroup-observation.v1",
        "run": "wrong" if case == "wrong-run" else _RUN,
        "dev": 19,
        "ino": 42,
        "owner": owner,
        "procs": "12\n",
        "events": "populated 1\n",
        "children": [{"name": "child.scope", "identity": [1, 5, 3, 0, 0]}],
        "namespace_removed": "UNPROVEN",
        "qualification": "OBSERVATION_ONLY",
    }
    line = "P6-ENGINE-CGROUP " + json.dumps(body)
    output = line + "\n" + (line + "\n" if case == "duplicate" else "")
    target = SimpleNamespace(name="test")
    calls: list[str] = []

    class Link:
        def __init__(self) -> None:
            self.target = SimpleNamespace(name="test2") if case == "wrong-target" else target

        def remote(self, command: str, *, cwd: Path) -> tuple[int, str]:
            assert cwd == tmp_path
            calls.append(command)
            return (1 if case == "exit" else 0), output

    monkeypatch.setattr(gate, "router_target", lambda **_kwargs: target)
    monkeypatch.setattr(gate, "check_target", lambda _link, _cwd: None)
    link = cast("gate.RouterLink", Link())
    if case == "valid":
        assert gate.observe_p6_engine_cgroup(link, _RUN, 19, 42, cwd=tmp_path) == body
        assert len(calls) == 1
    else:
        with pytest.raises((gate.InfraError, gate.UsageError)):
            gate.observe_p6_engine_cgroup(link, _RUN, 19, 42, cwd=tmp_path)
        assert len(calls) == (0 if case == "wrong-target" else 1)
