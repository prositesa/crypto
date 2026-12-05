"""One historical Cover DATA control; no native checkpoint or Guard authority.

The real E12 desk produces close debt through actual SimExchange fault handling.
Only its serialized DATA is decoded here. Native restoration still needs the
original committed plan, STREAM fill, Store association, owned desk and venue
verification, all of which remain in the original integrated acceptance.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.execution.e12_support import KEYS, filled_rig
from trader.adapters.sim.scripts import FaultKind
from trader.execution.protection import CloseRole, Cover, ProtectionStatus
from trader.store.repos.recon_runtime import NativeProtectionSnapshot
from trader.sys.service.recon_runtime import (
    NativeReconHeldError,
    _cover_bytes,
    _replayed_cover,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_stored_cover_data_retains_real_close_debt_and_refuses_renewed_deadline(
    tmp_path: Path,
) -> None:
    rig = filled_rig()
    original = Cover(
        binding=rig.binding,
        trade=rig.binding.trade,
        fills=rig.fills,
        deadline_mono_ns=rig.binding.trade.protection_deadline_mono_ns,
    )
    rig.faults(
        *((FaultKind.GATE_DOWN, "submit_algo"),) * 20,
        (FaultKind.GATE_DOWN, "submit_order"),
        (FaultKind.GATE_DOWN, "submit_order"),
    )
    asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    rig.advance_ms(KEYS.verify_deadline_ms + 1)
    asyncio.run(rig.desk.tick())
    saved = rig.desk.cover(rig.binding.trade.trade_id)
    assert saved.close_owed is CloseRole.EMERGENCY
    assert saved.closes
    assert saved.incidents
    assert saved.status is not ProtectionStatus.CLOSING
    # A plain file preserves decoder input, never an execution checkpoint receipt.
    path = tmp_path / "historical-cover-data.json"
    path.write_bytes(_cover_bytes(saved))
    image = NativeProtectionSnapshot(
        saved.trade.trade_id,
        saved.binding.intent_id,
        "historical-boot-label-is-data",
        path.read_bytes(),
        "1" * 64,
    )
    before_calls = tuple(rig.venue.log)
    rig.advance_ms(KEYS.verify_deadline_ms + 1)
    restored = _replayed_cover(image, original)
    assert restored is not saved
    assert restored == saved
    assert _cover_bytes(restored) == path.read_bytes()
    assert restored.deadline_mono_ns == original.deadline_mono_ns
    assert restored.trade.protection_deadline_mono_ns == original.deadline_mono_ns
    assert restored.trade.first_fill_mono_ns == original.trade.first_fill_mono_ns
    assert restored.close_owed is CloseRole.EMERGENCY
    assert restored.closes == saved.closes
    assert rig.desk.cover(saved.trade.trade_id) is saved
    changed = replace(
        saved,
        deadline_mono_ns=saved.deadline_mono_ns + 1,
        trade=replace(
            saved.trade,
            protection_deadline_mono_ns=saved.trade.protection_deadline_mono_ns + 1,
        ),
    )
    with pytest.raises(NativeReconHeldError, match="RECON_PROTECTION_IMAGE_LINEAGE_CHANGED"):
        _replayed_cover(replace(image, image=_cover_bytes(changed)), original)
    assert path.read_bytes() == image.image
    assert tuple(rig.venue.log) == before_calls
