"""Prepared Cover/real-lock DATA witnesses; full native Source receiver stays OPEN.

The original Desk/ExecEngine/SimExchange produce the Cover and reducer result.
This memory-only checkpoint port is explicitly NOT the actual native Source,
SQL/full-pass custody, a post-COMMIT receipt or any exchange/LIVE permission.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.execution.e12_support import filled_rig
from trader.execution.protection import (
    ProtectionError,
    _native_recon_cover_image,
)
from trader_domain.exec_machine import AlgoEvidence, EvidenceSource, apply_algo_evidence

if TYPE_CHECKING:
    from tests.unit.execution.e12_support import E12Rig
    from trader.execution.protection import Cover, ProtectionDesk, _NativeReconAlgoPreparation
    from trader_domain.exec_machine import AlgoEffect, AlgoRecord


class _MemoryCheckpointData:
    async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
        assert desk.cover(trade_id).trade.trade_id == trade_id


async def _case() -> tuple[
    E12Rig,
    _MemoryCheckpointData,
    Cover,
    tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]],
]:
    rig = filled_rig()
    owner = _MemoryCheckpointData()
    rig.desk._bind_native_checkpoint(owner)
    await rig.desk.protect(rig.binding, rig.fills)
    cover = rig.desk.cover(rig.binding.trade.trade_id)
    before = cover.algo
    assert before is not None
    result = await rig.sim.venue.algo_by_client_id(
        before.key, before.client_id, deadline_ns=rig.sim.clock.monotonic_ns() + 1_000_000
    )
    evidence = AlgoEvidence(
        source=EvidenceSource.QUERY,
        scope=before.scope,
        key=before.key,
        family=before.family,
        client_id=before.client_id,
        observed_mono_ns=rig.sim.clock.monotonic_ns(),
        result=result,
        ack_semantics=cover.binding.capabilities.ack_semantics,
    )
    after, effects = apply_algo_evidence(before, evidence)
    return rig, owner, cover, (before, after, evidence, effects)


def test_original_desk_stages_same_reducer_tuple_without_mutating_complete_cover() -> None:
    async def scenario() -> None:
        rig, owner, cover, selected = await _case()
        before = _native_recon_cover_image(cover)
        staged = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
        assert staged.selected is selected
        assert staged.before is selected[0]
        assert staged.after is selected[1]
        assert staged.evidence is selected[2]
        assert staged.effects is selected[3]
        assert staged.lock is rig.desk._locks[cover.trade.trade_id]
        assert staged.lock.locked()
        assert staged.before_image == before == _native_recon_cover_image(cover)
        assert staged.staged.algo is selected[1]
        assert staged.staged.trade is cover.trade
        assert staged.staged.binding is cover.binding
        assert staged.staged.closes is not cover.closes
        assert staged.staged.cancel_attempts is not cover.cancel_attempts
        assert staged.staged.cancels_owed is not cover.cancels_owed
        assert staged.staged.alarms is not cover.alarms
        assert staged.staged.incidents is not cover.incidents
        rig.desk._abort_native_recon_algo(staged)
        assert not staged.lock.locked()
        assert rig.desk._native_recon_prepared == {}
        assert _native_recon_cover_image(cover) == before

    asyncio.run(scenario())


def test_cancelled_observer_cannot_release_actual_preparation_task_cover_lock() -> None:
    async def scenario() -> None:
        rig, owner, cover, selected = await _case()
        entered, release = asyncio.Event(), asyncio.Event()
        prepared: list[_NativeReconAlgoPreparation] = []

        async def physical() -> None:
            stage = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
            prepared.append(stage)
            entered.set()
            await release.wait()
            rig.desk._abort_native_recon_algo(stage)

        actual = asyncio.create_task(physical())
        await entered.wait()

        async def observe() -> None:
            await asyncio.shield(actual)

        observer = asyncio.create_task(observe())
        await asyncio.sleep(0)
        observer.cancel()
        with pytest.raises(asyncio.CancelledError):
            await observer
        assert not actual.done()
        assert prepared[0].lock.locked()
        with pytest.raises(ProtectionError, match="PREPARATION_CHANGED"):
            rig.desk._abort_native_recon_algo(prepared[0])
        assert prepared[0].lock.locked()
        release.set()
        await actual
        assert not prepared[0].lock.locked()
        assert rig.desk._native_recon_prepared == {}

    asyncio.run(scenario())


def test_memory_checkpoint_data_cannot_authenticate_postcommit_cover_installation() -> None:
    async def scenario() -> None:
        rig, owner, cover, selected = await _case()
        stage = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
        before = _native_recon_cover_image(cover)
        with pytest.raises(ProtectionError, match="COMMIT_OWNER_REQUIRED"):
            rig.desk._install_native_recon_algo(stage, object())
        assert _native_recon_cover_image(cover) == before
        assert stage.lock.locked()
        rig.desk._abort_native_recon_algo(stage)

    asyncio.run(scenario())


@pytest.mark.parametrize("damage", ["owner", "unregistered-cover", "mutable-staged-data"])
def test_actual_preparation_refuses_foreign_binding_or_changed_complete_data(damage: str) -> None:
    async def scenario() -> None:
        rig, owner, cover, selected = await _case()
        before = _native_recon_cover_image(cover)
        if damage == "owner":
            with pytest.raises(ProtectionError, match="OWNER_REQUIRED"):
                await rig.desk._prepare_native_recon_algo(_MemoryCheckpointData(), cover, selected)
        elif damage == "unregistered-cover":
            del rig.desk._covers[cover.trade.trade_id]
            with pytest.raises(ProtectionError, match="OWNER_REQUIRED"):
                await rig.desk._prepare_native_recon_algo(owner, cover, selected)
        else:
            stage = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
            stage.staged.incidents.append("ADVERSARIAL_STAGED_DATA")
            with pytest.raises(ProtectionError, match="PREPARATION_CHANGED"):
                rig.desk._install_native_recon_algo(stage, object())
            assert stage.lock.locked()
            # Restore these same deliberately changed fixture bytes solely to
            # retire the actual original task's lock, never to pass publication.
            stage.staged.incidents.pop()
            rig.desk._abort_native_recon_algo(stage)
        assert _native_recon_cover_image(cover) == before

    asyncio.run(scenario())
