"""Genuine original native producer reaches the actual preparer's financial HOLD."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Original STATUS fixture.
from tests.unit.service.test_brain_orders import original_decision
from trader.agent.brain.decision_evidence import OriginalDecisionEvidenceReader
from trader.agent.brain.used_weights import OriginalUsedWeightsProducer
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.brain_entry import EntryExpectancy, NativeBrainEntryPreparer
from trader.sys.service.brain_orders import BrainOrderConsumer
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.brain_records import DecisionRecordV3

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.decision_evidence import OriginalDecisionEvidence
    from trader_domain.brain_outputs import DecisionV2
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import JournalEntry


@pytest.mark.parametrize("with_producer", [True, False])
def test_actual_preparer_keeps_original_bundle_at_real_financial_owner_hold(
    tmp_path: Path, owned_status_files: Path, with_producer: bool
) -> None:
    async def run() -> None:
        async with original_decision(tmp_path, owned_status_files) as (
            given,
            old_consumer,
            book,
            entry,
        ):
            assert isinstance(entry.record, DecisionRecordV3)
            accepted = book.accepted_entry(entry.record.decision_id)
            assert accepted is not None
            _answer, _decision, _final = accepted
            requests: list[str] = []

            class CountingReader(OriginalDecisionEvidenceReader):
                def get(
                    self, digest: str, *, decision_id: str | None = None
                ) -> OriginalDecisionEvidence | None:
                    requests.append(digest)
                    return super().get(digest, decision_id=decision_id)

            class NeverExpectancy:
                async def for_entry(
                    self,
                    _answer: DecisionV2,
                    _decision: JournalEntry,
                    _final: JournalEntry,
                    _pack: EvidencePack,
                ) -> EntryExpectancy | None:
                    raise AssertionError("no financial owner/expectancy is created by this test")

            reader = CountingReader(given.journal, given.store.get)
            producer = OriginalUsedWeightsProducer(reader) if with_producer else None
            store = ExecutionStoreRuntime(
                given.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )
            bootstrap = ProductionExecutionBootstrap(given.files._base, store)
            preparer = NativeBrainEntryPreparer(
                bootstrap,
                given.runtime,
                given.files,
                old_consumer._authority_owner,
                NeverExpectancy(),
                used_weights=producer,
            )
            consumer = BrainOrderConsumer(
                given.journal,
                given.clock,
                authorities=old_consumer._authority_owner,
                load_pack=given.store.get,
                bootstrap=bootstrap,
                prepare=preparer,
                original_evidence=reader,
            )
            before = given.journal.replay()
            try:
                (attempt,) = await consumer.advance()
                assert attempt.intent is None
                assert attempt.submission is None
                assert attempt.risk_reference is None
                assert bootstrap.paper_service_for_admin() is None
                if with_producer:
                    assert requests == [entry.record_hash]
                    assert attempt.reason == "BRAIN_NATIVE_ENTRY_OWNER_UNAVAILABLE"
                    bundle = attempt.used_weights
                    assert bundle is not None
                    assert bundle.decision.record_hash == entry.record_hash
                    assert bundle.final_call.record_hash == accepted[2].record_hash
                    assert {row.horizon_s for row in bundle.horizons} == {3600, 14400}
                    assert all(row.invocation.record_hash for row in bundle.roles)
                else:
                    assert requests == []
                    assert attempt.reason == "BRAIN_ENTRY_USED_WEIGHTS_SOURCE_UNAVAILABLE"
                    assert attempt.used_weights is None
                assert given.journal.replay() == before
                assert all(channel.sent.empty() for channel in given.channels.values())
            finally:
                consumer.close()
                await bootstrap.quiesce_tool_books()

    asyncio.run(run())
