"""Parsers of the two COIN-M answers that decide ``BX-DC-13.coinm_flat``: positions and orders.

Owner document: research/binance.md BX-ACC-01 and fact 9 (since 2026-06-30 USD-M and COIN-M share
the position mode, one IP weight pool and one order pool, so the preflight must see that the COIN-M
side is flat), BX-DC-13, BX-DC-18 (an unknown enumeration value is surfaced, new fields are
tolerated), EXECUTION.md 10 ("a failed read is never an empty result").
Filled in: Phase 2 (AR-P-02), read side.

How much is read, and why so little: the verdict is "is there a position, is there a working
order". ``positionAmt`` and the symbol of a position row, and the symbol of an order row, decide
it; everything else the rows carry (prices, margins, leverage) is dropped on purpose. A row that
lacks what the verdict needs, or whose quantity is not a decimal number, fails the whole read: the
caller then has no answer and the check is UNKNOWN, never a pass. The keys are those of the
official page and of Binance's own connector models (``symbol``, ``positionAmt``, ``positionSide``;
``symbol``, ``orderId``, ``positionSide``); the endpoints row in ``endpoints`` has the URLs. No
answer of the real COIN-M host has been seen by any agent (no agent has a key), so the bodies in
the tests are SYNTHETIC.

An empty array is a valid answer for either call ("none"). Duplicate rows are not refused: every
row with a quantity counts, so a repeated row cannot hide one.
"""

from trader.adapters.binance.parsing import (
    ParseContext,
    as_array,
    as_object,
    optional,
    required,
    validated,
)
from trader_domain.exchange_models import CoinMHoldings, CoinMOrder, CoinMPosition, PositionSide

_FIELD_POSITION_SIDE = "coinM.positionSide"
"""The field name under which a ``positionSide`` this code does not know is noted (BX-DC-18)."""


def _position_row(row: object, ctx: ParseContext, where: str) -> CoinMPosition:
    obj = as_object(row, where)
    ctx.note_enum(_FIELD_POSITION_SIDE, obj.get("positionSide"), PositionSide)
    return validated(
        CoinMPosition,
        {
            "symbol": required(obj, "symbol"),
            "position_side": optional(obj, "positionSide"),
            "position_amount": required(obj, "positionAmt"),
        },
        where,
    )


def _order_row(row: object, ctx: ParseContext, where: str) -> CoinMOrder:
    obj = as_object(row, where)
    ctx.note_enum(_FIELD_POSITION_SIDE, obj.get("positionSide"), PositionSide)
    return validated(
        CoinMOrder,
        {
            "symbol": required(obj, "symbol"),
            "order_id": optional(obj, "orderId"),
            "position_side": optional(obj, "positionSide"),
        },
        where,
    )


def parse_coin_m_positions(raw: object, ctx: ParseContext) -> tuple[CoinMPosition, ...]:
    """``GET /dapi/v1/positionRisk``: one ``CoinMPosition`` per row, flat rows included.

    Raises:
        ParseFailure: the answer is not an array of objects that each have a ``symbol`` and a
            ``positionAmt`` that is a decimal number.
    """
    rows = as_array(raw, "coinMPositionRisk")
    return tuple(
        _position_row(row, ctx, f"coinMPositionRisk[{index}]") for index, row in enumerate(rows)
    )


def parse_coin_m_orders(raw: object, ctx: ParseContext) -> tuple[CoinMOrder, ...]:
    """``GET /dapi/v1/openOrders``: one ``CoinMOrder`` per row (every row is a working order).

    Raises:
        ParseFailure: the answer is not an array of objects that each have a ``symbol``.
    """
    rows = as_array(raw, "coinMOpenOrders")
    return tuple(
        _order_row(row, ctx, f"coinMOpenOrders[{index}]") for index, row in enumerate(rows)
    )


def parse_coin_m_holdings(
    positions_raw: object, orders_raw: object, ctx: ParseContext
) -> CoinMHoldings:
    """Both answers as one ``CoinMHoldings``, stamped with the time of the read.

    Raises:
        ParseFailure: either answer does not have the shape described above.
    """
    return CoinMHoldings(
        positions=parse_coin_m_positions(positions_raw, ctx),
        working_orders=parse_coin_m_orders(orders_raw, ctx),
        as_of_utc_ns=ctx.as_of_utc_ns,
    )
