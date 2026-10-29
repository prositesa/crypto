"""Reviewer probe (P78-2 rv23): does the C24 single repair bind agy's CAPTURED s02 failure?

agy s02 (CAPTURED): status SUCCESS, the answer only in ``response`` text, no
``structured_output``. The L0 classifier gives PROV.INVALID_OUTPUT (detail
``no_structured_output``), so the runner returns outcome ABSTAIN with that reason. The design
note section 8 says the built rule "already binds agy" and proposes a test that this result
"gets exactly one repair". This probe states that expectation against PR #31 as built.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_cycle_repair import rig
from tests.unit.brain.test_runtime import answer
from trader.agent.brain.runtime import BrainJob
from trader_domain.brain_catalog import Role
from trader_domain.brain_cli import classify, parse_stdout
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallOutcome, ProviderId


def test_agy_s02_is_a_runner_side_invalid_output() -> None:
    fixture = Path("tests/fixtures/brain/agy_cli/s02-schema-unsatisfiable.json")
    row = json.loads(fixture.read_text(encoding="utf-8"))
    stdout = "\n".join(row["input"]["stdout_lines"]) + "\n"
    parse = parse_stdout(ProviderId.AGY_CLI, stdout)
    found = classify(
        ProviderId.AGY_CLI,
        0,
        None,
        stdout,
        "",
        parse,
        now_utc=datetime(2026, 10, 15, 19, tzinfo=UTC),
    )
    assert found.reason is BrainReason.INVALID_OUTPUT
    assert parse.structured_output_json is None


def test_provider_side_invalid_output_gets_exactly_one_repair(tmp_path: Path) -> None:
    async def run() -> None:
        async with rig(tmp_path, "repair_invalid") as r:
            task = asyncio.create_task(r.engine.run_boundary(packs.AS_OF_MS))
            first = await asyncio.wait_for(r.channel.sent.get(), 1)
            assert type(first.body) is BrainCallRequest
            job = BrainJob(P, first.body, None, None, 0, 0, r.pack, None)
            result = answer(
                r.clock,
                job,
                output_json=None,
                output_sha256=None,
                outcome=CallOutcome.ABSTAIN,
                reason=BrainReason.INVALID_OUTPUT,
            )
            assert r.runtime.receive(r.session, result) is not None
            # The design's claim: exactly one repair follows (attempt 1).
            second = await asyncio.wait_for(r.channel.sent.get(), 1)
            assert type(second.body) is BrainCallRequest
            assert second.body.request_id == request_id_of(packs.CYCLE, Role.FORECASTER, P, 1)
            task.cancel()

    asyncio.run(run())
