"""The optional serial schedule retains every gate job and its result."""

from pathlib import Path
from threading import Event, Lock, Thread

import pytest
from scripts import linux_gate as gate

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _jobs() -> dict[str, tuple[gate.ContainerSpec, int]]:
    """The jobs the gate itself runs (``gate_jobs``), parallel or serial alike."""
    return gate.gate_jobs("image:fixed", "serial-contract")


def test_serial_jobs_finish_before_next_without_losing_failure_or_specs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs = _jobs()
    names = ["tools", "pytest-A", "pytest-B"]
    assert list(jobs) == names
    errors = {name: gate.InfraError("retained-" + name) for name in names}
    entered, release = Event(), Event()
    lock = Lock()
    active: set[str] = set()
    overlaps: list[str] = []
    started: list[str] = []
    finished: list[str] = []
    observed: dict[str, gate.ContainerOutcome | gate.InfraError] = {}

    def container(spec: gate.ContainerSpec, log: Path, timeout_s: int) -> gate.ContainerOutcome:
        name = next(name for name, (original, _timeout) in jobs.items() if original is spec)
        assert log == tmp_path / f"{name}.log"
        assert timeout_s == jobs[name][1]
        with lock:
            if active:
                overlaps.append(name)
            active.add(name)
            started.append(name)
        try:
            if name == "tools":
                entered.set()
                assert release.wait(WAIT_S), "bounded original job observation expired"
        finally:
            with lock:
                active.remove(name)
                finished.append(name)
        # Exercise the original parallel worker's error preservation too.
        raise errors[name]

    def schedule() -> None:
        observed.update(gate._run_serial(jobs, tmp_path))

    monkeypatch.setattr(gate, "run_container", container)
    worker = Thread(target=schedule)
    worker.start()
    try:
        assert entered.wait(WAIT_S)
        with lock:
            assert started == ["tools"]
            assert not finished
    finally:
        release.set()
        worker.join(WAIT_S)
    assert not worker.is_alive()
    assert not active
    assert not overlaps
    assert started == finished == names
    assert list(observed) == names
    assert all(observed[name] is errors[name] for name in names)


def test_serial_specs_request_tools_the_full_leg_b_and_leg_a_tests() -> None:
    """LEGENDARY-HOME-ROUTER-20261120: leg B runs the full suite, leg A ``LEG_A_TESTS``."""
    jobs = _jobs()
    tools, timeout = jobs["tools"]
    args = gate._parser().parse_args(list(tools.command[3:]))
    assert args.command == "inner"
    assert args.mode == "tools"
    assert args.only is None
    assert timeout == gate.TOOLS_TIMEOUT_S
    for leg in gate.LEGS:
        spec, timeout = jobs[f"pytest-{leg}"]
        # The original native UID fixture wrapper remains part of each leg.
        assert spec.command[2] == "/src/scripts/linux_uid_peer_fixture.py"
        args = gate._parser().parse_args(list(spec.command[8:]))
        assert args.command == "inner"
        assert args.mode == "pytest"
        assert args.leg == leg
        assert gate._rest(args.rest) == list(gate.LEG_SELECTIONS[leg])
        assert timeout == gate.PYTEST_TIMEOUT_S
    assert gate.LEG_SELECTIONS["B"] == ()  # the full suite: no selection at all
    assert gate.LEG_SELECTIONS["A"] == gate.LEG_A_TESTS


@pytest.mark.parametrize("serial", [False, True])
def test_gate_cli_forwards_only_explicit_serial_selection_and_preserves_exit(
    monkeypatch: pytest.MonkeyPatch, serial: bool
) -> None:
    called: list[tuple[str, bool]] = []

    def check(label: str, *, serial: bool = False) -> int:
        called.append((label, serial))
        return gate.EXIT_RED

    monkeypatch.setattr(gate, "gate_main", check)
    argv = ["gate", "--label", "serial-contract"]
    if serial:
        argv.append("--serial")
    args = gate._parser().parse_args(argv)
    assert gate._dispatch(args) == gate.EXIT_RED
    assert called == [("serial-contract", serial)]
