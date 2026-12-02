"""Bounded ownership/codec DATA controls, not a native Source admission claim.

The shared case actually runs VenueCore entry/stop matching. Its explicit E2
TradeRecord DATA is never issued as a checkpoint, PRIMARY, or Risk receipt here.
The genuine known-entry management witness exercises the complete producer.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.risk.input_support import make_position
from tests.unit.risk.test_paper_native_issuer import _source
from tests.unit.store import test_paper_protection_checkpoint as native_cases
from trader.store.repos import paper_protection as protection
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import PositionDirection
from trader_domain.exec_machine import TradeRecord, TradeState
from trader_domain.paper_financial import _owned_paper_trade_ref
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_records import plain_object
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection

physical_writer = native_cases.physical_writer
__all__ = ["physical_writer"]


def _trade_json(trades: tuple[TradeRecord, ...]) -> str:
    return canonical_bytes(
        loads_strict(TypeAdapter(tuple[TradeRecord, ...]).dump_json(trades))
    ).decode("ascii")


def test_actual_own_fill_identity_does_not_require_a_verified_stop(
    physical_writer: WriterConnection,
) -> None:
    case = native_cases._native_cover()
    image = replace(
        case.image,
        status="UNKNOWN",
        algo=None,
        trade=replace(
            case.image.trade,
            state=TradeState.OPEN_UNPROTECTED,
            protection_verified_mono_ns=None,
        ),
    )
    engine = case.engine.model_copy(update={"algos": ()})
    assert (
        protection._owned_trade_at_position(physical_writer, image, case.fills, engine)
        is image.trade
    )


@pytest.mark.parametrize("missing", ["fills", "quantity", "closed", "reduced", "side"])
def test_absent_or_changed_current_ownership_is_unknown(
    physical_writer: WriterConnection, missing: str
) -> None:
    case = native_cases._native_cover()
    image, fills, engine = case.image, case.fills, case.engine
    if missing == "fills":
        fills = ()
    elif missing == "quantity":
        engine = engine.model_copy(update={"quantity": Decimal(2)})
    elif missing == "closed":
        image = replace(image, trade=replace(image.trade, state=TradeState.CLOSED))
    elif missing == "reduced":
        image = replace(image, trade=replace(image.trade, reduced_quantity=Decimal(1)))
    else:
        engine = engine.model_copy(update={"quantity": Decimal(-1)})
    assert protection._owned_trade_at_position(physical_writer, image, fills, engine) is None


def test_actual_flat_native_fill_window_has_no_open_trade_identity(
    physical_writer: WriterConnection,
) -> None:
    case = native_cases._native_cover(triggered=True)
    assert (
        protection._owned_trade_at_position(physical_writer, case.image, case.fills, case.engine)
        is None
    )


def test_legacy_source_bytes_exclude_unknown_owned_trades() -> None:
    source = _source()
    body = plain_object(loads_strict(source.model_dump_json().encode("ascii")))
    raw = canonical_bytes(body)
    assert source.owned_trades == ()
    assert "owned_trades_json" not in body
    explicit_none = NativePaperSourceV2.model_validate_json(
        canonical_bytes({**body, "owned_trades_json": None}), strict=True
    )
    assert canonical_bytes(loads_strict(explicit_none.model_dump_json().encode("ascii"))) == raw
    assert (
        explicit_none.economic_source.model_dump_json() == source.economic_source.model_dump_json()
    )


def test_existing_trade_record_codec_roundtrip_preserves_original_economic_bytes() -> None:
    source = _source()
    trade = native_cases._native_cover().image.trade
    entered = NativePaperSourceV2.model_validate_json(
        canonical_bytes(
            {
                **plain_object(loads_strict(source.model_dump_json().encode("ascii"))),
                "owned_trades_json": _trade_json((trade,)),
            }
        ),
        strict=True,
    )
    assert entered.owned_trades == (trade,)
    assert entered.economic_source.model_dump_json() == source.economic_source.model_dump_json()
    assert (
        NativePaperSourceV2.model_validate_json(entered.model_dump_json(), strict=True) == entered
    )


@pytest.mark.parametrize("changed", ["noncanonical", "duplicate", "flat"])
def test_owned_trade_codec_keeps_unknown_or_ambiguous_data_out(changed: str) -> None:
    source = _source()
    trade = native_cases._native_cover().image.trade
    text = _trade_json((trade,))
    if changed == "noncanonical":
        text += " "
    elif changed == "duplicate":
        text = _trade_json((trade, trade))
    else:
        text = _trade_json((native_cases._native_cover(triggered=True).image.trade,))
    with pytest.raises(ValidationError, match="canonical unique actual open trades"):
        NativePaperSourceV2.model_validate_json(
            canonical_bytes(
                {
                    **plain_object(loads_strict(source.model_dump_json().encode("ascii"))),
                    "owned_trades_json": text,
                }
            ),
            strict=True,
        )


@pytest.mark.parametrize(
    "changed", ["none", "quantity", "direction", "symbol", "venue", "duplicate"]
)
def test_projection_requires_complete_unique_current_position_binding(changed: str) -> None:
    trade = native_cases._native_cover().image.trade
    position = make_position(quantity=trade.open_quantity, trade_ref=None)
    assert _owned_paper_trade_ref(VenueId.BINANCE, position, (trade,)) == trade.trade_id
    trades: tuple[TradeRecord, ...] = (trade,)
    venue = VenueId.BINANCE
    if changed == "none":
        trades = ()
    elif changed == "quantity":
        position = position.model_copy(update={"quantity": Decimal(2)})
    elif changed == "direction":
        position = position.model_copy(update={"direction": PositionDirection.SHORT})
    elif changed == "symbol":
        position = position.model_copy(update={"symbol": "ETHUSDT"})
    elif changed == "venue":
        venue = VenueId.BYBIT
    else:
        trades = (trade, trade)
    assert _owned_paper_trade_ref(venue, position, trades) is None
