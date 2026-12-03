"""Recovered Risk DATA survives actual FULL publication and a new Store owner.

LIVE account rows are explicit fixture facts; no venue write is composed here.
The tests prove retained audit/deadline bytes, not native source or send authority.
"""

import asyncio
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_reservations_handoff import clock_config, handoff_rig
from tests.unit.risk.test_recovered_management import make_packet, make_request
from trader.risk.durable_state import (
    FinancialHead,
    NativeFinancialState,
    decode_state,
    decode_step,
    encode_step,
    prepare_step,
)
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.memory_store import AdmissionStamp, EvaluationRequest, InvalidCommit
from trader.risk.recovered_management import RecoveredRiskPacket
from trader.store import core_database_settings
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.recovered_management import RecoveredManagementRequest
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_verdict import VerdictDecision


@dataclass
class Source:
    calls: int = 0

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        del intent, expected
        raise AssertionError("recovered evaluation must not read an entry graph")

    async def collect_recovered(
        self, request: RecoveredManagementRequest, expected: AdmissionStamp
    ) -> RecoveredRiskPacket:
        self.calls += 1
        return make_packet(request, expected=expected)


def _encoded(state: NativeFinancialState) -> bytes:
    return canonical_bytes(loads_strict(TypeAdapter(NativeFinancialState).dump_json(state)))


@pytest.mark.parametrize("horizon", [True, False])
def test_actual_full_restart_keeps_original_horizon_and_ordinary_request_bytes(
    tmp_path: Path, horizon: bool
) -> None:
    with handoff_rig(tmp_path) as current:
        repository = current.durable.repository
        ordinary = current.world.intents[0]
        asyncio.run(current.engine.evaluate(ordinary))
        old = repository.lookup(EvaluationRequest(ordinary))
        assert old is not None
        assert old.request_content == canonical_bytes(plain_object(ordinary))

        request = make_request(book=RiskBook.LIVE, horizon=horizon)
        source = Source()
        answer = asyncio.run(RiskEngine(repository, source).evaluate_recovered(request))
        assert source.calls == 1
        assert answer.verdict.decision is (
            VerdictDecision.APPROVED if horizon else VerdictDecision.REJECTED
        )
        receipt = repository.lookup(EvaluationRequest(request))
        assert receipt is not None
        assert receipt.request.intent == request
        assert receipt.context is None
        assert receipt.cash is None
        assert receipt.ledger_after == old.ledger_after
        stored = RiskPublicationRepository(current.runtime.journal.owner).load()
        assert stored is not None
        data = repository.financial_snapshot()
        digest = repository.financial_digest()
        assert stored.snapshot == data
        assert stored.sha256 == digest

        current.runtime.close()
        later = ExecutionStoreRuntime(
            ManualClock(current.world.inputs.now_utc_ns),
            journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        try:
            later.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
                wait_for_dead_holder=True,
            )
            restored = DurableRiskPublication(
                later.journal.owner,
                states=(current.world.state,),
                ledgers=(empty_ledger(RiskBook.LIVE),),
                clock_config=clock_config(current.world),
            ).repository
            assert restored.financial_snapshot() == data
            assert restored.financial_digest() == digest
            assert restored.lookup(EvaluationRequest(ordinary)) == old
            assert restored.lookup(EvaluationRequest(request)) == receipt
            retry_source = Source()
            retried = asyncio.run(RiskEngine(restored, retry_source).evaluate_recovered(request))
            assert retried == answer
            assert retry_source.calls == 0
            retained = restored.lookup(EvaluationRequest(request))
            assert retained is not None
            assert type(retained.request.intent) is RecoveredManagementRequest
            assert retained.request.intent.horizon == request.horizon
        finally:
            later.close()


def test_restore_binds_the_original_mono_horizon_to_its_actual_risk_record(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as current:
        request = make_request(book=RiskBook.LIVE)
        repository = current.durable.repository
        asyncio.run(RiskEngine(repository, Source()).evaluate_recovered(request))
        state = decode_state(repository.financial_snapshot())
        key, receipt = state.receipts[-1]
        assert request.horizon is not None
        shortened = request.horizon.model_copy(
            update={"deadline_mono_ns": request.horizon.deadline_mono_ns - 1}
        )
        changed = request.model_copy(update={"horizon": shortened})
        rewritten = replace(
            receipt,
            request=EvaluationRequest(changed),
            request_content=canonical_bytes(plain_object(changed)),
        )
        candidate = replace(state, receipts=(*state.receipts[:-1], (key, rewritten)))
        with pytest.raises(InvalidCommit, match="record differs from request or answer"):
            decode_state(_encoded(candidate))
        # The accepted snapshot and its original horizon stay available after refusal.
        assert decode_state(repository.financial_snapshot()) == state


@pytest.mark.parametrize("mutation", ["state", "ledger"])
def test_recovered_publication_step_cannot_smuggle_a_state_or_h1_change(
    tmp_path: Path, mutation: str
) -> None:
    with handoff_rig(tmp_path) as current:
        repository = current.durable.repository
        before = repository._capture_root()
        parent = repository.financial_digest()
        initial = decode_state(repository.financial_snapshot())
        request = make_request(book=RiskBook.LIVE)
        asyncio.run(RiskEngine(repository, Source()).evaluate_recovered(request))
        after = repository._capture_root()
        step = decode_step(encode_step(before, after, parent))
        base = FinancialHead(initial, parent).base()
        if mutation == "state":
            changed = base.states[0].model_copy(
                update={"last_observed_ns": base.states[0].last_observed_ns + 1}
            )
            candidate = replace(step, states=(changed, *base.states[1:]))
        else:
            candidate = replace(step, ledger_revision=base.ledger.revision + 1)
        with pytest.raises(InvalidCommit, match="changes only its decision audit"):
            prepare_step(base, candidate)
