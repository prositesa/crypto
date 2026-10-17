class PoolBalance(_Input):
    """One margin pool: a listing segment and an asset (USDT, USDC, BTC, ...), as the account
    reports it.

    ``wallet_balance`` excludes unrealised PnL, ``margin_balance`` includes it and
    ``available_balance`` is what a new order may still use. Equity for sizing takes the smaller
    of wallet and margin balance per pool (plan task R7).
    """

    venue: ContractVenue
    asset: Asset
    wallet_balance: Number
    margin_balance: Number
    available_balance: Number


class HeldPosition(_Input):
    """One open position (one-way mode: one per instrument), with what the exchange says of it.

    ``quantity`` is the size without sign, in the quantity unit of the segment (the base coin on
    USD-M and Bybit linear, contracts on COIN-M and OKX swap); ``direction`` gives the sign.
    ``liquidation_price`` is the exchange's estimate, None when it reports none.
    ``isolated_wallet`` is the margin of an ISOLATED position and None under CROSSED.
    ``stop_price`` is the protective stop the program knows of, None when there is none (the
    engine then counts the stress loss as its risk, plan task R7). ``trade_ref`` is the program's
    trade, None for a position the program did not open.
    """

    symbol: Symbol
    venue: ContractVenue
    direction: Side
    quantity: Positive
    entry_price: Positive
    liquidation_price: Positive | None
    margin_type: MarginPreference
    leverage: LeverageCap
    isolated_wallet: Number | None
    margin_asset: Asset
    stop_price: Positive | None
    trade_ref: TradeId | None

    @model_validator(mode="after")
    def _wallet_of_isolated(self) -> Self:
        if (self.margin_type is MarginType.ISOLATED) != (self.isolated_wallet is not None):
            raise ValueError("an isolated wallet is given exactly for an ISOLATED position")
        return self

    @property
    def key(self) -> InstrumentKey:
        """The instrument of the position."""
        return InstrumentKey(self.venue, self.symbol)


class WorkingEntryState(StrEnum):
    """What is known of a resting entry order: it works, or its state is not known (it counts
    against the open-position limit either way, plan task R7)."""

    WORKING = "WORKING"
    UNKNOWN = "UNKNOWN"


class WorkingEntry(_Input):
    """A resting LIMIT entry order that has not filled (yet): it may still add exposure."""

    symbol: Symbol
    venue: ContractVenue
    direction: Side
    quantity: Positive
    price: Positive
    stop_price: Positive | None
    client_order_id: Identifier
    trade_ref: TradeId | None
    state: WorkingEntryState

    @property
    def key(self) -> InstrumentKey:
        """The instrument of the order."""
        return InstrumentKey(self.venue, self.symbol)


class ReservationView(_Input):
    """A reservation the engine made for an approved entry that has not reached the book yet.

    It counts against every cap like a position until it is released, filled or expired (plan
    task R11); ``dispatched`` is True once Phase 5 sent the order. ``trade_ref`` is the trade the
    reservation belongs to, None while no trade id names it: the first reservation of a trade binds
    the trade to its listing segment (``venue_binding_code``, multi-venue task MV1).
    """

    reservation_id: Reference
    intent_id: IntentId
    book: RiskBook
    symbol: Symbol
    venue: ContractVenue
    trade_ref: TradeId | None
    direction: Side
    quantity: Positive
    entry_price: Positive
    stop_price: Positive
    margin_asset: Asset
    margin: Positive
    valid_until_utc_ns: TimeNs
    dispatched: StrictBool

    @property
    def key(self) -> InstrumentKey:
        """The instrument of the reserved entry."""
        return InstrumentKey(self.venue, self.symbol)


class AccountModes(_Input):
    """The modes of one venue's account that the engine trades under (multi-venue task MV1).

    ``one_way`` is True when the account holds one position per instrument (no hedge mode);
    ``single_asset_ok`` is True when the margin of one pool cannot be taken by another asset's
    losses (no multi-asset margin across pools); ``trading_locked`` is True when the venue has
    locked trading through the API for the account. None is not known: the engine refuses an
    entry (``RISK.ACCOUNT_MODE_UNSUPPORTED`` for the first two, decision D-10; the lock is an
    exchange restriction). Each venue's adapter maps its own fields onto these three (Bybit and
    OKX in the multi-venue tasks MV9 and MV10); ``of_flags`` maps the flags of an account that
    reports a hedge-mode flag, a multi-asset margin flag and an API trading lock (USD-M and
    COIN-M: ``dualSidePosition``, ``multiAssetsMargin`` and the ``apiTradingStatus`` lock).
    """

    one_way: StrictBool | None
    single_asset_ok: StrictBool | None
    trading_locked: StrictBool | None

    @classmethod
    def of_flags(
        cls,
        *,
        hedge_mode: bool | None,
        multi_assets_margin: bool | None,
        api_trading_locked: bool | None,
    ) -> Self:
        """The modes of an account from its hedge-mode, multi-asset margin and API lock flags:
        ``one_way`` is not hedge mode, ``single_asset_ok`` is not multi-asset margin, and an
        unknown flag stays unknown."""
        return cls(
            one_way=None if hedge_mode is None else not hedge_mode,
            single_asset_ok=None if multi_assets_margin is None else not multi_assets_margin,
            trading_locked=api_trading_locked,
        )


class AccountState(_Input):
    """The account of a book on ONE venue at one moment (hand-off H5-04; multi-venue task MV1):
    pools, positions, working entries.

    ``venue_id`` names the venue (one key, one wallet, one reconciliation); every pool, position
    and working entry is of one of that venue's listing segments (``venues.SEGMENTS_OF``): an
    account never holds another venue's pool. ``durable`` is True for an account that outlives the
    process (a real exchange account or the Phase 13 paper ledger): its risk state must be RESTORED
    before an entry (decision D-01). ``reconciled`` is True when the account matches the exchange.
    ``modes`` are the account modes (``AccountModes``; None inside it is not known).
    """

    as_of_utc_ns: TimeNs
    venue_id: VenueId
    durable: StrictBool
    reconciled: StrictBool
    pools: tuple[PoolBalance, ...]
    positions: tuple[HeldPosition, ...]
    working_entries: tuple[WorkingEntry, ...]
    modes: AccountModes

    @model_validator(mode="after")
    def _one_venue_one_of_each(self) -> Self:
        own = SEGMENTS_OF[self.venue_id]
        rows: list[ContractVenue] = [pool.venue for pool in self.pools]
        rows += [position.venue for position in self.positions]
        rows += [entry.venue for entry in self.working_entries]
        if any(segment not in own for segment in rows):
            raise ValueError("a pool, position or entry belongs to another venue's segment")
        _distinct(((pool.venue, pool.asset) for pool in self.pools), "a margin pool")
        _distinct((position.key for position in self.positions), "a position instrument")
        _distinct((entry.client_order_id for entry in self.working_entries), "a client order id")
        return self

    def position(self, key: InstrumentKey) -> HeldPosition | None:
        """The open position on the instrument ``key``, or None when the account is flat there."""
        return next((item for item in self.positions if item.key == key), None)

    def pool(self, venue: ContractVenue, asset: str) -> PoolBalance | None:
        """The margin pool of ``asset`` on the segment ``venue``, or None when the account has
        none."""
        return next(
            (item for item in self.pools if item.venue is venue and item.asset == asset), None
        )


class ReconciliationStatus(StrEnum):
    """Where the reconciliation with the exchange stands (RECONCILIATION.md)."""

    CLEAN = "CLEAN"
    PENDING = "PENDING"
    FAILED = "FAILED"


class OperatingFacts(_Input):
    """The state of the machine around the engine that is not of one venue; each fact maps to a
    no-trade code (plan R10). The facts of each venue are ``VenueOperatingFacts`` (multi-venue
    task MV1).

    None is not known, which the engine reads as failing.
    """

    as_of_utc_ns: TimeNs
    ai_available: StrictBool | None
    db_ok: StrictBool | None
    audit_ok: StrictBool | None
    malformed_ai_response: StrictBool | None


class VenueOperatingFacts(_Input):
    """The state of one venue's link and account around the engine (multi-venue task MV1); each
    fact maps to a no-trade code (plan R10) on that venue only.

    None is not known, which the engine reads as failing. ``unknown_position_symbols`` are the
    venue's own symbols whose position state is not known (the key is the venue and its symbol,
    as Phase 5 locks per venue and symbol). ``live_lock_passed`` is the software live lock of this
    venue (``phase.live_requires`` and the venue's licence row, decision D-15; multi-venue plan
    4.6).
    """

    as_of_utc_ns: TimeNs
    venue_id: VenueId
    network_down: StrictBool | None
    exchange_degraded: StrictBool | None
    exchange_inconsistent: StrictBool | None
    reconciliation: ReconciliationStatus | None
    unknown_position_symbols: tuple[Symbol, ...]
    clock_usable: StrictBool | None
    withdrawal_permission_detected: StrictBool | None
    live_lock_passed: StrictBool | None

    @model_validator(mode="after")
    def _distinct_symbols(self) -> Self:
        _distinct(self.unknown_position_symbols, "an unknown position symbol")
        return self

    def position_unknown(self, key: InstrumentKey) -> bool:
        """True when the position state of the instrument ``key`` of this venue is not known."""
        return venue_of(key.segment) is self.venue_id and key.symbol in set(
            self.unknown_position_symbols
        )
