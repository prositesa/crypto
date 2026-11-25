"""Own-UID workflow mechanisms only; never a target check or Root-positive fixture."""

from __future__ import annotations

# ruff: noqa: INP001, S101 -- Fixed CACHE-only pytest controls; assertions live outside tests/.
import copy
import importlib.util
import json
import os
import select
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, NoReturn
from unittest.mock import patch

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import ModuleType

FUNCTIONAL_WAIT_S = 30
WORKER_OWN_S = 60
NATIVE_READ_NS = 2_000_000_000
CONTROL_UID = 1000
READY = b"READY\n"
CHILD_SOURCE = (
    "import os,select\n"
    "os.write(1,b'READY\\n')\n"
    f"ready=select.select([0],[],[],{WORKER_OWN_S})[0]\n"
    "raise SystemExit(0 if ready and os.read(0,1)==b'x' else 3)\n"
)


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Pinned workflow control module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def modules() -> tuple[ModuleType, ModuleType, ModuleType]:
    assert sys.platform == "linux"
    assert os.getuid() == os.getgid() == CONTROL_UID
    area = Path(__file__).resolve().parent
    return (
        load(area / "native_binding.py", "same_check_unit_binding"),
        load(area / "native_readonly_probe.py", "same_check_unit_original_probe"),
        load(area / "read_once.py", "same_check_unit_unbound_host"),
    )


def emit(control: str, **values: object) -> None:
    sys.stdout.write(
        json.dumps(
            {"control": control, "scope": "OWN_UID1000_MECHANISM_NOT_TARGET_OR_ROOT", **values},
            sort_keys=True,
        )
        + "\n"
    )
    sys.stdout.flush()


@contextmanager
def own_child() -> Iterator[subprocess.Popen[bytes]]:
    compile(CHILD_SOURCE, "bounded-own-session-control", "exec")
    child = subprocess.Popen(  # noqa: S603 -- Fixed own isolated stdlib worker, no target/PID input.
        [sys.executable, "-I", "-S", "-B", "-c", CHILD_SOURCE],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    primary: BaseException | None = None
    try:
        assert child.stdout is not None
        assert select.select([child.stdout], [], [], FUNCTIONAL_WAIT_S)[0]
        assert os.read(child.stdout.fileno(), len(READY)) == READY
        yield child
    except BaseException as error:
        primary = error
        raise
    finally:
        failures: list[BaseException] = []
        try:
            out, error_out = child.communicate(
                b"x" if child.poll() is None else None, timeout=FUNCTIONAL_WAIT_S
            )
            assert child.returncode == 0
            assert not out
            assert not error_out
        except BaseException as error:  # noqa: BLE001 -- Retire this exact owned Popen child while preserving initiating failure.
            failures.append(error)
            if child.poll() is None:
                try:
                    child.kill()
                    child.wait(timeout=FUNCTIONAL_WAIT_S)
                except BaseException as retire_error:  # noqa: BLE001 -- Attempt all own child retirement duties independently.
                    failures.append(retire_error)
        for channel in (child.stdin, child.stdout, child.stderr):
            if channel is not None:
                try:
                    channel.close()
                except OSError as error:
                    failures.append(error)
        if failures:
            if primary is not None:
                prior = primary.__cause__
                raise primary from BaseExceptionGroup(
                    "own child retirement", ([prior] if prior else []) + failures
                )
            raise BaseExceptionGroup("own child retirement", failures)


def test_l1_actual_own_live_session_numeric_match(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    bridge, probe, _host = modules
    with own_child() as child:
        first = probe.proc_record(child.pid)
        expected = bridge.numeric(first)
        assert expected is not None
        assert expected["uid"] == expected["gid"] == [1000, 1000, 1000, 1000]
        assert expected["pid"] == expected["pgid"] == expected["session"] == child.pid
        before = probe.proc_record(child.pid)
        after = probe.proc_record(child.pid)
        result = bridge.compare_lifetime(expected, before, after)
        assert result["physical_comparison"] == "EXACT_RECHECKED_NUMERIC_MATCH"
        assert result["ownership_or_infrastructure_or_effect_grant"] is False
        emit(
            "L1",
            actual_uid=os.getuid(),
            pid=child.pid,
            birth=expected["start_ticks"],
            physical_comparison=result["physical_comparison"],
            official_check_target_result=False,
        )


def test_l2_literal_one_field_negatives_of_actual_sample(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    bridge, probe, _host = modules
    with own_child() as child:
        before, after = probe.proc_record(child.pid), probe.proc_record(child.pid)
        expected = bridge.numeric(before)
        assert expected is not None
        fields = ("pid", "start_ticks", "ppid", "pgid", "session", "uid", "gid")
        for field in fields:
            mutant = copy.deepcopy(expected)
            if field in {"uid", "gid"}:
                mutant[field][0] += 1
            else:
                mutant[field] += 1
            assert (
                bridge.compare_lifetime(mutant, before, after)["physical_comparison"]
                == "UNRESOLVED"
            )
        emit("L2", literal_negative_DATA_fields=list(fields), mutants_are_OS_observations=False)


def test_l3_actual_natural_exit_reaped_cannot_match_live_birth(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    bridge, probe, _host = modules
    with own_child() as child:
        expected = bridge.numeric(probe.proc_record(child.pid))
        assert expected is not None
        out, error_out = child.communicate(b"x", timeout=FUNCTIONAL_WAIT_S)
        assert child.returncode == 0
        assert not out
        assert not error_out
        before, after = probe.proc_record(child.pid), probe.proc_record(child.pid)
        assert before == after == {"pid": child.pid, "state": "ABSENT_AT_READ"}
        assert (
            bridge.compare_lifetime(expected, before, after)["physical_comparison"] == "UNRESOLVED"
        )
        emit("L3", own_pid=child.pid, naturally_exited_and_reaped=True, result="UNRESOLVED")


def test_l4_actual_outer_two_second_expiry_after_unit_callback(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    bridge, probe, _host = modules
    created: list[int] = []
    set_calls: list[int] = []
    capture_calls: list[str] = []
    original_create, original_set = os.timerfd_create, os.timerfd_settime_ns

    def create(clock: int, *, flags: int) -> int:
        fd = original_create(clock, flags=flags)
        created.append(fd)
        return fd

    def settime(fd: int, *, initial: int, interval: int) -> None:
        set_calls.append(initial)
        original_set(fd, initial=initial, interval=interval)

    def capture_unit() -> dict[str, Any]:
        capture_calls.append("UNIT_NO_ROOT_OR_NATIVE_CAPTURE")
        assert select.select([created[0]], [], [], FUNCTIONAL_WAIT_S)[0]
        return {}  # Deliberately unusable: deadline must refuse BEFORE any facts read.

    class UnitDeadlineProbe:
        capture = staticmethod(capture_unit)
        close_all = staticmethod(probe.close_all)

    with (
        patch.object(bridge.os, "timerfd_create", side_effect=create),
        patch.object(bridge.os, "timerfd_settime_ns", side_effect=settime),
        pytest.raises(bridge.BridgeRefusedError, match="BRIDGE_TOTAL_READ_DEADLINE"),
    ):
        bridge.capture(UnitDeadlineProbe(), {})
    assert capture_calls == ["UNIT_NO_ROOT_OR_NATIVE_CAPTURE"]
    assert len(created) == 1
    assert set_calls == [NATIVE_READ_NS]
    with pytest.raises(OSError, match=r"\[Errno 9\]"):
        os.fstat(created[0])
    emit(
        "L4",
        actual_outer_budget_ns=NATIVE_READ_NS,
        reset_count=0,
        own_timer_fd_retired=True,
        original_native_capture_or_postcapture_PID_reads=False,
    )


def test_l5_historical_literal_unknown_and_actual_own_absence(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    bridge, probe, _host = modules
    literal_pid, literal_birth = 1_000_001, 1_000_002
    literal = {"pid": literal_pid, "state": "UNOBSERVED_CHANGED"}
    result = bridge.compare_historical(literal_pid, literal_birth, literal, literal)
    assert result["state"] == "UNRESOLVED"
    assert result["ownership_or_effect_grant"] is False
    with own_child() as child:
        live = probe.proc_record(child.pid)
        assert live["state"] == "OBSERVED"
        out, error_out = child.communicate(b"x", timeout=FUNCTIONAL_WAIT_S)
        assert child.returncode == 0
        assert not out
        assert not error_out
        before, after = probe.proc_record(child.pid), probe.proc_record(child.pid)
        result = bridge.compare_historical(child.pid, live["start_ticks"], before, after)
        assert result["state"] == "FRESHLY_ABSENT_RECHECKED"
        assert result["ownership_or_effect_grant"] is False
        assert (
            bridge.compare_historical(child.pid, live["start_ticks"], live, after)["state"]
            == "UNRESOLVED"
        )
        emit(
            "L5",
            actual_own_absence=True,
            target_history_PIDs_queried=False,
            literal_target_or_Root_positive=False,
        )


def test_l6_unbound_host_refuses_before_load_or_query(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    _bridge, _probe, host = modules
    calls: list[str] = []

    def forbidden_load(_path: Path, _name: str) -> NoReturn:
        calls.append("LOAD_OR_QUERY_ENTRY")
        pytest.fail("UNBOUND host reached a module/source/query boundary")

    assert host.TOOL_SOURCE is host.TOOL_HEAD is host.TOOL_TREE is None
    with (
        patch.object(host, "load", side_effect=forbidden_load),
        pytest.raises(RuntimeError, match="UNBOUND"),
    ):
        host.execute()
    assert calls == []
    emit("L6", tool_source="UNBOUND", load_or_query_counter=0)
