"""The AI-health producer over a real BrainJournal (AI-HEALTH-PRODUCER-20261121, quorum one).

The producer folds actual native records of an actual journal. Two cases drive the REAL
BrainRuntime (canary, DECISION answers) and read the journal it wrote; the others append the
same native record kinds directly to isolate one rule each. The risk cases feed the produced
facts into the real G07 evaluation: every risk-increasing order (the MANUAL entry included)
needs a healthy brain, while a reduce-only close never reads the AI facts.
"""

import asyncio
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_runtime as runner
from tests.unit.brain.pack_builders import ACCOUNT, CYCLE
from tests.unit.config.support import valid_bootstrap
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.gate_support import approved_case
from tests.unit.risk.input_support import make_position
from tests.unit.risk.support import TRADE_ID, make_intent
from tests.unit.service import brain_status_fixture as status_data
from trader.agent.brain.health import BrainJournalHealth
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, CallReceipt
from trader.config.settings import build_settings
from trader.sys.service.app import ai_health_producer
from trader.sys.service.brain import BrainService
from trader.sys.service.server import BrainServer
from trader_domain.ai_health import AiHealthFacts, UnknownAiHealth
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    BrainAdminRecord,
    CheckStatus,
    DisabledReason,
    ProviderBookState,
    ProviderStateRecord,
    SwitchReason,
)
from trader_domain.brain_wire import (
    NTC_MALFORMED_AI_RESPONSE,
    BrainCallRequest,
    BrainReason,
    CallOutcome,
)
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_verdict import VerdictDecision

P, CODEX, LOCAL = ProviderId.CLAUDE_CLI, ProviderId.CODEX_CLI, ProviderId.OLLAMA
B, C, D = (f"acc_01JABCDEFGHJKMNPQRSTVWXYZ{last}" for last in "123")
HOLD_NS = 300 * NS_PER_S
MAX_AGE_NS = 90_000 * NS_PER_S
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
HEALTHY = AiHealthFacts(ai_available=True, malformed_ai_response=False)
NONE_HEALTHY = AiHealthFacts(ai_available=False, malformed_ai_response=False)
MALFORMED = AiHealthFacts(ai_available=False, malformed_ai_response=True)
UNKNOWN = AiHealthFacts(ai_available=None, malformed_ai_response=None)
AI_CODES = {RiskCode("NTC.AI_UNAVAILABLE"), RiskCode("NTC.MALFORMED_AI_RESPONSE")}  # GL 2.12


class Brains:
    """Native records of several brains on one actual journal (previous states kept exact)."""

    def __init__(self, journal: BrainJournal, clock: ManualClock) -> None:
        self.journal, self.clock = journal, clock
        self._last: dict[tuple[ProviderId, str], ProviderBookState] = {}

    def activate(self, provider: ProviderId, account: str) -> None:
        self.journal.append(
            BrainAdminRecord(
                at_utc_ns=self.clock.now_utc_ns(),
                verb=AdminVerb.ACCOUNT_ACTIVATE,
                actor="HUMAN",
                device_id="synthetic-device",
                provider_id=provider,
                account_id=account,
                before_sha256="a" * 64,
                after_sha256="b" * 64,
                terms_status=None,
                switch_reason=SwitchReason.OTHER,
                code_chars=None,
            )
        )

    def state(
        self,
        provider: ProviderId,
        account: str,
        state: ProviderBookState,
        *,
        until: int | None = None,
        disabled: DisabledReason | None = None,
    ) -> None:
        key = (provider, account)
        self.journal.append(
            ProviderStateRecord(
                at_utc_ns=self.clock.now_utc_ns(),
                provider_id=provider,
                account_id=account,
                previous=self._last.get(key),
                state=state,
                until_utc_ns=until,
                disabled_reason=disabled,
                cause=None,
                consecutive_faults=0,
            )
        )
        self._last[key] = state

    def ready(self, provider: ProviderId, account: str) -> None:
        """Activation, CHECKING, then the OK transition a good canary echo records."""
        self.activate(provider, account)
        self.state(provider, account, ProviderBookState.CHECKING)
        self.state(provider, account, ProviderBookState.OK)

    def answer(
        self,
        provider: ProviderId,
        account: str,
        *,
        check: CheckStatus = CheckStatus.PARSED,
        check_reason: BrainReason | None = None,
        **result: object,
    ) -> None:
        now = self.clock.now_utc_ns()
        request = request_id_of(CYCLE, Role.FORECASTER, provider, 0)
        native = old.call_result(
            request_id=request,
            provider_id=provider,
            account_id=account,
            started_utc_ns=now - 5 * NS_PER_S,
            received_utc_ns=now - NS_PER_S,
            **result,
        )
        self.journal.append(
            old.ai_call(
                at_utc_ns=now,
                request_id=request,
                deadline_utc_ns=now + 100 * NS_PER_S,
                result=native,
                check=check,
                check_reason=check_reason,
            )
        )


def _journal(tmp_path: Path, clock: ManualClock) -> BrainJournal:
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    return BrainJournal.open(directory, clock, state_digest=provider_state_digest)


def _producer(journal: BrainJournal, clock: ManualClock) -> BrainJournalHealth:
    return BrainJournalHealth(
        journal, clock, evidence_max_age_ns=MAX_AGE_NS, recover_hold_ns=HOLD_NS
    )


def _with_facts(facts: AiHealthFacts) -> tuple[VerdictDecision, set[RiskCode]]:
    """The real evaluation of the MANUAL entry case with these two produced facts."""
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    operating = inputs.operating.model_copy(
        update={
            "ai_available": facts.ai_available,
            "malformed_ai_response": facts.malformed_ai_response,
        }
    )
    inputs = inputs.model_copy(update={"operating": operating})
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    return answer.verdict.decision, set(answer.verdict.reason_codes)


def _close_with_facts(facts: AiHealthFacts) -> tuple[VerdictDecision, tuple[RiskCode, ...]]:
    """The real evaluation of a reduce-only CLOSE of a held position with these facts."""
    _intent, inputs, _limits, state, _derived, _policy = entry_case()
    operating = inputs.operating.model_copy(
        update={
            "ai_available": facts.ai_available,
            "malformed_ai_response": facts.malformed_ai_response,
        }
    )
    account = inputs.accounts[0].model_copy(update={"positions": (make_position(),)})
    inputs = inputs.model_copy(update={"accounts": (account,), "operating": operating})
    close = make_intent(
        action="CLOSE",
        trade_ref=TRADE_ID,
        sizing=None,
        leverage_request=None,
        margin_type_pref=None,
        invalidation_price=None,
        protection=None,
        timeframe=None,
    )
    answer = evaluate(close, inputs, None, state, None, None)
    return answer.verdict.decision, answer.verdict.reason_codes


# --- the real BrainRuntime writes the evidence ---------------------------------------------------


def test_p1_real_canary_counts_after_the_recover_hold_and_opens_the_ai_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = status_data.provision_owned_status_files(tmp_path, monkeypatch)

    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        with _journal(tmp_path, clock) as journal:
            runtime = runner.owner(journal, clock)
            health = _producer(journal, clock)
            async with status_data.owned_runtime(runtime, root, tmp_path) as owner_data:
                channel = runner.Channel(journal)
                connected = await owner_data.connect(channel)
                assert health.facts() == NONE_HEALTHY  # Activated, no measured evidence yet.
                await runtime.start()
                canary = connected.probe(clock)
                accepted = runtime.submit(canary)
                await asyncio.wait_for(channel.sent.get(), WAIT_S)
                runtime.receive(connected.session, connected.answer(clock, canary))
                await accepted
                state = runtime.book.state_record(P, connected.account)
                assert state is not None
                assert state.state is ProviderBookState.OK
                assert health.facts() == NONE_HEALTHY  # N3: inside ai.aal.recover_hold_s.
                clock.advance_ns(HOLD_NS)
                facts = health.facts()
                assert facts == HEALTHY
                decision, codes = _with_facts(facts)
                assert decision in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
                assert not AI_CODES & codes
                await runtime.close()

    asyncio.run(run())


async def _sent_or_refused(channel: runner.Channel, future: asyncio.Future[CallReceipt]) -> None:
    """Wait for the dispatched frame; a refusal before dispatch is reported with its outcome."""
    sent = asyncio.ensure_future(channel.sent.get())
    waiting: set[asyncio.Future[Any]] = {sent, future}
    try:
        done, _ = await asyncio.wait(waiting, timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED)
        if sent in done:
            return
        if future in done:
            outcome = "cancelled" if future.cancelled() else repr(future.exception())
            raise AssertionError(f"refused before dispatch: {outcome}")
        raise AssertionError("no dispatch and no refusal within the functional wait")
    finally:
        if not sent.done():
            sent.cancel()
            await asyncio.gather(sent, return_exceptions=True)


def _decision_job(clock: ManualClock, account: str, attempt: int) -> BrainJob:
    pack = packs.evidence_pack()
    native = packs.call_request(pack)
    fields = {name: getattr(native, name) for name in BrainCallRequest.model_fields}
    fields["deadline_utc_ns"] = clock.now_utc_ns() + 10 * NS_PER_S
    fields["account_id"] = account
    fields["request_id"] = request_id_of(CYCLE, Role.FORECASTER, P, attempt)
    request = BrainCallRequest.model_validate(fields, strict=True)
    return BrainJob(P, request, None, None, 0, attempt, pack, None)


def test_n5_real_malformed_answer_counts_against_its_brain_and_the_next_parsed_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = status_data.provision_owned_status_files(tmp_path, monkeypatch)

    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        with _journal(tmp_path, clock) as journal:
            runtime = runner.owner(journal, clock, charter=True)
            health = _producer(journal, clock)
            async with status_data.owned_runtime(runtime, root, tmp_path) as owner_data:
                channel = runner.Channel(journal)
                connected = await owner_data.connect(channel)
                session = connected.session
                await runtime.start()
                canary = connected.probe(clock)
                accepted = runtime.submit(canary)
                await asyncio.wait_for(channel.sent.get(), WAIT_S)
                runtime.receive(session, connected.answer(clock, canary))
                await accepted
                clock.advance_ns(HOLD_NS)
                assert health.facts() == HEALTHY
                malformed = json.dumps({"not": "a forecast"})
                parsed = json.dumps(packs.forecast_answer(packs.evidence_pack()))
                # Attempt 0, then attempt 1: the budget's repair of an invalid answer (measured:
                # a first-attempt-1 forecast is PROV.PACING_DEFERRED, budget.py).
                for attempt, text in enumerate((malformed, parsed)):
                    job = _decision_job(clock, connected.account, attempt)
                    future = runtime.submit(job)
                    await _sent_or_refused(channel, future)
                    runtime.receive(
                        session,
                        connected.answer(
                            clock,
                            job,
                            output_json=text,
                            output_sha256=hashlib.sha256(text.encode()).hexdigest(),
                        ),
                    )
                    await future
                    record = journal.replay()[-1].record
                    assert type(record) is AiCallRecord
                    if text == malformed:
                        # Fixture qualification: the runtime's own check judged it malformed.
                        assert record.check is CheckStatus.ABSTAIN
                        assert record.check_reason is not None
                        assert record.check_reason.ntc_name == NTC_MALFORMED_AI_RESPONSE
                        assert health.facts() == MALFORMED
                        assert AI_CODES.issubset(_with_facts(health.facts())[1])
                    else:
                        assert record.check is CheckStatus.PARSED
                        assert health.facts() == HEALTHY
                await runtime.close()

    asyncio.run(run())


# --- one rule each, on native records of the actual journal --------------------------------------


def test_p2_one_healthy_brain_is_enough_beside_a_quota_brain(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with _journal(tmp_path, clock) as journal:
        brains, health = Brains(journal, clock), _producer(journal, clock)
        brains.ready(P, ACCOUNT)
        brains.ready(CODEX, C)
        brains.state(CODEX, C, ProviderBookState.QUOTA)
        clock.advance_ns(HOLD_NS)
        assert health.facts() == HEALTHY


def test_p3_a_parsed_decision_refreshes_stale_evidence(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with _journal(tmp_path, clock) as journal:
        brains, health = Brains(journal, clock), _producer(journal, clock)
        brains.ready(P, ACCOUNT)
        clock.advance_ns(MAX_AGE_NS + 1)
        assert health.facts() == NONE_HEALTHY
        brains.answer(P, ACCOUNT)
        assert health.facts() == HEALTHY


def test_n2_evidence_older_than_the_limit_does_not_count(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with _journal(tmp_path, clock) as journal:
        brains, health = Brains(journal, clock), _producer(journal, clock)
        brains.ready(P, ACCOUNT)
        clock.advance_ns(MAX_AGE_NS)
        assert health.facts() == HEALTHY  # Exactly at the limit still counts.
        clock.advance_ns(1)
        assert health.facts() == NONE_HEALTHY


def test_n3_a_brain_inside_the_recover_hold_does_not_count(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with _journal(tmp_path, clock) as journal:
        brains, health = Brains(journal, clock), _producer(journal, clock)
        brains.ready(P, ACCOUNT)
        clock.advance_ns(HOLD_NS - 1)
        assert health.facts() == NONE_HEALTHY
        clock.advance_ns(1)
        assert health.facts() == HEALTHY


@pytest.mark.parametrize(
    ("state", "until", "disabled"),
    [
        (ProviderBookState.QUOTA, None, None),
        (ProviderBookState.SIGN_IN_NEEDED, None, None),
        (ProviderBookState.ERROR, old.AT_NS + 3600 * NS_PER_S, None),
        (ProviderBookState.DISABLED, None, DisabledReason.USER),
    ],
    ids=["quota", "sign-in-needed", "error", "disabled"],
)
def test_n4_a_brain_out_of_ok_does_not_count(
    tmp_path: Path,
    state: ProviderBookState,
    until: int | None,
    disabled: DisabledReason | None,
) -> None:
    clock = ManualClock(old.AT_NS)
    with _journal(tmp_path, clock) as journal:
        brains, health = Brains(journal, clock), _producer(journal, clock)
        brains.ready(P, ACCOUNT)
        clock.advance_ns(HOLD_NS)
        assert health.facts() == HEALTHY
        brains.state(P, ACCOUNT, state, until=until, disabled=disabled)
        assert health.facts() == NONE_HEALTHY


@pytest.mark.parametrize("where", ["check", "result"])
def test_n5_the_only_brains_malformed_answer_is_reported_until_a_parsed_one(
    tmp_path: Path, where: str
) -> None:
    clock = ManualClock(old.AT_NS)
    with _journal(tmp_path, clock) as journal:
        brains, health = Brains(journal, clock), _producer(journal, clock)
        brains.ready(P, ACCOUNT)
        clock.advance_ns(HOLD_NS)
        if where == "check":
            brains.answer(
                P, ACCOUNT, check=CheckStatus.ABSTAIN, check_reason=BrainReason.INVALID_OUTPUT
            )
        else:
            brains.answer(
                P,
                ACCOUNT,
                check=CheckStatus.NOT_CHECKED,
                outcome=CallOutcome.ABSTAIN,
                reason=BrainReason.OUTPUT_TOO_LARGE,
                output_json=None,
                output_sha256=None,
            )
        assert health.facts() == MALFORMED
        brains.answer(P, ACCOUNT)
        assert health.facts() == HEALTHY


def test_n6_a_malformed_brain_beside_a_healthy_one_reports_no_malformed_fact(
    tmp_path: Path,
) -> None:
    clock = ManualClock(old.AT_NS)
    with _journal(tmp_path, clock) as journal:
        brains, health = Brains(journal, clock), _producer(journal, clock)
        brains.ready(P, ACCOUNT)
        brains.ready(CODEX, C)
        clock.advance_ns(HOLD_NS)
        brains.answer(CODEX, C, check=CheckStatus.ABSTAIN, check_reason=BrainReason.INVALID_OUTPUT)
        assert health.facts() == HEALTHY


def test_n7_the_local_model_alone_never_makes_ai_available(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with _journal(tmp_path, clock) as journal:
        brains, health = Brains(journal, clock), _producer(journal, clock)
        brains.ready(LOCAL, D)
        clock.advance_ns(HOLD_NS)
        brains.answer(LOCAL, D)
        assert health.facts() == NONE_HEALTHY


def test_n8_a_broken_or_closed_journal_is_unknown(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    journal = _journal(tmp_path, clock)
    brains, health = Brains(journal, clock), _producer(journal, clock)
    brains.ready(P, ACCOUNT)
    clock.advance_ns(HOLD_NS)
    assert health.facts() == HEALTHY
    journal.close()
    assert health.facts() == UNKNOWN


def test_n9_only_the_account_in_effect_counts(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with _journal(tmp_path, clock) as journal:
        brains, health = Brains(journal, clock), _producer(journal, clock)
        brains.ready(P, ACCOUNT)
        clock.advance_ns(HOLD_NS)
        assert health.facts() == HEALTHY
        brains.activate(P, B)  # Immediate switch: the healthy old account is no longer current.
        assert health.facts() == NONE_HEALTHY


# --- composition and the G07 decision ------------------------------------------------------------


def test_the_codes_and_verdicts_read_here_are_the_documented_values() -> None:
    """Independent pins (GLOSSARY 2.12, risk plan D-03) of the subject constants used above."""
    assert RiskCode.AI_UNAVAILABLE.value == "NTC.AI_UNAVAILABLE"
    assert RiskCode.MALFORMED_AI_RESPONSE.value == "NTC.MALFORMED_AI_RESPONSE"
    assert VerdictDecision.APPROVED.value == "APPROVED"
    assert VerdictDecision.APPROVED_CLIPPED.value == "APPROVED_CLIPPED"
    assert VerdictDecision.REJECTED.value == "REJECTED"


def test_n1_no_brain_is_unknown_and_blocks_every_risk_increasing_order_but_not_a_close() -> None:
    settings = build_settings(valid_bootstrap())
    producer = ai_health_producer(settings, None)
    assert type(producer) is UnknownAiHealth
    facts = producer.facts()
    assert facts == UNKNOWN
    decision, codes = _with_facts(facts)
    assert decision is VerdictDecision.REJECTED  # The MANUAL entry stops too (G07/RK-81).
    assert AI_CODES.issubset(codes)
    assert _close_with_facts(facts) == (VerdictDecision.APPROVED, ())


def test_p4_a_started_brain_service_supplies_its_journal_producer(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)

    class Log:
        def emit(self, event: str, **fields: str | int | None) -> None:
            del event, fields

    with _journal(tmp_path, clock) as journal:
        runtime = runner.owner(journal, clock)
        service = BrainService(
            runtime,
            BrainServer(runtime, path=tmp_path / "brain.sock", socket_gid=os.getegid()),
            journal,
            Log(),
        )
        producer = ai_health_producer(build_settings(valid_bootstrap()), service)
        assert type(producer) is BrainJournalHealth
        assert producer.facts() == NONE_HEALTHY  # A brain service, no brain in effect yet.
        brains = Brains(journal, clock)
        brains.ready(P, ACCOUNT)
        clock.advance_ns(HOLD_NS - 1)  # The registered 300 s hold is the producer's hold.
        assert producer.facts() == NONE_HEALTHY
        clock.advance_ns(1)
        assert producer.facts() == HEALTHY
        clock.advance_ns(MAX_AGE_NS - HOLD_NS + 1)  # The registered 90000 s evidence limit.
        assert producer.facts() == NONE_HEALTHY
