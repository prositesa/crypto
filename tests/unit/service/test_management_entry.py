"""Closed first-entry DATA; these controls do not prove production capture.

The existing offline accepted-brain fixture supplies actual journal entries.
The future PRIMARY factory must call the leaf before TX2 with its actual Settings
generation; no runtime, native PAPER action or acceptance is supplied here.
"""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from tests.unit.config.support import valid_bootstrap
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.risk.test_engine_evaluate import _world
from tests.unit.service.test_management_settings import _selected_settings
from tests.unit.service.test_paper_brain_authority import published_authorities
from trader.config import build_settings
from trader.sys.service import management_entry, management_entry_capture
from trader.sys.service.management_entry import (
    capture_management_entry,
    decode_management_entry,
    management_entry_bytes,
)
from trader.sys.service.management_settings import management_settings
from trader.sys.service.paper_brain_authority import _parsed
from trader_domain.brain_outputs import DecisionV2
from trader_domain.brain_records import AiCallRecord, DecisionRecordV2, JournalEntry
from trader_domain.brain_specs import SPECS
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_entry import entry_exit_profile
from trader_domain.manage_vocab import ExitProfile
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object


def _accepted(
    tmp_path: Path,
) -> tuple[TradeIntent, tuple[DecisionV2, JournalEntry, JournalEntry]]:
    clock = ManualClock(1_800_000_000_000_000_000)
    with published_authorities(tmp_path / "accepted", clock) as (owner, decision_id):
        assert decision_id is not None
        entries = owner._prefix()
        decision_entry = next(row for row in entries if isinstance(row.record, DecisionRecordV2))
        assert isinstance(decision_entry.record, DecisionRecordV2)
        final_ref = decision_entry.record.outcome.final
        assert final_ref is not None
        final_entry = next(
            row
            for row in entries
            if isinstance(row.record, AiCallRecord)
            and row.record.request_id == final_ref.request_id
        )
        assert isinstance(final_entry.record, AiCallRecord)
        parsed = _parsed(final_entry.record, SPECS)
        assert isinstance(parsed.answer, DecisionV2)
        decision = parsed.answer
        grant = owner.for_book(RiskBook.PAPER).registered_authorities()[decision_id]
        world = _world(on_book(entry_case(), RiskBook.PAPER))
        document = plain_object(world.intents[0])
        document.update(
            origin="AI",
            decision_id=decision_id,
            authority_ref=decision_id,
            authority_kind="PLAN",
            authority_valid_until_utc_ns=grant.valid_until_utc_ns,
            authority_scope={
                "symbols": [decision.symbol],
                "clusters": [],
                "families": [],
                "excluded_symbols": [],
                "sides": ["LONG"],
            },
            entry_price=decision.entry.price_low,
        )
        protection = document["protection"]
        assert isinstance(protection, dict)
        stop = protection["stop"]
        assert isinstance(stop, dict)
        stop["trigger_price"] = decision.stop.price
        intent = TradeIntent.model_validate_json(canonical_bytes(document), strict=True)
        return intent, (decision, decision_entry, final_entry)


def test_capture_leaf_reexports_keep_identity_and_legacy_canonical_origin(tmp_path: Path) -> None:
    assert (
        management_entry.AcceptedManagementEntries
        is management_entry_capture.AcceptedManagementEntries
    )
    assert (
        management_entry.NativeManagementEntryOrigin
        is management_entry_capture.NativeManagementEntryOrigin
    )
    assert (
        management_entry.capture_management_entry
        is management_entry_capture.capture_management_entry
    )
    assert (
        management_entry.management_entry_bytes is management_entry_capture.management_entry_bytes
    )
    assert (
        management_entry.decode_management_entry is management_entry_capture.decode_management_entry
    )
    intent, accepted = _accepted(tmp_path)
    origin = capture_management_entry(_selected_settings(), intent, accepted)
    # The legacy v1 field image is also the generic native dataclass JSON plus
    # its existing format tag. No class/module metadata belongs in those bytes.
    fields = loads_strict(
        TypeAdapter(management_entry_capture.NativeManagementEntryOrigin).dump_json(origin)
    )
    assert isinstance(fields, dict)
    legacy = canonical_bytes({"format": "trader.native-management-entry-origin.v1", **fields})
    assert management_entry_bytes(origin) == legacy
    restored = management_entry_capture.decode_management_entry(legacy)
    assert type(restored) is management_entry.NativeManagementEntryOrigin
    assert management_entry_capture.management_entry_bytes(restored) == legacy
    assert decode_management_entry(legacy) == restored


def test_origin_keeps_six_explicit_entry_values_and_original_references(tmp_path: Path) -> None:
    intent, accepted = _accepted(tmp_path)
    selected = management_settings(_selected_settings())
    origin = capture_management_entry(_selected_settings(), intent, accepted)
    assert origin.intent is intent
    assert origin.decision is accepted[0]
    assert origin.decision_record_hash == accepted[1].record_hash
    assert origin.final_call_record_hash == accepted[2].record_hash
    assert origin.parameter_values == selected.parameter_values
    assert origin.tradfi_weekend_hold is True
    assert origin.btc_shock_be is False
    raw = management_entry_bytes(origin)
    stored = loads_strict(raw)
    assert isinstance(stored, dict)
    assert stored["tradfi_weekend_hold"] is True
    assert stored["btc_shock_be"] is False
    assert (
        not {"generation", "lifetime", "review_interval_ns", "review_max_per_day"} & stored.keys()
    )
    assert b'"output_json"' not in raw
    assert b'"check_message"' not in raw
    restored = decode_management_entry(raw)
    assert restored == origin
    assert restored is not origin
    assert management_entry_bytes(restored) == raw


def test_saved_values_build_profile_after_settings_change_without_current_backfill(
    tmp_path: Path,
) -> None:
    intent, accepted = _accepted(tmp_path)
    origin = decode_management_entry(
        management_entry_bytes(capture_management_entry(_selected_settings(), intent, accepted))
    )
    frozen = entry_exit_profile(
        origin.decision,
        values=origin.parameter_values,
        tradfi_weekend_hold=origin.tradfi_weekend_hold,
        btc_shock_be=origin.btc_shock_be,
        fill_price=Decimal(accepted[0].entry.price_low),
        fill_quantity=Decimal("0.01"),
        fill_side=PositionDirection.LONG,
        tradfi_session=True,
    )
    selected = management_settings(build_settings(valid_bootstrap()))
    current = entry_exit_profile(
        accepted[0],
        values=selected.parameter_values,
        tradfi_weekend_hold=selected.tradfi_weekend_hold,
        btc_shock_be=selected.btc_shock_be,
        fill_price=Decimal(accepted[0].entry.price_low),
        fill_quantity=Decimal("0.01"),
        fill_side=PositionDirection.LONG,
        tradfi_session=True,
    )
    assert isinstance(frozen, ExitProfile)
    assert isinstance(current, ExitProfile)
    assert frozen.break_even is not None
    assert current.break_even is not None
    assert frozen.break_even.trigger_r == Decimal("1.7")
    assert current.break_even.trigger_r == Decimal("1.0")
    assert frozen.btc_shock_be is False
    assert current.btc_shock_be is True
    assert frozen.session is not None
    assert frozen.session.weekend_hold is True
    assert current.session is not None
    assert current.session.weekend_hold is False


@pytest.mark.parametrize("changed", ["decision_id", "decision_hash", "final_hash", "decision"])
def test_detached_or_mismatched_original_identity_is_refused(tmp_path: Path, changed: str) -> None:
    intent, accepted = _accepted(tmp_path)
    decision, decision_entry, final_entry = accepted
    if changed == "decision_id":
        intent = intent.model_copy(update={"decision_id": None})
    elif changed == "decision_hash":
        decision_entry = replace(decision_entry, record_hash="0" * 64)
    elif changed == "final_hash":
        final_entry = replace(final_entry, record_hash="0" * 64)
    else:
        decision = decision.model_copy(update={"symbol": "ETHUSDT"})
    with pytest.raises(ValueError, match="management entry"):
        capture_management_entry(
            _selected_settings(), intent, (decision, decision_entry, final_entry)
        )


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        ("extra", "canonical closed"),
        ("missing_flag", "canonical closed"),
        ("coerced_flag", "valid boolean"),
        ("missing_values", "management values"),
        ("invalid_hash", "pattern"),
        ("noncanonical", "canonical closed"),
    ],
)
def test_closed_origin_codec_never_supplies_missing_or_coerced_values(
    tmp_path: Path, changed: str, expected: str
) -> None:
    intent, accepted = _accepted(tmp_path)
    raw = management_entry_bytes(capture_management_entry(_selected_settings(), intent, accepted))
    data = loads_strict(raw)
    assert isinstance(data, dict)
    if changed == "extra":
        data["review_max_per_day"] = 24
    elif changed == "missing_flag":
        del data["btc_shock_be"]
    elif changed == "coerced_flag":
        data["btc_shock_be"] = "false"
    elif changed == "missing_values":
        data["parameter_values"] = []
    elif changed == "invalid_hash":
        data["final_call_record_hash"] = "UNKNOWN"
    invalid = canonical_bytes(data) + (b"\n" if changed == "noncanonical" else b"")
    with pytest.raises(ValueError, match=expected):
        decode_management_entry(invalid)
