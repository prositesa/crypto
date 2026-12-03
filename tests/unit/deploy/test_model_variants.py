# Existing deploy controls use the standalone namespace.
# ruff: noqa: INP001
"""Closed model selection through the original child/FD owner, never runtime admission.

The maintained fixture adapts only the privileged command/identity boundary.
Actual Supervisor.start/fork/pidfd/NNP/seccomp/exec and pipe transfer remain real.
IMAGE tests use explicit public local fixture manifests; no model is loaded.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import hashlib
import json
import os
import select
import socket
import stat
import struct
import sys
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import lab_sandbox as sandbox
from deploy.router import supervisor as sup
from deploy.router import supervisor_image as image
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.deploy.test_lab_job_fds import line
from tests.unit.deploy.test_model_worker_supervisor import _start, restrict_model
from tests.unit.deploy.test_model_worker_supervisor import model_owner as model_owner  # noqa: PLC0414 -- Original actual-child fixture.

if TYPE_CHECKING:
    from pathlib import Path

FRAME = 65536
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
FOREIGN_MIN = 64
FIN_FIELDS = {
    "op",
    "generation",
    "worker_uid",
    "worker_pid",
    "model",
    "runtime_sha256",
    "max_request_bytes",
    "max_response_bytes",
    "retained_results",
    "control_max_bytes",
}
CHRONOS_FIELDS = FIN_FIELDS - {"model"} | {"workload", "model_id", "model_revision"}
MODEL_EXEC = r"""
import ctypes,errno,fcntl,json,os,signal,socket,stat,sys
libc=ctypes.CDLL(None,use_errno=True)
libc.prctl.restype=ctypes.c_int
assert libc.prctl(ctypes.c_int(39),ctypes.c_ulong(0),ctypes.c_ulong(0),
                  ctypes.c_ulong(0),ctypes.c_ulong(0)) == 1
for fd,direction in ((8,os.O_RDONLY),(9,os.O_WRONLY)):
    assert stat.S_ISFIFO(os.fstat(fd).st_mode)
    assert fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE == direction
for family in (socket.AF_INET,socket.AF_INET6,socket.AF_UNIX):
    try: item=socket.socket(family,socket.SOCK_STREAM)
    except OSError as error: assert error.errno == errno.EPERM
    else: item.close();raise AssertionError('socket permitted')
try: os.fstat(int(sys.argv[2]))
except OSError as error: assert error.errno == errno.EBADF
else: raise AssertionError('foreign socket inherited')
os.write(1,(json.dumps({'workload':sys.argv[1],'actual_nnp':True,'fifo_only':True,
                       'socket_denied':True,'foreign_closed':True})+'\n').encode())
signal.pause()
"""


def encoded(row: object) -> bytes:
    return json.dumps(
        row, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def metadata(*, chronos: bool) -> bytes:
    identity = (
        {"model_id": "amazon/chronos-bolt-small", "model_revision": "7" * 40}
        if chronos
        else {"model": {"fixture": "finbert"}}
    )
    return encoded(
        identity
        | {
            "runtime_sha256": "1" * 64,
            "max_request_bytes": FRAME,
            "max_response_bytes": FRAME,
            "retained_results": 2,
        }
    )


def rights(ancillary: list[tuple[int, int, bytes]]) -> list[int]:
    result: list[int] = []
    for level, kind, data in ancillary:
        assert (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS)
        result.extend(struct.unpack(f"{len(data) // struct.calcsize('i')}i", data))
    return result


def assert_ready_header(
    channel: sup._ModelChannel,
    session: sup._ModelSession,
    selected: str,
    uid: int,
) -> dict[str, object]:
    child = session.child
    assert child is not None
    assert child.pid_fd is not None
    assert json.loads(line(child.log_fd)) == {
        "workload": selected,
        "actual_nnp": True,
        "fifo_only": True,
        "socket_denied": True,
        "foreign_closed": True,
    }
    assert channel._lab_identity(child)
    assert session.public_metadata is None
    assert session.model_workload == selected
    assert session.model_metadata == metadata(chronos=selected == "CHRONOS_BOLT")
    channel._publish_opened(session)
    header = json.loads(session.outgoing)
    assert set(header) == (CHRONOS_FIELDS if selected == "CHRONOS_BOLT" else FIN_FIELDS)
    assert header["generation"] == session.generation
    assert header["worker_pid"] == child.pid
    assert header["worker_uid"] == uid
    assert header["control_max_bytes"] == FRAME
    if selected == "CHRONOS_BOLT":
        assert header["workload"] == selected
    return cast("dict[str, object]", header)


@pytest.mark.parametrize("workload", [None, "FINBERT", "CHRONOS_BOLT"])
def test_original_channel_selects_one_model_and_transfers_exact_bound_fifo_header(
    model_owner: sup.Supervisor,
    monkeypatch: pytest.MonkeyPatch,
    workload: str | None,
) -> None:
    compile(MODEL_EXEC, "<actual selected model after-exec>", "exec")
    core = _start(model_owner, "core")
    monkeypatch.setattr(sup, "LAB_UID", os.getuid())
    foreign_a, foreign_b = socket.socketpair()
    connection, peer = socket.socketpair()
    foreign = fcntl.fcntl(foreign_a.fileno(), fcntl.F_DUPFD_CLOEXEC, FOREIGN_MIN)
    os.set_inheritable(foreign, True)  # noqa: FBT003 -- Prove original child closes an inheritable foreign socket.
    received: list[int] = []
    channel = sup._ModelChannel.__new__(sup._ModelChannel)
    channel.owner = model_owner
    original = replace(
        model_owner.services["lab"].spec,
        model_io_fds=None,
        lab_sandbox=None,
        argv=(sys.executable, "-I", "-c", MODEL_EXEC, "FINBERT", str(foreign)),
    )
    chronos = replace(
        original, argv=(sys.executable, "-I", "-c", MODEL_EXEC, "CHRONOS_BOLT", str(foreign))
    )
    model_owner.services["lab"].spec = original
    channel.policy = sup.ModelPolicy(
        metadata(chronos=False),
        FRAME,
        FUNCTIONAL_JOURNAL_WAIT_MS,
        chronos=sup.ChronosModel(chronos, metadata(chronos=True)),
        model_sandbox=restrict_model,
    )
    now = model_owner.clock.mono_ns()
    session = sup._ModelSession(channel, connection, core, 1, now + WAIT_NS)
    channel.session = session
    try:
        request: dict[str, object] = {
            "op": "open",
            "deadline_ns": now + WAIT_NS,
            "cleanup_deadline_ns": now + WAIT_NS,
        }
        if workload is not None:
            request["workload"] = workload
        channel._open(session, request, now)
        selected = workload or "FINBERT"
        header = assert_ready_header(channel, session, selected, os.getuid())
        child = session.child
        assert child is not None
        assert model_owner.services["lab"].spec is original
        channel._flush(session)
        peer.settimeout(WAIT_S)
        wire, ancillary, flags, _ = peer.recvmsg(FRAME, socket.CMSG_SPACE(struct.calcsize("2i")))
        received = rights(ancillary)
        assert flags == 0
        assert json.loads(wire) == header
        assert len(received) == 2
        assert session.rights_delivered
        assert not session.descriptors
        for fd, direction in zip(received, (os.O_RDONLY, os.O_WRONLY), strict=True):
            assert stat.S_ISFIFO(os.fstat(fd).st_mode)
            assert fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == direction
        assert (session.deadline, session.cleanup_deadline) == (now + WAIT_NS, now + WAIT_NS)
        assert sup._ModelChannel._alive(child)
    finally:
        for fd in received:
            os.close(fd)
        channel._finish(session)
        peer.close()
        os.close(foreign)
        foreign_a.close()
        foreign_b.close()
    # The maintained fixture performs actual bounded reaping; no retired ACK is fabricated.


@pytest.mark.parametrize(
    "extra",
    [
        {"workload": "OTHER"},
        {"workload": True},
        {"argv": []},
        {"profile": "elsewhere"},
        {"callback": "anything"},
    ],
)
def test_model_selector_refuses_open_extensions_outside_its_closed_schema(
    tmp_path: Path, extra: dict[str, object]
) -> None:
    spec = sup.ServiceSpec("lab", (sys.executable, "-I", "-c", "pass"), tmp_path)
    channel = sup._ModelChannel.__new__(sup._ModelChannel)
    channel.policy = sup.ModelPolicy(
        metadata(chronos=False), FRAME, FUNCTIONAL_JOURNAL_WAIT_MS, model_sandbox=restrict_model
    )
    request = {"op": "open", "deadline_ns": WAIT_NS, "cleanup_deadline_ns": WAIT_NS} | extra
    with pytest.raises(ValueError, match=r"model open fields|closed model workload|ModelWorkload"):
        channel._model_selection(request, spec)


def test_missing_chronos_is_unavailable_before_pipe_creation_without_fin_substitution(
    model_owner: sup.Supervisor,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    core = _start(model_owner, "core")
    connection, peer = socket.socketpair()
    channel = sup._ModelChannel.__new__(sup._ModelChannel)
    channel.owner = model_owner
    channel.policy = sup.ModelPolicy(
        metadata(chronos=False), FRAME, FUNCTIONAL_JOURNAL_WAIT_MS, model_sandbox=restrict_model
    )
    now = model_owner.clock.mono_ns()
    session = sup._ModelSession(channel, connection, core, 1, now + WAIT_NS)
    channel.session = session
    original = model_owner.services["lab"].spec

    def unexpected_pipe(_flags: int) -> tuple[int, int]:
        pytest.fail("an unavailable Chronos request allocated a new child channel")

    monkeypatch.setattr(os, "pipe2", unexpected_pipe)
    try:
        with pytest.raises(sup.SupervisorError, match="unavailable"):
            channel._open(
                session,
                {
                    "op": "open",
                    "workload": "CHRONOS_BOLT",
                    "deadline_ns": now + WAIT_NS,
                    "cleanup_deadline_ns": now + WAIT_NS,
                },
                now,
            )
        assert session.child is None
        assert not session.descriptors
        assert model_owner.services["lab"].spec is original
        assert not session.model_metadata
        assert session.model_workload is None
    finally:
        channel._finish(session)
        peer.close()


def test_model_branch_refuses_socket_and_missing_filter_before_any_fork(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    left, right = socket.socketpair()
    input_read, input_write = os.pipe2(os.O_CLOEXEC)
    output_read, output_write = os.pipe2(os.O_CLOEXEC)

    def unexpected_fork() -> int:
        pytest.fail("unprotected or non-FIFO Lab reached fork")

    monkeypatch.setattr(os, "fork", unexpected_fork)
    try:
        with pytest.raises(sup.SupervisorError, match="FIFO"):
            sup.ServiceSpec(
                "lab",
                (sys.executable,),
                tmp_path,
                model_io_fds=(left.fileno(), right.fileno()),
                lab_sandbox=restrict_model,
            )
        with pytest.raises(sup.SupervisorError, match="trusted Lab"):
            sup.ServiceSpec(
                "lab", (sys.executable,), tmp_path, model_io_fds=(input_read, output_write)
            )
        with pytest.raises(sup.SupervisorError, match=r"direction|FIFO"):
            sup.ServiceSpec(
                "lab",
                (sys.executable,),
                tmp_path,
                model_io_fds=(output_write, input_read),
                lab_sandbox=restrict_model,
            )
        with pytest.raises(sup.SupervisorError, match="owned FIFO"):
            sup._fork_exec(
                (sys.executable,),
                tmp_path,
                {},
                input_read,
                model_io_fds=(input_read, output_write),
                lab_sandbox=restrict_model,
            )
    finally:
        left.close()
        right.close()
        for fd in (input_read, input_write, output_read, output_write):
            os.close(fd)


def deny_model_install() -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.restype = ctypes.c_int
    number = sandbox._native_abi().seccomp
    filters = (sandbox._SockFilter * 4)(
        sandbox._SockFilter(0x20, 0, 0, 0),
        sandbox._SockFilter(0x15, 0, 1, number),
        sandbox._SockFilter(0x06, 0, 0, 0x00050000 | errno.EACCES),
        sandbox._SockFilter(0x06, 0, 0, 0x7FFF0000),
    )
    program = sandbox._SockFprog(len(filters), filters)
    assert (
        libc.prctl(
            ctypes.c_int(22),
            ctypes.c_ulong(2),
            ctypes.byref(program),
            ctypes.c_ulong(0),
            ctypes.c_ulong(0),
        )
        == 0
    )
    restrict_model()


def test_model_filter_install_failure_is_visible_on_original_stderr_before_exec(
    model_owner: sup.Supervisor,
) -> None:
    row = model_owner.services["lab"]
    row.spec = replace(
        row.spec,
        argv=(sys.executable, "-I", "-c", "import os;os.write(1,b'EXEC_REACHED')"),
        lab_sandbox=deny_model_install,
    )
    model_owner.start(row, model_owner.clock.mono_ns())
    child = row.child
    assert child is not None
    assert child.pid_fd is not None
    assert line(child.log_fd) == b"LAB_MODEL_START_FAILED LabSandboxError\n"
    assert select.select([child.pid_fd], [], [], WAIT_S)[0]
    status = os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
    assert status is not None
    assert status.si_status == 127
    model_owner._reap(model_owner.clock.mono_ns())
    assert row.child is None
    assert row.retiring_io is None
    assert not row.cleanup_unconfirmed


def chronos_manifest() -> dict[str, object]:
    return {
        "model_id": "amazon/chronos-bolt-small",
        "revision": "7" * 40,
        "weights_sha256": "1" * 64,
        "weights_bytes": 10,
        "config_sha256": "2" * 64,
        "config_bytes": 10,
        "runtime_wheels": [["fixture", "test-only", "3" * 64]],
    }


class ImageControls:
    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.kernel = cast("image.Kernel", sup)
        self.release = image.ActiveRelease(root, 0)
        self.fin_profile, self.chronos_profile = (
            root / "model-worker.json",
            root / "chronos-worker.json",
        )
        self.fin_manifest, self.chronos_manifest = (
            root / "fin-manifest.json",
            root / "chronos-manifest.json",
        )
        self.fin_data = {"model": {"fixture": "finbert"}, "files": [], "runtime_wheels": []}
        self.chronos_data = chronos_manifest()
        self.fin_manifest.write_bytes(encoded(self.fin_data))
        self.chronos_manifest.write_bytes(encoded(self.chronos_data))
        monkeypatch.setattr(image, "MODEL_PROFILE", self.fin_profile)
        monkeypatch.setattr(image, "CHRONOS_PROFILE", self.chronos_profile)
        monkeypatch.setattr(image, "_regular", self.regular)
        monkeypatch.setattr(image, "_image_module", self.module)
        monkeypatch.setattr(image, "read_only_mount", lambda _path, _mounts: True)
        monkeypatch.setattr(image, "_lab_role", lambda _kernel: None)
        self.job: tuple[sup.ServiceSpec, sup.ModelPolicy] | None = None
        monkeypatch.setattr(image, "_lab_job_service", self.jobs)

    @staticmethod
    def regular(path: Path, uid: int, mode: int | None = None, *, read: bool = True) -> bytes:
        assert uid == 0
        assert mode is None
        return path.read_bytes() if read else b""

    @staticmethod
    def module(path: Path, name: str) -> object:
        assert (path, name) == (image.LAB_SANDBOX_MODULE, "_lab_sandbox")
        return sandbox

    def jobs(
        self, _kernel: image.Kernel, _release: image.ActiveRelease
    ) -> tuple[sup.ServiceSpec, sup.ModelPolicy] | None:
        return self.job

    def profile(self, *, chronos: bool, control_bytes: int = FRAME) -> dict[str, object]:
        return {
            "python": sys.executable,
            "model_directory": str(self.release.path),
            "manifest": str(self.chronos_manifest if chronos else self.fin_manifest),
            "threads": 1,
            "nproc": 1,
            "max_manifest_bytes": FRAME,
            "max_request_bytes": FRAME,
            "max_response_bytes": FRAME,
            "retained_results": 2,
            "control_max_bytes": control_bytes,
            "frame_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS,
        }


def test_image_uses_fixed_driver_argv_and_original_manifest_hash_shapes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    controls = ImageControls(tmp_path, monkeypatch)
    controls.fin_profile.write_bytes(encoded(controls.profile(chronos=False)))
    controls.chronos_profile.write_bytes(encoded(controls.profile(chronos=True)))
    fin = image.model_service(controls.kernel, controls.release)
    chrono = image._chronos_service(controls.kernel, controls.release)
    assert fin is not None
    assert chrono is not None
    expected = (
        sys.executable,
        "-I",
        "-B",
        "-m",
        "trader_lab.model_worker",
        "--model-directory",
        str(tmp_path),
        "--manifest",
        str(controls.fin_manifest),
        "--uid",
        str(sup.LAB_UID),
        "--input-fd",
        "8",
        "--output-fd",
        "9",
        "--threads",
        "1",
        "--max-manifest-bytes",
        str(FRAME),
        "--max-request-bytes",
        str(FRAME),
        "--max-response-bytes",
        str(FRAME),
    )
    assert fin[0].argv == expected
    assert chrono[0].argv == (
        *expected[:5],
        "--workload",
        "CHRONOS_BOLT",
        *(
            str(controls.chronos_manifest) if word == str(controls.fin_manifest) else word
            for word in expected[5:]
        ),
    )
    assert fin[1].metadata is not None
    assert chrono[1].chronos is not None
    assert set(json.loads(fin[1].metadata)) == FIN_FIELDS - {
        "op",
        "generation",
        "worker_uid",
        "worker_pid",
        "control_max_bytes",
    }
    for spec, policy in (fin, chrono):
        assert spec.model_io_fds is None
        assert spec.lab_sandbox is None
        assert callable(policy.model_sandbox)
    row = json.loads(chrono[1].chronos.metadata)
    assert row["runtime_sha256"] == hashlib.sha256(encoded(controls.chronos_data)).hexdigest()
    assert set(row) == CHRONOS_FIELDS - {
        "op",
        "workload",
        "generation",
        "worker_uid",
        "worker_pid",
        "control_max_bytes",
    }
    assert (
        json.loads(fin[1].metadata)["runtime_sha256"]
        == hashlib.sha256(encoded(controls.fin_data)).hexdigest()
    )


@pytest.mark.parametrize("base", ["fin", "job", "both"])
@pytest.mark.parametrize("unavailable", ["missing", "malformed", "mismatch"])
def test_optional_chronos_cannot_disable_valid_fin_or_backtest_or_substitute_fin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    base: str,
    unavailable: str,
) -> None:
    controls = ImageControls(tmp_path, monkeypatch)
    if base in {"fin", "both"}:
        controls.fin_profile.write_bytes(encoded(controls.profile(chronos=False)))
    if base in {"job", "both"}:
        spec = sup.ServiceSpec("lab", (sys.executable, "-I", "-m", "trader_lab"), tmp_path)
        controls.job = (
            spec,
            sup.ModelPolicy(
                None, FRAME, FUNCTIONAL_JOURNAL_WAIT_MS, cast("sup.ModelJobHooks", object())
            ),
        )
    if unavailable == "malformed":
        controls.chronos_profile.write_bytes(b'{"wrong":true}')
    elif unavailable == "mismatch":
        controls.chronos_profile.write_bytes(
            encoded(controls.profile(chronos=True, control_bytes=FRAME + 1))
        )
    selected = image.lab_service(controls.kernel, controls.release)
    assert selected is not None
    spec, policy = selected
    assert policy.chronos is None
    assert (policy.metadata is not None) == (base in {"fin", "both"})
    assert (policy.jobs is not None) == (base in {"job", "both"})
    channel = sup._ModelChannel.__new__(sup._ModelChannel)
    channel.policy = policy
    with pytest.raises(sup.SupervisorError, match="unavailable"):
        channel._model_selection(
            {
                "op": "open",
                "workload": "CHRONOS_BOLT",
                "deadline_ns": WAIT_NS,
                "cleanup_deadline_ns": WAIT_NS,
            },
            spec,
        )
    output = capsys.readouterr().out
    assert ("CHRONOS_UNAVAILABLE" in output) == (unavailable != "missing")


@pytest.mark.parametrize(
    ("name", "value"),
    [("weights_bytes", True), ("config_bytes", 1.5), ("runtime_wheels", [["package", 1, "hash"]])],
)
def test_chronos_profile_refuses_wrong_native_manifest_types(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, value: object
) -> None:
    controls = ImageControls(tmp_path, monkeypatch)
    controls.chronos_data[name] = value
    controls.chronos_manifest.write_bytes(encoded(controls.chronos_data))
    controls.chronos_profile.write_bytes(encoded(controls.profile(chronos=True)))
    with pytest.raises(image.ImageError, match="Chronos"):
        image._chronos_service(controls.kernel, controls.release)
