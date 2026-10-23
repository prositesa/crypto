"""Scratch editor for KR0: the KRAKEN_PF placeholder row of src/trader_domain/risk_inputs.py."""

import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")


def rep(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


rep(
    '''        ContractVenue.OKX_SWAP: _SegmentRule(
            label="an OKX swap",
            families=frozenset({ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN}),
            contract_size=False,
            contract_value=True,
            min_notional=False,
        ),
    }
)''',
    '''        ContractVenue.OKX_SWAP: _SegmentRule(
            label="an OKX swap",
            families=frozenset({ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN}),
            contract_size=False,
            contract_value=True,
            min_notional=False,
        ),
        ContractVenue.KRAKEN_PF: _SegmentRule(
            label="a Kraken perpetual",
            families=frozenset({ContractFamily.UNKNOWN}),
            contract_size=False,
            contract_value=False,
            min_notional=False,
        ),
    }
)''',
)

rep(
    '''contract_value`` coin). UNKNOWN is allowed everywhere (it is never traded). A segment without a
row is REFUSED by the spec, never a lookup error (tests/unit/risk/test_venue_inputs.py)."""''',
    '''contract_value`` coin). Kraken PF (Kraken plan task KR0): a fail-closed PLACEHOLDER until task
KR1, family UNKNOWN only, so every Kraken instrument is refused for entries; no size field (one
contract is one base unit) and no minimum notional. UNKNOWN is allowed everywhere (it is never
traded). A segment without a row is REFUSED by the spec, never a lookup error
(tests/unit/risk/test_venue_inputs.py)."""''',
)

p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
