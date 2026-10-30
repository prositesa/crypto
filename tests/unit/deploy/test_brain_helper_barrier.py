# Existing deploy tests use standalone IMAGE namespace imports.
# ruff: noqa: INP001
"""Owned process/FD controls; synthetic releases and directory profiles are DATA.

No provider, credential, model, charter or install approval is produced. Ordinary
uid1000 controls do not prove native Root or fixed production mount custody.
The separate closed Root driver contains hardening inside a real child process.
"""

from __future__ import annotations

import io
import json
import os
import select
import signal
from contextlib import suppress
from pathlib import Path
from typing import NoReturn, cast

import pytest
from deploy.router import supervisor as sup
from deploy.router import supervisor_image as image
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Short actual Unix socket paths.
from tests.unit.deploy.test_supervisor import Clock

_RESULT_CAP = 8192


def _root_state_specs(
    root: Path, kind: str, directories: list[sup.SafeDirectory]
) -> tuple[tuple[sup.ServiceSpec, ...], sup.SafeDirectory | None, int | None]:
    if kind in {"brain", "brain-ssh"}:
        release = image.BrainRelease(
            Path("/opt/brain-sb/fixture-1"), "fixture-1", 1, "a" * 64, "b" * 64
        )
        program = image.ActiveRelease(Path("/data/releases/1"), 0)
        table = image.brain_services(cast("image.Kernel", sup), program, release, ("codex_cli",))
        return (table.specs if kind == "brain" else table.specs[:1]), None, None
    specs: tuple[sup.ServiceSpec, ...] = (
        sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/")),
    )
    if kind != "core":
        return specs, None, None
    heartbeat_path = root / "heartbeat"
    heartbeat_path.mkdir(mode=0o700)
    os.chown(heartbeat_path, 1001, 1001)
    heartbeat = sup.SafeDirectory(heartbeat_path, 1001)
    directories.append(heartbeat)
    specs += (
        sup.core_service(Path("/data/releases/1"), Path("/etc/trader/bootstrap.toml"), (1004,)),
    )
    return specs, heartbeat, 2


def _root_state_child(root: Path, kind: str, result_fd: int) -> NoReturn:
    """Only original 934 Kernel APIs: real Root directories/control; no child launch."""
    result: dict[str, object] = {"kind": kind, "actual_uid": os.geteuid(), "pid": os.getpid()}
    instance: sup.Supervisor | None = None
    directories: list[sup.SafeDirectory] = []
    keys = sup.KeyPayload(bytearray())
    clock = Clock()
    try:
        for name in ("run", "logs", "state"):
            path = root / name
            path.mkdir(mode=0o700)
            directories.append(sup.SafeDirectory(path, 0))
        run, logs, state = directories
        specs, heartbeat, poll = _root_state_specs(root, kind, directories)
        instance = sup.Supervisor(
            specs,
            clock=clock,
            keys=keys,
            run=run,
            logs=sup.LogSink(logs, keys, io.StringIO()),
            state=state,
            heartbeat=heartbeat,
            build_utc_ns=0,
            watchdog_poll_s=poll,
        )
        instance.listen(1005)
        admitted: list[str] = []

        def stop_only_tick(owner: sup.Supervisor) -> None:
            admitted.append("NATIVE_CUSTODY_ADMITTED")
            owner.stopping_at = clock.mono_ns()

        result.update(
            state_uid=state.uid,
            heartbeat_uid=None if heartbeat is None else heartbeat.uid,
            service_names=list(instance.services),
            ssh_argv=list(specs[0].argv),
            tick_after_ownership=admitted,
            control_is_real_socket=instance.control is not None,
        )
        # Contain actual prctl/signal changes in this child. Tick is a scheduling
        # cut AFTER the real serve ownership guard; it launches no services.
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(sup.Supervisor, "tick", stop_only_tick)
            try:
                instance.serve()
            except sup.SupervisorError as error:
                result.update(outcome="HELD", code=str(error))
            else:
                result["outcome"] = "ADMITTED"
        result["no_service_children"] = all(row.child is None for row in instance.services.values())
    except BaseException as error:  # noqa: BLE001 -- Fork child must never unwind parent fixtures.
        result.update(outcome="UNEXPECTED", exception_type=type(error).__name__)
    finally:
        if instance is not None:
            instance.close()
        keys.close()
        for directory in reversed(directories):
            directory.close()
    raw = (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    if len(raw) > _RESULT_CAP:
        os._exit(71)
    try:
        view = memoryview(raw)
        while view:
            written = os.write(result_fd, view)
            if written <= 0:
                os._exit(71)
            view = view[written:]
        os.close(result_fd)
    except OSError:
        os._exit(71)
    os._exit(0)


def _root_state_case(root: Path, kind: str) -> dict[str, object]:
    if os.geteuid() != 0:
        return {"outcome": "ROOT_REQUIRED", "actual_uid": os.geteuid(), "kind": kind}
    root.mkdir(mode=0o700)
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        os.close(read_fd)
        try:
            _root_state_child(root, kind, write_fd)
        except BaseException:  # noqa: BLE001 -- Never unwind parent pytest cleanup in a fork child.
            os._exit(71)
    os.close(write_fd)
    alive = pid
    pid_fd = os.pidfd_open(pid, 0)
    try:
        assert select.select([read_fd], [], [], 10)[0], "owned Root state fixture deadline"
        data = bytearray()
        while len(data) <= _RESULT_CAP:
            assert select.select([read_fd], [], [], 10)[0], "owned Root result stream deadline"
            part = os.read(read_fd, _RESULT_CAP + 1 - len(data))
            if not part:
                break
            data.extend(part)
        assert 0 < len(data) <= _RESULT_CAP
        result = json.loads(data)
        assert type(result) is dict
        poller = select.poll()
        poller.register(pid_fd, select.POLLIN)
        assert poller.poll(5000), "owned Root state fixture reap deadline"
        _, status = os.waitpid(pid, 0)
        alive = 0
        assert status == 0
        assert result["pid"] == pid
        return cast("dict[str, object]", result)
    finally:
        if alive:
            with suppress(ProcessLookupError):
                os.kill(alive, signal.SIGKILL)
            with suppress(ChildProcessError):
                os.waitpid(alive, 0)
        os.close(read_fd)
        os.close(pid_fd)


@pytest.mark.parametrize("kind", ["brain", "brain-ssh"])
def test_brain_role_root_state_admission_uses_existing_kernel_api(
    tmp_path: Path, kind: str
) -> None:
    result = _root_state_case(tmp_path / kind, kind)
    if os.geteuid() != 0:
        assert result["outcome"] == "ROOT_REQUIRED"
        return
    print("BRAIN_ROOT_STATE_PROOF " + json.dumps(result, sort_keys=True), flush=True)  # noqa: T201 -- Retain actual native guard failure before desired assertion.
    assert result["outcome"] == "ADMITTED", result
    assert result["state_uid"] == 0
    assert result["tick_after_ownership"] == ["NATIVE_CUSTODY_ADMITTED"]
    assert result["no_service_children"] is True


@pytest.mark.parametrize("kind", ["vps", "core"])
def test_normal_vps_or_core_root_state_remains_refused(tmp_path: Path, kind: str) -> None:
    result = _root_state_case(tmp_path / kind, kind)
    if os.geteuid() != 0:
        assert result["outcome"] == "ROOT_REQUIRED"
        return
    assert result["outcome"] == "HELD", result
    assert result["tick_after_ownership"] == []
    assert result["state_uid"] == 0
    assert result["no_service_children"] is True


def _native_root_state_control() -> None:
    """ROOT-only closed driver, compatible with committed 934 original APIs."""
    if os.geteuid() != 0:
        raise AssertionError("actual native Root required")
    import shutil  # noqa: PLC0415 -- Root control owns only its named /run fixture.

    root = Path(f"/run/brain-state-barrier-fixture-{os.getpid()}")
    root.mkdir(mode=0o700)
    try:
        rows = {
            kind: _root_state_case(root / kind, kind)
            for kind in ("brain", "brain-ssh", "vps", "core")
        }
        good = all(rows[k]["outcome"] == "ADMITTED" for k in ("brain", "brain-ssh"))
        denied = all(rows[k]["outcome"] == "HELD" for k in ("vps", "core"))
        print(  # noqa: T201 -- Synthetic release/paths, actual Root custody and guard outcomes only.
            "BRAIN_ROOT_STATE_PROOF "
            + json.dumps(
                {
                    "status": "ROOT_STATE_PASS" if good and denied else "ROOT_STATE_RED",
                    "rows": rows,
                    "controls": 4,
                    "fixed_production_paths_or_deployment_proof": False,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        assert good
        assert denied
    finally:
        shutil.rmtree(root)
