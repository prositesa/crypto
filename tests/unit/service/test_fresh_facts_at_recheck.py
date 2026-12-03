"""FRESH-FACTS-AT-RECHECK-20261121: the engine's recheck judges a fresh market observation.

The actual ``NativePaperExecution._submit`` runs on recording collaborators. The judge
(``IntentIntake.evaluate``) takes longer than the 10 s guard age (GUARD-AGE-10S-20261121), as a
slow publish can; the recheck (``ExecEngine.submit``) refuses guard facts older than 10 s
measured from the market's own publication time. With the fresh observation before the
recheck the order passes; if ``_submit`` went back to the start-of-submit facts it
refuses (RED). A genuinely stale market (no newer publication) still refuses, because
the observation reads the market's publication time and never restamps it.
"""

from __future__ import annotations

import asyncio
from types import MethodType, SimpleNamespace
from typing import TYPE_CHECKING, cast

from trader.sys.service.paper_execution import NativePaperExecution

if TYPE_CHECKING:
    from trader_domain.risk_intent import TradeIntent

_GUARD_AGE_LIMIT_NS = 10_000_000_000  # the guard facts age limit (GUARD-AGE-10S-20261121)
_JUDGE_TAKES_NS = 11_000_000_000  # longer than the limit, as a slow publish


class _Market:
    def __init__(self, *, publishing: bool) -> None:
        self.now_ns = 10_000_000_000
        self.published_ns = self.now_ns
        self.publishing = publishing

    def advance(self, delta_ns: int) -> None:
        self.now_ns += delta_ns
        if self.publishing:
            self.published_ns = self.now_ns


def _run_submit(market: _Market) -> tuple[str, list[str]]:
    calls: list[str] = []
    observed: list[int] = []

    async def observe_market(_deadline_ns: int) -> None:
        calls.append("observe")
        observed.append(market.published_ns)

    async def evaluate(_intent: object, _occupied: object) -> None:
        calls.append("evaluate")
        market.advance(_JUDGE_TAKES_NS)

    async def submit(_intent: object, *, deadline_ns: int) -> str:
        assert deadline_ns == 1
        calls.append("recheck")
        age_ns = market.now_ns - observed[-1]
        return "REFUSED_STALE_GUARD" if age_ns > _GUARD_AGE_LIMIT_NS else "PASSED"

    async def scenario() -> str:
        owner = SimpleNamespace(
            _lock=asyncio.Lock(),
            # f756672d8e: _submit_result takes the real FIFO operation turn (lock, tail, loop).
            _operation_tail=None,
            _loop=asyncio.get_running_loop(),
            _admit=lambda _intent, _deadline_ns: calls.append("admit"),
            _observe_market=observe_market,
            # OBSERVE-ONCE-PER-SUBMIT-20261121: the TX1 plan's observation (this stub engine
            # plans no TX1, so it never runs here).
            _observe_market_unless_current=observe_market,
            _intake=SimpleNamespace(evaluate=evaluate, latest=lambda _intent: None),
            _occupancy=SimpleNamespace(occupied=lambda _intent: ()),
            _engine=SimpleNamespace(submit=submit),
        )
        # The real wrapper delegates to its current result method; keep both original paths.
        owner._submit_result = MethodType(NativePaperExecution._submit_result, owner)
        owner._operation_turn = MethodType(NativePaperExecution._operation_turn, owner)
        report = await NativePaperExecution._submit(
            cast("NativePaperExecution", owner), cast("TradeIntent", "intent"), 1
        )
        return cast("str", report)

    return asyncio.run(scenario()), calls


def test_recheck_after_a_slow_judge_uses_a_fresh_observation() -> None:
    verdict, calls = _run_submit(_Market(publishing=True))
    assert verdict == "PASSED"
    assert calls == ["admit", "observe", "evaluate", "observe", "recheck"]


def test_a_genuinely_stale_market_still_refuses_at_the_recheck() -> None:
    verdict, calls = _run_submit(_Market(publishing=False))
    assert calls == ["admit", "observe", "evaluate", "observe", "recheck"]
    assert verdict == "REFUSED_STALE_GUARD"
