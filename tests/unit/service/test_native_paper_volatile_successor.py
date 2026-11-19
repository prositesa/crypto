"""Closed volatile-successor predicate (V) over genuine native PAPER producers.

Each positive is an original refresh publication (legacy QUALITY pass, owned Clock
probe); each negative is an original restricting producer or an exact DATA change of
one lineage field. Every clause is shown to bite: its mutant (the clause's refusal
return deleted) turns its own negative RED, single and combined where clauses overlap
(lesson 46). Mutants are compiled test-local copies; the product predicate is never
replaced.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
import textwrap
from dataclasses import replace
from types import FunctionType, MappingProxyType
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from trader.risk import native_paper as native_work
from trader.risk.native_paper import _RootLineage
from trader_domain.clock import NS_PER_MS
from trader_domain.clock_service import ClockRefreshResult
from trader_domain.market_source import MarketControlKind, _SourceFamily

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest

    from tests.unit.service.test_native_paper_initial_state import InitialCase, InitialInputs

initial_inputs = read_cases.initial_inputs
__all__ = ["initial_inputs"]

_PREDICATE = native_work._native_volatile_successor


def _mutant(codes: tuple[str, ...], *, site: int | None = None) -> FunctionType:
    """A test-local copy of V with the refusal return(s) of ``codes`` deleted.

    A refusal inside the fence loop becomes ``continue`` (its key is skipped); any
    other becomes ``pass`` (execution falls through to the later clauses).
    """
    tree = ast.parse(textwrap.dedent(inspect.getsource(_PREDICATE)))
    hits = 0

    class Delete(ast.NodeTransformer):
        loop = 0

        def visit_For(self, node: ast.For) -> ast.AST:
            self.loop += 1
            self.generic_visit(node)
            self.loop -= 1
            return node

        def visit_Return(self, node: ast.Return) -> ast.AST:
            nonlocal hits
            if isinstance(node.value, ast.Constant) and node.value.value in codes:
                index, hits = hits, hits + 1
                if site is None or site == index:
                    return ast.Continue() if self.loop else ast.Pass()
            return node

    tree = ast.fix_missing_locations(Delete().visit(tree))
    assert hits, f"no refusal site for {codes}"
    namespace = dict(vars(native_work))
    exec(compile(tree, f"<V-mutant-{'+'.join(codes)}-{site}>", "exec"), namespace)  # noqa: S102 -- Test-local mutant of the parsed original source; the product is untouched.
    mutated = namespace["_native_volatile_successor"]
    assert type(mutated) is FunctionType
    assert mutated is not _PREDICATE
    return mutated


def _answer(
    predicate: Callable[..., object], case: InitialCase, anchor: object, current: object
) -> object:
    owner = case.owner
    try:
        return predicate(anchor, current, owner.clock_source(), owner, financial=True)
    except Exception as error:  # noqa: BLE001 -- A crashing mutant is also a RED negative.
        return type(error).__name__


def _bites(
    case: InitialCase,
    anchor: object,
    current: object,
    expected: str,
    mutants: tuple[tuple[tuple[str, ...], int | None], ...],
) -> dict[str, object]:
    """The original answers ``expected``; each listed mutant's answer is returned."""
    assert _answer(_PREDICATE, case, anchor, current) == expected
    return {
        f"{'+'.join(codes)}:{site}": _answer(_mutant(codes, site=site), case, anchor, current)
        for codes, site in mutants
    }


async def _installed_probe(case: InitialCase) -> None:
    """One owned Clock probe INSTALLED; a lost whole-Root CAS (STALE) is retried, bounded.

    The 1 Hz VerdictPublisher may replace the Root while the probe awaits server time;
    the original probe then refuses to install over it. Nothing is counted for STALE.
    """
    clock = case.paper.owner.clock
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    while (await case.clock.service.refresh_once()) is not ClockRefreshResult.INSTALLED:
        assert clock.monotonic_ns() < deadline, "no owned Clock probe installed"
        await asyncio.sleep(0.01)


def _lineage(case: InitialCase) -> _RootLineage:
    lineage = case.owner._capture_lineage()
    assert type(lineage) is _RootLineage
    assert lineage.root is case.owner._capture_root()
    return lineage


def test_volatile_predicate_accepts_genuine_refresh_and_each_clause_bites(  # noqa: PLR0915 -- One genuine owner graph, every clause and its mutant together.
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Same complete genuine lifetime.
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            actor_cases._controlled_manual_chain(
                active, initial_inputs, observe_cost=False
            ) as chain,
        ):
            case = active.case
            source = chain.plans._owned().market
            hub = source._hub_required()
            controller = case.owner.market_source()
            assert controller._owner is source
            publisher, store = hub._publisher, hub._store
            assert store._source_operations._sink is source

            # Positives: identical Root, the legacy QUALITY pass protocol (close then
            # repair of ('PASS',)), and an owned Clock probe. Both kinds of call.
            anchor = _lineage(case)
            assert (
                _PREDICATE(anchor, anchor, case.owner.clock_source(), case.owner, financial=True)
                is None
            )
            publisher.run_pass()
            passed = _lineage(case)
            assert passed.root is not anchor.root
            assert passed.root.market is not anchor.root.market
            for financial in (True, False):
                assert (
                    _PREDICATE(
                        anchor, passed, case.owner.clock_source(), case.owner, financial=financial
                    )
                    is None
                )
            await _installed_probe(case)
            probed = _lineage(case)
            assert probed.root.clock is not passed.root.clock
            assert _answer(_PREDICATE, case, anchor, probed) is None

            results: list[tuple[str, dict[str, object]]] = []

            def bites(
                label: str,
                anchor: object,
                current: object,
                expected: str,
                *mutants: tuple[tuple[str, ...], int | None],
            ) -> None:
                results.append((label, _bites(case, anchor, current, expected, mutants)))

            current = _lineage(case)
            root = current.root
            # F (financial children and installation; exact DATA lineage changes).
            bites(
                "FIN_ROOT",
                current,
                replace(current, root=replace(root, books=MappingProxyType(dict(root.books)))),
                "FIN_ROOT",
                (("FIN_ROOT",), None),
            )
            installation = current.installation
            assert type(installation) is tuple
            # Every installation clause is reached only by a NEW Root identity (an
            # identical Root is accepted before F, per the brief); its five financial
            # children stay the same objects, exactly like an ECONOMIC FULL install.
            successor = replace(root)
            assert successor is not root
            for changed in (
                replace(current, root=successor, digest="0" * 64),
                replace(current, root=successor, source=object()),
                replace(
                    current,
                    root=successor,
                    installation=(installation[0], "1" * 64, *installation[2:]),
                ),
            ):
                bites("FIN_INSTALL", current, changed, "FIN_INSTALL", (("FIN_INSTALL",), None))
            # A READ re-install of the SAME machine publication is accepted.
            reinstalled = (installation[0], *installation[1:])
            assert reinstalled is not installation
            assert (
                _answer(
                    _PREDICATE,
                    case,
                    current,
                    replace(current, root=successor, installation=reinstalled),
                )
                is None
            )
            # C1: a copied clock child is not the owned latest publication.
            bites(
                "CLOCK_PROVENANCE",
                current,
                replace(current, root=replace(root, clock=replace(root.clock))),
                "CLOCK_PROVENANCE",
                (("CLOCK_PROVENANCE",), None),
            )
            # M1/M2: an absent market and a changed fixed row (exact DATA changes).
            market = root.market
            assert market is not None
            bites(
                "MARKET_PRESENCE",
                current,
                replace(current, root=replace(root, market=None)),
                "MARKET_PRESENCE",
                (("MARKET_PRESENCE",), None),
            )
            rows = market.observations
            fixed = replace(
                market, observations=replace(rows, quality_policy=rows.quality_policy.model_copy())
            )
            bites(
                "MARKET_FIXED_ROW",
                current,
                replace(current, root=replace(root, market=fixed)),
                "MARKET_FIXED_ROW",
                (("MARKET_FIXED_ROW",), None),
            )

            # C2: genuine invalidation (overlapped by the lineage clause), then ABA.
            anchor = _lineage(case)
            case.clock.service.invalidate()
            bites(
                "CLOCK_INVALIDATED",
                anchor,
                _lineage(case),
                "CLOCK_INVALIDATED",
                (("CLOCK_INVALIDATED",), None),
                (("CLOCK_INVALIDATED", "CLOCK_LINEAGE"), None),
            )
            calibrated = await case.clock.service.calibrate_adapter()
            assert calibrated.usable_for_signing
            bites(
                "CLOCK_LINEAGE", anchor, _lineage(case), "CLOCK_LINEAGE", (("CLOCK_LINEAGE",), None)
            )

            # M3: a genuine non-QUALITY closure by the original store.
            anchor = _lineage(case)
            watched = hub.watched
            assert watched
            store.detach_book(watched[0])
            bites("MARKET_FENCE", anchor, _lineage(case), "MARKET_FENCE", (("MARKET_FENCE",), None))
            # M4: a QUALITY closure on a non-pass key, and a legacy replaced pass.
            anchor = _lineage(case)
            controller._close(
                source, _SourceFamily.QUALITY, ("OTHER",), MarketControlKind.QUALITY_CLOSED
            )
            bites("QUALITY_KEY", anchor, _lineage(case), "QUALITY_FENCE", (("QUALITY_FENCE",), 0))
            anchor = _lineage(case)
            verdicts, global_verdict = store._published_quality_values()
            store.publish_verdicts(dict(verdicts), global_verdict)
            bites(
                "QUALITY_LEGACY", anchor, _lineage(case), "QUALITY_FENCE", (("QUALITY_FENCE",), 0)
            )
            # M5: VerdictPublisher.reset blocks the native continuation.
            anchor = _lineage(case)
            publisher.reset()
            bites(
                "QUALITY_HISTORY",
                anchor,
                _lineage(case),
                "QUALITY_HISTORY",
                (("QUALITY_HISTORY",), None),
            )
            # M4 wildcard: a NEW ('*',) closure is refused by both the per-key and the
            # wildcard sites (overlap; only their combined deletion accepts it). An
            # anchor ALREADY blocked is refused by the wildcard site alone.
            anchor = _lineage(case)
            controller._close(
                source, _SourceFamily.QUALITY, ("*",), MarketControlKind.QUALITY_CLOSED
            )
            bites(
                "QUALITY_WILDCARD",
                anchor,
                _lineage(case),
                "QUALITY_FENCE",
                (("QUALITY_FENCE",), 0),
                (("QUALITY_FENCE",), 1),
                (("QUALITY_FENCE",), None),
            )
            anchor = _lineage(case)
            publisher.run_pass()
            bites(
                "QUALITY_BLOCKED", anchor, _lineage(case), "QUALITY_FENCE", (("QUALITY_FENCE",), 1)
            )

            # Each single deletion flips its own negative to acceptance, except the
            # measured overlaps, whose combined deletion flips it (lesson 46).
            overlap = {
                ("CLOCK_INVALIDATED", "CLOCK_INVALIDATED:None"): "CLOCK_LINEAGE",
                ("QUALITY_WILDCARD", "QUALITY_FENCE:0"): "QUALITY_FENCE",
                ("QUALITY_WILDCARD", "QUALITY_FENCE:1"): "QUALITY_FENCE",
            }
            for label, answers in results:
                for mutant, answer in answers.items():
                    expected = overlap.get((label, mutant))
                    if expected is not None:
                        assert answer == expected, (label, mutant, answer)
                    else:
                        assert answer not in native_work._NATIVE_VOLATILE_REFUSALS, (
                            label,
                            mutant,
                            answer,
                        )
            assert not case.owner._closed
            assert not case.owner._works

    asyncio.run(scenario())


def test_native_paper_volatile_successor_pins_its_subject_constants() -> None:
    assert NS_PER_MS == 1000000
