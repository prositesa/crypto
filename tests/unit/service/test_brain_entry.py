"""Entry-source agreement and the actual consumer's asynchronous preparation.

Financial rows below are declared unit DATA, not native receipts. The consumer
controls borrow an original produced FINAL and keep every actual execution port
absent; they neither mint an accepted decision nor prove a PAPER order.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.support import make_intent
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing original STATUS fixture.
from tests.unit.service.test_brain_orders import original_decision
from trader.agent.brain.decision_evidence import OriginalDecisionEvidenceReader
from trader.agent.brain.expectancy import expectancy_of
from trader.agent.brain.used_weights import OriginalUsedWeightsProducer
from trader.store.runtime import ConfigurationGeneration, ExecutionStoreRuntime
from trader.sys.service.brain_entry import (
    EntryExpectancy,
    NativeBrainEntryPreparer,
    _expectancy_matches,
)
from trader.sys.service.brain_orders import BrainIntentPreparationHeld, BrainOrderConsumer
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.brain_entry_terms import PreparedBrainEntry
from trader_domain.brain_expectancy import (
    ExpectancyCohortV1,
    NetProfitOutcomeV1,
    NetProfitTargetV1,
    OutcomeBasis,
    OutcomeStatus,
    VoidPolicy,
)
from trader_domain.brain_records import DecisionRecordV3

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_outputs import DecisionV2
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import JournalEntry


@dataclass(frozen=True, slots=True)
class _Rows:
    value: EntryExpectancy
    generation: ConfigurationGeneration


def _rows(*, pending: bool = False) -> _Rows:
    target = NetProfitTargetV1(
        protocol_ref="unit:original-net-profit-protocol",
        entry_policy_ref="unit:original-entry",
        fill_policy_ref="unit:original-fill",
        exit_policy_ref="unit:original-exit",
        cost_policy_ref="unit:original-cost",
        conversion_policy_ref="unit:original-conversion",
        horizon_ns=3_600_000_000_000,
        currency="USDT",
        basis=OutcomeBasis.BACKTEST,
        not_filled_policy="NET_CASHFLOW_PER_DECLARED_RISK",
        void_policy=VoidPolicy.HOLD,
    )
    cohort = ExpectancyCohortV1(
        cohort_ref="unit:original-cohort",
        target_sha256=target.content_sha256(),
        source_scope_ref="unit:original-native-scope",
        case_refs=("unit:filled-case", "unit:not-filled-case"),
    )
    outcomes = (
        NetProfitOutcomeV1(
            case_ref=cohort.case_refs[0],
            target_sha256=target.content_sha256(),
            source_scope_ref=cohort.source_scope_ref,
            source_ref="unit:original-filled-cash",
            status=OutcomeStatus.FILLED,
            basis=target.basis,
            currency=target.currency,
            net_pnl=Decimal(3),
            initial_risk=Decimal(10),
            component_refs=("unit:original-fill-fees-funding-fx",),
            missing_facts=(),
        ),
        NetProfitOutcomeV1(
            case_ref=cohort.case_refs[1],
            target_sha256=target.content_sha256(),
            source_scope_ref=cohort.source_scope_ref,
            source_ref="unit:original-not-filled-cash",
            status=OutcomeStatus.PENDING if pending else OutcomeStatus.NOT_FILLED,
            basis=target.basis,
            currency=target.currency,
            net_pnl=Decimal(-1),
            initial_risk=Decimal(10),
            component_refs=("unit:original-native-cancellation-cost",),
            missing_facts=(),
        ),
    )
    generation = ConfigurationGeneration(
        lifetime=object(), data_version=0, schema_version=1, schema_epoch=0, config_epoch=0
    )
    value = EntryExpectancy(
        estimate=expectancy_of(target, cohort, outcomes),
        target=target,
        cohort=cohort,
        expected_value_r=Decimal("0.1"),
        configuration_generation=generation,
        settings_sha256="a" * 64,
        source_refs=(target.protocol_ref, cohort.cohort_ref, cohort.source_scope_ref),
    )
    return _Rows(value, generation)


def test_original_cohort_exact_threshold_and_basis_are_retained() -> None:
    rows = _rows()
    value = rows.value
    assert value.estimate.not_filled_count == 1
    assert value.estimate.source_refs == (
        "unit:original-filled-cash",
        "unit:original-not-filled-cash",
    )
    assert value.target.basis is OutcomeBasis.BACKTEST
    assert _expectancy_matches(value, rows.generation, "a" * 64, Decimal("0.1"))
    assert not _expectancy_matches(value, rows.generation, "a" * 64, Decimal("0.1001"))
    # Entry qualification never changes an estimated basis into executed PAPER.
    assert value.target.basis is OutcomeBasis.BACKTEST


def test_unresolved_original_case_cannot_become_entry_expectancy() -> None:
    rows = _rows(pending=True)
    assert rows.value.estimate.reason == "EXPECTANCY_OUTCOME_UNRESOLVED"
    assert rows.value.estimate.expected_r is None
    assert rows.value.estimate.case_count == 2
    assert not _expectancy_matches(rows.value, rows.generation, "a" * 64, Decimal(0))


def test_async_preparation_is_awaited_without_execution(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with original_decision(tmp_path, owned_status_files) as (
            given,
            original_consumer,
            _book,
            entry,
        ):
            entered, release = asyncio.Event(), asyncio.Event()
            observed: list[tuple[DecisionV2, JournalEntry, JournalEntry, EvidencePack]] = []

            async def prepare(
                answer: DecisionV2, decision: JournalEntry, final: JournalEntry, pack: EvidencePack
            ) -> BrainIntentPreparationHeld:
                observed.append((answer, decision, final, pack))
                entered.set()
                await release.wait()
                return BrainIntentPreparationHeld("BRAIN_CORE_NET_EV_UNAVAILABLE")

            consumer = BrainOrderConsumer(
                given.journal,
                given.clock,
                authorities=original_consumer._authority_owner,
                load_pack=given.store.get,
                prepare=prepare,
            )
            before = given.journal.replay()
            task = asyncio.create_task(consumer.advance())
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await entered.wait()
                assert not task.done()
                consumer.close()
                release.set()
                (attempt,) = await task
                assert len(observed) == 1
                assert observed[0][1] == entry
                assert attempt.reason == "BRAIN_CORE_NET_EV_UNAVAILABLE"
                assert attempt.intent is None
                assert attempt.submission is None
                assert given.journal.replay() == before
                assert all(channel.sent.empty() for channel in given.channels.values())
            finally:
                release.set()
                consumer.close()
                await task

    asyncio.run(run())


@pytest.mark.parametrize("with_bundle", [True, False])
def test_original_native_entry_horizon_is_retained_before_missing_financial_handoff(
    tmp_path: Path, owned_status_files: Path, with_bundle: bool
) -> None:
    async def run() -> None:
        async with original_decision(tmp_path, owned_status_files) as (
            given,
            original_consumer,
            book,
            entry,
        ):
            assert isinstance(entry.record, DecisionRecordV3)
            accepted = book.accepted_entry(entry.record.decision_id)
            assert accepted is not None
            answer, decision, final = accepted
            producer = given.runtime._invocations
            assert producer is not None
            captured = producer.capture_completion_clock()
            assert captured is not None
            store = ExecutionStoreRuntime(
                given.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )
            bootstrap = ProductionExecutionBootstrap(given.files._base, store)

            class MissingExpectancy:
                async def for_entry(
                    self,
                    _answer: DecisionV2,
                    _decision: JournalEntry,
                    _final: JournalEntry,
                    _pack: EvidencePack,
                ) -> EntryExpectancy | None:
                    raise AssertionError("this control never qualifies an expectancy source")

            preparer = NativeBrainEntryPreparer(
                bootstrap,
                given.runtime,
                given.files,
                original_consumer._authority_owner,
                MissingExpectancy(),
            )
            authority = book.registered_authorities()[entry.record.decision_id]
            timing = preparer._terms(
                answer, decision, final, given.files._base, authority, captured
            )
            assert timing is not None
            terms, created = timing
            assert terms.entry_expires_mono_ns is not None
            assert terms.dispatch_deadline_mono_ns <= terms.entry_expires_mono_ns
            assert (terms.boot_id, terms.time_namespace) == captured[1:]
            intent = make_intent(
                book="PAPER",
                origin="AI",
                decision_id=terms.decision_id,
                trigger_ref=terms.decision_id,
                authority_ref=terms.decision_id,
                authority_kind="PLAN",
                reference_symbol=answer.symbol,
                created_utc_ns=created,
            )
            bundle = None
            if with_bundle:
                captured_weights = OriginalUsedWeightsProducer(
                    OriginalDecisionEvidenceReader(given.journal, given.store.get)
                ).capture(decision.record_hash, decision_id=entry.record.decision_id)
                bundle = captured_weights.bundle
                assert bundle is not None
            prepared = PreparedBrainEntry(intent, terms.dispatch_deadline_mono_ns, terms, bundle)

            async def prepare(
                _answer: DecisionV2,
                _decision: JournalEntry,
                _final: JournalEntry,
                _pack: EvidencePack,
            ) -> PreparedBrainEntry:
                return prepared

            consumer = BrainOrderConsumer(
                given.journal,
                given.clock,
                authorities=original_consumer._authority_owner,
                load_pack=given.store.get,
                bootstrap=bootstrap,
                prepare=prepare,
            )
            before = given.journal.replay()
            try:
                (attempt,) = await consumer.advance()
                assert attempt.reason == "BRAIN_ENTRY_HORIZON_FORWARDING_UNAVAILABLE"
                assert attempt.entry_terms is terms
                assert attempt.used_weights is bundle
                assert attempt.intent is intent
                assert attempt.submission is None
                assert attempt.risk_reference is None
                assert bootstrap.paper_service_for_admin() is None
                assert given.journal.replay() == before
                assert all(channel.sent.empty() for channel in given.channels.values())
            finally:
                consumer.close()
                await bootstrap.quiesce_tool_books()

    asyncio.run(run())
