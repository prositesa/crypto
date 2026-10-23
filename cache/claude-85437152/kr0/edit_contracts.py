"""Scratch editor for KR0: the Kraken import contracts (contracts.py, pyproject.toml, pins)."""

import sys
from pathlib import Path

root = Path(sys.argv[1])


def edit(relative: str, pairs: list[tuple[str, str]]) -> None:
    path = root / relative
    s = path.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (relative, old, s.count(old))
        s = s.replace(old, new)
    path.write_text(s, encoding="utf-8", newline="\n")


edit(
    "tests/architecture/rules/contracts.py",
    [
        (
            '''BINANCE_ADAPTER = "trader.adapters.binance"
VENUE_ADAPTERS_MV = frozenset({"trader.adapters.bybit", "trader.adapters.okx"})
VENUE_ADAPTERS = VENUE_ADAPTERS_MV | {BINANCE_ADAPTER}
''',
            '''BINANCE_ADAPTER = "trader.adapters.binance"
VENUE_ADAPTERS_MV = frozenset({"trader.adapters.bybit", "trader.adapters.okx"})
# The Kraken plan (.cache/kr-design/PLAN.md, task KR0): the Kraken adapter gets the same two
# forbidden lists in two contracts of its own (the pinned four stay untouched) and joins the
# independence contract of the venue adapters.
KRAKEN_ADAPTER = "trader.adapters.kraken"
VENUE_ADAPTERS = VENUE_ADAPTERS_MV | {BINANCE_ADAPTER, KRAKEN_ADAPTER}
''',
        ),
        (
            '''        "trader.adapters.binance", "trader.adapters.bybit", "trader.adapters.okx",
        "trader.adapters.paper", "trader.adapters.sim", "trader.admin.ctl",
    }
)  # fmt: skip''',
            '''        "trader.adapters.binance", "trader.adapters.bybit", "trader.adapters.okx",
        "trader.adapters.kraken", "trader.adapters.paper", "trader.adapters.sim",
        "trader.admin.ctl",
    }
)  # fmt: skip''',
        ),
        (
            '''    ContractSpec(
        contract_id="AR-MV-INDEP",
        name="AR-MV: the three venue adapters do not import each other",
        kind="independence",
        document="multi-venue plan (.cache/mv-design/PLAN.md) section 4.2, task MV0",
        options={"modules": VENUE_ADAPTERS},
        fixture={"trader/adapters/bybit/leak.py": "import trader.adapters.binance\\n"},
    ),''',
            '''    ContractSpec(
        contract_id="AR-MV-INDEP",
        name="AR-MV: the four venue adapters do not import each other",
        kind="independence",
        document=(
            "multi-venue plan (.cache/mv-design/PLAN.md) section 4.2, task MV0; Kraken plan "
            "(.cache/kr-design/PLAN.md) task KR0"
        ),
        options={"modules": VENUE_ADAPTERS},
        fixture={"trader/adapters/bybit/leak.py": "import trader.adapters.binance\\n"},
    ),
    ContractSpec(
        contract_id="AR-D-06-SEAM-KR",
        name="AR-D-06: the Kraken adapter reaches HTTP only through the seam",
        kind="forbidden",
        document="ARCHITECTURE AR-D-06; Kraken plan (.cache/kr-design/PLAN.md) task KR0",
        options={
            "source_modules": frozenset({KRAKEN_ADAPTER}),
            "forbidden_modules": SEAM_FORBIDDEN,
        },
        fixture={"trader/adapters/kraken/leak.py": "import httpx2\\n"},
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-D-06-WS-KR",
        name="AR-D-06: the Kraken adapter does not speak WebSocket itself",
        kind="forbidden",
        document="ARCHITECTURE AR-D-06, AR-T-05; Kraken plan task KR0",
        options={"source_modules": frozenset({KRAKEN_ADAPTER}), "forbidden_modules": WS_FORBIDDEN},
        # ctypes is in this list and not in the HTTP list, so this contract alone breaks
        fixture={"trader/adapters/kraken/leak.py": "import ctypes\\n"},
        scalars={"allow_indirect_imports": True},
    ),''',
        ),
    ],
)

edit(
    "pyproject.toml",
    [
        (
            '''[[tool.importlinter.contracts]]
id = "AR-MV-INDEP"
name = "AR-MV: the three venue adapters do not import each other"
type = "independence"
modules = ["trader.adapters.binance", "trader.adapters.bybit", "trader.adapters.okx"]
broken_contract_guidance = "Multi-venue plan (task MV0, section 4.2): each venue adapter stands alone. What two venues share lives in trader.adapters.base (transport, signing, licence) or in trader_domain (the venue vocabulary), never in another venue's adapter, directly or through a third module."
''',
            '''[[tool.importlinter.contracts]]
id = "AR-MV-INDEP"
name = "AR-MV: the four venue adapters do not import each other"
type = "independence"
modules = [
  "trader.adapters.binance", "trader.adapters.bybit", "trader.adapters.okx",
  "trader.adapters.kraken",
]
broken_contract_guidance = "Multi-venue plan (task MV0, section 4.2) and Kraken plan (task KR0): each venue adapter stands alone. What two venues share lives in trader.adapters.base (transport, signing, licence) or in trader_domain (the venue vocabulary), never in another venue's adapter, directly or through a third module."

# --- the Kraken adapter (.cache/kr-design/PLAN.md, task KR0) ---
# Two new contracts rather than wider AR-D-06-SEAM-MV and AR-D-06-WS-MV; their forbidden lists are
# those of the pinned AR-D-06-SEAM and AR-D-06-WS (tests/architecture/rules/contracts.py).

[[tool.importlinter.contracts]]
id = "AR-D-06-SEAM-KR"
name = "AR-D-06: the Kraken adapter reaches HTTP only through the seam"
type = "forbidden"
source_modules = ["trader.adapters.kraken"]
forbidden_modules = [
  "httpx2", "httpcore2", "h11", "http", "socket", "ssl", "requests", "aiohttp", "urllib3",
  "websockets",
  "trader.adapters.base.transport.httpx2_transport",
  "trader.adapters.base.transport.stdlib_transport",
]
# Direct imports only, as AR-D-06-SEAM: the adapter imports the transport package (the interface,
# the models), whose own modules import the libraries.
allow_indirect_imports = true
broken_contract_guidance = "AR-D-06 (Kraken plan, task KR0): the Kraken adapter reaches HTTP only through the HttpTransport interface of trader.adapters.base.transport, exactly as the Binance, Bybit and OKX adapters do (AR-D-06-SEAM, AR-D-06-SEAM-MV). The two implementations and every HTTP library are imported by that package alone; the composition root picks the implementation."

[[tool.importlinter.contracts]]
id = "AR-D-06-WS-KR"
name = "AR-D-06: the Kraken adapter does not speak WebSocket itself"
type = "forbidden"
source_modules = ["trader.adapters.kraken"]
forbidden_modules = [
    "websockets", "socket", "ssl", "trader.adapters.base.transport.ws_transport",
    "_socket", "_ssl", "anyio", "sniffio", "wsproto", "trio", "selectors", "ctypes",
]
# Direct imports only, as AR-D-06-WS: the Kraken stream codec talks to the StreamTransport and
# StreamSession Protocols of trader_domain.stream_seam; only ws_transport imports websockets.
allow_indirect_imports = true
broken_contract_guidance = "AR-D-06 / AR-T-05 (Kraken plan, task KR0): websockets, sockets and TLS belong to trader.adapters.base.transport (ws_transport.py is the only module that imports websockets), for the Kraken stream codec exactly as for the other venues (AR-D-06-WS, AR-D-06-WS-MV)."
''',
        ),
        (
            '''  "trader.tools", "trader.learn", "trader.adapters.binance", "trader.adapters.bybit",
  "trader.adapters.okx", "trader.adapters.paper", "trader.adapters.sim", "trader.admin.ctl",
]''',
            '''  "trader.tools", "trader.learn", "trader.adapters.binance", "trader.adapters.bybit",
  "trader.adapters.okx", "trader.adapters.kraken", "trader.adapters.paper", "trader.adapters.sim",
  "trader.admin.ctl",
]''',
        ),
    ],
)

edit(
    "tests/architecture/test_import_contracts.py",
    [
        (
            '''        "AR-MV-INDEP",
        "AR-SB-01",''',
            '''        "AR-MV-INDEP",
        "AR-D-06-SEAM-KR",
        "AR-D-06-WS-KR",
        "AR-SB-01",''',
        ),
    ],
)

print("ok")
