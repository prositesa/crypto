"""Actual Core owner with the production async-binding shape; synthetic port DATA.

The digest port is deliberately not a genuine CharterStore/native execution proof.
A metadata read must not execute it or turn it into an admission receipt.
"""

import asyncio
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain import test_management_runtime as management_data
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_runtime import TREE
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Existing owned native-file fixture.
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import BrainRuntime
from trader_domain.brain_ensemble import DEFAULT_ROUTING
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.charter import CharterDigest
from trader_domain.clock import ManualClock


@dataclass
class AsyncCharterData:
    calls: int = 0

    async def charter_digest(self, *, deadline_ns: int) -> CharterDigest:
        assert deadline_ns >= 0
        self.calls += 1
        return CharterDigest(1, "c" * 64)


def test_actual_async_bound_owner_produces_read_only_final_routes(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = AsyncCharterData()

    def factory(journal: BrainJournal, clock: ManualClock) -> BrainRuntime:
        runtime = BrainRuntime(
            journal,
            clock,
            policy(),
            {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
            {(P, "forecaster"): old.MODEL, (P, "final"): old.MODEL},
            prompt_guard=lambda _text: False,
            charter_hash=None,
        )
        runtime.bind_charter_reader(reader)
        return runtime

    monkeypatch.setattr(management_data, "management_owner", factory)

    async def run() -> None:
        async with management_data.management_runtime(tmp_path, owned_status_files) as rig:
            tip, budget = rig.journal.tip, rig.runtime.budget.view(P)
            assert budget.hour == 1
            assert reader.calls == 0
            assert rig.channel.sent.empty()
            routes = rig.runtime.management_review_routes(routing=DEFAULT_ROUTING)
            assert tuple(row.provider_id for row in routes) == (P,)
            assert routes[0].account_id == rig.connected.account
            assert rig.journal.tip == tip
            assert rig.runtime.budget.view(P) == budget
            assert reader.calls == 0
            assert rig.channel.sent.empty()

    asyncio.run(run())
