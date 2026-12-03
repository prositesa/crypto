"""Original single-target cancel request parity over declared model DATA.

No approval, managed trade, profile, horizon, receipt or execution is made here.
PAPER and BACKTEST operands are constructed in their own native books. The old
PAPER six-field body is an independent byte oracle; these are not runtime proofs.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.unit.risk.support import make_intent
from trader.execution.protection import ProtectionError, book_letter
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_plan import plan_entry_cancel, plan_management_entry_cancel
from trader_domain.guard_wire import GateEffect, GateEnvelope, GateOrigin
from trader_domain.manage_eval import management_intent
from trader_domain.manage_vocab import (
    STYLE_OF,
    ManageAction,
    ManagementIntentState,
    ManageReason,
    ManageStep,
)
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.venue_models import (
    CancelRequest,
    OrderRequest,
    OrderStore,
    OrderType,
    RespType,
    StpMode,
    Tif,
    VenueScope,
)
from trader_domain.venues import venue_of


def _case(
    book: RiskBook,
    *,
    action: ManageAction = ManageAction.CANCEL_ENTRY,
    symbol: str = "BTCUSDT",
) -> tuple[OrderRequest, TradeIntent, ManageStep]:
    entry = make_intent(
        book=book, origin=IntentOrigin.MANUAL, symbol=symbol, reference_symbol=symbol
    )
    assert entry.entry_price is not None
    assert entry.protection is not None
    assert entry.protection.stop is not None
    scope = VenueScope(book=book, venue_id=venue_of(entry.venue), segment=entry.venue)
    dispatch = DispatchKey(entry.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    letter = BookLetter.PAPER if book is RiskBook.PAPER else BookLetter.BACKTEST
    original = OrderRequest(
        scope=scope,
        key=entry.instrument_key,
        dispatch_key=dispatch,
        envelope=GateEnvelope(
            origin=GateOrigin.MANUAL,
            effect=GateEffect.RISK_INCREASING,
            reference_symbol=entry.reference_symbol,
            authority_ref=None,
            authority_kind=None,
            declared_stop=entry.protection.stop.trigger_price,
            worst_entry_price=entry.entry_price,
            target_leverage=None,
            margin_type=None,
            ceiling_set_sha256="a" * 64,
            guard_facts_sha256="b" * 64,
            facts_seq=1,
            mark_event_ms=entry.created_utc_ns // 1_000_000,
            bracket_sha256="c" * 64,
        ),
        client_id=client_id(dispatch, ClientIdRole.MAN, letter, entry.venue, 0),
        side=Side.BUY,
        stp=StpMode.EXPIRE_TAKER,
        resp_type=RespType.RESULT,
        order_type=OrderType.LIMIT,
        quantity=Decimal(10),
        price=entry.entry_price,
        tif=Tif.GTC,
        good_till_date_ms=None,
        reduce_only=False,
    )
    state = ManagementIntentState(
        quantity=original.quantity, stop=entry.protection.stop.trigger_price, state_ver=0
    )
    step = ManageStep(
        action=action,
        reason=ManageReason.TIME_STOP_HIT,
        category=None,
        style=STYLE_OF[action],
        stop=None,
        quantity=None if action is ManageAction.CANCEL_ENTRY else original.quantity,
        activate_price=None,
        callback_rate=None,
    )
    intent = management_intent(
        entry,
        trade_ref="trd_01JA0000000000000000000000",
        entry_client_id=original.client_id,
        state=state,
        step=step,
        trigger_ref="declared-original-entry-cancel",
        now_ns=entry.created_utc_ns + 1,
    )
    return original, intent, step


def _original_request(original: OrderRequest, **changes: object) -> OrderRequest:
    fields = {name: getattr(original, name) for name in OrderRequest.model_fields}
    return OrderRequest.model_validate(fields | changes, strict=True)


def _changed_intent(original: TradeIntent, **changes: object) -> TradeIntent:
    fields = {name: getattr(original, name) for name in TradeIntent.model_fields}
    return TradeIntent.model_validate(fields | changes, strict=True)


def _legacy_cancel(original: OrderRequest, dispatch: DispatchKey) -> CancelRequest:
    """The original Rootd177 PAPER builder; no call to either new factory."""
    return CancelRequest(
        scope=original.scope,
        key=original.key,
        dispatch_key=dispatch,
        client_id=original.client_id,
        venue_order_id=None,
        store=OrderStore.ORDER,
    )


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.BACKTEST])
def test_raw_entry_cancel_matches_original_target_bytes(book: RiskBook) -> None:
    original, _management, _step = _case(book)
    # The existing zero-fill producer retains its PRIMARY intent id for this
    # cancel key. The raw helper must preserve that actual caller-supplied key.
    dispatch = DispatchKey(original.dispatch_key.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0)
    expected = _legacy_cancel(original, dispatch)
    actual = plan_entry_cancel(
        scope=original.scope,
        key=original.key,
        dispatch_key=dispatch,
        entry_client_id=original.client_id,
    )
    assert canonical_bytes(actual.model_dump(mode="json")) == canonical_bytes(
        expected.model_dump(mode="json")
    )
    assert actual.client_id == original.client_id
    assert actual.venue_order_id is None
    assert actual.store is OrderStore.ORDER


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.BACKTEST])
def test_management_cancel_uses_real_intent_and_same_original_target(book: RiskBook) -> None:
    original, intent, step = _case(book)
    before = canonical_bytes(original.model_dump(mode="json"))
    dispatch = DispatchKey(intent.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0)
    expected = _legacy_cancel(original, dispatch)
    actual = plan_management_entry_cancel(original_request=original, intent=intent, step=step)
    assert canonical_bytes(actual.model_dump(mode="json")) == canonical_bytes(
        expected.model_dump(mode="json")
    )
    assert actual.dispatch_key.intent_id == intent.intent_id
    assert actual.client_id == intent.target_ref
    assert actual.client_id == original.client_id
    assert before == canonical_bytes(original.model_dump(mode="json"))
    if book is RiskBook.BACKTEST:
        with pytest.raises(ProtectionError, match="PROTECTION_BOOK_REFUSED"):
            book_letter(book)


def test_raw_entry_cancel_rejects_other_dispatch_purposes() -> None:
    original, _intent, _step = _case(RiskBook.PAPER)
    with pytest.raises(ValueError, match="ENTRY_CANCEL_PURPOSE_REQUIRED"):
        plan_entry_cancel(
            scope=original.scope,
            key=original.key,
            dispatch_key=original.dispatch_key,
            entry_client_id=original.client_id,
        )


@pytest.mark.parametrize(
    ("mismatch", "code"),
    [
        ("action", "MANAGEMENT_CANCEL_ENTRY_ACTION_MISMATCH"),
        ("step", "MANAGEMENT_CANCEL_ENTRY_FACTS_REQUIRED"),
        ("target", "MANAGEMENT_CANCEL_ENTRY_TARGET_MISMATCH"),
        ("book", "MANAGEMENT_CANCEL_ENTRY_TARGET_MISMATCH"),
        ("key", "MANAGEMENT_CANCEL_ENTRY_TARGET_MISMATCH"),
        ("purpose", "MANAGEMENT_CANCEL_ENTRY_FACTS_REQUIRED"),
        ("reduce_only", "MANAGEMENT_CANCEL_ENTRY_FACTS_REQUIRED"),
        ("envelope", "MANAGEMENT_CANCEL_ENTRY_FACTS_REQUIRED"),
    ],
)
def test_management_cancel_rejects_mismatched_actual_operands(mismatch: str, code: str) -> None:
    original, intent, step = _case(RiskBook.PAPER)
    if mismatch == "action":
        _other, intent, _step = _case(RiskBook.PAPER, action=ManageAction.CLOSE)
    elif mismatch == "step":
        _other, _intent, step = _case(RiskBook.PAPER, action=ManageAction.CLOSE)
    elif mismatch == "target":
        other, _other_intent, _step = _case(RiskBook.PAPER, symbol="ETHUSDT")
        intent = _changed_intent(intent, target_ref=other.client_id)
    elif mismatch == "book":
        _other, intent, _step = _case(RiskBook.BACKTEST)
    elif mismatch == "key":
        _other, other_intent, _step = _case(RiskBook.PAPER, symbol="ETHUSDT")
        intent = _changed_intent(other_intent, target_ref=original.client_id)
    elif mismatch == "purpose":
        dispatch = DispatchKey(original.dispatch_key.intent_id, DispatchPurpose.PROTECT_STOP, 0, 0)
        original = _original_request(
            original,
            dispatch_key=dispatch,
            client_id=client_id(
                dispatch, ClientIdRole.STP, BookLetter.PAPER, original.key.segment, 0
            ),
        )
    elif mismatch == "reduce_only":
        original = _original_request(original, reduce_only=True)
    else:
        assert mismatch == "envelope"
        original = _original_request(original, envelope=None)
    with pytest.raises(ValueError, match=code):
        plan_management_entry_cancel(original_request=original, intent=intent, step=step)
