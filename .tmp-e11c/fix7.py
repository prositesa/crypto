from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text()
    for a, b in pairs:
        assert s.count(a) == 1, (path, a[:70])
        s = s.replace(a, b, 1)
    p.write_text(s)


edit(
    "tests/unit/execution/e11_support.py",
    [
        (
            "        self.outcomes: list[tuple[DispatchKey, OrderState]] = []",
            "        self.outcomes: list[tuple[DispatchKey, OrderState | None]] = []",
        ),
        (
            "    async def evaluate(self, _intent: TradeIntent) -> GateAnswer:",
            "    async def evaluate(self, _intent: TradeIntent) -> NoReturn:",
        ),
        (
            "    async def recheck(self, _intent: TradeIntent, _prior: GateAnswer) -> GateAnswer:",
            "    async def recheck(self, _intent: TradeIntent, _prior: GateAnswer) -> NoReturn:",
        ),
        (
            "    async def dry_run(self, _intent: TradeIntent) -> GateAnswer:",
            "    async def dry_run(self, _intent: TradeIntent) -> NoReturn:",
        ),
        (
            "    async def feasibility(self, _intent: TradeIntent) -> GateAnswer:",
            "    async def feasibility(self, _intent: TradeIntent) -> NoReturn:",
        ),
        ("from typing import Protocol, cast\n", "from typing import NoReturn, Protocol, cast\n"),
    ],
)

edit(
    "tests/unit/execution/test_engine_preconditions.py",
    [
        (
            "    async def dry_run(self, _intent: TradeIntent) -> GateAnswer:",
            "    async def dry_run(self, _intent: TradeIntent) -> NoReturn:",
        ),
        (
            "    async def feasibility(self, _intent: TradeIntent) -> GateAnswer:",
            "    async def feasibility(self, _intent: TradeIntent) -> NoReturn:",
        ),
        ("from decimal import Decimal\n", "from decimal import Decimal\nfrom typing import NoReturn\n"),
    ],
)

edit(
    "tests/unit/execution/test_dispatch_properties.py",
    [
        (
            "    checks = (\n",
            "    checks: tuple[Callable[[], None], ...] = (\n",
        ),
        (
            "        steps = (\n",
            "        steps: tuple[Callable[[], None], ...] = (\n",
        ),
        ("import asyncio\n", "import asyncio\nfrom collections.abc import Callable\n"),
    ],
)
print("ok")
