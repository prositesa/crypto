"""Scratch editor for KR0: appends KRAKEN_PF to src/trader_domain/contract_family.py."""

import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")


def rep(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


rep(
    '''row, BTC-USDT-SWAP ``ctVal`` 0.01). Every USD-M and COIN-M result is unchanged. The venue
identity, the instrument key and the other venue words live in ``trader_domain.venues``.
"""''',
    '''row, BTC-USDT-SWAP ``ctVal`` 0.01). Every USD-M and COIN-M result is unchanged. The venue
identity, the instrument key and the other venue words live in ``trader_domain.venues``.

Kraken (the Kraken plan of 2026-10-16, .cache/kr-design/PLAN.md section 4.1 and task KR0):
``ContractVenue`` gains ``KRAKEN_PF`` (Kraken Derivatives multi-collateral linear perpetuals,
symbols ``PF_<BASE>USD``, quoted, margined and settled in USD), appended. One contract is one base
unit (``contractSize`` 1 on every ``PF_`` row, LIVE 2026-10-16), so a quantity is BASE and the
record carries neither size field; its one family row is a perpetual on a COIN underlying, as on
Bybit and OKX. Every USD-M, COIN-M, Bybit and OKX result is unchanged.
"""''',
)

rep(
    '''    ``instType=SWAP``, the USDT-margined swaps). ``trader_domain.venues.venue_of`` names the
    account of each. Members are appended only and never renamed. A branch written for the two
''',
    '''    ``instType=SWAP``, the USDT-margined swaps), then, appended by the Kraken task KR0, KRAKEN_PF
    (Kraken Derivatives ``PF_`` multi-collateral linear perpetuals, settled in USD).
    ``trader_domain.venues.venue_of`` names the account of each. Members are appended only and
    never renamed. A branch written for the two
''',
)

rep(
    '''    BYBIT_LINEAR = "BYBIT_LINEAR"
    OKX_SWAP = "OKX_SWAP"


class QuantityUnit(StrEnum):''',
    '''    BYBIT_LINEAR = "BYBIT_LINEAR"
    OKX_SWAP = "OKX_SWAP"
    KRAKEN_PF = "KRAKEN_PF"


class QuantityUnit(StrEnum):''',
)

rep(
    '''    BASE: the base coin (USD-M and Bybit linear); notional = quantity x price.
''',
    '''    BASE: the base coin (USD-M, Bybit linear and Kraken PF, where one contract is one base unit);
        notional = quantity x price.
''',
)

rep(
    '''        ContractVenue.OKX_SWAP: QuantityUnit.CONTRACT_LINEAR,
    }
)
''',
    '''        ContractVenue.OKX_SWAP: QuantityUnit.CONTRACT_LINEAR,
        ContractVenue.KRAKEN_PF: QuantityUnit.BASE,
    }
)
''',
)

rep(
    '''        (ContractVenue.OKX_SWAP, ContractType.PERPETUAL): (
            ContractFamily.CRYPTO_PERPETUAL,
            _COIN_ONLY,
        ),
    }
)''',
    '''        (ContractVenue.OKX_SWAP, ContractType.PERPETUAL): (
            ContractFamily.CRYPTO_PERPETUAL,
            _COIN_ONLY,
        ),
        (ContractVenue.KRAKEN_PF, ContractType.PERPETUAL): (
            ContractFamily.CRYPTO_PERPETUAL,
            _COIN_ONLY,
        ),
    }
)''',
)

rep(
    '''linear, ``COIN`` for a crypto underlying, and the symbol itself as the ``pair`` (neither venue has
a separate pair field, and a perpetual is its own pair here as on USD-M)."""''',
    '''linear, ``COIN`` for a crypto underlying, and the symbol itself as the ``pair`` (neither venue has
a separate pair field, and a perpetual is its own pair here as on USD-M).

The Kraken row (Kraken task KR0, plan 4.1): the same rule. Its adapter (task KR6) writes
``PERPETUAL`` only for a ``PF_`` perpetual row, ``COIN`` only for the 13 crypto categories of the
instruments list (every other category, the xStocks and Pre-IPO rows among them, is UNKNOWN) and
the symbol itself as the ``pair``. Until task KR1 the risk inputs admit only family UNKNOWN on
this segment (``risk_inputs._SEGMENT_RULES``), so a Kraken entry is refused."""''',
)

rep(
    '''        ContractVenue.OKX_SWAP: _SegmentSizes(
            "an OKX swap", contract_size=False, contract_value=True
        ),
    }
)''',
    '''        ContractVenue.OKX_SWAP: _SegmentSizes(
            "an OKX swap", contract_size=False, contract_value=True
        ),
        ContractVenue.KRAKEN_PF: _SegmentSizes(
            "a Kraken perpetual", contract_size=False, contract_value=False
        ),
    }
)''',
)

rep(
    '''"""The TOTAL per-segment rule of ``ContractRecord`` (multi-venue task MV0): USD-M and Bybit linear
carry neither size, COIN-M carries its contract size (USD per contract), OKX swap its contract
value (coin per contract). A test pins that it agrees with ``quantity_unit_of``."""''',
    '''"""The TOTAL per-segment rule of ``ContractRecord`` (multi-venue task MV0): USD-M, Bybit linear and
Kraken PF (task KR0) carry neither size, COIN-M carries its contract size (USD per contract), OKX
swap its contract value (coin per contract). A test pins that it agrees with
``quantity_unit_of``."""''',
)

p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
