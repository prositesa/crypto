"""MV1 scratch: the R4 continuity report names its instrument; the Binance parser fills the unit."""

from pathlib import Path


def patch(path: str, reps: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_bytes().decode("utf-8")
    for old, new in reps:
        assert s.count(old) == 1, (path, old[:70])
        s = s.replace(old, new)
    p.write_bytes(s.encode("utf-8"))


patch(
    "src/trader_domain/risk_money.py",
    [
        (
            "from trader_domain.contract_family import COIN_VALUE_QUANTUM\n",
            "from trader_domain.contract_family import COIN_VALUE_QUANTUM, ContractVenue\n",
        ),
        (
            '''    """Whether a bracket table's ``cum`` values continue across its floors (a WARNING only)."""

    symbol: StrictStr
''',
            '''    """Whether a bracket table's ``cum`` values continue across its floors (a WARNING only).

    ``symbol`` and ``venue`` name the table's instrument (multi-venue task MV1: two listing
    segments list ``BTCUSDT``)."""

    symbol: StrictStr
    venue: ContractVenue
''',
        ),
        (
            "    return CumContinuity(symbol=table.symbol, source=table.source, gaps=tuple(gaps))\n",
            "    return CumContinuity(\n"
            "        symbol=table.symbol, venue=table.venue, source=table.source, gaps=tuple(gaps)\n"
            "    )\n",
        ),
    ],
)
patch(
    "src/trader/adapters/binance/parse_instrument_risk.py",
    [
        (
            '''        "symbol": symbol,
        "venue": venue,
        "family": classify_contract(''',
            '''        "symbol": symbol,
        "venue": venue,
        "quantity_unit": quantity_unit_of(venue),
        "family": classify_contract(''',
        ),
        (
            '''            if coin_m
            else None
        ),
        "tick":''',
            '''            if coin_m
            else None
        ),
        "contract_value": None,
        "tick":''',
        ),
    ],
)
print("ok")
