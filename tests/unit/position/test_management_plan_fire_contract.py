"""Actual P10 FIRE-to-management translation, without financial admission claims.

The entry comes from the single production intent_of_plan constructor. Synthetic
first-fill DATA then exercise the real management_intent and ManagedTrade models.
No provider result, Risk approval, FULL receipt or native order is manufactured.
"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.position.plan_fire_case import pending_fire
from tests.unit.position.support import make_filters, make_profile
from trader.positions.manager import ManagedTrade
from trader_domain.canonical_json import canonical_bytes
from trader_domain.manage_eval import management_intent, start_state
from trader_domain.manage_vocab import (
    STYLE_OF,
    ManageAction,
    ManagementIntentState,
    ManageReason,
    ManageStep,
)
from trader_domain.risk_intent import IntentAction, TradeIntent
from trader_domain.risk_money import FundingModel

TRADE_REF = "trd_01JA0000000000000000000000"
ENTRY_CLIENT_ID = "pri-01JA0000000000000000000000"


def _trade() -> ManagedTrade:
    entry = pending_fire().intent
    assert entry.entry_price is not None
    assert entry.protection is not None
    assert entry.protection.stop is not None
    return ManagedTrade(
        trade_ref=TRADE_REF,
        entry=entry,
        profile=make_profile(
            entry_price=entry.entry_price,
            stop=entry.protection.stop.trigger_price,
            quantity=Decimal(10),
        ),
        funding_model=FundingModel.DISCRETE,
        filters=make_filters(),
        fill_ns=entry.created_utc_ns + 1,
        entry_client_id=ENTRY_CLIENT_ID,
    )


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        (ManageAction.CLOSE, IntentAction.CLOSE),
        (ManageAction.REDUCE, IntentAction.REDUCE),
        (ManageAction.TIGHTEN_STOP, IntentAction.MOVE_PROTECTION),
        (ManageAction.ADD_TRAIL, IntentAction.MOVE_PROTECTION),
        (ManageAction.CANCEL_ENTRY, IntentAction.CANCEL_ENTRY),
    ],
)
def test_actual_fire_translates_after_its_entry_deadline_without_entry_authority(
    action: ManageAction, expected: IntentAction
) -> None:
    trade = _trade()
    entry = trade.entry
    original = canonical_bytes(entry.model_dump(mode="json"))
    assert entry.budget_class is not None
    assert entry.authority_size_factor is not None
    assert entry.not_after_utc_ns is not None
    now = entry.not_after_utc_ns + 1
    state = start_state(trade.profile, fill_ns=trade.fill_ns)
    step = ManageStep(
        action=action,
        reason=ManageReason.REVIEW_INVALIDATED,
        category=None,
        style=STYLE_OF[action],
        stop=Decimal(1950) if action is ManageAction.TIGHTEN_STOP else None,
        quantity=None
        if action is ManageAction.CANCEL_ENTRY
        else Decimal(2)
        if action is ManageAction.REDUCE
        else state.quantity,
        activate_price=Decimal(2005) if action is ManageAction.ADD_TRAIL else None,
        callback_rate=Decimal("0.001") if action is ManageAction.ADD_TRAIL else None,
    )
    translated = management_intent(
        entry,
        trade_ref=trade.trade_ref,
        entry_client_id=trade.entry_client_id,
        state=state,
        step=step,
        trigger_ref="actual-review-after-original-entry-deadline",
        now_ns=now,
    )
    view = ManagementIntentState(
        quantity=state.quantity, stop=state.stop, state_ver=state.state_ver
    )
    from_view = management_intent(
        entry,
        trade_ref=trade.trade_ref,
        entry_client_id=trade.entry_client_id,
        state=view,
        step=step,
        trigger_ref="actual-review-after-original-entry-deadline",
        now_ns=now,
    )
    assert canonical_bytes(from_view.model_dump(mode="json")) == canonical_bytes(
        translated.model_dump(mode="json")
    )
    assert from_view.intent_id == translated.intent_id
    assert translated.action is expected
    assert translated.created_utc_ns == now
    assert translated.trade_ref == trade.trade_ref
    assert translated.lineage_id == entry.lineage_id
    assert translated.adapt_set_id == entry.adapt_set_id
    for name in (
        "plan_id",
        "budget_class",
        "authority_size_factor",
        "not_after_utc_ns",
        "fire_ref_price",
        "authority_ref",
        "authority_kind",
        "authority_valid_until_utc_ns",
        "authority_scope",
    ):
        assert getattr(translated, name) is None, name
    # The full original entry remains the parent provenance, including all OP2
    # facts. Translation neither mutates it nor invents a new management deadline.
    assert trade.entry is entry
    assert canonical_bytes(trade.entry.model_dump(mode="json")) == original


def test_actual_fire_validator_still_rejects_orphaned_entry_budget_and_factor() -> None:
    entry = pending_fire().intent
    fields = entry.model_dump(mode="json") | {
        "authority_kind": None,
        "authority_ref": None,
        "authority_valid_until_utc_ns": None,
        "authority_scope": None,
    }
    with pytest.raises(ValidationError, match=r"budget_class.*authority_size_factor"):
        TradeIntent.model_validate(fields)
