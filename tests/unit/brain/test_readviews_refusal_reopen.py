"""Real FINAL refusal publication stays point-in-time correct after physical reopen.

Reuse the existing three-provider producer, protected STATUS fixture and its
synthetic public transport DATA. Every decision/refusal is emitted by the real
Runtime/DiscussionEngine; no decision is fabricated or frozen object changed.
This proves the journal/projection contract, not native custody or an order.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.brain.test_hb1_actual_producers import Q, world
from tests.unit.brain.test_hb1_final_fallback import MODEL, TREE, R, connect_grok, discuss
from tests.unit.config.support import HUMAN, row
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Reuse actual opt-in STATUS file custody.
from tests.unit.service.canary_status_fixture import MODEL as CODEX_MODEL
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection
from trader.config.brain_keys import MIN_GAP_KEYS, MODEL_KEYS, RAMP_KEYS
from trader_domain.brain_ensemble import OutcomeKind
from trader_domain.brain_records import (
    AiCallRecordV4,
    CheckStatus,
    DecisionRecordV3,
    EpisodeOpenedRecord,
    RecordKind,
)
from trader_domain.brain_specs import GROK_SPEC

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("terminal", ["known_refusal", "unknown_refusal"])
def test_actual_final_refusal_visibility_and_source_survive_physical_reopen(
    tmp_path: Path,
    owned_status_files: Path,
    terminal: Literal["known_refusal", "unknown_refusal"],
) -> None:
    async def run() -> None:
        rows = (
            *(
                row(MODEL_KEYS[R, group], json.dumps(MODEL), actor=HUMAN)
                for group in ("forecaster", "advisor")
            ),
            row(MODEL_KEYS[Q, "final"], json.dumps(CODEX_MODEL), actor=HUMAN),
            row(MIN_GAP_KEYS[R], "0", actor=HUMAN),
            row(RAMP_KEYS[R], "false", actor=HUMAN),
        )
        async with world(
            tmp_path,
            owned_status_files,
            mixed=True,
            extra_specs=(replace(GROK_SPEC, tree_sha256=TREE),),
            extra_rows=rows,
            initial_snapshots=False,
        ) as given:
            await connect_grok(given, owned_status_files)
            result, finals = await discuss(given, terminal)
            assert result.reason is None
            assert result.decision_hash is not None
            last = finals[-1]
            assert isinstance(last.record, AiCallRecordV4)
            assert last.record.check is CheckStatus.ABSTAIN
            assert (last.record.received.exchange_ms is None) is (terminal == "unknown_refusal")
            # Retire original owners before the real journal lock is released/reclaimed.
            await given.cycle.close()
            await given.runtime.close()
            entries = given.journal.replay()
            by_hash = {entry.record_hash: entry for entry in entries}
            decision = by_hash[result.decision_hash].record
            assert isinstance(decision, DecisionRecordV3)
            assert decision.outcome.kind is OutcomeKind.NO_DECISION
            assert decision.outcome.final is None
            assert decision.final_call_record_hash == last.record_hash
            assert decision.published.exchange_ms is not None
            opening = by_hash[decision.episode_opened_record_hash].record
            assert isinstance(opening, EpisodeOpenedRecord)
            cuts = (decision.published.exchange_ms, opening.deadline.deadline_exch_ms)
            assert cuts[0] <= cuts[1]
            before = tuple(entry.line() for entry in entries)
            expected = tuple(BrainReadProjection(entries).log_view(as_of_ms=cut) for cut in cuts)
            for view in expected:
                assert any(row.kind is RecordKind.DECISION for row in view.rows) is (
                    terminal == "known_refusal"
                )
            given.journal.close()
            with BrainJournal.open(
                tmp_path / "journal", given.clock, state_digest=provider_state_digest
            ) as reopened:
                restored = reopened.replay()
                assert tuple(entry.line() for entry in restored) == before
                tail = BrainReadProjection()
                for entry in restored:
                    tail.extend((entry,))
                rebuilt = BrainReadProjection(restored)
                for cut, original in zip(cuts, expected, strict=True):
                    assert tail.log_view(as_of_ms=cut) == rebuilt.log_view(as_of_ms=cut) == original
                facts = [
                    fact
                    for fact in tail.discussion_view().rows
                    if fact.episode_id == decision.episode_id
                ]
                assert len(facts) == 1
                assert facts[0].decision is not None
                assert facts[0].decision.source_record_hash == result.decision_hash
                assert facts[0].decision.outcome.kind is OutcomeKind.NO_DECISION
                assert facts[0].decision.outcome.final is None
                assert tuple(entry.line() for entry in reopened.replay()) == before

    asyncio.run(run())
