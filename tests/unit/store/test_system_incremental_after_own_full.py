"""INCREMENTAL-AFTER-OWN-FULL-20261122 for the native PAPER SYSTEM publication.

Measured DIAG-SYSPUB-cf49d1d2-B (x86, 3 setting tests): the SYSTEM Writer job spent 11-15 ms
in its pre-sync, 39-51 ms on machine/source, 58-70 ms preparing and 220-649 ms in its FULL,
then 5283-6002 ms in the post-commit sync and source capture, because it dropped the trust
before that sync and so replayed the whole history; the job overran its ~5.9 s budget
(TimeoutError in retained_job.collect, then PAPER_RUNTIME_LIFETIME_CHANGED). Like the JOURNAL
and native work publishes, the SYSTEM publish now extends the verified prefix only after this
same original Writer's own FULL (same Writer, the trust captured after the pre-sync still
installed, the pre-FULL fingerprint, data_version unchanged), so the sync verifies only the new
rows. RED if the extension disappears, loses one of those conditions, or moves after the sync.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
import sqlite3
import sys
import textwrap
from contextlib import closing, contextmanager
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.store.test_native_configuration import _seed_data
from trader.config.keys import EXEC_GATE_READ_TIMEOUT_MS, EXEC_GATE_WRITE_TIMEOUT_MS
from trader.config.rows import ConfigRow as OriginalConfigRow
from trader.config.settings import build_settings
from trader.execution.settings_writes import SettingsVerdict
from trader.store.repos import paper
from trader.store.repos.configuration import NativeConfigurationRepository
from trader.store.repos.events import Outbox
from trader.store.repos.paper_risk import PaperRiskRepository
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_ids import DispatchKey, DispatchPurpose

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialCase, InitialInputs
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_risk import PaperRiskPublication
    from trader.store.writer_thread import WriterThread
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.risk_inputs import NativePaperSourceV2
    from trader_domain.venue_models import VenueScope

initial_inputs = system_cases.initial_inputs
__all__ = ["initial_inputs"]

EXTENSION = "self._trust = _Trust(weakref.ref(writer), after)"
CONDITIONS = (
    "still_trusted",
    "trusted is not None",
    "trusted.writer() is writer",
    "trusted.fingerprint == before",
    "after[1] == before[1]",
)


def _system_publish() -> ast.FunctionDef:
    source = textwrap.dedent(inspect.getsource(paper.PaperRepository._publish_native_system))
    outer = ast.parse(source).body[0]
    return next(
        node
        for node in ast.walk(outer)
        if isinstance(node, ast.FunctionDef) and node.name == "publish"
    )


def _guard_of_extension(publish: ast.FunctionDef) -> ast.If:
    guards = [
        node
        for node in ast.walk(publish)
        if isinstance(node, ast.If)
        and any(ast.unparse(statement) == EXTENSION for statement in node.body)
    ]
    assert len(guards) == 1
    return guards[0]


def test_the_system_publish_extends_its_verified_prefix_only_after_its_own_full() -> None:
    test = ast.unparse(_guard_of_extension(_system_publish()).test)
    for condition in CONDITIONS:
        assert condition in test


def test_the_extension_follows_the_full_and_precedes_the_post_commit_sync() -> None:
    text = ast.unparse(_system_publish())
    captured = text.index("trusted = self._trust")
    full = text.index("with writer.transaction():")
    still = text.index("still_trusted = self._trust is trusted")
    extension = text.index(EXTENSION)
    post_sync = text.index("self._sync(writer, self._financial_scopes)", extension)
    assert captured < full < still < extension < post_sync
    assert text.count(EXTENSION) == 1


@pytest.fixture
def source_reuse_inputs(initial_inputs: InitialInputs) -> InitialInputs:
    """Registered functional gate waits only for the new source/rollback controls."""
    rig, streams, settings, store = initial_inputs
    captured = NativeConfigurationRepository(store.core_writer).capture()
    assert captured is not None
    originals = tuple(
        OriginalConfigRow.model_validate_json(raw, strict=True) for raw in captured.rows
    )
    keys = (EXEC_GATE_READ_TIMEOUT_MS, EXEC_GATE_WRITE_TIMEOUT_MS)
    documents = tuple(
        row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS), version=settings.version_of(key) + 1)
        for key in keys
    )
    functional = build_settings(settings.bootstrap, (*originals, *documents))

    def seed(_owner: WriterThread, writer: WriterConnection) -> None:
        for document in documents:
            _seed_data(writer, document, rig.clock)

    store.startup_call(seed)
    assert all(functional.get(key) == FUNCTIONAL_JOURNAL_WAIT_MS for key in keys)
    return rig, streams, functional, store


class _SourceReuseRollbackError(Exception):
    """Force the actual owned Writer transaction to complete its original rollback."""


def _system_publish_code() -> CodeType:
    outer = paper.PaperRepository._publish_native_system.__code__
    nested = tuple(
        value
        for value in outer.co_consts
        if isinstance(value, type(outer)) and value.co_name == "publish"
    )
    assert len(nested) == 1
    return nested[0]


def _rollback_source_cursor(writer: WriterConnection) -> None:
    with writer.transaction():
        updated = writer.execute(
            "UPDATE event_cursor SET revision=revision+1 WHERE consumer=?",
            ("system-source-reuse-control",),
        )
        assert updated.rowcount == 1
        raise _SourceReuseRollbackError


def _intervene_source_cursor(
    repository: paper.PaperRepository, writer: WriterConnection, intervention: str
) -> None:
    assert not writer.transaction_active
    before = repository._fingerprint(writer)
    assert repository._trusted(writer, before)
    cursor_before = writer.query(
        "SELECT revision FROM event_cursor WHERE consumer=?", ("system-source-reuse-control",)
    )
    assert len(cursor_before) == 1
    assert type(cursor_before[0][0]) is int
    assert cursor_before[0][0] >= 1
    if intervention == "foreign_commit":
        with closing(sqlite3.connect(writer.settings.path, autocommit=True)) as foreign:
            updated = foreign.execute(
                "UPDATE event_cursor SET revision=revision+1 WHERE consumer=?",
                ("system-source-reuse-control",),
            )
            assert updated.rowcount == 1
        after = repository._fingerprint(writer)
        assert after[0] == before[0]
        assert after[1] != before[1]
        assert writer.query(
            "SELECT revision FROM event_cursor WHERE consumer=?", ("system-source-reuse-control",)
        ) == [(cursor_before[0][0] + 1,)]
    elif intervention == "own_rollback":
        with pytest.raises(_SourceReuseRollbackError):
            _rollback_source_cursor(writer)
        assert not writer.transaction_active
        after = repository._fingerprint(writer)
        assert after[0] > before[0]
        assert after[1] == before[1]
        assert (
            writer.query(
                "SELECT revision FROM event_cursor WHERE consumer=?",
                ("system-source-reuse-control",),
            )
            == cursor_before
        )
    else:
        assert intervention == "none"


@contextmanager
def _observe_system_source_reuse(
    case: InitialCase,
    patch: pytest.MonkeyPatch,
    intervention: str,
) -> Iterator[tuple[dict[str, int], list[tuple[str, bool]]]]:
    """Use the genuine SYSTEM FULL and valid cursor writes, without changing financial DATA."""
    original_sync = paper.PaperRepository._sync
    original_capture = PaperRiskRepository.capture_source
    original_source = paper._native_journal_source
    publish_code = _system_publish_code()
    captures: dict[str, int] = {}
    results: list[tuple[str, bool]] = []
    changed = False

    def sync(
        repository: paper.PaperRepository,
        writer: WriterConnection,
        scopes: Iterable[VenueScope],
    ) -> None:
        nonlocal changed
        caller = sys._getframe(1)
        if caller.f_code is publish_code and "post_source" in caller.f_locals and not changed:
            changed = True
            assert repository is case.paper
            _intervene_source_cursor(repository, writer, intervention)
        original_sync(repository, writer, scopes)

    def capture(
        journal: PaperRiskRepository, writer: WriterConnection, cut: PaperFinancialCut
    ) -> NativePaperSourceV2:
        frame = sys._getframe(1)
        # Only the actual SYSTEM body; the explicit byte oracle below is unwrapped.
        while frame.f_code is not publish_code and frame.f_back is not None:
            frame = frame.f_back
        if frame.f_code is publish_code:
            captured = frame.f_locals["captured"]
            phase = captured.phase.value
            captures[phase] = captures.get(phase, 0) + 1
        return original_capture(journal, writer, cut)

    def source(
        repository: paper.PaperRepository,
        journal: PaperRiskRepository,
        writer: WriterConnection,
        cut: PaperFinancialCut,
        *,
        system_source: tuple[NativePaperSourceV2, PaperRiskPublication, str] | None = None,
    ) -> NativePaperSourceV2:
        caller = sys._getframe(1)
        result = original_source(repository, journal, writer, cut, system_source=system_source)
        if caller.f_code is not publish_code:
            return result
        prior = cast("NativePaperSourceV2", caller.f_locals["source"])
        expected = original_capture(journal, writer, cut)
        assert canonical_bytes(result.model_dump()) == canonical_bytes(expected.model_dump())
        publication_id = caller.f_locals["publication_id"]
        assert result.risk_publication_id == publication_id
        reused = system_source is not None
        if reused:
            assert result is not prior
            assert result.economic_source is prior.economic_source
            assert result.risk_ledger_json is prior.risk_ledger_json
            assert result.reservation_ledger is prior.reservation_ledger
            assert result._ledger is prior._ledger
        else:
            assert result.economic_source is not prior.economic_source
        results.append((caller.f_locals["captured"].phase.value, reused))
        return result

    patch.setattr(paper.PaperRepository, "_sync", sync)
    patch.setattr(PaperRiskRepository, "capture_source", capture)
    patch.setattr(paper, "_native_journal_source", source)
    yield captures, results
    assert changed


@pytest.mark.parametrize("intervention", ["none", "foreign_commit", "own_rollback"])
def test_genuine_system_source_reuses_only_its_unchanged_full_and_matches_original_bytes(
    source_reuse_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    intervention: str,
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(source_reuse_inputs, monkeypatch) as active,
            system_cases._actual_setting_chain(
                active, source_reuse_inputs, observe_market=True
            ) as actual,
        ):
            case = active.case
            original = actual.original
            assert actual.engine._timing.gate_write_timeout_ms == FUNCTIONAL_JOURNAL_WAIT_MS
            deadline = (
                case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            )
            async with system_cases._live_setting_peer(actual):
                intake = await original.intake.evaluate(
                    original.intent,
                    actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
                )
                assert intake.answer is not None
                assert intake.answer.approval is not None
                intake.answer.approval.verify()
                assert await asyncio.to_thread(
                    Outbox(case.paper.owner).acknowledge,
                    "system-source-reuse-control",
                    through=1,
                    expected_revision=None,
                ) == (1, 1)
                with (
                    monkeypatch.context() as patch,
                    _observe_system_source_reuse(case, patch, intervention) as observed,
                ):
                    outcome = await actual.coordinator.prepare(
                        original.intent, deadline_ns=deadline
                    )
            assert outcome.verdict is SettingsVerdict.READY
            assert outcome.leverage is not None
            captures, results = observed
            assert [phase for phase, _reused in results] == ["TX1", "TX2", "SETTING_OUTCOME"]
            assert results == [
                ("TX1", intervention == "none"),
                ("TX2", True),
                ("SETTING_OUTCOME", True),
            ]
            assert captures == {
                "TX1": 1 if intervention == "none" else 2,
                "TX2": 1,
                "SETTING_OUTCOME": 1,
            }
            events = await actor_cases._actual_paper_risk_events(active)
            key = DispatchKey(original.intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
            system_cases._assert_actual_setting_history(events, key, outcome.leverage)
            assert not case.owner._works
            assert not case.paper._native_commits

    asyncio.run(scenario())
