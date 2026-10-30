from pathlib import Path

p = Path("tests/unit/execution/test_engine.py")
s = p.read_text()


def rep(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, old[:80]
    s = s.replace(old, new, 1)


rep('''from trader.execution.engine import (
    ExecEngine,''', '''from trader.execution.engine import (
    ExecEngine,
    Occupancy,''')
rep('''from trader.execution.oms import OMS, OrderOutcomeTransition, OrderTransition
''', '''from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.execution.oms import OMS, OrderOutcomeTransition, OrderTransition
''')
rep('''from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
''', '''from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
''')

rep('''class Plans:
    def __init__(self) -> None:''', '''class Vacant:
    """Ownership facts with no owner on any instrument (the manual lock has nothing to lock)."""

    def __init__(self, owners: OccupiedInstruments | None = None) -> None:
        self.owners = OccupiedInstruments({}) if owners is None else owners
        self.calls: list[TradeIntent] = []

    def occupied(self, intent: TradeIntent) -> OccupiedInstruments:
        self.calls.append(intent)
        return self.owners


class UnusedGate:
    """A RiskGate an intake with no prior answer must never reach."""

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        raise AssertionError("the engine never evaluates outside the admission")

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        raise AssertionError("no prior answer, so no recheck")

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        raise AssertionError("no dry run")

    async def feasibility(self, intent: TradeIntent) -> GateAnswer:
        raise AssertionError("no feasibility")


class Plans:
    def __init__(self) -> None:''')

rep('''        journal: object | None = None,
        order_state: OrderState | None = None,
    ) -> ExecEngine:
        return ExecEngine(''', '''        journal: object | None = None,
        order_state: OrderState | None = None,
        occupancy: Occupancy | None = None,
        intake: IntentIntake | None = None,
    ) -> ExecEngine:
        return ExecEngine(''')
rep('''            oms=self.publisher,
            outcomes=self.publisher,
            timing=TIMING,
            boot_id=BOOT,
        )

    def stored(self)''', '''            oms=self.publisher,
            outcomes=self.publisher,
            occupancy=Vacant() if occupancy is None else occupancy,
            intake=IntentIntake(UnusedGate()) if intake is None else intake,
            timing=TIMING,
            boot_id=BOOT,
        )

    def stored(self)''')
rep('''        outcomes=NativeOmsPublication(oms, risk.durable),
        timing=TIMING,''', '''        outcomes=NativeOmsPublication(oms, risk.durable),
        occupancy=Vacant(),
        intake=IntentIntake(risk.engine),
        timing=TIMING,''')
p.write_text(s)
print("ok")
