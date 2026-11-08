"""Original close FSM and Cover-lock composition, with explicitly MODEL-only ports.

SimExchange and the original ExecEngine produce the fills/reads. The checkpoint
port and receipt below are declared DATA, not a NativeLocalStateSource, Store,
FULL receipt or permission. Actual Source context/marker/financial integration
requires its separately owned native controls; none is claimed by this module.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.execution.e12_support import TRADE_ID, filled_rig
from tests.unit.sim import frame
from trader.adapters.sim.scripts import FaultKind
from trader.execution.protection import (
    CloseRole,
    ProtectionError,
    ProtectionStatus,
    _native_recon_cover_image,
    _NativeReconAbsencePreparation,
    _NativeReconAlgoChainPreparation,
    _NativeReconAlgoGroupPreparation,
    _NativeReconAlgoPreparation,
)
from trader_domain.exec_machine import (
    AlgoEngineEvidence,
    AlgoEvidence,
    EvidenceSource,
    ProtectionReadState,
    TradeCommandEvidence,
    TradeEffectKind,
    TradeFillEvidence,
    TradeReconcileEvidence,
    TradeState,
    apply_algo_evidence,
    trade_step,
)
from trader_domain.venue_models import VenueResult

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from tests.unit.execution.e12_support import E12Rig
    from trader.execution.protection import (
        Cover,
        ProtectionDesk,
        _NativeAlgoParentStep,
        _NativeAlgoTargetSteps,
        _NativeReconClosePreparation,
        _NativeReconHeldCover,
    )
    from trader_domain.exec_machine import TradeRecord


class _ModelCloseOwner:
    """Same-bound-object checks only. This is deliberately NOT a native issuer."""

    def __init__(self) -> None:
        self.context = object()
        self.model_receipt = object()
        self.parent: _NativeReconHeldCover | None = None
        self.evidence: TradeReconcileEvidence | None = None
        self.fills: TradeFillEvidence | None = None
        self.context_calls = 0
        self.commit_calls = 0

    async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
        assert desk.cover(trade_id).trade.trade_id == trade_id

    async def checkpoint_adjustment(
        self,
        desk: ProtectionDesk,
        before: TradeRecord,
        evidence: TradeCommandEvidence,
        moved: TradeRecord,
        *,
        deadline_ns: int,
    ) -> None:
        assert desk.cover(before.trade_id).trade is before
        assert trade_step(before, evidence)[0] == moved
        assert deadline_ns > desk._clock.monotonic_ns()

    def _validate_native_absence_commit(self, *_args: object) -> None:
        raise AssertionError("a neutral lock must not validate absence")

    def _validate_native_algo_commit(self, *_args: object) -> None:
        raise AssertionError("a wrapped model must use one composed final install")

    def _validate_native_close_context(
        self,
        desk: ProtectionDesk,
        parent: _NativeReconHeldCover,
        context: object,
        fills: TradeFillEvidence | None,
        evidence: TradeReconcileEvidence,
    ) -> None:
        if (
            desk is not parent.desk
            or parent is not self.parent
            or context is not self.context
            or fills is not self.fills
            or evidence is not self.evidence
        ):
            raise ProtectionError("MODEL_CLOSE_CONTEXT_CHANGED")
        self.context_calls += 1

    def _validate_native_close_commit(
        self, desk: ProtectionDesk, prepared: _NativeReconClosePreparation, receipt: object
    ) -> None:
        if (
            desk is not prepared.desk
            or prepared.parent is not self.parent
            or prepared.context is not self.context
            or prepared.evidence is not self.evidence
            or receipt is not self.model_receipt
        ):
            raise ProtectionError("MODEL_CLOSE_RECEIPT_CHANGED")
        self.commit_calls += 1


async def _chain_lineage(rig: E12Rig, cover: Cover) -> _NativeAlgoTargetSteps:
    """Original Sim stop creates a real child against explicitly thin MODEL liquidity."""
    before = cover.algo
    assert before is not None
    quantity = cover.trade.open_quantity / Decimal(2)
    assert 0 < quantity < cover.trade.open_quantity
    rig.advance_ms(10)
    rig.sequence += 1
    rig.venue.observe(
        before.key,
        frame(
            sequence=rig.sequence,
            now=rig.clock.now_utc_ns(),
            mark="81500.00",
            bids=(("81499.00", str(quantity)),),
            asks=(("81501.00", "10"),),
        ),
    )
    deadline = rig.clock.monotonic_ns() + 1_000_000
    result = await rig.venue.algo_by_client_id(before.key, before.client_id, deadline_ns=deadline)
    observed = AlgoEvidence(
        EvidenceSource.QUERY,
        before.scope,
        before.key,
        before.family,
        before.client_id,
        rig.clock.monotonic_ns(),
        result=result,
    )
    after, effects = apply_algo_evidence(before, observed)
    assert after.child_order_id is not None
    history = await rig.venue.orders_since(before.key, 0, until_ms=None, deadline_ns=deadline)
    assert history.snapshot is not None
    rows = tuple(row for row in history.snapshot if row.order_id == after.child_order_id)
    assert len(rows) == 1
    assert 0 < rows[0].executed_quantity < cover.trade.open_quantity
    child = AlgoEngineEvidence(
        EvidenceSource.QUERY,
        after.scope,
        after.key,
        after.family,
        after.client_id,
        rig.clock.monotonic_ns(),
        result=VenueResult(history.outcome, rows[0], native_code=history.native_code),
    )
    final, child_effects = apply_algo_evidence(after, child)
    # A fresh real frame supplies the remaining emergency-close liquidity.
    rig.mark("82760.00")
    return (before, after, observed, effects), ((after, final, child, child_effects),)


async def _original_close(
    rig: E12Rig, *, apply_fills: bool = True, kind: str = "neutral"
) -> tuple[_ModelCloseOwner, Cover, TradeReconcileEvidence, _NativeAlgoTargetSteps | None]:
    owner = _ModelCloseOwner()
    rig.desk._bind_native_checkpoint(owner)
    await rig.desk.protect(rig.binding, rig.fills)
    chain = None
    if kind == "group":
        rig.faults((FaultKind.GATE_DOWN, "cancel_algo"), (FaultKind.GATE_DOWN, "cancel_algo"))
        before_move = rig.desk.cover(TRADE_ID)
        moved = await rig.desk.move_stop(
            TRADE_ID,
            before_move.trade.stop.trigger_price + Decimal(5),
            mark=Decimal("82760.00"),
            coexistence=True,
        )
        assert moved.applied
        cover = rig.desk.cover(TRADE_ID)
        assert cover is before_move
        assert cover.algo is not None
        assert len(cover.retired) == 1
        assert rig.executed("cancel_algo") == []
        rig.faults()
    elif kind == "chain":
        chain = await _chain_lineage(rig, rig.desk.cover(TRADE_ID))
    await rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY)
    cover = rig.desk.cover(TRADE_ID)
    # The original simulated safety close really executed and the Guard became
    # FLAT, but its original early-return branch did not reconcile the trade.
    assert cover.status is ProtectionStatus.FLAT
    assert cover.trade.state is TradeState.CLOSING
    result = await rig.venue.fills_since(
        cover.trade.key, 0, until_ms=None, deadline_ns=rig.clock.monotonic_ns() + 1_000_000
    )
    assert result.snapshot is not None
    reducing = tuple(fill for fill in result.snapshot if fill.side is not cover.trade.entry_side)
    assert reducing
    if apply_fills:
        await rig.desk.on_fills(TRADE_ID, reducing)
        assert cover.trade.open_quantity == 0
        assert cover.trade.state is TradeState.CLOSING
    state, protection = await rig.desk.join(TRADE_ID)
    position = protection.position.result.snapshot
    assert position is not None
    assert position.signed_quantity == 0  # Actual original SimExchange row, never synthesized.
    if apply_fills:
        assert state is ProtectionReadState.FLAT
    else:
        assert state is ProtectionReadState.UNKNOWN
    identity = cover.trade.closing_client_id
    assert identity is not None
    closing = await rig.venue.order_by_client_id(
        cover.trade.key, identity, deadline_ns=rig.clock.monotonic_ns() + 1_000_000
    )
    assert closing.snapshot is not None
    return owner, cover, TradeReconcileEvidence(protection, None, closing.snapshot), chain


@asynccontextmanager
async def _held(  # noqa: PLR0912 -- One context owns preparation and every original concrete abort.
    rig: E12Rig, kind: str = "neutral", *, apply_fills: bool = True
) -> AsyncIterator[tuple[_ModelCloseOwner, Cover, _NativeReconHeldCover, TradeReconcileEvidence]]:
    owner, cover, evidence, chain = await _original_close(rig, apply_fills=apply_fills, kind=kind)
    parent: _NativeReconHeldCover
    if kind == "neutral":
        parent = await rig.desk._prepare_native_recon_absence(owner, cover)
    else:
        before = cover.algo
        assert before is not None
        result = await rig.venue.algo_by_client_id(
            before.key, before.client_id, deadline_ns=rig.clock.monotonic_ns() + 1_000_000
        )
        observed = AlgoEvidence(
            source=EvidenceSource.QUERY,
            scope=before.scope,
            key=before.key,
            family=before.family,
            client_id=before.client_id,
            observed_mono_ns=rig.clock.monotonic_ns(),
            result=result,
            ack_semantics=cover.binding.capabilities.ack_semantics,
        )
        after, effects = apply_algo_evidence(before, observed)
        selected = before, after, observed, effects
        if kind == "single":
            parent = await rig.desk._prepare_native_recon_algo(owner, cover, selected)
        elif kind == "group":
            assert len(cover.retired) == 1
            retired = cover.retired[0]
            retired_result = await rig.venue.algo_by_client_id(
                retired.key, retired.client_id, deadline_ns=rig.clock.monotonic_ns() + 1_000_000
            )
            retired_evidence = replace(observed, client_id=retired.client_id, result=retired_result)
            retired_after, retired_effects = apply_algo_evidence(retired, retired_evidence)
            retired_step: _NativeAlgoParentStep = (
                retired,
                retired_after,
                retired_evidence,
                retired_effects,
            )
            parent = await rig.desk._prepare_native_recon_algo_group(
                owner, cover, (selected, retired_step)
            )
        else:
            assert kind == "chain"
            assert chain is not None
            parent = await rig.desk._prepare_native_recon_algo_chain(owner, cover, (chain,))
    owner.parent, owner.evidence = parent, evidence
    try:
        yield owner, cover, parent, evidence
    finally:
        wrapper = rig.desk._native_recon_closes.get(TRADE_ID)
        if wrapper is not None:
            if _native_recon_cover_image(cover) == wrapper.before_image:
                rig.desk._abort_native_recon_close(wrapper)
            else:
                rig.desk._retire_native_recon_close(wrapper, owner.model_receipt)
        elif rig.desk._native_recon_prepared.get(TRADE_ID) is parent:
            # Exercise the original unwrapped abort for this concrete parent.
            if type(parent) is _NativeReconAbsencePreparation:
                rig.desk._abort_native_recon_absence(parent)
            elif type(parent) is _NativeReconAlgoPreparation:
                rig.desk._abort_native_recon_algo(parent)
            elif type(parent) is _NativeReconAlgoGroupPreparation:
                rig.desk._abort_native_recon_algo_group(parent)
            else:
                assert type(parent) is _NativeReconAlgoChainPreparation
                rig.desk._abort_native_recon_algo_chain(parent)


@pytest.mark.parametrize("kind", ["neutral", "single", "group", "chain"])
def test_original_close_fsm_composes_model_data_without_reacquiring_cover(kind: str) -> None:
    rig = filled_rig()

    async def scenario() -> None:
        async with _held(rig, kind) as (owner, cover, parent, evidence):
            original = _native_recon_cover_image(cover)
            before = cover.trade
            expected, effects = trade_step(before, evidence)
            prepared = rig.desk._prepare_native_recon_close(parent, owner.context, None, evidence)
            assert prepared.after == expected
            assert prepared.effects == effects == (TradeEffectKind.TRADE_COMPLETED,)
            assert prepared.after.state is TradeState.CLOSED
            assert prepared.parent is parent
            assert prepared.lock is parent.lock
            assert prepared.before_image == original
            assert _native_recon_cover_image(cover) == original
            assert rig.desk._native_recon_prepared[TRADE_ID] is parent
            assert parent.lock.locked()
            with pytest.raises(ProtectionError, match="MODEL_CLOSE_RECEIPT_CHANGED"):
                rig.desk._install_native_recon_close(prepared, object())
            assert _native_recon_cover_image(cover) == original
            assert parent.lock.locked()
            with pytest.raises(
                ProtectionError, match="PROTECTION_NATIVE_CLOSE_RETIREMENT_IMAGE_CHANGED"
            ):
                rig.desk._retire_native_recon_close(prepared, owner.model_receipt)
            assert parent.lock.locked()
            assert rig.desk._native_recon_prepared[TRADE_ID] is parent
            rig.desk._install_native_recon_close(prepared, owner.model_receipt)
            assert _native_recon_cover_image(cover) == prepared.after_image
            assert cover.trade is prepared.after
            assert parent.lock.locked()
            assert rig.desk._native_recon_prepared[TRADE_ID] is parent
            rig.desk._retire_native_recon_close(prepared, owner.model_receipt)
            assert not parent.lock.locked()
            assert TRADE_ID not in rig.desk._native_recon_prepared
            assert TRADE_ID not in rig.desk._native_recon_closes
            with pytest.raises(
                ProtectionError, match="PROTECTION_NATIVE_CLOSE_PREPARATION_CHANGED"
            ):
                rig.desk._retire_native_recon_close(prepared, owner.model_receipt)

    asyncio.run(scenario())


@pytest.mark.parametrize("bad", ["missing_row", "ledger_donation", "foreign_context"])
def test_unverified_close_data_keeps_original_cover_and_owned_lock(bad: str) -> None:
    rig = filled_rig()

    async def scenario() -> None:
        async with _held(rig, apply_fills=bad != "ledger_donation") as (
            owner,
            cover,
            parent,
            original_evidence,
        ):
            evidence = original_evidence
            if bad == "missing_row":
                position = evidence.protection.position
                evidence = replace(
                    evidence,
                    protection=replace(
                        evidence.protection,
                        position=replace(
                            position, result=VenueResult(position.result.outcome, None)
                        ),
                    ),
                )
                reason = "PROTECTION_NATIVE_CLOSE_NOT_VERIFIED"
            elif bad == "ledger_donation":
                evidence = replace(
                    evidence, protection=replace(evidence.protection, ledger_quantity=Decimal(0))
                )
                reason = "PROTECTION_NATIVE_CLOSE_LEDGER_CHANGED"
            else:
                reason = "MODEL_CLOSE_CONTEXT_CHANGED"
            owner.evidence = evidence
            before = _native_recon_cover_image(cover)
            context = object() if bad == "foreign_context" else owner.context
            with pytest.raises(ProtectionError, match=reason):
                rig.desk._prepare_native_recon_close(parent, context, None, evidence)
            assert _native_recon_cover_image(cover) == before
            assert parent.lock.locked()
            assert rig.desk._native_recon_prepared[TRADE_ID] is parent
            assert TRADE_ID not in rig.desk._native_recon_closes

    asyncio.run(scenario())


def test_foreign_task_cannot_borrow_original_model_parent_or_release_its_lock() -> None:
    rig = filled_rig()

    async def scenario() -> None:
        async with _held(rig) as (owner, cover, parent, evidence):
            before = _native_recon_cover_image(cover)

            async def foreign() -> None:
                with pytest.raises(
                    ProtectionError, match="PROTECTION_NATIVE_ABSENCE_PREPARATION_CHANGED"
                ):
                    rig.desk._prepare_native_recon_close(parent, owner.context, None, evidence)

            await asyncio.create_task(foreign())
            assert _native_recon_cover_image(cover) == before
            assert parent.lock.locked()
            assert owner.context_calls == 0

    asyncio.run(scenario())


def test_copied_wrapper_and_partial_model_successor_do_not_retire_original_lock() -> None:
    rig = filled_rig()

    async def scenario() -> None:
        async with _held(rig) as (owner, cover, parent, evidence):
            prepared = rig.desk._prepare_native_recon_close(parent, owner.context, None, evidence)
            with pytest.raises(
                ProtectionError, match="PROTECTION_NATIVE_CLOSE_PREPARATION_CHANGED"
            ):
                rig.desk._install_native_recon_close(replace(prepared), owner.model_receipt)
            rig.desk._install_native_recon_close(prepared, owner.model_receipt)
            cover.status = ProtectionStatus.UNKNOWN  # Adversarial model DATA, not a native update.
            try:
                with pytest.raises(
                    ProtectionError, match="PROTECTION_NATIVE_CLOSE_RETIREMENT_IMAGE_CHANGED"
                ):
                    rig.desk._retire_native_recon_close(prepared, owner.model_receipt)
                assert parent.lock.locked()
                assert rig.desk._native_recon_closes[TRADE_ID] is prepared
                assert rig.desk._native_recon_prepared[TRADE_ID] is parent
            finally:
                # Restore only the declared adversarial model field.
                cover.status = prepared.staged.status

    asyncio.run(scenario())


def test_same_original_reducing_fills_are_staged_before_original_flat_reconcile() -> None:
    rig = filled_rig()

    async def scenario() -> None:
        async with _held(rig, apply_fills=False) as (owner, cover, parent, original_evidence):
            observed = await rig.venue.fills_since(
                cover.trade.key,
                0,
                until_ms=None,
                deadline_ns=rig.clock.monotonic_ns() + 1_000_000,
            )
            assert observed.snapshot is not None
            reducing = tuple(
                fill for fill in observed.snapshot if fill.side is not cover.trade.entry_side
            )
            assert reducing
            fills = TradeFillEvidence(reducing, rig.clock.monotonic_ns())
            reduced, fill_effects = trade_step(cover.trade, fills)
            assert reduced.open_quantity == 0
            # Reproduce _join's ledger binding from the SAME original staged
            # trade, without deriving any fill from the reported flat position.
            evidence = replace(
                original_evidence,
                protection=replace(original_evidence.protection, ledger_quantity=Decimal(0)),
            )
            owner.fills, owner.evidence = fills, evidence
            before = _native_recon_cover_image(cover)
            expected, close_effects = trade_step(reduced, evidence)
            prepared = rig.desk._prepare_native_recon_close(parent, owner.context, fills, evidence)
            assert prepared.after == expected
            assert prepared.after.state is TradeState.CLOSED
            assert prepared.effects == fill_effects + close_effects
            assert prepared.after.reduced_quantity == reduced.reduced_quantity
            assert prepared.after.fill_ids == reduced.fill_ids
            assert _native_recon_cover_image(cover) == before
            assert parent.lock.locked()

    asyncio.run(scenario())
