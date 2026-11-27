"""P5 E16 control actions in a running core: STOP LIVE and the M§54 procedures (plan 7.7).

STOP LIVE (and Disable New Orders): immediate. It voids the lva_ in memory FIRST, runs the
Guard's ENTRY_GATE_CANCEL on the LIVE book (purpose CANCEL_ENTRY, a safety exit), calls halt in
the safe box (AMENDMENT 5: HALT is global; risk-reducing requests still pass), and only then
writes its audit row. Protection and reduce-only management continue and core keeps running.
With core.db unwritable the row goes to the safety fallback and the stop still stands; with sbox
down core's own stop still stands and the report says so.

Emergency Stop, Close All and Cancel Orders write a request row (best effort, never blocking a
risk-reducing step), run the procedure of trader.execution.emergency and write a result row:
an audit row for every control action. Nothing here grants authority or builds a write path.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader.execution.emergency import EmergencyProcedures, ProcedureReport, RunRef
from trader.sys.control.authority import (
    AuditOutcome,
    AuthorityState,
    ControlAction,
    VoidReason,
    VoidReceipt,
)
from trader_domain.clock import Clock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import TripKind

if TYPE_CHECKING:
    from collections.abc import Mapping


class ControlActionError(ValueError):
    """The desk was composed without a required port."""


class EntryGateCancel(Protocol):
    """The Guard's ENTRY_GATE_CANCEL job for a book (EX-77): our entries cancelled by id."""

    async def entry_gate_cancel(self, book: RiskBook, *, deadline_ns: int) -> None: ...


class SafeBoxHalt(Protocol):
    """sbox's global HALT; True when the safe box confirmed it."""

    async def halt(self, *, reason: str, deadline_ns: int) -> bool: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class StopReceipt:
    """What a STOP LIVE or Emergency Stop press did, step by step."""

    void: VoidReceipt
    entry_gate_cancelled: bool
    sbox_halted: bool
    audit: AuditOutcome


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcedureReceipt:
    stop: StopReceipt | None
    report: ProcedureReport | None
    request_audit: AuditOutcome
    result_audit: AuditOutcome


class UserStopTrips(Protocol):
    """P4's trip input for one book: engage the human-only USER_STOP trip (cleared only by his
    resume on the safe-box page, HumanResumeKind.STOP_LIVE). Raises when it was not engaged."""

    def engage(self, kind: TripKind, *, book: RiskBook, actor: str, at_utc_ns: int) -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class StopStep:
    """What Emergency Stop step 1 did: the void (None when already void) and the trip."""

    void: VoidReceipt | None
    trip_engaged: bool
    audit: AuditOutcome


class AuthorityStopper:
    """The procedures' LiveStopper, Emergency Stop step 1 (plan 7.7): live_authorized false
    (the lva_ voided, idempotent) AND the P4 USER_STOP trip on the LIVE book, both effects FIRST
    and then journaled as one control row (audit, or the EmergencyJournal fallback). A failing
    trip port never undoes the void; the row records ``trip_engaged`` false."""

    def __init__(self, authority: AuthorityState, trips: UserStopTrips, clock: Clock) -> None:
        if type(authority) is not AuthorityState:
            raise ControlActionError("the stopper needs the AuthorityState")
        if any(port is None for port in (trips, clock)):
            raise ControlActionError("the stopper needs the trips and a clock")
        self._authority = authority
        self._trips = trips
        self._clock = clock
        self.last: StopStep | None = None

    def stop(self, *, actor: str) -> None:
        void = None
        if self._authority.live_authorized or not self._authority.emergency_active:
            void = self._authority.void(VoidReason.EMERGENCY_STOP, actor=actor)
        try:
            self._trips.engage(
                TripKind.USER_STOP,
                book=RiskBook.LIVE,
                actor=actor,
                at_utc_ns=self._clock.now_utc_ns(),
            )
            engaged = True
        except Exception:  # noqa: BLE001 - the void stands; the row says the trip is missing
            engaged = False
        payload: dict[str, object] = {
            "trip": TripKind.USER_STOP.value,
            "book": RiskBook.LIVE.value,
            "trip_engaged": engaged,
        }
        audit = self._authority.record_reducing(ControlAction.USER_STOP_TRIP, payload, actor)
        self.last = StopStep(void=void, trip_engaged=engaged, audit=audit)


class ControlDesk:
    """The core.sock control verbs' effects (E17 wires the verbs and their peers)."""

    def __init__(
        self,
        *,
        authority: AuthorityState,
        entry_gate: EntryGateCancel,
        safebox: SafeBoxHalt,
        procedures: EmergencyProcedures,
    ) -> None:
        if type(authority) is not AuthorityState:
            raise ControlActionError("ControlDesk needs the AuthorityState")
        if any(port is None for port in (entry_gate, safebox, procedures)):
            raise ControlActionError("ControlDesk needs its entry gate, safe box and procedures")
        self._authority = authority
        self._entry_gate = entry_gate
        self._safebox = safebox
        self._procedures = procedures

    @property
    def authority(self) -> AuthorityState:
        """The AuthorityState this desk voids: an identity read for composition checks only.

        Reading it calls nothing, writes no row and grants nothing; there is no setter.
        """
        return self._authority

    async def _stop(
        self, reason: VoidReason, action: ControlAction, *, actor: str, deadline_ns: int
    ) -> StopReceipt:
        void = self._authority.void(reason, actor=actor)
        try:
            await self._entry_gate.entry_gate_cancel(RiskBook.LIVE, deadline_ns=deadline_ns)
            cancelled = True
        except Exception:  # noqa: BLE001 - the stop stands; the Guard's poll retries the cancel
            cancelled = False
        try:
            halted = await self._safebox.halt(reason=reason.value, deadline_ns=deadline_ns) is True
        except Exception:  # noqa: BLE001 - sbox down: core's own stop still stands
            halted = False
        payload: dict[str, object] = {
            "reason": reason.value,
            "lva_id": void.lva_id,
            "entry_gate_cancelled": cancelled,
            "sbox_halted": halted,
        }
        audit = self._authority.record_reducing(action, payload, actor)
        return StopReceipt(
            void=void, entry_gate_cancelled=cancelled, sbox_halted=halted, audit=audit
        )

    async def stop_live(self, *, actor: str, deadline_ns: int) -> StopReceipt:
        """STOP LIVE: immediate, protection stays, works with core.db unwritable."""
        return await self._stop(
            VoidReason.STOP_LIVE, ControlAction.STOP_LIVE, actor=actor, deadline_ns=deadline_ns
        )

    def _request(self, action: ControlAction, run: RunRef) -> AuditOutcome:
        payload: Mapping[str, object] = {"run_id": run.run_id, "phase": "requested"}
        return self._authority.record_reducing(action, payload, run.actor)

    def _result(self, action: ControlAction, report: ProcedureReport) -> AuditOutcome:
        payload: Mapping[str, object] = {
            "run_id": report.run_id,
            "phase": "finished",
            "status": report.status.value,
            "steps": len(report.steps),
            "flat": report.flat,
        }
        return self._authority.record_reducing(action, payload, "SYSTEM")

    async def emergency_stop(self, run: RunRef, *, deadline_ns: int) -> ProcedureReceipt:
        """M§54 Emergency Stop: the stop of STOP LIVE plus the 7.7 procedure."""
        request = self._request(ControlAction.EMERGENCY_STOP, run)
        stop = await self._stop(
            VoidReason.EMERGENCY_STOP,
            ControlAction.EMERGENCY_STOP,
            actor=run.actor,
            deadline_ns=deadline_ns,
        )
        report = await self._procedures.emergency_stop(run, deadline_ns=deadline_ns)
        result = self._result(ControlAction.EMERGENCY_STOP, report)
        return ProcedureReceipt(
            stop=stop, report=report, request_audit=request, result_audit=result
        )

    async def close_out(self, run: RunRef, *, deadline_ns: int) -> ProcedureReceipt:
        """M§54 Close All (7.7)."""
        request = self._request(ControlAction.EMERGENCY_CLOSE_ALL, run)
        report = await self._procedures.close_out(run, deadline_ns=deadline_ns)
        result = self._result(ControlAction.EMERGENCY_CLOSE_ALL, report)
        return ProcedureReceipt(
            stop=None, report=report, request_audit=request, result_audit=result
        )

    async def cancel_entries(self, run: RunRef, *, deadline_ns: int) -> ProcedureReceipt:
        """M§54 Cancel Orders: own entry types by id."""
        request = self._request(ControlAction.EMERGENCY_CANCEL_ENTRIES, run)
        report = await self._procedures.cancel_entries(run, deadline_ns=deadline_ns)
        result = self._result(ControlAction.EMERGENCY_CANCEL_ENTRIES, report)
        return ProcedureReceipt(
            stop=None, report=report, request_audit=request, result_audit=result
        )
