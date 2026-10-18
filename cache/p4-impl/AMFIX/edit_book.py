from pathlib import Path

p = Path("src/trader_domain/risk_book.py")
t = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global t
    assert t.count(old) == 1, old[:80]
    t = t.replace(old, new)


rep(
    "from trader_domain.risk_money import MONEY_QUANTUM\n",
    "from trader_domain.risk_money import MONEY_QUANTUM, assumed_price, cost_to_open\n",
)
rep(
    "from trader_domain.venues import CoinKey, InstrumentKey, VenueId, coin_key, venue_of\n",
    "from trader_domain.venues import (\n    CoinKey,\n    InstrumentKey,\n    MarginModel,\n"
    "    VenueId,\n    coin_key,\n    venue_of,\n)\n",
)
rep(
    '_LIMIT: Final = "risk.limits."\n',
    '_LIMIT: Final = "risk.limits."\n'
    "_COST_ROWS: Final = frozenset({MarginModel.BINANCE_USDM, MarginModel.BINANCE_COINM})\n"
    '"""The margin models with a cost-to-open row (task R4\'s ``cost_to_open``)."""\n',
)
rep(
    '''    """What ``cap_headroom`` sizes: the CANDIDATE row of one unit of quantity
    (``candidate_unit``), the quantity step, the entry fee rate and the available USD of its pool
    (``pool_available_usd``; None when the account has no such pool).

    Raises (on construction):
        BookError: CALC_FAILURE for a row that is not a CANDIDATE, a step not above zero or a
            negative available balance or fee rate.
    """

    unit: Exposure
    step: Decimal
    entry_fee_rate: Decimal
    pool_available: Decimal | None

    def __post_init__(self) -> None:
        """Check the candidate."""
        if self.unit.kind is not ExposureKind.CANDIDATE:
            raise _failure("the unit row is a CANDIDATE")
        _positive(self.step, "the step")
        _not_negative(self.entry_fee_rate, "the entry fee rate")
''',
    '''    """What ``cap_headroom`` sizes: the CANDIDATE row of one unit of quantity
    (``candidate_unit``), the quantity step, the entry fee rate, the available USD of its pool
    (``pool_available_usd``; None when the account has no such pool), and the two amounts of one
    unit that do not depend on the leverage task R6 chooses after the caps: ``unit_stress_bound``,
    the unit's stress loss at its largest (``|N| x min(s, 1) + taker x |N|``: the ISOLATED loss at
    leverage 1, and the CROSSED loss), and ``unit_pool_cost``, what one unit takes from the pool
    at leverage 1 (``cost_to_open`` plus the entry fee, USD).

    Raises (on construction):
        BookError: CALC_FAILURE for a row that is not a CANDIDATE, a step not above zero or a
            negative available balance, fee rate, stress bound or pool cost.
    """

    unit: Exposure
    step: Decimal
    entry_fee_rate: Decimal
    pool_available: Decimal | None
    unit_stress_bound: Decimal
    unit_pool_cost: Decimal

    def __post_init__(self) -> None:
        """Check the candidate."""
        if self.unit.kind is not ExposureKind.CANDIDATE:
            raise _failure("the unit row is a CANDIDATE")
        _positive(self.step, "the step")
        _not_negative(self.entry_fee_rate, "the entry fee rate")
        _not_negative(self.unit_stress_bound, "the stress bound")
        _not_negative(self.unit_pool_cost, "the pool cost")
''',
)
rep(
    '''    """The ``CapCandidate`` of an entry on ``spec``: its unit row (``candidate_unit``), the LOT
    step of a LIMIT order or the MARKET_LOT step of a MARKET order, the taker rate as the entry fee
    (the larger of the two rates a LIMIT order may pay) and its pool's available balance.

    Raises:
        BookError: as ``candidate_unit`` and ``pool_available_usd``.
    """''',
    '''    """The ``CapCandidate`` of an entry on ``spec``: its unit row (``candidate_unit``), the LOT
    step of a LIMIT order or the MARKET_LOT step of a MARKET order, the taker rate as the entry fee
    (the larger of the two rates a LIMIT order may pay), its pool's available balance, and the
    unit's leverage-independent stress bound and pool cost (``CapCandidate``).

    The pool cost is task R4's ``cost_to_open`` of one unit at leverage 1 (Binance's assumed price:
    a MARKET order ``last x 1.0015``, a LIMIT short ``max(last x 1.0015, mark, price)``, plus the
    open loss), in USD, plus the entry fee at the assumed price. BYBIT_LINEAR and OKX_SWAP have no
    cost row (multi-venue plan 4.4): their pool cost is the notional at the entry price plus the
    entry fee, the initial margin at leverage 1 (a stated assumption, no document).

    Raises:
        BookError: as ``candidate_unit`` and ``pool_available_usd``; CALC_FAILURE when a Binance
            row has no fresh last price or mark.
    """''',
)
rep(
    '''    return CapCandidate(
        unit=unit,
        step=step,
        entry_fee_rate=max(rates.taker_rate, Decimal(0)),
        pool_available=pool_available_usd(inputs, spec, terms),
    )
''',
    '''    size = abs(Fraction(unit.notional))
    move = min(Fraction(terms.stress_move(unit.underlying, side)), Fraction(1))
    return CapCandidate(
        unit=unit,
        step=step,
        entry_fee_rate=max(rates.taker_rate, Decimal(0)),
        pool_available=pool_available_usd(inputs, spec, terms),
        unit_stress_bound=_away(size * move + _taker(inputs, spec.key) * size),
        unit_pool_cost=_pool_cost(
            inputs, spec, terms, side=side, order_kind=order_kind, entry_price=entry_price
        ),
    )


def _last_of(inputs: RiskInputs, key: InstrumentKey, terms: BookTerms) -> Decimal:
    market = inputs.market(key)
    if market is None or market.last_price is None or market.last_price_as_of_utc_ns is None:
        raise _failure(f"no last price for {key}")
    if not 0 <= inputs.now_utc_ns - market.last_price_as_of_utc_ns <= terms.max_price_age_ns:
        raise _failure(f"the last price of {key} is stale")
    return market.last_price


def _pool_cost(  # noqa: PLR0913 - the instrument, the order and its price
    inputs: RiskInputs,
    spec: InstrumentRiskSpec,
    terms: BookTerms,
    *,
    side: PositionDirection,
    order_kind: OrderKind,
    entry_price: Decimal,
) -> Decimal:
    """What one unit takes from its pool at leverage 1, in USD (``cap_candidate``)."""
    fee_rate = _taker(inputs, spec.key)
    model = spec.margin_model
    if model not in _COST_ROWS:
        size = _size_usd(spec, Fraction(1), Fraction(entry_price))
        return _away(size + fee_rate * size)
    _mark_of(inputs, spec.key, terms)  # a missing or stale mark is CALC_FAILURE
    market = inputs.market(spec.key)
    if market is None or market.mark is None:
        raise _failure(f"no mark price for {spec.key}")
    mark = market.mark.mark_price
    last = _last_of(inputs, spec.key, terms)
    order_price = None if order_kind is OrderKind.MARKET else entry_price
    inverse = spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
    try:
        cost = cost_to_open(
            order_kind,
            side,
            model=model,
            quantity=Decimal(1),
            order_price=order_price,
            last_price=last,
            mark_price=mark,
            leverage=1,
            contract_size=spec.contract_size if inverse else None,
        )
        price = assumed_price(
            order_kind, side, order_price=order_price, last_price=last, mark_price=mark
        )
    except ValueError as error:
        raise _failure(f"no cost to open on {spec.key}: {error}") from None
    fee = fee_rate * _size_usd(spec, Fraction(1), Fraction(price))
    return _away(_asset_usd(inputs, spec.margin_asset, cost, terms) + fee)
''',
)
rep(
    '''            Fraction(limits.max_stress_loss_fraction) * equity,
            unit.stress,
            step,''',
    '''            Fraction(limits.max_stress_loss_fraction) * equity,
            candidate.unit_stress_bound,
            step,''',
)
rep(
    '''            _ZERO if candidate.pool_available is None else Fraction(candidate.pool_available),
            _away(
                Fraction(unit.margin)
                + Fraction(candidate.entry_fee_rate) * abs(Fraction(unit.notional))
            ),
            step,''',
    '''            _ZERO if candidate.pool_available is None else Fraction(candidate.pool_available),
            candidate.unit_pool_cost,
            step,''',
)
p.write_text(t, encoding="utf-8")
