"""Original intent identity DATA; no acceptance, fills, ownership or trade creation."""

import pytest

from tests.unit.risk.support import TRADE_ID, make_intent
from trader.store.repos.base import RepositoryConflictError
from trader.store.repos.models import TradeIntentRow
from trader.store.repos.recon_runtime import _native_trade_identity
from trader_domain.risk_intent import (
    IntentAction,
    IntentSchemaError,
    TradeIntent,
    trade_ref_of_intent,
)
from trader_domain.risk_records import canonical_json, content_hash
from trader_domain.venues import venue_of


def original_row(intent: TradeIntent) -> TradeIntentRow:
    return TradeIntentRow(
        intent_id=intent.intent_id,
        book=intent.book,
        venue_id=venue_of(intent.venue),
        venue=intent.venue,
        symbol=intent.symbol,
        reference_symbol=intent.reference_symbol,
        origin=intent.origin.value,
        action=intent.action.value,
        state="RECEIVED",
        strategy_version_id=intent.strategy_version_id,
        trade_ref=intent.trade_ref,
        target_ref=intent.target_ref,
        trigger_ref=intent.trigger_ref,
        leg=intent.leg,
        evidence_refs_json=canonical_json(intent.evidence_refs),
        created_utc_ns=intent.created_utc_ns,
        content_hash=content_hash(intent),
        intent_json=canonical_json(intent),
        ts_utc_ns=intent.created_utc_ns,
    )


@pytest.mark.parametrize("action", [IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT])
def test_new_trade_reference_is_the_original_intent_identity(action: IntentAction) -> None:
    intent = make_intent(action=action)
    before = canonical_json(intent)
    reference = trade_ref_of_intent(intent)
    assert reference == "trd_" + intent.intent_id.removeprefix("ti_")
    if action is IntentAction.ENTER_LONG:
        # Existing version-2 intent golden vector, including its PAPER book and venue.
        assert reference == "trd_J02WC314PP7HE3S7PNVZS58E0F"
    assert _native_trade_identity(original_row(intent)) == reference
    assert canonical_json(intent) == before


def test_existing_trade_reference_is_retained_with_original_op2_fields() -> None:
    intent = make_intent(
        action="ADD",
        trade_ref=TRADE_ID,
        leg=2,
        lineage_id="lin_test",
        plan_id="pln_01JA0000000000000000000000",
        budget_class="NORMAL",
        authority_size_factor="0.5",
        not_after_utc_ns=make_intent().authority_valid_until_utc_ns,
        fire_ref_price="82760.00",
        adapt_set_id="genesis",
    )
    before = canonical_json(intent)
    assert trade_ref_of_intent(intent) == TRADE_ID
    assert _native_trade_identity(original_row(intent)) == TRADE_ID
    assert canonical_json(intent) == before


def test_recon_still_parses_the_original_intent_before_deriving_identity() -> None:
    row = original_row(make_intent())
    changed = TradeIntentRow.model_validate(row.model_dump() | {"intent_json": "{}"})
    with pytest.raises(IntentSchemaError, match="book"):
        _native_trade_identity(changed)


def test_recon_still_refuses_an_original_intent_id_mismatch() -> None:
    row = original_row(make_intent())
    changed = TradeIntentRow.model_validate(
        row.model_dump() | {"intent_id": make_intent(action="ENTER_SHORT").intent_id}
    )
    with pytest.raises(RepositoryConflictError, match="RECON_TRADE_ASSOCIATION_INTENT_CHANGED"):
        _native_trade_identity(changed)
