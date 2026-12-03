"""Original immutable CANCEL cap; this never authorizes another send."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_entry_ttl_lifetime as expiry_cases
from trader.execution.dispatch import send_window
from trader.sys.service import paper_entry_cancel, paper_order_records
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from tests.unit.service.native_paper_market_peer import _CrossingPeer

crossing_peer = expiry_cases.crossing_peer
__all__ = ["crossing_peer"]


async def _assert_original_cancel_cap(
    stage: paper_entry_cancel.EntryCancelStage, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = stage.actor._owner
    engine = paper_order_records._engine(stage.actor, owner)

    async def read_original() -> tuple[int, str, str]:
        value = await paper_entry_cancel._stored_cancel_handoff(
            stage.actor,
            stage.primary,
            stage.source,
            deadline_ns=owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        )
        assert value is not None
        return value

    assert stage.expiry is not None
    measured = stage.expiry[2]
    original = await read_original()
    assert original == (stage.deadline_ns, measured.boot_id, measured.time_namespace)
    record = stage.actor.record(stage.request.dispatch_key)
    assert record is not None
    old = engine.bounds
    assert old.gate_timeout_ns > 1
    monkeypatch.setattr(engine, "_bounds", replace(old, gate_timeout_ns=1))
    try:
        assert send_window(record, engine.bounds)[0] != original[0]
        assert await read_original() == original
    finally:
        monkeypatch.setattr(engine, "_bounds", old)


def test_original_cancel_cap_is_unchanged_when_registered_bounds_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    original = paper_entry_cancel._cancel_one
    observed: list[paper_entry_cancel.EntryCancelStage] = []

    async def check_original(stage: paper_entry_cancel.EntryCancelStage) -> None:
        await original(stage)
        if stage.expiry is not None:
            assert stage.actor.dispatch_state(stage.request.dispatch_key) == "OUTCOME"
            await _assert_original_cancel_cap(stage, monkeypatch)
            observed.append(stage)

    monkeypatch.setattr(paper_entry_cancel, "_cancel_one", check_original)
    assert crossing_peer.crossed is None
    asyncio.run(
        expiry_cases._actual_expiry(tmp_path, monkeypatch, require_unlocked=True, dormant=True)
    )
    assert len(observed) == 1
