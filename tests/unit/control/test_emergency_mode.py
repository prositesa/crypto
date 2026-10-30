"""P5 E16 emergency mode: core's flock, no core.db, live lock closed means nothing is sent,
gate down means NTC.GATE_DOWN, never an invented stop level (RC-E01), always HALTED.
"""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field

import pytest

from tests.unit.control.support import (
    FakeAccount,
    FakeStepJournal,
    FakeStopper,
    order,
    position,
)
from trader.execution.emergency import EmergencyProcedures, ProcedureStatus, RunRef
from trader.execution.emergency_config import EmergencySnapshot
from trader.sys.control.emergency_mode import (
    CORE_RUNNING_HINT,
    EXIT_STATE,
    EmergencyCommand,
    EmergencyModeError,
    EmergencyModePorts,
    ModeResult,
    parse_command,
    run_emergency_mode,
)
from trader_domain.exec_ids import ClientIdRole
from trader_domain.risk_codes import RiskCode

DEADLINE = 10**18
RUN = RunRef(run_id="emg1", actor="ROOT")


@dataclass
class Lock:
    held_by_core: bool = False
    acquired: int = 0
    released: int = 0

    def try_acquire(self) -> bool:
        if self.held_by_core:
            return False
        self.acquired += 1
        return True

    def release(self) -> None:
        self.released += 1


@dataclass
class Config:
    fail: bool = False

    def load(self) -> EmergencySnapshot:
        if self.fail:
            raise OSError("both EC slots torn")
        return EmergencySnapshot.__new__(EmergencySnapshot)


@dataclass
class Gate:
    up: bool = True

    async def ready(self, *, deadline_ns: int) -> bool:
        assert deadline_ns > 0
        if not self.up:
            raise ConnectionRefusedError("sbox.sock")
        return True


@dataclass
class Reporter:
    rows: list[tuple[str, dict[str, object]]] = field(default_factory=list)

    def report(self, code: str, detail: Mapping[str, object]) -> None:
        self.rows.append((code, dict(detail)))


def _ports(
    account: FakeAccount, *, lock: Lock | None = None, gate: Gate | None = None,
    config: Config | None = None, live_lock_open: bool = True,
) -> tuple[EmergencyModePorts, Reporter]:  # fmt: skip
    reporter = Reporter()

    def procedures(_config: EmergencySnapshot) -> EmergencyProcedures | None:
        if not live_lock_open:
            return None
        return EmergencyProcedures(
            reads=account,
            actions=account,
            journal=FakeStepJournal(),
            stopper=FakeStopper(),
            flat_reads=2,
            max_close_attempts=2,
        )

    ports = EmergencyModePorts(
        lock=lock or Lock(),
        config=config or Config(),
        gate=gate or Gate(),
        procedures=procedures,
        reporter=reporter,
    )
    return ports, reporter


def _account() -> FakeAccount:
    return FakeAccount(
        orders=[order(ClientIdRole.ENT, 1), order(ClientIdRole.STP, 2)],
        positions=[
            position("BTCUSDT", "900", verified=True),
            position("ETHUSDT", "400", verified=False),
        ],
    )


def test_parse_command_accepts_exactly_stop_or_close_all() -> None:
    assert parse_command(["--emergency", "STOP"]) is EmergencyCommand.STOP
    assert parse_command(["--emergency", "CLOSE_ALL"]) is EmergencyCommand.CLOSE_ALL
    for argv in (["--emergency", "stop"], ["--emergency"], ["STOP"], ["--emergency", "STOP", "x"]):
        with pytest.raises(EmergencyModeError):
            parse_command(argv)


def test_core_holding_the_lock_is_refused_with_a_pointer_to_core_sock() -> None:
    account = _account()
    lock = Lock(held_by_core=True)
    ports, reporter = _ports(account, lock=lock)
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.CLOSE_ALL, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert report.result is ModeResult.REFUSED_CORE_RUNNING
    assert report.hint == CORE_RUNNING_HINT
    assert "core.sock" in CORE_RUNNING_HINT
    assert report.exit_state == EXIT_STATE == "HALTED"
    assert (account.calls, account.listings, lock.released) == ([], 0, 0)
    assert reporter.rows[0][0] == "REFUSED_CORE_RUNNING"


def test_the_live_lock_closed_means_nothing_is_ever_sent() -> None:
    account = _account()
    lock = Lock()
    ports, _reporter = _ports(account, lock=lock, live_lock_open=False)
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.CLOSE_ALL, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert report.result is ModeResult.LIVE_LOCKED
    assert report.code is RiskCode.LIVE_NOT_AUTHORIZED
    assert (account.calls, account.listings) == ([], 0)
    assert (lock.acquired, lock.released) == (1, 1)
    assert report.exit_state == "HALTED"


def test_gate_down_records_gate_down_and_sends_nothing() -> None:
    account = _account()
    ports, reporter = _ports(account, gate=Gate(up=False))
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.STOP, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert (report.result, report.code) == (ModeResult.GATE_DOWN, RiskCode.GATE_DOWN)
    assert reporter.rows[0][0] == RiskCode.GATE_DOWN.value
    assert account.calls == []


def test_an_unreadable_emergency_config_halts_without_acting() -> None:
    account = _account()
    ports, _reporter = _ports(account, config=Config(fail=True))
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.STOP, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert report.result is ModeResult.CONFIG_UNREADABLE
    assert account.calls == []


def test_stop_never_invents_a_stop_level_rc_e01() -> None:
    account = _account()
    ports, _reporter = _ports(account)
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.STOP, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert report.result is ModeResult.DONE
    assert report.procedure is not None
    assert report.procedure.status is ProcedureStatus.COMPLETE
    assert not any(call[0].startswith("protect") for call in account.calls)
    assert ("close:emg:LONG", "ETHUSDT", None) in account.calls
    assert ("cancel", "BTCUSDT", "o1") in account.calls
    assert report.exit_state == "HALTED"


def test_close_all_in_emergency_mode_ends_flat_and_halted() -> None:
    account = _account()
    lock = Lock()
    ports, _reporter = _ports(account, lock=lock)
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.CLOSE_ALL, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert report.result is ModeResult.DONE
    assert report.procedure is not None
    assert report.procedure.flat is True
    assert account.positions == []
    assert account.orders == []  # the entry and the leftover stop, both by id
    assert (lock.acquired, lock.released) == (1, 1)
    assert report.exit_state == "HALTED"


def test_a_failing_procedure_still_releases_the_lock_and_halts() -> None:
    account = _account()
    account.positions = []
    lock = Lock()
    ports, _reporter = _ports(account, lock=lock)

    async def broken(*, deadline_ns: int) -> object:  # noqa: ARG001 - the port signature
        raise RuntimeError("listing failed")

    account.listing = broken  # type: ignore[assignment,method-assign]
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.STOP, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert report.result is ModeResult.PROCEDURE_FAILED
    assert lock.released == 1
    with pytest.raises(EmergencyModeError):
        asyncio.run(run_emergency_mode("STOP", ports, run=RUN, deadline_ns=DEADLINE))  # type: ignore[arg-type]
