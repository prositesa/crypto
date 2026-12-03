"""V3 reader composition, not a native financial FULL or admission witness.

The lifecycle batch is built by the original intent producer fixture. Opaque
financial payloads exercise only wire normalization and must still fail the
original approval validator. Existing native FULL/recovery controls stay intact.
"""

from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.plans.test_plan_fire_origin import _batch
from tests.unit.service import test_paper_management_origin as native_cases
from trader.sys.service import management_entry
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.paper_protection import primary_plan_document, protection_journal_data
from trader_domain.plan_fire import financial_plan_origin, split_plan_origin

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from trader.execution.protection import Cover
    from trader.positions.manager import ManagedTrade
    from trader.store.repos.paper_protection import PaperProtectionOrigin
    from trader.sys.service.management_entry import NativeManagementEntryOrigin
    from trader_domain.manage_entry import EntryRefusal
    from trader_domain.risk_money import FundingModel

crossing_peer = native_cases.crossing_peer
__all__ = ["crossing_peer"]


def _origin(*, management: bool, fire: bool) -> tuple[bytes, bytes]:
    legacy = {
        "format": "trader.native-plan-origin.v2" if management else "trader.native-plan-origin.v1",
        "approval_json": "{}",
        "spec_json": "{}",
        "facts_json": "{}",
        "request_json": "{}",
        "record_json": "{}",
    }
    if management:
        legacy["management_entry_json"] = canonical_bytes(
            {"original_settings": "not-current-settings", "unchanged": True}
        ).decode("ascii")
    full = dict(legacy)
    if fire:
        full["format"] = "trader.native-plan-origin.v3"
        full["pending_plan_fire_json"] = _batch().canonical_bytes().decode("ascii")
    return canonical_bytes(full), canonical_bytes(legacy)


@pytest.mark.parametrize("management", [False, True])
@pytest.mark.parametrize("fire", [False, True])
def test_original_reader_normalizes_fire_without_losing_management_or_full_origin_bytes(
    *, management: bool, fire: bool
) -> None:
    full, legacy = _origin(management=management, fire=fire)
    original_digest = sha256(full).hexdigest()
    view = primary_plan_document(full.decode("ascii"))
    assert canonical_bytes(view) == legacy
    assert ("management_entry_json" in view) is management
    # Stored/audited origin hashes address the complete raw envelope, not its view.
    assert sha256(full).hexdigest() == original_digest
    if fire:
        base, batch = split_plan_origin(full)
        assert base == legacy
        assert batch == _batch()
        assert "pending_plan_fire_json" not in view
        assert sha256(legacy).hexdigest() != original_digest
    financial = primary_plan_document(financial_plan_origin(full).decode("ascii"))
    assert "management_entry_json" not in financial
    assert financial["format"] == "trader.native-plan-origin.v1"


@pytest.mark.parametrize("management", [False, True])
def test_v3_reaches_the_original_financial_validator_without_promoting_opaque_data(
    *, management: bool
) -> None:
    full, _legacy = _origin(management=management, fire=True)
    protection = canonical_bytes(
        {
            "format": "trader.native-paper-protection-origin.v1",
            "phase": "TX1",
            "primary_publication_id": "1" * 64,
            "event_ordinal": 0,
            "plan_json": full.decode("ascii"),
            "boot_id": "fixture-original-boot",
            "cover_json": "{}",
            "request_json": "{}",
            "record_json": "{}",
            "outcome_json": None,
        }
    ).decode("ascii")
    # The V3 wire has been normalized; the real approval schema still refuses
    # absent financial facts rather than an adapter supplying healthy defaults.
    with pytest.raises(ValidationError, match="intent_id"):
        protection_journal_data(protection)


def test_v3_reader_requires_the_original_canonical_pending_transition() -> None:
    full, _legacy = _origin(management=True, fire=True)
    row = loads_strict(full)
    assert isinstance(row, dict)
    row["pending_plan_fire_json"] = '{"transitions":[]}'
    with pytest.raises(ValueError, match="transitions"):
        primary_plan_document(canonical_bytes(row).decode("ascii"))


def test_original_protected_entry_validator_accepts_the_v3_legacy_view_and_keeps_refusals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """Actual v2 entry/fill supplies the operands; V3 is a reader-only DATA view.

    The extra view is not written to Store or represented as a conditional FULL.
    Both profile calculations are the original function, with its original
    first-fill/spec/settings/owner operands. No financial result is replaced.
    """
    original = management_entry.protected_primary_trade
    compared: list[tuple[str, str]] = []

    def observe(
        entry: NativeManagementEntryOrigin,
        origin: PaperProtectionOrigin,
        cover: Cover,
        *,
        funding_model: FundingModel,
        expiry_close_ns: int | None,
        tradfi_session: bool,
        exchange_trail: bool,
    ) -> ManagedTrade | EntryRefusal:
        def calculate(candidate: PaperProtectionOrigin) -> ManagedTrade | EntryRefusal:
            return original(
                entry,
                candidate,
                cover,
                funding_model=funding_model,
                expiry_close_ns=expiry_close_ns,
                tradfi_session=tradfi_session,
                exchange_trail=exchange_trail,
            )

        baseline = calculate(origin)
        legacy = loads_strict(origin.plan_json.encode("ascii"))
        assert isinstance(legacy, dict)
        assert legacy["format"] == "trader.native-plan-origin.v2"
        retained = legacy["management_entry_json"]
        assert isinstance(retained, str)
        assert retained == management_entry.management_entry_bytes(entry).decode("ascii")
        extended = {
            **legacy,
            "format": "trader.native-plan-origin.v3",
            "pending_plan_fire_json": _batch().canonical_bytes().decode("ascii"),
        }
        full = canonical_bytes(extended).decode("ascii")
        viewed = replace(origin, plan_json=full)
        assert calculate(viewed) == baseline
        assert viewed.saved is origin.saved
        assert viewed.plan_json == full
        assert management_entry._stored_management_entry(viewed) == entry
        for changed in ("missing", "changed"):
            altered = dict(extended)
            if changed == "missing":
                del altered["management_entry_json"]
            else:
                fields = loads_strict(retained.encode("ascii"))
                assert isinstance(fields, dict)
                fields["tradfi_weekend_hold"] = not fields["tradfi_weekend_hold"]
                altered["management_entry_json"] = canonical_bytes(fields).decode("ascii")
            with pytest.raises(ValueError, match="MANAGEMENT_FIRST_FILL_SAVED_ENTRY_REQUIRED"):
                calculate(replace(origin, plan_json=canonical_bytes(altered).decode("ascii")))
        compared.append((origin.plan_json, full))
        return baseline

    monkeypatch.setattr(management_entry, "protected_primary_trade", observe)
    native_cases._run_original_ai_management(tmp_path, monkeypatch, crossing_peer, capfd)
    assert compared, "the original verified first-fill producer must reach its reader"
