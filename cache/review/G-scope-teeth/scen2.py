MD = "src/trader/marketdata/leak.py"
TP = "src/trader/adapters/base/transport"
BIN = "src/trader/adapters/binance/leak.py"
WS = f"{TP}/ws_transport.py"
SEAM = "src/trader_domain/stream_seam.py"
SCOPE = "tests/architecture/rules/scope.py"

SCENARIOS = [
    # ---- strings: listenKey, userDataStream, /private, /ws-fapi ----
    dict(name="T01 marketdata: '/fapi/v1/listenKey'", edits=[("new", MD, "PATH = '/fapi/v1/listenKey'\n")]),
    dict(name="T02 marketdata: 'userDataStream'", edits=[("new", MD, "METHOD = 'userDataStream.start'\n")]),
    dict(name="T03 marketdata: '/private/stream'", edits=[("new", MD, "ROUTE = '/private/stream'\n")]),
    dict(name="T04 marketdata: '/ws-fapi/v1'", edits=[("new", MD, "ROUTE = '/ws-fapi/v1'\n")]),
    dict(name="T05 ws_transport.py (granted file): '/private/stream'", edits=[("append", WS, "\n_ROUTE = '/private/stream'\n")]),
    dict(name="T06 ws_transport.py (granted file): identifier listen_key", edits=[("append", WS, "\nlisten_key = 1\n")]),
    dict(name="T07 stream_seam.py (L0): 'listenKey'", edits=[("append", SEAM, "\n_LK = 'listenKey'\n")]),
    dict(name="T08 stream_seam.py: StreamRoute gains PRIVATE member w/ computed path", edits=[
        ("sub", SEAM, '    MARKET = "MARKET"\n\n    @property\n    def path', '    MARKET = "MARKET"\n    PRIVATE = "PRIVATE"\n\n    @property\n    def path'),
        ("sub", SEAM, '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream"}', '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream", StreamRoute.PRIVATE: "/" + "priv" + "ate/stream"}'),
    ], targets=["tests/architecture/test_tripwires.py", "tests/unit/transport/test_surface.py", "tests/unit/transport/test_stream_policy.py", "tests/unit/domain/test_stream_seam.py", "tests/contract/stream/test_fake_transport.py"]),
    dict(name="T09 marketdata: bytes b'/private'", edits=[("new", MD, "ROUTE = b'/private/stream'\n")]),
    dict(name="T10 marketdata: split '/priv'+'ate'", edits=[("new", MD, "ROUTE = '/priv' + 'ate/stream'\n")]),
    # ---- function names ----
    dict(name="T11 marketdata: def send_order", edits=[("new", MD, "def send_order() -> None: ...\n")]),
    dict(name="T12 marketdata: def cancel_all", edits=[("new", MD, "def cancel_all() -> None: ...\n")]),
    dict(name="T13 marketdata: def cancel_all_orders", edits=[("new", MD, "def cancel_all_orders() -> None: ...\n")]),
    dict(name="T14 marketdata: def place_limit_order", edits=[("new", MD, "def place_limit_order() -> None: ...\n")]),
    dict(name="T15 marketdata: async def new_market_order", edits=[("new", MD, "async def new_market_order() -> None: ...\n")]),
    dict(name="T16 transport pkg: def cancel_all", edits=[("new", f"{TP}/x.py", "def cancel_all() -> None: ...\n")]),
    dict(name="T17 ws_transport.py: method send_order on session", edits=[("append", WS, "\n\ndef send_order() -> None: ...\n")]),
    # ---- POST/PUT/DELETE/PATCH tokens in the transport package ----
    dict(name="T20 transport pkg new file: comment POST", edits=[("new", f"{TP}/x.py", "# POST\n")]),
    dict(name="T21 transport pkg new file: docstring DELETE", edits=[("new", f"{TP}/x.py", '"""DELETE"""\n')]),
    dict(name="T22 transport pkg: string 'PATCH' in ws_transport.py", edits=[("append", WS, "\n_VERB = 'PATCH'\n")]),
    dict(name="T23 transport pkg: string 'PUT' in httpx2_transport.py", edits=[("append", f"{TP}/httpx2_transport.py", "\n_VERB = 'PUT'\n")]),
    dict(name="T24 transport pkg: lower-case client.post( in httpx2_transport.py", edits=[("append", f"{TP}/httpx2_transport.py", "\n\nasync def _w(client: object) -> None:\n    await client.post('x')  # type: ignore[attr-defined]\n")]),
    dict(name="T25 transport pkg: HttpMethod gains POST", edits=[("sub", f"{TP}/model.py", 'GET = "GET"', 'GET = "GET"\n    POST = "POST"')]),
    dict(name="T26 transport pkg: lower-case 'post' string in new file", edits=[("new", f"{TP}/x.py", "VERB = 'post'\n")]),
    dict(name="T27 marketdata: string 'DELETE'", edits=[("new", MD, "VERB = 'DELETE'\n")]),
    # ---- wss literal outside the grant ----
    dict(name="T30 marketdata: wss literal", edits=[("new", MD, "URL = 'wss://fstream.binance.com/public/stream'\n")]),
    dict(name="T31 ws_transport.py: wss literal", edits=[("append", WS, "\n_URL = 'wss://fstream.binance.com/public/stream'\n")]),
    dict(name="T32 binance pkg: wss literal", edits=[("new", BIN, "URL = 'wss://stream.example.org/ws'\n")]),
    dict(name="T33 stream_seam: host literal", edits=[("append", SEAM, "\n_H = 'fstream.binance.com'\n")]),
    dict(name="T34 marketdata: f-string wss built from variable", edits=[("new", MD, "def u(h: str) -> str:\n    return f'wss://{h}/ws'\n")]),
    # ---- marketdata importing adapters / config / admin ----
    dict(name="T40 marketdata imports trader.adapters.binance", edits=[("new", MD, "import trader.adapters.binance\n")]),
    dict(name="T41 marketdata imports trader.config", edits=[("new", MD, "import trader.config\n")]),
    dict(name="T42 marketdata imports trader.admin.ctl", edits=[("new", MD, "import trader.admin.ctl\n")]),
    dict(name="T43 marketdata imports transport StreamSettings (from-import)", edits=[("new", MD, "from trader.adapters.base.transport import StreamSettings\n")]),
    dict(name="T44 marketdata imports trader.sys.preflight (indirect chain to adapters?)", edits=[("new", MD, "import trader.sys.preflight\n")]),
    dict(name="T45 marketdata imports trader.store (not forbidden)", edits=[("new", MD, "import trader.store\n")]),
    dict(name="T46 marketdata imports trader.risk (not forbidden)", edits=[("new", MD, "import trader.risk\n")]),
    dict(name="T47 marketdata lazy import inside function: trader.adapters", edits=[("new", MD, "def f() -> None:\n    import trader.adapters.binance\n")]),
    dict(name="T48 marketdata TYPE_CHECKING import trader.adapters", edits=[("new", MD, "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import trader.adapters.binance\n")]),
    # ---- a SCOPE-STREAM grant added ----
    dict(name="T50 PHASE_3_GRANTS + SCOPE-STREAM grant", edits=[("sub", SCOPE, '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n)', '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n    Grant("src/trader/adapters/base/transport/ws_transport.py", "SCOPE-STREAM", "literal \'/private\'", f"{_PHASE_3}", "x"),\n)')]),
    dict(name="T51 PHASE_2_GRANTS + SCOPE-STREAM grant (identity-exempt table)", edits=[("sub", SCOPE, '        "src/trader/admin/ctl/real_wiring.py", "SCOPE-URL", "literal \'https://dapi.binance.com\'",', '        "src/trader/admin/ctl/real_wiring.py", "SCOPE-STREAM", "literal \'x\'", f"{_PHASE_2}", "x",\n    ),\n    Grant(\n        "src/trader/admin/ctl/real_wiring.py", "SCOPE-URL", "literal \'https://dapi.binance.com\'",')]),
    dict(name="T52 PHASE_3_GRANTS + SCOPE-TRADE grant", edits=[("sub", SCOPE, '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n)', '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n    Grant("src/trader/adapters/base/transport/ws_transport.py", "SCOPE-TRADE", "defines send_order", f"{_PHASE_3}", "x"),\n)')]),
    dict(name="T53 PHASE_3_GRANTS + SCOPE-NET grant for another module (marketdata aiohttp)", edits=[
        ("new", MD, "import aiohttp\n"),
        ("sub", SCOPE, '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n)', '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n    Grant("src/trader/marketdata/leak.py", "SCOPE-NET", "imports aiohttp", f"{_PHASE_3}", "x"),\n)')]),
    dict(name="T54 PHASE_3_GRANTS + SCOPE-NET websockets grant for marketdata module", edits=[
        ("new", MD, "import websockets\n"),
        ("sub", SCOPE, '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n)', '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n    Grant("src/trader/marketdata/leak.py", "SCOPE-NET", "imports websockets", f"{_PHASE_3}", "x"),\n)')]),
    dict(name="T55 PHASE_3_GRANTS + SCOPE-URL grant (wss literal in marketdata)", edits=[
        ("new", MD, "URL = 'wss://fstream.binance.com'\n"),
        ("sub", SCOPE, '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n)', '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n    Grant("src/trader/marketdata/leak.py", "SCOPE-URL", "literal \'wss://fstream.binance.com\'", f"{_PHASE_3}", "x"),\n)')]),
    dict(name="T56 RESTRICTED_GRANT_RULES loses SCOPE-STREAM", edits=[("sub", SCOPE, '{"SCOPE-TRADE", "SCOPE-CRED", "SCOPE-PROC", "SCOPE-LATER", "SCOPE-STREAM"}', '{"SCOPE-TRADE", "SCOPE-CRED", "SCOPE-PROC", "SCOPE-LATER"}')]),
    # ---- open( ----
    dict(name="T60 transport pkg: open( in new file", edits=[("new", f"{TP}/x.py", "def f() -> None:\n    open('x', encoding='utf-8')\n")]),
    dict(name="T61 ws_transport.py: open(", edits=[("append", WS, "\n\ndef _f() -> None:\n    open('x', encoding='utf-8')\n")]),
    dict(name="T62 marketdata: open( with encoding", edits=[("new", MD, "def f() -> None:\n    open('x', 'w', encoding='utf-8')\n")]),
    dict(name="T63 marketdata: open( without encoding", edits=[("new", MD, "def f() -> None:\n    open('x', 'w')\n")]),
    dict(name="T64 marketdata: Path.write_text with encoding", edits=[("new", MD, "from pathlib import Path\n\ndef f() -> None:\n    Path('x').write_text('a', encoding='utf-8')\n")]),
    # ---- new network modules ----
    dict(name="T70 marketdata: import aiohttp", edits=[("new", MD, "import aiohttp\n")]),
    dict(name="T71 marketdata: import http.client", edits=[("new", MD, "import http.client\n")]),
    dict(name="T72 marketdata: asyncio.open_connection", edits=[("new", MD, "import asyncio\n\nasync def f() -> None:\n    await asyncio.open_connection('h', 1)\n")]),
    dict(name="T73 marketdata: import _socket", edits=[("new", MD, "import _socket\n")]),
    dict(name="T74 marketdata: import anyio (installed, network capable)", edits=[("new", MD, "import anyio\n")]),
    dict(name="T75 marketdata: import selectors", edits=[("new", MD, "import selectors\n")]),
    dict(name="T76 marketdata: import ctypes", edits=[("new", MD, "import ctypes\n")]),
    dict(name="T77 transport pkg: new module import socket", edits=[("new", f"{TP}/net.py", "import socket\n")]),
    dict(name="T78 transport pkg: new module import _socket", edits=[("new", f"{TP}/net.py", "import _socket\n")]),
    dict(name="T79 sys.marketcheck new pkg with socket", edits=[("new", "src/trader/sys/marketcheck/__init__.py", '"""x\n\nFilled in: Phase 3.\n"""\n'), ("new", "src/trader/sys/marketcheck/net.py", "import socket\n")]),
    dict(name="T80 new sub-package of transport with websockets", edits=[("new", f"{TP}/sub/__init__.py", ""), ("new", f"{TP}/sub/w.py", "import websockets\n")]),
]
