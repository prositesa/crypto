"""Normal-intake codec/rule DATA only; no provider, venue effect or acceptance."""

from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.brain.management_builders import management_request
from tests.unit.brain.test_management_slot_publication import BOOT, DOMAIN
from tests.unit.position.support import make_facts, make_filters, make_profile, make_state
from trader.agent.brain.management import ManagementReviewDelivery
from trader.plans.review import ReviewUnavailableError
from trader.sys.service.management_review_intake import held_review_receipt, normal_review_directive
from trader.sys.service.management_review_receipt import (
    IntakeDisposition,
    IntakeHold,
    ManagementReviewIntakePosition,
    ManagementReviewIntakeReceipt,
    management_review_intake_bytes,
    management_review_intake_from_bytes,
)
from trader_domain.canonical_json import canonical_bytes, content_id, loads_strict
from trader_domain.manage_eval import decide_manage, manage_merge
from trader_domain.manage_review import ReviewV2Action, ReviewV2Position
from trader_domain.manage_vocab import ExitCategory, ReviewOutcome
from trader_domain.management_horizon import ManagementOperationHorizonV1


def _delivery() -> ManagementReviewDelivery:
    request = management_request()
    horizon = ManagementOperationHorizonV1(
        original_request_ref=request.scope.original_request_ref,
        issued_utc_ns=0,
        deadline_utc_ns=request.deadline_utc_ns,
        issued_mono_ns=0,
        deadline_mono_ns=request.deadline_utc_ns,
        boot_id=BOOT,
        time_namespace=DOMAIN,
    )
    return ManagementReviewDelivery(
        content_id("rvd_", {"request_record_hash": "a" * 64, "result_record_hash": "d" * 64}),
        request.scope,
        request.request_id,
        "a" * 64,
        "b" * 64,
        "c" * 64,
        "d" * 64,
        request.user_text.encode("ascii"),
        None,
        None,
        horizon,
    )


def test_receipt_preserves_original_scope_horizon_and_every_actual_normalized_identity() -> None:
    delivery = _delivery()
    receipt = held_review_receipt(delivery, IntakeHold.SOURCE_UNKNOWN)
    raw = management_review_intake_bytes(receipt)
    assert management_review_intake_from_bytes(raw) == receipt
    assert receipt.scope == delivery.scope
    assert receipt.operation_horizon == delivery.operation_horizon
    assert receipt.request_id != delivery.scope.original_request_ref
    assert receipt.positions[0].disposition is IntakeDisposition.HELD
    assert not receipt.positions[0].pending_ids


def test_unknown_original_horizon_is_omitted_not_reissued_and_cannot_prepare_effect() -> None:
    receipt = held_review_receipt(
        replace(_delivery(), operation_horizon=None), IntakeHold.ORIGINAL_HORIZON_UNKNOWN
    )
    value = loads_strict(management_review_intake_bytes(receipt))
    assert type(value) is dict
    assert "operation_horizon" not in value
    assert management_review_intake_from_bytes(canonical_bytes(value)).operation_horizon is None
    prepared = receipt.positions[0].model_copy(
        update={
            "disposition": IntakeDisposition.COMMITTED,
            "hold": IntakeHold.NONE,
            "before_record_ref": "core:before",
            "after_record_ref": "core:after",
        }
    )
    with pytest.raises(ValueError, match="unknown original horizon"):
        ManagementReviewIntakeReceipt.model_validate(
            {**receipt.model_dump(mode="python"), "positions": (prepared,)}, strict=True
        )


@pytest.mark.parametrize(
    "fault", ["extra", "coercion", "duplicate", "different_result", "missing_position"]
)
def test_receipt_rejects_unbound_or_noncanonical_shapes(fault: str) -> None:
    raw = management_review_intake_bytes(
        held_review_receipt(_delivery(), IntakeHold.SOURCE_UNKNOWN)
    )
    value = loads_strict(raw)
    assert type(value) is dict
    if fault == "extra":
        value["raw_provider_text"] = "not a receipt field"
    elif fault == "coercion":
        value["v"] = "1"
    elif fault == "different_result":
        value["result_record_hash"] = "e" * 64
    elif fault == "missing_position":
        value["positions"] = []
    else:
        raw = raw.replace(b'"v":1', b'"v":1,"v":1')
    if fault != "duplicate":
        raw = canonical_bytes(value)
    with pytest.raises((ValueError, ValidationError)):
        management_review_intake_from_bytes(raw)


def test_restudy_cannot_be_reported_completed_without_actual_study_pending() -> None:
    row = held_review_receipt(_delivery(), IntakeHold.STUDY_PRODUCER_UNKNOWN).positions[0]
    with pytest.raises(ValueError, match="actual same-FULL study pending"):
        ManagementReviewIntakePosition.model_validate(
            {
                **row.model_dump(mode="python"),
                "disposition": IntakeDisposition.STUDY_PENDING,
                "hold": IntakeHold.NONE,
                "before_record_ref": "core:before",
                "after_record_ref": "core:after",
            },
            strict=True,
        )


@pytest.mark.parametrize("action", [ReviewV2Action.RE_STUDY, ReviewV2Action.SET_TRAIL])
def test_advice_adapter_never_collapses_study_or_code_only_trail(action: ReviewV2Action) -> None:
    request = management_request()
    row = request.scope.positions[0]
    answer = ReviewV2Position(
        row.trade_ref,
        row.state_ver,
        action,
        None,
        None,
        Decimal("0.1") if action is ReviewV2Action.SET_TRAIL else None,
        ExitCategory.THESIS_INVALIDATED,
        (),
    )
    with pytest.raises(ReviewUnavailableError, match="study producer or code-only"):
        normal_review_directive(answer)


@pytest.mark.parametrize("fault", ["stale_version", "not_thesis"])
def test_explicit_v2_advice_still_runs_the_existing_normal_review_reduction_rules(
    fault: str,
) -> None:
    profile, state, facts, filters = make_profile(), make_state(), make_facts(), make_filters()
    answer = ReviewV2Position(
        management_request().scope.positions[0].trade_ref,
        state.state_ver + 1 if fault == "stale_version" else state.state_ver,
        ReviewV2Action.REDUCE,
        Decimal("0.25"),
        None,
        None,
        ExitCategory.THESIS_INVALIDATED
        if fault == "stale_version"
        else ExitCategory.PORTFOLIO_RISK,
        (),
    )
    actual = manage_merge(
        decide_manage(profile, state, facts, filters),
        normal_review_directive(answer),
        profile=profile,
        state=state,
        facts=facts,
        filters=filters,
    )
    assert actual.review is (
        ReviewOutcome.STALE if fault == "stale_version" else ReviewOutcome.NOT_INVALIDATED
    )
