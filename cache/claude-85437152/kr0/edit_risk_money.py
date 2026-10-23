"""Scratch editor for KR0: the KRAKEN_PF placeholder rows of src/trader_domain/risk_money.py."""

import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")


def rep(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


rep(
    '''* The funding INTERVAL always comes from the venue's data (``funding_times_within``), never from
  an assumed 8 h.
''',
    '''* KRAKEN_PF (Kraken plan task KR0, a fail-closed PLACEHOLDER until task KR1): linear in the base
  coin with no contract value (``_CONTRACT_TERMS``), and no formula yet (``PLACEHOLDER_ROWS``):
  ``liquidation_price`` answers CALC_FAILURE, and ``cost_to_open`` and ``funding_estimate`` refuse
  it (Kraken funding is continuous and hourly, which task KR1 builds). An unknown is never a
  default (RK-43); the engine's caller turns the refusals into ``RISK.CALC_FAILURE``.
* The funding INTERVAL always comes from the venue's data (``funding_times_within``), never from
  an assumed 8 h.
''',
)

rep(
    '''        MarginModel.OKX_SWAP: (False, True),
    }
)''',
    '''        MarginModel.OKX_SWAP: (False, True),
        MarginModel.KRAKEN_PF: (False, False),
    }
)''',
)

rep(
    '''"""The margin models of the multi-venue plan's rows (4.4): ISOLATED only, with
``VenueMarginTerms``, ESTIMATE until Phase 5 compares the venue's own liquidation price."""
''',
    '''"""The margin models of the multi-venue plan's rows (4.4): ISOLATED only, with
``VenueMarginTerms``, ESTIMATE until Phase 5 compares the venue's own liquidation price."""
PLACEHOLDER_ROWS: Final = frozenset({MarginModel.KRAKEN_PF})
"""The margin models that have a row here but no formula yet (Kraken plan task KR0, until task KR1
gives KRAKEN_PF its line): the liquidation estimate is CALC_FAILURE, and the cost to open and the
funding estimate are refused. Never computed as another row."""
''',
)

rep(
    '''    cs, cv = _contract(margin_model, contract_size, contract_value)
    terms = _venue_terms(margin_model, venue_terms)
    if cross is not None:''',
    '''    cs, cv = _contract(margin_model, contract_size, contract_value)
    if margin_model in PLACEHOLDER_ROWS:
        # no line before Kraken task KR1: an unknown estimate, never another row's (RK-43)
        return _failure(0)
    terms = _venue_terms(margin_model, venue_terms)
    if cross is not None:''',
)

rep(
    '''    ``liquidationPrice`` is the authority after a fill (BX-ACC-08); this is the estimate before
    one.

    Raises:
        ValueError: ``model`` has no row here; ``side`` is FLAT;''',
    '''    ``liquidationPrice`` is the authority after a fill (BX-ACC-08); this is the estimate before
    one. A row of ``PLACEHOLDER_ROWS`` (KRAKEN_PF until Kraken task KR1) is CALC_FAILURE after its
    arguments are checked, whatever its wallet, pool or terms.

    Raises:
        ValueError: ``model`` has no row here; ``side`` is FLAT;''',
)

rep(
    '''    The rows are BINANCE_USDM (``contract_size`` None) and BINANCE_COINM (``contract_size`` the USD
    of one contract). The multi-venue plan gives no cost row for BYBIT_LINEAR or OKX_SWAP, so they
    are refused: an unknown cost is never a default (RK-43); the engine's caller turns the refusal
    into ``RISK.CALC_FAILURE``.
''',
    '''    The rows are BINANCE_USDM (``contract_size`` None) and BINANCE_COINM (``contract_size`` the USD
    of one contract). The multi-venue plan gives no cost row for BYBIT_LINEAR or OKX_SWAP, and
    KRAKEN_PF is a placeholder row (Kraken task KR0), so they are refused: an unknown cost is never
    a default (RK-43); the engine's caller turns the refusal into ``RISK.CALC_FAILURE``.
''',
)

rep(
    '''    if margin_model in VENUE_ROWS:
        raise ValueError(
            f"no cost-to-open row for {margin_model} (multi-venue plan 4.4 gives none)"
        )
''',
    '''    if margin_model in VENUE_ROWS:
        raise ValueError(
            f"no cost-to-open row for {margin_model} (multi-venue plan 4.4 gives none)"
        )
    if margin_model in PLACEHOLDER_ROWS:
        raise ValueError(f"no cost-to-open row for {margin_model} (a placeholder row)")
''',
)

rep(
    '''    contracts, ESTIMATE). A long pays when the rate is above zero, a short when it is below.
    ``intervals`` is counted from the venue's own funding times (``funding_times_within``), never
    from an assumed 8 h interval.

    Raises:
        ValueError: a model with no row, a FLAT side,''',
    '''    contracts, ESTIMATE). A long pays when the rate is above zero, a short when it is below.
    ``intervals`` is counted from the venue's own funding times (``funding_times_within``), never
    from an assumed 8 h interval. A row of ``PLACEHOLDER_ROWS`` is refused: KRAKEN_PF funding is
    continuous and hourly (Kraken plan 4.5), a model that Kraken task KR1 builds, never a count of
    discrete payments.

    Raises:
        ValueError: a model with no row or a placeholder row, a FLAT side,''',
)

rep(
    '''    sign = _sign(side)
    margin_model = _margin_model(model)
    cs, cv = _contract(margin_model, contract_size, contract_value)
    payments = _integer(intervals, 0, "the number of funding intervals")''',
    '''    sign = _sign(side)
    margin_model = _margin_model(model)
    if margin_model in PLACEHOLDER_ROWS:
        raise ValueError(f"no funding row for {margin_model} (a placeholder row)")
    cs, cv = _contract(margin_model, contract_size, contract_value)
    payments = _integer(intervals, 0, "the number of funding intervals")''',
)

p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
