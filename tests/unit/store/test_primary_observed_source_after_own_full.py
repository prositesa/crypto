"""CACHE proposal for genuine PRIMARY/NEW own-FULL source and invalidation controls.

Proposed installed path: tests/unit/store/test_primary_observed_source_after_own_full.py.
No delayed-fill/5s protection assertion is made by these functional NEW controls.
"""

from __future__ import annotations

import asyncio
import sqlite3
import sys
from contextlib import closing, contextmanager
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.service import test_native_paper_primary_observed as primary_cases
from tests.unit.store import test_system_incremental_after_own_full as system_controls
from trader.store.repos import paper
from trader.store.repos.events import Outbox
from trader.store.repos.paper_risk import PaperRiskRepository
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from types import CodeType, FrameType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_risk import PaperRiskPublication
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.risk_inputs import NativePaperSourceV2
    from trader_domain.venue_models import VenueScope

initial_inputs = system_controls.initial_inputs
source_reuse_inputs = system_controls.source_reuse_inputs
__all__ = ["initial_inputs", "source_reuse_inputs"]

_CONSUMER = "primary-observed-source-control"


class _OwnRollbackError(Exception):
    """Roll back a real positive cursor-revision change on the owned connection."""


def _publish_code() -> CodeType:
    outer = paper.PaperRepository._publish_native_primary_observed.__code__
    nested = tuple(
        item
        for item in outer.co_consts
        if isinstance(item, type(outer)) and item.co_name == "publish"
    )
    assert len(nested) == 1
    return nested[0]


def _frame(code: CodeType) -> FrameType | None:
    frame: FrameType | None = sys._getframe(1)
    while frame is not None and frame.f_code is not code:
        frame = frame.f_back
    return frame


def _rollback_cursor(writer: WriterConnection) -> None:
    with writer.transaction():
        assert (
            writer.execute(
                "UPDATE event_cursor SET revision=revision+1 WHERE consumer=?", (_CONSUMER,)
            ).rowcount
            == 1
        )
        raise _OwnRollbackError


def _intervene(writer: WriterConnection, kind: str) -> None:
    fingerprint = paper.PaperRepository._fingerprint
    before = fingerprint(writer)
    rows = writer.query("SELECT revision FROM event_cursor WHERE consumer=?", (_CONSUMER,))
    assert len(rows) == 1
    assert type(rows[0][0]) is int
    assert rows[0][0] >= 1
    assert not writer.transaction_active
    if kind.startswith("foreign_"):
        with closing(sqlite3.connect(writer.settings.path, autocommit=True)) as other:
            assert (
                other.execute(
                    "UPDATE event_cursor SET revision=revision+1 WHERE consumer=?", (_CONSUMER,)
                ).rowcount
                == 1
            )
        after = fingerprint(writer)
        assert after[0] == before[0]
        assert after[1] != before[1]
        assert writer.query("SELECT revision FROM event_cursor WHERE consumer=?", (_CONSUMER,)) == [
            (rows[0][0] + 1,)
        ]
    elif kind == "own_rollback":
        with pytest.raises(_OwnRollbackError):
            _rollback_cursor(writer)
        after = fingerprint(writer)
        assert after[0] > before[0]
        assert after[1] == before[1]
        assert (
            writer.query("SELECT revision FROM event_cursor WHERE consumer=?", (_CONSUMER,)) == rows
        )
    else:
        assert kind == "none"


@contextmanager
def _observe(
    patch: pytest.MonkeyPatch, intervention: str
) -> Iterator[list[tuple[int, bool, bool, bool, bool]]]:
    original_sync = paper.PaperRepository._sync
    original_fingerprint = paper.PaperRepository._fingerprint
    original_capture = PaperRiskRepository.capture_source
    original_source = paper._native_journal_source
    code = _publish_code()
    captures: dict[FrameType, int] = {}
    results: list[tuple[int, bool, bool, bool, bool]] = []
    seeded, changed = False, False

    def fingerprint(writer: WriterConnection) -> tuple[int, int]:
        nonlocal changed
        caller = sys._getframe(1)
        if (
            caller.f_code is code
            and "post_source" in caller.f_locals
            and intervention == "foreign_before_fingerprint"
            and not changed
        ):
            changed = True
            _intervene(writer, intervention)
        return original_fingerprint(writer)

    def sync(
        repository: paper.PaperRepository,
        writer: WriterConnection,
        scopes: Iterable[VenueScope],
    ) -> None:
        nonlocal seeded, changed
        caller = sys._getframe(1)
        if caller.f_code is code:
            if "post_source" not in caller.f_locals and not seeded:
                # Actual original cursor creation invalidates pre-sync trust. Its real replay
                # supplies this job's immutable financial cut before any source is reused.
                seeded = True
                assert Outbox(repository.owner).acknowledge(
                    _CONSUMER, through=1, expected_revision=None
                ) == (1, 1)
            elif "post_source" in caller.f_locals and not changed:
                changed = True
                _intervene(writer, intervention)
        original_sync(repository, writer, scopes)

    def capture(
        journal: PaperRiskRepository, writer: WriterConnection, cut: PaperFinancialCut
    ) -> NativePaperSourceV2:
        caller = _frame(code)
        if caller is not None:
            captures[caller] = captures.get(caller, 0) + 1
        return original_capture(journal, writer, cut)

    def source(
        repository: paper.PaperRepository,
        journal: PaperRiskRepository,
        writer: WriterConnection,
        cut: PaperFinancialCut,
        *,
        system_source: tuple[NativePaperSourceV2, PaperRiskPublication, str] | None = None,
        observed_source: tuple[NativePaperSourceV2, PaperRiskPublication, str] | None = None,
    ) -> NativePaperSourceV2:
        caller = sys._getframe(1)
        result = original_source(
            repository,
            journal,
            writer,
            cut,
            system_source=system_source,
            observed_source=observed_source,
        )
        if caller.f_code is not code:
            return result
        prior = cast("NativePaperSourceV2", caller.f_locals["source"])
        # Independent original reconstruction INSIDE this functional NEW Writer job.
        # No oracle is added to Root's original timed TRADE/protection consumer.
        expected = original_capture(journal, writer, cut)
        assert canonical_bytes(result.model_dump()) == canonical_bytes(expected.model_dump())
        assert result.risk_publication_id == caller.f_locals["publication_id"]
        reused = observed_source is not None
        assert (result.economic_source is prior.economic_source) is reused
        results.append(
            (
                captures[caller],
                reused,
                caller.f_locals["own_full"],
                repository._trusted(writer, caller.f_locals["after"]),
                cut is caller.f_locals["cut"],
            )
        )
        return result

    patch.setattr(paper.PaperRepository, "_fingerprint", staticmethod(fingerprint))
    patch.setattr(paper.PaperRepository, "_sync", sync)
    patch.setattr(PaperRiskRepository, "capture_source", capture)
    patch.setattr(paper, "_native_journal_source", source)
    yield results
    assert seeded
    assert changed


@pytest.mark.parametrize(
    "intervention",
    ["none", "foreign_before_fingerprint", "foreign_before_postsync", "own_rollback"],
)
def test_genuine_primary_new_source_reuses_only_its_own_full_and_matches_original_bytes(
    source_reuse_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, intervention: str
) -> None:
    with monkeypatch.context() as patch, _observe(patch, intervention) as results:
        asyncio.run(primary_cases._actual_primary_scenario(source_reuse_inputs, monkeypatch))
    assert results
    captures, reused, own_full, trusted, same_cut = results[0]
    assert (captures, reused) == ((1, True) if intervention == "none" else (2, False))
    if intervention == "foreign_before_fingerprint":
        # This is the biting race: post-sync trust and cut can both recover, while the
        # actual original own-FULL guard was FALSE. A trust-only cache mutant must fail.
        assert (own_full, trusted, same_cut) == (False, True, True)
    else:
        assert own_full
        assert trusted is (intervention == "none")
    assert all(captures == 1 and reused for captures, reused, *_rest in results[1:])
