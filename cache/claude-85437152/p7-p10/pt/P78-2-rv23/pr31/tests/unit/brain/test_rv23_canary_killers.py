"""Reviewer killer tests (P78-2 rv23): the core canary gate refuses every non-exact answer."""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.pack_builders import ACCOUNT
from tests.unit.brain.test_budget import P, enabled
from tests.unit.brain.test_runtime import Channel, activation, answer, connect, owner, probe
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader_domain.brain_wire import LinkVerb
from trader_domain.clock import ManualClock


@pytest.mark.parametrize(
    "body",
    [
        {"ok": True, "echo": "unit-echo", "extra": 1},
        {"ok": 1, "echo": "unit-echo"},
        {"ok": True, "echo": "another-echo"},
    ],
    ids=["extra-field", "ok-one", "wrong-echo"],
)
def test_a_non_exact_canary_answer_admits_nothing(tmp_path: Path, body: dict[str, object]) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            enabled(journal, clock)
            activation(journal, clock)
            runtime = owner(journal, clock)
            channel = Channel(journal)
            session = connect(runtime, channel)
            await runtime.start()
            job = probe(clock)
            future = runtime.submit(job)
            frame = await asyncio.wait_for(channel.sent.get(), 1)
            assert frame.verb is LinkVerb.PROBE_CANARY
            text = json.dumps(body)
            result = answer(
                clock,
                job,
                output_json=text,
                output_sha256=hashlib.sha256(text.encode()).hexdigest(),
            )
            runtime.receive(session, result)
            await future
            assert (P, ACCOUNT, old.MODEL) not in runtime._canaries
            assert not runtime._canaries
            await runtime.close()

    asyncio.run(run())


def test_the_exact_canary_answer_admits_the_route(tmp_path: Path) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            enabled(journal, clock)
            activation(journal, clock)
            runtime = owner(journal, clock)
            channel = Channel(journal)
            session = connect(runtime, channel)
            await runtime.start()
            job = probe(clock)
            future = runtime.submit(job)
            await asyncio.wait_for(channel.sent.get(), 1)
            runtime.receive(session, answer(clock, job))
            await future
            assert runtime._canaries
            await runtime.close()

    asyncio.run(run())
