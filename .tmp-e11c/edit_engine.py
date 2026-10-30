from pathlib import Path

p = Path("src/trader/execution/engine.py")
s = p.read_text()


def rep(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, old[:80]
    s = s.replace(old, new, 1)


rep('''One submit (P5 section 2 steps 3-7):
1. the per-instrument execution lock; an intent whose PRIMARY dispatch row already exists is a
   DUPLICATE and never reaches risk or the venue again (20 identical intents give 1 dispatch);
2. admission (risk prepare); a refusal ends with no row;''', '''One submit (P5 section 2 steps 3-7):
1. the per-instrument execution lock; an intent whose PRIMARY dispatch row already exists is a
   DUPLICATE and never reaches risk or the venue again (20 identical intents give 1 dispatch);
   then the preconditions under that lock, each refusal ending with no row: the manual symbol
   lock and one-way netting over the current ownership facts (intake.ownership_refusal:
   RISK.SYMBOL_LOCKED_MANUAL, RISK.POSITION_CONFLICT; facts that cannot be established give
   RISK.STATE_NOT_RESTORED), and the RiskGate recheck (H5-02): an intent the intake already
   answered is judged again through IntentIntake.recheck, and the RiskGate itself decides
   whether valid_until passed or the limit hash, kill state or position moved (it returns the
   identical prior when nothing moved). Only that rechecked approval may be dispatched;
2. admission (risk prepare); a refusal ends with no row;''')

rep('''from trader.execution.oms import OrderOutcomeTransition, OrderTransition
''', '''from trader.execution.intake import (
    IntakeResult,
    IntentIntake,
    OccupiedInstruments,
    ownership_refusal,
)
from trader.execution.oms import OrderOutcomeTransition, OrderTransition
''')

rep('''class ExecJournal(DispatchJournal, Protocol):
    def dispatch_state(self, key: DispatchKey) -> str | None: ...
''', '''class ExecJournal(DispatchJournal, Protocol):
    def dispatch_state(self, key: DispatchKey) -> str | None: ...

    def load_keys(self) -> tuple[DispatchKey, ...]: ...

    def record(self, key: DispatchKey) -> DispatchRecord | None: ...


class Occupancy(Protocol):
    def occupied(self, intent: TradeIntent) -> OccupiedInstruments:
        """Current native ownership facts; raises ValueError when they cannot be established."""
        ...
''')

rep('''        outcomes: OutcomePublisher,
        timing: ExecTiming,
        boot_id: str,
    ) -> None:
        if (
            type(rows) is not tuple''', '''        outcomes: OutcomePublisher,
        occupancy: Occupancy,
        intake: IntentIntake,
        timing: ExecTiming,
        boot_id: str,
    ) -> None:
        if (
            type(intake) is not IntentIntake
            or type(rows) is not tuple''')
rep('''        self._outcomes = outcomes
        self._timing = timing''', '''        self._outcomes = outcomes
        self._occupancy = occupancy
        self._intake = intake
        self._timing = timing''')

rep('''            if self._journal.dispatch_state(key) is not None:
                return ExecutionReport(
                    key.intent_id, ExecStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT
                )
            async with self._admission.admit(intent) as admitted:''', '''            if self._journal.dispatch_state(key) is not None:
                return ExecutionReport(
                    key.intent_id, ExecStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT
                )
            rechecked = await self._preconditions(intent)
            if isinstance(rechecked, RiskCode):
                return ExecutionReport(key.intent_id, ExecStatus.REFUSED, code=rechecked)
            async with self._admission.admit(intent) as admitted:''')
rep('''                    # The envelope's declared origin must be the intent's own origin.
                    raise ExecEngineError("EXEC_APPROVAL_BINDING_REFUSED")
''', '''                    # The envelope's declared origin must be the intent's own origin.
                    raise ExecEngineError("EXEC_APPROVAL_BINDING_REFUSED")
                if rechecked is not None and approved.approval_hash != rechecked.approval_hash:
                    # Only the approval the RiskGate recheck answered may reach TX1.
                    return ExecutionReport(
                        key.intent_id, ExecStatus.REFUSED, code=RiskCode.CALC_FAILURE
                    )
''')

rep('''    async def _stored(
        self,''', '''    async def _preconditions(
        self, intent: TradeIntent
    ) -> ApprovedOrderIntent | RiskCode | None:
        """Manual lock, one-way netting and the H5-02 recheck; the rechecked approval or None."""
        try:
            occupancy = self._occupancy.occupied(intent)
        except ValueError:
            return RiskCode.STATE_NOT_RESTORED
        if type(occupancy) is not OccupiedInstruments:
            raise ExecEngineError("EXEC_OCCUPANCY_REFUSED")
        refusal = ownership_refusal(intent, occupancy)
        if refusal is not None:
            return refusal
        prior = self._intake.latest(intent)
        if prior is None:
            return None
        if prior.answer is not None:
            prior = await self._intake.recheck(prior, occupancy)
        return _answered(prior)

    async def _stored(
        self,''')

rep('''    def _unknown(self, record: DispatchRecord) -> ExecutionReport:''', '''    async def resume(self) -> tuple[ExecutionReport, ...]:
        """Restart scan of this engine's own PRIMARY entry rows (P5 S3; O2 "restart finds no
        tx2"). Called once at start, before the first submit.

        A CREATED row stored under an EARLIER boot never committed TX2, so no byte of it can
        have left (TX2 is write-ahead of every venue write): the never-sent O2 outcome publishes
        REJECTED and releases its reservation. A SENT row stays for reconciliation
        (UNKNOWN_OUTCOME with its cid): nothing is sent, resent or released here. A row of THIS
        boot, a settled row and every other purpose, kind or sink is never touched.
        """
        reports: list[ExecutionReport] = []
        for key in self._journal.load_keys():
            if key.purpose is not DispatchPurpose.PRIMARY:
                continue
            record = self._journal.record(key)
            if (
                type(record) is not DispatchRecord
                or record.key != key
                or record.kind is not JournalOrderKind.ORDER
                or record.safety_exit
                or record.journal_source != "DB"
                or record.tx2_boot_id == self._boot_id
            ):
                continue
            lock = self._locks.setdefault(record.instrument, asyncio.Lock())
            async with lock:
                state = self._journal.dispatch_state(key)
                if state == "CREATED":
                    reports.append(self._never_sent(record))
                elif state == "SENT":
                    reports.append(self._unknown(record))
        return tuple(reports)

    def _unknown(self, record: DispatchRecord) -> ExecutionReport:''')

s += '''

def _answered(result: IntakeResult) -> ApprovedOrderIntent | RiskCode:
    """The executable approval of one intake answer, or the code that refuses it."""
    if result.refusal is not None:
        return result.refusal
    answer = result.answer
    if answer is None or answer.approval is None:
        codes = () if answer is None else answer.verdict.reason_codes
        return codes[0] if codes else RiskCode.CALC_FAILURE
    return answer.approval
'''
p.write_text(s)
print("ok")
