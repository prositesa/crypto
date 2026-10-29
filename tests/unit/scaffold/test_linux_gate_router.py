"""The router target of the Linux gate (scripts/linux_gate.py; user decision of 2026-10-29,
readme-answers "Tests on the router itself, never emulated").

Nothing here reaches the router: the ssh/scp runner is a fake that records every argument list
and answers as the router would, and the router side (the lock, the cached venv, the job) runs on
the test's own tmp directories with an injected venv builder and inner run. These tests check the
argument lists, the refusal of labels and run names, the cleanup on success and on failure, the
lock (refusal and stale break), the venv reuse and rebuild, the strict judging of the reports and
that no emulated arm64 path remains.
"""

import gzip
import itertools
import json
import os
import signal
import socket
import subprocess
import sys
import tarfile
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from scripts import linux_gate as gate
from scripts import sync_state
from scripts.linux_gate import (
    BUSY_MARKER,
    EXIT_GREEN,
    EXIT_INFRA,
    EXIT_RED,
    EXIT_USAGE,
    PASSED_FLOOR,
    RESULT_MARKER,
    ROUTER_BUSY_EXIT,
    ContainerSpec,
    RouterBusyError,
    RouterJob,
    RouterLink,
    RouterLock,
    RouterTarget,
    UsageError,
)

from tests.conftest import PROJECT_ROOT

LABEL = "L1"
RUN = "L1-20261029T101500Z"
OTHER = "other-20261029T090000Z"
KEY = "c" * 64
TARGET = RouterTarget("trader@172.31.0.2", 22, "")
TMP = "tmp"
SHM = "/dev/shm"  # noqa: S108 - a mount point of the jail, never written
HOST_KEY_NOTICE = "Warning: Permanently added '172.31.0.2' (ED25519) to the list of known hosts."
PASSING = {"exit_status": 0, "outcomes": {"passed": 3}, "failures": [], "skips": {}}
FULL = {**PASSING, "outcomes": {"passed": PASSED_FLOOR}}


def _pairs(args: Sequence[str]) -> set[tuple[str, str]]:
    return set(itertools.pairwise(args))


# --- argument lists and remote commands ---------------------------------------------------------
def test_ssh_and_scp_end_their_options_before_the_host_and_use_the_batch_options() -> None:
    command = gate.clean_command(RUN)
    ssh = gate.ssh_argv(TARGET, "ssh.exe", command)
    assert ssh[0] == "ssh.exe"
    assert ssh[-3:] == ["--", "trader@172.31.0.2", command]
    assert {("-p", "22"), ("-o", "BatchMode=yes"), ("-o", "ConnectTimeout=8")} <= _pairs(ssh)
    assert "-i" not in ssh  # the Windows ssh-agent holds the key
    keyed = gate.ssh_argv(RouterTarget("trader@r", 2222, "/home/k"), "ssh", "true")
    assert keyed[1:5] == ["-i", "/home/k", "-p", "2222"]
    destination = f"trader@172.31.0.2:/data/test-runs/{RUN}/router-pack.tar.gz"
    scp = gate.scp_argv(TARGET, "scp.exe", "./router-pack.tar.gz", destination)
    assert scp[0] == "scp.exe"
    assert ("-P", "22") in _pairs(scp)
    assert scp[-3:] == ["--", "./router-pack.tar.gz", destination]


def test_every_remote_command_is_built_from_the_validated_name_and_fixed_paths() -> None:
    assert gate.mkrun_command(LABEL) == (
        "umask 077 && mkdir -p /data/test-runs && stamp=$(date -u +%Y%m%dT%H%M%SZ) && "
        "mkdir /data/test-runs/L1-$stamp && printf '%s\\n' L1-$stamp"
    )
    budget = gate.VENV_BUILD_TIMEOUT_S + gate.PYTEST_TIMEOUT_S
    assert gate.start_command(RUN, "pytest") == (
        f"cd /data/test-runs/{RUN} && tar --no-same-owner -xzf router-pack.tar.gz && "
        f"exec timeout -k 60 {budget} ionice -c 2 -n 7 nice -n 10 "
        f"/usr/local/bin/python3.14 -I /data/test-runs/{RUN}/work/scripts/linux_gate.py "
        f"router-inner --run {RUN}"
    )
    script = f"/data/test-runs/{RUN}/work/scripts/linux_gate.py"
    assert gate.clean_command(RUN) == (
        f"if [ -f {script} ]; then exec /usr/local/bin/python3.14 -I {script} router-clean "
        f"--run {RUN}; else rm -rf -- /data/test-runs/{RUN}; fi"
    )
    commands = [gate.mkrun_command(LABEL), gate.clean_command(RUN)]
    commands += [gate.start_command(RUN, mode) for mode in gate.ROUTER_MODES]
    for command in commands:
        assert not any(protected in command for protected in gate.ROUTER_PROTECTED)
    with pytest.raises(UsageError):
        gate.start_command(RUN, "shell")


@pytest.mark.parametrize(
    "label", ["", "a b", "-rf", "../x", "x;rm -rf /", "x$(id)", "a/b", "x" * 65, "é", "a\nb"]
)
def test_a_label_that_could_change_a_remote_command_is_refused(label: str) -> None:
    with pytest.raises(UsageError):
        gate.mkrun_command(label)
    assert gate.main(["router-pytest", "--leg", "A", f"--label={label}"]) == EXIT_USAGE


@pytest.mark.parametrize(
    "run",
    ["L1", "L1-2026", f"../{RUN}", f"{RUN};id", f"-{RUN}", f"{RUN}/..", f"{RUN} ", "tape"],
)
def test_a_run_name_that_is_not_a_label_and_the_router_time_is_refused(run: str) -> None:
    for build in (
        gate.clean_command,
        lambda name: gate.start_command(name, "pytest"),
        lambda name: gate.router_paths(name, KEY, "A"),
        lambda name: gate.router_part_argv(name, "A"),
    ):
        with pytest.raises(UsageError):
            build(run)


def test_the_inner_run_of_a_part_uses_its_own_directory_and_the_cached_venv() -> None:
    paths = gate.router_paths(RUN, KEY, "A")
    base = f"/data/test-runs/{RUN}/A"
    assert (paths.work, paths.scratch, paths.home, paths.tmp) == (
        f"{base}/work", f"{base}/scratch", f"{base}/home", f"{base}/{TMP}",
    )  # fmt: skip
    assert gate.router_paths(RUN, KEY, "B").work == f"/data/test-runs/{RUN}/B/work"
    assert gate.router_paths(RUN, KEY, "spot").work == f"/data/test-runs/{RUN}/spot/work"
    with pytest.raises(UsageError):
        gate.router_paths(RUN, KEY, "../A")
    assert paths.python == f"/data/test-venv/{KEY}/bin/python"
    assert paths.path.startswith(f"/data/test-venv/{KEY}/bin:/usr/local/bin:")
    assert paths.copy is False
    job = RouterJob("pytest", "A", ("-k", "a and b"))
    assert gate.router_child_argv(RUN, KEY, job, "A") == [
        paths.python, "-I", f"{base}/work/scripts/linux_gate.py", "inner", f"--router-run={RUN}",
        f"--venv={KEY}", "--leg=A", "pytest", "--", "-k", "a and b",
    ]  # fmt: skip
    assert gate.router_part_argv(RUN, "B") == [
        "/usr/local/bin/python3.14", "-I", f"/data/test-runs/{RUN}/work/scripts/linux_gate.py",
        "router-part", "--run", RUN, "--part", "B",
    ]  # fmt: skip
    leg = gate.leg_command("r.json", [], python=paths.python, scratch=paths.scratch)
    assert leg[:3] == [paths.python, "-m", "pytest"]
    assert f"--basetemp={base}/scratch/basetemp" in leg
    assert gate.install_command(paths)[-2:] == ("-e", paths.work)
    for leg_name, extra in gate.LEG_ENVIRONMENTS.items():  # A and B differ as the Docker legs do
        environment = gate.child_environment(extra, paths=paths)
        assert environment == {"PATH": paths.path, "HOME": paths.home, "TMPDIR": paths.tmp,
                               **extra}, leg_name  # fmt: skip
    assert "TMPDIR" not in gate.child_environment({})  # the Docker legs keep their own /tmp


def test_the_parts_of_a_job_are_the_legs_or_the_spot_check() -> None:
    assert RouterJob("legs").parts() == [("A", RouterJob("pytest", "A")),
                                         ("B", RouterJob("pytest", "B"))]  # fmt: skip
    job = RouterJob("pytest", "B", ("tests/x.py",))
    assert job.parts() == [("B", job)]
    assert RouterJob("arm64").parts() == [("spot", RouterJob("arm64"))]


def test_the_inner_router_options_go_together_and_only_with_router_modes() -> None:
    assert gate.main(["inner", f"--router-run={RUN}", "pytest"]) == EXIT_USAGE
    assert gate.main(["inner", f"--router-run={RUN}", f"--venv={KEY}", "tools"]) == EXIT_USAGE
    inner = ["inner", f"--router-run={RUN}", f"--venv={KEY}", "--leg=B", "pytest", "--"]
    assert gate.main([*inner, "--basetemp=/data/tape", "tests/x.py"]) == EXIT_USAGE


# --- the pytest arguments of a router run -------------------------------------------------------
@pytest.mark.parametrize(
    "args",
    [
        ("tests/unit/scaffold",),
        ("tests/unit/scaffold/",),
        ("tests/x.py::test_a[1-2]", "tests/y.py::C::test_b"),
        ("-k", "a and not b", "-m", "slow", "-x", "-q", "-v", "tests"),
        ("-k", "x y", "tests/x.py"),
    ],
)
def test_node_ids_under_tests_and_a_few_flags_are_accepted(args: tuple[str, ...]) -> None:
    assert gate.validate_router_pytest_args(args) == args
    assert RouterJob("pytest", "B", args).args == args


@pytest.mark.parametrize(
    "args",
    [
        ("--basetemp=/data/tape", "tests/x.py"), ("--basetemp", "/data/tape"),
        ("-p", "no:cacheprovider"), ("-pno:cacheprovider",), ("-c", "/data/x.toml"),
        ("-o", "cache_dir=/data/tape"), ("--override-ini=cache_dir=/data",), ("--rootdir=/data",),
        ("--confcutdir=/data",), ("--junitxml=/data/tape/x.xml",), ("--log-file=/data/x",),
        ("--report-log=/data/x",), ("--debug",), ("--debug=/data/x",), ("/data/tape",),
        ("../tests/x.py",), ("tests/../src",), ("tests/./x.py",), ("src/trader",),
        ("tests/x.py::",),
        ("-k",), ("-k", "--basetemp=/data/tape"), ("-m", "-x"), ("-xq",), ("-kfoo",),
        ("--exitfirst",), ("tests//x.py",), ("tests/.hidden",), ("tests/x.py\n",), ("",),
        ("tests\\x.py",), ("-k", "a\nb"),
    ],
)  # fmt: skip
def test_every_other_pytest_argument_is_refused(args: tuple[str, ...]) -> None:
    with pytest.raises(UsageError):
        gate.validate_router_pytest_args(args)
    with pytest.raises(UsageError):
        RouterJob("pytest", "B", args)


def test_a_refused_pytest_argument_stops_before_anything_reaches_the_router(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_router(*_args: object, **_kwargs: object) -> tuple[int, str]:
        raise AssertionError("nothing may reach the router")

    link = RouterLink(TARGET, "ssh", "scp", no_router)
    monkeypatch.setattr(RouterLink, "default", classmethod(lambda _cls: link))
    argv = ["router-pytest", "--leg", "B", "--", "--basetemp=/data/tape", "tests/x.py"]
    assert gate.main(argv) == EXIT_USAGE


def test_the_router_side_refuses_a_job_document_with_a_refused_argument(tmp_path: Path) -> None:
    document = {**gate.job_document(LABEL, RouterJob("pytest", "B"), venv=KEY), "files": 1}
    document["args"] = ["-p", "evil"]
    (tmp_path / "job.json").write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(UsageError):
        gate.load_job(tmp_path / "job.json")


@pytest.mark.parametrize(
    ("mode", "leg", "args"),
    [("shell", "", ()), ("pytest", "", ()), ("pytest", "C", ()), ("legs", "A", ()),
     ("arm64", "", ("-x",)), ("legs", "", ("-k", "x"))],
)  # fmt: skip
def test_a_router_job_it_cannot_do_is_refused(mode: str, leg: str, args: tuple[str, ...]) -> None:
    with pytest.raises(UsageError):
        RouterJob(mode, leg, args)


# --- the OpenSSH lookup and the router target ---------------------------------------------------
def test_the_openssh_lookup_and_rules_are_the_ones_of_sync_state(tmp_path: Path) -> None:
    assert gate.WINDOWS_OPENSSH_DIR == sync_state.WINDOWS_OPENSSH_DIR
    assert gate.SYSTEM_ROOT_NAMES == sync_state.SYSTEM_ROOT_NAMES
    assert gate.SSH_OPTIONS[: len(sync_state.SSH_OPTIONS)] == sync_state.SSH_OPTIONS
    assert gate.HOST_RE.pattern == sync_state.HOST_RE.pattern
    assert gate.SECRET_NAMES == sync_state.SECRET_NAMES
    assert gate.SECRET_DIRS == sync_state.SECRET_DIRS
    tool = tmp_path / "System32" / "OpenSSH" / "ssh.exe"
    tool.parent.mkdir(parents=True)
    tool.write_bytes(b"")
    cases: list[tuple[bool, dict[str, str]]] = [
        (True, {"SystemRoot": str(tmp_path)}),
        (True, {"SYSTEMROOT": str(tmp_path)}),
        (True, {}),
        (True, {"SystemRoot": str(tmp_path / "nowhere")}),
        (False, {"SystemRoot": str(tmp_path)}),
    ]
    for windows, environment in cases:
        context = cast("Any", SimpleNamespace(windows=windows, env=environment))
        expected = sync_state.openssh_tool(context, "ssh")
        assert gate.openssh_tool("ssh", windows=windows, environ=environment) == expected
    assert gate.openssh_tool("ssh", windows=True, environ={"SystemRoot": str(tmp_path)}) == str(
        tool
    )


def test_the_router_comes_from_the_manifest_or_the_default(tmp_path: Path) -> None:
    assert gate.router_target(tmp_path / "none.json") == TARGET
    manifest = tmp_path / "manifest.json"
    document = {"format": 1, "host": "trader@10.0.0.9", "port": 2222, "identity": "~/.ssh/k"}
    manifest.write_text(json.dumps(document), encoding="utf-8")
    expected = RouterTarget("trader@10.0.0.9", 2222, str(tmp_path / ".ssh" / "k"))
    assert gate.router_target(manifest, home=tmp_path) == expected


@pytest.mark.parametrize(
    "bad",
    [{"host": "-oProxyCommand=x"}, {"host": "a b"}, {"host": 7}, {"port": 0}, {"port": "22"},
     {"port": True}, {"identity": 3}],
)  # fmt: skip
def test_an_invalid_router_manifest_is_refused(tmp_path: Path, bad: dict[str, object]) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"format": 1, **bad}), encoding="utf-8")
    with pytest.raises(gate.InfraError):
        gate.router_target(manifest)


# --- the snapshot pack --------------------------------------------------------------------------
def test_the_pack_holds_tracked_regular_files_only_and_never_a_secret(tmp_path: Path) -> None:
    root = tmp_path / "tree"
    names = {
        "src/a.py": b"A = 1\n",
        "tests/test_secret.py": b"def test_x(): pass\n",  # a test about secrets is not a secret
        ".env": b"KEY=x\n",
        "config/.env.local": b"KEY=x\n",
        "secrets/k.txt": b"x\n",
        "keys/id_ed25519": b"x\n",
        "deploy/server.pem": b"x\n",
        ".cache/x.py": b"x\n",
    }
    for name, data in names.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    (root / "link.py").symlink_to(root / "src" / "a.py")
    pack = tmp_path / "pack.tar.gz"
    listed = [*names, "link.py", "missing.py"]
    counts = gate.write_pack(root, listed, pack, {"schema": gate.ROUTER_JOB_SCHEMA})
    assert counts == {"files": 2, "directories": 3, "skipped": 2,
                      "refused": {"pruned directory": 1, "secret directory": 1,
                                  "secret name": 4}}  # fmt: skip
    with gzip.open(pack) as stream:
        assert stream.read(1)  # a gzip stream
    assert pack.read_bytes()[4:8] == b"\0\0\0\0"  # no clock in the gzip header
    with tarfile.open(pack) as archive:
        members = {member.name: member for member in archive.getmembers()}
        assert sorted(members) == ["job.json", "work", "work/src", "work/src/a.py", "work/tests",
                                   "work/tests/test_secret.py"]  # fmt: skip
        assert members["work/src/a.py"].mode == gate.FILE_MODE
        assert members["work/src"].mode == gate.DIRECTORY_MODE
        reader = archive.extractfile("work/src/a.py")
        assert reader is not None
        assert reader.read() == b"A = 1\n"
        job = archive.extractfile("job.json")
        assert job is not None
        assert json.loads(job.read())["files"] == 2


@pytest.mark.parametrize("name", ["../x.py", "/abs.py", "a\\b.py", "a//b.py", "a/./b.py"])
def test_an_unsafe_tracked_path_is_refused(name: str) -> None:
    assert gate.snapshot_refusal(name) == "unsafe path"


def test_the_snapshot_takes_the_working_tree_and_nothing_git_ignores(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / ".gitignore").write_text("ignored*.txt\n", encoding="utf-8")
    for name in ("tracked.py", "ignored.txt", "ignored-untracked.txt", "untracked.py"):
        (tmp_path / name).write_text("x\n", encoding="utf-8")
    git("add", ".gitignore", "tracked.py")
    git("add", "-f", "ignored.txt")
    # an untracked test file runs on the router as in the Docker snapshot; an ignored file never
    assert gate.snapshot_files(tmp_path) == [".gitignore", "tracked.py", "untracked.py"]


def test_the_venv_key_covers_both_locks(tmp_path: Path) -> None:
    for name in gate.IMAGE_LOCKS:
        (tmp_path / name).write_text(name, encoding="utf-8")
    key = gate.venv_key(tmp_path)
    assert gate.validate_venv_key(key) == key
    for name in gate.IMAGE_LOCKS:
        (tmp_path / name).write_text(f"{name}!", encoding="utf-8")
        assert gate.venv_key(tmp_path) != key
        (tmp_path / name).write_text(name, encoding="utf-8")
    assert gate.venv_key(tmp_path) == key


# --- the router side: the lock ------------------------------------------------------------------
def test_the_lock_refuses_a_second_run_and_names_its_holder(tmp_path: Path) -> None:
    first = RouterLock.acquire(tmp_path, RUN)
    assert first.stale == ""
    with pytest.raises(RouterBusyError) as caught:
        RouterLock.acquire(tmp_path, OTHER)
    assert caught.value.holder["run"] == RUN
    first.release()
    again = RouterLock.acquire(tmp_path, OTHER)
    assert again.stale == ""  # a released lock is not stale
    again.release()
    assert (tmp_path / gate.ROUTER_LOCK_NAME).read_bytes() == b""


def test_a_stale_lock_is_broken_and_only_its_run_directory_is_removed(tmp_path: Path) -> None:
    (tmp_path / gate.ROUTER_LOCK_NAME).write_text(
        json.dumps({"run": OTHER, "pid": 2**22}), encoding="utf-8"
    )
    (tmp_path / OTHER / "work").mkdir(parents=True)
    (tmp_path / "tape").mkdir()
    lock = RouterLock.acquire(tmp_path, RUN)
    try:
        assert lock.stale == OTHER
        assert json.loads((tmp_path / gate.ROUTER_LOCK_NAME).read_text("utf-8"))["run"] == RUN
        assert gate.remove_stale_run(tmp_path, lock.stale, RUN)
        assert not (tmp_path / OTHER).exists()
        for refused in ("", RUN, "tape", "../tape", f"{OTHER}/.."):
            assert not gate.remove_stale_run(tmp_path, refused, RUN)
        assert (tmp_path / "tape").is_dir()
    finally:
        lock.release()


def test_a_free_lock_whose_run_still_has_processes_keeps_the_router_busy(tmp_path: Path) -> None:
    sleeper = _sleeper()  # the processes of a run whose router-inner died
    try:
        start = gate.process_start(sleeper.pid)
        assert start is not None
        alive = {"run": OTHER, "pid": 2**22, "pgid": sleeper.pid, "leader_start": start}
        (tmp_path / gate.ROUTER_LOCK_NAME).write_text(json.dumps(alive), encoding="utf-8")
        with pytest.raises(RouterBusyError) as caught:
            RouterLock.acquire(tmp_path, RUN)
        assert caught.value.holder["run"] == OTHER
        reused = {**alive, "leader_start": start + 1}  # the id now names another process
        (tmp_path / gate.ROUTER_LOCK_NAME).write_text(json.dumps(reused), encoding="utf-8")
        lock = RouterLock.acquire(tmp_path, RUN)
    finally:
        sleeper.kill()
        sleeper.wait()
    try:
        assert lock.stale == OTHER
        record = json.loads((tmp_path / gate.ROUTER_LOCK_NAME).read_text("utf-8"))
        assert (record["run"], record["pgid"]) == (RUN, os.getpgrp())
    finally:
        lock.release()


def _sleeper() -> subprocess.Popen[bytes]:
    """A process in a process group of its own, as a run's group on the router."""
    return subprocess.Popen(
        [sys.executable, "-I", "-c", "import signal; signal.pause()"], start_new_session=True
    )


def test_router_clean_stops_the_runs_process_group_before_it_removes_the_directory(
    tmp_path: Path,
) -> None:
    sleeper = _sleeper()
    try:
        start = gate.process_start(sleeper.pid)
        assert start is not None
        assert gate.group_members(sleeper.pid) == [sleeper.pid]
        base = tmp_path / RUN
        (base / "A" / "work").mkdir(parents=True)
        other = {"pgid": sleeper.pid, "leader_start": start + 1}  # the id went to another process
        (base / gate.ROUTER_OWNER).write_text(json.dumps(other), encoding="utf-8")
        assert gate.router_clean_main(RUN, runs=tmp_path, grace_s=5) == EXIT_GREEN
        assert not base.exists()
        assert sleeper.poll() is None  # not this run's group: left alone
        base.mkdir()
        owner = {"pgid": sleeper.pid, "leader_start": start}
        (base / gate.ROUTER_OWNER).write_text(json.dumps(owner), encoding="utf-8")
        assert gate.router_clean_main(RUN, runs=tmp_path, grace_s=5) == EXIT_GREEN
        assert sleeper.wait(timeout=30) == -signal.SIGTERM
        assert not base.exists()
        assert not gate.group_alive(owner)
        assert gate.router_clean_main(RUN, runs=tmp_path) == EXIT_GREEN  # nothing left: fine
    finally:
        sleeper.kill()
        sleeper.wait()


def test_a_process_that_ignores_term_is_killed() -> None:
    script = "import signal; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(1, flush=True); "
    with subprocess.Popen(
        [sys.executable, "-I", "-c", script + "signal.pause()"],
        start_new_session=True,
        stdout=subprocess.PIPE,
    ) as stubborn:  # closes its pipe and waits for it
        try:
            assert stubborn.stdout is not None
            assert stubborn.stdout.readline() == b"1\n"  # TERM is ignored from here on
            owner = {"pgid": stubborn.pid, "leader_start": gate.process_start(stubborn.pid)}
            assert gate.stop_group(owner, grace_s=1) is True
            assert stubborn.wait(timeout=30) == -signal.SIGKILL
            assert gate.stop_group(owner, grace_s=1) is False
        finally:
            stubborn.kill()


def test_old_run_directories_are_swept_and_nothing_else(tmp_path: Path) -> None:
    own = "L1-20261029T101500Z"
    old = "L1-20261028T101500Z"  # a day older than own: more than ROUTER_SWEEP_AGE_S
    assert gate.ROUTER_SWEEP_AGE_S < 24 * 3600
    young = "L1-20261029T090000Z"  # 75 minutes older: it may still be running
    for name in (own, old, young, "tape", "L1-20261399T000000Z", "other-20260101T000000Z"):
        (tmp_path / name).mkdir()
    (tmp_path / gate.ROUTER_LOCK_NAME).write_text("", encoding="utf-8")
    sleeper = _sleeper()
    try:
        alive = {"pgid": sleeper.pid, "leader_start": gate.process_start(sleeper.pid)}
        (tmp_path / "other-20260101T000000Z" / gate.ROUTER_OWNER).write_text(
            json.dumps(alive), encoding="utf-8"
        )
        assert gate.sweep_runs(tmp_path, own) == [old]
    finally:
        sleeper.kill()
        sleeper.wait()
    assert gate.sweep_runs(tmp_path, own) == ["other-20260101T000000Z"]  # its group has ended
    left = sorted(entry.name for entry in tmp_path.iterdir())
    assert left == sorted([gate.ROUTER_LOCK_NAME, own, young, "L1-20261399T000000Z", "tape"])


# --- the router side: the cached venv ----------------------------------------------------------
class _Builds:
    def __init__(self, code: int = 0) -> None:
        self.targets: list[Path] = []
        self.code = code

    def __call__(self, target: Path) -> tuple[int, str]:
        assert not target.exists(), "a half venv must be removed before a build"
        self.targets.append(target)
        (target / "bin").mkdir(parents=True)
        return self.code, "built" if self.code == 0 else "pip failed"


def test_the_venv_is_reused_only_while_its_marker_matches(tmp_path: Path) -> None:
    builds = _Builds()
    step = gate.ensure_venv(tmp_path, KEY, "3.14.8", builds)
    assert (step["exit"], step["reused"]) == (0, False)
    marker = tmp_path / KEY / gate.VENV_MARKER
    assert json.loads(marker.read_text("utf-8")) == gate.venv_marker(KEY, "3.14.8")
    assert not (tmp_path / KEY / f"{gate.VENV_MARKER}.tmp").exists()
    assert gate.ensure_venv(tmp_path, KEY, "3.14.8", builds)["reused"] is True
    assert len(builds.targets) == 1
    assert gate.ensure_venv(tmp_path, KEY, "3.14.9", builds)["reused"] is False  # new Python
    assert len(builds.targets) == 2


def test_a_cut_build_never_leaves_a_venv_in_use(tmp_path: Path) -> None:
    half = tmp_path / KEY / "lib"
    half.mkdir(parents=True)  # a build cut before its marker was published
    failing = _Builds(code=1)
    step = gate.ensure_venv(tmp_path, KEY, "3.14.8", failing)
    assert step["exit"] == 1
    assert not (tmp_path / KEY).exists()
    builds = _Builds()
    assert gate.ensure_venv(tmp_path, KEY, "3.14.8", builds)["reused"] is False
    assert builds.targets == [tmp_path / KEY]


def test_the_venv_is_built_as_the_runner_image_builds_its_venv() -> None:
    commands = gate.venv_build_commands(Path("/v"), Path("/w"))
    assert commands[0] == ["/usr/local/bin/python3.14", "-m", "venv", "/v"]
    installs = [c for c in commands if "install" in c]
    assert [c[-1] for c in installs] == ["/w/requirements.lock", "/w/requirements-dev.lock"]
    for command in installs:
        assert command[:4] == ["/v/bin/python", "-m", "pip", "install"]
        assert {"--isolated", "--no-cache-dir", "--no-deps", "--require-hashes"} <= set(command)
    assert commands[2] == commands[4] == ["/v/bin/python", "-m", "pip", "check"]
    dockerfile = (PROJECT_ROOT / "scripts" / "linux-runner.Dockerfile").read_text("utf-8")
    assert dockerfile.count("--no-deps --require-hashes") == len(installs)


# --- the router side: one job ------------------------------------------------------------------
def _unpacked(tmp_path: Path, job: RouterJob, run: str = RUN) -> tuple[Path, Path]:
    """A run directory as the start command leaves it: the pack and the runner's tree."""
    runs, venvs = tmp_path / "runs", tmp_path / "venvs"
    tree = tmp_path / f"tree-{run}"
    (tree / "src").mkdir(parents=True)
    for name in gate.IMAGE_LOCKS:
        (tree / name).write_text(name, encoding="utf-8")
    (tree / "src" / "x.py").write_text("X = 1\n", encoding="utf-8")
    names = [*gate.IMAGE_LOCKS, "src/x.py"]
    (runs / run).mkdir(parents=True)
    document = gate.job_document(LABEL, job, venv=gate.venv_key(tree))
    gate.write_pack(tree, names, runs / run / gate.ROUTER_PACK, document)
    with tarfile.open(runs / run / gate.ROUTER_PACK) as archive:
        archive.extractall(runs / run, filter="data")
    return runs, venvs


class _Child:
    """The router-part runs of one job: what each part's inner run reports."""

    def __init__(self, result: dict[str, Any] | None) -> None:
        self.calls: list[tuple[list[str], dict[str, str], Path, tuple[int, ...]]] = []
        self.result = result

    def __call__(
        self, argv: Sequence[str], environment: Mapping[str, str], cwd: Path, keep: Sequence[int]
    ) -> tuple[int, dict[str, Any] | None, str]:
        self.calls.append((list(argv), dict(environment), cwd, tuple(keep)))
        part = argv[-1]
        hypothesis = cwd / part / "work" / ".cache" / "hypothesis"
        assert not hypothesis.exists(), "a part starts from a fresh tree"
        hypothesis.mkdir(parents=True)  # what a leg leaves behind
        if self.result is None:
            return 3, None, f"{gate.JAIL_REFUSED}unshare: Operation not permitted"
        steps = {name.replace("{part}", part): step
                 for name, step in self.result["steps"].items()}  # fmt: skip
        return 0, {**self.result, "steps": steps}, ""


def _venv_build(target: Path, locks: Path, environment: Mapping[str, str]) -> tuple[int, str]:
    assert (locks / "requirements.lock").is_file()
    assert environment["HOME"].endswith("/home")
    (target / "bin").mkdir(parents=True)
    return 0, "built"


PART_RESULT = {
    "machine": "aarch64",
    "max_rss_kib": 7,
    "steps": {"jail": {"exit": 0}, "install": {"exit": 0}, "pytest-{part}": {"exit": 0}},
}


def test_a_router_job_runs_its_part_confined_in_a_fresh_tree_and_writes_its_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    job = RouterJob("pytest", "A", ("-k", "a and b"))
    runs, venvs = _unpacked(tmp_path, job)
    child = _Child(PART_RESULT)
    code = gate.router_inner_main(
        RUN, runs=runs, venvs=venvs, uid=os.getuid(), build=_venv_build, child=child
    )
    assert code == EXIT_GREEN
    result = json.loads((runs / RUN / gate.ROUTER_RESULT).read_text("utf-8"))
    assert result["complete"] is True
    assert list(result["steps"]) == ["snapshot", "venv", "tree-A", "jail-A", "install-A",
                                     "pytest-A"]  # fmt: skip
    assert (result["machine"], result["router"]["swept"]) == ("aarch64", [])
    assert result["steps"]["tree-A"]["files"] == 3
    argv, environment, cwd, keep = child.calls[0]
    assert argv == gate.router_part_argv(RUN, "A")
    assert environment == {"PATH": gate.ROUTER_SYSTEM_PATH, "HOME": str(runs / RUN / "home"),
                           "LANG": "C.UTF-8", "TMPDIR": str(runs / RUN / "tmp")}  # fmt: skip
    assert cwd == runs / RUN
    assert len(keep) == 1  # the lock: the part's inner run holds it too
    part = runs / RUN / "A"
    assert (part / "work" / "src" / "x.py").read_text("utf-8") == "X = 1\n"
    for name in gate.PART_DIRECTORIES:
        assert (part / name).is_dir()
    owner = json.loads((runs / RUN / gate.ROUTER_OWNER).read_text("utf-8"))
    assert owner == gate.owner_record()
    assert (runs / gate.ROUTER_LOCK_NAME).read_bytes() == b""  # released
    assert gate.find_result(capsys.readouterr().out) == result
    second = OTHER
    _unpacked(tmp_path, job, second)
    child = _Child(PART_RESULT)
    assert (
        gate.router_inner_main(
            second, runs=runs, venvs=venvs, uid=os.getuid(), build=_venv_build, child=child
        )
        == EXIT_GREEN
    )
    reused = json.loads((runs / second / gate.ROUTER_RESULT).read_text("utf-8"))
    assert reused["steps"]["venv"]["reused"] is True


def test_both_legs_run_one_after_the_other_each_in_its_own_fresh_tree(tmp_path: Path) -> None:
    runs, venvs = _unpacked(tmp_path, RouterJob("legs"))
    child = _Child(PART_RESULT)  # asserts that no leg sees what the other left
    code = gate.router_inner_main(
        RUN, runs=runs, venvs=venvs, uid=os.getuid(), build=_venv_build, child=child
    )
    assert code == EXIT_GREEN
    assert [call[0] for call in child.calls] == [gate.router_part_argv(RUN, leg) for leg in "AB"]
    result = json.loads((runs / RUN / gate.ROUTER_RESULT).read_text("utf-8"))
    assert list(result["steps"]) == [
        "snapshot", "venv", "tree-A", "jail-A", "install-A", "pytest-A",
        "tree-B", "jail-B", "install-B", "pytest-B",
    ]  # fmt: skip
    assert gate.router_leg_findings(result["steps"], gate.LEGS, floor=0) == [
        f"step pytest-{leg} wrote no pytest report (exit 0): its tests were not judged"
        for leg in "AB"
    ]


def test_a_router_job_with_a_wrong_snapshot_or_no_inner_result_is_incomplete(
    tmp_path: Path,
) -> None:
    job = RouterJob("legs")
    runs, venvs = _unpacked(tmp_path, job)
    (runs / RUN / "work" / "extra.py").write_text("x\n", encoding="utf-8")
    child = _Child(None)
    code = gate.router_inner_main(
        RUN, runs=runs, venvs=venvs, uid=os.getuid(), build=_venv_build, child=child
    )
    assert code == EXIT_INFRA
    assert child.calls == []
    result = json.loads((runs / RUN / gate.ROUTER_RESULT).read_text("utf-8"))
    assert (result["complete"], result["steps"]["snapshot"]["exit"]) == (False, 1)
    (runs / RUN / "work" / "extra.py").unlink()
    code = gate.router_inner_main(
        RUN, runs=runs, venvs=venvs, uid=os.getuid(), build=_venv_build, child=child
    )
    assert code == EXIT_INFRA
    result = json.loads((runs / RUN / gate.ROUTER_RESULT).read_text("utf-8"))
    assert result["complete"] is False
    for leg in gate.LEGS:  # no part runs without its jail: no result, never an unconfined run
        assert result["steps"][f"inner-{leg}"] == {
            "exit": 3, "tail": f"{gate.JAIL_REFUSED}unshare: Operation not permitted",
        }  # fmt: skip


def test_a_second_router_job_is_refused_while_one_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    job = RouterJob("arm64")
    runs, venvs = _unpacked(tmp_path, job)
    holder = RouterLock.acquire(runs, OTHER)
    try:
        child = _Child(None)
        code = gate.router_inner_main(
            RUN, runs=runs, venvs=venvs, uid=os.getuid(), build=_venv_build, child=child
        )
    finally:
        holder.release()
    assert code == ROUTER_BUSY_EXIT
    assert child.calls == []
    assert f'{BUSY_MARKER}{{"run": "{OTHER}"' in capsys.readouterr().out


def test_the_router_side_refuses_any_uid_but_its_own(tmp_path: Path) -> None:
    runs, venvs = _unpacked(tmp_path, RouterJob("legs"))
    code = gate.router_inner_main(RUN, runs=runs, venvs=venvs, uid=os.getuid() + 1)
    assert code == EXIT_INFRA
    assert not (runs / gate.ROUTER_LOCK_NAME).exists()


# --- the laptop side with a fake ssh/scp runner -------------------------------------------------
def _result(steps: Mapping[str, Any], *, machine: str = "aarch64") -> dict[str, Any]:
    setup = {"snapshot": {"exit": 0}, "venv": {"exit": 0}}
    side = {"run": RUN, "stale_lock": "", "swept": []}  # what router-inner reports of itself
    return {"machine": machine, "complete": True, "steps": {**setup, **steps}, "router": side}


def _leg(leg: str, report: object, code: int = 0) -> dict[str, Any]:
    setup = {f"{step}-{leg}": {"exit": 0} for step in gate.PART_SETUP}
    return {**setup, f"pytest-{leg}": {"exit": code, "report": report}}


class _FakeRouter:
    """Answers the ssh and scp calls of one router run as the router would."""

    def __init__(
        self,
        result: dict[str, Any] | None,
        *,
        upload: int = 0,
        start: int = 0,
        fetch: bool = True,
        busy: bool = False,
        named: str = RUN,
        interrupt: bool = False,
    ) -> None:
        self.result, self.upload, self.start, self.fetch, self.busy = (
            result, upload, start, fetch, busy,
        )  # fmt: skip
        self.named, self.interrupt = named, interrupt
        self.calls: list[list[str]] = []
        self.kinds: list[str] = []
        self.job: dict[str, Any] = {}
        self.members: list[str] = []

    def __call__(
        self, argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
    ) -> tuple[int, str]:
        argv = list(argv)
        self.calls.append(argv)
        assert timeout_s > 0
        if argv[0] == "scp" and argv[-2].startswith("./"):
            self.kinds.append("upload")
            with tarfile.open(cwd / argv[-2]) as archive:
                self.members = archive.getnames()
                reader = archive.extractfile(gate.ROUTER_JOB)
                assert reader is not None
                self.job = json.loads(reader.read())
            return self.upload, ""
        if argv[0] == "scp":
            self.kinds.append("fetch")
            if not self.fetch or self.result is None:
                return 1, "no such file"
            (cwd / argv[-1]).write_text(json.dumps(self.result), encoding="utf-8")
            return 0, ""
        command = argv[-1]
        if command.startswith("umask"):
            self.kinds.append("mkrun")
            return 0, f"{self.named}\n{HOST_KEY_NOTICE}\n"
        if "router-clean" in command:
            self.kinds.append("clean")
            return 0, ""
        self.kinds.append("start")
        if self.interrupt:
            raise KeyboardInterrupt  # Ctrl-C on the laptop while the run goes on on the router
        assert log is not None
        if self.busy:
            output = BUSY_MARKER + json.dumps({"run": OTHER, "pid": 7}) + "\n"
            code = ROUTER_BUSY_EXIT
        else:
            output = "....\n" + (RESULT_MARKER + json.dumps(self.result) if self.result else "")
            code = self.start
        log.write_text(output, encoding="utf-8")
        return code, output


@pytest.fixture
def laptop(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A tree with the two locks, a tracked secret and the log root, all under tmp_path."""
    root = tmp_path / "tree"
    (root / "secrets").mkdir(parents=True)
    for name in gate.IMAGE_LOCKS:
        (root / name).write_text(name, encoding="utf-8")
    (root / ".env").write_text("KEY=x\n", encoding="utf-8")
    (root / "secrets" / "k.txt").write_text("x\n", encoding="utf-8")
    tracked = [*gate.IMAGE_LOCKS, ".env", "secrets/k.txt"]
    monkeypatch.setattr(gate, "ROOT", root)
    monkeypatch.setattr(gate, "LOG_ROOT", tmp_path / "logs")
    monkeypatch.setattr(gate, "snapshot_files", lambda _root: tracked)

    def no_container(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("a router run never starts a container")

    monkeypatch.setattr(gate, "_docker", no_container)
    monkeypatch.setattr(gate, "run_container", no_container)
    return tmp_path / "logs" / LABEL / "run-0001"


def _main(argv: list[str], fake: _FakeRouter, monkeypatch: pytest.MonkeyPatch) -> int:
    link = RouterLink(TARGET, "ssh", "scp", fake)
    monkeypatch.setattr(RouterLink, "default", classmethod(lambda _cls: link))
    return gate.main(argv)


def test_a_router_leg_runs_in_order_and_removes_its_directory(
    laptop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = _FakeRouter(_result(_leg("A", PASSING)))
    argv = ["router-pytest", "--leg", "A", "--label", LABEL, "--", "-k", "a and b"]
    assert _main(argv, fake, monkeypatch) == EXIT_GREEN
    assert fake.kinds == ["mkrun", "upload", "start", "fetch", "clean"]
    assert fake.calls[-1][-1] == gate.clean_command(RUN)
    assert fake.job["mode"] == "pytest"
    assert (fake.job["leg"], fake.job["args"], fake.job["files"]) == ("A", ["-k", "a and b"], 2)
    assert sorted(fake.members) == ["job.json", "work", "work/requirements-dev.lock",
                                    "work/requirements.lock"]  # fmt: skip
    assert not any("a and b" in " ".join(call) for call in fake.calls)  # never on a command line
    assert (
        capsys.readouterr()
        .out.strip()
        .splitlines()[-1]
        .startswith(f"GREEN {LABEL}: router pytest-A: strict checks passed")
    )
    summary = json.loads((laptop / "summary.json").read_text("utf-8"))
    assert summary["router"] == {"host": TARGET.host, "run": f"/data/test-runs/{RUN}",
                                 "removed": True, "stale_lock": "", "swept": []}  # fmt: skip
    assert (summary["verdict"], summary["machine"]) == ("GREEN", "aarch64")
    assert summary["pack"]["refused"] == {"secret directory": 1, "secret name": 1}
    assert (laptop / "router-pytest-A.log").is_file()


@pytest.mark.parametrize(
    ("fake", "kinds"),
    [
        (_FakeRouter(None, upload=1), ["mkrun", "upload", "clean"]),
        (_FakeRouter(None, start=1, fetch=False), ["mkrun", "upload", "start", "fetch", "clean"]),
        (_FakeRouter(None, busy=True), ["mkrun", "upload", "start", "clean"]),
    ],
)
def test_the_run_directory_is_removed_when_the_run_fails(
    laptop: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake: _FakeRouter,
    kinds: list[str],
) -> None:
    del laptop
    assert _main(["router-gate", "--label", LABEL], fake, monkeypatch) == EXIT_INFRA
    assert fake.kinds == kinds
    assert fake.calls[-1][-1] == gate.clean_command(RUN)
    if fake.busy:
        assert f"the router is busy: run {OTHER} holds" in capsys.readouterr().out


def test_an_incomplete_router_result_is_an_infrastructure_failure(
    laptop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    result = {"complete": False, "steps": {"snapshot": {"exit": 0},
                                           "venv": {"exit": 1, "tail": "pip failed"}}}  # fmt: skip
    assert _main(["router-gate", "--label", LABEL], _FakeRouter(result), monkeypatch) == EXIT_INFRA
    assert "step venv failed with exit 1: pip failed" in capsys.readouterr().out
    assert json.loads((laptop / "summary.json").read_text("utf-8"))["verdict"] == "INFRA"


@pytest.mark.parametrize(
    ("argv", "steps", "needle"),
    [
        (["router-pytest", "--leg", "B"], _leg("B", PASSING),
         f"passed 3 tests, fewer than {PASSED_FLOOR}"),
        (["router-pytest", "--leg", "B", "--", "tests/x.py"],
         _leg("B", {**PASSING, "outcomes": {"passed": 3, "skipped": 1}, "skips": {"why": 1}}),
         "skip 'why' in leg B: 1 unapproved skips"),
        (["router-pytest", "--leg", "A", "--", "tests/x.py"],
         _leg("A", {**PASSING, "exit_status": 1,
                    "failures": [{"id": "t.py::x", "kind": "failed", "lines": ["E x"]}]}, 1),
         "new pytest failed in leg A: t.py::x"),
        (["router-gate"], _leg("A", FULL), "step pytest-B did not run"),
        (["router-gate"], {**_leg("A", FULL), **_leg("B", {**FULL, "exit_status": 0}, 0),
                           "install-B": {"exit": 1}}, "step install-B failed with exit 1"),
        (["router-gate"], {**_leg("A", FULL), **_leg("B", FULL),
                           "jail-A": {"exit": 1, "tail": "/data is writable"}},
         "step jail-A failed with exit 1: /data is writable"),
    ],
)  # fmt: skip
def test_a_router_run_is_judged_by_the_strict_rules_of_the_gate(
    laptop: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    steps: dict[str, Any],
    needle: str,
) -> None:
    fake = _FakeRouter(_result(steps))
    assert _main([*argv[:1], "--label", LABEL, *argv[1:]], fake, monkeypatch) == EXIT_RED
    output = capsys.readouterr().out
    assert needle in output
    assert output.strip().splitlines()[-1].startswith(f"RED {LABEL}: router")
    assert json.loads((laptop / "summary.json").read_text("utf-8"))["verdict"] == "RED"
    assert fake.kinds[-1] == "clean"


def test_both_complete_legs_on_the_router_are_green_only_on_aarch64(
    laptop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    steps = {**_leg("A", FULL), **_leg("B", FULL)}
    fake = _FakeRouter(_result(steps))
    assert _main(["router-gate", "--label", LABEL], fake, monkeypatch) == EXIT_GREEN
    assert fake.job["mode"] == "legs"
    observed = json.loads((laptop / "observed-results.json").read_text("utf-8"))
    assert observed["skips"] == {"A": {}, "B": {}}
    capsys.readouterr()
    fake = _FakeRouter(_result(steps, machine="x86_64"))
    assert _main(["router-gate", "--label", LABEL], fake, monkeypatch) == EXIT_RED
    assert "it did not run on the router" in capsys.readouterr().out


# --- no emulated arm64 path remains -------------------------------------------------------------
def test_no_emulated_arm64_path_remains(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    source = (PROJECT_ROOT / "scripts" / "linux_gate.py").read_text(encoding="utf-8")
    assert "linux/arm64" not in source
    assert "trader-linux-test-arm64" not in source
    assert set(gate.IMAGE_REPOSITORIES) == set(gate.PIP_COMPILE) == {"amd64"}
    with pytest.raises(UsageError):
        gate.ensure_image("arm64")
    with pytest.raises(UsageError):
        gate.build_args("arm64", "t:1", "k", tmp_path)
    with pytest.raises(UsageError):
        gate.create_args(ContainerSpec("img", ("true",), platform="linux/" + "arm64"), "n")
    with pytest.raises(SystemExit):
        gate.main(["image", "--arch", "arm64"])

    def no_docker(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("lock must not start a container")

    monkeypatch.setattr(gate, "_docker", no_docker)
    monkeypatch.setattr(gate, "acquire_slot", no_docker)
    assert gate.main(["lock", "--uploaded-prior-to", "2026-10-01T00:00:00Z"]) == EXIT_USAGE


def test_ctrl_c_on_the_laptop_still_stops_and_removes_the_run(
    laptop: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del laptop
    fake = _FakeRouter(None, interrupt=True)
    with pytest.raises(KeyboardInterrupt):
        _main(["router-gate", "--label", LABEL], fake, monkeypatch)
    assert fake.kinds == ["mkrun", "upload", "start", "clean"]
    assert fake.calls[-1][-1] == gate.clean_command(RUN)


def test_a_run_whose_name_never_came_back_is_left_to_the_sweep(
    laptop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    del laptop
    fake = _FakeRouter(None, named="garbage")
    assert _main(["router-gate", "--label", LABEL], fake, monkeypatch) == EXIT_INFRA
    assert fake.kinds == ["mkrun"]
    assert "a later run removes what is left" in capsys.readouterr().out


def test_the_spot_check_on_the_router_needs_its_confined_part() -> None:
    names = ("snapshot", "venv", "tree-spot", "jail-spot", "install-spot", *gate.SPOT_STEPS)
    steps: dict[str, dict[str, object]] = {name: {"exit": 0} for name in names}
    steps["pytest-spot"] = {"exit": 0, "report": PASSING}
    result = {"machine": "aarch64", "steps": steps}
    assert gate.router_findings(RouterJob("arm64"), result) == []
    del steps["jail-spot"]
    assert "step jail-spot did not run" in gate.router_findings(RouterJob("arm64"), result)


# --- the jail of a part -------------------------------------------------------------------------
# The router's mounts (read 2026-10-29), a /tmp mount the jail covers and a read-only mount whose
# name has a space.
ROUTER_MOUNTS = (
    "100 90 0:50 / / rw,nodev,relatime - overlay overlay rw,lowerdir=0:1",
    "101 100 0:51 / /dev rw,nosuid,relatime - tmpfs tmpfs rw,size=65536k",
    "102 101 0:52 / /dev/shm rw,nosuid,nodev,relatime - tmpfs shm rw",
    "103 101 0:53 / /dev/pts rw,nosuid,noexec,relatime - devpts devpts rw",
    "104 100 259:1 /home /home/trader rw,nosuid,nodev,relatime - ext4 /dev/nvme0n1 rw",
    "105 100 259:1 /data /data rw,nosuid,nodev,relatime - ext4 /dev/nvme0n1 rw",
    "106 100 259:1 /keys /etc/ssh/keys rw,nosuid,nodev,relatime - ext4 /dev/nvme0n1 rw",
    "107 100 0:54 / /proc rw,nosuid,nodev,noexec,relatime - proc proc rw",
    "108 100 0:55 / /sys rw,nosuid,nodev,noexec,relatime - sysfs sysfs rw",
    "109 108 0:56 / /sys/fs/cgroup rw,nosuid,nodev,noexec,relatime - cgroup2 cgroup2 rw",
    "110 100 0:57 / /mnt/with\\040space ro,relatime - tmpfs tmpfs ro",
    "111 100 0:58 / /tmp rw,nosuid,nodev,relatime - tmpfs tmpfs rw",
)  # fmt: skip
ROUTER_MOUNTINFO = "\n".join(ROUTER_MOUNTS)


def test_the_jail_makes_every_mount_read_only_but_the_parts_own() -> None:
    part, venv = f"/data/test-runs/{RUN}/A", f"/data/test-venv/{KEY}"
    private = {gate.TMP_MOUNT: f"{part}/{TMP}"}
    plan = gate.jail_plan(ROUTER_MOUNTINFO, part, venv, private, gate.JAIL_TMPFS)
    readonly = gate.MS_REMOUNT | gate.MS_BIND | gate.MS_RDONLY
    locked = gate.MS_NOSUID | gate.MS_NODEV
    assert plan == [
        gate.MountStep("", "/", gate.MS_REC | gate.MS_PRIVATE),
        gate.MountStep(part, part, gate.MS_BIND),
        gate.MountStep(venv, venv, gate.MS_BIND),
        gate.MountStep(f"{part}/{TMP}", gate.TMP_MOUNT, gate.MS_BIND),
        gate.MountStep(
            "tmpfs", SHM, gate.MS_NOSUID | gate.MS_NODEV, "tmpfs", "size=65536k,mode=1777"
        ),  # a tmpfs: tests judge /dev/shm by its type
        gate.MountStep("", "/", readonly | gate.MS_NODEV),
        gate.MountStep("", "/home/trader", readonly | locked),
        gate.MountStep("", "/data", readonly | locked),
        gate.MountStep("", "/etc/ssh/keys", readonly | locked),
    ]
    assert gate.parse_mounts(ROUTER_MOUNTINFO)[-2] == ("/mnt/with space",
                                                       frozenset({"ro", "relatime"}))  # fmt: skip
    with pytest.raises(ValueError, match="no mount point"):
        gate.parse_mounts("1 2 3")


JAIL_CHECK = """
import json, os, socket, sys
part, venv, tmp, parent = sys.argv[1:5]
names = sorted(name for _index, name in socket.if_nameindex())
print(json.dumps({"root": os.access("/", os.W_OK), "parent": os.access(parent, os.W_OK),
                  "part": os.access(part, os.W_OK), "venv": os.access(venv, os.W_OK),
                  "tmp": os.path.samefile("/tmp", tmp), "names": names}))
"""
ENTER_JAIL = """
import os, sys
from pathlib import Path
from scripts import linux_gate as gate
part, venv, tmp, parent, check = sys.argv[1:6]
plan = gate.jail_plan(Path("/proc/self/mountinfo").read_text("utf-8"), part, venv, {"/tmp": tmp})
try:
    gate.enter_jail(plan)
except OSError as exc:
    print(gate.JAIL_REFUSED + str(exc), flush=True)
    raise SystemExit(3) from None
os.execv(sys.executable, [sys.executable, "-I", check, part, venv, tmp, parent])
"""


def test_the_jail_either_confines_or_refuses_and_never_runs_unconfined(tmp_path: Path) -> None:
    """On the router the jail holds (this test then checks it from inside, as a test process
    sees it); where namespaces or mounts are not allowed (a Docker leg) it refuses and the
    command never runs."""
    part, venv, tmp = tmp_path / "part", tmp_path / "venv", tmp_path / "part" / "tmp"
    tmp.mkdir(parents=True)
    venv.mkdir()
    check = tmp_path / "check.py"
    check.write_text(JAIL_CHECK, encoding="utf-8")
    done = subprocess.run(  # not isolated: it imports scripts.linux_gate from the project root
        [sys.executable, "-c", ENTER_JAIL, str(part), str(venv), str(tmp), str(tmp_path),
         str(check)],
        cwd=PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120,
        check=False,
    )  # fmt: skip
    if done.returncode == 3:
        assert done.stdout.startswith(gate.JAIL_REFUSED), done.stdout + done.stderr
        return
    assert done.returncode == 0, done.stdout + done.stderr
    seen = json.loads(done.stdout)
    assert seen == {"root": False, "parent": False, "part": True, "venv": True, "tmp": True,
                    "names": ["lo"]}  # fmt: skip


def test_the_jail_check_names_every_hole(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = gate.InnerPaths(
        tmp_path, str(tmp_path), str(tmp_path), "python", str(tmp_path), "", tmp=str(tmp_path)
    )
    tape = tmp_path / "tape"
    tape.mkdir()
    monkeypatch.setattr(gate, "ROUTER_PROTECTED", (str(tape),))
    monkeypatch.setattr(socket, "if_nameindex", lambda: [(1, "lo"), (2, "eth0")])
    problems = gate.jail_problems(paths)
    assert f"{tape} is writable" in problems
    assert f"{gate.TMP_MOUNT} is not the part's own {tmp_path}" in problems
    assert "network interfaces ['eth0', 'lo']: only lo may exist" in problems
    missing = replace(paths, home=str(tmp_path / "missing"))
    assert f"{tmp_path / 'missing'} is not writable" in gate.jail_problems(missing)


def test_the_result_of_a_router_run_normalises_its_run_directory_in_fingerprints() -> None:
    line = f"E   FileNotFoundError: /data/test-runs/{RUN}/scratch/basetemp/x"
    assert gate.failure_lines(line) == ["E   FileNotFoundError: <tmp>"]
