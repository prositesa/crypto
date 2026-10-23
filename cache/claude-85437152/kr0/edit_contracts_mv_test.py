"""Scratch editor for KR0: tests/architecture/test_import_contracts_mv.py, the four adapters."""

import sys
from pathlib import Path

path = Path(sys.argv[1])
s = path.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, (old, s.count(old))
    s = s.replace(old, new)


rep(
    '''multi-venue build: their forbidden lists are exactly those of the pinned Binance contracts (which
keep their own sources), and the doors they close each break the expected contracts and no other.
"""''',
    '''multi-venue build: their forbidden lists are exactly those of the pinned Binance contracts (which
keep their own sources), and the doors they close each break the expected contracts and no other.
The Kraken plan (.cache/kr-design/PLAN.md, task KR0) adds the two Kraken contracts AR-D-06-SEAM-KR
and AR-D-06-WS-KR with the same forbidden lists, and the independence contract covers four venue
adapters.
"""''',
)

rep(
    '''from tests.architecture.rules.contracts import (
    BINANCE_ADAPTER,
    CONTRACTS,
    SEAM_FORBIDDEN,''',
    '''from tests.architecture.rules.contracts import (
    BINANCE_ADAPTER,
    CONTRACTS,
    KRAKEN_ADAPTER,
    SEAM_FORBIDDEN,''',
)

rep(
    '''WS_MV = "AR-D-06-WS-MV"
INDEP = "AR-MV-INDEP"
''',
    '''WS_MV = "AR-D-06-WS-MV"
INDEP = "AR-MV-INDEP"
SEAM_KR = "AR-D-06-SEAM-KR"
WS_KR = "AR-D-06-WS-KR"
''',
)

rep(
    '''    assert set(configured[SEAM_MV]["forbidden_modules"]) == SEAM_FORBIDDEN
    assert set(configured[WS_MV]["forbidden_modules"]) == WS_FORBIDDEN
''',
    '''    assert set(configured[SEAM_MV]["forbidden_modules"]) == SEAM_FORBIDDEN
    assert set(configured[WS_MV]["forbidden_modules"]) == WS_FORBIDDEN
    # the Kraken pair (task KR0): the same lists as the pinned AR-D-06-SEAM and AR-D-06-WS
    assert set(configured[SEAM_KR]["forbidden_modules"]) == set(
        configured[SEAM]["forbidden_modules"]
    )
    assert set(configured[WS_KR]["forbidden_modules"]) == set(configured[WS]["forbidden_modules"])
''',
)

rep(
    '''    assert set(configured[INDEP]["modules"]) == VENUE_ADAPTERS
    assert {BINANCE_ADAPTER, "trader.adapters.bybit", "trader.adapters.okx"} == VENUE_ADAPTERS
''',
    '''    assert set(configured[INDEP]["modules"]) == VENUE_ADAPTERS
    assert set(configured[SEAM_KR]["source_modules"]) == {KRAKEN_ADAPTER}
    assert set(configured[WS_KR]["source_modules"]) == {KRAKEN_ADAPTER}
    assert KRAKEN_ADAPTER == "trader.adapters.kraken"
    assert {
        BINANCE_ADAPTER,
        "trader.adapters.bybit",
        "trader.adapters.okx",
        "trader.adapters.kraken",
    } == VENUE_ADAPTERS
    assert len(VENUE_ADAPTERS) == 4  # Kraken task KR0: the fourth venue adapter
''',
)

rep(
    '''        {INDEP},
    ),
]
''',
    '''        {INDEP},
    ),
    # the Kraken adapter (task KR0)
    ("kraken speaks HTTP itself", {"trader/adapters/kraken/leak.py": "import httpx2\\n"}, {SEAM_KR}),
    (
        "kraken opens a socket",
        {"trader/adapters/kraken/leak.py": "import socket\\n"},
        {SEAM_KR, WS_KR},
    ),
    (
        "kraken imports websockets",
        {"trader/adapters/kraken/leak.py": "import websockets\\n"},
        {SEAM_KR, WS_KR},
    ),
    ("kraken imports selectors", {"trader/adapters/kraken/leak.py": "import selectors\\n"}, {WS_KR}),
    (
        "kraken imports the okx adapter",
        {"trader/adapters/kraken/leak.py": "import trader.adapters.okx\\n"},
        {INDEP},
    ),
    (
        "the bybit adapter imports kraken",
        {"trader/adapters/bybit/leak.py": "import trader.adapters.kraken\\n"},
        {INDEP},
    ),
    (
        "kraken reaches binance through the shared base package",
        {
            "trader/adapters/base/leak.py": "import trader.adapters.binance\\n",
            "trader/adapters/kraken/leak.py": "import trader.adapters.base.leak\\n",
        },
        {INDEP},
    ),
]
''',
)

path.write_text(s, encoding="utf-8", newline="\n")
print("ok")
