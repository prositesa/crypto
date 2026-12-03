"""FRESH-FACTS-AT-RECHECK-20261121: an increase's retry after a Stale commit judges afresh.

The actual ``RiskEngine._increase`` runs on recording collaborators. The first commit is Stale
(its facts aged at the commit), so the second attempt must first run the caller's production
observation, outside the book admission that the observation takes itself, and only then decide
again. RED if the retry goes back to the start-of-submit facts (no observation before it) or
observes while still holding the admission. Without an observation (every other caller) the
attempts are unchanged, and ``_ATTEMPTS`` still bounds them.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from trader.risk import engine as engine_module
from trader.risk.engine import RiskEngine, retry_observation

if TYPE_CHECKING:
    from trader.risk.engine import _Citations, _Under
    from trader.risk.memory_store import DecisionReceipt, PreparedDecision
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_ports import GateAnswer


def _run(*, stale_commits: int, observe: bool) -> tuple[object, list[str]]:
    calls: list[str] = []

    async def scenario() -> object:
        lease = asyncio.Lock()
        unit = engine_module._Unit(
            answer=cast("GateAnswer", "approved"),
            unit=cast("PreparedDecision", SimpleNamespace(records=(SimpleNamespace(at_utc_ns=7),))),
            citations=cast("_Citations", "cited"),
            reducing=False,
        )
        commits = iter([None] * stale_commits + ["committed"])

        async def decide(_original: object) -> object:
            assert lease.locked()
            calls.append("decide")
            return unit

        async def settle(_original: object, _step: object) -> object:
            assert lease.locked()
            calls.append("commit")
            return next(commits)

        async def record(_original: object, plain: object) -> object:
            calls.append("record")
            return plain

        async def observation() -> None:
            assert not lease.locked()
            calls.append("observe")

        async def native_state() -> None:
            # RiskEngine._observe_native_state runs first, outside the admission; a repository
            # that is not the native PAPER one holds nothing (None). It is not a retry
            # observation, so it is not recorded in ``calls``.
            assert not lease.locked()

        owner = SimpleNamespace(
            _repository=SimpleNamespace(admission=lambda _book: lease),
            _observe_native_state=native_state,
            _decide=decide,
            _settle=settle,
            _record=record,
            _evaluate_fault=lambda _original, stage: f"fault:{stage}",
        )
        intent = cast("TradeIntent", SimpleNamespace(book="PAPER"))
        if not observe:
            return await RiskEngine._increase(cast("RiskEngine", owner), intent)
        with retry_observation(observation):
            return await RiskEngine._increase(cast("RiskEngine", owner), intent)

    return asyncio.run(scenario()), calls


def test_the_retry_after_a_stale_commit_judges_a_fresh_observation() -> None:
    answer, calls = _run(stale_commits=1, observe=True)
    assert calls == ["decide", "commit", "observe", "decide", "commit"]
    assert answer == "committed"


def test_without_an_observation_the_attempts_are_unchanged() -> None:
    answer, calls = _run(stale_commits=1, observe=False)
    assert calls == ["decide", "commit", "decide", "commit"]
    assert answer == "committed"


def test_the_attempt_bound_still_holds_and_the_last_race_is_recorded() -> None:
    attempts = engine_module._ATTEMPTS
    _answer, calls = _run(stale_commits=attempts, observe=True)
    assert calls.count("decide") == attempts
    assert calls.count("observe") == attempts - 1
    assert calls[-1] == "record"


def _run_recheck(*, rereads: int, observe: bool) -> tuple[object, list[str]]:
    """The actual ``RiskEngine._recheck_admitted``: ``rereads`` attempts must read again (the
    prior's reservation expired and the expiry wrote, measured DIAG-PATHNEXT-4929f7db-B), then
    the prior holds."""
    calls: list[str] = []

    async def scenario() -> object:
        lease = asyncio.Lock()
        steps = iter([engine_module._RETRY] * rereads + [None])

        def successor(_original: object, _under: object) -> None:
            assert lease.locked()
            calls.append("successor")

        async def redecide(_original: object, _receipt: object, _under: object) -> object:
            assert lease.locked()
            calls.append("redecide")
            return next(steps)

        async def observation() -> None:
            assert not lease.locked()
            calls.append("observe")

        owner = SimpleNamespace(_successor=successor, _redecide=redecide)
        intent = cast("TradeIntent", SimpleNamespace(book="PAPER"))
        prior = cast("GateAnswer", "prior")
        receipt, under = cast("DecisionReceipt", "receipt"), cast("_Under", "under")
        if not observe:
            return await RiskEngine._recheck_admitted(
                cast("RiskEngine", owner), intent, prior, receipt, under, lease
            )
        with retry_observation(observation):
            return await RiskEngine._recheck_admitted(
                cast("RiskEngine", owner), intent, prior, receipt, under, lease
            )

    return asyncio.run(scenario()), calls


def test_the_recheck_reads_again_only_after_a_fresh_observation() -> None:
    answer, calls = _run_recheck(rereads=1, observe=True)
    assert calls == ["successor", "redecide", "observe", "successor", "redecide"]
    assert answer == "prior"


def test_without_an_observation_the_recheck_attempts_are_unchanged() -> None:
    answer, calls = _run_recheck(rereads=1, observe=False)
    assert calls == ["successor", "redecide", "redecide"]
    assert answer == "prior"


_GUARD_AGE_NS = 3_000_000_000  # the unchanged guard facts age


def _tx1_guard(*, publishing: bool) -> tuple[str, list[str]]:
    """TX1 (owner 20261122): measured DIAG-PATHNEXT-8860617f-B, the guard facts were 4.054 s old
    at the retained TX1 read. A delay longer than the guard age passes between the recheck and
    TX1; the actual ``observe_before_tx1`` runs the caller's observation, which reads
    the market's own publication time (never a restamp), and the TX1 read then judges it."""
    calls: list[str] = []
    market = {"now": 10_000_000_000, "published": 10_000_000_000, "observed": 10_000_000_000}

    async def observation() -> None:
        calls.append("observe")
        market["observed"] = market["published"]

    async def scenario() -> str:
        market["now"] += _GUARD_AGE_NS + 1_000_000_000
        if publishing:
            market["published"] = market["now"]
        with retry_observation(observation):
            await engine_module.observe_before_tx1()
        calls.append("tx1_read")
        age = market["now"] - market["observed"]
        return "REFUSED_STALE_GUARD" if age > _GUARD_AGE_NS else "PASSED"

    return asyncio.run(scenario()), calls


def test_a_delay_before_tx1_longer_than_the_guard_age_still_passes_with_its_observation() -> None:
    verdict, calls = _tx1_guard(publishing=True)
    assert verdict == "PASSED"
    assert calls == ["observe", "tx1_read"]


def test_a_genuinely_stale_market_still_refuses_at_tx1() -> None:
    verdict, calls = _tx1_guard(publishing=False)
    assert verdict == "REFUSED_STALE_GUARD"
    assert calls == ["observe", "tx1_read"]


def test_the_tx1_plan_observes_before_it_pins_the_root_and_before_the_lease() -> None:
    """The actual NativePaperPlans.inputs awaits observe_before_tx1() right before it
    pins the Root and coordinate (the plan precedes the lease-taking entry
    preparation). Observing after the plan moved the pinned coordinate (DIAG-PATHNEXT-59873cfa-B).
    Mutant: drop it -> RED."""
    from trader.sys.service import paper_plans  # noqa: PLC0415

    tree = ast.parse(inspect.getsource(paper_plans))
    found = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "inputs"
    ]
    assert len(found) == 1
    body = found[0].body
    index = next(
        i
        for i, statement in enumerate(body)
        if isinstance(statement, ast.Assign)
        and ast.unparse(statement.value) == "owner.repository._root_and_coordinate()"
    )
    assert ast.unparse(body[index - 1]) == "await observe_before_tx1()"
    assert "_observe_before_entry_lease" not in inspect.getsource(engine_module)
