"""Own-UID workflow mechanisms only; never a target check or Root-positive fixture."""

from __future__ import annotations

# ruff: noqa: INP001, S101 -- Fixed CACHE-only pytest controls; assertions live outside tests/.
import copy
import hashlib
import importlib.util
import json
import os
import select
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import ModuleType

FUNCTIONAL_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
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
    core = load(area / "native_disposition.py", "same_check_consumer_core")
    probe = load(area / "native_readonly_probe.py", "same_check_consumer_probe")
    exec(  # noqa: S102 -- Exact pinned original helper, ordinary own-UID Linux only.
        compile(
            (area / "original_namespace_source.txt").read_bytes(), "held-own-namespace", "exec"
        ),
        probe.__dict__,
    )
    host = load(area / "dispose_once.py", "same_check_consumer_host")
    return core, probe, host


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


def expected_case(core: ModuleType) -> dict[str, Any]:
    return {
        "run": core.RUN,
        "dev": core.DEV,
        "ino": core.INO,
        "source_head": core.HEAD,
        "target": "test2",
    }


def timer() -> int:
    fd = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    os.timerfd_settime_ns(fd, initial=NATIVE_READ_NS, interval=0)
    return fd


def test_live_parent_match_survives_ended_w_self(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    core, probe, _host = modules
    with own_child() as live, own_child() as ended:
        live_row, ended_row = probe.proc_record(live.pid), probe.proc_record(ended.pid)
        expected_live, expected_ended = (
            core.numeric_lifetime(live_row),
            core.numeric_lifetime(ended_row),
        )
        out, errors = ended.communicate(b"x", timeout=FUNCTIONAL_WAIT_S)
        assert ended.returncode == 0
        assert not out
        assert not errors
        witness = {"ancestry": [expected_ended, expected_live]}
        before = {pid: probe.proc_record(pid) for pid in (ended.pid, live.pid)}
        after = {pid: probe.proc_record(pid) for pid in (ended.pid, live.pid)}
        matches = core.current_check_matches(witness, before, after)
        assert matches == {live.pid: expected_live}
        assert (
            before[ended.pid] == after[ended.pid] == {"pid": ended.pid, "state": "ABSENT_AT_READ"}
        )
        emit(
            "CURRENT_LIVE_AND_ENDED_SELF",
            actual_uid=os.getuid(),
            matched_own_pid=live.pid,
            ended_own_pid=ended.pid,
            official_Root_API_or_profile=False,
        )


def test_seven_field_negatives_and_unobserved_never_match(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    core, probe, _host = modules
    with own_child() as child:
        before, after = probe.proc_record(child.pid), probe.proc_record(child.pid)
        row = core.numeric_lifetime(before)
        assert row is not None
        for field in ("pid", "start_ticks", "ppid", "pgid", "session", "uid", "gid"):
            changed = copy.deepcopy(row)
            if field in {"uid", "gid"}:
                changed[field][0] += 1
            else:
                changed[field] += 1
            assert (
                core.current_check_matches(
                    {"ancestry": [changed]}, {changed["pid"]: before}, {changed["pid"]: after}
                )
                == {}
            )
        assert (
            core.current_check_matches(
                {"ancestry": [row]},
                {child.pid: {"pid": child.pid, "state": "UNOBSERVED_CHANGED"}},
                {child.pid: after},
            )
            == {}
        )
        emit("SEVEN_FIELD_NEGATIVE_DATA", actual_own_samples=True, literal_mutants_are_OS=False)


def test_actor_group_state_refusals_still_precede_match(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    core, probe, _host = modules
    fd = timer()
    try:
        ancestry = probe.observed_ancestor_chain(os.getpid(), fd)
        with own_child() as child:
            row = probe.proc_record(child.pid)
            matches = {child.pid: core.numeric_lifetime(row)}
            with pytest.raises(core.DispositionRefusedError, match="NONROOT_CASE_ACTOR_PRESENT"):
                core.process_projection([row], ancestry, ancestry, [], matches)
            for key in ("pgid", "session"):
                changed = copy.deepcopy(row)
                changed[key] = core.OWNER_PID
                with pytest.raises(
                    core.DispositionRefusedError, match="CASE_GROUP_OR_SESSION_PRESENT"
                ):
                    core.process_projection([changed], ancestry, ancestry, [], matches)
            changed = {**row, "state": "UNOBSERVED_CHANGED"}
            with pytest.raises(core.DispositionRefusedError, match="PROCESS_NOT_OBSERVED"):
                core.process_projection([changed], ancestry, ancestry, [], matches)
            emit("PRIOR_GUARDS_HELD", actual_actor_uid=CONTROL_UID, fake_Root_positive=False)
    finally:
        os.close(fd)


def test_historical_five_require_explicit_absence_data(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    core, _probe, _host = modules
    assert core.PREVIOUS_UNKNOWN_ROOTS == (
        (6394, 32675876),
        (6396, 32675885),
        (6404, 33203044),
        (6414, 33310753),
        (6416, 33310762),
    )
    absent = [
        {"pid": pid, "state": "ABSENT_AT_READ"} for pid, _birth in core.PREVIOUS_UNKNOWN_ROOTS
    ]
    assert len(core.previous_unknown_projection(absent)) == len(core.PREVIOUS_UNKNOWN_ROOTS)
    for index in (3, 4):
        rows = copy.deepcopy(absent)
        rows[index] = {"pid": rows[index]["pid"], "state": "UNOBSERVED_CHANGED"}
        with pytest.raises(core.DispositionRefusedError, match="PREVIOUS_UNKNOWN_ROOT_NOT_ABSENT"):
            core.previous_unknown_projection(rows)
    emit("HISTORICAL_FIVE_LITERAL_DATA", target_PID_queries=False, literal_absence_not_OS_fact=True)


def test_recomputed_samples_refuse_actual_original_timer_expiry(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    core, probe, _host = modules
    fd = timer()
    calls: list[int] = []
    try:
        with own_child() as child:
            row = core.numeric_lifetime(probe.proc_record(child.pid))

            def read(pid: int) -> dict[str, Any]:
                calls.append(pid)
                return probe.proc_record(pid)  # type: ignore[no-any-return]

            owner = core.FixedDisposition(
                SimpleNamespace(proc_record=read, ANCESTOR_LIMIT=64),
                None,
                expected_case(core),
                {"ancestry": [row]},
            )
            owner.timer, owner.association = (
                fd,
                lambda: None,
            )  # UNIT only: no native staging/profile.
            owner.check_samples()
            owner.check_samples()
            assert calls == [child.pid, child.pid]
            assert select.select([fd], [], [], FUNCTIONAL_WAIT_S)[0]
            with pytest.raises(core.DispositionRefusedError, match="DISPOSITION_DEADLINE"):
                owner.check_samples()
            assert calls == [child.pid, child.pid]
            emit("CURRENT_SAMPLES_REAL_EXPIRY", reads_recomputed=True, new_timer_or_budget=False)
    finally:
        os.close(fd)


def test_current_boot_namespace_context_uses_fresh_own_metadata(
    modules: tuple[ModuleType, ModuleType, ModuleType],
) -> None:
    core, probe, _host = modules
    fd = timer()
    try:
        view = probe._native_namespace_view()  # noqa: SLF001 -- Exact held helper on actual ordinary UID1000.
        boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
        expected = {**expected_case(core), "native_namespaces": view, "native_boot_id": boot}
        witness = {"namespaces": copy.deepcopy(view["mandatory"]), "boot_id": boot, "ancestry": []}
        owner = core.FixedDisposition(probe, None, expected, witness)
        owner.timer, owner.association = (
            fd,
            lambda: None,
        )  # UNIT context only, not Root effect admission.
        owner.check_context()
        owner.check_context()
        witness["boot_id"] = "00000000-0000-0000-0000-000000000000"
        with pytest.raises(core.DispositionRefusedError, match="CURRENT_CHECK_BOOT_CHANGED"):
            owner.check_context()
        witness["boot_id"] = boot
        witness["namespaces"]["mnt"]["ino"] += 1
        with pytest.raises(core.DispositionRefusedError, match="CURRENT_CHECK_NAMESPACE_CHANGED"):
            owner.check_context()
        emit(
            "CURRENT_CONTEXT_REAL_OWN_UID",
            actual_uid=os.getuid(),
            namespace_boot_negative_DATA=True,
            native_Root_profile_or_full_effect=False,
        )
    finally:
        os.close(fd)


@pytest.mark.parametrize("failure_stage", ["api", "construction", "remote"])
def test_host_first_failure_and_nullable_program_hash(  # noqa: C901, PLR0915 -- One negative metadata fixture retains the complete first-failure lifecycle.
    modules: tuple[ModuleType, ModuleType, ModuleType],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure_stage: str,
) -> None:
    """Negative bookkeeping only: literal source records and a never-admitted UNIT W."""
    from trader_domain.clock import SystemClock  # noqa: PLC0415 -- Actual existing central Clock for unit metadata timestamps.

    _core, _probe, host = modules
    unit = tmp_path / "unit-host"
    unit.mkdir()
    tool_source, incident_source = unit / "tool", unit / "incident"
    output = unit / "effect-observation"
    clock = SystemClock()
    calls: list[str] = []
    first: list[FileNotFoundError] = []

    def write(path: Path, value: object) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def own_missing(name: str) -> None:
        try:
            (unit / name).read_bytes()
        except FileNotFoundError as error:
            first.append(error)
            raise

    def ident(path: Path) -> dict[str, Any]:
        return {
            "head": host.TOOL_HEAD if path == tool_source else host.INCIDENT_HEAD,
            "tree": host.TOOL_TREE if path == tool_source else host.INCIDENT_TREE,
            "status_porcelain": [],
            "detached": True,
        }

    def check(_link: object, _output: Path, *, process_witness: bool) -> dict[str, str]:
        calls.append("CHECK")
        assert process_witness
        if failure_stage == "api":
            own_missing("UNIT_API_ERROR")
        if failure_stage == "construction":
            (unit / "NATIVE_PREFIX.py.txt").unlink()
        return {"UNIT_DATA": "NOT_AN_OFFICIAL_ROOT_WITNESS"}

    def remote(_command: str, **_options: object) -> None:
        calls.append("REMOTE_NOT_EXECUTED")
        own_missing("UNIT_REMOTE_ERROR")

    link = SimpleNamespace(
        target=SimpleNamespace(name="test2", host="root@172.31.0.4"), remote=remote
    )
    tool = SimpleNamespace(
        RouterLink=SimpleNamespace(default=lambda _name: link),
        source_clock=lambda _path: clock,
        check_target=check,
        ROUTER_PYTHON="/UNIT/NEVER/EXECUTED",
    )
    original = SimpleNamespace(source_clock=lambda _path: clock)

    def archive(_output: Path, _source: Path, _label: str) -> tuple[Path, str]:
        path = unit / "UNIT_METADATA_ONLY_ARCHIVE"
        path.write_bytes(b"unit bookkeeping, not a real Gate archive")
        return path, hashlib.sha256(path.read_bytes()).hexdigest()

    receipt = SimpleNamespace(
        ident=ident, write_json=write, unchanged=lambda before, after: before == after
    )
    qualify = SimpleNamespace(receipt=receipt, archive_logs=archive)

    def load_unit(path: Path, _name: str) -> Any:  # noqa: ANN401 -- Explicit negative UNIT module adapters, never Root OS/source admission.
        if path.name == "qualify.py":
            return qualify
        return tool if path.parent.parent == tool_source else original

    filenames = (
        "dispose_once.py",
        "native_disposition.py",
        "namespace_mechanics.py",
        "native_readonly_probe.py",
        "original_namespace_source.txt",
        "actual-p7-public-facts.json",
        "NATIVE_PREFIX.py.txt",
    )
    for name in filenames:
        (unit / name).write_bytes(b"# UNIT STATIC TEMPLATE NEVER EXECUTED\n")
    incident = {
        "state": "TERMINAL",
        "exit": host.FAILED_EXIT,
        "identity": "PROVEN_CLEAN_AND_UNCHANGED",
        "before": {"head": host.INCIDENT_HEAD},
        "after": {"head": host.INCIDENT_HEAD},
        "command": [
            "scripts/linux_gate.py",
            "router-pytest",
            "--leg",
            "B",
            "--target",
            "test2",
            "--root-control",
            "brain-b6-signin-ttl",
            "--label",
            "DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125",
        ],
    }
    receipt_path = (
        unit / ".cache/integration/receipts/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125.json"
    )
    creation_path = (
        unit / ".cache/linux-gate/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125/run-0001/creation.json"
    )
    write(receipt_path, incident)
    write(
        creation_path,
        {"format": "linux-gate.role-staging.v1", "run": host.RUN, "dev": 27, "ino": 36966953},
    )
    write(
        unit / "MANIFEST.json",
        {
            "files": {
                name: hashlib.sha256((unit / name).read_bytes()).hexdigest() for name in filenames
            },
            "native_template_sha256": hashlib.sha256(
                (unit / "NATIVE_PREFIX.py.txt").read_bytes()
            ).hexdigest(),
            "failed_result_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
            "creation_record_sha256": hashlib.sha256(creation_path.read_bytes()).hexdigest(),
        },
    )
    for name, value in (
        ("C", unit),
        ("A", unit),
        ("TOOL_SOURCE", tool_source),
        ("INCIDENT_SOURCE", incident_source),
        ("OUTPUT", output),
        ("load", load_unit),
    ):
        monkeypatch.setattr(host, name, value)
    with pytest.raises(FileNotFoundError) as caught:
        host.execute()
    record = json.loads((output / "effect-record.json").read_bytes())
    assert record["error_type"] == "FileNotFoundError"
    assert record["sources_held"] == {"tool": True, "incident": True}
    assert calls.count("CHECK") == 1
    if failure_stage == "remote":
        assert record["program_sha256"] is not None
        assert calls == ["CHECK", "REMOTE_NOT_EXECUTED"]
    else:
        assert record["program_sha256"] is None
        assert calls == ["CHECK"]
    if failure_stage != "construction":
        assert caught.value is first[0]
    emit(
        "HOST_NEGATIVE_" + failure_stage,
        nullable_hash=record["program_sha256"],
        literal_unit_source_records_not_real_source_proof=True,
        Root_or_native_admission=False,
    )
