"""Explicit PORTFOLIO API and transport denial, never an authenticated execution claim.

The normal discussion has no PORTFOLIO seat. Synthetic forecasts pass through the
real pool/candidate gate; the resulting original candidate scopes an explicit
existing CoreJob. No profile, peer, result or physical retirement is fabricated.
"""

import asyncio
from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.brain import test_candidates as fixture
from tests.unit.brain.pack_builders import AS_OF_MS
from tests.unit.brain.test_invocation_runtime import dispatch
from tests.unit.brain.test_invocation_session import hello, transport
from tests.unit.brain.test_runner import HOME, PINNED
from tests.unit.brain.test_wire import TREE, call_request
from trader.agent.brain import candidates
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, CoreInvocationProducer, Session
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_context import prepare_grounded_context
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_invocation import InvocationIntent, InvocationKind
from trader_domain.brain_outputs import SchemaMode
from trader_domain.brain_records import CandidateRecord, GateVerdict
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainInvocationV1,
    BrainInvocationV2,
    BrainReason,
    CallOutcome,
    InvocationMetadataV1,
    LinkFrame,
    LinkVerb,
)
from trader_domain.clock import NS_PER_S, ManualClock
from trader_harness.supervisor.attest_client import AttestCallClient, encode_call_payload
from trader_harness.supervisor.attest_output import RunKind
from trader_harness.supervisor.invocation import InvocationSession, context_of
from trader_harness.supervisor.runner import RunnerScope
from trader_safebox.attestd.protocol import CallRunV2, decode_request


class _UnsentChannel:
    """Producer-only channel; no connection or authentication is represented."""

    async def send(self, _frame: LinkFrame) -> None:
        raise AssertionError("the Core producer must not send before its caller")


def _portfolio(journal: BrainJournal, clock: ManualClock) -> BrainInvocationV2:
    chain = fixture.open_chain(AS_OF_MS, journal)
    cycle = fixture.add_cycle(chain, fixture.Spec(AS_OF_MS, btc=(fixture.UP, fixture.FLAT)))
    fixture.add_pools(chain, cycle)
    fixture.gate(chain, cycle, candidates)
    original = next(
        entry.record
        for entry in journal.replay()
        if isinstance(entry.record, CandidateRecord)
        and entry.record.verdict is GateVerdict.CANDIDATE
        and entry.record.symbol == fixture.BTC
    )
    assert isinstance(original, CandidateRecord)
    assert original.episode_id is not None
    pack = next(value for value in chain.packs.values() if value.pack_ref == original.pack_ref)
    request = call_request(
        cycle_id=cycle,
        request_id=request_id_of(original.episode_id, Role.PORTFOLIO, fixture.A, 0, round_no=1),
        role=Role.PORTFOLIO,
        output_schema_id="brain.advisor.v1",
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        system_text="Assess this portfolio using only the supplied evidence.",
        user_text="Assess BTCUSDT portfolio exposure.",
        deadline_utc_ns=clock.now_utc_ns() + 150 * NS_PER_S,
    )
    prepared = prepare_grounded_context(
        fixture.A, request, pack, mode=SchemaMode.NATIVE, symbol=fixture.BTC
    )
    job = BrainJob(
        fixture.A,
        prepared.outbound_request(),
        original.episode_id,
        original.symbol,
        1,
        0,
        pack,
        None,
        InvocationIntent(InvocationKind.ADVISOR, probe_only=False),
    )
    producer = CoreInvocationProducer(journal, clock)
    producer.check(job)
    debit = dispatch(job, clock)
    journal.append(debit)
    current = Session(fixture.A, 1131, hello(), _UnsentChannel(), clock.now_utc_ns())
    frame = producer.produce(job, current, debit)
    assert isinstance(frame, BrainInvocationV2)
    return frame


def test_explicit_portfolio_core_job_preserves_role_and_original_charter(tmp_path: Path) -> None:
    clock = ManualClock(fixture.OWNER_NOW_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        native = _portfolio(journal, clock)
        context = context_of(native)
        call = decode_request(encode_call_payload(context, native.request))
        assert isinstance(call, CallRunV2)
        assert (native.context.kind, native.request.role, context.kind) == (
            InvocationKind.ADVISOR,
            Role.PORTFOLIO,
            RunKind.ADVISOR,
        )
        assert call.role == "PORTFOLIO"
        assert call.kind.value == RunKind.ADVISOR.value
        assert not call.attested
        assert call.expected_charter_sha256 == native.context.expected_charter_sha256 == "c" * 64
        assert call.call_id == native.context.call_id
        assert call.episode_id == native.context.episode_id
        assert call.body.schema_id == native.request.output_schema_id == "brain.advisor.v1"


@pytest.mark.parametrize("version", [1, 2])
def test_only_charter_bound_portfolio_reaches_original_transport_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: int
) -> None:
    async def run() -> None:
        clock = ManualClock(fixture.OWNER_NOW_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            modern = _portfolio(journal, clock)
            native: BrainInvocationV1 | BrainInvocationV2 = modern
            if version == 1:
                # A separate legacy input, not a rewritten journal or upgraded permission.
                fields = modern.context.model_dump(exclude={"expected_charter_sha256"})
                fields["v"] = 1
                native = BrainInvocationV1(
                    context=InvocationMetadataV1.model_validate(fields),
                    request=modern.request,
                    output_schema_json=modern.output_schema_json,
                )
            receiver = InvocationSession(
                RunnerScope(replace(PINNED, tree_sha256=TREE), native.request.account_id, HOME),
                hello(),
                clock,
                replace(transport(), attest_endpoint=tmp_path / "untrusted.sock"),
            )
            sent: list[LinkFrame] = []
            executions: list[RunKind] = []
            execute = AttestCallClient.execute

            async def observed_execute(client: AttestCallClient, request: object) -> object:
                assert request == native.request
                context = context_of(native)
                assert context.kind is RunKind.ADVISOR
                executions.append(context.kind)
                return await execute(client, native.request)

            async def send(frame: LinkFrame) -> None:
                sent.append(frame)

            monkeypatch.setattr(AttestCallClient, "execute", observed_execute)
            monkeypatch.setattr(receiver._link, "send", send)
            try:
                accepted = receiver._guard.take(native, clock.now_utc_ns())
                await receiver._work(accepted, (clock.now_utc_ns(), clock.monotonic_ns()))
                assert len(sent) == 1
                assert sent[0].verb is LinkVerb.CALL_RESULT
                result = sent[0].body
                assert isinstance(result, BrainCallResult)
                assert result.request_id == native.request.request_id
                assert result.provider_id is ProviderId.CLAUDE_CLI
                assert result.outcome is CallOutcome.ABSTAIN
                assert (result.reason, result.detail_code) == (
                    (BrainReason.DISABLED, "advisor_producer_unavailable")
                    if version == 1
                    else (BrainReason.CLI_ERROR, "execution_failed")
                )
                assert executions == ([] if version == 1 else [RunKind.ADVISOR])
                assert result.output_json is None
                assert result.output_sha256 is None
                assert result.exit_code is None
                with pytest.raises(ValueError, match="replay"):
                    receiver._guard.take(native, clock.now_utc_ns())
            finally:
                await receiver.aclose()

    asyncio.run(run())
