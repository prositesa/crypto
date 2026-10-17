MD = "src/trader/marketdata/leak.py"
TP = "src/trader/adapters/base/transport"
BIN = "src/trader/adapters/binance/leak.py"

SCENARIOS = [
    # ---- websockets import outside ws_transport.py ----
    dict(name="S01 websockets in marketdata (new file)", edits=[("new", MD, "import websockets\n")]),
    dict(name="S02 websockets in new transport module", edits=[("new", f"{TP}/other_ws.py", "import websockets\n")]),
    dict(name="S03 websockets.asyncio.client in binance pkg", edits=[("new", BIN, "from websockets.asyncio.client import connect\n")]),
    dict(name="S04 websockets in admin.ctl", edits=[("new", "src/trader/admin/ctl/leak.py", "import websockets\n")]),
    dict(name="S05 websockets in trader_domain", edits=[("new", "src/trader_domain/leak.py", "import websockets\n")]),
    dict(name="S06 websockets lazily inside a function in marketdata", edits=[("new", MD, "def f() -> None:\n    import websockets  # noqa\n")]),
    dict(name="S07 marketdata imports ws_transport (from pkg import module)", edits=[("new", MD, "from trader.adapters.base.transport import ws_transport\n")]),
    dict(name="S08 binance imports ws_transport (dotted)", edits=[("new", BIN, "import trader.adapters.base.transport.ws_transport\n")]),
    dict(name="S09 importlib.import_module('websockets') in marketdata", edits=[("new", MD, "import importlib\nm = importlib.import_module('websockets')\n")]),
    dict(name="S10 __import__('websockets') in marketdata", edits=[("new", MD, "m = __import__('websockets')\n")]),
    dict(name="S11 websockets in httpx2_transport.py", edits=[("append", f"{TP}/httpx2_transport.py", "\nimport websockets\n")]),
    dict(name="S12 ws_transport.py also imports socket", edits=[("sub", f"{TP}/ws_transport.py", "import asyncio\nimport contextlib\n", "import asyncio\nimport contextlib\nimport socket\n")]),
    dict(name="S13 ws_transport.py also imports ssl", edits=[("sub", f"{TP}/ws_transport.py", "import asyncio\nimport contextlib\n", "import asyncio\nimport contextlib\nimport ssl\n")]),
    dict(name="S14 ws_transport.py imports websockets.sync (granted file, same finding)", edits=[("sub", f"{TP}/ws_transport.py", "import asyncio\nimport contextlib\n", "import asyncio\nimport contextlib\nimport websockets.sync.client\n")]),
    dict(name="S15 marketdata imports socket", edits=[("new", MD, "import socket\n")]),
    dict(name="S16 marketdata imports ssl", edits=[("new", MD, "import ssl\n")]),
    dict(name="S17 binance imports socket", edits=[("new", BIN, "import socket\n")]),
]
