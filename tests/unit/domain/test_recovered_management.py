"""Recovered management keeps actual identity and its original native deadline."""

from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.brain.management_builders import TRADE, management_request
from trader_domain.canonical_json import content_id
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.manage_review import ReviewV2Action, ReviewV2Position
from trader_domain.manage_vocab import ExitCategory, ManageAction, ManageFilters
from trader_domain.management_horizon import ManagementOperationHorizonV1 as NeutralHorizon
from trader_domain.recovered_management import (
    ManagementOperationHorizonV1,
    RecoveredManagementRequest,
    normalize_recovered_review,
)
from trader_domain.recovered_primary import RecoveredAccountPosition
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import MarginType, VenuePosition, VenueScope
from trader_domain.venues import InstrumentKey, VenueId

BOOT = "123e4567-e89b-12d3-a456-426614174000"
DOMAIN = "time:[4026531834]"


def horizon(**changes: object) -> ManagementOperationHorizonV1:
    fields: dict[str, object] = {
        "original_request_ref": "recover:17:review:1",
        "issued_utc_ns": 1000,
        "deadline_utc_ns": 10000,
        "issued_mono_ns": 100,
        "deadline_mono_ns": 9100,
        "boot_id": BOOT,
        "time_namespace": DOMAIN,
    }
    fields.update(changes)
    return ManagementOperationHorizonV1.model_validate(fields, strict=True)


def recovered_request(**changes: object) -> RecoveredManagementRequest:
    native = VenuePosition(
        scope=VenueScope(
            book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        ),
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        signed_quantity=Decimal(2),
        qty_unit=QuantityUnit.BASE,
        entry_price=Decimal(100),
        mark_price=Decimal(110),
        liquidation_price=Decimal(50),
        leverage=2,
        margin_type=MarginType.ISOLATED,
        margin_asset="USDT",
        unrealized_pnl=Decimal(20),
        update_time_ms=1,
    )
    action = ReviewV2Position(
        TRADE,
        7,
        ReviewV2Action.CLOSE,
        None,
        None,
        None,
        ExitCategory.THESIS_INVALIDATED,
        (),
    )
    original = management_request()
    request_hash, result_hash = "1" * 64, "4" * 64
    fields: dict[str, object] = {
        "position": RecoveredAccountPosition(TRADE, native, 7, retired=False),
        "action": action,
        "scope": original.scope,
        "delivery_ref": content_id(
            "rvd_", {"request_record_hash": request_hash, "result_record_hash": result_hash}
        ),
        "request_id": original.request_id,
        "request_record_hash": request_hash,
        "dispatch_record_hash": "2" * 64,
        "invocation_record_hash": "3" * 64,
        "result_record_hash": result_hash,
        "horizon": horizon(),
    }
    fields.update(changes)
    return RecoveredManagementRequest.model_validate(fields, strict=True)


def test_original_horizon_has_no_budget_after_expiry_or_reboot() -> None:
    assert NeutralHorizon is ManagementOperationHorizonV1
    original = horizon()
    assert original.remaining_ns(monotonic_ns=101, boot_id=BOOT, time_namespace=DOMAIN) == 8999
    assert original.remaining_ns(monotonic_ns=9100, boot_id=BOOT, time_namespace=DOMAIN) is None
    assert original.remaining_ns(monotonic_ns=99, boot_id=BOOT, time_namespace=DOMAIN) is None
    assert original.remaining_ns(monotonic_ns=101, boot_id="other", time_namespace=DOMAIN) is None
    assert original.remaining_ns(monotonic_ns=101, boot_id=BOOT, time_namespace="other") is None


@pytest.mark.parametrize(
    "changes",
    [
        {"deadline_mono_ns": 9101},
        {"deadline_mono_ns": 100},
        {"deadline_utc_ns": 1000},
        {"issued_mono_ns": True},
        {"v": True},
        {"boot_id": "unknown"},
    ],
)
def test_horizon_refuses_renewed_or_unidentified_bounds(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        horizon(**changes)


def test_legacy_request_preserves_missing_horizon_and_mints_no_entry_history() -> None:
    request = recovered_request(horizon=None)
    payload = request.model_dump(mode="json")
    assert "horizon" not in payload
    assert request.horizon is None
    assert request.intent_id.startswith("ti_")
    assert "strategy_version_id" not in payload
    assert "entry_intent" not in payload
    restored = RecoveredManagementRequest.model_validate_json(request.model_dump_json())
    assert restored == request


def test_original_result_version_and_deadline_are_bound_before_execution() -> None:
    request = recovered_request()
    with pytest.raises(ValidationError, match="actual open position"):
        recovered_request(action=replace(request.action, state_ver=8))
    with pytest.raises(ValidationError, match="original records"):
        recovered_request(result_record_hash="5" * 64)
    with pytest.raises(ValidationError, match="original request"):
        recovered_request(horizon=horizon(deadline_utc_ns=9999, deadline_mono_ns=9099))
    assert recovered_request().intent_id == request.intent_id


def test_price_and_observation_movement_alone_do_not_change_management_identity() -> None:
    request = recovered_request()
    observed = request.position.position.model_copy(
        update={"mark_price": Decimal(111), "update_time_ms": 2}
    )
    later = recovered_request(position=replace(request.position, position=observed))
    assert later.intent_id == request.intent_id


def market_filters() -> ManageFilters:
    return ManageFilters(
        tick=Decimal("0.1"),
        step=Decimal("0.1"),
        min_qty=Decimal(1),
        min_notional=Decimal(0),
        contract_size=None,
    )


def test_original_reduce_advice_becomes_a_close_before_risk_when_remainder_is_dust() -> None:
    request = recovered_request()
    position = replace(
        request.position,
        position=request.position.position.model_copy(
            update={"signed_quantity": Decimal("1.5"), "entry_price": None}
        ),
    )
    advice = replace(request.action, action=ReviewV2Action.REDUCE, reduce_fraction=Decimal("0.75"))
    command = normalize_recovered_review(position, advice, market_filters(), mark=Decimal(110))
    assert command is not None
    assert command.action is ManageAction.CLOSE
    assert command.quantity == Decimal("1.5")
    normalized = recovered_request(position=position, action=advice, final_command=command)
    assert normalized.action.action is ReviewV2Action.REDUCE
    assert normalized.final_command == command
    assert normalized.position.position.entry_price is None
    assert normalized.intent_id != recovered_request(position=position, action=advice).intent_id
    restored = RecoveredManagementRequest.model_validate_json(normalized.model_dump_json())
    assert restored == normalized
    assert restored.intent_id == normalized.intent_id


@pytest.mark.parametrize("action", [ReviewV2Action.CLOSE, ReviewV2Action.REDUCE])
def test_noninvalidated_exit_stays_advice_without_an_executable_command(
    action: ReviewV2Action,
) -> None:
    request = recovered_request()
    advice = replace(
        request.action,
        action=action,
        reduce_fraction=Decimal("0.5") if action is ReviewV2Action.REDUCE else None,
        reason=ExitCategory.TARGET_REACHED,
    )
    assert (
        normalize_recovered_review(request.position, advice, market_filters(), mark=Decimal(110))
        is None
    )


def test_actual_thesis_tightening_does_not_require_a_fabricated_entry_r() -> None:
    request = recovered_request()
    position = replace(
        request.position,
        position=request.position.position.model_copy(update={"entry_price": None}),
        stop_price=Decimal(90),
    )
    thesis = replace(request.action, action=ReviewV2Action.TIGHTEN_STOP, stop_price=Decimal(95))
    command = normalize_recovered_review(position, thesis, market_filters(), mark=Decimal(110))
    assert command is not None
    assert (command.action, command.stop, command.quantity) == (
        ManageAction.TIGHTEN_STOP,
        Decimal(95),
        Decimal(2),
    )
    assert (
        normalize_recovered_review(
            position,
            replace(thesis, reason=ExitCategory.RISK_INCREASE),
            market_filters(),
            mark=Decimal(110),
        )
        is None
    )
