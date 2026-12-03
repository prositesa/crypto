"""P5 E16 emergency mode composition: ``--emergency STOP|CLOSE_ALL --bootstrap PATH``.

The guarded entry (``python -I -m trader.sys.service``) hardens the process first and
``app.main`` routes the ``--emergency`` form here. This composition builds ONLY the ports of
trader.sys.control.emergency_mode:

- the InstanceLock is core's own L3 single-instance lock: ``WriterLock`` of core.db, taken after
  waiting for a dying holder and with ``create_database=False``, so core.db is never created,
  opened, read or written (RC-FT23.e4, RC-FT29.e4); while core holds the lock the mode refuses
  and points to core.sock (RC-FT24.e2);
- the emergency configuration (EC): the A/B slots of EmergencyConfigStore in the owner-only
  directory ``<data_dir>/emergency``, read only while the lock is held;
- no trade face and no key: before Phase 19 the software live lock is closed, so NO write path
  exists. The procedures factory returns None, the mode reports LIVE_LOCKED and nothing is ever
  sent; this mode and ctl hold no key (AMENDMENT 5: only sbox signs; RC-FT24.e3);
- the gate probe answers not ready (no sbox client is composed here);
- the report and the EMERGENCY_MODE note go to the JSON log. The durable EmergencyJournal
  control note is composed together with the trade face when the live lock opens; until then
  no lva_ can exist (a GO LIVE press needs the open lock), so there is nothing to void.

It always exits HALTED: the printed exit state says so, the exit code says whether the procedure
ran (0), the mode was refused or could not act (75), or its configuration was refused (78).
"""

import asyncio
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from trader.config.errors import ConfigError
from trader.config.settings import Settings, load_settings
from trader.execution.emergency import EmergencyProcedures, RunRef
from trader.execution.emergency_config import EmergencyConfigStore, EmergencySnapshot
from trader.store import core_database_settings
from trader.store.errors import WriterLockHeldError
from trader.store.writer_lock import LockWaiter, WriterLock
from trader.sys.control.emergency_mode import (
    EXIT_STATE,
    FLAG,
    EmergencyModeError,
    EmergencyModePorts,
    EmergencyModeReport,
    ModeResult,
    parse_command,
    run_emergency_mode,
)
from trader_domain.clock import NS_PER_S, Clock, SystemClock

if TYPE_CHECKING:
    from trader.sys.control.emergency_mode import EmergencyCommand
    from trader.sys.service.app import JsonLog

EC_DIRECTORY: Final = "emergency"
BOOTSTRAP_FLAG: Final = "--bootstrap"
EXIT_OK: Final = 0
EXIT_TEMPORARY: Final = 75
EXIT_CONFIG: Final = 78
EMERGENCY_DEADLINE_NS: Final = 120 * NS_PER_S
ACTOR: Final = "ROOT"
_WORDS: Final = 4
USAGE: Final = "usage: --emergency STOP|CLOSE_ALL --bootstrap PATH"


@dataclass(frozen=True, slots=True)
class EmergencyArguments:
    command: "EmergencyCommand"
    bootstrap: Path


def parse_emergency_arguments(arguments: Sequence[str]) -> EmergencyArguments:
    """Exactly ``--emergency STOP|CLOSE_ALL`` and ``--bootstrap PATH``, in either order."""
    words = tuple(arguments)
    if len(words) != _WORDS or any(type(word) is not str for word in words):
        raise EmergencyModeError(USAGE)
    pairs = {words[0]: words[1], words[2]: words[3]}
    if set(pairs) != {FLAG, BOOTSTRAP_FLAG}:
        raise EmergencyModeError(USAGE)
    return EmergencyArguments(parse_command((FLAG, pairs[FLAG])), Path(pairs[BOOTSTRAP_FLAG]))


class WriterInstanceLock:
    """The InstanceLock of emergency mode: core's L3 ``WriterLock`` of core.db, never creating
    or opening the database. False only when another handle (core) holds it; any other doubt
    raises, which emergency mode reports as LOCK_UNAVAILABLE (fail closed)."""

    def __init__(self, database_path: Path, clock: Clock, waiter: LockWaiter | None = None) -> None:
        self._lock = WriterLock(database_path, clock, waiter)

    @property
    def held(self) -> bool:
        return self._lock.held

    def try_acquire(self) -> bool:
        try:
            self._lock.acquire(wait_for_dead_holder=True, create_database=False)
        except WriterLockHeldError:
            return False
        if not self._lock.verify_still_held():
            self._lock.release()
            raise OSError("the instance lock is not provably held")
        return True

    def release(self) -> None:
        self._lock.release()


class EcSource:
    """The EC slots, opened only when loaded (under the lock) and closed again."""

    def __init__(self, directory: Path, clock: Clock) -> None:
        self._directory = directory
        self._clock = clock

    def load(self) -> EmergencySnapshot:
        store = EmergencyConfigStore(self._directory, self._clock, owner_uid=os.geteuid())
        try:
            return store.load()
        finally:
            store.close()


class ClosedGate:
    """No sbox client is composed in emergency mode before Phase 19: never ready."""

    async def ready(self, *, deadline_ns: int) -> bool:
        del deadline_ns
        return False


def no_trade_face(_config: EmergencySnapshot) -> EmergencyProcedures | None:
    """The software live lock is closed before Phase 19: no trade face, nothing is sent."""
    return None


def _fields(detail: Mapping[str, object]) -> dict[str, str | int | None]:
    """The log-safe metadata of a detail mapping: text, integers and None only."""
    return {
        name: value
        for name, value in detail.items()
        if value is None or isinstance(value, (str, int))
    }


class LogReporter:
    """The mode's report on the JSON log (merged into the audit later)."""

    def __init__(self, log: "JsonLog") -> None:
        self._log = log

    def report(self, code: str, detail: Mapping[str, object]) -> None:
        self._log.emit("emergency", code=code, **_fields(detail))


class LogMarker:
    """The EMERGENCY_MODE note on the JSON log (see the module docstring)."""

    def __init__(self, log: "JsonLog") -> None:
        self._log = log

    def note(self, action: str, payload: Mapping[str, object], actor: str) -> None:
        self._log.emit("emergency_note", action=action, actor=actor, **_fields(payload))


def build_ports(
    settings: Settings, log: "JsonLog", clock: Clock, *, waiter: LockWaiter | None = None
) -> EmergencyModePorts:
    data = settings.bootstrap.data_path()
    return EmergencyModePorts(
        lock=WriterInstanceLock(core_database_settings(data).path, clock, waiter),
        config=EcSource(data / EC_DIRECTORY, clock),
        gate=ClosedGate(),
        procedures=no_trade_face,
        reporter=LogReporter(log),
        marker=LogMarker(log),
        clock=clock,
    )


def exit_code(report: EmergencyModeReport) -> int:
    if report.result is ModeResult.DONE:
        return EXIT_OK
    if report.result is ModeResult.CONFIG_UNREADABLE:
        return EXIT_CONFIG
    return EXIT_TEMPORARY


def main(
    arguments: Sequence[str],
    log: "JsonLog",
    *,
    clock: Clock | None = None,
    waiter: LockWaiter | None = None,
) -> int:
    """Run one emergency command; never echo arguments or source exceptions; ends HALTED."""
    try:
        parsed = parse_emergency_arguments(arguments)
        settings = load_settings(parsed.bootstrap, ())
    except (ConfigError, ValueError):
        log.emit("emergency", state="CONFIGURATION_REFUSED", exit_state=EXIT_STATE)
        return EXIT_CONFIG
    now = SystemClock() if clock is None else clock
    try:
        ports = build_ports(settings, log, now, waiter=waiter)
        run = RunRef(run_id=f"emg-{parsed.command.value.lower()}-{now.now_utc_ns()}", actor=ACTOR)
        report = asyncio.run(
            run_emergency_mode(
                parsed.command,
                ports,
                run=run,
                deadline_ns=now.monotonic_ns() + EMERGENCY_DEADLINE_NS,
            )
        )
    except Exception:  # noqa: BLE001 - a fixed, non-echoing boundary; still HALTED
        log.emit("emergency", state="TEMPORARY_REFUSAL", exit_state=EXIT_STATE)
        return EXIT_TEMPORARY
    log.emit(
        "emergency_exit",
        command=report.command.value,
        result=report.result.value,
        code=None if report.code is None else report.code.value,
        hint=report.hint,
        exit_state=report.exit_state,
    )
    return exit_code(report)
