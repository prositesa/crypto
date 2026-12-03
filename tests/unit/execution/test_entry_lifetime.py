"""Original entry window properties; pure DATA, no native admission or financial receipt."""

from dataclasses import replace

import pytest
from pydantic import TypeAdapter

from tests.unit.execution import test_plan as original_plan
from trader_domain import exec_plan
from trader_domain.brain_entry_terms import CapturedEntryTerms
from trader_domain.canonical_json import loads_strict


def _terms() -> CapturedEntryTerms:
    return CapturedEntryTerms(
        decision_id="recorded-decision-data",
        entry_ttl_min=1,
        valid_for_min=1,
        max_hold_min=15,
        entry_expires_utc_ns=2_000_000_000_000_000_000,
        dispatch_deadline_mono_ns=2_000_000_000,
        entry_expires_mono_ns=5_000_000_000,
        boot_id="10000000-0000-0000-0000-000000000001",
        time_namespace="time:[4026531834]",
    )


def _facts() -> exec_plan.PlanFacts:
    return replace(
        original_plan.facts(original_plan.approval()),
        now_mono_ns=1_000_000_000,
        gtx_ttl_s=30,
        original_entry_terms=_terms(),
    )


def test_none_keeps_the_entire_old_plan_json_field_set() -> None:
    legacy = replace(_facts(), original_entry_terms=None, liquidation_status=None)
    raw = TypeAdapter(exec_plan.PlanFacts).dump_json(legacy)
    value = loads_strict(raw)
    assert type(value) is dict
    assert set(value) == {
        "scope",
        "capabilities",
        "dispatch_key",
        "role",
        "revision",
        "reference_price",
        "mark_price",
        "liquidation_price",
        "best_opposite",
        "max_slippage_bps",
        "now_utc_ns",
        "now_mono_ns",
        "gtd_s",
        "gtx_ttl_s",
        "resting_allowed",
        "remainder_policy",
        "protection_deadline_mono_ns",
        "liquidation_status",
    }
    assert value["liquidation_status"] is None
    reopened = TypeAdapter(exec_plan.PlanFacts).validate_json(raw, strict=True)
    assert TypeAdapter(exec_plan.PlanFacts).dump_json(reopened) == raw


def test_full_original_expiry_is_not_reissued_on_codec_replay() -> None:
    before = _facts()
    raw = TypeAdapter(exec_plan.PlanFacts).dump_json(before)
    reopened = TypeAdapter(exec_plan.PlanFacts).validate_json(raw, strict=True)
    assert exec_plan.entry_expiry_mono_ns(before) == 5_000_000_000
    assert exec_plan.entry_expiry_mono_ns(reopened) == 5_000_000_000
    assert TypeAdapter(exec_plan.PlanFacts).dump_json(reopened) == raw


@pytest.mark.parametrize(
    "broken",
    [
        replace(_terms(), entry_expires_mono_ns=None),
        replace(_terms(), boot_id=None),
        replace(_terms(), time_namespace=None),
    ],
)
def test_missing_original_clock_group_has_no_executable_expiry(
    broken: CapturedEntryTerms,
) -> None:
    with pytest.raises(ValueError, match="E2_ORIGINAL_ENTRY_TERMS_REQUIRED"):
        exec_plan.entry_expiry_mono_ns(replace(_facts(), original_entry_terms=broken))


def test_dispatch_bound_and_max_hold_do_not_become_resting_entry_ttl() -> None:
    terms = replace(_terms(), dispatch_deadline_mono_ns=1_500_000_000, max_hold_min=120)
    assert (
        exec_plan.entry_expiry_mono_ns(replace(_facts(), original_entry_terms=terms))
        == 5_000_000_000
    )
