# Existing deploy controls use the original standalone namespace.
# ruff: noqa: INP001
"""Optional normalized-archive path custody, with no mount/GEN/runtime admission claim.

Directory metadata and supplied mountinfo are public test fixtures. The job
admission ABI is isolated for metadata-recheck tests; the original launch builder
and the original Supervisor/FD/child path are exercised separately. No archive
payload is opened or hashed. P12 still owns the actual normalized event consumer.
"""

from __future__ import annotations

import json
import os
import select
import socket
import struct
import sys
from contextlib import ExitStack
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import lab_job, lab_sandbox
from deploy.router import supervisor as sup
from deploy.router import supervisor_image as image
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.deploy.test_lab_job_channel import _channel, _rights, _StartupFailure
from tests.unit.deploy.test_lab_job_fds import JobIo, limits, line, restrict_job
from tests.unit.deploy.test_lab_job_fds import job_io as job_io  # noqa: PLC0414 -- Original actual four-FD fixture.
from tests.unit.deploy.test_model_worker_supervisor import model_owner as model_owner  # noqa: PLC0414 -- Original actual-child fixture.

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

KEY = "TRADER_LAB_EVENT_ARCHIVE_ROOT"
FRAME = 4096
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
ENV_CHILD = r"""
import json,os
os.write(10,(json.dumps({'archive':os.environ.get('TRADER_LAB_EVENT_ARCHIVE_ROOT'),
                         'slots':[8,9,10,11]})+'\n').encode())
os.write(2,b'ORIGINAL_ARCHIVE_ENV_CHILD\n')
"""


@dataclass
class Clock:
    mono: int = 1

    def mono_ns(self) -> int:
        return self.mono

    def wall_ns(self) -> int:
        return 1


def wire(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def mountinfo(root: Path, *, flags: str = "ro") -> str:
    return f"17 11 0:7 / {root} {flags},nosuid - tmpfs fixture rw\n"


def supply_mountinfo(monkeypatch: pytest.MonkeyPatch, data: Callable[[], str]) -> None:
    original = type(image.LAB_JOB_PROFILE).read_text

    def read_text(path: Path, *args: object, **kwargs: object) -> str:
        if str(path) == "/proc/self/mountinfo":
            return data()
        return original(path, *args, **kwargs)  # type: ignore[arg-type]  # Only the fixed mountinfo observation is adapted.

    monkeypatch.setattr(type(image.LAB_JOB_PROFILE), "read_text", read_text)


def test_absent_archive_never_reads_metadata_or_invents_a_history_alias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_path(_value: object) -> Path:
        pytest.fail("absent archive root attempted path discovery")

    monkeypatch.setenv(KEY, "/history/archive")
    monkeypatch.setattr(image, "_model_path", unexpected_path)
    assert image._event_archive_root(None) is None


@pytest.mark.parametrize("condition", ["ro", "rw", "ancestor", "duplicate"])
def test_archive_requires_a_unique_exact_read_only_directory_mount(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    condition: str,
) -> None:
    root = tmp_path / "declared-normalized-events"
    root.mkdir()
    data = mountinfo(root, flags="rw" if condition == "rw" else "ro")
    if condition == "ancestor":
        data = mountinfo(tmp_path)
    elif condition == "duplicate":
        data += mountinfo(root)
    supply_mountinfo(monkeypatch, lambda: data)
    observed = image._event_archive_root(str(root))
    assert observed == (root if condition == "ro" else None)
    output = capsys.readouterr().out
    assert ("LAB_EVENT_ARCHIVE_UNAVAILABLE" in output) == (condition != "ro")
    assert str(root) not in output


@pytest.mark.parametrize(
    "condition",
    ["missing", "file", "symlink", "ancestor-symlink", "relative", "native-bool", "private"],
)
def test_invalid_archive_metadata_is_visible_and_withheld_without_payload_reads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    condition: str,
) -> None:
    root = tmp_path / "events"
    root.mkdir()
    value: object = str(root)
    if condition == "missing":
        value = str(tmp_path / "missing")
    elif condition == "file":
        regular = tmp_path / "public-file"
        regular.write_bytes(b"never-read-as-an-archive")
        value = str(regular)
    elif condition == "symlink":
        alias = tmp_path / "alias"
        alias.symlink_to(root, target_is_directory=True)
        value = str(alias)
    elif condition == "ancestor-symlink":
        parent = tmp_path / "alias-parent"
        parent.symlink_to(tmp_path, target_is_directory=True)
        value = str(parent / root.name)
    elif condition == "relative":
        value = "relative-events"
    elif condition == "native-bool":
        value = True
    else:
        # Existing _model_path policy refuses the private root. No private file
        # is created, opened, copied or hashed by this control.
        value = "/data/vault/events-public-fixture"
    supply_mountinfo(monkeypatch, lambda: mountinfo(root))
    assert image._event_archive_root(value) is None
    output = capsys.readouterr().out
    assert "LAB_EVENT_ARCHIVE_UNAVAILABLE" in output
    assert str(value) not in output


class MetadataModule:
    """Admission supplier double only; original fixed launch builder stays real."""

    JobResources = lab_job.JobResources
    JobBounds = lab_job.JobBounds
    LabJobPolicy = lab_job.LabJobPolicy
    build_job_launch = staticmethod(lab_job.build_job_launch)

    @staticmethod
    def admit_backtest_job(
        worker_request_json: bytes,
        input_fds: tuple[int, int],
        *,
        cleanup_deadline_ns: int,
        policy: lab_job.LabJobPolicy,
        clock: sup.Clock,
        checkpoint: Callable[[], None],
    ) -> lab_job.BacktestJob:
        checkpoint()
        assert worker_request_json == b"{}"
        assert clock.mono_ns() < cleanup_deadline_ns
        return lab_job.BacktestJob(
            worker_request_json,
            input_fds,
            (os.fstat(input_fds[0]).st_size, os.fstat(input_fds[1]).st_size),
            "1" * 64,
            "2" * 64,
            lab_job.JobDeadlines(1000, 100, 150, cleanup_deadline_ns),
            policy.resources,
            policy.bounds,
            "B",
            None,
        )


class ImageFixture:
    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.root, self.monkeypatch = root, monkeypatch
        self.profile = root / "lab-worker.json"
        self.kernel = cast("image.Kernel", sup)
        self.release = image.ActiveRelease(root, 0)
        self.archive = root / "events"
        self.archive.mkdir()
        self.mounts = mountinfo(self.archive)
        monkeypatch.setattr(image, "LAB_JOB_PROFILE", self.profile)
        monkeypatch.setattr(image, "_regular", self.regular)
        monkeypatch.setattr(image, "_image_module", self.module)
        supply_mountinfo(monkeypatch, lambda: self.mounts)

    @staticmethod
    def regular(path: Path, uid: int, mode: int | None = None, *, read: bool = True) -> bytes:
        assert uid == 0
        assert mode is None
        return path.read_bytes() if read else b""

    @staticmethod
    def module(path: Path, name: str) -> object:
        if path == image.LAB_JOB_MODULE:
            assert name == "_lab_job"
            return MetadataModule
        assert (path, name) == (image.LAB_SANDBOX_MODULE, "_lab_sandbox")
        return lab_sandbox

    def write_profile(self, extra: dict[str, object]) -> None:
        resource = {
            "uid": sup.LAB_UID,
            "gid": sup.LAB_GID,
            "address_space_bytes": 1 << 30,
            "cpu_seconds": 60,
            "open_files": 64,
            "file_size_bytes": 0,
            "processes": 1,
        }
        bounds = {
            "max_job_bytes": FRAME,
            "max_recipe_bytes": FRAME,
            "max_output_bytes": FRAME,
            "max_events": 1,
            "max_cases": 1,
            "bar_capacity": 1,
            "max_financial_boundaries": None,
        }
        self.profile.write_bytes(
            wire(
                {
                    "python": sys.executable,
                    "resources": resource,
                    "bounds": bounds,
                    "max_control_bytes": FRAME,
                    "max_stderr_bytes": FRAME,
                    "frame_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS,
                }
                | extra
            )
        )

    def declaration(self) -> tuple[sup.ServiceSpec, sup.ModelPolicy]:
        value = image._lab_job_service(self.kernel, self.release)
        assert value is not None
        return value


@pytest.mark.parametrize("variant", ["old6", "null", "valid", "bad"])
def test_optional_profile_preserves_backtest_and_only_retains_verified_metadata_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    variant: str,
) -> None:
    fixture = ImageFixture(tmp_path, monkeypatch)
    extra: dict[str, object] = (
        {}
        if variant == "old6"
        else {
            "event_archive_root": None
            if variant == "null"
            else str(fixture.archive)
            if variant == "valid"
            else True
        }
    )
    fixture.write_profile(extra)
    spec, policy = fixture.declaration()
    hooks = cast("image._ImageJobHooks", policy.jobs)
    assert hooks.event_archive_root == (fixture.archive if variant == "valid" else None)
    assert policy.metadata is None
    assert policy.chronos is None
    assert policy.jobs is not None
    assert spec.event_archive_root is None
    assert KEY not in spec.environment()
    assert ("LAB_EVENT_ARCHIVE_UNAVAILABLE" in capsys.readouterr().out) == (variant == "bad")


def test_job_profile_stays_closed_and_missing_profile_stays_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = ImageFixture(tmp_path, monkeypatch)
    assert image._lab_job_service(fixture.kernel, fixture.release) is None
    fixture.write_profile({"event_archive_root": None, "environment": {KEY: "untrusted"}})
    with pytest.raises(image.ImageError, match="closed installed"):
        fixture.declaration()


@pytest.mark.parametrize("became_writable", [False, True])
def test_original_prepare_rechecks_same_archive_metadata_without_changing_job_abi(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, job_io: JobIo, became_writable: bool
) -> None:
    fixture = ImageFixture(tmp_path, monkeypatch)
    fixture.write_profile({"event_archive_root": str(fixture.archive)})
    _, policy = fixture.declaration()
    hooks = cast("image._ImageJobHooks", policy.jobs)
    assert hooks.event_archive_root == fixture.archive
    if became_writable:
        fixture.mounts = mountinfo(fixture.archive, flags="rw")
    launch = hooks.prepare(
        b"{}",
        job_io.descriptors[:2],
        job_io.descriptors[2:],
        cleanup_deadline_ns=200,
        clock=Clock(),
    )
    assert launch.event_archive_root == (None if became_writable else fixture.archive)
    assert launch.argv[:4] == (sys.executable, "-I", "-m", "trader_lab")
    assert (
        launch.processing_deadline_ns,
        launch.delivery_deadline_ns,
        launch.cleanup_deadline_ns,
    ) == (100, 150, 200)
    metadata = json.loads(launch.metadata)
    assert metadata["input_verification"] == "WORKER_PENDING"
    assert KEY not in metadata
    assert "event_archive_root" not in metadata


def test_original_checkpoint_timeout_is_not_hidden_as_optional_archive_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, job_io: JobIo
) -> None:
    fixture = ImageFixture(tmp_path, monkeypatch)
    fixture.write_profile({"event_archive_root": str(fixture.archive)})
    _, policy = fixture.declaration()
    hooks = cast("image._ImageJobHooks", policy.jobs)
    clock = Clock()
    original = image._event_archive_root

    def metadata_runs_out_of_original_time(value: object) -> Path | None:
        result = original(value)
        clock.mono = 200
        return result

    monkeypatch.setattr(image, "_event_archive_root", metadata_runs_out_of_original_time)
    with pytest.raises(TimeoutError, match="original job cleanup"):
        hooks.prepare(
            b"{}",
            job_io.descriptors[:2],
            job_io.descriptors[2:],
            cleanup_deadline_ns=200,
            clock=clock,
        )
    assert clock.mono_ns() == 200


def test_fixed_environment_exists_only_on_actual_backtest_job_and_never_inherits_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, job_io: JobIo
) -> None:
    monkeypatch.setenv(KEY, "/history/archive")
    idle = sup.ServiceSpec("lab", (sys.executable,), tmp_path)
    core = sup.ServiceSpec("core", (sys.executable,), tmp_path)
    assert KEY not in idle.environment()
    assert KEY not in core.environment()
    job = replace(
        idle,
        nproc=1,
        lab_job_fds=job_io.descriptors,
        lab_limits=limits(),
        lab_sandbox=restrict_job,
        event_archive_root=tmp_path,
    )
    assert job.environment()[KEY] == str(tmp_path)
    assert KEY not in replace(job, event_archive_root=None).environment()
    chronos = replace(
        idle,
        argv=(sys.executable, "-I", "-m", "trader_lab.model_worker", "--workload", "CHRONOS_BOLT"),
    )
    assert KEY not in chronos.environment()
    for ordinary in (idle, core, chronos):
        with pytest.raises(sup.SupervisorError, match="actual BACKTEST"):
            replace(ordinary, event_archive_root=tmp_path)
    read_end, write_end = os.pipe2(os.O_CLOEXEC)
    response_read, response_write = os.pipe2(os.O_CLOEXEC)
    try:
        model = replace(
            idle,
            model_io_fds=(read_end, response_write),
            lab_sandbox=lambda: lab_sandbox.apply_lab_sandbox(
                lab_sandbox.LabSandboxPolicy(workload="MODEL_INFERENCE")
            ),
        )
        assert KEY not in model.environment()
        with pytest.raises(sup.SupervisorError, match="actual BACKTEST"):
            replace(model, event_archive_root=tmp_path)
    finally:
        for fd in (read_end, write_end, response_read, response_write):
            os.close(fd)


class ArchiveLaunch(_StartupFailure):
    def __init__(self, directory: Path, archive: Path | None) -> None:
        super().__init__(directory)
        self.archive = archive

    def prepare(
        self,
        worker_request_json: bytes,
        input_fds: tuple[int, int],
        output_fds: tuple[int, int],
        *,
        cleanup_deadline_ns: int,
        clock: sup.Clock,
    ) -> sup.LabJobLaunch:
        return replace(
            super().prepare(
                worker_request_json,
                input_fds,
                output_fds,
                cleanup_deadline_ns=cleanup_deadline_ns,
                clock=clock,
            ),
            event_archive_root=self.archive,
        )


@pytest.mark.parametrize("configured", [False, True])
def test_actual_original_open_job_passes_fixed_env_and_restores_source_spec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, model_owner: sup.Supervisor, configured: bool
) -> None:
    compile(ENV_CHILD, "<actual BACKTEST fixed archive env child>", "exec")
    original_command = sup.ServiceSpec.command

    def command(spec: sup.ServiceSpec) -> tuple[str, ...]:
        if spec.lab_job_fds is not None:
            # Only the existing privileged command boundary is adapted. The real
            # start/fork/NNP/filter/FD/environment/exec/reap path stays original.
            return sys.executable, "-I", "-c", ENV_CHILD
        return original_command(spec)

    monkeypatch.setattr(sup.ServiceSpec, "command", command)
    with ExitStack() as stack:
        connection, peer = socket.socketpair()
        stack.enter_context(connection)
        stack.enter_context(peer)
        peer.settimeout(WAIT_S)
        channel, session = _channel(model_owner, connection, tmp_path)
        archive = tmp_path if configured else None
        channel.policy = sup.ModelPolicy(
            None, FRAME, FUNCTIONAL_JOURNAL_WAIT_MS, ArchiveLaunch(tmp_path, archive)
        )
        original = model_owner.services["lab"].spec
        for name in ("job-data-only", "recipe-data-only"):
            path = tmp_path / name
            path.write_bytes(b"declared-public-input")
            source = stack.enter_context(path.open("rb"))
            session.incoming_fds.append(os.dup(source.fileno()))
        deadline = model_owner.clock.mono_ns() + WAIT_NS
        received: list[int] = []
        try:
            channel._open_job(
                session,
                {
                    "op": "open_job",
                    "workload": "BACKTEST_JOB",
                    "worker_request_json": "{}",
                    "cleanup_deadline_ns": deadline,
                },
                model_owner.clock.mono_ns(),
            )
            assert model_owner.services["lab"].spec is original
            assert KEY not in original.environment()
            raw, ancillary, flags, _ = peer.recvmsg(
                FRAME, socket.CMSG_SPACE(struct.calcsize("2i")), socket.MSG_CMSG_CLOEXEC
            )
            received = _rights(ancillary)
            assert not flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC)
            assert len(received) == 2
            header = json.loads(raw)
            assert set(header) == {
                "workload",
                "input_verification",
                "op",
                "generation",
                "worker_pid",
                "worker_uid",
                "requested_uid",
                "control_max_bytes",
            }
            assert header["worker_uid"] is None
            assert header["input_verification"] == "WORKER_PENDING"
            assert json.loads(line(received[0])) == {
                "archive": str(archive) if configured else None,
                "slots": [8, 9, 10, 11],
            }
            assert line(received[1]) == b"ORIGINAL_ARCHIVE_ENV_CHILD\n"
            child = session.child
            assert child is not None
            assert child.pid_fd is not None
            assert select.select([child.pid_fd], [], [], WAIT_S)[0]
            model_owner._reap(model_owner.clock.mono_ns())
            assert model_owner.services["lab"].child is None
            assert model_owner.services["lab"].retiring_io is None
            assert not model_owner.services["lab"].cleanup_unconfirmed
            assert session.cleanup_deadline == deadline
        finally:
            for fd in received:
                os.close(fd)
            channel._finish(session)
