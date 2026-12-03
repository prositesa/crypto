"""The router target of the Linux gate (scripts/linux_gate.py; user decision of 2026-10-29,
readme-answers "Tests on the router itself, never emulated").

Nothing here reaches the router: the ssh/scp runner is a fake that records every argument list
and answers as the router's test container would, and the router side (the lock, the cached venv,
the job) runs on the test's own tmp directories with an injected venv builder, inner run, target
check and drop to the test uid (the tests already run as it; on the router router-inner starts as
root). These tests check the argument lists, the target (the test container trader-test with a
root login, never the product container), the refusal of labels and run names, the cleanup on
success and on failure, the lock (refusal and stale break), the venv reuse and rebuild, the UID
broker of each part (as in a Docker leg), the strict judging of the reports and that no emulated
arm64 path remains.
"""

import ast
import gzip
import hashlib
import importlib.util
import io
import itertools
import json
import os
import py_compile
import re
import select
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tarfile
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, cast

import pytest
from scripts import linux_core_trade_control, sync_state
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control
from scripts import linux_uid_peer_fixture as fixture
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
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.scaffold.test_linux_si9_root_control import derivative_fixture
from tests.unit.scaffold.test_portal_bundle_packaging import expected, wheel
from tests.unit.scaffold.test_portal_bundle_packaging import (
    held_source as held_source,  # noqa: PLC0414 -- Actual held frontend/source fixture registration.
)

LABEL = "L1"
RUN = "L1-20261029T101500Z"
OTHER = "other-20261029T090000Z"
KEY = "c" * 64
TARGET = RouterTarget("root@172.31.0.3", 22, "")
# The closed target selector, literally: each value one fixed root login and its own host name.
TARGETS = {
    "test": TARGET,
    "test2": RouterTarget("root@172.31.0.4", 22, "", "test2"),
    "test3": RouterTarget("root@172.31.0.5", 22, "", "test3"),
}
HOSTNAMES = {"test": "trader-test", "test2": "trader-test2", "test3": "trader-test3"}
TMP = "tmp"
HOST_KEY_NOTICE = "Warning: Permanently added '172.31.0.3' (ED25519) to the list of known hosts."
TEST_CONTAINER = f"{gate.TARGET_MARKER}trader-test 0\n"  # its host name, a root login
NOT_TEST = "not 'trader-test'"  # what a target with another host name is told
REFUSED = "ssh: connect to host: Connection refused"
NOT_ROOT = "it logged in as uid"  # what a target without a root login is told
BY_KEY = (
    ": the runner logs in as root to the TEST-ONLY image trader-test 0.1.3 "
    "(scripts/router_test_image.py), whose sshd lets root in by key"
)
PASSING = {"exit_status": 0, "outcomes": {"passed": 3}, "failures": [], "skips": {}}
FULL = {**PASSING, "outcomes": {"passed": PASSED_FLOOR}}
ROUTER_MARK = "LINUX_GATE_TARGET"  # the one marker of a router run (gate.ROUTER_TARGET_VARIABLE)
LATENCY = (
    "tests/safebox/gate/test_si5c_system.py::test_the_gate_adds_at_most_5_ms_p99_and_6_ms_p999"
)


def _pairs(args: Sequence[str]) -> set[tuple[str, str]]:
    return set(itertools.pairwise(args))


def _test_container(expected: str) -> list[str]:
    """The router side's target check on the test container trader-test (the default target's):
    nothing to refuse while the job names that target."""
    return gate.target_problems("trader-test", [], expected=expected)


def _container(hostname: str) -> Any:
    """The router side's target check on a machine whose host name is ``hostname``."""

    def check(expected: str) -> list[str]:
        return gate.target_problems(hostname, [], expected=expected)

    return check


# --- argument lists and remote commands ---------------------------------------------------------
def test_ssh_and_scp_end_their_options_before_the_host_and_use_the_batch_options() -> None:
    command = gate.clean_command(RUN)
    ssh = gate.ssh_argv(TARGET, "ssh.exe", command)
    assert ssh[0] == "ssh.exe"
    assert ssh[-3:] == ["--", "root@172.31.0.3", command]
    assert {("-p", "22"), ("-o", "BatchMode=yes"), ("-o", "ConnectTimeout=8")} <= _pairs(ssh)
    assert "-i" not in ssh  # the Windows ssh-agent holds the key
    keyed = gate.ssh_argv(RouterTarget("root@172.31.0.3", 22, "/home/k"), "ssh", "true")
    assert keyed[1:5] == ["-i", "/home/k", "-p", "22"]
    destination = f"root@172.31.0.3:/data/test-runs/{RUN}/router-pack.tar.gz"
    scp = gate.scp_argv(TARGET, "scp.exe", "./router-pack.tar.gz", destination)
    assert scp[0] == "scp.exe"
    assert ("-P", "22") in _pairs(scp)
    assert scp[-3:] == ["--", "./router-pack.tar.gz", destination]


def test_every_remote_command_is_built_from_the_validated_name_and_fixed_paths() -> None:
    assert gate.mkrun_command(LABEL) == (
        "exec setpriv --reuid=1000 --regid=1000 --clear-groups -- sh -c 'umask 077 && mkdir -p "
        "/data/test-runs && stamp=$(date -u +%Y%m%dT%H%M%SZ) && mkdir /data/test-runs/L1-$stamp "
        '&& printf "%s\\n" L1-$stamp\''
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
        lambda name: gate.router_child_argv(name, KEY, RouterJob("pytest", "A"), "A"),
    ):
        with pytest.raises(UsageError):
            build(run)


def test_the_inner_run_of_a_part_uses_its_own_directory_and_the_cached_venv() -> None:
    paths = gate.router_paths(RUN, KEY, "A")
    base = f"/data/test-runs/{RUN}/A"
    assert (paths.work, paths.scratch, paths.home, paths.tmp) == (
        f"{base}/work", "/data/s/A", "/data/s/A/home", f"/data/s/A/{TMP}",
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
    leg = gate.leg_command("r.json", [], python=paths.python, scratch=paths.scratch)
    assert leg[:3] == [paths.python, "-m", "pytest"]
    assert "--basetemp=/data/s/A/basetemp" in leg
    assert gate.install_command(paths)[-2:] == ("-e", paths.work)
    for leg_name, extra in gate.LEG_ENVIRONMENTS.items():  # A and B differ as the Docker legs do
        environment = gate.child_environment(extra, paths=paths)
        assert environment == {"PATH": paths.path, "HOME": paths.home, "TMPDIR": paths.tmp,
                               ROUTER_MARK: "trader-test", **extra}, leg_name  # fmt: skip
    assert "TMPDIR" not in gate.child_environment({})  # the Docker legs keep their own /tmp


def test_a_router_leg_prints_short_tracebacks_without_argument_reprs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NATIVE-PATH-77cd0022-B (2026-11-21): a failed native test made pytest's long traceback
    render its arguments' reprs over the runtime object graph past the 2-minute timeout, and
    trader-test stopped answering ssh. The command a router part really runs (``_InnerRun.pytest``
    on the part's paths) carries exactly one --tb, and it is --tb=short."""
    commands: list[tuple[list[str], str]] = []

    def fake_run(command: Sequence[str], **kwargs: Any) -> SimpleNamespace:
        commands.append((list(command), str(kwargs["cwd"])))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    for part in ("A", "B"):
        paths = gate.router_paths(RUN, KEY, part)
        run = gate._InnerRun.__new__(gate._InnerRun)
        watch = SimpleNamespace(now_ns=lambda: 0, seconds_since=lambda _start: 0.0)
        vars(run).update(paths=paths, source=paths.source, watch=watch, steps={})
        run.pytest(part, ["tests/x.py"])
        command, cwd = commands.pop()
        assert (command[:3], cwd) == ([paths.python, "-m", "pytest"], paths.work)
        assert [arg for arg in command if arg.startswith("--tb")] == ["--tb=short"]
        assert command[-1] == "tests/x.py"
        assert run.steps[f"pytest-{part}"]["exit"] == 0
    assert commands == []


def _basetemp(paths: gate.InnerPaths) -> str:
    leg = gate.leg_command("r.json", [], python=paths.python, scratch=paths.scratch)
    (option,) = [arg for arg in leg if arg.startswith("--basetemp=")]
    return option.removeprefix("--basetemp=")


def test_a_socket_in_a_tests_tmp_path_fits_sun_path_on_the_router_as_in_a_docker_leg() -> None:
    """unix(7): sun_path holds 108 bytes, its NUL included. Under the run directory, whose name
    holds the label, the first run as root (pr69-uid-smoke) failed 13 tests with "AF_UNIX path
    too long" for that alone; a part's basetemp, HOME and TMPDIR are now short, the same for
    every label and at most a few bytes longer than the Docker leg's, in /data/s on the local
    disk (/scratch lies on the container's overlay layer, where the store refuses every database:
    VOLUME_NOT_LOCAL_DISK)."""
    sun_path = 108
    inside = "test_actual_unix_framing_and_a0/frame.sock"  # tmp_path: 30 name characters, counter
    old = f"/data/test-runs/pr69-uid-smoke-20261030T235642Z/B/scratch/basetemp/{inside}"
    assert len(old.encode("ascii")) >= sun_path  # what failed
    docker = _basetemp(gate.CONTAINER_PATHS)
    assert docker == "/scratch/basetemp"
    longest = f"{'x' * 64}-20261031T000000Z"  # the longest label a run can have
    for part in gate.ROUTER_PARTS:
        paths = gate.router_paths(longest, KEY, part)
        short = gate.router_paths(RUN, KEY, part)
        assert (paths.scratch, paths.home, paths.tmp) == (short.scratch, short.home, short.tmp)
        assert paths.scratch == f"{gate.ROUTER_PRIVATE}/{part}" == f"/data/s/{part}"
        for path in (paths.scratch, paths.home, paths.tmp, _basetemp(paths)):
            assert path.startswith("/data/s/")  # the local disk, never the overlay's /scratch
            assert not path.startswith(f"{gate.ROUTER_SCRATCH}/")
            assert not any(path.startswith(f"{data}/") for data in gate.ROUTER_PROTECTED)
        assert len(_basetemp(paths)) - len(docker) <= len(f"/{gate.SPOT_PART}")
        assert len(f"{_basetemp(paths)}/{inside}".encode("ascii")) < sun_path
        assert len(paths.tmp) < len(f"{_basetemp(paths)}")  # tempfile's sockets fit as well
        assert paths.work.startswith(f"/data/test-runs/{longest}/{part}/")  # the tree stays


def test_the_parts_of_a_job_are_the_legs_or_the_spot_check() -> None:
    """router-gate (LEGENDARY-HOME-ROUTER-20261120): leg A runs exactly ``LEG_A_TESTS``, leg B the
    FULL suite (no argument at all), each judged with its own floor."""
    assert RouterJob("legs").parts() == [("A", RouterJob("pytest", "A", gate.LEG_A_TESTS)),
                                         ("B", RouterJob("pytest", "B"))]  # fmt: skip
    assert dict(RouterJob("legs").floors) == {"A": gate.LEG_A_PASSED_FLOOR, "B": PASSED_FLOOR}
    assert dict(RouterJob("pytest", "A").floors) == {"A": PASSED_FLOOR}
    assert dict(RouterJob("pytest", "B", ("tests/x.py",)).floors) == {"B": 1}
    assert dict(RouterJob("arm64").floors) == {}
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
        ("-rP", "tests/x.py::test_a"),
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
        ("-rA",), ("-r", "P"),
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


def test_the_target_is_the_test_container_never_the_manifests_product_host(
    tmp_path: Path,
) -> None:
    assert gate.router_target(tmp_path / "none.json") == TARGET
    assert RouterTarget().host == gate.ROUTER_TEST_HOST == "root@172.31.0.3"
    manifest = tmp_path / "manifest.json"
    product = {"format": 1, "host": "trader@172.31.0.2", "port": 2200, "identity": "~/.ssh/k"}
    manifest.write_text(json.dumps(product), encoding="utf-8")
    keyed = RouterTarget("root@172.31.0.3", 22, str(tmp_path / ".ssh" / "k"))
    assert gate.router_target(manifest, home=tmp_path) == keyed  # host and port: the product's
    manifest.write_text(
        json.dumps({**product, "test_host": "root@172.31.0.3", "test_port": 22}), encoding="utf-8"
    )
    assert gate.router_target(manifest, home=tmp_path) == keyed  # an exact default assertion
    manifest.write_text(
        json.dumps({**product, "test_host": "trader@10.0.0.9", "test_port": 2222}), encoding="utf-8"
    )
    with pytest.raises(gate.InfraError, match="only the fixed default"):
        gate.router_target(manifest, home=tmp_path)  # never an override


@pytest.mark.parametrize(
    "bad",
    [{"test_host": "-oProxyCommand=x"}, {"test_host": "a b"}, {"test_host": 7},
     {"test_port": 0}, {"test_port": "22"}, {"test_port": True}, {"identity": 3}],
)  # fmt: skip
def test_an_invalid_router_manifest_is_refused(tmp_path: Path, bad: dict[str, object]) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"format": 1, **bad}), encoding="utf-8")
    with pytest.raises(gate.InfraError):
        gate.router_target(manifest)


def test_the_target_check_is_a_fixed_command_that_creates_nothing() -> None:
    command = gate.target_command()
    assert command == (
        "printf '%s%s %s' 'LINUX-GATE-TARGET ' \"$(uname -n)\" \"$(id -u)\"; for p in /data/tape "
        "/data/archive "
        '/data/recorder /data/ollama /data/selftest; do if [ -e "$p" ] || [ -L "$p" ]; then '
        "printf ' %s' \"$p\"; fi; done; printf '\\n'"
    )
    for word in ("mkdir", "rm ", ">", "touch", "tee"):
        assert word not in command


@pytest.mark.parametrize(
    ("code", "output", "problems"),
    [
        (0, TEST_CONTAINER, []),
        (0, f"{HOST_KEY_NOTICE}\n{TEST_CONTAINER}", []),
        (0, f"{gate.TARGET_MARKER}trader-vps 0\n", [f"its host name is 'trader-vps', {NOT_TEST}"]),
        (0, f"{gate.TARGET_MARKER}trader-test 0 /data/tape /data/recorder\n",
         ["/data/tape exists there (product data)", "/data/recorder exists there (product data)"]),
        (0, f"{gate.TARGET_MARKER}trader-test 1000\n", [f"{NOT_ROOT} 1000, not root{BY_KEY}"]),
        (0, f"{gate.TARGET_MARKER}trader-test\n", [f"{NOT_ROOT} ?, not root{BY_KEY}"]),
        (0, f"{gate.TARGET_MARKER}\n",
         [f"its host name is '', {NOT_TEST}", f"{NOT_ROOT} ?, not root{BY_KEY}"]),
        (0, "trader-test\n", ["it did not answer the target check (exit 0): trader-test"]),
        (255, f"{TEST_CONTAINER}{REFUSED}\n",
         [f"it did not answer the target check (exit 255): {TEST_CONTAINER}{REFUSED}"]),
    ],
)  # fmt: skip
def test_only_the_test_container_without_product_data_is_a_target(
    code: int, output: str, problems: list[str]
) -> None:
    assert gate.target_answer_problems(code, output) == problems


def _literal_target_process_witness() -> dict[str, Any]:
    """Schema DATA only: literal Root rows are never native-profile evidence."""
    rows = [
        {
            "pid": 17,
            "ppid": 1,
            "pgid": 17,
            "session": 17,
            "start_ticks": 2,
            "uid": [0, 0, 0, 0],
            "gid": [0, 0, 0, 0],
        },
        {
            "pid": 1,
            "ppid": 0,
            "pgid": 1,
            "session": 1,
            "start_ticks": 1,
            "uid": [0, 0, 0, 0],
            "gid": [0, 0, 0, 0],
        },
    ]
    return {
        "format": "linux-gate.target-process-witness.v1",
        "state": "OBSERVED_COMPLETE_ANCESTRY_RECHECKED",
        "boot_id": "00000000-0000-0000-0000-000000000000",
        "self_pid": 17,
        "read_mono_ns": 1,
        "namespaces": {name: {"dev": 4, "ino": 1} for name in ("mnt", "pid", "user")},
        "ancestry": rows,
    }


def _target_process_answer(value: object) -> str:
    return gate._TARGET_PROCESS_WITNESS_MARKER + json.dumps(value) + "\n"


def test_target_process_witness_default_retains_original_command_return_and_single_call(
    tmp_path: Path,
) -> None:
    calls: list[tuple[Sequence[str], int]] = []

    def runner(
        argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
    ) -> tuple[int, str]:
        assert cwd == tmp_path
        assert log is None
        calls.append((argv, timeout_s))
        return 0, TEST_CONTAINER

    link = RouterLink(TARGET, "ssh", "scp", runner)
    assert gate.check_target(link, tmp_path) is None
    assert len(calls) == 1
    assert calls[0][0] == gate.ssh_argv(TARGET, "ssh", gate.remote_command(gate.target_command()))
    assert calls[0][1] == gate.QUICK_TIMEOUT_S == 120


def test_target_process_witness_uses_same_single_check_and_original_validation(
    tmp_path: Path,
) -> None:
    calls: list[tuple[Sequence[str], int]] = []
    value = _literal_target_process_witness()

    def runner(
        argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
    ) -> tuple[int, str]:
        assert cwd == tmp_path
        assert log is None
        calls.append((argv, timeout_s))
        return 0, TEST_CONTAINER + _target_process_answer(value)

    assert (
        gate.check_target(RouterLink(TARGET, "ssh", "scp", runner), tmp_path, process_witness=True)
        == value
    )
    assert len(calls) == 1
    assert calls[0][1] == 120
    command = calls[0][0][-1]
    prefix = gate.remote_command(gate.target_command()) + " && if "
    assert command.startswith(prefix)
    admission, separator, observer = command.removeprefix(prefix).partition("; then exec ")
    assert separator
    assert '[ "$(uname -n)" = trader-test ]' in admission
    assert '[ "$(id -u)" = 0 ]' in admission
    for path in gate.ROUTER_PROTECTED:
        assert f"[ ! -e {shlex.quote(path)} ] && [ ! -L {shlex.quote(path)} ]" in admission
    assert observer.endswith("; fi")
    executable = shlex.split(observer.removesuffix("; fi"))
    assert executable[:5] == [gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c"]
    assert len(executable) == 6
    ast.parse(executable[-1])
    assert calls[0][0][:-1] == gate.ssh_argv(TARGET, "ssh", "unused")[:-1]


@pytest.mark.parametrize("dangling", [False, True])
def test_actual_target_negative_admission_precedes_observer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dangling: bool,
) -> None:
    """The real old print-only negative enters the observer; the repaired check never does."""
    protected = tmp_path / "product-data"
    if dangling:
        protected.symlink_to(tmp_path / "not-present")
    else:
        protected.touch()
    monkeypatch.setattr(gate, "ROUTER_PROTECTED", (str(protected),))
    observer = shlex.join(
        (gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c", gate._TARGET_PROCESS_WITNESS_SOURCE)
    )
    before = f"{gate.target_command()} && exec {observer}"
    after = gate._target_process_witness_command("trader-test")
    old = run_bounded(
        ["/bin/sh", "-c", before],
        cwd=PROJECT_ROOT,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    fixed = run_bounded(
        ["/bin/sh", "-c", after],
        cwd=PROJECT_ROOT,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert old.returncode == fixed.returncode == 0
    old_lines = old.stdout.splitlines()
    original = next(line for line in old_lines if line.startswith(gate.TARGET_MARKER))
    assert str(protected) in original
    assert gate.target_answer_problems(0, original, expected="trader-test")
    observed = next(
        line for line in old_lines if line.startswith(gate._TARGET_PROCESS_WITNESS_MARKER)
    )
    value = json.loads(observed.removeprefix(gate._TARGET_PROCESS_WITNESS_MARKER))
    assert value["state"] == "OBSERVED_COMPLETE_ANCESTRY_RECHECKED"
    assert value["ancestry"][0]["uid"][:3] == list(os.getresuid())
    assert fixed.stdout.splitlines() == [original]
    assert gate._TARGET_PROCESS_WITNESS_MARKER not in fixed.stdout
    assert gate.target_answer_problems(fixed.returncode, fixed.stdout, expected="trader-test")


@pytest.mark.parametrize(
    ("code", "answer"),
    [
        (255, TEST_CONTAINER),
        (0, f"{gate.TARGET_MARKER}trader-vps 0\n"),
        (0, f"{gate.TARGET_MARKER}trader-test 1000\n"),
        (0, f"{gate.TARGET_MARKER}trader-test 0 /data/tape\n"),
    ],
)
def test_target_negative_validation_cannot_be_overridden_by_process_witness(
    tmp_path: Path,
    code: int,
    answer: str,
) -> None:
    def runner(
        argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
    ) -> tuple[int, str]:
        assert argv[0] == "ssh"
        assert cwd == tmp_path
        assert timeout_s == 120
        assert log is None
        return code, answer + _target_process_answer(_literal_target_process_witness())

    with pytest.raises(gate.InfraError, match="refused target"):
        gate.check_target(RouterLink(TARGET, "ssh", "scp", runner), tmp_path, process_witness=True)


@pytest.mark.parametrize("fault", ["self", "parent", "uid", "namespace", "missing", "extra"])
def test_target_process_witness_rejects_incomplete_or_changed_schema(fault: str) -> None:
    value = _literal_target_process_witness()
    if fault == "self":
        value["self_pid"] += 1
    elif fault == "parent":
        value["ancestry"][0]["ppid"] += 1
    elif fault == "uid":
        value["ancestry"][0]["uid"] = [1000] * 4
    elif fault == "namespace":
        value["namespaces"]["pid"]["ino"] = True
    elif fault == "missing":
        del value["read_mono_ns"]
    else:
        value["private_payload"] = "UNIT_DO_NOT_ECHO"
    with pytest.raises(gate.InfraError) as caught:
        gate._target_process_witness_answer(_target_process_answer(value))
    assert "UNIT_DO_NOT_ECHO" not in str(caught.value)


def test_target_process_witness_rejects_duplicate_missing_and_oversize_records() -> None:
    valid = _target_process_answer(_literal_target_process_witness())
    duplicate_key = valid.replace('"self_pid": 17', '"self_pid": 17, "self_pid": 17')
    for text in (
        "",
        valid + valid,
        duplicate_key,
        gate._TARGET_PROCESS_WITNESS_MARKER + "x" * 65537,
    ):
        with pytest.raises(gate.InfraError):
            gate._target_process_witness_answer(text)


def _target_process_witness_scope() -> dict[str, Any]:
    scope: dict[str, Any] = {"__name__": "target_process_witness_unit"}
    exec(  # noqa: S102 -- The fixed official observer literal, no caller code or native profile.
        compile(gate._TARGET_PROCESS_WITNESS_SOURCE, "<target-process-witness-test>", "exec"), scope
    )
    return scope


def test_actual_target_witness_own_child_session_pidfd_and_complete_ancestry() -> None:
    script = (
        "import json,os\n"
        "scope={'__name__':'target_process_witness_unit'}\n"
        f"exec({gate._TARGET_PROCESS_WITNESS_SOURCE!r},scope)\n"
        "value=scope['capture']()\n"
        "assert value['self_pid']==os.getpid()==os.getsid(0)==os.getpgrp()\n"
        "assert value['ancestry'][0]['uid'][:3]==list(os.getresuid())\n"
        "print(json.dumps(value))\n"
    )
    done = run_bounded(
        [sys.executable, "-I", "-S", "-B", "-c", script],
        cwd=PROJECT_ROOT,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert done.returncode == 0, done.stderr
    value = json.loads(done.stdout)
    rows = value["ancestry"]
    assert value["state"] == "OBSERVED_COMPLETE_ANCESTRY_RECHECKED"
    assert rows[0]["pid"] == rows[0]["pgid"] == rows[0]["session"] == value["self_pid"]
    assert rows[-1]["pid"] == 1
    assert rows[-1]["ppid"] == 0
    assert all(row["ppid"] == following["pid"] for row, following in itertools.pairwise(rows))
    assert len({row["pid"] for row in rows}) == len(rows)
    assert (
        value["boot_id"]
        == Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
    )
    for name, identity in value["namespaces"].items():
        real = (Path("/proc/self/ns") / name).stat()
        assert identity == {"dev": real.st_dev, "ino": real.st_ino}
    assert set(value) == {
        "format",
        "state",
        "boot_id",
        "self_pid",
        "read_mono_ns",
        "namespaces",
        "ancestry",
    }


def test_actual_target_witness_expired_timer_refuses_during_full_capture() -> None:
    scope = _target_process_witness_scope()
    original = scope["namespace_snapshot"]

    def expire(directory: int, opened: list[int], timer: int) -> object:
        value = original(directory, opened, timer)
        os.timerfd_settime_ns(timer, initial=1, interval=0)
        assert select.select([timer], [], [], FUNCTIONAL_JOURNAL_WAIT_MS / 1000)[0]
        return value

    scope["namespace_snapshot"] = expire
    with pytest.raises(scope["WitnessRefused"], match="TARGET_WITNESS_DEADLINE"):
        scope["capture"]()


def test_actual_target_witness_close_attempts_all_fds_and_preserves_primary() -> None:
    scope = _target_process_witness_scope()
    reader, writer = os.pipe()
    os.close(reader)
    primary = ValueError("UNIT_PRIMARY")
    prior = RuntimeError("UNIT_PRIOR")
    primary.__cause__ = prior
    with pytest.raises(ValueError, match="UNIT_PRIMARY") as caught:
        scope["close_all"]([reader, writer], primary)
    assert caught.value is primary
    cause = primary.__cause__
    assert isinstance(cause, BaseExceptionGroup)
    assert cause.exceptions[0] is prior
    assert any(isinstance(error, OSError) for error in cause.exceptions[1:])
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(writer)


def test_actual_target_witness_changed_ancestor_refuses_without_uid_or_pid_mock() -> None:
    # A session-owned subreaper retains both real descendants. Its middle child exits only
    # after capture sampled the complete old ancestry; it then acknowledges the real reparent.
    script = (
        "import ctypes,json,os,select,sys\n"
        "assert ctypes.CDLL(None,use_errno=True).prctl(36,1,0,0,0)==0\n"
        "request_r,request_w=os.pipe(); ack_r,ack_w=os.pipe(); info_r,info_w=os.pipe()\n"
        "middle=os.fork()\n"
        "if middle==0:\n"
        " os.close(ack_w); os.close(info_r)\n"
        " observer=os.fork()\n"
        " if observer==0:\n"
        "  os.close(request_r); os.close(info_w)\n"
        "  scope={'__name__':'target_process_witness_unit'}\n"
        f"  exec({gate._TARGET_PROCESS_WITNESS_SOURCE!r},scope)\n"
        "  original=scope['namespace_snapshot']\n"
        "  def reparent(directory,opened,timer):\n"
        "   value=original(directory,opened,timer)\n"
        "   assert os.write(request_w,b'R')==1\n"
        f"   assert select.select([ack_r],[],[],{FUNCTIONAL_JOURNAL_WAIT_MS / 1000})[0]\n"
        "   assert os.read(ack_r,1)==b'A'\n"
        "   return value\n"
        "  scope['namespace_snapshot']=reparent\n"
        "  try:\n"
        "   scope['capture']()\n"
        "  except scope['WitnessRefused'] as error:\n"
        "   print(json.dumps({'reason':str(error),'actual_pid':os.getpid(),"
        "'actual_ppid':os.getppid(),'actual_uid':os.getuid()}),flush=True)\n"
        "   os._exit(0)\n"
        "  os._exit(2)\n"
        " os.close(request_w); os.close(ack_r)\n"
        " os.write(info_w,str(observer).encode('ascii')); os.close(info_w)\n"
        f" assert select.select([request_r],[],[],{FUNCTIONAL_JOURNAL_WAIT_MS / 1000})[0]\n"
        " assert os.read(request_r,1)==b'R'\n"
        " os._exit(0)\n"
        "os.close(request_r); os.close(request_w); os.close(ack_r); os.close(info_w)\n"
        "observer=int(os.read(info_r,64)); os.close(info_r)\n"
        "assert os.waitpid(middle,0)==(middle,0)\n"
        "assert os.write(ack_w,b'A')==1; os.close(ack_w)\n"
        "assert os.waitpid(observer,0)==(observer,0)\n"
    )
    done = run_bounded(
        [sys.executable, "-I", "-S", "-B", "-c", script],
        cwd=PROJECT_ROOT,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert done.returncode == 0, done.stderr
    value = json.loads(done.stdout)
    assert value["reason"] == "TARGET_WITNESS_ANCESTRY_CHANGED"
    assert value["actual_uid"] == os.getuid()


def test_the_router_side_checks_its_own_host_name_and_product_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tape = tmp_path / "tape"
    monkeypatch.setattr(gate, "ROUTER_PROTECTED", (str(tape),))
    monkeypatch.setattr(socket, "gethostname", lambda: "trader-test")
    assert gate.this_target_problems() == []
    tape.symlink_to(tmp_path / "nowhere")  # even a dangling link marks the product container
    assert gate.this_target_problems() == [f"{tape} exists there (product data)"]
    monkeypatch.setattr(socket, "gethostname", lambda: "trader-vps")
    assert gate.this_target_problems()[0] == "its host name is 'trader-vps', not 'trader-test'"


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
    runs, scratch, private = tmp_path / "runs", tmp_path / "scratch", tmp_path / "private"
    runs.mkdir()
    scratch.mkdir()
    sleeper = _sleeper()
    try:
        start = gate.process_start(sleeper.pid)
        assert start is not None
        assert gate.group_members(sleeper.pid) == [sleeper.pid]
        base = runs / RUN
        (base / "A" / "work").mkdir(parents=True)
        other = {"pgid": sleeper.pid, "leader_start": start + 1}  # the id went to another process
        (base / gate.ROUTER_OWNER).write_text(json.dumps(other), encoding="utf-8")
        assert (
            gate.router_clean_main(RUN, runs=runs, scratch=scratch, private=private, grace_s=5)
            == EXIT_GREEN
        )
        assert not base.exists()
        assert sleeper.poll() is None  # not this run's group: left alone
        base.mkdir()
        owner = {"pgid": sleeper.pid, "leader_start": start}
        (base / gate.ROUTER_OWNER).write_text(json.dumps(owner), encoding="utf-8")
        assert (
            gate.router_clean_main(RUN, runs=runs, scratch=scratch, private=private, grace_s=5)
            == EXIT_GREEN
        )
        assert sleeper.wait(timeout=30) == -signal.SIGTERM
        assert not base.exists()
        assert not gate.group_alive(owner)
        cleaned = gate.router_clean_main(RUN, runs=runs, scratch=scratch, private=private)
        assert cleaned == EXIT_GREEN  # nothing left: fine
    finally:
        sleeper.kill()
        sleeper.wait()


def _left_behind(scratch: Path, private: Path, parts: Sequence[str] = gate.ROUTER_PARTS) -> None:
    """What a run leaves: its parts' private directories with a basetemp and a database in
    /data/s, and the control directory of a killed UID broker in /scratch, beside something in
    /scratch that is no run's."""
    for part in parts:
        (private / part / "basetemp" / "test_x0").mkdir(parents=True)
        (private / part / "basetemp" / "test_x0" / "frame.sock").write_bytes(b"")
        (private / part / "basetemp" / "test_x0" / "core.db").write_bytes(b"")
    (scratch / gate.ROUTER_CONTROL).mkdir(exist_ok=True)
    (scratch / "other").mkdir(exist_ok=True)


def test_router_clean_removes_what_runs_left_only_while_no_run_holds_the_lock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, scratch, private = tmp_path / "runs", tmp_path / "scratch", tmp_path / "private"
    runs.mkdir()
    scratch.mkdir()
    _left_behind(scratch, private)
    holder = RouterLock.acquire(runs, OTHER)  # a run is busy: its directories stay
    try:
        assert gate.router_clean_main(RUN, runs=runs, scratch=scratch, private=private) == 0
    finally:
        holder.release()
    assert sorted(entry.name for entry in scratch.iterdir()) == sorted(
        [gate.ROUTER_CONTROL, "other"]
    )
    assert sorted(entry.name for entry in private.iterdir()) == sorted(gate.ROUTER_PARTS)
    assert "removed what runs left" not in capsys.readouterr().out
    (runs / OTHER / "work").mkdir(parents=True)
    dead = {"run": OTHER, "pid": 2**22}  # the lock of a run that died without its release
    (runs / gate.ROUTER_LOCK_NAME).write_text(json.dumps(dead), encoding="utf-8")
    assert gate.router_clean_main(RUN, runs=runs, scratch=scratch, private=private) == EXIT_GREEN
    assert [entry.name for entry in scratch.iterdir()] == ["other"]
    assert not os.path.lexists(private)
    assert not (runs / OTHER).exists()  # the stale lock is broken as router-inner breaks it
    assert (runs / gate.ROUTER_LOCK_NAME).read_bytes() == b""  # and released again
    removed = f"{private}, {scratch / gate.ROUTER_CONTROL}"
    assert f"removed what runs left: {removed}" in capsys.readouterr().out
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "A").mkdir(parents=True)
    private.symlink_to(elsewhere)  # a link is removed, never followed
    assert gate.clean_scratch(runs, scratch, private, RUN) == [str(private)]
    assert (elsewhere / "A").is_dir()
    assert not os.path.lexists(private)
    none = tmp_path / "none"  # no runs directory: nothing
    _left_behind(scratch, private)
    assert gate.clean_scratch(none, scratch, private, RUN) == []
    assert private.is_dir()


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
        part = cwd.name  # the inner run of a part starts in the part's own directory
        hypothesis = cwd / "work" / ".cache" / "hypothesis"
        assert not hypothesis.exists(), "a part starts from a fresh tree"
        hypothesis.mkdir(parents=True)  # what a leg leaves behind
        if self.result is None:
            return 1, None, "ModuleNotFoundError: No module named 'scripts'"
        steps = {name.replace("{part}", part): step
                 for name, step in self.result["steps"].items()}  # fmt: skip
        return 0, {**self.result, "steps": steps}, ""


def _venv_build(target: Path, locks: Path, environment: Mapping[str, str]) -> tuple[int, str]:
    assert (locks / "requirements.lock").is_file()
    assert environment["HOME"].endswith("/home")
    (target / "bin").mkdir(parents=True)
    return 0, "built"


class _Drops:
    """The drop to the test uid (the tests already run as it): every uid it was asked for."""

    def __init__(self) -> None:
        self.uids: list[int] = []

    def __call__(self, uid: int) -> None:
        self.uids.append(uid)


def _side(runs: Path, venvs: Path, **changes: Any) -> gate.RouterSide:
    """The router side on the test's own directories and uid, with the fake venv build, a part
    that reports nothing, the test container, its /scratch (the test uid's, mode 0755) and where
    its /data/s would be (router-inner makes it)."""
    scratch = runs.parent / "scratch"
    scratch.mkdir(exist_ok=True)
    scratch.chmod(0o755)
    side = gate.RouterSide(
        runs=runs, venvs=venvs, scratch=scratch, private=runs.parent / "private", uid=os.getuid(),
        tester=os.getuid(),
        build=_venv_build, child=_Child(None), target=_test_container, drop=_Drops(),
    )  # fmt: skip
    return replace(side, **changes)


PART_RESULT = {
    "machine": "aarch64",
    "max_rss_kib": 7,
    "steps": {"install": {"exit": 0}, "pytest-{part}": {"exit": 0}},
}


def test_a_router_job_runs_its_part_in_a_fresh_tree_and_writes_its_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    job = RouterJob("pytest", "A", ("-k", "a and b"))
    runs, venvs = _unpacked(tmp_path, job)
    child = _Child(PART_RESULT)
    code = gate.router_inner_main(RUN, _side(runs, venvs, child=child))
    assert code == EXIT_GREEN
    result = json.loads((runs / RUN / gate.ROUTER_RESULT).read_text("utf-8"))
    assert result["complete"] is True
    assert list(result["steps"]) == ["snapshot", "venv", "tree-A", "install-A", "pytest-A"]
    assert (result["machine"], result["router"]["swept"]) == ("aarch64", [])
    assert result["steps"]["tree-A"]["files"] == 3
    argv, environment, cwd, keep = child.calls[0]
    key = gate.load_job(runs / RUN / gate.ROUTER_JOB)[2]
    assert argv == gate.router_part_argv(RUN, key, job, "A")  # its UID broker, no jail
    assert argv[5:] == gate.router_child_argv(RUN, key, job, "A")
    paths = gate.router_paths(RUN, key, "A")
    assert environment == {"PATH": paths.path, "HOME": paths.home, "TMPDIR": paths.tmp,
                           ROUTER_MARK: "trader-test"}  # fmt: skip
    assert cwd == runs / RUN / "A"
    assert len(keep) == 1  # the lock: the part's inner run holds it too
    part = runs / RUN / "A"
    assert (part / "work" / "src" / "x.py").read_text("utf-8") == "X = 1\n"
    assert sorted(entry.name for entry in part.iterdir()) == ["work"]
    parent = (tmp_path / "private").lstat()  # _side's /data/s: root's, only root may write
    assert (parent.st_uid, stat.S_IMODE(parent.st_mode)) == (os.getuid(), 0o755)
    private = tmp_path / "private" / "A"  # the part's private directory
    status = private.lstat()
    assert (status.st_uid, stat.S_IMODE(status.st_mode)) == (os.getuid(), 0o700)
    assert sorted(entry.name for entry in private.iterdir()) == sorted(gate.PART_DIRECTORIES)
    owner = json.loads((runs / RUN / gate.ROUTER_OWNER).read_text("utf-8"))
    assert owner == gate.owner_record()
    assert (runs / gate.ROUTER_LOCK_NAME).read_bytes() == b""  # released
    assert gate.find_result(capsys.readouterr().out) == result
    second = OTHER
    _unpacked(tmp_path, job, second)
    child = _Child(PART_RESULT)
    code = gate.router_inner_main(second, _side(runs, venvs, child=child))
    assert code == EXIT_GREEN
    reused = json.loads((runs / second / gate.ROUTER_RESULT).read_text("utf-8"))
    assert reused["steps"]["venv"]["reused"] is True


def test_both_legs_run_one_after_the_other_each_in_its_own_fresh_tree(tmp_path: Path) -> None:
    runs, venvs = _unpacked(tmp_path, RouterJob("legs"))
    child = _Child(PART_RESULT)  # asserts that no leg sees what the other left
    code = gate.router_inner_main(RUN, _side(runs, venvs, child=child))
    assert code == EXIT_GREEN
    key = gate.load_job(runs / RUN / gate.ROUTER_JOB)[2]
    assert [call[0] for call in child.calls] == [
        gate.router_part_argv(RUN, key, RouterJob("pytest", "A", gate.LEG_A_TESTS), "A"),
        gate.router_part_argv(RUN, key, RouterJob("pytest", "B"), "B"),
    ]
    assert child.calls[0][0][-len(gate.LEG_A_TESTS) - 1 :] == ["--", *gate.LEG_A_TESTS]
    assert child.calls[1][0][-1] == "--"  # leg B: the whole suite, no selection
    assert [call[2] for call in child.calls] == [runs / RUN / leg for leg in "AB"]
    assert [call[1]["TMPDIR"] for call in child.calls] == [f"/data/s/{leg}/{TMP}" for leg in "AB"]
    for leg in "AB":  # each leg its own private directory (_side's /data/s)
        names = sorted(entry.name for entry in (tmp_path / "private" / leg).iterdir())
        assert names == sorted(gate.PART_DIRECTORIES)
    result = json.loads((runs / RUN / gate.ROUTER_RESULT).read_text("utf-8"))
    assert list(result["steps"]) == [
        "snapshot", "venv", "tree-A", "install-A", "pytest-A", "tree-B", "install-B", "pytest-B",
    ]  # fmt: skip
    assert gate.router_leg_findings(result["steps"], dict.fromkeys(gate.LEGS, 0)) == [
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
    code = gate.router_inner_main(RUN, _side(runs, venvs, child=child))
    assert code == EXIT_INFRA
    assert child.calls == []
    result = json.loads((runs / RUN / gate.ROUTER_RESULT).read_text("utf-8"))
    assert (result["complete"], result["steps"]["snapshot"]["exit"]) == (False, 1)
    (runs / RUN / "work" / "extra.py").unlink()
    code = gate.router_inner_main(RUN, _side(runs, venvs, child=child))
    assert code == EXIT_INFRA
    result = json.loads((runs / RUN / gate.ROUTER_RESULT).read_text("utf-8"))
    assert result["complete"] is False
    for leg in gate.LEGS:  # a part whose inner run printed no result: never judged as passed
        assert result["steps"][f"inner-{leg}"] == {
            "exit": 1, "tail": "ModuleNotFoundError: No module named 'scripts'",
        }  # fmt: skip


def test_a_second_router_job_is_refused_while_one_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    job = RouterJob("arm64")
    runs, venvs = _unpacked(tmp_path, job)
    holder = RouterLock.acquire(runs, OTHER)
    try:
        child = _Child(None)
        side = _side(runs, venvs, child=child)
        (side.scratch / gate.ROUTER_CONTROL).mkdir()  # the broker of the running job
        (side.private / "B" / "basetemp").mkdir(parents=True)  # and its leg's directory
        code = gate.router_inner_main(RUN, side)
    finally:
        holder.release()
    assert code == ROUTER_BUSY_EXIT
    assert child.calls == []
    assert (side.scratch / gate.ROUTER_CONTROL).is_dir()  # never removed while a run holds it
    assert (side.private / "B" / "basetemp").is_dir()
    assert not (side.private / gate.SPOT_PART).exists()  # nothing made for the refused job
    assert cast("_Drops", side.drop).uids == []
    assert f'{BUSY_MARKER}{{"run": "{OTHER}"' in capsys.readouterr().out


def test_the_router_side_refuses_any_uid_but_its_own(tmp_path: Path) -> None:
    runs, venvs = _unpacked(tmp_path, RouterJob("legs"))
    code = gate.router_inner_main(RUN, _side(runs, venvs, uid=os.getuid() + 1))
    assert code == EXIT_INFRA
    assert not (runs / gate.ROUTER_LOCK_NAME).exists()


def test_the_router_side_refuses_the_product_container_before_anything_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, venvs = _unpacked(tmp_path, RouterJob("legs"))
    child = _Child(PART_RESULT)

    def product(expected: str) -> list[str]:
        return gate.target_problems("trader-vps", ["/data/tape"], expected=expected)

    code = gate.router_inner_main(RUN, _side(runs, venvs, child=child, target=product))
    assert code == EXIT_INFRA
    assert child.calls == []
    assert not (runs / gate.ROUTER_LOCK_NAME).exists()
    assert not (runs / RUN / gate.ROUTER_OWNER).exists()
    assert not venvs.exists()
    assert capsys.readouterr().out.startswith(
        f"{gate.TARGET_REFUSED}its host name is 'trader-vps', not 'trader-test'; /data/tape"
    )


# --- the router side: root only for what needs it -----------------------------------------------
def test_router_inner_drops_to_the_test_uid_after_the_lock_and_gives_it_the_pack(
    tmp_path: Path,
) -> None:
    runs, venvs = _unpacked(tmp_path, RouterJob("pytest", "B"))
    drops = _Drops()

    def build(target: Path, locks: Path, environment: Mapping[str, str]) -> tuple[int, str]:
        assert drops.uids == [os.getuid()]  # the venv is built as the test uid
        assert json.loads((runs / gate.ROUTER_LOCK_NAME).read_text("utf-8"))["run"] == RUN
        return _venv_build(target, locks, environment)

    side = _side(runs, venvs, child=_Child(PART_RESULT), build=build, drop=drops)
    assert gate.router_inner_main(RUN, side) == EXIT_GREEN
    assert drops.uids == [os.getuid()]
    pack = (runs / RUN / gate.ROUTER_PACK).lstat()
    assert (pack.st_uid, pack.st_gid, stat.S_IMODE(pack.st_mode)) == (
        os.getuid(), os.getuid(), 0o600,
    )  # fmt: skip
    assert gate.RouterSide().uid == gate.ROUTER_LOGIN_UID == 0  # router-inner starts as root
    assert gate.RouterSide().tester == gate.ROUTER_UID == 1000
    assert gate.RouterSide().drop is gate.drop_to_tester


def test_a_test_container_without_the_root_owned_scratch_is_refused_before_anything_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, venvs = _unpacked(tmp_path, RouterJob("legs"))
    missing = tmp_path / "none"
    code = gate.router_inner_main(RUN, _side(runs, venvs, scratch=missing))
    assert code == EXIT_INFRA
    assert not (runs / gate.ROUTER_LOCK_NAME).exists()
    assert not (runs / RUN / gate.ROUTER_OWNER).exists()
    assert capsys.readouterr().out.startswith(
        f"{gate.TARGET_REFUSED}{missing} does not exist: trader-test does not run the image "
        "trader-test 0.1.3"
    )
    good = tmp_path / "good"
    good.mkdir()
    good.chmod(0o755)
    assert gate.scratch_problem(good, os.getuid()) == ""
    owned = f"{good} is not a directory of uid {os.getuid() + 1} that only it may write"
    assert gate.scratch_problem(good, os.getuid() + 1) == owned
    for mode in (0o775, 0o757):  # group or others could plant the broker's socket
        good.chmod(mode)
        assert "that only it may write" in gate.scratch_problem(good, os.getuid())
    link = tmp_path / "link"
    link.symlink_to(good)
    assert "is not a directory" in gate.scratch_problem(link, os.getuid())


def test_the_control_directory_a_killed_broker_left_is_removed_under_the_lock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, venvs = _unpacked(tmp_path, RouterJob("pytest", "A"))
    side = _side(runs, venvs, child=_Child(PART_RESULT))
    control = side.scratch / gate.ROUTER_CONTROL
    control.mkdir()
    (control / "control.sock").write_bytes(b"")
    (side.scratch / "other").mkdir()
    assert gate.router_inner_main(RUN, side) == EXIT_GREEN
    assert not os.path.lexists(control)
    assert (side.scratch / "other").is_dir()
    assert f"removed {control}, which a killed UID broker left" in capsys.readouterr().out
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    control.symlink_to(elsewhere)  # a link is removed, never followed
    assert gate.remove_stale_control(side.scratch) is True
    assert elsewhere.is_dir()
    assert not os.path.lexists(control)
    assert gate.remove_stale_control(side.scratch) is False


def test_each_part_gets_a_fresh_private_directory_on_the_local_disk_under_the_lock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, venvs = _unpacked(tmp_path, RouterJob("legs"))
    side = _side(runs, venvs, child=_Child(PART_RESULT))
    _left_behind(side.scratch, side.private, parts=gate.LEGS)  # what a killed run left
    (side.private / "planted").mkdir()
    assert gate.router_inner_main(RUN, side) == EXIT_GREEN
    assert sorted(entry.name for entry in side.private.iterdir()) == ["A", "B"]
    assert sorted(entry.name for entry in side.scratch.iterdir()) == ["other"]  # broker's: gone
    for leg in "AB":  # fresh: the basetemp and the database the earlier run left are gone
        names = sorted(entry.name for entry in (side.private / leg).iterdir())
        assert names == sorted(gate.PART_DIRECTORIES)
    assert f"removed {side.private}, which an earlier run left" in capsys.readouterr().out
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep").write_bytes(b"k")
    shutil.rmtree(side.private)
    side.private.symlink_to(elsewhere)  # a link planted in uid 1000's /data: removed, not followed
    gate.prepare_private(side.private, RouterJob("arm64"), os.getuid())
    assert sorted(entry.name for entry in elsewhere.iterdir()) == ["keep"]
    assert not side.private.is_symlink()
    assert [entry.name for entry in side.private.iterdir()] == [gate.SPOT_PART]
    with pytest.raises(FileExistsError):  # never into a directory that is already there
        gate.make_private(side.private, ["A"], os.getuid())
    shutil.rmtree(side.private)
    with pytest.raises(UsageError):  # checked before anything is made
        gate.make_private(side.private, ["../x"], os.getuid())
    assert not os.path.lexists(side.private)


def test_the_pack_is_given_to_the_test_uid_only_as_a_regular_file(tmp_path: Path) -> None:
    pack = tmp_path / "router-pack.tar.gz"
    pack.write_bytes(b"x")
    pack.chmod(0o644)
    gate.give_pack(pack, os.getuid())
    assert stat.S_IMODE(pack.stat().st_mode) == 0o600
    link = tmp_path / "link.tar.gz"
    link.symlink_to(pack)
    for refused in (link, tmp_path):
        with pytest.raises(gate.InfraError):
            gate.give_pack(refused, os.getuid())


def test_router_inner_keeps_root_only_as_its_saved_ids_and_a_part_regains_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, tuple[int, ...]]] = []
    ids = {"uid": (1000, 1000, 0), "gid": (1000, 1000, 0)}
    groups: list[int] = []
    monkeypatch.setattr(os, "setgroups", lambda new: calls.append(("setgroups", tuple(new))))
    monkeypatch.setattr(os, "setresgid", lambda *new: calls.append(("setresgid", new)))
    monkeypatch.setattr(os, "setresuid", lambda *new: calls.append(("setresuid", new)))
    monkeypatch.setattr(os, "getresuid", lambda: ids["uid"])
    monkeypatch.setattr(os, "getresgid", lambda: ids["gid"])
    monkeypatch.setattr(os, "getgroups", lambda: groups)
    gate.drop_to_tester(1000)
    assert calls == [("setgroups", ()), ("setresgid", (1000, 1000, 0)),
                     ("setresuid", (1000, 1000, 0))]  # fmt: skip
    for name, wrong in (("uid", (1000, 1000, 1000)), ("gid", (0, 0, 0))):
        ids[name] = wrong  # root not kept as the saved uid, or the gid not dropped: refused
        with pytest.raises(gate.InfraError):
            gate.drop_to_tester(1000)
        ids[name] = (1000, 1000, 0)
    groups.append(1000)  # a supplementary group left: refused
    with pytest.raises(gate.InfraError):
        gate.drop_to_tester(1000)
    calls.clear()
    gate.regain_root()
    assert calls == [("setresgid", (0, 0, 0)), ("setresuid", (0, 0, 0))]


class _Popen:
    """A started part: what Popen was given; its output ends with the result line."""

    seen: dict[str, Any]

    def __init__(self, argv: list[str], **kwargs: Any) -> None:
        _Popen.seen = {"argv": argv, **kwargs}
        self.stdout = io.BytesIO(b"..\n" + RESULT_MARKER.encode("ascii") + b'{"steps": {}}\n')

    def wait(self) -> int:
        return 0


def test_a_part_starts_as_root_again_only_for_its_uid_broker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(subprocess, "Popen", _Popen)
    argv = gate.router_part_argv(RUN, KEY, RouterJob("pytest", "A"), "A")
    code, result, tail = gate._run_child(argv, {"PATH": "/x"}, tmp_path, (7,))
    assert (code, result, tail) == (0, {"steps": {}}, "..\n")
    assert _Popen.seen["argv"] == argv
    assert _Popen.seen["preexec_fn"] is gate.regain_root
    assert (_Popen.seen["pass_fds"], _Popen.seen["env"]) == ((7,), {"PATH": "/x"})
    assert capsys.readouterr().out == "..\n"


@pytest.mark.parametrize(
    ("job", "part", "budget"),
    [
        (RouterJob("pytest", "A", ("-k", "a and b", "tests/x.py")), "A", gate.PYTEST_TIMEOUT_S),
        (RouterJob("pytest", "B"), "B", gate.PYTEST_TIMEOUT_S),
        (RouterJob("arm64"), "spot", gate.ARM64_TIMEOUT_S),
    ],
)
def test_each_part_runs_under_its_own_uid_broker_as_a_docker_leg(
    job: RouterJob, part: str, budget: int
) -> None:
    argv = gate.router_part_argv(RUN, KEY, job, part)
    assert argv[:5] == [
        "/usr/local/bin/python3.14", "-I",
        "/run/si5-e18-tool-fixture/inputs/code/scripts/linux_uid_peer_fixture.py"
        if job.mode == "pytest" and job.leg == "B"
        else f"/data/test-runs/{RUN}/work/scripts/linux_uid_peer_fixture.py",
        f"--lifetime={budget + 30}", "--",
    ]  # fmt: skip
    assert argv[5:] == gate.router_child_argv(RUN, KEY, job, part)
    fixture.validate_command(argv[5:])  # the broker runs exactly this inner run, as uid 1000
    assert fixture.MIN_BROKER_SECONDS <= budget + 30 <= fixture.MAX_BROKER_SECONDS
    if job.mode == "pytest":  # the same broker with the same lifetime around a Docker leg
        docker = gate.leg_spec("img", LABEL, job.leg).command
        assert docker[2:4] == ("/src/scripts/linux_uid_peer_fixture.py", argv[3])
    with pytest.raises(UsageError):
        gate.router_part_argv("../x", KEY, job, part)


def test_the_uid_broker_refuses_every_other_router_command() -> None:
    inner = gate.router_child_argv(RUN, KEY, RouterJob("pytest", "A", ("-q",)), "A")
    spot = gate.router_child_argv(RUN, KEY, RouterJob("arm64"), "spot")
    for accepted in (inner, spot, list(gate.inner_command("pytest", "--leg=B", rest=["-q"]))):
        fixture.validate_command(accepted)
    refused = [
        [*inner[:4], f"--router-run={OTHER}", *inner[5:]],  # another run than its tree
        [inner[0].replace(KEY, "d" * 64), *inner[1:]],  # another venv than its option
        [*inner[:2], inner[2].replace("/A/", "/B/"), *inner[3:]],  # leg A in the tree of B
        [*inner[:2], inner[2].replace("/A/", "/spot/"), *inner[3:]],
        ["/usr/bin/python3", *inner[1:]],
        [inner[0], "-c", *inner[2:]],
        [*inner[:3], "run", *inner[4:]],
        [*inner[:6], "--leg=B", *inner[7:]],
        inner[:8],  # no "--" after the mode
        [*spot, "tests/x.py"],  # the spot check takes no argument
        gate.router_child_argv(RUN, KEY, RouterJob("arm64"), "A"),
        [inner[0], "-I", f"/data/test-runs/{RUN}/A/../B/work/scripts/linux_gate.py", *inner[3:]],
        ["/bin/sh", "-c", "true"],
        [],
    ]
    for argv in refused:
        with pytest.raises(fixture.FixtureError):
            fixture.validate_command(argv)


def test_the_router_and_the_broker_name_the_same_control_directory() -> None:
    assert Path(gate.ROUTER_SCRATCH) / gate.ROUTER_CONTROL == fixture.CONTROL_DIR
    assert (PROJECT_ROOT / gate.FIXTURE_SCRIPT).is_file()
    assert gate.AS_TESTER == (
        "setpriv", "--reuid=1000", "--regid=1000", "--clear-groups", "--",
    )  # fmt: skip
    words = shlex.split(gate.mkrun_command(LABEL))
    assert words[:8] == ["exec", *gate.AS_TESTER, "sh", "-c"]
    assert len(words) == 9  # one script for sh, from the validated label only
    assert "/home" not in gate.ROUTER_SYSTEM_PATH
    assert gate.remote_command("true") == f"export PATH={gate.ROUTER_SYSTEM_PATH} && true"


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

    def __init__(  # noqa: PLR0913 -- Original transport faults plus independent Root courier upload.
        self,
        result: dict[str, Any] | None,
        *,
        upload: int = 0,
        courier_upload: int = 0,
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
        self.courier_upload = courier_upload
        self.probe = (0, f"{HOST_KEY_NOTICE}\n{TEST_CONTAINER}")  # the target check's answer
        self.asked: list[str] = []  # the targets whose link the run asked for
        self.calls: list[list[str]] = []
        self.kinds: list[str] = []
        self.job: dict[str, Any] = {}
        self.members: list[str] = []
        self.courier_sha = ""

    def __call__(
        self, argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
    ) -> tuple[int, str]:
        argv = list(argv)
        self.calls.append(argv)
        assert timeout_s > 0
        if argv[0] == "scp" and argv[-2] == "./payload.tar.gz":
            self.kinds.append("courier")
            assert (
                hashlib.sha256((cwd / "payload.tar.gz").read_bytes()).hexdigest()
                == self.courier_sha
            )
            target = TARGETS[self.asked[-1]]
            assert argv[-1] == f"{target.host}:/run/si5-e18-input-{RUN}.tar.gz"
            return self.courier_upload, ""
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
        assert argv[-1].startswith(f"export PATH={gate.ROUTER_SYSTEM_PATH} && ")
        command = argv[-1].removeprefix(f"export PATH={gate.ROUTER_SYSTEM_PATH} && ")
        answers = {"probe": self.probe, "mkrun": (0, f"{self.named}\n{HOST_KEY_NOTICE}\n"),
                   "clean": (0, ""), "prestart-clean": (0, "")}  # fmt: skip
        kind = (
            "probe" if command == gate.target_command()
            else "mkrun" if command.startswith("exec setpriv --reuid=1000 ")
            else "prestart-clean" if command == gate._e18_prestart_clean_command(RUN)
            else "clean" if "router-clean" in command or (
                self.courier_sha
                and shlex.split(command)[-3:] == [RUN, self.courier_sha, "clean"]
            )
            else "start"
        )  # fmt: skip
        self.kinds.append(kind)
        if kind in answers:
            return answers[kind]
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
    """``main`` with the fake router behind the link of the target the job names."""

    def default(_cls: object, name: str = gate.ROUTER_DEFAULT_TARGET) -> RouterLink:
        fake.asked.append(name)
        return RouterLink(TARGETS[name], "ssh", "scp", fake)

    def courier(staging: Path, pack: Path, arch: str) -> dict[str, Any]:
        # This helper tests SSH/SCP orchestration with opaque input DATA, not Core wheel trust.
        # The actual UID/DAC integration node exercises the real producer and offline installer.
        assert arch == "aarch64"
        data = pack.read_bytes()
        (staging / "payload.tar.gz").write_bytes(data)
        fake.courier_sha = hashlib.sha256(data).hexdigest()
        return {
            "purpose": "opaque transport fixture only; no Core verification claimed",
            "sha256": fake.courier_sha,
            "arch": arch,
            "source_pack_sha256": hashlib.sha256(pack.read_bytes()).hexdigest(),
        }

    monkeypatch.setattr(gate, "_e18_courier", courier)
    monkeypatch.setattr(RouterLink, "default", classmethod(default))
    return gate.main(argv)


def test_a_router_leg_runs_in_order_and_removes_its_directory(
    laptop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = _FakeRouter(_result(_leg("A", PASSING)))
    argv = ["router-pytest", "--leg", "A", "--label", LABEL, "--", "-k", "a and b"]
    assert _main(argv, fake, monkeypatch) == EXIT_GREEN
    assert fake.kinds == ["probe", "mkrun", "courier", "upload", "start", "fetch", "clean"]
    assert fake.calls[0][-3:] == [
        "--",
        "root@172.31.0.3",
        gate.remote_command(gate.target_command()),
    ]
    assert fake.calls[-1][-1] == gate.remote_command(
        gate._e18_command(RUN, fake.courier_sha, "clean")
    )
    assert fake.job["mode"] == "pytest"
    assert (fake.job["leg"], fake.job["args"], fake.job["files"]) == ("A", ["-k", "a and b"], 2)
    assert sorted(fake.members) == ["job.json", "work", "work/requirements-dev.lock",
                                    "work/requirements.lock"]  # fmt: skip
    assert not any("a and b" in " ".join(call) for call in fake.calls)  # never on a command line
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert last.startswith(f"GREEN {LABEL}: router pytest-A: strict checks passed")
    assert last.endswith("; target test (trader-test at root@172.31.0.3)")  # the receipt keeps it
    summary = json.loads((laptop / "summary.json").read_text("utf-8"))
    assert summary["router"] == {"host": TARGET.host, "run": f"/data/test-runs/{RUN}",
                                 "removed": True, "stale_lock": "", "swept": []}  # fmt: skip
    assert (summary["verdict"], summary["machine"]) == ("GREEN", "aarch64")
    assert summary["pack"]["refused"] == {"secret directory": 1, "secret name": 1}
    assert (laptop / "router-pytest-A.log").is_file()
    # No --target: the default test container, and a job document as it was before the selector.
    assert fake.asked == ["test"]
    assert "target" not in fake.job
    assert summary["target"] == {
        "name": "test", "hostname": "trader-test", "host": "root@172.31.0.3",
        "lock": "root@172.31.0.3:/data/test-runs/.runner.lock",
    }  # fmt: skip


@pytest.mark.parametrize(
    ("fake", "kinds"),
    [
        (_FakeRouter(None, upload=1), ["probe", "mkrun", "courier", "upload", "clean"]),
        (
            _FakeRouter(None, start=1, fetch=False),
            ["probe", "mkrun", "courier", "upload", "start", "fetch", "clean"],
        ),
        (_FakeRouter(None, busy=True), ["probe", "mkrun", "courier", "upload", "start", "clean"]),
        (_FakeRouter(None, courier_upload=1), ["probe", "mkrun", "courier", "prestart-clean"]),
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
    cleanup = (
        gate._e18_prestart_clean_command(RUN)
        if fake.courier_upload
        else gate._e18_command(RUN, fake.courier_sha, "clean")
    )
    assert fake.calls[-1][-1] == gate.remote_command(cleanup)
    if fake.busy:
        assert f"the router is busy: run {OTHER} holds" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("probe", "needle"),
    [
        ((0, f"{gate.TARGET_MARKER}trader-vps\n"), "its host name is 'trader-vps'"),
        ((0, f"{gate.TARGET_MARKER}trader-test 0 /data/archive\n"),
         "/data/archive exists there (product data)"),
        ((0, f"{gate.TARGET_MARKER}trader-test 1000\n"), "it logged in as uid 1000, not root"),
        ((255, "ssh: connect to host 172.31.0.3 port 22: Connection timed out\n"),
         "it did not answer the target check (exit 255)"),
    ],
)  # fmt: skip
def test_a_target_that_is_not_the_test_container_is_refused_before_anything_is_made(
    laptop: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    probe: tuple[int, str],
    needle: str,
) -> None:
    del laptop
    fake = _FakeRouter(_result(_leg("A", PASSING)))
    fake.probe = probe
    argv = ["router-pytest", "--leg", "A", "--label", LABEL, "--", "tests/x.py"]
    assert _main(argv, fake, monkeypatch) == EXIT_INFRA
    assert fake.kinds == ["probe"]  # no run directory, no upload, nothing started or removed
    output = capsys.readouterr().out
    assert f"RED infrastructure: refused target {TARGET.host}: it is not the test container" in (
        output
    )
    assert needle in output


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
                           "tree-A": {"exit": 1, "tail": "unpacked 2 files"}},
         "step tree-A failed with exit 1: unpacked 2 files"),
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


def test_router_gate_runs_the_full_suite_in_leg_b_and_judges_leg_a_by_its_own_floor(
    laptop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """LEGENDARY-HOME-ROUTER-20261120 on the router: leg A's subset at its own floor is GREEN;
    a leg B that passed only as many tests as leg A's subset did not run the full suite: RED."""
    subset = {**PASSING, "outcomes": {"passed": gate.LEG_A_PASSED_FLOOR}}
    fake = _FakeRouter(_result({**_leg("A", subset), **_leg("B", FULL)}))
    assert _main(["router-gate", "--label", LABEL], fake, monkeypatch) == EXIT_GREEN
    assert (fake.job["mode"], fake.job["args"]) == ("legs", [])  # the selection is the code's
    job = json.loads((laptop / "summary.json").read_text("utf-8"))["job"]
    assert job["selections"] == {"A": list(gate.LEG_A_TESTS), "B": []}
    assert job["floors"] == {"A": gate.LEG_A_PASSED_FLOOR, "B": PASSED_FLOOR}
    capsys.readouterr()
    fake = _FakeRouter(_result({**_leg("A", subset), **_leg("B", subset)}))
    assert _main(["router-gate", "--label", LABEL], fake, monkeypatch) == EXIT_RED
    assert (
        f"step pytest-B passed {gate.LEG_A_PASSED_FLOOR} tests, fewer than {PASSED_FLOOR}"
        in capsys.readouterr().out
    )


# --- the router-target-only acceptance (si-design PLAN 4.4) -------------------------------------
def test_only_a_router_part_carries_the_one_exact_router_marker() -> None:
    """readme-answers 2026-10-29 "Tests on the router itself, never emulated": every part of a
    router run (both legs and the spot check) gives its children the marker with the exact value;
    no Docker leg environment has it, and no other value counts."""
    assert (gate.ROUTER_TARGET_VARIABLE, gate.ROUTER_TARGET_VALUE) == (ROUTER_MARK, "trader-test")
    for part in gate.ROUTER_PARTS:
        for extra in gate.LEG_ENVIRONMENTS.values():
            environment = gate.child_environment(extra, paths=gate.router_paths(RUN, KEY, part))
            assert environment[ROUTER_MARK] == "trader-test"
            assert gate.on_router_target(environment)
    for extra in gate.LEG_ENVIRONMENTS.values():
        docker = gate.child_environment(extra)
        assert ROUTER_MARK not in docker
        assert not gate.on_router_target(docker)
    assert gate.CONTAINER_PATHS.target == ""
    for value in ("", "trader-vps", "trader-test ", "TRADER-TEST", "1", "true", "router"):
        assert not gate.on_router_target({ROUTER_MARK: value})
    assert not gate.on_router_target({})


def test_a_router_run_allows_no_skip_not_even_the_router_only_latency_acceptance(
    laptop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The Docker gate's one approved skip (ROUTER_ONLY_REASON for ROUTER_ONLY_TESTS) is RED in a
    router run: there the latency acceptance must run and pass (si-design PLAN 4.4)."""
    assert dict(gate.ROUTER_ALLOWED_SKIPS) == {}
    reason = gate.ROUTER_ONLY_REASON
    skipped = {**PASSING, "outcomes": {"passed": 3, "skipped": 1}, "skips": {reason: 1},
               "skip_ids": {reason: [LATENCY]}}  # fmt: skip
    fake = _FakeRouter(_result(_leg("B", skipped)))
    argv = ["router-pytest", "--leg", "B", "--label", LABEL, "--", LATENCY]
    assert _main(argv, fake, monkeypatch) == EXIT_RED
    output = capsys.readouterr().out
    assert f"skip {reason!r} in leg B: 1 unapproved skips" in output
    summary = json.loads((laptop / "summary.json").read_text("utf-8"))
    assert summary["policy"] == {"mode": "strict", "allowed_nonwindows_skips": {}}
    assert summary["verdict"] == "RED"
    for leg in gate.LEGS:  # router-gate: both legs (each with its own floor), the same refusal
        steps = {**_leg("A", FULL), **_leg("B", FULL)}
        steps[f"pytest-{leg}"]["report"] = {**skipped, "outcomes": {"passed": PASSED_FLOOR,
                                                                    "skipped": 1}}  # fmt: skip
        assert gate.router_leg_findings(_result(steps)["steps"], gate.LEG_FLOORS) == [
            f"skip {reason!r} in leg {leg}: 1 unapproved skips"
        ]
    ran = {**PASSING, "outcomes": {"passed": 1}}  # the router runs and passes it: GREEN
    fake = _FakeRouter(_result(_leg("B", ran)))
    assert _main(argv, fake, monkeypatch) == EXIT_GREEN
    assert fake.job["args"] == [LATENCY]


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
    with pytest.raises(SystemExit):
        gate.main(["lock", "--uploaded-prior-to", "2026-10-01T00:00:00Z"])


def test_ctrl_c_on_the_laptop_still_stops_and_removes_the_run(
    laptop: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del laptop
    fake = _FakeRouter(None, interrupt=True)
    with pytest.raises(KeyboardInterrupt):
        _main(["router-gate", "--label", LABEL], fake, monkeypatch)
    assert fake.kinds == ["probe", "mkrun", "courier", "upload", "start", "clean"]
    assert fake.calls[-1][-1] == gate.remote_command(
        gate._e18_command(RUN, fake.courier_sha, "clean")
    )


def test_a_run_whose_name_never_came_back_is_left_to_the_sweep(
    laptop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    del laptop
    fake = _FakeRouter(None, named="garbage")
    assert _main(["router-gate", "--label", LABEL], fake, monkeypatch) == EXIT_INFRA
    assert fake.kinds == ["probe", "mkrun"]
    assert "a later run removes what is left" in capsys.readouterr().out


def test_the_spot_check_on_the_router_needs_its_part_setup() -> None:
    names = ("snapshot", "venv", "tree-spot", "install-spot", *gate.SPOT_STEPS)
    steps: dict[str, dict[str, object]] = {name: {"exit": 0} for name in names}
    steps["pytest-spot"] = {"exit": 0, "report": PASSING}
    result = {"machine": "aarch64", "steps": steps}
    assert gate.router_findings(RouterJob("arm64"), result) == []
    del steps["install-spot"]
    assert "step install-spot did not run" in gate.router_findings(RouterJob("arm64"), result)


# --- no jail on the test container -------------------------------------------------------------
def test_no_jail_remains_for_the_test_container() -> None:
    """The user-namespace jail of the first runs made every root-owned path read as uid 65534
    (about 370 vault tests failed for that alone); the test container holds no product data."""
    source = (PROJECT_ROOT / "scripts" / "linux_gate.py").read_text(encoding="utf-8")
    for word in ("unshare", "CLONE_NEWUSER", "uid_map", "RLIMIT_DATA", "router-part"):
        assert word not in source
    assert gate.PART_SETUP == ("tree", "install")


def test_the_result_of_a_router_run_normalises_its_run_directory_in_fingerprints() -> None:
    line = f"E   FileNotFoundError: /data/test-runs/{RUN}/scratch/basetemp/x"
    assert gate.failure_lines(line) == ["E   FileNotFoundError: <tmp>"]
    line = "E   StoreError: /data/s/B/basetemp/test_x0/core.db"  # a part's private directory
    assert gate.failure_lines(line) == ["E   StoreError: <tmp>"]


# Closed opt-in native Root-control DATA orchestration; no Root authority is mocked into a leg.
@pytest.mark.parametrize("leg", ["A", "B"])
def test_router_root_control_roundtrips_only_its_closed_case(tmp_path: Path, leg: str) -> None:
    job = RouterJob("pytest", leg, root_control="si9-fd3")
    document = gate.job_document(LABEL, job, venv=KEY) | {"files": 2}
    target = tmp_path / "job.json"
    target.write_text(json.dumps(document), encoding="utf-8")
    loaded, count, key = gate.load_job(target)
    assert loaded == job
    assert count == 2
    assert key == KEY
    assert job.args == ()
    assert RouterJob("pytest", leg).root_control == ""


@pytest.mark.parametrize(
    ("mode", "leg", "args", "case"),
    [
        ("pytest", "A", (), "exec"),
        ("pytest", "B", ("tests/unit/a.py",), "si9-fd3"),
        ("arm64", "", (), "si9-fd3"),
        ("legs", "", (), "si9-fd3"),
    ],
)
def test_root_control_never_accepts_a_caller_command_or_mixed_job(
    mode: str,
    leg: str,
    args: tuple[str, ...],
    case: str,
) -> None:
    with pytest.raises(UsageError):
        RouterJob(mode, leg, args, case)


def test_closed_root_dispatch_never_builds_or_executes_cached_venv(tmp_path: Path) -> None:
    base = tmp_path / "run"
    scripts = base / "work/scripts"
    scripts.mkdir(parents=True)
    for name in ("linux_gate.py", "linux_si9_root_control.py"):
        (scripts / name).write_bytes(b"# DATA orchestration fixture, never executed\n")
    calls: list[tuple[list[str], dict[str, str], Path, tuple[int, ...]]] = []

    def child(
        argv: Sequence[str],
        environment: Mapping[str, str],
        cwd: Path,
        keep_fds: Sequence[int],
    ) -> tuple[int, dict[str, Any] | None, str]:
        calls.append((list(argv), dict(environment), cwd, tuple(keep_fds)))
        return 0, {"root_control": {"DATA": True}}, ""

    def no_build(
        _target: Path,
        _work: Path,
        _environment: Mapping[str, str],
    ) -> tuple[int, str]:
        pytest.fail("Root control must not touch the cached venv")

    result = gate._router_job(
        base,
        (RouterJob("pytest", "A", root_control="si9-fd3"), 2, KEY),
        venvs=tmp_path / "venvs",
        private=tmp_path / "private",
        build=no_build,
        child=child,
        keep_fds=(77,),
    )
    assert calls == [
        (
            [gate.ROUTER_PYTHON, "-I", str(scripts / "linux_si9_root_control.py"), "si9-fd3"],
            {"PATH": gate.ROUTER_SYSTEM_PATH, "LANG": "C.UTF-8"},
            base,
            (77,),
        )
    ]
    assert "venv" not in result["steps"]
    assert set(result["steps"]) == {"snapshot", "root-control", "snapshot-after"}
    assert gate.root_control_findings(result)  # DATA is never native acceptance.


@pytest.mark.parametrize("leg", ["A", "B"])
def test_official_router_entry_has_only_the_named_root_control(leg: str) -> None:
    parsed = gate._parser().parse_args(["router-pytest", "--leg", leg, "--root-control", "si9-fd3"])
    assert gate._router_job_of(parsed) == RouterJob("pytest", leg, root_control="si9-fd3")
    with pytest.raises(SystemExit) as refused:
        gate._parser().parse_args(["router-pytest", "--leg", leg, "--root-control", "exec"])
    assert refused.value.code == 2


@pytest.mark.parametrize("leg", ["A", "B"])
def test_closed_root_job_preserves_outer_router_envelope_and_result_lifetime(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    leg: str,
) -> None:
    """Whole outer orchestration with a DATA child, never a native Root approval."""
    job = RouterJob("pytest", leg, root_control="si9-fd3")
    tree = tmp_path / "tree"
    (tree / "scripts").mkdir(parents=True)
    names = [*gate.IMAGE_LOCKS, "scripts/linux_gate.py", "scripts/linux_si9_root_control.py"]
    for name in names:
        (tree / name).write_bytes(b"# DATA orchestration fixture, never executed\n")
    runs = tmp_path / "runs"
    base = runs / RUN
    base.mkdir(parents=True)
    document = gate.job_document(LABEL, job, venv=gate.venv_key(tree))
    gate.write_pack(tree, names, base / gate.ROUTER_PACK, document)
    with tarfile.open(base / gate.ROUTER_PACK) as archive:
        archive.extractall(base, filter="data")
    calls: list[list[str]] = []

    def child(
        argv: Sequence[str],
        _environment: Mapping[str, str],
        cwd: Path,
        keep_fds: Sequence[int],
    ) -> tuple[int, dict[str, Any] | None, str]:
        calls.append(list(argv))
        assert cwd == base
        assert len(keep_fds) == 1
        return 0, {"root_control": {"DATA": True}}, ""

    side = _side(runs, tmp_path / "venvs", child=child)
    assert gate.router_inner_main(RUN, side) == EXIT_GREEN
    result = json.loads((base / gate.ROUTER_RESULT).read_text(encoding="utf-8"))
    assert result["router"] == {"run": RUN, "stale_lock": "", "swept": []}
    assert result["complete"] is True
    assert result["root_control"] == {"DATA": True}
    assert calls == [
        [gate.ROUTER_PYTHON, "-I", str(base / "work/scripts/linux_si9_root_control.py"), "si9-fd3"]
    ]
    assert (runs / gate.ROUTER_LOCK_NAME).read_bytes() == b""
    assert not (tmp_path / "venvs").exists()
    assert gate.find_result(capsys.readouterr().out) == result
    assert gate.root_control_findings(
        result
    )  # Successful DATA orchestration is not native evidence.


@pytest.mark.parametrize("suffix", ["", "a" * 31, "A" * 32, "a" * 33, "../" + "a" * 32])
def test_installed_role_run_names_are_closed(suffix: str) -> None:
    with pytest.raises(UsageError):
        gate.validate_root_role_run("L1--role-" + suffix)


def test_dead_installed_role_record_never_adopts_or_purges_protected_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DATA filesystem/lock mechanics: a released lock is not Root source authority."""
    root_run = gate.validate_root_role_run("L1--role-" + "a" * 32)
    # DATA seam: this same-UID fixture is not a native Root namespace qualification.
    checked: list[str] = []

    def absent(record: Mapping[str, Any]) -> bool:
        checked.append(str(record.get("run", "")))
        return False

    monkeypatch.setattr(gate, "_root_role_uncertain", absent)
    runs = tmp_path / "runs"
    scratch = tmp_path / "scratch"
    private = tmp_path / "private"
    runs.mkdir()
    protected = scratch / "linux-gate-installed-role" / root_run
    protected.mkdir(parents=True)
    result = protected / "result.json"
    result.write_bytes(b"retained-result")
    (runs / gate.ROUTER_LOCK_NAME).write_text(
        json.dumps({"run": root_run, "pid": 2**22}), encoding="utf-8"
    )
    lock = RouterLock.acquire(runs, RUN)
    try:
        assert lock.stale == root_run
        assert checked == [root_run]
        assert not gate.remove_stale_run(runs, lock.stale, RUN)
        assert gate.sweep_runs(runs, RUN) == []
        assert result.read_bytes() == b"retained-result"
    finally:
        lock.release()
    # The inner has released the shared lock, but the host has not fetched yet.
    private.mkdir()
    control = scratch / gate.ROUTER_CONTROL
    control.mkdir()
    assert gate.clean_scratch(runs, scratch, private, RUN) == [str(private), str(control)]
    assert result.read_bytes() == b"retained-result"
    assert not private.exists()
    assert not control.exists()


def test_live_installed_role_record_keeps_ordinary_queue_busy(tmp_path: Path) -> None:
    root_run = gate.validate_root_role_run("L1--role-" + "b" * 32)
    sleeper = _sleeper()
    try:
        start = gate.process_start(sleeper.pid)
        assert start is not None
        record = {"run": root_run, "pid": 2**22, "pgid": sleeper.pid, "leader_start": start}
        (tmp_path / gate.ROUTER_LOCK_NAME).write_text(json.dumps(record), encoding="utf-8")
        with pytest.raises(RouterBusyError) as caught:
            RouterLock.acquire(tmp_path, RUN)
        assert caught.value.holder["run"] == root_run
    finally:
        sleeper.kill()
        sleeper.wait()


def test_installed_role_staging_command_never_executes_uploaded_or_uid_cached_source() -> None:
    import ast  # noqa: PLC0415 - source-only closed bootstrap contract

    run = "L1--role-" + "c" * 32
    argv = shlex.split(gate.root_role_mkrun_command(run))
    assert argv[:6] == ["exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c"]
    assert argv[6:] == [gate._ROOT_ROLE_MKRUN, run]
    tree = ast.parse(argv[6])
    imports = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert imports == {"json", "os", "re", "stat", "sys"}
    assert not any(
        isinstance(node, (ast.ImportFrom, ast.FunctionDef, ast.ClassDef)) for node in ast.walk(tree)
    )
    strings = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    assert "scratch" in strings
    assert "linux-gate-installed-role" in strings
    assert not any("/data/" in value or "execve" in value or "pip" in value for value in strings)
    calls = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert {"open", "fstat", "stat", "mkdir", "fsync", "close"} <= calls
    assert not ({"chown", "chmod", "unlink", "rmdir", "rmtree", "system", "execve"} & calls)
    assert any(isinstance(node, ast.Try) and node.finalbody for node in ast.walk(tree))
    assert "O_NOFOLLOW" in argv[6]
    assert "ROOT_ROLE_STAGING_FD_RETIREMENT_UNCONFIRMED" in strings


@pytest.mark.parametrize("run", ["../escape", RUN, "a--role-" + "c" * 32 + ";id"])
def test_installed_role_staging_command_refuses_nonclosed_names(run: str) -> None:
    with pytest.raises(UsageError):
        gate.root_role_mkrun_command(run)


def test_installed_role_initial_unpack_is_hash_bound_before_fixed_exec() -> None:
    import ast  # noqa: PLC0415 - inspect, never execute, the Root bootstrap

    run = "L1--role-" + "d" * 32
    argv = shlex.split(gate.root_role_start_command(run, "e" * 64, 1, 2))
    assert argv[:6] == ["exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c"]
    assert argv[6:] == [gate._ROOT_ROLE_START, run, "e" * 64, "1", "2"]
    tree = ast.parse(argv[6])
    compile(tree, "<trusted-root-role-start>", "exec")
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    attributed = {node.func.attr for node in calls if isinstance(node.func, ast.Attribute)}
    assert {
        "timerfd_create",
        "timerfd_settime_ns",
        "fstat",
        "stat",
        "fsync",
        "execve",
    } <= attributed
    assert not ({"extract", "extractall", "chown", "rmtree", "system", "monotonic_ns"} & attributed)
    arms = [
        node
        for node in calls
        if isinstance(node.func, ast.Attribute) and node.func.attr == "timerfd_settime_ns"
    ]
    assert len(arms) == 1
    keywords = {item.arg: item.value for item in arms[0].keywords}
    assert ast.dump(keywords["initial"]) == ast.dump(
        ast.parse("role_seconds * 1000000000", mode="eval").body
    )
    assert ast.literal_eval(keywords["interval"]) == 0
    selected = next(
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "role_seconds" for target in node.targets
        )
    )
    assert ast.dump(selected) == ast.dump(ast.parse("1200 if ttl_case else 180", mode="eval").body)
    ttl_argv = shlex.split(
        gate.root_role_start_command(run, "e" * 64, 1, 2, case=gate.BRAIN_SIGNIN_TTL_NATIVE_CASE)
    )
    assert ttl_argv[6:-1] == argv[6:]
    assert ttl_argv[-1] == "brain-b6-signin-ttl"
    strings = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    assert {"snapshot.tar.gz", "payload.tar.gz", "binding.json", "role-payload.json"} <= strings
    assert "router-role-inner" in strings
    assert not any("/data/test-venv" in item for item in strings)
    assert "O_NOFOLLOW" in argv[6]
    assert "sha256(source_pack).hexdigest()" in argv[6]
    assert argv[6].index('unpack(parent, "source"') < argv[6].index("os.execve(")
    assert argv[6].index('unpack(parent, "payload"') < argv[6].index("os.execve(")


@pytest.mark.parametrize("digest", ["", "e" * 63, "E" * 64, "../" + "e" * 64])
def test_installed_role_initial_unpack_refuses_nonhash_bindings(digest: str) -> None:
    with pytest.raises(UsageError):
        gate.root_role_start_command("L1--role-" + "d" * 32, digest, 1, 2)


def test_installed_role_host_artifact_rejects_link_without_reading_target(tmp_path: Path) -> None:
    target = tmp_path / "public-fixture"
    target.write_bytes(b"public fixture bytes")
    link = tmp_path / "artifact.whl"
    link.symlink_to(target)
    with pytest.raises(gate.InfraError, match="artifact identity refused"):
        gate._role_host_artifact(link, 128)
    assert target.read_bytes() == b"public fixture bytes"


def test_installed_role_host_artifact_is_bounded_and_requires_one_native_link(
    tmp_path: Path,
) -> None:
    path = tmp_path / "public-artifact.whl"
    path.write_bytes(b"public")
    assert gate._role_host_artifact(path, 6) == b"public"
    with pytest.raises(gate.InfraError, match="artifact identity refused"):
        gate._role_host_artifact(path, 5)
    linked = tmp_path / "second-link"
    os.link(path, linked)
    with pytest.raises(gate.InfraError, match="artifact identity refused"):
        gate._role_host_artifact(path, 6)
    assert linked.read_bytes() == b"public"


def test_installed_role_courier_reads_only_original_governed_pack_bytes(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "sample.py").write_bytes(b"public source\n")
    pack = tmp_path / "source.tar.gz"
    counts = gate.write_pack(source, ["sample.py"], pack, {"public": "DATA"})
    found, rows = gate._role_pack_inputs(pack)
    assert counts["files"] == 1
    assert found == {"sample.py": b"public source\n"}
    assert set(rows) == {"work/sample.py", "job.json"}
    assert json.loads(rows["job.json"]) == {"public": "DATA", "files": 1}


@pytest.mark.parametrize(
    "name",
    [
        "../escape",
        "/absolute",
        "work/../escape",
        "work/.env",
        "work/account.key",
        "work/bootstrap.toml",
        "outside.py",
        "work/.git/config",
    ],
)
def test_installed_role_courier_refuses_non_governed_source_names(
    tmp_path: Path, name: str
) -> None:
    pack = tmp_path / "source.tar.gz"
    with tarfile.open(pack, "w:gz") as archive:
        item = tarfile.TarInfo(name)
        item.size = 1
        archive.addfile(item, io.BytesIO(b"x"))
    with pytest.raises(gate.InfraError):
        gate._role_pack_inputs(pack)


@pytest.mark.parametrize("kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE])
def test_installed_role_courier_refuses_tar_links_and_special_entries(
    tmp_path: Path, kind: bytes
) -> None:
    pack = tmp_path / "source.tar.gz"
    with tarfile.open(pack, "w:gz") as archive:
        item = tarfile.TarInfo("work/sample.py")
        item.type = kind
        if kind in {tarfile.SYMTYPE, tarfile.LNKTYPE}:
            item.linkname = "outside"
        archive.addfile(item)
    with pytest.raises(gate.InfraError):
        gate._role_pack_inputs(pack)


def test_installed_role_courier_refuses_duplicate_source_rows(tmp_path: Path) -> None:
    pack = tmp_path / "source.tar.gz"
    with tarfile.open(pack, "w:gz") as archive:
        for _ in range(2):
            item = tarfile.TarInfo("work/sample.py")
            item.size = 1
            archive.addfile(item, io.BytesIO(b"x"))
    with pytest.raises(gate.InfraError):
        gate._role_pack_inputs(pack)


def test_installed_role_uncertainty_lookup_never_opens_for_an_ordinary_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected(*_args: object, **_kwargs: object) -> int:
        raise AssertionError("ordinary record must not inspect the Root namespace")

    monkeypatch.setattr("scripts.linux_gate.os.open", unexpected)
    assert not gate._root_role_uncertain({"run": RUN})
    assert not gate._root_role_uncertain({"run": "../escape"})
    assert not gate._root_role_uncertain({"run": None})


@pytest.mark.parametrize(
    "fault", [PermissionError("DATA"), OSError("DATA"), gate.InfraError("DATA")]
)
def test_installed_role_uncertainty_never_converts_unreadable_ancestors_into_absence(
    monkeypatch: pytest.MonkeyPatch,
    fault: Exception,
) -> None:
    def unavailable(_run: str) -> None:
        raise fault

    monkeypatch.setattr(gate, "_RootRoleScope", unavailable)
    assert gate._root_role_uncertain({"run": "L1--role-" + "d" * 32})


def test_installed_role_uncertainty_keeps_a_free_lock_busy_with_an_actual_other_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Actual own child/session; the private Root marker is a declared UNKNOWN DATA seam."""
    sleeper = _sleeper()
    run = gate.validate_root_role_run("L1--role-" + "e" * 32)
    record = {"run": run, "pid": 2**22, "pgid": 2**22, "leader_start": 1}
    raw = json.dumps(record).encode("ascii")
    (tmp_path / gate.ROUTER_LOCK_NAME).write_bytes(raw)
    checked: list[str] = []

    def unknown(observed: Mapping[str, Any]) -> bool:
        checked.append(str(observed["run"]))
        return True

    monkeypatch.setattr(gate, "_root_role_uncertain", unknown)
    try:
        assert os.getpgid(sleeper.pid) == sleeper.pid
        assert not gate.group_alive(record)
        with pytest.raises(RouterBusyError) as caught:
            RouterLock.acquire(tmp_path, RUN)
        assert caught.value.holder == record
        assert checked == [run]
        assert (tmp_path / gate.ROUTER_LOCK_NAME).read_bytes() == raw
        assert sleeper.poll() is None
    finally:
        sleeper.kill()
        sleeper.wait()


def test_installed_role_marker_unlink_failure_preserves_actual_owned_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Actual same-UID file/FD plus unlink-error DATA seam; not native Root authority."""
    path = tmp_path / gate.ROOT_ROLE_FENCE
    raw = b"public marker DATA"
    path.write_bytes(raw)
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    identity = gate._RootRoleFence.stat_identity(os.fstat(fd))
    calls: list[str] = []

    def refused(name: str, *, dir_fd: int) -> None:
        assert name == gate.ROOT_ROLE_FENCE
        assert dir_fd == parent
        calls.append(name)
        raise OSError("declared DATA unlink failure")

    monkeypatch.setattr("scripts.linux_gate.os.unlink", refused)
    try:
        with pytest.raises(OSError, match="declared DATA unlink failure"):
            gate._root_role_remove_marker(parent, fd, identity, raw)
        assert calls == [gate.ROOT_ROLE_FENCE]
        assert path.read_bytes() == raw
        assert gate._RootRoleFence.stat_identity(os.fstat(fd)) == identity
    finally:
        os.close(fd)
        os.close(parent)


def test_installed_role_marker_replacement_is_not_unlinked(tmp_path: Path) -> None:
    """The native old FD cannot authorize removal of a replacement inode."""
    path = tmp_path / gate.ROOT_ROLE_FENCE
    path.write_bytes(b"old DATA")
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    identity = gate._RootRoleFence.stat_identity(os.fstat(fd))
    path.rename(tmp_path / "retained-old")
    path.write_bytes(b"foreign replacement DATA")
    try:
        with pytest.raises(gate.InfraError, match="changed before retirement"):
            gate._root_role_remove_marker(parent, fd, identity, b"old DATA")
        assert path.read_bytes() == b"foreign replacement DATA"
        assert (tmp_path / "retained-old").read_bytes() == b"old DATA"
    finally:
        os.close(fd)
        os.close(parent)


def test_installed_role_cleanup_command_has_only_closed_native_identity_inputs() -> None:
    """DATA command grammar only; this does not establish Root custody."""
    run = "L1--role-" + "d" * 32
    argv = shlex.split(gate.root_role_clean_command(run, 1, 2, "e" * 64))
    assert argv[:6] == ["exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c"]
    assert argv[6] == gate._ROOT_ROLE_CLEAN
    assert argv[7:] == [run, "1", "2", "e" * 64]
    compile(argv[6], "<closed-role-cleanup>", "exec")


@pytest.mark.parametrize(("dev", "ino"), [(True, 2), (1, True), (-1, 2), (1, 0)])
def test_installed_role_cleanup_refuses_non_native_creation_identity(dev: int, ino: int) -> None:
    with pytest.raises(gate.UsageError, match="creation identity"):
        gate.root_role_clean_command("L1--role-" + "d" * 32, dev, ino, "e" * 64)


def test_installed_role_public_parser_does_not_offer_root_commands_or_paths() -> None:
    args = gate._parser().parse_args(
        ["router-pytest", "--leg", "A", "--root-control", "sbox-installed-role"]
    )
    job = gate._router_job_of(args)
    assert job == gate.RouterJob("pytest", "A", (), "sbox-installed-role")
    assert job.step == "root-control-sbox-installed-role"
    with pytest.raises(gate.UsageError):
        gate.RouterJob("pytest", "A", ("scripts/anything.py",), "sbox-installed-role")


def test_installed_role_creation_reply_rejects_bool_alias_and_extra_authority() -> None:
    run = "L1--role-" + "d" * 32
    body = {"format": "linux-gate.role-staging.v1", "run": run, "dev": True, "ino": 2}
    with pytest.raises(gate.InfraError):
        gate._root_role_stage_reply(json.dumps(body), run)
    body["dev"] = 1
    body["approved"] = True
    with pytest.raises(gate.InfraError):
        gate._root_role_stage_reply(json.dumps(body), run)


def test_installed_role_outer_dispatch_records_infra_without_accepting_a_pytest_leg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DATA failure seam exercises the real outer dispatch and summary writer."""
    directory = tmp_path / "result"
    directory.mkdir()
    monkeypatch.setattr(gate, "_root_role_cache", lambda: tmp_path)
    monkeypatch.setattr(gate, "new_run_directory", lambda *_args: directory)
    seen: list[str] = []

    def failed(*_args: object) -> Any:
        seen.append("installed")
        raise gate.InfraError("DATA unavailable")

    def ordinary(*_args: object) -> Any:
        pytest.fail("new Root purpose reached the ordinary UID1000 runner")

    monkeypatch.setattr(gate, "_router_role_run", failed)
    monkeypatch.setattr(gate, "_router_run", ordinary)
    link = gate.RouterLink(TARGET, "ssh", "scp", cast("gate.RouterRunner", ordinary))
    code = gate.router_main("L1", gate.RouterJob("pytest", "A", (), "sbox-installed-role"), link)
    summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    assert code == gate.EXIT_INFRA
    assert seen == ["installed"]
    assert summary == {
        "verdict": "INFRA",
        "qualification": "UNQUALIFIED",
        "error_class": "InfraError",
        "native_case": "sbox-installed-role",
        "pytest_leg_accepted": False,
        "phase_accepted": False,
        "head": gate.git_head(),
        "target": gate.target_record(TARGET),  # an INFRA result names its container
    }


def test_installed_role_final_retirement_attempts_all_independent_resources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DATA cleanup fault seam; no descriptor, Root owner or ECHILD proof is fabricated."""
    seen: list[str] = []

    class BrokenFence:
        def close(self) -> None:
            seen.append("fence")
            raise OSError("DATA close refusal")

    class BrokenScope:
        def close(self) -> None:
            seen.append("scope")
            raise gate.InfraError("DATA scope refusal")

    def release(*_args: object) -> None:
        seen.append("lock")
        raise gate.InfraError("DATA uncertain marker")

    def close(fd: int) -> None:
        assert fd == 3
        seen.append("timer")
        raise OSError("DATA timer refusal")

    monkeypatch.setattr(gate, "_root_role_release", release)
    monkeypatch.setattr(os, "close", close)
    with pytest.raises(gate.InfraError, match="final retirement is unconfirmed"):
        gate._root_role_inner_retire(
            cast("gate._RootRoleFence", BrokenFence()),
            cast("gate.RouterLock", object()),
            cast("gate._RootRoleScope", BrokenScope()),
            "L1--role-" + "d" * 32,
        )
    assert seen == ["fence", "lock", "scope", "timer"]


def _installed_role_data_report() -> tuple[dict[str, Any], dict[str, Any]]:
    """Closed codec DATA, never a native peer, source or installation receipt."""
    inputs: dict[str, Any] = {
        "head": "a" * 40,
        "source_sha256": "b" * 64,
        "source_files": 10,
        "package_files": 2,
    }
    report: dict[str, Any] = {
        "format": "linux-gate.root-control.sbox-installed-role.v1",
        "case": "sbox-installed-role",
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": 123,
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs["head"],
        "source_sha256": inputs["source_sha256"],
        "source_files": 10,
        "package_files": 2,
        "payload_files": 7,
        "oracle_ast_sha256": "47d167bf0bb6e7627a649dddf55a26d61a64c9144e4915cc2d128e6b016256fd",
        "oracle_assertions": 18,
        "oracle_wait_status": 0,
        "source_before_after_held": True,
        "cleanup": "COMPLETE",
        "removed_prefixes": [
            "/run/trader-image-control",
            "/run/sbox-local",
            "/opt/sbox-bootstrap",
            "/opt/bootstrap",
            "/opt/wheels",
            "/usr/local/lib/trader-vps",
        ],
        "runtime_fixture_precreated": True,
        "product_runtime_creation_accepted": False,
        "slot_or_initialization_accepted": False,
        "final_arm_image_accepted": False,
    }
    result = {
        "complete": True,
        "machine": "aarch64",
        "root_control": report,
        "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
        "root_control_source": {
            name: hashlib.sha256((gate.ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in ("linux_gate.py", "linux_si9_root_control.py")
        },
    }
    return result, inputs


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("root_pid", True),
        ("oracle_assertions", 17),
        ("cleanup", "UNCONFIRMED"),
        ("source_files", True),
        ("final_arm_image_accepted", True),
        ("product_runtime_creation_accepted", True),
        ("slot_or_initialization_accepted", True),
        ("machine", "x86_64"),
        ("oracle_wait_status", 256),
        ("payload_files", 6),
    ],
)
def test_installed_role_judge_keeps_exact_component_boundaries(field: str, bad: object) -> None:
    result, inputs = _installed_role_data_report()
    assert gate.root_role_findings(result, inputs) == []  # Codec conformance only.
    result["root_control"][field] = bad
    assert gate.root_role_findings(result, inputs)


def test_installed_role_judge_refuses_missing_step_and_changed_source() -> None:
    result, inputs = _installed_role_data_report()
    del result["steps"]["snapshot-after"]
    assert gate.root_role_findings(result, inputs)
    result, inputs = _installed_role_data_report()
    result["root_control_source"]["linux_si9_root_control.py"] = "0" * 64
    assert gate.root_role_findings(result, inputs)


def test_installed_role_postfetch_cleanup_cannot_signal_or_retire_physical_children() -> None:
    tree = ast.parse(gate._ROOT_ROLE_CLEAN)
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert not any(
        isinstance(node.func, ast.Attribute)
        and node.func.attr in {"kill", "killpg", "pidfd_send_signal", "waitpid", "waitid"}
        for node in calls
    )
    owner = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "require_retired_owner"
    )
    assert any(
        isinstance(node, ast.If)
        and isinstance(node.test, ast.UnaryOp)
        and any(
            isinstance(item, ast.Call)
            and isinstance(item.func, ast.Name)
            and item.func.id == "refuse"
            for item in ast.walk(node)
        )
        for node in ast.walk(owner)
    )


def test_installed_role_current_producer_rejects_duplicate_fields() -> None:
    with pytest.raises(gate.InfraError, match="duplicate producer field"):
        gate._role_record_pairs([("source_head", "a" * 40), ("source_head", "b" * 40)])


@pytest.mark.parametrize(
    "target",
    [
        {"python": "cp314", "platform": "manylinux_2_41_x86_64"},
        {"python": "cp314", "platform": "manylinux_2_41_aarch64", "approved": True},
    ],
)
def test_installed_role_current_packet_rejects_foreign_or_expanded_target(
    tmp_path: Path, target: dict[str, Any]
) -> None:
    packet = (
        tmp_path
        / "p6-full-closure/sbox-role-installed-cohort-20261106/packet-arm-namespace-current-v1"
    )
    packet.mkdir(parents=True)
    body = {
        "format": "trader.sbox-role-artifacts.v2",
        "source_head": "a" * 40,
        "source_zip_sha256": "b" * 64,
        "source_inventory_sha256": "c" * 64,
        "source_files": 1,
        "inputs": {},
        "target": target,
        "files": {},
    }
    (packet / "ARTIFACT_PACKET.json").write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(gate.InfraError, match="producer grammar"):
        gate._role_fresh_artifacts({}, tmp_path)


def _captured_distribution_source() -> dict[str, bytes]:
    """Actual audited helper bytes plus minimal distribution DATA, no installed/native claim."""
    source = {
        name: (gate.ROOT / name).read_bytes()
        for name in ("scripts/deploy/build_sbox_bootstrap.py", "deploy/router/release_manifest.py")
    }
    source.update(
        {
            "src/trader_safebox/" + name: b"# distribution DATA only\n"
            for name in ("__init__.py", "bootstrap.py", "sbx.py", "data/MANIFEST.toml")
        }
    )
    return source


def test_captured_distribution_ignores_valid_stale_timestamp_pyc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _captured_distribution_source()
    for relative in ("scripts/deploy/build_sbox_bootstrap.py", "deploy/router/release_manifest.py"):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        captured = source[relative]
        attack = b'raise RuntimeError("UNQUALIFIED_PYC_EXECUTED")\n'
        path.write_bytes(attack + b" " * (len(captured) - len(attack)))
        stamp = 1600000000
        os.utime(path, (stamp, stamp))
        compiled = py_compile.compile(str(path), doraise=True)
        assert compiled is not None
        cache = Path(compiled)
        path.write_bytes(captured)
        os.utime(path, (stamp, stamp))
        header = cache.read_bytes()[:16]
        assert header[:4] == importlib.util.MAGIC_NUMBER
        assert int.from_bytes(header[4:8], "little") == 0
        assert int.from_bytes(header[8:12], "little") == stamp
        assert int.from_bytes(header[12:16], "little") == len(captured)
        spec = importlib.util.spec_from_file_location("_unqualified_pyc_control", path)
        assert spec is not None
        assert spec.loader is not None
        with pytest.raises(RuntimeError, match="UNQUALIFIED_PYC_EXECUTED"):
            spec.loader.exec_module(importlib.util.module_from_spec(spec))
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    # Real existing production verifier API must execute the captured helpers,
    # reach distribution validation, then refuse absent artifacts. No wheel is approved.
    with pytest.raises(KeyError, match="trader_safebox_bootstrap"):
        gate._role_verify_distributions(source, {})


@pytest.mark.parametrize("state", ["missing", "replaced", "symlink"])
def test_captured_distribution_never_reopens_helper_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    source = _captured_distribution_source()
    foreign = tmp_path / "foreign.py"
    foreign.write_bytes(b'raise RuntimeError("UNQUALIFIED_PATH_EXECUTED")\n')
    for relative in ("scripts/deploy/build_sbox_bootstrap.py", "deploy/router/release_manifest.py"):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if state == "replaced":
            path.write_bytes(foreign.read_bytes())
        elif state == "symlink":
            path.symlink_to(foreign)
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    with pytest.raises(KeyError, match="trader_safebox_bootstrap"):
        gate._role_verify_distributions(source, {})


@pytest.mark.parametrize("failed", [False, True])
def test_captured_helper_restores_exact_prior_module_even_on_execution_failure(
    failed: bool,
) -> None:
    name = "_role_wheel_verifier"
    original = sys.modules.get(name)
    prior = ModuleType(name)
    sys.modules[name] = prior
    data = b"from dataclasses import dataclass\n@dataclass\nclass Value:\n    field: int\n"
    if failed:
        data += b'raise RuntimeError("DATA_EXECUTION_FAILURE")\n'
    try:
        if failed:
            with pytest.raises(RuntimeError, match="DATA_EXECUTION_FAILURE"):
                gate._role_captured_helper("deploy/router/release_manifest.py", data)
        else:
            module = gate._role_captured_helper("deploy/router/release_manifest.py", data)
            assert module is not prior
            assert module.Value(7).field == 7
        assert sys.modules[name] is prior
    finally:
        if original is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = original


@pytest.mark.parametrize("statement", [b"import trader\n", b"from . import source\n"])
def test_captured_helper_refuses_unowned_import_closure(statement: bytes) -> None:
    previous = sys.modules.get("_role_pure_builder")
    with pytest.raises(gate.InfraError, match="dependency refused"):
        gate._role_captured_helper("scripts/deploy/build_sbox_bootstrap.py", statement)
    assert sys.modules.get("_role_pure_builder") is previous


def _captured_portal_sources() -> dict[str, bytes]:
    return {
        name: (PROJECT_ROOT / name).read_bytes()
        for name in (
            "deploy/router/release_manifest.py",
            "scripts/deploy/portal_assets.py",
            "scripts/deploy/build_bundle.py",
            "scripts/deploy/build_sbox_bootstrap.py",
            "scripts/deploy/build_image_context.py",
        )
    }


def test_release_captured_portal_and_bundle_use_real_closed_package_qualification(
    held_source: dict[str, bytes],
) -> None:
    """Captured source + actual frontend byte DATA, no backend/native/installed acceptance."""
    source = _captured_portal_sources()
    verifier, builder, _context = control._release_modules(gate, source)
    snapshot = builder.snapshot_of(held_source, None, dirty=True)
    package = expected(held_source)
    assert builder.project_package_files(dict(snapshot.files)) == package
    archive = wheel(snapshot, package)
    target = verifier.Target("cp314", "manylinux_2_41_aarch64")
    name = "trader_desktop-0.0.0.dev0-py3-none-any.whl"
    assert builder.qualify_project(snapshot, name, archive, target) == builder.project_of(snapshot)
    omitted = {
        path: data
        for path, data in package.items()
        if path != "trader_dash/static/portal/index.html"
    }
    with pytest.raises(verifier.BundleError, match="package bytes differ"):
        builder.qualify_project(snapshot, name, wheel(snapshot, omitted), target)


@pytest.mark.parametrize(
    "relative", ["scripts/deploy/portal_assets.py", "scripts/deploy/build_bundle.py"]
)
@pytest.mark.parametrize("fault", ["omitted", "foreign", "extra"])
def test_release_captured_portal_dependency_binding_is_exact(relative: str, fault: str) -> None:
    source = _captured_portal_sources()
    verifier = gate._role_captured_helper(
        "deploy/router/release_manifest.py", source["deploy/router/release_manifest.py"]
    )
    portal = gate._role_captured_helper(
        "scripts/deploy/portal_assets.py",
        source["scripts/deploy/portal_assets.py"],
        dependencies={"deploy.router.release_manifest": verifier},
    )
    dependencies = {"deploy.router.release_manifest": verifier}
    required = "deploy.router.release_manifest"
    if relative.endswith("build_bundle.py"):
        dependencies["scripts.deploy.portal_assets"] = portal
        required = "scripts.deploy.portal_assets"
    if fault == "omitted":
        del dependencies[required]
    elif fault == "foreign":
        dependencies["foreign.dependency"] = dependencies.pop(required)
    else:
        dependencies["foreign.dependency"] = verifier
    with pytest.raises(gate.InfraError, match="dependency refused"):
        gate._role_captured_helper(relative, source[relative], dependencies=dependencies)


@pytest.mark.parametrize("module", ["subprocess", "socket", "pickle"])
def test_release_captured_portal_keeps_its_closed_stdlib_surface(module: str) -> None:
    source = _captured_portal_sources()
    verifier = gate._role_captured_helper(
        "deploy/router/release_manifest.py", source["deploy/router/release_manifest.py"]
    )
    changed_declared_source = source["scripts/deploy/portal_assets.py"] + (
        "\nimport " + module + "\n"
    ).encode("ascii")
    with pytest.raises(gate.InfraError, match="dependency refused"):
        gate._role_captured_helper(
            "scripts/deploy/portal_assets.py",
            changed_declared_source,
            dependencies={"deploy.router.release_manifest": verifier},
        )


def test_release_captured_source_requires_new_portal_helper_input() -> None:
    source = _captured_portal_sources()
    del source["scripts/deploy/portal_assets.py"]
    with pytest.raises(KeyError, match="portal_assets"):
        control._release_modules(gate, source)


def test_release_courier_refuses_changed_portal_bytes_against_real_captured_pack(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Original archive/source binding; no in-process code replacement/authenticity fence."""
    names = {
        **_captured_portal_sources(),
        "deploy/router/bootstrap.example.toml": (
            PROJECT_ROOT / "deploy/router/bootstrap.example.toml"
        ).read_bytes(),
        "requirements.lock": b"lock DATA",
        "requirements-dev.lock": b"dev DATA",
        "scripts/linux_gate.py": (PROJECT_ROOT / "scripts/linux_gate.py").read_bytes(),
        "scripts/linux_si9_root_control.py": (
            PROJECT_ROOT / "scripts/linux_si9_root_control.py"
        ).read_bytes(),
    }
    _public_git_data(monkeypatch, names)
    pack = tmp_path / "portal-source.tar.gz"
    _counts, sealed, captured = gate._release_public_pack(
        tmp_path, pack, LABEL, RouterJob("pytest", "A", root_control=gate.RELEASE_NATIVE_CASE)
    )
    changed = {
        **captured,
        "scripts/deploy/portal_assets.py": captured["scripts/deploy/portal_assets.py"]
        + b"\n# changed after archive capture\n",
    }
    with pytest.raises(gate.InfraError, match="public source binding refused"):
        gate._release_prepare_courier(tmp_path, pack, sealed, changed)
    assert not (tmp_path / "payload.tar.gz").exists()
    assert not (tmp_path / "role-payload.json").exists()


@pytest.mark.parametrize("state", ["absent", "negative-cache"])
def test_captured_helper_restores_absence_or_negative_import_cache(state: str) -> None:
    name = "_role_pure_builder"
    registered = name in sys.modules
    original = sys.modules.get(name)
    if state == "absent":
        sys.modules.pop(name, None)
    else:
        sys.modules[name] = cast("ModuleType", None)
    try:
        module = gate._role_captured_helper(
            "scripts/deploy/build_sbox_bootstrap.py", b"value = 7\n"
        )
        assert module.value == 7
        assert (name in sys.modules) is (state == "negative-cache")
        assert sys.modules.get(name) is None
    finally:
        if registered:
            sys.modules[name] = cast("ModuleType", original)
        else:
            sys.modules.pop(name, None)


def test_current_courier_provenance_separates_retained_dependencies_from_current_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DATA binding seams only; these bytes are deliberately not installable wheels."""
    staging = tmp_path / "courier"
    staging.mkdir()
    pack = staging / "source.tar.gz"
    pack.write_bytes(b"DATA pack")
    source = {"src/trader_safebox/__init__.py": b"# DATA\n"}
    monkeypatch.setattr(gate, "_role_pack_inputs", lambda _pack: (source, {"work/DATA": b"DATA"}))
    artifacts = dict.fromkeys(
        (
            "safebox.lock",
            "source.json",
            "trader_safebox_bootstrap-0-py3-none-any.whl",
            *gate._ROLE_ARM_WHEELS,
        ),
        b"DATA not a wheel",
    )
    monkeypatch.setattr(gate, "_role_fresh_artifacts", lambda *_args: artifacts)
    monkeypatch.setattr(gate, "_role_git_bytes", lambda *_args: b"a" * 40)
    result = gate._role_prepare_courier(staging, pack, tmp_path)
    assert result["current_producer"] == {
        "format": "trader.sbox-role-artifacts.v2",
        "source_head": "a" * 40,
        "input_files": 4,
    }
    assert result["retained_arm_wheel_sha256"] == gate._ROLE_ARM_WHEELS
    assert not {"producer_head", "producer_packet_sha256", "producer_equal_inputs"} & result.keys()
    assert result["sidecar_files"] == 7


@pytest.fixture
def _host_reader_git_data(monkeypatch: pytest.MonkeyPatch) -> None:
    """Closed public Git DATA for snapshots without .git; no source/Root authority."""
    head = b"a" * 40
    relatives = (
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
        "scripts/deploy/build_image_context.py",
    )
    captured = {name: (PROJECT_ROOT / name).read_bytes() for name in relatives}
    tree, index, blobs = _public_metadata_data(captured)

    def data(*args: str) -> bytes:
        records = {
            ("rev-parse", "HEAD"): head,
            ("rev-parse", head.decode("ascii") + "^{tree}"): b"b" * 40,
            ("ls-tree", "-r", "--full-tree", "-z", head.decode("ascii")): tree,
            ("ls-files", "--stage", "-z"): index,
            ("ls-files", "--cached", "--ignored", "--exclude-standard", "-z"): b"",
            ("ls-files", "--others", "--exclude-standard", "-z"): b"",
        }
        if args in records:
            return records[args]
        if len(args) == 3 and args[:2] == ("cat-file", "blob") and args[2] in blobs:
            return blobs[args[2]]
        raise AssertionError("UNEXPECTED_UNIT_GIT_DATA_REQUEST")

    monkeypatch.setattr(gate, "_role_git_bytes", data)


@pytest.mark.usefixtures("_host_reader_git_data")
def test_host_reader_executes_captured_b10_with_closed_project_dependencies(tmp_path: Path) -> None:
    """Actual local public file/reader; no installed package or native Root approval."""
    names = ("_role_context_reader", "_role_pure_builder", "_role_wheel_verifier")
    before = {name: (name in sys.modules, sys.modules.get(name)) for name in names}
    path_before = tuple(sys.path)
    reader, head = gate._role_windows_artifact_reader()
    public = tmp_path / "public-artifact"
    public.write_bytes(b"public immutable artifact")
    assert len(head) == 40
    assert reader._directory(tmp_path) == tmp_path
    assert reader._read(public, 128) == b"public immutable artifact"
    assert reader.rm.__name__ == "_role_wheel_verifier"
    assert reader.distribution.__module__ == "_role_pure_builder"
    assert {name: (name in sys.modules, sys.modules.get(name)) for name in names} == before
    assert reader.__package__ == "_role_captured"
    assert tuple(sys.path) == path_before


@pytest.mark.usefixtures("_host_reader_git_data")
def test_host_reader_rejects_git_head_change_before_return(monkeypatch: pytest.MonkeyPatch) -> None:
    original = gate._role_git_bytes
    heads = iter((original("rev-parse", "HEAD"), b"b" * 40))

    def changed(*args: str) -> bytes:
        if args == ("rev-parse", "HEAD"):
            return next(heads)
        return original(*args)

    monkeypatch.setattr(gate, "_role_git_bytes", changed)
    with pytest.raises(gate.InfraError, match="Git identity changed"):
        gate._role_windows_artifact_reader()


@pytest.mark.parametrize("dependency", ["missing", "extra"])
def test_host_reader_refuses_unowned_project_imports(dependency: str) -> None:
    owned = {"scripts.deploy.build_sbox_bootstrap": ModuleType("builder")}
    if dependency == "extra":
        owned["deploy.router.release_manifest"] = ModuleType("verifier")
        owned["foreign"] = ModuleType("foreign")
    with pytest.raises(gate.InfraError, match="dependency refused"):
        gate._role_captured_helper(
            "scripts/deploy/build_image_context.py",
            b"from deploy.router import release_manifest as rm\n",
            dependencies=owned,
        )


@pytest.mark.usefixtures("_host_reader_git_data")
def test_host_reader_preserves_native_metadata_and_link_refusals(tmp_path: Path) -> None:
    reader, _head = gate._role_windows_artifact_reader()
    public = tmp_path / "public"
    public.write_bytes(b"immutable")
    with pytest.raises(reader.ContextError):
        reader._read(public, 8)
    alias = tmp_path / "alias"
    os.link(public, alias)
    with pytest.raises(reader.ContextError):
        reader._read(public, 9)
    assert public.read_bytes() == b"immutable"
    assert alias.read_bytes() == b"immutable"


@pytest.mark.parametrize("field", ["creation", "write", "change"])
@pytest.mark.usefixtures("_host_reader_git_data")
def test_host_reader_keeps_native_windows_metadata_change_detection(field: str) -> None:
    """Native metadata representation DATA, not a Windows/Root admission receipt."""
    reader, _head = gate._role_windows_artifact_reader()
    epoch = reader._FILETIME_UNIX_EPOCH
    values = {"creation": epoch + 10, "write": epoch + 20, "change": epoch + 30}
    original = (*values.values(), 0)
    info = SimpleNamespace(
        st_mode=stat.S_IFREG | 0o644,
        st_nlink=1,
        st_size=9,
        st_dev=1,
        st_ino=2,
        st_mtime_ns=2000,
        st_birthtime_ns=1000,
        st_file_attributes=0,
        st_reparse_tag=0,
    )
    first = reader._windows_metadata(info, original, 9)
    values[field] += 1
    modified = (*values.values(), 0)
    if field == "change":
        assert reader._windows_metadata(info, modified, 9) != first
    else:
        with pytest.raises(reader.ContextError, match="metadata correlation refused"):
            reader._windows_metadata(info, modified, 9)


def test_installed_role_data_job_leaf_reaches_real_closed_job_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DATA guard ports only: no native Root, target, namespace or case approval.

    The original loader must open the fixed authenticated job leaf and reject a
    real alternate closed job before any privileged scope/process/case work.
    """
    run = "L1--role-" + "f" * 32
    base = tmp_path / run
    source = base / "source"
    source.mkdir(parents=True)
    document = gate.job_document(
        LABEL, RouterJob("pytest", "A", root_control="si9-fd3"), venv=KEY
    ) | {"files": 2}
    job_path = source / gate.ROUTER_JOB
    job_path.write_text(json.dumps(document), encoding="utf-8")
    loaded: list[Path] = []
    original_loader = gate.load_job

    def actual_loader(path: Path) -> tuple[RouterJob, int, str]:
        loaded.append(path)
        return original_loader(path)

    def no_privileged_work(*_args: object) -> None:
        pytest.fail("DATA closed job must refuse before privileged work")

    monkeypatch.setattr(gate, "ROOT_ROLE_RUNS", str(tmp_path))
    monkeypatch.setattr(gate, "ROOT", source / "work")
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    monkeypatch.setattr(gate, "this_target_problems", list)
    monkeypatch.setattr(gate, "load_job", actual_loader)
    monkeypatch.setattr(gate, "_RootRoleScope", no_privileged_work)
    monkeypatch.setattr(gate, "process_start", no_privileged_work)
    monkeypatch.setattr(gate, "_root_role_module", no_privileged_work)
    with pytest.raises(gate.InfraError, match="installed-role closed job refused"):
        gate.router_role_inner_main(run)
    assert loaded == [job_path]
    assert original_loader(job_path) == (RouterJob("pytest", "A", root_control="si9-fd3"), 2, KEY)
    assert job_path.read_text(encoding="utf-8") == json.dumps(document)


def _metadata_source_fixture() -> dict[str, bytes]:
    """Original public source bytes, never native/image/slot approval."""
    names = {
        "scripts/deploy/build_image_context.py",
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
    }
    names.update(
        "src/trader/adapters/" + venue + "/trade_endpoints.py"
        for venue in ("binance", "bybit", "okx")
    )
    return {name: (gate.ROOT / name).read_bytes() for name in names}


def test_metadata_actual_original_builder_closure_preserves_complete_rows_and_false() -> None:
    source = _metadata_source_fixture()
    raw = gate._role_metadata_artifact(source)
    body = json.loads(raw)
    assert body["format"] == "trader.core-builder-subsets.v1"
    assert [row["venue"] for row in body["registries"]] == ["BINANCE", "BYBIT", "OKX"]
    assert [len(row["rows"]) for row in body["registries"]] == [14, 7, 5]
    assert any(
        row["algo_params_verified"] is False
        for registry in body["registries"]
        for row in registry["rows"]
    )
    assert raw == (
        json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")


@pytest.mark.parametrize("module", ["subprocess", "socket", "pickle"])
def test_metadata_captured_builder_refuses_unclaimed_imports(module: str) -> None:
    source = _metadata_source_fixture()
    source["scripts/deploy/build_image_context.py"] += ("\nimport " + module + "\n").encode("ascii")
    with pytest.raises(gate.InfraError, match="captured helper dependency refused"):
        gate._role_metadata_artifact(source)


def test_metadata_router_job_has_only_closed_distinct_purpose_without_arguments() -> None:
    parsed = gate._parser().parse_args(
        ["router-pytest", "--leg", "A", "--root-control", "sbox-installed-metadata"]
    )
    job = gate._router_job_of(parsed)
    assert job == gate.RouterJob("pytest", "A", (), "sbox-installed-metadata")
    assert job.step == "root-control-sbox-installed-metadata"
    with pytest.raises(gate.UsageError):
        gate.RouterJob("pytest", "A", ("tests/unit",), "sbox-installed-metadata")
    with pytest.raises(gate.UsageError):
        gate.RouterJob("pytest", "A", (), "sbox-installed-metadata-any-command")


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("payload_files", 7),
        ("case", "sbox-installed-role"),
        ("runtime_fixture_precreated", False),
        ("oracle_assertions", True),
    ],
)
def test_metadata_report_does_not_relabel_maintenance_or_accept_approval(
    field: str, bad: object
) -> None:
    result, inputs = _installed_role_data_report()
    report = result["root_control"]
    report.update(
        format="linux-gate.root-control.sbox-installed-metadata.v1",
        case="sbox-installed-metadata",
        payload_files=8,
        oracle_ast_sha256="c85cfddc36f2186cb0f9efe60008c1cbf85cc9c6ed5a179d2ab13b8000d0e538",
        oracle_assertions=15,
    )
    report["removed_prefixes"].insert(0, "/run/trader-sbox-channel")
    assert gate.root_role_findings(result, inputs, metadata=True) == []
    assert gate.root_role_findings(result, inputs)
    report[field] = bad
    assert gate.root_role_findings(result, inputs, metadata=True)


# --- the closed target selector: three test containers, never another host ---------------------
# Root's release of 2026-11-09: trader-test2 and trader-test3 join trader-test, all from the same
# TEST-ONLY image trader-test 0.1.3. DATA orchestration only: no container is reached here.
NO_MANIFEST = "none.json"


def test_the_target_selector_is_closed_and_each_value_is_one_literal_container(
    tmp_path: Path,
) -> None:
    assert gate.ROUTER_DEFAULT_TARGET == "test"
    assert dict(gate.ROUTER_TEST_TARGETS) == {
        "test": ("root@172.31.0.3", "trader-test"),
        "test2": ("root@172.31.0.4", "trader-test2"),
        "test3": ("root@172.31.0.5", "trader-test3"),
    }
    for name, target in TARGETS.items():
        assert gate.validate_target(name) == name
        assert gate.router_target(tmp_path / NO_MANIFEST, name=name) == target
        assert (target.name, target.port, target.identity) == (name, 22, "")
        assert target.hostname == gate.target_hostname(name) == HOSTNAMES[name]
    # The default is unchanged: no --target means trader-test at root@172.31.0.3, as before.
    assert gate.router_target(tmp_path / NO_MANIFEST) == TARGETS["test"] == RouterTarget()
    assert RouterJob("pytest", "A").target == RouterJob("legs").target == "test"


@pytest.mark.parametrize(
    "name",
    ["", "test4", "test1", "TEST", "Test2", " test", "test2 ", "test2\n", "trader-test",
     "trader-test2", "vps", "trader-vps", "root@172.31.0.4", "172.31.0.2", "test,test2", 2, None],
)  # fmt: skip
def test_a_target_outside_the_closed_selector_is_refused(tmp_path: Path, name: object) -> None:
    with pytest.raises(UsageError):
        gate.validate_target(name)
    with pytest.raises(UsageError):
        gate.target_hostname(name)
    with pytest.raises(UsageError):
        RouterJob("pytest", "A", target=cast("str", name))
    with pytest.raises(UsageError):
        RouterTarget(name=cast("str", name))
    with pytest.raises(UsageError):
        gate.router_target(tmp_path / NO_MANIFEST, name=cast("str", name))
    if isinstance(name, str):  # the command line offers the three values only
        for argv in (["router-pytest", "--leg", "A"], ["router-gate", "--label", LABEL],
                     ["arm64", "--label", LABEL]):  # fmt: skip
            with pytest.raises(SystemExit) as refused:
                gate.main([*argv, "--target", name])
            assert refused.value.code == EXIT_USAGE


@pytest.mark.parametrize("name", list(TARGETS))
def test_the_product_container_is_never_a_target_of_any_selector_value(
    tmp_path: Path, name: str
) -> None:
    for host in ("root@172.31.0.2", "trader@172.31.0.2", "172.31.0.2", "root@trader-vps",
                 "root@TRADER-VPS"):  # fmt: skip
        with pytest.raises(UsageError, match="product container"):
            RouterTarget(host, 22, "", name)
    manifest = tmp_path / "manifest.json"
    product = {"format": 1, "host": "trader@172.31.0.2", "port": 22}  # its host: never read
    manifest.write_text(json.dumps(product), encoding="utf-8")
    assert gate.router_target(manifest, name=name) == TARGETS[name]
    answer = f"{HOST_KEY_NOTICE}\n{gate.TARGET_MARKER}trader-vps 0 /data/tape\n"
    assert gate.target_answer_problems(0, answer, expected=HOSTNAMES[name]) == [
        f"its host name is 'trader-vps', not {HOSTNAMES[name]!r}",
        "/data/tape exists there (product data)",
    ]
    with pytest.raises(UsageError):  # an expected host name is a test container's, never another
        gate.target_problems("trader-vps", [], expected="trader-vps")


def test_the_manifest_only_asserts_the_exact_default_and_moves_no_target(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    base = {"format": 1, "host": "trader@172.31.0.2", "port": 2200, "identity": "~/.ssh/k"}
    key = str(tmp_path / ".ssh" / "k")

    def write(**fields: object) -> None:
        manifest.write_text(json.dumps({**base, **fields}), encoding="utf-8")

    for fields in ({}, {"test_host": "root@172.31.0.3"}, {"test_port": 22},
                   {"test_host": "root@172.31.0.3", "test_port": 22}):  # fmt: skip
        write(**fields)  # the shared identity reaches every target, each at its literal login
        for name, target in TARGETS.items():  # a valid default assertion never refuses test2/3
            assert gate.router_target(manifest, home=tmp_path, name=name) == replace(
                target, identity=key
            )
    for host in ("trader@10.0.0.9", "root@172.31.0.4", "root@172.31.0.5", "root@172.31.0.2",
                 "root@trader-vps", "root@trader-test", "root@172.031.0.3", "ROOT@172.31.0.3",
                 "root@172.31.0.3 ", "trader@172.31.0.3"):  # fmt: skip
        write(test_host=host)
        for name in TARGETS:
            with pytest.raises(gate.InfraError, match="only the fixed default"):
                gate.router_target(manifest, home=tmp_path, name=name)
    for port in (2222, "22", True, 0):
        write(test_port=port)
        for name in TARGETS:
            with pytest.raises(gate.InfraError, match="only the fixed default"):
                gate.router_target(manifest, home=tmp_path, name=name)


@pytest.mark.parametrize("name", list(TARGETS))
def test_every_target_is_exactly_its_literal_login_on_port_22(name: str) -> None:
    literal = TARGETS[name].host
    address = literal.split("@")[1]
    assert RouterTarget(literal, 22, "", name) == TARGETS[name]
    others = [target.host for other, target in TARGETS.items() if other != name]
    spellings = [literal.upper(), "root@" + address.replace(".31.", ".031."), literal + " ",
                 "trader@" + address, address, "root@" + HOSTNAMES[name], *others]  # fmt: skip
    for host in spellings:  # aliases and alternate spellings are refused before any SSH
        with pytest.raises(UsageError, match="is exactly"):
            RouterTarget(host, 22, "", name)
    for port in (2222, 0, True):
        with pytest.raises(UsageError, match="is exactly"):
            RouterTarget(literal, port, "", name)


@pytest.mark.parametrize("name", list(TARGETS))
@pytest.mark.parametrize("answered", ["trader-test", "trader-test2", "trader-test3", "trader-vps"])
def test_each_target_accepts_only_its_own_host_name(name: str, answered: str) -> None:
    own = HOSTNAMES[name]
    expected = [] if answered == own else [f"its host name is {answered!r}, not {own!r}"]
    answer = f"{HOST_KEY_NOTICE}\n{gate.TARGET_MARKER}{answered} 0\n"
    assert gate.target_answer_problems(0, answer, expected=own) == expected
    assert gate.target_problems(answered, [], "0", expected=own) == expected


@pytest.mark.parametrize("name", list(TARGETS))
def test_the_router_side_checks_the_host_name_of_its_own_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setattr(gate, "ROUTER_PROTECTED", (str(tmp_path / "tape"),))
    own = HOSTNAMES[name]
    for answered in HOSTNAMES.values():
        monkeypatch.setattr(socket, "gethostname", lambda answered=answered: answered)
        expected = [] if answered == own else [f"its host name is {answered!r}, not {own!r}"]
        assert gate.this_target_problems(own) == expected


@pytest.mark.parametrize("name", list(TARGETS))
def test_router_inner_refuses_a_container_that_answers_another_targets_host_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    job = RouterJob("pytest", "A", target=name)
    runs, venvs = _unpacked(tmp_path, job)
    assert gate.load_job(runs / RUN / gate.ROUTER_JOB)[0] == job  # the job names its target
    child = _Child(PART_RESULT)
    for wrong in [hostname for other, hostname in HOSTNAMES.items() if other != name]:
        side = _side(runs, venvs, child=child, target=_container(wrong))
        assert gate.router_inner_main(RUN, side) == EXIT_INFRA
        assert capsys.readouterr().out.startswith(
            f"{gate.TARGET_REFUSED}its host name is {wrong!r}, not {HOSTNAMES[name]!r}"
        )
    assert child.calls == []
    assert not (runs / gate.ROUTER_LOCK_NAME).exists()
    assert not (runs / RUN / gate.ROUTER_OWNER).exists()
    assert not venvs.exists()
    side = _side(runs, venvs, child=child, target=_container(HOSTNAMES[name]))
    assert gate.router_inner_main(RUN, side) == EXIT_GREEN
    assert [call[2] for call in child.calls] == [runs / RUN / "A"]


@pytest.mark.parametrize("name", list(TARGETS))
def test_the_job_carries_its_target_only_when_it_is_not_the_default(
    tmp_path: Path, name: str
) -> None:
    job = RouterJob("pytest", "B", ("tests/x.py",), target=name)
    document = gate.job_document(LABEL, job, venv=KEY)
    before = gate.job_document(LABEL, RouterJob("pytest", "B", ("tests/x.py",)), venv=KEY)
    assert document == (before if name == "test" else {**before, "target": name})
    path = tmp_path / "job.json"
    path.write_text(json.dumps({**document, "files": 1}), encoding="utf-8")
    assert gate.load_job(path) == (job, 1, KEY)
    assert RouterJob("legs", target=name).parts() == [
        (leg, RouterJob("pytest", leg, gate.LEG_SELECTIONS[leg], target=name)) for leg in gate.LEGS
    ]
    assert RouterJob("arm64", target=name).parts() == [("spot", RouterJob("arm64", target=name))]
    for bad in ("test4", "trader-test2", "", ["test2"], None, 2):
        path.write_text(json.dumps({**document, "files": 1, "target": bad}), encoding="utf-8")
        with pytest.raises(UsageError):
            gate.load_job(path)


def test_distinct_targets_never_share_a_lock_while_one_target_always_does(tmp_path: Path) -> None:
    locks = {name: gate.router_lock(target) for name, target in TARGETS.items()}
    assert locks == {
        "test": "root@172.31.0.3:/data/test-runs/.runner.lock",
        "test2": "root@172.31.0.4:/data/test-runs/.runner.lock",
        "test3": "root@172.31.0.5:/data/test-runs/.runner.lock",
    }
    for name, target in TARGETS.items():  # the same target, however it is reached: one lock
        assert (
            gate.router_lock(gate.router_target(tmp_path / NO_MANIFEST, name=name)) == locks[name]
        )
        assert gate.target_record(target) == {
            "name": name, "hostname": HOSTNAMES[name], "host": target.host, "lock": locks[name],
        }  # fmt: skip
    # The laptop side holds no lock and no shared run directory: each run numbers its own.
    first, second = gate.new_run_directory(LABEL, tmp_path), gate.new_run_directory(LABEL, tmp_path)
    assert (first.name, second.name) == ("run-0001", "run-0002")


def test_each_test_containers_own_lock_serialises_only_its_own_runs(tmp_path: Path) -> None:
    """RouterLock lives in each container's own /data/test-runs: a second run on one target is
    refused as busy, a run on another target (another /data) is not."""
    own, other = tmp_path / "test" / "runs", tmp_path / "test2" / "runs"
    own.mkdir(parents=True)
    other.mkdir(parents=True)
    holder = RouterLock.acquire(own, RUN)
    try:
        with pytest.raises(RouterBusyError):
            RouterLock.acquire(own, OTHER)
        RouterLock.acquire(other, OTHER).release()
    finally:
        holder.release()


ROUTER_MODE = {"router-pytest": "pytest", "router-gate": "legs", "arm64": "arm64"}


@pytest.mark.parametrize(
    ("argv", "name", "result", "code"),
    [
        (["router-pytest", "--leg", "A", "--target", "test2", "--", "tests/x.py"], "test2",
         _result(_leg("A", PASSING)), EXIT_GREEN),
        (["router-gate", "--target", "test3"], "test3",
         _result({**_leg("A", FULL), **_leg("B", FULL)}), EXIT_GREEN),
        (["arm64", "--target", "test2"], "test2",
         {"complete": False, "steps": {"snapshot": {"exit": 0},
                                       "venv": {"exit": 1, "tail": "pip failed"}}}, EXIT_INFRA),
    ],
)  # fmt: skip
def test_a_run_on_another_target_goes_only_to_its_literal_container_and_names_it(
    laptop: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    name: str,
    result: dict[str, Any],
    code: int,
) -> None:
    target = TARGETS[name]
    fake = _FakeRouter(result)
    fake.probe = (0, f"{HOST_KEY_NOTICE}\n{gate.TARGET_MARKER}{HOSTNAMES[name]} 0\n")
    assert _main([*argv[:1], "--label", LABEL, *argv[1:]], fake, monkeypatch) == code
    assert fake.asked == [name]
    assert (fake.job["target"], fake.job["mode"]) == (name, ROUTER_MODE[argv[0]])
    assert fake.kinds[0] == "probe"
    assert fake.kinds[-1] == "clean"
    elsewhere = ["172.31.0.2", *(t.host for other, t in TARGETS.items() if other != name)]
    for call in fake.calls:
        if call[0] == "ssh":
            assert call[-2] == target.host
        else:  # scp: its remote side is the target's run directory
            remote = call[-1] if call[-2].startswith("./") else call[-2]
            if call[-2] == "./payload.tar.gz":
                assert remote == f"{target.host}:/run/si5-e18-input-{RUN}.tar.gz"
            else:
                assert remote.startswith(f"{target.host}:/data/test-runs/{RUN}/")
        assert not any(host in " ".join(call) for host in elsewhere)
    summary = json.loads((laptop / "summary.json").read_text("utf-8"))
    assert summary["target"] == {
        "name": name, "hostname": HOSTNAMES[name], "host": target.host,
        "lock": f"{target.host}:/data/test-runs/.runner.lock",
    }  # fmt: skip
    assert summary["router"]["host"] == target.host
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert last.endswith(f"; target {name} ({HOSTNAMES[name]} at {target.host})")


@pytest.mark.parametrize(
    ("name", "answered"),
    [("test2", "trader-test"), ("test3", "trader-test2"), ("test", "trader-test3"),
     ("test", "trader-test2"), ("test2", "trader-vps"), ("test3", "trader-test")],
)  # fmt: skip
def test_a_target_whose_container_answers_another_host_name_is_refused_before_anything_is_made(
    laptop: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
    answered: str,
) -> None:
    del laptop
    fake = _FakeRouter(_result(_leg("A", PASSING)))
    fake.probe = (0, f"{gate.TARGET_MARKER}{answered} 0\n")
    argv = ["router-pytest", "--leg", "A", "--label", LABEL, "--target", name, "--", "tests/x.py"]
    assert _main(argv, fake, monkeypatch) == EXIT_INFRA
    assert fake.kinds == ["probe"]  # no run directory, no upload, nothing started or removed
    output = capsys.readouterr().out
    assert (
        f"RED infrastructure: refused target {TARGETS[name].host}: it is not the test container "
        f"{HOSTNAMES[name]}"
    ) in output
    assert f"its host name is {answered!r}, not {HOSTNAMES[name]!r}" in output


def test_a_busy_target_names_its_own_lock(
    laptop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    del laptop
    fake = _FakeRouter(None, busy=True)
    fake.probe = (0, f"{gate.TARGET_MARKER}trader-test3 0\n")
    argv = ["router-gate", "--label", LABEL, "--target", "test3"]
    assert _main(argv, fake, monkeypatch) == EXIT_INFRA
    assert fake.kinds == ["probe", "mkrun", "courier", "upload", "start", "clean"]
    assert (
        f"the router is busy: run {OTHER} holds root@172.31.0.5:/data/test-runs/.runner.lock"
    ) in capsys.readouterr().out


def test_the_router_commands_take_the_target_and_default_to_test() -> None:
    parse = gate._parser().parse_args
    assert gate._router_job_of(parse(["router-pytest", "--leg", "A"])) == RouterJob("pytest", "A")
    assert gate._router_job_of(
        parse(["router-pytest", "--leg", "B", "--target", "test2", "--", "tests/x.py"])
    ) == RouterJob("pytest", "B", ("tests/x.py",), target="test2")
    assert gate._router_job_of(parse(["router-gate", "--label", LABEL, "--target", "test3"])) == (
        RouterJob("legs", target="test3")
    )
    assert gate._router_job_of(parse(["arm64", "--label", LABEL, "--target", "test2"])) == (
        RouterJob("arm64", target="test2")
    )
    adv12 = ["router-pytest", "--leg", "A", "--root-control", "sbox-installed-role"]
    assert gate._router_job_of(parse([*adv12, "--target", "test3"])) == RouterJob(
        "pytest", "A", (), "sbox-installed-role", "test3"
    )
    gate_read = ["router-pytest", "--leg", "A", "--root-control", "sbox-installed-gate-read"]
    assert gate._router_job_of(parse([*gate_read, "--target", "test3"])) == RouterJob(
        "pytest", "A", (), "sbox-installed-gate-read", "test3"
    )
    gate_write = ["router-pytest", "--leg", "A", "--root-control", "sbox-installed-gate-write"]
    assert gate._router_job_of(parse([*gate_write, "--target", "test3"])) == RouterJob(
        "pytest", "A", (), "sbox-installed-gate-write", "test3"
    )
    for command in ("router-inner", "router-clean", "router-role-inner"):
        with pytest.raises(SystemExit):  # the router side reads its target from the job only
            parse([command, "--run", RUN, "--target", "test2"])


def test_a_link_to_another_target_than_the_jobs_is_refused_before_anything_reaches_the_router(
    tmp_path: Path,
) -> None:
    def no_router(*_args: object, **_kwargs: object) -> tuple[int, str]:
        raise AssertionError("nothing may reach the router")

    for name, target in TARGETS.items():
        link = RouterLink(target, "ssh", "scp", no_router)
        for other in [other for other in TARGETS if other != name]:
            with pytest.raises(UsageError, match="the job names"):
                gate._router_run(link, LABEL, RouterJob("pytest", "A", target=other), tmp_path)
            run_dir = tmp_path / f"{name}-{other}"
            run_dir.mkdir()
            role = RouterJob("pytest", "A", (), "sbox-installed-role", other)
            with pytest.raises(UsageError, match="the job names"):
                gate._router_role_run(link, LABEL, role, run_dir)
            assert list(run_dir.iterdir()) == []


@pytest.mark.parametrize("name", list(TARGETS))
def test_installed_role_inner_checks_the_host_name_of_its_jobs_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """DATA guard ports only: the target check reads the job's target before any privileged
    scope, process or case work."""
    run = "L1--role-" + "e" * 32
    source = tmp_path / run / "source"
    source.mkdir(parents=True)
    job = RouterJob("pytest", "A", (), "sbox-installed-role", name)
    document = gate.job_document(LABEL, job, venv=KEY) | {"files": 2}
    (source / gate.ROUTER_JOB).write_text(json.dumps(document), encoding="utf-8")
    asked: list[str] = []
    machine = {"hostname": ""}

    def this_machine(expected: str) -> list[str]:
        asked.append(expected)
        return gate.target_problems(machine["hostname"], [], expected=expected)

    def no_privileged_work(*_args: object) -> None:
        pytest.fail("the target check refuses before privileged work")

    monkeypatch.setattr(gate, "ROOT_ROLE_RUNS", str(tmp_path))
    monkeypatch.setattr(gate, "ROOT", source / "work")
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0), raising=False)
    monkeypatch.setattr(os, "getpgrp", lambda: -1, raising=False)  # the next check refuses
    monkeypatch.setattr(gate, "this_target_problems", this_machine)
    monkeypatch.setattr(gate, "_RootRoleScope", no_privileged_work)
    monkeypatch.setattr(gate, "process_start", no_privileged_work)
    monkeypatch.setattr(gate, "_root_role_module", no_privileged_work)
    for hostname in HOSTNAMES.values():
        machine["hostname"] = hostname
        refusal = (
            "installed-role native process owner refused"
            if hostname == HOSTNAMES[name]
            else f"installed-role target refused: its host name is '{hostname}', not "
            f"'{HOSTNAMES[name]}'"
        )
        with pytest.raises(gate.InfraError) as refused:
            gate.router_role_inner_main(run)
        assert str(refused.value) == refusal
    assert asked == [HOSTNAMES[name]] * len(HOSTNAMES)


def test_the_router_selector_oracles_pin_their_subject_constants() -> None:
    """Independent literal pins for the subject constants the target-selector tests compare with."""
    assert EXIT_GREEN == 0
    assert EXIT_USAGE == 2
    assert EXIT_INFRA == 3
    assert gate.LEGS == ("A", "B")
    assert gate.TARGET_MARKER == "LINUX-GATE-TARGET "


def test_adv12_router_job_has_only_closed_distinct_purpose_without_arguments() -> None:
    parsed = gate._parser().parse_args(
        ["router-pytest", "--leg", "A", "--root-control", "sbox-installed-adv12"]
    )
    job = gate._router_job_of(parsed)
    assert job == gate.RouterJob("pytest", "A", (), "sbox-installed-adv12")
    assert job.step == "root-control-sbox-installed-adv12"
    with pytest.raises(gate.UsageError):
        gate.RouterJob("pytest", "A", ("tests/unit",), "sbox-installed-adv12")
    with pytest.raises(gate.UsageError):
        gate.RouterJob("pytest", "A", (), "sbox-installed-adv12-any-command")
    with pytest.raises(SystemExit):
        gate._parser().parse_args(
            ["router-pytest", "--leg", "A", "--root-control", "sbox-installed-adv12-any-command"]
        )


def test_adv12_outer_dispatch_records_infra_without_accepting_a_pytest_leg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DATA failure seam exercises the real outer dispatch and summary writer."""
    directory = tmp_path / "result"
    directory.mkdir()
    monkeypatch.setattr(gate, "_root_role_cache", lambda: tmp_path)
    monkeypatch.setattr(gate, "new_run_directory", lambda *_args: directory)
    seen: list[str] = []

    def failed(*_args: object) -> Any:
        seen.append("installed")
        raise gate.InfraError("DATA unavailable")

    def ordinary(*_args: object) -> Any:
        pytest.fail("the ADV-12 Root purpose reached the ordinary UID1000 runner")

    monkeypatch.setattr(gate, "_router_role_run", failed)
    monkeypatch.setattr(gate, "_router_run", ordinary)
    # Train56: as its installed-role sibling since the closed selector (PR206), the INFRA summary
    # names its container, so the link is a real one to TARGET (its runner is never called).
    link = gate.RouterLink(TARGET, "ssh", "scp", cast("gate.RouterRunner", ordinary))
    code = gate.router_main("L1", gate.RouterJob("pytest", "A", (), "sbox-installed-adv12"), link)
    summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    assert code == gate.EXIT_INFRA
    assert seen == ["installed"]
    assert summary == {
        "verdict": "INFRA",
        "qualification": "UNQUALIFIED",
        "error_class": "InfraError",
        "native_case": "sbox-installed-adv12",
        "pytest_leg_accepted": False,
        "phase_accepted": False,
        "head": gate.git_head(),
        "target": gate.target_record(TARGET),  # an INFRA result names its container
    }


def _adv12_oracle_observations() -> dict[str, Any]:
    """The native entry's own closed literals (source DATA), never a native receipt."""
    tree = ast.parse((gate.ROOT / control.ADV12_SOURCE).read_text(encoding="utf-8"))
    entry = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_root_adv12_controls"
    )
    found: dict[str, Any] = {}
    for node in ast.walk(entry):
        if (
            isinstance(node, ast.Assert)
            and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Subscript)
            and isinstance(node.test.left.value, ast.Name)
            and node.test.left.value.id == "observations"
            and isinstance(node.test.left.slice, ast.Constant)
        ):
            found[str(node.test.left.slice.value)] = ast.literal_eval(node.test.comparators[0])
    assert tuple(sorted(found)) == control.ADV12_CONTROLS
    return found


def _adv12_data_report(dac: str = "PRESENT") -> tuple[dict[str, Any], dict[str, Any]]:
    """Closed codec DATA on the role report; never a native peer, receipt or route B fact."""
    result, inputs = _installed_role_data_report()
    result["root_control"].update(
        format=control.ADV12_FORMAT,
        case=control.ADV12_CASE,
        oracle_ast_sha256=control.ADV12_ORACLE_AST_SHA256,
        oracle_assertions=control.ADV12_NATIVE_ASSERTIONS,
        layout_removed=True,
        route="A",
        route_b_claimed=False,
        controls=list(control.ADV12_CONTROLS),
        root_init_end_to_end="ROUTE_B_ONLY",
        root_initial_dac_caps=dac,
        observations=_adv12_oracle_observations(),
        literal_data_uncapped_after_oracle=["ABSENT", "ABSENT", "ABSENT"],
    )
    return result, inputs


_ABSENT_FIELD = object()


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        (("case",), "sbox-installed-role"),
        (("format",), "linux-gate.root-control.sbox-installed-adv12.v2"),
        (("payload_files",), 8),
        (("oracle_assertions",), True),
        (("oracle_assertions",), control.ADV12_NATIVE_ASSERTIONS + 1),
        (("oracle_ast_sha256",), control.ROLE_ORACLE_AST_SHA256),
        (("route",), "B"),
        (("route_b_claimed",), True),
        (("slot_or_initialization_accepted",), True),
        (("layout_removed",), False),
        (("root_init_end_to_end",), "ROUTE_A"),
        (("controls",), list(control.ADV12_CONTROLS[:-1])),
        (("root_initial_dac_caps",), "UNKNOWN"),
        (("root_initial_dac_caps",), True),
        (("root_initial_dac_caps",), _ABSENT_FIELD),
        (("approved",), True),
        (("observations", "C-SB-ADV12-3", "sbgk_key_open"), "OK"),
        (("observations", "C-SB-ADV12-1", "observers", "1010"), ["OK", "OK", "EACCES", "EACCES"]),
        # A capped refusal word is never absence, and absence never replaces the measured word.
        (("observations", "C-SB-ADV12-2", "serve_sbox", "literal_data_sb"), ["ABSENT", "ABSENT"]),
        (
            (
                "observations",
                "C-SB-ADV12-2",
                "serve_sbox",
                "literal_data_sb",
                "uncapped_before_drop",
            ),
            "EACCES",
        ),
        (
            ("observations", "C-SB-ADV12-2", "serve_sbox", "literal_data_sb", "capped"),
            ["ABSENT", "ABSENT"],
        ),
        (("observations", "C-SB-ADV12-2", "mount_table"), "TRADER_TEST_ACTUAL"),
        (("observations", "C-SB-ADV12-2", "mount_table"), "CHANGED"),
        (
            ("observations", "C-SB-ADV12-2", "mount_census", "uncapped_before_drop"),
            ["REFUSED", "UNMOUNTED"],
        ),
        (
            ("observations", "C-SB-ADV12-2", "mount_census", "capped_after_serve"),
            ["REFUSED", "UNMOUNTED"],
        ),
        (("observations", "C-SB-ADV12-2", "data_parent"), "GRANTED"),
        (("observations", "C-SB-ADV12-2", "data_parent"), _ABSENT_FIELD),
        (("observations", "C-SB-ADV12-4", "fd7_observer", "fds"), [0, 1, 2, 3, 7]),
        (("observations", "C-WS-ADV12-1", "grade"), "C-WS-ADV12-1_PRODUCTION_ACCEPTED"),
        (("observations", "C-WS-ADV12-5", "placeholder_reported"), True),
        (("observations", "C-WS-ADV12-5", "literal_data_si", "uncapped_before_drop"), "EACCES"),
        (("observations", "C-WS-ADV12-5", "literal_data_si_out", "capped"), ["ABSENT", "ABSENT"]),
        (("observations", "C-WS-ADV12-5", "mount_census"), ["UNMOUNTED", "REFUSED"]),
        (("observations", "C-WS-ADV12-5", "mount_table"), "CHANGED"),
        (("observations", "ROOT-INIT-E2E"), {"word": "ROUTE_A_ACCEPTED"}),
        (("literal_data_uncapped_after_oracle",), ["ABSENT", "EACCES", "ABSENT"]),
        (("literal_data_uncapped_after_oracle",), ["ABSENT", "ABSENT"]),
        (("literal_data_uncapped_after_oracle",), _ABSENT_FIELD),
    ],
)
def test_adv12_report_keeps_exact_boundaries_and_never_claims_route_b(
    path: tuple[str, ...], bad: object
) -> None:
    """Codec DATA conformance only; the native receipt and route B stay separately required."""
    for dac in ("PRESENT", "ABSENT"):
        result, inputs = _adv12_data_report(dac)
        assert gate.root_role_findings(result, inputs, adv12=True) == []
    result, inputs = _adv12_data_report()
    assert gate.root_role_findings(result, inputs)
    assert gate.root_role_findings(result, inputs, metadata=True)
    assert gate.root_role_findings(result, inputs, metadata=True, adv12=True)
    role, role_inputs = _installed_role_data_report()
    assert gate.root_role_findings(role, role_inputs, adv12=True)
    target = result["root_control"]
    for key in path[:-1]:
        target = target[key]
    if bad is _ABSENT_FIELD:
        del target[path[-1]]
    else:
        target[path[-1]] = bad
    assert gate.root_role_findings(result, inputs, adv12=True)


# --- Route B (ROOT_ROUTE_B_Q1_Q15_DISPOSITION Q6): closed root-control cases, DATA only -----------

_ROUTE_B: tuple[str, ...] = ("si9b-prepare", "si9b-observe", "si9b-retire")


def _route_b_ack(case: str) -> str:
    """Outer job codec DATA only; the native issuer separately checks every actual binding."""
    if case != "si9b-retire":
        return ""
    body = dict.fromkeys(
        (
            "source",
            "prepare_sha256",
            "owned_sha256",
            "record_sha256",
            "tar",
            "stage1_kit_json",
            "kit_json",
            "u1_sha256",
            "transfer",
            "o6",
            "pre_retire_json",
            "cleanup_json",
        )
    )
    return json.dumps(
        body | {"format": gate.SI9B_ACCEPTANCE_FORMAT, "phase": "RETIRE_O6"},
        sort_keys=True,
        separators=(",", ":"),
    )


def _route_b_observation() -> dict[str, Any]:
    """A closed-schema observation (DATA: no native, RouterOS or state fact)."""
    words = {
        "layout": "LAYOUT",
        "tool": "TOOL",
        "ws": "EMPTY",
        "ws-si2": "EMPTY",
        "wsx-pos": "EMPTY",
        "wsx": "PREPARED_EMPTY",
        "fresh": "PRECREATED_UNSAFE",
        "sb": "EMPTY",
        "oldvault": "KAT_FIXTURE",
        "link-sbox": "EMPTY",
        "link-attest": "EMPTY",
        "xfer": "TRANSFER_STAGE1",
        "opaque": "OPAQUE_DIRS_ONLY",
    }
    return {
        "data": [66306, 2, stat.S_IFDIR | 0o750, 1000, 1000, 9, 4096, 3, 3],
        "uid": [0, 0, 0],
        "uidmap": "         0      32768 1878523903\n",
        "mem_available_kb": 9_000_000,
        "census": {
            "si9b": {"id": [66306, 7, stat.S_IFDIR | 0o755, 0, 0, 16, 4096, 5, 5], "entries": []},
            "si9b-xfer": None,
        },
        "words": words,
    }


def _route_b_result(case: str) -> dict[str, Any]:
    """Synthetic Route B report for the judge only; it never grants an execution capability."""
    pins = {
        name: hashlib.sha256((gate.ROOT / "scripts" / name).read_bytes()).hexdigest()
        for name in ("linux_si9_root_control.py", "linux_gate.py")
    }
    receipts: dict[str, dict[str, Any]] = {
        "si9b-prepare": {
            "outcome": "PREPARED",
            "stage": "gather",
            "infra": False,
            "free_bytes": 1 << 40,
            "tar": {"sha256": "a" * 64, "size": 168735744, "mib_per_s": 180},
            "kit": {"01-setup.rsc": "b" * 64},
            "failure": None,
            "retained": 0,
            "observation": _route_b_observation(),
        },
        "si9b-observe": {"outcome": "OBSERVED", "observation": _route_b_observation()},
        "si9b-retire": {
            "outcome": "RETIRED",
            "before": _route_b_observation(),
            "removed": 64,
            "retained": [],
            "foreign": [],
            "absent": [True, True, True],
        },
    }
    source = (gate.ROOT / control.ROUTE_B_SOURCE).read_bytes()
    kat = (gate.ROOT / control.ROUTE_B_KAT[0]).read_bytes()
    report = {
        "format": control.ROUTE_B_FORMAT,
        "case": case,
        "qualification": control.ROUTE_B_QUALIFICATION,
        "source": dict(pins),
        "oracle_source_sha256": hashlib.sha256(source).hexdigest(),
        "kat_sha256": hashlib.sha256(kat).hexdigest(),
        "root_uid": [0, 0, 0],
        "python_version": "3.14.8",
        "machine": "aarch64",
        "oracle_ast_sha256": control.ROUTE_B_ORACLE_AST_SHA256,
        "oracle_assertions": control.ROUTE_B_NATIVE_ASSERTIONS,
        "seconds": control.ROUTE_B_SECONDS[case],
        "elapsed_ns": 1_500_000_000,
        "child_pid": 4321,
        "wait_status": 0,
        "reaped": True,
        "receipt": {"format": control.ROUTE_B_RECEIPT_FORMAT, "case": case, **receipts[case]},
        "acceptance_sha256": hashlib.sha256(_route_b_ack(case).encode()).hexdigest()
        if case == "si9b-retire"
        else None,
    }
    return {
        "machine": "aarch64",
        "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
        "root_control_source": pins,
        "root_control": report,
        "root_control_acceptance_sha256": report["acceptance_sha256"],
    }


@pytest.mark.parametrize("case", _ROUTE_B)
def test_route_b_cases_are_closed_root_controls_without_pytest_args(
    tmp_path: Path, case: str
) -> None:
    for leg in ("A", "B"):
        job = RouterJob("pytest", leg, root_control=case, si9b_acceptance_json=_route_b_ack(case))
        assert job.step == f"pytest-{leg}"
        document = gate.job_document(LABEL, job, venv=KEY) | {"files": 2}
        target = tmp_path / f"job-{leg}.json"
        target.write_text(json.dumps(document), encoding="utf-8")
        assert gate.load_job(target) == (job, 2, KEY)
    for mode, leg, args in (
        ("pytest", "B", ("tests/unit/a.py",)),
        ("pytest", "", ()),
        ("arm64", "", ()),
        ("legs", "", ()),
    ):
        with pytest.raises(UsageError):
            RouterJob(mode, leg, args, case)
    with pytest.raises(UsageError):
        RouterJob("pytest", "A", (), case.upper())


@pytest.mark.parametrize("case", _ROUTE_B)
def test_route_b_router_entry_names_each_case_only_with_a_leg(tmp_path: Path, case: str) -> None:
    argv = ["router-pytest", "--leg", "A", "--root-control", case]
    if case == "si9b-retire":
        accepted = tmp_path / "accepted.json"
        accepted.write_text(_route_b_ack(case), encoding="utf-8")
        argv += ["--si9b-acceptance", str(accepted)]
    parsed = gate._parser().parse_args(argv)
    assert gate._router_job_of(parsed) == RouterJob(
        "pytest", "A", root_control=case, si9b_acceptance_json=_route_b_ack(case)
    )
    with pytest.raises(SystemExit) as refused:
        gate._parser().parse_args(["router-pytest", "--root-control", case])
    assert refused.value.code == 2


@pytest.mark.skipif(not hasattr(os, "uname"), reason="the router side records os.uname()")
@pytest.mark.parametrize("case", _ROUTE_B)
def test_route_b_simple_dispatch_runs_only_the_fixed_root_entry(tmp_path: Path, case: str) -> None:
    """DATA orchestration: the unchanged simple Root-control path, never the cached venv."""
    base = tmp_path / "run"
    scripts = base / "work/scripts"
    scripts.mkdir(parents=True)
    for name in ("linux_gate.py", "linux_si9_root_control.py"):
        (scripts / name).write_bytes(b"# DATA orchestration fixture, never executed\n")
    calls: list[list[str]] = []

    def child(
        argv: Sequence[str],
        _environment: Mapping[str, str],
        _cwd: Path,
        _keep_fds: Sequence[int],
    ) -> tuple[int, dict[str, Any] | None, str]:
        calls.append(list(argv))
        return 0, {"root_control": {"DATA": True}}, ""

    def no_build(_target: Path, _work: Path, _environment: Mapping[str, str]) -> tuple[int, str]:
        pytest.fail("Root control must not touch the cached venv")

    result = gate._router_job(
        base,
        (
            RouterJob("pytest", "A", root_control=case, si9b_acceptance_json=_route_b_ack(case)),
            2,
            KEY,
        ),
        venvs=tmp_path / "venvs",
        private=tmp_path / "private",
        build=no_build,
        child=child,
    )
    assert calls == [[gate.ROUTER_PYTHON, "-I", str(scripts / "linux_si9_root_control.py"), case]]
    assert set(result["steps"]) == {"snapshot", "root-control", "snapshot-after"}
    assert gate.root_control_findings(result)  # DATA is never native evidence


@pytest.mark.parametrize("case", _ROUTE_B)
def test_route_b_findings_accept_only_the_exact_closed_observation_report(case: str) -> None:
    result = _route_b_result(case)
    job = RouterJob("pytest", "A", root_control=case, si9b_acceptance_json=_route_b_ack(case))
    assert gate.router_findings(job, result) == []
    assert gate.root_control_findings(result) == []
    assert result["root_control"]["qualification"] == "ROUTE_B_NATIVE_OBSERVATION_ONLY"
    original = json.dumps(result, sort_keys=True)
    gate.root_control_findings(result)
    assert json.dumps(result, sort_keys=True) == original  # the judge never mutates its input
    result["machine"] = "x86_64"
    assert gate.router_findings(job, result)


_ROUTE_B_ABSENT = object()


@pytest.mark.parametrize(
    ("case", "path", "bad"),
    [
        ("si9b-observe", ("format",), "linux-gate.root-control.si9b.v2"),
        ("si9b-observe", ("case",), "si9b-exec"),
        ("si9b-observe", ("case",), "si9b-prepare"),
        ("si9b-observe", ("qualification",), "ROUTE_B_NATIVE_ACCEPTANCE"),
        ("si9b-observe", ("source", "linux_gate.py"), "c" * 64),
        ("si9b-observe", ("oracle_source_sha256",), "d" * 64),
        ("si9b-observe", ("kat_sha256",), "e" * 64),
        ("si9b-observe", ("root_uid",), [1000, 1000, 1000]),
        ("si9b-observe", ("python_version",), "3.14.6"),
        ("si9b-observe", ("machine",), "x86_64"),
        ("si9b-observe", ("oracle_ast_sha256",), "f" * 64),
        ("si9b-observe", ("oracle_assertions",), 48),
        ("si9b-observe", ("seconds",), 600),
        ("si9b-observe", ("elapsed_ns",), 90_000_000_001),
        ("si9b-observe", ("elapsed_ns",), -1),
        ("si9b-observe", ("child_pid",), 0),
        ("si9b-observe", ("child_pid",), True),
        ("si9b-observe", ("wait_status",), 256),
        ("si9b-observe", ("reaped",), 1),
        ("si9b-observe", ("approved",), True),
        ("si9b-observe", ("receipt",), _ROUTE_B_ABSENT),
        ("si9b-observe", ("receipt", "outcome"), "SI9B_STATE_UNCLASSIFIED"),
        ("si9b-observe", ("receipt", "format"), "linux-gate.si9b-receipt.v2"),
        ("si9b-observe", ("receipt", "case"), "si9b-retire"),
        ("si9b-observe", ("receipt", "observation", "uid"), [1000, 1000, 1000]),
        ("si9b-observe", ("receipt", "observation", "words", "sb"), "READY"),
        ("si9b-observe", ("receipt", "observation", "words", "sb"), "UNCLASSIFIED"),
        ("si9b-observe", ("receipt", "observation", "words", "brain"), "EMPTY"),
        ("si9b-observe", ("receipt", "observation", "words", "xfer"), _ROUTE_B_ABSENT),
        ("si9b-observe", ("receipt", "observation", "census", "si9b", "id"), [1, 2, 3]),
        ("si9b-observe", ("receipt", "observation", "census", "si9b"), "PRESENT"),
        ("si9b-observe", ("receipt", "observation", "mem_available_kb"), _ROUTE_B_ABSENT),
        ("si9b-prepare", ("receipt", "outcome"), "SI9B_PREPARE_REFUSED"),
        ("si9b-prepare", ("receipt", "observation"), None),
        ("si9b-prepare", ("seconds",), 90),
        ("si9b-retire", ("receipt", "outcome"), "SI9B_RETIRE_RETAINED"),
        ("si9b-retire", ("receipt", "absent"), [True, False]),
        ("si9b-retire", ("receipt", "retained"), ["si9b/sb"]),
        ("si9b-retire", ("receipt", "removed"), "64"),
        ("si9b-retire", ("receipt", "before"), _ROUTE_B_ABSENT),
    ],
)
def test_route_b_findings_refuse_each_one_field_change(
    case: str, path: tuple[str, ...], bad: object
) -> None:
    result = _route_b_result(case)
    assert gate.root_control_findings(result) == []
    target = result["root_control"]
    for key in path[:-1]:
        target = target[key]
    if bad is _ROUTE_B_ABSENT:
        del target[path[-1]]
    else:
        target[path[-1]] = bad
    assert gate.root_control_findings(result)


@pytest.mark.parametrize("step", ["snapshot", "root-control", "snapshot-after"])
def test_route_b_findings_need_every_source_and_native_step(step: str) -> None:
    result = _route_b_result("si9b-observe")
    result["steps"][step]["exit"] = 1
    assert gate.root_control_findings(result)
    result["steps"].pop(step)
    assert gate.root_control_findings(result)
    result = _route_b_result("si9b-observe")
    result["root_control_source"] = {"linux_gate.py": "a" * 64}
    assert gate.root_control_findings(result)


@pytest.mark.parametrize(
    "damage", ["missing", "phase", "unknown", "duplicate", "oversize", "prepare"]
)
def test_route_b_job_acceptance_is_closed_and_missing_retirement_never_dispatches(
    damage: str,
) -> None:
    raw = _route_b_ack("si9b-retire")
    assert (
        RouterJob(
            "pytest", "A", root_control="si9b-retire", si9b_acceptance_json=raw
        ).si9b_acceptance_json
        == raw
    )
    case = "si9b-retire"
    if damage == "missing":
        raw = ""
    elif damage == "phase":
        raw = raw.replace("RETIRE_O6", "READY")
    elif damage == "unknown":
        body = json.loads(raw)
        body["approved"] = True
        raw = json.dumps(body, sort_keys=True, separators=(",", ":"))
    elif damage == "duplicate":
        raw = raw[:-1] + ',"phase":"RETIRE_O6"}'
    elif damage == "oversize":
        raw += " " * gate.SI9B_ACCEPTANCE_LIMIT
    else:
        case = "si9b-prepare"
    with pytest.raises(UsageError):
        RouterJob("pytest", "A", root_control=case, si9b_acceptance_json=raw)


def test_route_b_acceptance_file_is_read_once_and_refuses_replaced_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "accepted.json"
    raw = _route_b_ack("si9b-retire")
    target.write_text(raw, encoding="utf-8")
    assert gate._read_si9b_acceptance(target, "si9b-retire") == raw
    original = Path.open
    reads = 0

    def replaced(path: Path, *args: Any, **kwargs: Any) -> Any:
        nonlocal reads
        opened = original(path, *args, **kwargs)
        if path == target:
            reads += 1
            replacement = tmp_path / "replacement.json"
            replacement.write_text(raw, encoding="utf-8")
            replacement.replace(target)
        return opened

    monkeypatch.setattr(Path, "open", replaced)
    with pytest.raises(UsageError, match="changed during its one read"):
        gate._read_si9b_acceptance(target, "si9b-retire")
    assert reads == 1


def test_derivative_job_and_local_inputs_roundtrip_without_opening_a_native_path(
    tmp_path: Path,
) -> None:
    raw, _result = derivative_fixture()
    inputs = tmp_path / "inputs.json"
    inputs.write_text(raw, encoding="utf-8")
    parsed = gate._parser().parse_args(
        [
            "router-pytest",
            "--leg",
            "A",
            "--root-control",
            control.DERIVATIVE_CASE,
            "--si9b-derivative-inputs",
            str(inputs),
        ]
    )
    job = gate._router_job_of(parsed)
    assert job is not None
    assert job == RouterJob(
        "pytest", "A", root_control=control.DERIVATIVE_CASE, si9b_derivative_json=raw
    )
    target = tmp_path / "job.json"
    target.write_text(
        json.dumps(gate.job_document(LABEL, job, venv=KEY) | {"files": 2}), encoding="utf-8"
    )
    assert gate.load_job(target) == (job, 2, KEY)
    assert job.si9b_acceptance_json == ""


@pytest.mark.parametrize(
    ("mode", "leg", "args", "case"),
    [
        ("pytest", "A", (), "si9b-prepare"),
        ("pytest", "B", (), "si9b-observe"),
        ("pytest", "A", ("tests/unit/x.py",), "si9b-nohc-build"),
        ("arm64", "", (), "si9b-nohc-build"),
        ("legs", "", (), "si9b-nohc-build"),
        ("pytest", "A", (), "si9b-nohc-exec"),
    ],
)
def test_derivative_inputs_never_expand_another_job(
    mode: str, leg: str, args: tuple[str, ...], case: str
) -> None:
    raw, _result = derivative_fixture()
    with pytest.raises(UsageError):
        RouterJob(mode, leg, args, case, si9b_derivative_json=raw)


def test_derivative_requires_inputs_and_refuses_legacy_acceptance() -> None:
    raw, _result = derivative_fixture()
    with pytest.raises(UsageError):
        RouterJob("pytest", "A", root_control=control.DERIVATIVE_CASE)
    with pytest.raises(UsageError):
        RouterJob(
            "pytest",
            "A",
            root_control=control.DERIVATIVE_CASE,
            si9b_acceptance_json=_route_b_ack("si9b-retire"),
            si9b_derivative_json=raw,
        )
    with pytest.raises(UsageError):
        gate._si9b_derivative_inputs(None, "")  # type: ignore[arg-type]  # hostile job DATA


@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW"), reason="native nofollow input admission")
def test_derivative_local_symlink_is_refused_before_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw, _result = derivative_fixture()
    target, link = tmp_path / "target", tmp_path / "link"
    target.write_text(raw, encoding="utf-8")
    link.symlink_to(target)

    def no_open(*_args: object, **_kwargs: object) -> int:
        pytest.fail("a refused symlink must never be opened")

    with monkeypatch.context() as scoped:
        scoped.setattr(os, "open", no_open)
        with pytest.raises(UsageError, match="bounded regular file"):
            gate._read_si9b_derivative_inputs(link, control.DERIVATIVE_CASE)
    assert link.is_symlink()
    assert target.read_text(encoding="utf-8") == raw


@pytest.mark.skipif(not hasattr(os, "uname"), reason="native router identity")
def test_derivative_dispatch_preserves_original_runner_and_never_builds_in_pytest(
    tmp_path: Path,
) -> None:
    raw, _result = derivative_fixture()
    base = tmp_path / RUN
    scripts = base / "work/scripts"
    scripts.mkdir(parents=True)
    for name in ("linux_gate.py", "linux_si9_root_control.py"):
        (scripts / name).write_bytes(b"# DATA orchestration only, never executed\n")
    calls: list[tuple[list[str], dict[str, str], Path, tuple[int, ...]]] = []

    def child(
        argv: Sequence[str], environment: Mapping[str, str], cwd: Path, keep_fds: Sequence[int]
    ) -> tuple[int, dict[str, Any], str]:
        calls.append((list(argv), dict(environment), cwd, tuple(keep_fds)))
        return 0, {"root_control": {"DATA_ONLY": True}}, ""

    def no_build(_target: Path, _work: Path, _environment: Mapping[str, str]) -> tuple[int, str]:
        pytest.fail("native image control must never build a cached test venv")

    result = gate._router_job(
        base,
        (
            RouterJob(
                "pytest", "A", root_control=control.DERIVATIVE_CASE, si9b_derivative_json=raw
            ),
            2,
            KEY,
        ),
        venvs=tmp_path / "venvs",
        private=tmp_path / "private",
        build=no_build,
        child=child,
        keep_fds=(77,),
    )
    assert len(calls) == 1
    argv, environment, cwd, keep_fds = calls[0]
    assert argv == [
        gate.ROUTER_PYTHON,
        "-I",
        str(scripts / "linux_si9_root_control.py"),
        control.DERIVATIVE_CASE,
    ]
    assert cwd == base
    assert keep_fds == (77,)
    assert set(environment) == {"PATH", "LANG", "SI9B_DERIVATIVE_INPUTS", "SI9B_DERIVATIVE_CONTEXT"}
    assert environment["SI9B_DERIVATIVE_INPUTS"] == raw
    context = json.loads(environment["SI9B_DERIVATIVE_CONTEXT"])
    assert context["run"] == RUN
    assert context["run_id5"] == control._derivative_id(base.lstat(), 5)
    assert Path(context["destination"]).parent == Path("/data")
    assert context == result["root_control_derivative_context"]
    assert set(result["steps"]) == {"snapshot", "root-control", "snapshot-after"}
    assert gate.root_control_findings(
        result
    )  # A DATA transport fixture cannot become image acceptance.


def test_derivative_judge_rechecks_current_public_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _raw, result = derivative_fixture()
    paths = (
        *control.DERIVATIVE_SOURCE_NAMES,
        "scripts/linux_gate.py",
        "scripts/linux_si9_root_control.py",
    )
    for name in paths:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((gate.ROOT / name).read_bytes())
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    assert gate.root_control_findings(result) == []
    builder = tmp_path / control.DERIVATIVE_SOURCE_NAMES[0]
    builder.write_bytes(builder.read_bytes() + b"\n# changed public source\n")
    assert gate.root_control_findings(result)


def test_linux_gate_router_pins_its_subject_constants() -> None:
    assert control.ADV12_CONTROLS == (
        "C-SB-ADV12-1",
        "C-SB-ADV12-2",
        "C-SB-ADV12-3",
        "C-SB-ADV12-4",
        "C-WS-ADV12-1",
        "C-WS-ADV12-3",
        "C-WS-ADV12-5",
    )
    assert control.ADV12_NATIVE_ASSERTIONS == 53
    assert control.DERIVATIVE_CASE == "si9b-nohc-build"
    assert control.DERIVATIVE_SOURCE_NAMES == (
        "scripts/deploy/build_si9b_no_healthcheck.py",
        "scripts/container_checks.py",
        "scripts/router_test_image.py",
        "scripts/deploy/build_image_context.py",
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
    )
    assert (
        control.ROLE_ORACLE_AST_SHA256
        == "47d167bf0bb6e7627a649dddf55a26d61a64c9144e4915cc2d128e6b016256fd"
    )
    assert control.ROUTE_B_FORMAT == "linux-gate.root-control.si9b.v1"
    assert control.ROUTE_B_NATIVE_ASSERTIONS == 135
    assert (
        control.ROUTE_B_ORACLE_AST_SHA256
        == "70b99d093c8a77e5de3b569a56967779d326575c9141ac0cc14b69b676c64257"
    )
    assert control.ROUTE_B_QUALIFICATION == "ROUTE_B_NATIVE_OBSERVATION_ONLY"
    assert control.ROUTE_B_RECEIPT_FORMAT == "linux-gate.si9b-receipt.v1"
    assert control.ROUTE_B_SECONDS == {"si9b-prepare": 600, "si9b-observe": 90, "si9b-retire": 180}
    assert gate.ROUTER_PYTHON == "/usr/local/bin/python3.14"


def _public_metadata_data(names: Mapping[str, bytes]) -> tuple[bytes, bytes, dict[str, bytes]]:
    """Artificial metadata only; denied path names never become files or blobs."""
    tree, index, blobs = bytearray(), bytearray(), {}
    for name, data in names.items():
        oid = hashlib.sha1(
            b"blob " + str(len(data)).encode("ascii") + b"\0" + data, usedforsecurity=False
        ).hexdigest()
        tree.extend(f"100644 blob {oid}\t{name}\0".encode("ascii"))
        index.extend(f"100644 {oid} 0\t{name}\0".encode("ascii"))
        blobs[oid] = data
    return bytes(tree), bytes(index), blobs


@pytest.mark.parametrize("reverse", [False, True])
def test_public_metadata_excludes_denied_oid_alias_before_any_content(reverse: bool) -> None:
    names = {
        "public/alias.py": b"opaque DATA",
        "deploy/router/bootstrap.toml": b"opaque DATA",
        "scripts/public.py": b"admitted DATA",
    }
    if reverse:
        names = dict(reversed(list(names.items())))
    raw, index, _blobs = _public_metadata_data(names)
    rows = gate._public_metadata_rows(raw)
    assert rows == gate._public_metadata_rows(index, index=True)
    assert [row[0] for row in gate._public_metadata_filter(rows, b"")] == ["scripts/public.py"]


def test_public_metadata_known_denied_oid_without_private_leaf_is_excluded() -> None:
    raw, _index, _blobs = _public_metadata_data({"public/alias": b"opaque", "public/keep": b"keep"})
    rows = gate._public_metadata_rows(raw)
    denied = frozenset({rows[0][2]})
    assert [row[0] for row in gate._public_metadata_filter(rows, b"", denied_oids=denied)] == [
        "public/keep"
    ]


@pytest.mark.parametrize(
    "entry",
    [
        b"120000 blob " + b"a" * 40 + b"\tpublic/link\0",
        b"160000 commit " + b"a" * 40 + b"\tpublic/module\0",
        b"100644 blob --help\tpublic/oid\0",
        b"100644 blob " + b"a" * 40 + b"\t../escape\0",
        b"100644 blob " + b"a" * 40 + b"\tpublic\\alias\0",
        b"100644 blob " + b"a" * 40 + b"\tpublic/NUL.txt\0",
        b"100644 blob " + b"a" * 40 + b"\tpublic/trailing.\0",
        b"100644 blob " + b"a" * 40 + b"\tpublic/control\nname\0",
        b"100644 blob " + b"a" * 40 + b"\t--option\0",
        b"100644 blob " + b"a" * 40 + b"\tpublic/missing-nul",
    ],
)
def test_public_metadata_malformed_records_refuse_without_blob_or_path_reads(entry: bytes) -> None:
    with pytest.raises(gate.InfraError):
        gate._public_metadata_rows(entry)


@pytest.mark.parametrize("names", [("public/a", "PUBLIC/A"), ("public/a", "public/a/child")])
def test_public_metadata_host_or_prefix_collisions_refuse(names: tuple[str, str]) -> None:
    tree, _index, _blobs = _public_metadata_data(dict.fromkeys(names, b"DATA"))
    with pytest.raises(gate.InfraError):
        gate._public_metadata_rows(tree)


def _public_git_data(
    monkeypatch: pytest.MonkeyPatch, names: Mapping[str, bytes], *, ignored: bytes = b""
) -> tuple[list[tuple[str, ...]], dict[str, bytes]]:
    tree, index, blobs = _public_metadata_data(names)
    seen: list[tuple[str, ...]] = []

    def data(*args: str) -> bytes:
        seen.append(args)
        records = {
            ("rev-parse", "HEAD"): b"a" * 40,
            ("rev-parse", "a" * 40 + "^{tree}"): b"b" * 40,
            ("ls-tree", "-r", "--full-tree", "-z", "a" * 40): tree,
            ("ls-files", "--stage", "-z"): index,
            ("ls-files", "--cached", "--ignored", "--exclude-standard", "-z"): ignored,
            ("ls-files", "--others", "--exclude-standard", "-z"): b"",
        }
        if args in records:
            return records[args]
        if args == ("show", "-s", "--format=%ct", "a" * 40):
            return b"1794643200\n"  # Commit-metadata DATA only, never an observed build time.
        if len(args) == 3 and args[:2] == ("cat-file", "blob") and args[2] in blobs:
            return blobs[args[2]]
        raise AssertionError("DATA_UNEXPECTED_GIT_OR_ARCHIVE_DISPATCH")

    monkeypatch.setattr(gate, "_role_git_bytes", data)

    def batch(rows: tuple[tuple[str, str, str], ...]) -> dict[str, bytes]:
        source = {}
        for name, _mode, oid in rows:
            content = gate._role_git_bytes("cat-file", "blob", oid)
            blob = b"blob " + str(len(content)).encode("ascii") + b"\0" + content
            if hashlib.sha1(blob, usedforsecurity=False).hexdigest() != oid:
                raise gate.InfraError("public source immutable OID changed")
            source[name] = content
        return source

    monkeypatch.setattr(gate, "_public_git_batch", batch)
    return seen, blobs


def test_old_full_archive_guard_refuses_denied_metadata_before_any_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen, _blobs = _public_git_data(
        monkeypatch, {"public/alias": b"opaque", "deploy/router/bootstrap.toml": b"opaque"}
    )
    with pytest.raises(gate.InfraError, match="entirely public"):
        gate._router_role_run(
            RouterLink(
                TARGET, "ssh", "scp", lambda *_args, **_kwargs: pytest.fail("NO_REMOTE_DATA")
            ),
            LABEL,
            RouterJob("pytest", "A", root_control="sbox-installed-role"),
            tmp_path,
        )
    assert not (tmp_path / "courier").exists()
    assert not any(args[0] in {"archive", "cat-file", "show"} for args in seen)


def test_public_loader_uses_only_admitted_literal_oids_and_checks_final_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    names = {
        "public/alias": b"opaque",
        "deploy/router/bootstrap.toml": b"opaque",
        "scripts/public.py": b"current public DATA",
    }
    seen, _blobs = _public_git_data(monkeypatch, names)
    sealed = gate._public_source_metadata()
    assert gate._public_source_bytes(sealed) == {"scripts/public.py": b"current public DATA"}
    loads = [args for args in seen if args[0] == "cat-file"]
    assert loads == [("cat-file", "blob", sealed.public[0][2])]
    assert not any(args[0] == "archive" for args in seen)


def test_public_loader_refuses_oid_mismatch_and_metadata_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seen, _blobs = _public_git_data(monkeypatch, {"public/keep": b"DATA"})
    sealed = gate._public_source_metadata()
    original = gate._role_git_bytes

    def changed(*args: str) -> bytes:
        if args[:2] == ("cat-file", "blob"):
            return b"changed"
        return original(*args)

    monkeypatch.setattr(gate, "_role_git_bytes", changed)
    with pytest.raises(gate.InfraError, match="immutable OID"):
        gate._public_source_bytes(sealed)
    monkeypatch.setattr(gate, "_role_git_bytes", original)
    monkeypatch.setattr(
        gate, "_public_source_metadata", lambda **_options: replace(sealed, tree="c" * 40)
    )
    with pytest.raises(gate.InfraError, match="metadata changed"):
        gate._public_source_bytes(sealed)


def test_release_public_pack_reuses_original_writer_with_exact_public_members(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    names = {
        "public/alias": b"opaque",
        "deploy/router/bootstrap.toml": b"opaque",
        "scripts/public.py": b"actual public DATA",
        "requirements.lock": b"lock DATA",
        "requirements-dev.lock": b"dev lock DATA",
    }
    seen, _blobs = _public_git_data(monkeypatch, names)
    pack = tmp_path / "router-pack.tar.gz"
    counts, sealed, source = gate._release_public_pack(
        tmp_path, pack, LABEL, RouterJob("pytest", "A", root_control="sbox-installed-role")
    )
    captured, _rows = gate._role_pack_inputs(pack)
    assert (
        captured
        == source
        == {
            name: data
            for name, data in names.items()
            if name not in {"public/alias", "deploy/router/bootstrap.toml"}
        }
    )
    assert counts["files"] == len(sealed.public) == 3
    assert counts["skipped"] == 0
    assert counts["refused"] == {}
    assert not list(tmp_path.glob("release-public-*"))
    assert not any(args[0] in {"archive", "show"} for args in seen)


def test_actual_public_loader_retains_trusted_denied_oid_without_private_leaf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen, _blobs = _public_git_data(
        monkeypatch, {"public/alias": b"opaque", "public/keep": b"keep"}
    )
    original = gate._role_git_bytes
    alias_oid = _public_metadata_data({"public/alias": b"opaque"})[2].popitem()[0]
    denied = next(iter(gate._PUBLIC_DENIED_OIDS))

    def metadata(*arguments: str) -> bytes:
        raw = original(*arguments)
        if arguments[0] in {"ls-tree", "ls-files"}:
            return raw.replace(alias_oid.encode("ascii"), denied.encode("ascii"))
        return raw

    monkeypatch.setattr(gate, "_role_git_bytes", metadata)
    sealed = gate._public_source_metadata()
    assert [row[0] for row in sealed.public] == ["public/keep"]
    assert gate._public_source_bytes(sealed) == {"public/keep": b"keep"}
    assert not any(arguments == ("cat-file", "blob", denied) for arguments in seen)
    with pytest.raises(gate.InfraError, match="entirely public"):
        gate._public_source_metadata(all_public=True)


@pytest.mark.parametrize("edge", ["head", "index"])
def test_public_loader_identity_drift_refuses_before_first_blob(
    monkeypatch: pytest.MonkeyPatch,
    edge: str,
) -> None:
    seen, _blobs = _public_git_data(monkeypatch, {"public/keep": b"keep"})
    sealed = gate._public_source_metadata()
    original = gate._role_git_bytes

    def changed(*arguments: str) -> bytes:
        if edge == "head" and arguments == ("rev-parse", "HEAD"):
            return b"c" * 40
        if edge == "index" and arguments == ("ls-files", "--stage", "-z"):
            return original(*arguments).replace(b" 0\t", b" 1\t")
        return original(*arguments)

    monkeypatch.setattr(gate, "_role_git_bytes", changed)
    with pytest.raises(gate.InfraError):
        gate._public_source_bytes(sealed)
    assert not any(arguments[0] == "cat-file" for arguments in seen)


def test_old_entry_uses_immutable_public_snapshot_after_target_window(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen, _blobs = _public_git_data(
        monkeypatch,
        {
            "requirements.lock": b"lock DATA",
            "requirements-dev.lock": b"dev DATA",
            "public/keep": b"keep",
        },
    )
    original = gate._role_git_bytes
    changed = False
    effects: list[str] = []

    def target_window(*_arguments: object) -> None:
        nonlocal changed
        changed = True

    def metadata(*arguments: str) -> bytes:
        raw = original(*arguments)
        if changed and arguments[0] == "ls-tree":
            return (
                raw
                + b"100644 blob "
                + next(iter(gate._PUBLIC_DENIED_OIDS)).encode("ascii")
                + b"\tpublic/alias\0"
            )
        if changed and arguments == ("ls-files", "--stage", "-z"):
            return (
                raw
                + b"100644 "
                + next(iter(gate._PUBLIC_DENIED_OIDS)).encode("ascii")
                + b" 0\tpublic/alias\0"
            )
        return raw

    def no_content(*_arguments: object) -> None:
        effects.append("FORBIDDEN_CONTENT")
        pytest.fail("old entry must refuse denied metadata before physical pack/venv")

    monkeypatch.setattr(gate, "_role_git_bytes", metadata)
    monkeypatch.setattr(gate, "check_target", target_window)
    monkeypatch.setattr(gate, "write_pack", no_content)
    monkeypatch.setattr(gate, "venv_key", no_content)
    with pytest.raises(gate.InfraError, match="entirely public"):
        gate._router_role_run(
            RouterLink(
                TARGET, "ssh", "scp", lambda *_args, **_kwargs: pytest.fail("NO_REMOTE_DATA")
            ),
            LABEL,
            RouterJob("pytest", "A", root_control="sbox-installed-role"),
            tmp_path,
        )
    assert effects == []
    assert not any(arguments[0] in {"cat-file", "archive"} for arguments in seen)


def test_new_native_courier_has_dedicated_public_provenance_and_never_old_archive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    names = {
        "requirements.lock": b"lock",
        "requirements-dev.lock": b"dev",
        "scripts/linux_gate.py": b"public script DATA",
        "scripts/linux_si9_root_control.py": b"public control DATA",
        "deploy/router/bootstrap.example.toml": b"public template DATA",
    }
    seen, _blobs = _public_git_data(monkeypatch, names)
    pack = tmp_path / "router-pack.tar.gz"
    _counts, sealed, source = gate._release_public_pack(
        tmp_path, pack, LABEL, RouterJob("pytest", "A", root_control=gate.RELEASE_NATIVE_CASE)
    )
    monkeypatch.setattr(gate, "_role_prepare_courier", lambda *_args: pytest.fail("OLD_COURIER"))
    monkeypatch.setattr(gate, "_role_fresh_artifacts", lambda *_args: pytest.fail("OLD_ARCHIVE"))
    inputs = gate._release_prepare_courier(tmp_path, pack, sealed, source)
    document = json.loads((tmp_path / "role-payload.json").read_bytes())
    binding = json.loads((tmp_path / "binding.json").read_bytes())
    assert document["format"] == "linux-gate.release-native-payload.v1"
    assert document["case"] == "release-native-observe-hold"
    assert binding["format"] == "linux-gate.release-native-bootstrap-binding.v1"
    assert inputs["current_producer"]["native_bundle"] == "UNBUILT_UNOBSERVED"
    assert inputs["root_control_source"] == {
        name: hashlib.sha256(names["scripts/" + name]).hexdigest()
        for name in ("linux_gate.py", "linux_si9_root_control.py")
    }
    assert not any(arguments[0] == "archive" for arguments in seen)


def test_native_release_job_accepts_only_one_exact_case_and_no_arguments() -> None:
    parsed = gate._parser().parse_args(
        ["router-pytest", "--leg", "A", "--root-control", "release-native-observe-hold"]
    )
    assert gate._router_job_of(parsed) == RouterJob("pytest", "A", (), gate.RELEASE_NATIVE_CASE)
    job = gate._router_job_of(parsed)
    assert job is not None
    assert job.step == "root-control-release-native-observe-hold"
    for case, args in (
        (gate.RELEASE_NATIVE_CASE, ("tests/unit",)),
        (gate.RELEASE_NATIVE_CASE + "-selfcheck", ()),
    ):
        with pytest.raises(UsageError):
            RouterJob("pytest", "A", args, case)


def _native_release_report_data() -> tuple[dict[str, Any], dict[str, Any], str]:
    """Strict report grammar DATA only; no native Root/build/UID result is asserted."""
    run = "L1--role-" + "f" * 32
    inputs = {
        "head": "a" * 40,
        "source_sha256": "b" * 64,
        "source_files": 7,
        "root_control_source": {"linux_gate.py": "c" * 64, "linux_si9_root_control.py": "d" * 64},
    }

    def child(pid: int, uid: int, gid: int) -> dict[str, Any]:
        return {
            "pid": pid,
            "start_ticks": pid * 2,
            "uid": [uid] * 4,
            "gid": [gid] * 4,
            "groups": [],
            "caps": dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0),
            "no_new_privs": True,
            "wait_status": 0,
        }

    reply = {
        "format": "trader.native-release.v1",
        "request_id": "e" * 32,
        "operation": "observe",
        "candidate": "stage-" + "f" * 32,
        "bundle_sha256": "1" * 64,
        "state": "HOLD",
        "reason": "SCHEMA_EXPORTS_UNAVAILABLE",
        "observation": {
            "bundle_sha256": "1" * 64,
            "image": "0.2.1",
            "target": {"python": "cp314", "platform": "manylinux_2_41_aarch64"},
            "python_sha256": "2" * 64,
            "live_authorized": None,
            "schemas": None,
            "reason": "SCHEMA_EXPORTS_UNAVAILABLE",
        },
    }
    report = {
        "format": "linux-gate.root-control.release-native-observe-hold.v1",
        "case": "release-native-observe-hold",
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": 10,
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs["head"],
        "source_sha256": inputs["source_sha256"],
        "source_files": 7,
        "source_before_after_held": True,
        "declared_candidate_schemas": {"core.db": [0, 0], "market.db": [0, 0]},
        "observed_schemas": None,
        "root_reply": reply,
        "build_child": child(11, 1000, 1000),
        "consumer_child": child(12, 1003, 1004),
        "image_child": {
            "pid": 13,
            "start_ticks": 26,
            "uid": [0] * 4,
            "wait_status": 0,
            "eof": True,
            "reaped": True,
        },
        "bundle_sha256": "1" * 64,
        "context_sha256": "3" * 64,
        "cleanup": "COMPLETE",
        "removed_prefixes": [
            "/scratch/release-native-observe-hold-" + "f" * 32,
            "/data/releases",
            "/run/trader-vps",
            "/opt/trader",
            "/usr/local/lib/python3.14/site-packages/deploy",
            "/usr/local/lib/trader-vps",
        ],
        "platform_facts_constructed": False,
        "selfcheck_accepted": False,
        "activation_accepted": False,
        "full_native_image_accepted": False,
        "phase_accepted": False,
    }
    result = {
        "machine": "aarch64",
        "complete": True,
        "root_control": report,
        "root_control_source": inputs["root_control_source"],
        "steps": {
            "snapshot": {"exit": 0, "files": 7},
            "root-control": {"exit": 0},
            "snapshot-after": {"exit": 0, "files": 7},
        },
    }
    return result, inputs, run


@pytest.mark.parametrize(
    "field",
    [
        "observed_schemas",
        "root_reply",
        "build_child",
        "consumer_child",
        "image_child",
        "cleanup",
        "source_before_after_held",
        "platform_facts_constructed",
        "selfcheck_accepted",
        "activation_accepted",
        "full_native_image_accepted",
        "phase_accepted",
    ],
)
def test_native_release_report_never_promotes_declared_schema_or_unqualified_facts(
    field: str,
) -> None:
    result, inputs, run = _native_release_report_data()
    assert gate.release_native_findings(result, inputs, run) == []
    report = result["root_control"]
    report[field] = (
        {"core.db": 0, "market.db": 0}
        if field == "observed_schemas"
        else not report[field]
        if type(report[field]) is bool
        else True
    )
    assert gate.release_native_findings(result, inputs, run)


@pytest.mark.parametrize("field", ["head", "source_sha256", "source_files", "root_control_source"])
def test_native_release_report_requires_complete_current_source_bindings(field: str) -> None:
    result, inputs, run = _native_release_report_data()
    inputs[field] = None
    assert gate.release_native_findings(result, inputs, run)


def test_native_release_declared_ranges_never_become_original_root_observations() -> None:
    result, inputs, run = _native_release_report_data()
    assert result["root_control"]["declared_candidate_schemas"] == {
        "core.db": [0, 0],
        "market.db": [0, 0],
    }
    assert result["root_control"]["root_reply"]["observation"]["schemas"] is None
    result["root_control"]["root_reply"]["observation"]["schemas"] = {"core.db": 0, "market.db": 0}
    assert gate.release_native_findings(result, inputs, run)


def test_native_cleanup_large_limits_are_only_exact_source_qualified_leaves(tmp_path: Path) -> None:
    control = cast("ModuleType", gate._root_role_module())
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        prefix = control._ReleasePrefix(parent, "DATA", "build")
        try:
            prefix.admit("spot/bundle.tar", b"bundle DATA", bundle=True)
            prefix.admit("spot/runtime-wheels/public.whl", b"member DATA")
            prefix.check_size("spot/bundle.tar", control.RELEASE_BUNDLE_LIMIT)
            prefix.check_size("spot/runtime-wheels/public.whl", control.RELEASE_MEMBER_LIMIT)
            with pytest.raises(control.ControlError):
                prefix.check_size("spot/bundle.tar", control.RELEASE_BUNDLE_LIMIT + 1)
            with pytest.raises(control.ControlError):
                prefix.check_size("spot/other.tar", control.ROLE_ARTIFACT_LIMIT + 1)
            with pytest.raises(control.ControlError):
                prefix.admit("spot/unrelated/bundle.tar", b"DATA", bundle=True)
        finally:
            prefix.close()
        other = control._ReleasePrefix(parent, "OTHER", "other")
        try:
            with pytest.raises(control.ControlError):
                other.admit("spot/bundle.tar", b"DATA", bundle=True)
        finally:
            other.close()
    finally:
        os.close(parent)


@pytest.mark.parametrize("replacement", ["renamed", "symlink"])
def test_native_fixture_anchor_refuses_changed_ancestry_without_foreign_touch(
    tmp_path: Path,
    replacement: str,
) -> None:
    """Ordinary FD identity DATA only; never a Root constructor/UID acceptance."""
    control = cast("ModuleType", gate._root_role_module())
    owned, foreign = tmp_path / "owned", tmp_path / "foreign"
    owned.mkdir()
    foreign.mkdir()
    sentinel = foreign / "sentinel"
    sentinel.write_bytes(b"foreign untouched")
    root = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    child = os.open("owned", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root)
    anchor = control._ReleaseAnchor.__new__(control._ReleaseAnchor)
    anchor.fds = [root, child]
    anchor.root = anchor.identity(os.fstat(root))
    anchor.edges = [(root, "owned", child, anchor.identity(os.fstat(child)))]
    anchor.fd = child
    try:
        anchor.check()
        owned.rename(tmp_path / "retained-owned")
        if replacement == "symlink":
            owned.symlink_to(foreign, target_is_directory=True)
        else:
            owned.mkdir()
        with pytest.raises(control.ControlError):
            anchor.check()
        assert sentinel.read_bytes() == b"foreign untouched"
        assert list(foreign.iterdir()) == [sentinel]
    finally:
        anchor.close()


@pytest.mark.parametrize("change", ["version", "hash", "missing"])
def test_root_qualification_rechecks_original_backend_lock_without_trusting_stage(
    change: str,
) -> None:
    control = cast("ModuleType", gate._root_role_module())
    source = {"requirements-dev.lock": (PROJECT_ROOT / "requirements-dev.lock").read_bytes()}
    verifier = gate._role_captured_helper(
        "deploy/router/release_manifest.py",
        (PROJECT_ROOT / "deploy/router/release_manifest.py").read_bytes(),
    )
    control._release_backend(verifier, source)
    original = source["requirements-dev.lock"]
    if change == "version":
        source["requirements-dev.lock"] = original.replace(
            b"setuptools==84.0.0", b"setuptools==83.0.0"
        )
    elif change == "hash":
        source["requirements-dev.lock"] = original.replace(
            control.RELEASE_BACKEND_SHA.encode("ascii"), b"0" * 64
        )
    else:
        source["requirements-dev.lock"] = (
            b"--only-binary=:all:\n--require-hashes\nother==1.0 --hash=sha256:" + b"0" * 64 + b"\n"
        )
    with pytest.raises(control.ControlError):
        control._release_backend(verifier, source)


def test_native_artifact_copy_enforces_aggregate_budget_before_next_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ordinary small public files, no Root role/large input/artifact qualification claim."""
    control = cast("ModuleType", gate._root_role_module())
    source = {
        "requirements.lock": (
            b"--only-binary=:all:\n--require-hashes\ndata-dep==1.0 --hash=sha256:"
            + b"0" * 64
            + b"\n"
        ),
        "requirements-dev.lock": (PROJECT_ROOT / "requirements-dev.lock").read_bytes(),
        "pyproject.toml": b'[project]\nname="data-project"\nversion="1.0"\n',
    }
    verifier = gate._role_captured_helper(
        "deploy/router/release_manifest.py",
        (PROJECT_ROOT / "deploy/router/release_manifest.py").read_bytes(),
    )
    build = tmp_path / "DATA"
    spot = build / "spot"
    names = {
        "runtime-wheels": "data_dep-1.0-py3-none-any.whl",
        "backend-wheels": "setuptools-84.0.0-py3-none-any.whl",
        "project-wheel": "data_project-1.0-py3-none-any.whl",
    }
    for directory, name in names.items():
        leaf = spot / directory
        leaf.mkdir(parents=True)
        (leaf / name).write_bytes(b"xx")
    (spot / "bundle.tar").write_bytes(b"xx")
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    prefix = control._ReleasePrefix(parent, "DATA", "build")
    prefix.fd = os.open(build, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    prefix.identity = os.fstat(prefix.fd).st_dev, os.fstat(prefix.fd).st_ino
    trees = control._ReleaseTrees.__new__(control._ReleaseTrees)
    trees.build = str(build)
    trees.prefixes = {str(build): prefix}
    trees.anchors = {}
    reads: list[int] = []
    original_read = os.pread

    def read(fd: int, size: int, offset: int) -> bytes:
        reads.append(size)
        return original_read(fd, size, offset)

    monkeypatch.setattr(control, "RELEASE_STAGE_LIMIT", 3)  # Narrow finite DATA budget only.
    monkeypatch.setattr(os, "pread", read)
    try:
        with pytest.raises(control.ControlError):
            control._release_copy_artifacts(trees, -1, -1, source, verifier)
        assert reads == [3]
        assert sorted(spot.iterdir()) == sorted(
            [spot / name for name in names] + [spot / "bundle.tar"]
        )
    finally:
        prefix.close()
        os.close(parent)


def test_windows_artifact_reader_refuses_known_oid_alias_before_helper_blob_or_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    names = {
        "scripts/deploy/build_image_context.py": b"public context DATA",
        "scripts/deploy/build_sbox_bootstrap.py": b"public builder DATA",
        "deploy/router/release_manifest.py": b"public verifier DATA",
    }
    seen, _blobs = _public_git_data(monkeypatch, names)
    original = gate._role_git_bytes
    alias = next(
        iter(
            _public_metadata_data(
                {
                    "scripts/deploy/build_image_context.py": names[
                        "scripts/deploy/build_image_context.py"
                    ]
                }
            )[2]
        )
    )
    denied = next(iter(gate._PUBLIC_DENIED_OIDS))
    imports: list[str] = []

    def metadata(*arguments: str) -> bytes:
        raw = original(*arguments)
        if arguments[0] in {"ls-tree", "ls-files"}:
            return raw.replace(alias.encode("ascii"), denied.encode("ascii"))
        return raw

    def no_import(*_args: object, **_kwargs: object) -> None:
        imports.append("FORBIDDEN_IMPORT")
        pytest.fail("refused helper alias must not be loaded")

    monkeypatch.setattr(gate, "_role_git_bytes", metadata)
    monkeypatch.setattr(gate, "_role_captured_helper", no_import)
    with pytest.raises(gate.InfraError, match="Git identity changed"):
        gate._role_windows_artifact_reader()
    assert imports == []
    assert not any(arguments[0] in {"cat-file", "show", "archive"} for arguments in seen)


def test_new_native_case_missing_admitted_public_template_refuses_before_any_blob_or_build(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen, _blobs = _public_git_data(monkeypatch, {"public/keep": b"DATA"})
    with pytest.raises(gate.InfraError, match="required public template unavailable"):
        gate._release_public_pack(
            tmp_path,
            tmp_path / "pack.tar.gz",
            LABEL,
            RouterJob("pytest", "A", root_control=gate.RELEASE_NATIVE_CASE),
        )
    assert not any(arguments[0] in {"cat-file", "show", "archive"} for arguments in seen)
    assert list(tmp_path.iterdir()) == []


# Brain-role CLI fixture: closed DATA grammar, not a native result or provider approval.
def _brain_cli_report_data() -> tuple[dict[str, Any], dict[str, Any], str]:
    run = "BRAIN--role-" + "f" * 32
    inputs = {
        "head": "a" * 40,
        "source_sha256": "b" * 64,
        "source_files": 17,
        "root_control_source": {"linux_gate.py": "c" * 64, "linux_si9_root_control.py": "d" * 64},
        "original_installer_sha256": "3" * 64,
    }

    def consumer(pid: int) -> dict[str, Any]:
        return {
            "pid": pid,
            "start_ticks": pid * 2,
            "uid": [1003] * 4,
            "gid": [1004] * 4,
            "groups": [],
            "caps": dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0),
            "no_new_privs": True,
            "wait_status": 0,
        }

    def image(pid: int) -> dict[str, Any]:
        return {
            "pid": pid,
            "start_ticks": pid * 2,
            "uid": [0] * 4,
            "wait_status": 0,
            "eof": True,
            "reaped": True,
        }

    def reply(token: str, status: str) -> dict[str, Any]:
        return {
            "format": "trader.native-release.v1",
            "request_id": token * 32,
            "operation": "cli-install",
            "provider": "claude_cli",
            "version": "2.1.292",
            "state": "PASS",
            "reason": status,
            "observation": {
                "status": status,
                "provider": "claude_cli",
                "version": "2.1.292",
                "target_root": "/data/bin/claude_cli/2.1.292",
                "tar_sha256": "9" * 64,
                "installed_tree_format": "brain.cli.tree.v1",
                "installed_tree_sha256": "7" * 64,
                "installed_tree_measured": True,
                "activated": False,
                "executed": False,
            },
        }

    report = {
        "format": "linux-gate.root-control.brain-cli-installed.v1",
        "case": "brain-cli-installed",
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": 7,
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs["head"],
        "source_sha256": inputs["source_sha256"],
        "source_files": 17,
        "source_before_after_held": True,
        "fixture_approval_only": True,
        "fixture_artifact_bytes": 128,
        "approval_row_replacements": 1,
        "original_installer_sha256": "3" * 64,
        "derived_installer_sha256": "5" * 64,
        "artifact_sha256": "6" * 64,
        "installed_tree_sha256": "7" * 64,
        "fixture_tar_sha256": "9" * 64,
        "fixture_context_sha256": "8" * 64,
        "root_replies": [
            reply("a", "CLI_TREE_INSTALLED"),
            reply("b", "CLI_TREE_ALREADY_INSTALLED"),
        ],
        "consumer_children": [consumer(11), consumer(12)],
        "image_children": [image(21), image(22)],
        "baseline_unbound": {"stage": "unbound", "first": {"accepted": False}},
        "baseline_consumer": consumer(13),
        "duplicate_same_job": True,
        "restart_without_install": True,
        "physical_tree_unchanged": True,
        "foreign_operations_refused": True,
        "cleanup": "COMPLETE",
        "removed_prefixes": [
            "/scratch/brain-cli-installed-" + "f" * 32,
            "/data/bin",
            "/data/releases",
            "/run/trader-vps",
            "/opt/trader",
            "/usr/local/lib/python3.14/site-packages/deploy",
            "/usr/local/lib/trader-vps",
        ],
        "production_release_accepted": False,
        "tree_pin_published": False,
        "activated": False,
        "executed": False,
        "phase_accepted": False,
    }
    result = {
        "machine": "aarch64",
        "root_control": report,
        "complete": True,
        "root_control_source": inputs["root_control_source"],
        "steps": {
            "snapshot": {"exit": 0, "files": 17},
            "root-control": {"exit": 0},
            "snapshot-after": {"exit": 0, "files": 17},
        },
    }
    return result, inputs, run


def test_brain_cli_job_is_one_closed_b_case_on_its_explicit_target() -> None:
    """Mutant: permit an A leg, caller selector, foreign case or default another target."""
    args = gate._parser().parse_args(
        [
            "router-pytest",
            "--leg",
            "B",
            "--root-control",
            "brain-cli-installed",
            "--target",
            "test2",
        ]
    )
    job = gate._router_job_of(args)
    assert job == RouterJob("pytest", "B", (), "brain-cli-installed", "test2")
    assert job.step == "root-control-brain-cli-installed"
    for mode, leg, selectors, case in (
        ("pytest", "A", (), "brain-cli-installed"),
        ("pytest", "B", ("tests/unit",), "brain-cli-installed"),
        ("legs", "", (), "brain-cli-installed"),
        ("pytest", "B", (), "brain-cli-installed-shell"),
    ):
        with pytest.raises(UsageError):
            RouterJob(mode, leg, selectors, case, "test2")


def test_brain_cli_courier_reuses_public_recipe_and_current_source_pins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutant: send the old case, an external payload, or omit an admitted IMAGE file."""
    names = {
        name: ("public " + name).encode()
        for name in (
            "scripts/linux_gate.py",
            "scripts/linux_si9_root_control.py",
            "scripts/deploy/build_claude_bundle.py",
            "scripts/deploy/verify_claude_bundle.py",
            "deps/locks/safebox.lock",
            "deploy/router/supervisor.py",
            "deploy/router/supervisor_image.py",
            "deploy/router/trader_release.py",
            "deploy/router/release_manifest.py",
            "deploy/router/brain_cli_install.py",
            "deploy/router/brain_root_policy.py",
            "deploy/router/brain_spawn_helper.py",
            "deploy/router/brain_account_homes.py",
            "requirements.lock",
            "requirements-dev.lock",
        )
    }
    seen, _blobs = _public_git_data(monkeypatch, names)
    pack = tmp_path / "router-pack.tar.gz"
    job = RouterJob("pytest", "B", (), "brain-cli-installed", "test2")
    _counts, sealed, source = gate._release_public_pack(tmp_path, pack, LABEL, job)
    monkeypatch.setattr(
        gate, "_role_prepare_courier", lambda *_args, **_kwargs: pytest.fail("OLD_COURIER")
    )
    inputs = gate._role_courier_inputs(tmp_path, pack, job, sealed, source)
    document = json.loads((tmp_path / "role-payload.json").read_bytes())
    binding = json.loads((tmp_path / "binding.json").read_bytes())
    with tarfile.open(tmp_path / "payload.tar.gz", "r:gz") as archive:
        assert archive.getnames() == ["release-inputs.json"]
        reader = archive.extractfile("release-inputs.json")
        assert reader is not None
        with reader:
            recipe = json.load(reader)
    assert document["case"] == recipe["case"] == "brain-cli-installed"
    assert document["format"] == "linux-gate.release-native-payload.v1"
    assert binding["format"] == "linux-gate.release-native-bootstrap-binding.v1"
    assert document["artifacts"].keys() == {"release-inputs.json"}
    assert (
        inputs["original_installer_sha256"]
        == hashlib.sha256(names["deploy/router/brain_cli_install.py"]).hexdigest()
    )
    assert recipe["source_files"] == document["source_files"]
    assert recipe["metadata"] == [list(row) for row in sealed.rows]
    assert not any(args[0] == "archive" for args in seen)


@pytest.mark.parametrize(
    "missing",
    [
        "deploy/router/brain_account_homes.py",
        "scripts/deploy/verify_claude_bundle.py",
        "deps/locks/safebox.lock",
    ],
)
def test_brain_cli_missing_public_closure_refuses_before_any_blob(
    missing: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutant: drop the closed metadata closure check and read/build from incomplete input."""
    names = {name: b"public DATA" for name in gate._BRAIN_CLI_REQUIRED_SOURCE if name != missing}
    seen, _blobs = _public_git_data(monkeypatch, names)
    with pytest.raises(gate.InfraError, match="brain CLI required public source closure"):
        gate._release_public_pack(
            tmp_path,
            tmp_path / "pack",
            LABEL,
            RouterJob("pytest", "B", (), "brain-cli-installed", "test2"),
        )
    assert not any(args[0] in {"cat-file", "archive", "show"} for args in seen)


def test_brain_cli_native_report_is_component_only_with_optional_resource_metadata() -> None:
    """Mutant: omit a real role/restart/provenance judgment or use diagnostics as admission."""
    result, inputs, run = _brain_cli_report_data()
    assert gate.brain_cli_native_findings(result, inputs, run) == []
    result["root_control"]["resource_observations"] = [{"loadavg": None, "error_kind": "OSError"}]
    assert gate.brain_cli_native_findings(result, inputs, run) == []


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("source_head",), "e" * 40),
        (("source_before_after_held",), False),
        (("fixture_approval_only",), False),
        (("fixture_artifact_bytes",), 129),
        (("approval_row_replacements",), 2),
        (("original_installer_sha256",), "e" * 64),
        (("derived_installer_sha256",), "3" * 64),
        (("baseline_unbound", "first", "accepted"), True),
        (("baseline_consumer", "uid"), [0] * 4),
        (("consumer_children", 0, "caps", "CapEff"), 1),
        (("consumer_children", 1, "wait_status"), 256),
        (("image_children", 0, "uid"), [1003] * 4),
        (("image_children", 1, "eof"), False),
        (("image_children", 1, "reaped"), False),
        (("image_children", 1, "wait_status"), 256),
        (("root_replies", 0, "request_id"), "b" * 32),
        (("root_replies", 1, "reason"), "CLI_TREE_INSTALLED"),
        (("root_replies", 1, "observation", "installed_tree_sha256"), "e" * 64),
        (("root_replies", 0, "observation", "tar_sha256"), "e" * 64),
        (("root_replies", 0, "observation", "activated"), True),
        (("restart_without_install",), False),
        (("duplicate_same_job",), False),
        (("physical_tree_unchanged",), False),
        (("foreign_operations_refused",), False),
        (("cleanup",), "UNKNOWN"),
        (("removed_prefixes",), []),
        (("production_release_accepted",), True),
        (("tree_pin_published",), True),
        (("activated",), True),
        (("executed",), True),
        (("phase_accepted",), True),
    ],
)
def test_brain_cli_native_report_rejects_unproven_native_or_promoted_facts(
    path: tuple[str | int, ...], value: Any
) -> None:
    result, inputs, run = _brain_cli_report_data()
    current: Any = result["root_control"]
    for key in path[:-1]:
        current = current[key]
    current[path[-1]] = value
    assert gate.brain_cli_native_findings(result, inputs, run)


def test_brain_cli_native_report_requires_exact_current_sources_and_steps() -> None:
    result, inputs, run = _brain_cli_report_data()
    result["root_control_source"]["linux_gate.py"] = "e" * 64
    assert gate.brain_cli_native_findings(
        result,
        {
            **inputs,
            "root_control_source": {
                "linux_gate.py": "c" * 64,
                "linux_si9_root_control.py": "d" * 64,
            },
        },
        run,
    )
    result, inputs, run = _brain_cli_report_data()
    del result["steps"]["snapshot-after"]
    assert gate.brain_cli_native_findings(result, inputs, run)
    result, inputs, run = _brain_cli_report_data()
    result["root_control"]["image_children"][1] = result["root_control"]["image_children"][0].copy()
    assert gate.brain_cli_native_findings(result, inputs, run)


def test_brain_cli_retirement_proves_data_bin_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mutant: reuse old release-only retirement and miss the installed CLI prefix."""
    original = Path.lstat

    def observed(path: Path) -> os.stat_result:
        if str(path) == "/data/bin":
            return cast("os.stat_result", object())
        if str(path).startswith(
            ("/scratch/", "/opt/", "/run/trader-vps", "/data/releases", "/usr/local/")
        ):
            raise FileNotFoundError(path)
        return original(path)

    monkeypatch.setattr(Path, "lstat", observed)
    run = "BRAIN--role-" + "f" * 32
    gate._release_prefix_absence(run)
    with pytest.raises(gate.InfraError, match="prefix is not proven retired"):
        gate._release_prefix_absence(run, brain_cli=True)


def test_core_trade_is_one_closed_b_case_on_the_phase6_target() -> None:
    """Only the fixed ten-scenario component case, never a command/selector/UID API."""
    args = gate._parser().parse_args(
        ["router-pytest", "--leg", "B", "--root-control", "core-trade", "--target", "test"]
    )
    job = gate._router_job_of(args)
    assert job == RouterJob("pytest", "B", (), "core-trade", "test")
    assert job.step == "root-control-core-trade"
    for mode, leg, selectors, case, target in (
        ("pytest", "A", (), "core-trade", "test"),
        ("pytest", "B", ("tests/unit",), "core-trade", "test"),
        ("legs", "", (), "core-trade", "test"),
        ("pytest", "B", (), "core-trade-shell", "test"),
        ("pytest", "B", (), "core-trade", "test2"),
        ("pytest", "B", (), "core-trade", "test3"),
    ):
        with pytest.raises(UsageError):
            RouterJob(mode, leg, selectors, case, target)


def test_core_trade_dispatch_simulation_cannot_be_native_evidence() -> None:
    assert linux_core_trade_control.findings(
        {"complete": True, "root_control": {"unit_dispatch_only": True}}, {}, {}
    )


APPROVED_LEAF = "claude-cli-2.1.292-approved.tar.gz"
APPROVED_COMPRESSED_SHA = "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"
APPROVED_TAR_SHA = "ba65b816a32aa7538de48768295524650b886cb50a55d8c74c52438d0285d576"
APPROVED_ARTIFACT_SHA = "24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0"
APPROVED_TREE_SHA = "4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238"


def _approved_brain_report_data() -> tuple[dict[str, Any], dict[str, Any], str]:
    result, inputs, run = _brain_cli_report_data()
    report = result["root_control"]
    for name in (
        "fixture_approval_only",
        "fixture_artifact_bytes",
        "derived_installer_sha256",
        "fixture_tar_sha256",
        "fixture_context_sha256",
        "approval_row_replacements",
    ):
        del report[name]
    inputs["approved_vendor_bundle"] = {
        "file": APPROVED_LEAF,
        "size": 110318926,
        "sha256": APPROVED_COMPRESSED_SHA,
    }
    report.update(
        {
            "format": "linux-gate.root-control.brain-cli-approved-installed.v1",
            "case": "brain-cli-approved-installed",
            "actual_approved_vendor": True,
            "approval_data_overridden": False,
            "namespace_test_only": True,
            "installed_installer_sha256": report["original_installer_sha256"],
            "bundle_bytes": 110318926,
            "bundle_sha256": APPROVED_COMPRESSED_SHA,
            "tar_bytes": 250808320,
            "tar_sha256": APPROVED_TAR_SHA,
            "artifact_bytes": 250798072,
            "artifact_sha256": APPROVED_ARTIFACT_SHA,
            "installed_tree_sha256": APPROVED_TREE_SHA,
            "context_sha256": "8" * 64,
        }
    )
    report["removed_prefixes"][0] = "/scratch/brain-cli-approved-installed-" + "f" * 32
    for reply in report["root_replies"]:
        reply["observation"]["tar_sha256"] = APPROVED_TAR_SHA
        reply["observation"]["installed_tree_sha256"] = APPROVED_TREE_SHA
    return result, inputs, run


def test_approved_brain_job_is_one_literal_b_only_component_case() -> None:
    job = RouterJob("pytest", "B", (), "brain-cli-approved-installed", "test2")
    assert job.step == "root-control-brain-cli-approved-installed"
    for mode, leg, args, case in (
        ("pytest", "A", (), "brain-cli-approved-installed"),
        ("pytest", "B", ("tests/unit",), "brain-cli-approved-installed"),
        ("legs", "", (), "brain-cli-approved-installed"),
        ("pytest", "B", (), "brain-cli-approved-installed-shell"),
    ):
        with pytest.raises(gate.UsageError):
            RouterJob(mode, leg, args, case, "test2")


def _approved_bootstrap_metadata_functions() -> dict[str, Any]:
    """Run the actual pure metadata definitions and their duplicate-key dependency."""
    wanted = {"refuse", "pairs", "path_ok", "approved_payload_rows", "rows_ok"}
    nodes = [
        node
        for node in ast.parse(gate._ROOT_ROLE_START).body
        if isinstance(node, ast.FunctionDef) and node.name in wanted
    ]
    assert {node.name for node in nodes} == wanted
    scope: dict[str, Any] = {"json": json, "re": re}
    module = ast.Module(body=[], type_ignores=[])
    module.body.extend(nodes)
    exec(  # noqa: S102 -- Fixed trusted pure definitions, no native bootstrap statements.
        compile(module, "<bootstrap-pure-metadata>", "exec"), scope
    )
    return scope


def _approved_bootstrap_binding() -> tuple[dict[str, Any], dict[str, Any]]:
    rows = {
        "release-inputs.json": {"size": 32, "sha256": "1" * 64},
        APPROVED_LEAF: {"size": 110318926, "sha256": APPROVED_COMPRESSED_SHA},
    }
    return {"format": "linux-gate.release-native-bootstrap-binding.v1", "payload": rows}, {
        "format": "linux-gate.release-native-payload.v1",
        "case": "brain-cli-approved-installed",
        "artifacts": rows,
    }


def test_approved_payload_metadata_admits_one_exact_large_leaf_and_keeps_source_default() -> None:
    scope = _approved_bootstrap_metadata_functions()
    binding, body = _approved_bootstrap_binding()
    allowed = scope["approved_payload_rows"](binding, body)
    assert allowed is True
    scope["rows_ok"](binding["payload"], allowed)
    # The same row is never admitted to source/wheel/default input tables.
    with pytest.raises(SystemExit):
        scope["rows_ok"](binding["payload"])
    scope["rows_ok"]({"ordinary": {"size": 33554432, "sha256": "1" * 64}})
    with pytest.raises(SystemExit):
        scope["rows_ok"]({"ordinary": {"size": 33554433, "sha256": "1" * 64}}, approved=True)


def test_approved_payload_metadata_refuses_duplicate_json_keys() -> None:
    scope = _approved_bootstrap_metadata_functions()
    _binding, body = _approved_bootstrap_binding()
    raw = json.dumps(body)
    duplicate = raw.replace('"case":', '"case": "brain-cli-approved-installed", "case":', 1)
    assert duplicate != raw
    with pytest.raises(SystemExit):
        # The same original duplicate-key decoder now runs at the outer manifest read.
        json.loads(duplicate, object_pairs_hook=scope["pairs"])


@pytest.mark.parametrize(
    "fault",
    ["case", "format", "binding-format", "name", "hash", "size", "agreement", "extra", "bool-size"],
)
def test_approved_payload_metadata_refuses_every_noncanonical_large_input(fault: str) -> None:
    scope = _approved_bootstrap_metadata_functions()
    binding, body = _approved_bootstrap_binding()
    if fault == "case":
        body["case"] = "brain-cli-installed"
    elif fault == "format":
        body["format"] = "linux-gate.role-payload.v1"
    elif fault == "binding-format":
        binding["format"] = "linux-gate.role-bootstrap-binding.v1"
    elif fault == "name":
        binding["payload"]["foreign.tar.gz"] = binding["payload"].pop(APPROVED_LEAF)
    elif fault == "hash":
        binding["payload"][APPROVED_LEAF]["sha256"] = "0" * 64
    elif fault in {"size", "bool-size"}:
        binding["payload"][APPROVED_LEAF]["size"] = True if fault == "bool-size" else 110318927
    elif fault == "agreement":
        body["artifacts"] = {"release-inputs.json": {"size": 32, "sha256": "1" * 64}}
    else:
        binding["payload"]["foreign"] = {"size": 1, "sha256": "1" * 64}
    with pytest.raises(SystemExit):
        scope["rows_ok"](binding["payload"], approved=scope["approved_payload_rows"](binding, body))


def test_approved_courier_missing_fixed_canonical_artifact_has_no_synthetic_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = {name: ("public " + name).encode() for name in gate._BRAIN_CLI_REQUIRED_SOURCE}
    names.update(
        {
            "scripts/linux_gate.py": b"gate DATA",
            "scripts/linux_si9_root_control.py": b"control DATA",
            "requirements.lock": b"public lock DATA",
            "requirements-dev.lock": b"public dev lock DATA",
        }
    )
    _public_git_data(monkeypatch, names)
    pack = tmp_path / "router-pack.tar.gz"
    job = RouterJob("pytest", "B", (), "brain-cli-approved-installed", "test2")
    _, sealed, source = gate._release_public_pack(tmp_path, pack, LABEL, job)
    canonical = tmp_path / "canonical-cache"
    seen: list[tuple[Path, int]] = []

    def absent(path: Path, limit: int) -> bytes:
        seen.append((path, limit))
        raise FileNotFoundError("fixed approved artifact absent")

    monkeypatch.setattr(gate, "_root_role_cache", lambda: canonical)
    monkeypatch.setattr(gate, "_role_host_artifact", absent)
    with pytest.raises(FileNotFoundError, match="fixed approved artifact absent"):
        gate._role_courier_inputs(tmp_path, pack, job, sealed, source)
    assert seen == [
        (
            canonical
            / "p7-claude-provider/continuation-20261124/brain-approved-vendor-control"
            / "approved-payload"
            / APPROVED_LEAF,
            110318926,
        )
    ]
    assert not (tmp_path / "payload.tar.gz").exists()
    assert not (tmp_path / "role-payload.json").exists()


def test_approved_report_keeps_original_case_and_real_vendor_flags_separate() -> None:
    old, old_inputs, run = _brain_cli_report_data()
    assert gate.brain_cli_native_findings(old, old_inputs, run) == []
    approved, inputs, run = _approved_brain_report_data()
    assert gate.brain_cli_approved_native_findings(approved, inputs, run) == []
    assert gate.brain_cli_native_findings(approved, inputs, run)
    assert gate.brain_cli_approved_native_findings(old, old_inputs, run)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("actual_approved_vendor", False),
        ("approval_data_overridden", True),
        ("namespace_test_only", False),
        ("installed_installer_sha256", "f" * 64),
        ("bundle_bytes", 110318927),
        ("bundle_sha256", "f" * 64),
        ("tar_bytes", 250808321),
        ("tar_sha256", "f" * 64),
        ("artifact_bytes", 128),
        ("artifact_sha256", "f" * 64),
        ("installed_tree_sha256", "f" * 64),
        ("context_sha256", "unknown"),
        ("executed", True),
        ("activated", True),
        ("phase_accepted", True),
        ("production_release_accepted", True),
        ("fixture_approval_only", True),
    ],
)
def test_approved_report_refuses_override_or_promoted_or_unbound_facts(
    field: str, value: object
) -> None:
    result, inputs, run = _approved_brain_report_data()
    result["root_control"][field] = value
    assert gate.brain_cli_approved_native_findings(result, inputs, run)


@pytest.mark.parametrize("fault", ["input_sha", "input_size", "root_tar", "installer_source"])
def test_approved_report_binds_actual_input_and_root_observation(fault: str) -> None:
    result, inputs, run = _approved_brain_report_data()
    if fault == "input_sha":
        inputs["approved_vendor_bundle"]["sha256"] = "0" * 64
    elif fault == "input_size":
        inputs["approved_vendor_bundle"]["size"] += 1
    elif fault == "root_tar":
        result["root_control"]["root_replies"][0]["observation"]["tar_sha256"] = "0" * 64
    else:
        inputs["original_installer_sha256"] = "0" * 64
    assert gate.brain_cli_approved_native_findings(result, inputs, run)


@pytest.mark.parametrize("present", ["none", "/data/bin", "scratch"])
def test_approved_retirement_proves_its_own_scratch_and_data_bin_absent(
    present: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = "APPROVED--role-" + "a" * 32
    scratch = "/scratch/brain-cli-approved-installed-" + "a" * 32
    seen: list[str] = []

    def probe(path: Path) -> Any:
        raw = str(path)
        seen.append(raw)
        if raw == (scratch if present == "scratch" else present):
            return SimpleNamespace()
        raise FileNotFoundError

    monkeypatch.setattr(Path, "lstat", probe)
    if present == "none":
        gate._release_prefix_absence(run, brain_cli=True, approved=True)
        assert {scratch, "/data/bin"} <= set(seen)
        assert "/scratch/brain-cli-installed-" + "a" * 32 not in seen
    else:
        with pytest.raises(gate.InfraError, match="prefix is not proven retired"):
            gate._release_prefix_absence(run, brain_cli=True, approved=True)


@pytest.mark.parametrize("fault", ["missing", "wrong-size", "permission"])
def test_approved_artifact_metadata_refusal_precedes_all_public_source_capture(
    fault: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    canonical = tmp_path / "canonical-cache"
    fixed = (
        canonical
        / "p7-claude-provider/continuation-20261124/brain-approved-vendor-control"
        / "approved-payload"
        / APPROVED_LEAF
    )
    if fault == "wrong-size":
        fixed.parent.mkdir(parents=True)
        fixed.write_bytes(b"x")
    if fault == "permission":
        original = Path.lstat

        def denied(path: Path) -> os.stat_result:
            if path == fixed:
                raise PermissionError("fixed metadata refused")
            return original(path)

        monkeypatch.setattr(Path, "lstat", denied)

    def forbidden(*_args: object, **_kwargs: object) -> Any:
        pytest.fail("source capture or content read preceded artifact metadata admission")

    monkeypatch.setattr(gate, "check_link", lambda *_args: None)
    monkeypatch.setattr(gate, "_root_role_cache", lambda: canonical)
    for name in (
        "_public_source_metadata",
        "_public_source_bytes",
        "_release_public_pack",
        "_role_host_artifact",
    ):
        monkeypatch.setattr(gate, name, forbidden)
    run_dir = tmp_path / "uncreated-run"
    with pytest.raises(gate.InfraError, match="fixed artifact metadata") as caught:
        gate._router_role_run(
            cast("gate.RouterLink", object()),
            LABEL,
            RouterJob("pytest", "B", (), "brain-cli-approved-installed", "test2"),
            run_dir,
        )
    assert not run_dir.exists()
    if fault == "permission":
        assert isinstance(caught.value.__cause__, PermissionError)
    elif fault == "missing":
        assert isinstance(caught.value.__cause__, FileNotFoundError)
    else:
        assert caught.value.__cause__ is None


def test_approved_artifact_preflight_uses_only_fixed_leaf_stat_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    canonical = tmp_path / "canonical-cache"
    fixed = (
        canonical
        / "p7-claude-provider/continuation-20261124/brain-approved-vendor-control"
        / "approved-payload"
        / APPROVED_LEAF
    )
    seen: list[Path] = []

    def metadata(path: Path) -> os.stat_result:
        seen.append(path)
        return cast(
            "os.stat_result", SimpleNamespace(st_mode=stat.S_IFREG | 0o444, st_size=110318926)
        )

    monkeypatch.setattr(gate, "_root_role_cache", lambda: canonical)
    monkeypatch.setattr(Path, "lstat", metadata)
    monkeypatch.setattr(gate, "_role_host_artifact", lambda *_args: pytest.fail("CONTENT_READ"))
    gate._brain_cli_approved_preflight()
    assert seen == [fixed]


@pytest.mark.parametrize("case", ["brain-cli-installed", "brain-cli-approved-installed"])
def test_fixed_artifact_preflight_is_only_on_the_new_case_before_original_capture(
    case: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    def capture(**_kwargs: object) -> Any:
        seen.append("source")
        raise LookupError("CAPTURE_BOUNDARY")

    monkeypatch.setattr(gate, "check_link", lambda *_args: None)
    monkeypatch.setattr(gate, "_brain_cli_approved_preflight", lambda: seen.append("metadata"))
    monkeypatch.setattr(gate, "_public_source_metadata", capture)
    with pytest.raises(LookupError, match="CAPTURE_BOUNDARY"):
        gate._router_role_run(
            cast("gate.RouterLink", object()),
            LABEL,
            RouterJob("pytest", "B", (), case, "test2"),
            tmp_path / "run",
        )
    assert seen == (
        ["metadata", "source"] if case == "brain-cli-approved-installed" else ["source"]
    )
