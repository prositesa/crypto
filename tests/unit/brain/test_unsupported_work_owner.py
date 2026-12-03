"""Actual typed WORK is unavailable on the legacy Core owner before any effect.

The journal is real. Existing ordinary fixtures supply only unit DATA; neither
a WORK journal, runner readiness nor an authenticated session is manufactured.
"""

import asyncio
import heapq
from collections.abc import Callable
from pathlib import Path
from typing import Never

import httpx2
import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_invocation_runtime import (
    dispatch,
    forecast_job,
)
from tests.unit.brain.test_invocation_runtime import (
    session as ordinary_session,
)
from tests.unit.brain.test_runtime import Channel, owner
from tests.unit.brain.test_work import dispatch as work_dispatch
from tests.unit.brain.test_work import scope as work_scope
from tests.unit.brain.test_work import worker
from trader.agent.brain.budget import CallBudget
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, CoreInvocationProducer, RuntimeRefusedError
from trader_domain.brain_wire import CallPurpose, WorkCallRequestV2
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_S, ManualClock

REFUSAL = "REQ2_WIRE_JOURNAL_CAPABILITY_UNAVAILABLE"


def _work_job(clock: ManualClock) -> BrainJob:
    system, user = "Original WORK system input", "Original WORK user input"
    scoped = work_scope(deadline_utc_ns=clock.now_utc_ns() + 150 * NS_PER_S)
    assert scoped.purpose is CallPurpose.DECISION
    assert scoped.pack_sha256 is not None
    assert scoped.pack_ref is not None
    item = worker(held_scope=scoped)
    binding = work_dispatch(
        item, model_id=old.MODEL, prompt_sha256=canonical_sha256((system, user))
    )
    request = WorkCallRequestV2(
        scope_kind="WORK",
        declaration_record_hash="d" * 64,
        binding=binding,
        request_id=binding.request_id,
        cycle_id=scoped.cycle_id,
        role=item.definition.role,
        purpose=CallPurpose.DECISION,
        output_schema_id=binding.definition.output_schema_id,
        pack_sha256=scoped.pack_sha256,
        pack_ref=scoped.pack_ref,
        system_text=system,
        user_text=user,
        model_id=binding.definition.model_id,
        account_id=scoped.account_id,
        deadline_utc_ns=scoped.deadline_utc_ns,
    )
    return BrainJob(P, request, None, None, 0, 0, None, None)


def _observe_effect(effects: list[str], name: str) -> Callable[..., Never]:
    def reached(*_args: object, **_kwargs: object) -> Never:
        effects.append(name)
        raise AssertionError(f"unsupported WORK reached {name}")

    return reached


def _boundaries(patch: pytest.MonkeyPatch, effects: list[str]) -> None:
    patch.setattr(BrainJournal, "append", _observe_effect(effects, "journal append"))
    patch.setattr(BrainJournal, "replay", _observe_effect(effects, "journal replay"))
    patch.setattr(CallBudget, "reserve", _observe_effect(effects, "budget reserve"))
    patch.setattr(heapq, "heappush", _observe_effect(effects, "queue"))
    patch.setattr(Channel, "send", _observe_effect(effects, "runner send"))
    patch.setattr(httpx2.AsyncClient, "request", _observe_effect(effects, "HTTP request"))


def test_actual_work_submit_refuses_before_queue_budget_journal_send_or_http(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock)
            job = _work_job(clock)
            before = journal.replay()
            effects: list[str] = []
            try:
                with monkeypatch.context() as patch:
                    _boundaries(patch, effects)
                    with pytest.raises(RuntimeRefusedError, match=f"^{REFUSAL}$") as caught:
                        runtime.submit(job)
                    assert caught.value.code == REFUSAL
                    assert effects == []
                assert journal.replay() == before
                assert type(job.request) is WorkCallRequestV2
                assert job.request.request_id.startswith("req2_")
            finally:
                await runtime.close()

    asyncio.run(run())


@pytest.mark.parametrize("boundary", ["check", "produce"])
def test_actual_work_direct_producer_refuses_before_original_journal_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    clock = ManualClock(old.AT_NS)
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        producer = CoreInvocationProducer(journal, clock)
        job = _work_job(clock)
        channel = Channel(journal)
        held_session = ordinary_session(channel, clock)
        original_debit = dispatch(forecast_job(), clock)
        before = journal.replay()
        effects: list[str] = []
        with monkeypatch.context() as patch:
            _boundaries(patch, effects)
            if boundary == "check":
                with pytest.raises(RuntimeRefusedError, match=f"^{REFUSAL}$") as caught:
                    producer.check(job)
            else:
                with pytest.raises(RuntimeRefusedError, match=f"^{REFUSAL}$") as caught:
                    producer.produce(job, held_session, original_debit)
            assert caught.value.code == REFUSAL
            assert effects == []
        assert journal.replay() == before
        assert channel.sent.empty()
        assert type(job.request) is WorkCallRequestV2
        assert job.request.request_id.startswith("req2_")
