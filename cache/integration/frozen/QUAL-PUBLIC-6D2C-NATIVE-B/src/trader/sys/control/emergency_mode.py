"""P5 E16 emergency mode: ``python -I -m trader.sys.service --emergency STOP|CLOSE_ALL``.

- It takes the same single-instance flock as core (the L3 sidecar lock of core.db) WITHOUT
  opening core.db; when core holds that lock it refuses and points to core.sock.
- It uses only the emergency configuration (EC), the trade face (only when the software live
  lock is open: before Phase 19 no write path exists at all), dispatch over the EmergencyJournal
  and the Guard; it signs only through the safe-box gate (AMENDMENT 5 E5). With the gate down it
  records NTC.GATE_DOWN and relies on the exchange-side stops, the guard's backstops and RouterOS
  and the supervisor restarting sbox.
- A stop level is never invented without the DB (RC-E01): STOP runs the Emergency Stop procedure,
  which closes an unverified position and places no new stop; CLOSE_ALL runs Close All.
- Once it holds the lock, BEFORE anything else, it notes a timestamped ``control.emergency_mode``
  row in the EmergencyJournal fallback (the ``marker``): the same row AuthorityState reads back,
  so a core started afterwards never restores an lva_ minted before the emergency (AMENDMENT 3).
  A failing note never blocks the risk-reducing procedure.
- It always exits HALTED.

This module imports no Store, OMS, bus, recon, risk engine or satellite (AR-P-05-DISPATCH); the
service composes its ports. ctl holds no keys (RC-FT24).
"""

from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Protocol

from trader.execution.emergency import EmergencyProcedures, ProcedureReport, RunRef
from trader.execution.emergency_config import EmergencySnapshot
from trader_domain.clock import Clock
from trader_domain.risk_codes import RiskCode

EXIT_STATE: Final = "HALTED"
FLAG: Final = "--emergency"
# authority.ControlAction.EMERGENCY_MODE and authority.AT_FIELD (a test keeps them equal; this
# module does not import the authority, which reaches trader.config).
MODE_ACTION: Final = "control.emergency_mode"
AT_FIELD: Final = "at_utc_ns"
CORE_RUNNING_HINT: Final = (
    "core is running and holds the instance lock: use core.sock (trader-ctl emergency stop "
    "or trader-ctl emergency close-all)"
)


class EmergencyModeError(ValueError):
    """The command line is not exactly ``--emergency STOP|CLOSE_ALL``."""


class EmergencyCommand(StrEnum):
    STOP = "STOP"
    CLOSE_ALL = "CLOSE_ALL"


class ModeResult(StrEnum):
    DONE = "DONE"
    REFUSED_CORE_RUNNING = "REFUSED_CORE_RUNNING"
    LOCK_UNAVAILABLE = "LOCK_UNAVAILABLE"
    CONFIG_UNREADABLE = "CONFIG_UNREADABLE"
    LIVE_LOCKED = "LIVE_LOCKED"
    GATE_DOWN = "GATE_DOWN"
    PROCEDURE_FAILED = "PROCEDURE_FAILED"


def parse_command(argv: Sequence[str]) -> EmergencyCommand:
    """Exactly ``--emergency STOP`` or ``--emergency CLOSE_ALL``; anything else is refused."""
    expected_length = 2
    if len(argv) != expected_length or argv[0] != FLAG:
        raise EmergencyModeError("usage: --emergency STOP|CLOSE_ALL")
    try:
        return EmergencyCommand(argv[1])
    except ValueError as error:
        raise EmergencyModeError("usage: --emergency STOP|CLOSE_ALL") from error


class InstanceLock(Protocol):
    """Core's single-instance flock (the L3 sidecar), taken without opening core.db."""

    def try_acquire(self) -> bool: ...

    def release(self) -> None: ...


class EmergencyConfigSource(Protocol):
    """The A/B emergency configuration (EC), never core.db."""

    def load(self) -> EmergencySnapshot: ...


class GateProbe(Protocol):
    """Whether the safe-box gate answers; emergency mode signs only through it."""

    async def ready(self, *, deadline_ns: int) -> bool: ...


class ModeReporter(Protocol):
    """Best-effort report of what emergency mode did (merged into the audit later)."""

    def report(self, code: str, detail: Mapping[str, object]) -> None: ...


class ModeMarker(Protocol):
    """The EmergencyJournal control note (authority.SafetyFallback.note): durable, no core.db."""

    def note(self, action: str, payload: Mapping[str, object], actor: str) -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class EmergencyModePorts:
    """The only things emergency mode may use. ``procedures`` returns None when the software
    live lock is closed (no trade face can be built), so nothing is ever sent then."""

    lock: InstanceLock
    config: EmergencyConfigSource
    gate: GateProbe
    procedures: Callable[[EmergencySnapshot], EmergencyProcedures | None]
    reporter: ModeReporter
    marker: ModeMarker
    clock: Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class EmergencyModeReport:
    command: EmergencyCommand
    result: ModeResult
    code: RiskCode | None
    hint: str | None
    procedure: ProcedureReport | None
    exit_state: str = EXIT_STATE


def _report(
    ports: EmergencyModePorts,
    command: EmergencyCommand,
    result: ModeResult,
    *,
    code: RiskCode | None = None,
    hint: str | None = None,
    procedure: ProcedureReport | None = None,
) -> EmergencyModeReport:
    detail: dict[str, object] = {
        "command": command.value,
        "result": result.value,
        "exit_state": EXIT_STATE,
        "procedure_status": None if procedure is None else procedure.status.value,
    }
    try:
        ports.reporter.report(code.value if code is not None else result.value, detail)
    except Exception:  # noqa: BLE001 - reporting is best effort; the result stands
        detail["reported"] = False
    return EmergencyModeReport(
        command=command, result=result, code=code, hint=hint, procedure=procedure
    )


async def _run_locked(
    command: EmergencyCommand, ports: EmergencyModePorts, run: RunRef, deadline_ns: int
) -> EmergencyModeReport:
    try:
        config = ports.config.load()
    except Exception:  # noqa: BLE001 - an unreadable EC: exchange-side stops remain
        return _report(ports, command, ModeResult.CONFIG_UNREADABLE)
    procedures = ports.procedures(config)
    if procedures is None:
        return _report(ports, command, ModeResult.LIVE_LOCKED, code=RiskCode.LIVE_NOT_AUTHORIZED)
    try:
        ready = await ports.gate.ready(deadline_ns=deadline_ns)
    except Exception:  # noqa: BLE001 - an unanswering gate is down
        ready = False
    if ready is not True:
        return _report(ports, command, ModeResult.GATE_DOWN, code=RiskCode.GATE_DOWN)
    try:
        if command is EmergencyCommand.STOP:
            report = await procedures.emergency_stop(run, deadline_ns=deadline_ns)
        else:
            report = await procedures.close_out(run, deadline_ns=deadline_ns)
    except Exception:  # noqa: BLE001 - a failed procedure still exits HALTED and is reported
        return _report(ports, command, ModeResult.PROCEDURE_FAILED)
    return _report(ports, command, ModeResult.DONE, procedure=report)


async def run_emergency_mode(
    command: EmergencyCommand, ports: EmergencyModePorts, *, run: RunRef, deadline_ns: int
) -> EmergencyModeReport:
    """Run one emergency command under core's instance lock; always ends HALTED."""
    if type(command) is not EmergencyCommand or type(ports) is not EmergencyModePorts:
        raise EmergencyModeError("emergency mode needs its command and ports")
    try:
        acquired = ports.lock.try_acquire() is True
    except Exception:  # noqa: BLE001 - an unprovable lock is never treated as ours
        return _report(ports, command, ModeResult.LOCK_UNAVAILABLE)
    if not acquired:
        return _report(ports, command, ModeResult.REFUSED_CORE_RUNNING, hint=CORE_RUNNING_HINT)
    try:
        _mark(command, ports, run)
        return await _run_locked(command, ports, run, deadline_ns)
    finally:
        ports.lock.release()


def _mark(command: EmergencyCommand, ports: EmergencyModePorts, run: RunRef) -> None:
    """The durable void note, before anything acts; best effort (the procedure still runs)."""
    payload: dict[str, object] = {
        "command": command.value,
        "run_id": run.run_id,
        "lva_id": None,
        AT_FIELD: ports.clock.now_utc_ns(),
    }
    try:
        ports.marker.note(MODE_ACTION, payload, run.actor)
    except Exception:  # noqa: BLE001 - a failing note never blocks a risk-reducing step
        with suppress(Exception):  # reporting is best effort as well
            ports.reporter.report("EMERGENCY_MODE_NOTE_FAILED", {"command": command.value})
