"""OBSERVE-ONCE-PER-SUBMIT-20261121: the TX1 plan reuses the recheck's observation.

Measured natively (DIAG-NATIVE-PLAN-3f8f35de-B): judge -> TX1 plan took ~16.4 s against the
15 s approval window, ~3 s of it the TX1 plan's own observation taken right after the recheck's
(each observation is mostly the ~2.3 s MARKET save on the router). The actual
``NativePaperExecution._observe_market_unless_current`` runs on a recording owner through the
actual ``observe_before_tx1``: it reuses the latest observation while every fact it supplies is
within its unchanged age limit and no financial FULL followed it, and observes afresh otherwise.
The TX1 read still judges the facts it reads, so a genuinely stale market still refuses.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from trader.config.keys import RECON_ACCOUNT_MAX_AGE_MS, RISK_GUARD_FACTS_MAX_AGE_MS
from trader.risk import engine as engine_module
from trader.risk.engine import retry_observation
from trader.sys.service import paper_execution
from trader.sys.service.paper_execution import (
    NativePaperExecution,
    observation_current,
    observation_facts_max_age_ns,
)
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    import pytest

    from trader.config.settings import Settings
    from trader_domain.paper_ports import PaperSaved

_LIMIT_NS = 10 * NS_PER_S  # the unchanged guard facts and account age limits (10 s each)


def _saved(utc_ns: int, operation: str = "MARKET") -> PaperSaved:
    return cast(
        "PaperSaved",
        SimpleNamespace(transition=SimpleNamespace(operation=operation, utc_ns=utc_ns)),
    )


def _tx1(
    monkeypatch: pytest.MonkeyPatch, *, since_ns: int, moved: bool = False, publishing: bool = True
) -> tuple[str, list[str]]:
    """The recheck's observation cut its facts at 100 s; ``since_ns`` later the TX1 plan starts.
    The TX1 read then judges the age of the facts it reads against the same limit."""
    calls: list[str] = []
    market = {"now": 100 * NS_PER_S, "published": 100 * NS_PER_S}
    coordinate = {"current": ("digest", "publication")}

    class _Clock:
        def __init__(self, repository: object) -> None:
            del repository

        def now_utc_ns(self) -> int:
            return market["now"]

    monkeypatch.setattr(paper_execution, "RepositoryClock", _Clock)

    async def observe(_deadline_ns: int) -> None:
        calls.append("observe")
        owner._last_market = _saved(market["published"])
        owner._observed_coordinate = coordinate["current"]

    owner = SimpleNamespace(
        _repository=SimpleNamespace(_financial_coordinate=lambda: coordinate["current"]),
        _last_market=_saved(market["now"]),
        _observed_coordinate=coordinate["current"],
        _facts_max_age_ns=_LIMIT_NS,
        _observe_market=observe,
    )

    async def fresh(deadline_ns: int) -> None:
        calls.append("retry_observe")  # the retry observation: never the TX1 plan's here
        del deadline_ns

    async def scenario() -> str:
        market["now"] += since_ns
        if publishing:
            market["published"] = market["now"]
        if moved:
            coordinate["current"] = ("digest-after-a-decision", "publication")
        unless_current = NativePaperExecution._observe_market_unless_current
        with retry_observation(
            lambda: fresh(0),
            before_tx1=lambda: unless_current(cast("NativePaperExecution", owner), 0),
        ):
            await engine_module.observe_before_tx1()
        calls.append("tx1_read")
        saved = owner._last_market
        age = market["now"] - saved.transition.utc_ns
        return "PASSED" if 0 <= age <= _LIMIT_NS else "REFUSED_STALE_FACTS"

    return asyncio.run(scenario()), calls


def test_tx1_right_after_a_fresh_recheck_observation_does_not_observe_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verdict, calls = _tx1(monkeypatch, since_ns=3 * NS_PER_S)
    assert calls == ["tx1_read"]
    assert verdict == "PASSED"


def test_tx1_after_the_facts_aged_takes_a_fresh_observation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verdict, calls = _tx1(monkeypatch, since_ns=_LIMIT_NS + NS_PER_S)
    assert calls == ["observe", "tx1_read"]
    assert verdict == "PASSED"


def test_tx1_after_a_financial_full_takes_a_fresh_observation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verdict, calls = _tx1(monkeypatch, since_ns=NS_PER_S, moved=True)
    assert calls == ["observe", "tx1_read"]
    assert verdict == "PASSED"


def test_a_genuinely_stale_market_still_refuses_at_tx1(monkeypatch: pytest.MonkeyPatch) -> None:
    verdict, calls = _tx1(monkeypatch, since_ns=_LIMIT_NS + NS_PER_S, publishing=False)
    assert calls == ["observe", "tx1_read"]
    assert verdict == "REFUSED_STALE_FACTS"


def test_the_predicate_needs_a_market_cut_a_known_time_and_an_unmoved_coordinate() -> None:
    cut = 50 * NS_PER_S
    assert observation_current(_saved(cut), cut + _LIMIT_NS, _LIMIT_NS, unmoved=True)
    assert not observation_current(_saved(cut), cut + _LIMIT_NS + 1, _LIMIT_NS, unmoved=True)
    assert not observation_current(_saved(cut), cut - 1, _LIMIT_NS, unmoved=True)
    assert not observation_current(_saved(cut), cut, _LIMIT_NS, unmoved=False)
    assert not observation_current(_saved(cut), None, _LIMIT_NS, unmoved=True)
    assert not observation_current(None, cut, _LIMIT_NS, unmoved=True)
    assert not observation_current(_saved(cut, "SUBMIT_ORDER"), cut, _LIMIT_NS, unmoved=True)


def test_the_limit_is_the_smaller_unchanged_guard_and_account_age() -> None:
    def settings(guard_ms: int, account_ms: int) -> Settings:
        values = {
            RISK_GUARD_FACTS_MAX_AGE_MS.name: guard_ms,
            RECON_ACCOUNT_MAX_AGE_MS.name: account_ms,
        }
        return cast("Settings", SimpleNamespace(get=lambda key: values[key.name]))

    assert observation_facts_max_age_ns(settings(10_000, 10_000)) == 10 * NS_PER_S
    assert observation_facts_max_age_ns(settings(10_000, 7_000)) == 7 * NS_PER_S
    assert observation_facts_max_age_ns(settings(4_000, 10_000)) == 4 * NS_PER_S


def test_the_submit_gives_the_tx1_plan_the_reusing_observation() -> None:
    """The actual NativePaperExecution._submit_result scopes the TX1 observation to
    _observe_market_unless_current while the retry observation stays a fresh one.
    Mutant: drop ``before_tx1`` -> RED."""
    tree = ast.parse(inspect.getsource(paper_execution))
    submits = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "_submit_result"
    ]
    assert len(submits) == 1
    calls = [
        node
        for node in ast.walk(submits[0])
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "retry_observation"
    ]
    assert len(calls) == 1
    (call,) = calls
    assert [ast.unparse(arg) for arg in call.args] == ["partial(self._observe_market, deadline_ns)"]
    keywords = {keyword.arg: ast.unparse(keyword.value) for keyword in call.keywords}
    assert keywords == {"before_tx1": "partial(self._observe_market_unless_current, deadline_ns)"}
