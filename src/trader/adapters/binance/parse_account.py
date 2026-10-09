"""Parsers of the signed account answers: balances, account, positions, modes, keys.

Owner document: research/binance.md BX-ACC-01 to BX-ACC-11 (account, balance, positionRisk,
accountConfig, symbolConfig, the two mode reads, commissionRate), BX-SEC-05 and BX-SEC-06
(``apiRestrictions`` and the unreliable ``canWithdraw``), BX-DC-18 (unknown enumeration values are
surfaced, new fields are tolerated), EXECUTION.md 10 ("a failed read is never an empty result").
Filled in: Phase 2 (AR-P-02), read side.

How much of each answer binance.md documents, because the parser's strictness follows it:

* ``balance`` v3, ``positionRisk`` v3, ``accountConfig``, ``symbolConfig``, the two mode reads and
  ``apiRestrictions``: the field NAMES are listed (BX-ACC-01 to 07, 10, BX-SEC-05). Fields that the
  model requires and the answer lacks make the whole read fail.
* ``account`` v3: binance.md lists the totals and the per-position keys but NOT the keys of the
  ``assets`` rows (BX-ACC-07). The row keys used here (``walletBalance``, ``availableBalance`` ...)
  are those of the same endpoint family's public reference and are REQUIRES_VERIFICATION; a row
  without them fails the read loudly (BX-PROBE-20 style check by the user's first signed read).
* ``commissionRate``: only the endpoint and its weight are documented (BX-ACC-11, NOT DOCUMENTED
  for the keys); ``symbol``, ``makerCommissionRate`` and ``takerCommissionRate`` are required and
  everything else is ignored.

``canWithdraw`` is parsed because the answer has it, and it is carried as
``AccountConfig.can_withdraw`` with the model's warning: it is an ACCOUNT flag of unknown meaning,
never proof about the key (BX-SEC-06). Nothing in this module reads it as safety evidence.
"""

from collections.abc import Mapping
from typing import Final

from trader.adapters.binance.models import CommissionRate, MultiAssetsMode, PositionMode
from trader.adapters.binance.parsing import (
    ParseContext,
    ParseFailure,
    as_array,
    as_flag,
    as_object,
    optional,
    required,
    strict_flag,
    validated,
)
from trader_domain.exchange_models import (
    AccountConfig,
    AccountSnapshot,
    ApiRestrictions,
    Balance,
    MarginType,
    Position,
    PositionSide,
    SymbolConfig,
)

_UNLIMITED_TEXT: Final = "inf"
"""Binance writes an unlimited ``maxNotionalValue`` as the text INF in some answers; it has no
Decimal form, so it is read as "no limit given" (None) and never as a number."""


def _balance_row(row: object, where: str, *, wallet_key: str) -> Balance:
    obj = as_object(row, where)
    return validated(
        Balance,
        {
            "asset": required(obj, "asset"),
            "wallet_balance": required(obj, wallet_key),
            "available_balance": required(obj, "availableBalance"),
            "cross_wallet_balance": optional(obj, "crossWalletBalance"),
            "cross_unrealized_pnl": optional(obj, "crossUnPnl"),
            "max_withdraw_amount": optional(obj, "maxWithdrawAmount"),
            "margin_available": strict_flag(obj, "marginAvailable"),
            "update_time_ms": optional(obj, "updateTime"),
        },
        where,
    )


def parse_balances(raw: object) -> tuple[Balance, ...]:
    """``GET /fapi/v3/balance`` (BX-ACC-07): one ``Balance`` per row, the wallet key is ``balance``.

    Raises:
        ParseFailure: the answer is not an array of valid rows, or an asset appears twice.
    """
    rows = as_array(raw, "balance")
    balances = tuple(
        _balance_row(row, f"balance[{index}]", wallet_key="balance")
        for index, row in enumerate(rows)
    )
    if len({balance.asset for balance in balances}) != len(balances):
        raise ParseFailure("balance", "duplicate_asset")
    return balances


def parse_account(raw: object, ctx: ParseContext) -> AccountSnapshot:
    """``GET /fapi/v3/account`` (BX-ACC-07): the totals and the ``assets`` rows.

    Raises:
        ParseFailure: a total or the ``assets`` array is missing, or a row is invalid.
    """
    obj = as_object(raw, "account")
    rows = as_array(required(obj, "assets"), "assets")
    balances = tuple(
        _balance_row(row, f"assets[{index}]", wallet_key="walletBalance")
        for index, row in enumerate(rows)
    )
    return validated(
        AccountSnapshot,
        {
            "total_wallet_balance": required(obj, "totalWalletBalance"),
            "total_margin_balance": required(obj, "totalMarginBalance"),
            "available_balance": required(obj, "availableBalance"),
            "total_unrealized_pnl": optional(obj, "totalUnrealizedProfit"),
            "balances": balances,
            "update_time_ms": optional(obj, "updateTime"),
            "as_of_utc_ns": ctx.as_of_utc_ns,
        },
        "account",
    )


def _position_row(row: object, ctx: ParseContext, where: str) -> Position:
    obj = as_object(row, where)
    ctx.note_enum("positionRisk.positionSide", obj.get("positionSide"), PositionSide)
    return validated(
        Position,
        {
            "symbol": required(obj, "symbol"),
            "position_side": required(obj, "positionSide"),
            "position_amount": required(obj, "positionAmt"),
            "entry_price": required(obj, "entryPrice"),
            "mark_price": required(obj, "markPrice"),
            "unrealized_pnl": required(obj, "unRealizedProfit"),
            "liquidation_price": required(obj, "liquidationPrice"),
            "notional": required(obj, "notional"),
            "margin_asset": optional(obj, "marginAsset"),
            "break_even_price": optional(obj, "breakEvenPrice"),
            "isolated_margin": optional(obj, "isolatedMargin"),
            "isolated_wallet": optional(obj, "isolatedWallet"),
            "initial_margin": optional(obj, "initialMargin"),
            "maint_margin": optional(obj, "maintMargin"),
            "position_initial_margin": optional(obj, "positionInitialMargin"),
            "open_order_initial_margin": optional(obj, "openOrderInitialMargin"),
            "adl": optional(obj, "adl"),
            "update_time_ms": required(obj, "updateTime"),
        },
        where,
    )


def parse_positions(raw: object, ctx: ParseContext) -> tuple[Position, ...]:
    """``GET /fapi/v3/positionRisk`` (BX-ACC-06): every row the exchange reports, flat ones too.

    A flat row (``positionAmt`` zero) is a symbol that has only an open order; it is kept, and
    ``Position.is_open`` tells the two apart. An empty array is a valid answer ("none").

    Raises:
        ParseFailure: the answer is not an array of valid rows, or a (symbol, side) repeats.
    """
    rows = as_array(raw, "positionRisk")
    positions = tuple(
        _position_row(row, ctx, f"positionRisk[{index}]") for index, row in enumerate(rows)
    )
    if len({(item.symbol, item.position_side) for item in positions}) != len(positions):
        raise ParseFailure("positionRisk", "duplicate_symbol_and_side")
    return positions


def _required_flag(obj: Mapping[str, object], key: str) -> bool:
    return as_flag(required(obj, key), key)


def parse_account_config(raw: object) -> AccountConfig:
    """``GET /fapi/v1/accountConfig`` (BX-ACC-10).

    Raises:
        ParseFailure: a documented key is missing or has the wrong type.
    """
    obj = as_object(raw, "accountConfig")
    return validated(
        AccountConfig,
        {
            "fee_tier": required(obj, "feeTier"),
            "can_trade": _required_flag(obj, "canTrade"),
            "can_deposit": _required_flag(obj, "canDeposit"),
            "can_withdraw": _required_flag(obj, "canWithdraw"),
            "dual_side_position": _required_flag(obj, "dualSidePosition"),
            "multi_assets_margin": _required_flag(obj, "multiAssetsMargin"),
            "trade_group_id": obj.get("tradeGroupId"),
            "update_time_ms": optional(obj, "updateTime"),
        },
        "accountConfig",
    )


def _max_notional(obj: Mapping[str, object]) -> object | None:
    value = optional(obj, "maxNotionalValue")
    if isinstance(value, str) and value.strip().casefold() == _UNLIMITED_TEXT:
        return None
    return value


def _symbol_config_row(row: object, ctx: ParseContext, where: str) -> SymbolConfig:
    obj = as_object(row, where)
    ctx.note_enum("symbolConfig.marginType", obj.get("marginType"), MarginType)
    auto_add = optional(obj, "isAutoAddMargin")
    return validated(
        SymbolConfig,
        {
            "symbol": required(obj, "symbol"),
            "margin_type": required(obj, "marginType"),
            "leverage": required(obj, "leverage"),
            "is_auto_add_margin": None if auto_add is None else as_flag(auto_add, where),
            "max_notional_value": _max_notional(obj),
        },
        where,
    )


def parse_symbol_configs(raw: object, ctx: ParseContext) -> tuple[SymbolConfig, ...]:
    """``GET /fapi/v1/symbolConfig`` (BX-ACC-03): margin type and leverage per symbol.

    Raises:
        ParseFailure: the answer is not an array of valid rows, or a symbol appears twice.
    """
    rows = as_array(raw, "symbolConfig")
    configs = tuple(
        _symbol_config_row(row, ctx, f"symbolConfig[{index}]") for index, row in enumerate(rows)
    )
    if len({config.symbol for config in configs}) != len(configs):
        raise ParseFailure("symbolConfig", "duplicate_symbol")
    return configs


def parse_position_mode(raw: object) -> PositionMode:
    """``GET /fapi/v1/positionSide/dual`` (BX-ACC-01): ``dualSidePosition`` true is hedge mode.

    Raises:
        ParseFailure: the key is missing or not a boolean.
    """
    obj = as_object(raw, "positionMode")
    return validated(
        PositionMode,
        {"dual_side_position": _required_flag(obj, "dualSidePosition")},
        "positionMode",
    )


def parse_multi_assets_mode(raw: object) -> MultiAssetsMode:
    """``GET /fapi/v1/multiAssetsMargin`` (BX-ACC-02): ``multiAssetsMargin`` true is Multi-Assets.

    Raises:
        ParseFailure: the key is missing or not a boolean.
    """
    obj = as_object(raw, "multiAssetsMode")
    return validated(
        MultiAssetsMode,
        {"multi_assets_margin": _required_flag(obj, "multiAssetsMargin")},
        "multiAssetsMode",
    )


def parse_commission_rate(raw: object) -> CommissionRate:
    """``GET /fapi/v1/commissionRate`` (BX-ACC-11; the keys are NOT DOCUMENTED, RV).

    Raises:
        ParseFailure: ``symbol``, ``makerCommissionRate`` or ``takerCommissionRate`` is missing.
    """
    obj = as_object(raw, "commissionRate")
    return validated(
        CommissionRate,
        {
            "symbol": required(obj, "symbol"),
            "maker_commission_rate": required(obj, "makerCommissionRate"),
            "taker_commission_rate": required(obj, "takerCommissionRate"),
        },
        "commissionRate",
    )


def parse_api_restrictions(raw: object) -> ApiRestrictions:
    """``GET /sapi/v1/account/apiRestrictions`` (BX-SEC-05, BX-DC-14).

    Every flag is True, False or None (the answer did not say). A flag that is present and is not
    a JSON boolean fails the read: no text is guessed at. Nothing is inferred from a missing flag,
    so ``ApiRestrictions.withdrawal_disabled`` stays False unless the three withdrawal and
    transfer flags are all explicitly false. ``canWithdraw`` of the futures account plays no part
    (BX-SEC-06).

    Raises:
        ParseFailure: the answer is not an object, or a flag is present and not a boolean.
    """
    obj = as_object(raw, "apiRestrictions")
    return validated(
        ApiRestrictions,
        {
            "ip_restrict": strict_flag(obj, "ipRestrict"),
            "create_time_ms": optional(obj, "createTime"),
            "enable_reading": strict_flag(obj, "enableReading"),
            "enable_withdrawals": strict_flag(obj, "enableWithdrawals"),
            "enable_internal_transfer": strict_flag(obj, "enableInternalTransfer"),
            "permits_universal_transfer": strict_flag(obj, "permitsUniversalTransfer"),
            "enable_futures": strict_flag(obj, "enableFutures"),
            "enable_margin": strict_flag(obj, "enableMargin"),
            "enable_spot_and_margin_trading": strict_flag(obj, "enableSpotAndMarginTrading"),
            "enable_vanilla_options": strict_flag(obj, "enableVanillaOptions"),
            "enable_portfolio_margin_trading": strict_flag(obj, "enablePortfolioMarginTrading"),
        },
        "apiRestrictions",
    )
