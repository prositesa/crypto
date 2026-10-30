from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text()
    for a, b in pairs:
        assert s.count(a) == 1, (path, a[:70])
        s = s.replace(a, b, 1)
    p.write_text(s)


UNUSED = '''class UnusedGate:
    """A RiskGate an intake with no prior answer must never reach."""

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        raise AssertionError("the engine never evaluates outside the admission")

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        raise AssertionError("no prior answer, so no recheck")

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        raise AssertionError("no dry run")

    async def feasibility(self, intent: TradeIntent) -> GateAnswer:
        raise AssertionError("no feasibility")
'''

q = Path("tests/unit/execution/e11_support.py")
t = q.read_text()
for a, b in [
    ("async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        raise AssertionError(\"the engine", "async def evaluate(self, _intent: TradeIntent) -> GateAnswer:
        raise AssertionError(\"the engine"),
    ("async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        raise", "async def recheck(self, _intent: TradeIntent, _prior: GateAnswer) -> GateAnswer:
        raise"),
    ("async def dry_run(self, intent: TradeIntent) -> GateAnswer:", "async def dry_run(self, _intent: TradeIntent) -> GateAnswer:"),
    ("async def feasibility(self, intent: TradeIntent) -> GateAnswer:", "async def feasibility(self, _intent: TradeIntent) -> GateAnswer:"),
]:
    assert t.count(a) == 1, a[:50]
    t = t.replace(a, b)
q.write_text(t)

edit(
    "tests/unit/execution/test_engine_preconditions.py",
    [
        (
            "    async def dry_run(self, intent: TradeIntent) -> GateAnswer:\n        raise AssertionError(\"no dry run\")",
            "    async def dry_run(self, _intent: TradeIntent) -> GateAnswer:\n        raise AssertionError(\"no dry run\")",
        ),
        (
            "    async def feasibility(self, intent: TradeIntent) -> GateAnswer:\n        raise AssertionError(\"no feasibility\")",
            "    async def feasibility(self, _intent: TradeIntent) -> GateAnswer:\n        raise AssertionError(\"no feasibility\")",
        ),
        (
            "        def occupied(self, intent: TradeIntent) -> OccupiedInstruments:\n            raise ValueError",
            "        def occupied(self, _intent: TradeIntent) -> OccupiedInstruments:\n            raise ValueError",
        ),
    ],
)

edit(
    "tests/unit/execution/test_crash_points.py",
    [
        ("    Vacant,\n", ""),
        (
            "    SimulatedCrash,\n)\n",
            "    SimulatedCrash,\n    Vacant,\n)\n",
        ),
        ("from typing import cast\n", "from typing import TYPE_CHECKING, cast\n"),
        ("from trader_domain.clock import ManualClock\n", ""),
        ("from trader_domain.venue_ports import VenueWrites\n", ""),
        (
            "from trader_domain.venues import venue_of\n",
            "from trader_domain.venues import venue_of\n\nif TYPE_CHECKING:\n"
            "    from trader_domain.clock import ManualClock\n"
            "    from trader_domain.venue_ports import VenueWrites\n",
        ),
    ],
)

edit(
    "src/trader/execution/engine.py",
    [
        (
            "    async def submit(self, intent: TradeIntent, *, deadline_ns: int) -> ExecutionReport:",
            "    async def submit(  # noqa: PLR0911 - each refusal ends the submit at its own step\n"
            "        self, intent: TradeIntent, *, deadline_ns: int\n"
            "    ) -> ExecutionReport:",
        ),
    ],
)
print("ok")
