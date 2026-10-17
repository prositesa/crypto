"""Scratch patch: the three MV contract specs in tests/architecture/rules/contracts.py."""

from pathlib import Path

PATH = Path("tests/architecture/rules/contracts.py")
text = PATH.read_text(encoding="utf-8")

OLD_1 = '''RISK_PACKAGE = "trader.risk"
RISK_FORBIDDEN = (CORE_PACKAGES - {RISK_PACKAGE}) | SATELLITES
'''
NEW_1 = '''RISK_PACKAGE = "trader.risk"
RISK_FORBIDDEN = (CORE_PACKAGES - {RISK_PACKAGE}) | SATELLITES
# The multi-venue plan (.cache/mv-design/PLAN.md, task MV0): the Bybit and OKX adapters get the
# forbidden lists of AR-D-06-SEAM and AR-D-06-WS in two contracts of their own (the pinned two stay
# untouched), and the three venue adapters are independent of one another.
BINANCE_ADAPTER = "trader.adapters.binance"
VENUE_ADAPTERS_MV = frozenset({"trader.adapters.bybit", "trader.adapters.okx"})
VENUE_ADAPTERS = VENUE_ADAPTERS_MV | {BINANCE_ADAPTER}
SEAM_FORBIDDEN = HTTP_LIBRARIES | TRANSPORT_IMPLEMENTATIONS
WS_FORBIDDEN = WEBSOCKET_LIBRARIES | {WEBSOCKET_IMPLEMENTATION}
'''

OLD_2 = r'''        fixture={"trader/risk/leak.py": "import trader.config\n"},
        # Indirect imports ARE checked (pinned to False, not merely absent).
        scalars={"allow_indirect_imports": False},
    ),
)
'''
NEW_2 = r'''        fixture={"trader/risk/leak.py": "import trader.config\n"},
        # Indirect imports ARE checked (pinned to False, not merely absent).
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-D-06-SEAM-MV",
        name="AR-D-06: the Bybit and OKX adapters reach HTTP only through the seam",
        kind="forbidden",
        document="ARCHITECTURE AR-D-06; multi-venue plan (.cache/mv-design/PLAN.md) task MV0",
        options={"source_modules": VENUE_ADAPTERS_MV, "forbidden_modules": SEAM_FORBIDDEN},
        fixture={"trader/adapters/bybit/leak.py": "import httpx2\n"},
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-D-06-WS-MV",
        name="AR-D-06: the Bybit and OKX adapters do not speak WebSocket themselves",
        kind="forbidden",
        document="ARCHITECTURE AR-D-06, AR-T-05; multi-venue plan task MV0",
        options={"source_modules": VENUE_ADAPTERS_MV, "forbidden_modules": WS_FORBIDDEN},
        # ctypes is in this list and not in the HTTP list, so this contract alone breaks
        fixture={"trader/adapters/okx/leak.py": "import ctypes\n"},
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-MV-INDEP",
        name="AR-MV: the three venue adapters do not import each other",
        kind="independence",
        document="multi-venue plan (.cache/mv-design/PLAN.md) section 4.2, task MV0",
        options={"modules": VENUE_ADAPTERS},
        fixture={"trader/adapters/bybit/leak.py": "import trader.adapters.binance\n"},
    ),
)
'''

for old, new in ((OLD_1, NEW_1), (OLD_2, NEW_2)):
    assert text.count(old) == 1, old[:60]
    text = text.replace(old, new)
PATH.write_text(text, encoding="utf-8", newline="\n")
print("patched")
