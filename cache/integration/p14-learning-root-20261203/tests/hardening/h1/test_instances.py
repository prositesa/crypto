"""P5 H1 second instances: a second core (flock), emergency mode racing core, two stops racing.

Owner document: .cache/p5-design/PLAN.md H1 ("a second core instance (flock)"; "emergency mode
racing core"), P5 E16 (emergency mode takes core's single-instance L3 flock without opening
core.db; every procedure step is journaled before it acts and a begun step is UNKNOWN, never
resent). Written by an adversary who did not write the code.

The real L3 ``WriterLock`` (fcntl.flock on the core.db sidecar, Linux) and the real
``WriterInstanceLock`` of emergency mode, in a pytest temporary directory; the real
``run_emergency_mode`` and ``EmergencyProcedures`` over the fake account of
tests/unit/control/support (its call list is the venue's request log). Two writers of one
dispatch journal can never coexist, so the dispatch CAS of one Store is the only TX2 there is.
"""

import asyncio
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from tests.hardening.h1.support import turns_until
from tests.unit.control.support import FakeAccount, FakeStepJournal, FakeStopper, position
from tests.unit.execution.test_emergency_config import snapshot
from trader.execution.emergency import (
    EmergencyProcedures,
    ProcedureReport,
    ProcedureStep,
    RunRef,
    StepOutcome,
)
from trader.execution.emergency_config import EmergencySnapshot
from trader.store.errors import WriterLockHeldError
from trader.store.writer_lock import WriterLock
from trader.sys.control.emergency_mode import (
    EmergencyCommand,
    EmergencyModePorts,
    EmergencyModeReport,
    ModeResult,
    run_emergency_mode,
)
from trader.sys.service.emergency_entry import WriterInstanceLock
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import PositionSide
from trader_domain.exec_ids import ClientIdRole

NOW: Final = 1_800_000_000_000_000_000
DEADLINE: Final = 10**18
RUN: Final = RunRef(run_id="h1-run", actor="HUMAN")
OTHER_RUN: Final = RunRef(run_id="h1-run-b", actor="ROOT")
DATABASE: Final = "core.db"


class NoWait:
    """The injected pause of a waiting acquire: returns at once (a live holder stays live)."""

    def __init__(self) -> None:
        self.waits = 0

    def wait_ns(self, duration_ns: int) -> None:
        assert duration_ns > 0
        self.waits += 1


def _lock(directory: Path) -> WriterLock:
    return WriterLock(directory / DATABASE, ManualClock(NOW), NoWait())


def _second_refused(lock: WriterLock) -> bool:
    try:
        lock.acquire(wait_for_dead_holder=True)
    except WriterLockHeldError:
        return True
    lock.release()
    return False


# --- a second core instance ------------------------------------------------------------------


def second_core_instance_is_refused(directory: Path) -> None:
    first = _lock(directory)
    first.acquire()
    try:
        assert first.verify_still_held()
        # Another core (another open file description, here or in any process) waits out a
        # dying holder and is refused while this one lives: it never opens core.db to dispatch.
        assert _second_refused(_lock(directory))
        assert _second_refused(_lock(directory))
    finally:
        first.release()
    after = _lock(directory)
    after.acquire()  # the next start, once the first is gone
    after.release()


def test_a_second_core_instance_is_refused_by_the_flock(tmp_path: Path) -> None:
    second_core_instance_is_refused(tmp_path)


# --- emergency mode racing core --------------------------------------------------------------


class HeldAccount(FakeAccount):
    """The fake account; its first reduce-only close waits until ``release``."""

    def __init__(self) -> None:
        super().__init__(positions=[position("BTCUSDT", "900", verified=False)])
        self.reached = asyncio.Event()
        self.release = asyncio.Event()
        self.closes = 0

    async def reduce_close(
        self, step: ProcedureStep, *, side: PositionSide, role: ClientIdRole, deadline_ns: int
    ) -> StepOutcome:
        self.closes += 1
        if self.closes == 1:
            self.reached.set()
            await self.release.wait()
        return await super().reduce_close(step, side=side, role=role, deadline_ns=deadline_ns)


class Snapshot:
    def load(self) -> EmergencySnapshot:
        return snapshot()


class ReadyGate:
    async def ready(self, *, deadline_ns: int) -> bool:
        assert deadline_ns > 0
        return True


class Reports:
    def __init__(self) -> None:
        self.rows: list[tuple[str, dict[str, object]]] = []

    def report(self, code: str, detail: Mapping[str, object]) -> None:
        self.rows.append((code, dict(detail)))


class Notes:
    def __init__(self) -> None:
        self.rows: list[str] = []

    def note(self, action: str, payload: Mapping[str, object], actor: str) -> None:
        del payload, actor
        self.rows.append(action)


def _ports(directory: Path, account: FakeAccount, built: list[str]) -> EmergencyModePorts:
    def procedures(config: EmergencySnapshot) -> EmergencyProcedures:
        del config
        built.append("procedures")
        return EmergencyProcedures(
            reads=account,
            actions=account,
            journal=FakeStepJournal(),
            stopper=FakeStopper(),
            flat_reads=2,
            max_close_attempts=2,
        )

    clock = ManualClock(NOW)
    return EmergencyModePorts(
        lock=WriterInstanceLock(directory / DATABASE, clock, NoWait()),
        config=Snapshot(),
        gate=ReadyGate(),
        procedures=procedures,
        reporter=Reports(),
        marker=Notes(),
        clock=clock,
    )


async def _emergency(ports: EmergencyModePorts, run: RunRef) -> EmergencyModeReport | BaseException:
    try:
        return await run_emergency_mode(EmergencyCommand.STOP, ports, run=run, deadline_ns=DEADLINE)
    except Exception as error:  # noqa: BLE001 - a raised run is recorded, never a close
        return error


def emergency_mode_never_runs_beside_core(directory: Path) -> None:
    # 1. Core runs: emergency mode refuses before building a procedure; nothing is sent.
    core = _lock(directory)
    core.acquire()
    idle = FakeAccount(positions=[position("BTCUSDT", "900", verified=False)])
    built: list[str] = []
    try:
        refused = asyncio.run(_emergency(_ports(directory, idle, built), RUN))
    finally:
        core.release()
    assert isinstance(refused, EmergencyModeReport)
    assert refused.result is ModeResult.REFUSED_CORE_RUNNING
    assert (built, idle.calls) == ([], [])
    account = HeldAccount()

    # 2. Emergency mode runs (its close in flight): core cannot start and a second emergency
    #    command is refused; the position is closed exactly once.
    async def racing() -> tuple[EmergencyModeReport | BaseException, ...]:
        running = asyncio.create_task(_emergency(_ports(directory, account, built), RUN))
        await turns_until(account.reached)
        assert _second_refused(_lock(directory))  # core's start, refused
        second = await _emergency(_ports(directory, account, built), OTHER_RUN)
        account.release.set()
        return await running, second

    done, second = asyncio.run(racing())
    assert isinstance(done, EmergencyModeReport)
    assert isinstance(second, EmergencyModeReport)
    assert done.result is ModeResult.DONE
    assert second.result is ModeResult.REFUSED_CORE_RUNNING
    assert built == ["procedures"]
    closes = [call for call in account.calls if call[0].startswith("close")]
    assert closes == [("close:emg:LONG", "BTCUSDT", None)]
    assert account.positions == []
    # 3. Emergency mode exited (always HALTED): core starts.
    started = _lock(directory)
    started.acquire()
    started.release()


def test_emergency_mode_racing_core_never_runs_beside_it(tmp_path: Path) -> None:
    emergency_mode_never_runs_beside_core(tmp_path)


def two_stops_of_one_run_racing() -> None:
    """The same Emergency Stop run pressed twice while its close is in flight (journal before
    effect, deterministic step ids): the second finds the step BEGUN and reports it UNKNOWN."""
    account = HeldAccount()
    journal = FakeStepJournal()

    def procedures() -> EmergencyProcedures:
        return EmergencyProcedures(
            reads=account,
            actions=account,
            journal=journal,
            stopper=FakeStopper(),
            flat_reads=2,
            max_close_attempts=2,
        )

    async def racing() -> tuple[ProcedureReport, ProcedureReport]:
        first = asyncio.create_task(procedures().emergency_stop(RUN, deadline_ns=DEADLINE))
        await turns_until(account.reached)
        second = await procedures().emergency_stop(RUN, deadline_ns=DEADLINE)
        account.release.set()
        return await first, second

    first, second = asyncio.run(racing())
    assert [outcome for _step, outcome in first.steps] == [StepOutcome.DONE]
    assert [outcome for _step, outcome in second.steps] == [StepOutcome.UNKNOWN]
    assert account.closes == 1
    assert [call for call in account.calls if call[0].startswith("close")] == [
        ("close:emg:LONG", "BTCUSDT", None)
    ]
    assert account.positions == []


def test_two_emergency_stops_of_one_run_racing_send_one_close() -> None:
    two_stops_of_one_run_racing()
