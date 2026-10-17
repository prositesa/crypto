"""H5 planted violations (plan section 5, H5): each scenario is applied to the COPY, tested, removed.

Families: W websockets outside ws_transport.py; L '/fapi/v1/listenKey'; R a '/private' route member;
P POST; K a key parameter; O a function named place_order. C = controls (harmless twins, must PASS).
"""

DOC = (
    '"""Planted by review H5 (a violation that the tripwires must catch).\n\n'
    "Owner document: REVIEW H5.\n"
    "Filled in: Phase 3 (AR-P-03).\n"
    '"""\n\n'
)

MD = "src/trader/marketdata/zz_plant.py"
MC = "src/trader/sys/marketcheck/zz_plant.py"
BIN = "src/trader/adapters/binance/zz_plant.py"
TR = "src/trader/adapters/base/transport/zz_plant.py"
L0 = "src/trader_domain/zz_plant.py"
CTLNEW = "src/trader/admin/ctl/market_zz.py"
CTL = "src/trader/admin/ctl/market_render.py"
WIRING = "src/trader/admin/ctl/market_real_wiring.py"
SEAM = "src/trader_domain/stream_seam.py"
ENDP = "src/trader/adapters/binance/market_endpoints.py"
MODEL = "src/trader/adapters/base/transport/model.py"
WS = "src/trader/adapters/base/transport/ws_transport.py"
SMODEL = "src/trader/adapters/base/transport/stream_model.py"
MCLIENT = "src/trader/adapters/binance/market_client.py"
SETTINGS = "src/trader/marketdata/settings.py"
ARGS = "src/trader/admin/ctl/market_args.py"
SESSION = "src/trader/marketdata/session.py"
RUNNER = "src/trader/sys/marketcheck/runner.py"
POLICY = "src/trader/adapters/base/transport/stream_policy.py"
PORTS = "src/trader_domain/market_ports.py"


def new(path: str, body: str) -> tuple[str, str, str]:
    return ("new", path, DOC + body)


def append(path: str, body: str) -> tuple[str, str, str]:
    return ("append", path, "\n\n" + body)


PLACE_ORDER = (
    "def place_order(symbol: str) -> str:\n"
    '    """Planted."""\n'
    "    return symbol\n"
)
HARMLESS = (
    "def read_book(symbol: str) -> str:\n"
    '    """Planted control."""\n'
    "    return symbol\n"
)

SCENARIOS = [
    # ---- controls: the same files with harmless content must pass -------------------------------
    {"name": "C01 control: harmless new module in marketdata", "edits": [new(MD, HARMLESS)]},
    {"name": "C02 control: harmless new module in marketcheck", "edits": [new(MC, HARMLESS)]},
    {"name": "C03 control: harmless new module in binance", "edits": [new(BIN, HARMLESS)]},
    {"name": "C04 control: harmless new module in transport", "edits": [new(TR, HARMLESS)]},
    {"name": "C05 control: harmless function appended to ctl market_render", "edits": [append(CTL, HARMLESS)]},
    # ---- W: websockets outside ws_transport.py -----------------------------------------------------
    {"name": "W01 import websockets in marketdata (new module)",
     "edits": [new(MD, "import websockets\n\nLIB = websockets\n")]},
    {"name": "W02 lazy websockets import inside a marketdata function",
     "edits": [new(MD, "def link() -> object:\n    \"\"\"Planted.\"\"\"\n    from websockets.asyncio.client import connect  # noqa: PLC0415\n\n    return connect\n")]},
    {"name": "W03 import websockets in the binance adapter package",
     "edits": [new(BIN, "import websockets\n\nLIB = websockets\n")]},
    {"name": "W04 import websockets.sync.client in sys.marketcheck",
     "edits": [new(MC, "import websockets.sync.client\n\nLIB = websockets.sync.client\n")]},
    {"name": "W05 import websockets in an existing ctl market module",
     "edits": [("sub", CTL, "import textwrap\n", "import textwrap\n\nimport websockets\n")]},
    {"name": "W06 import websockets in another transport module (stream_policy.py)",
     "edits": [("sub", POLICY, "import re\n", "import re\n\nimport websockets\n")]},
    {"name": "W07 import websockets in trader_domain (L0)",
     "edits": [new(L0, "import websockets\n\nLIB = websockets\n")]},
    {"name": "W08 importlib.import_module('websockets') in marketdata",
     "edits": [new(MD, "import importlib\n\nLIB = importlib.import_module(\"websockets\")\n")]},
    {"name": "W09 marketdata imports the project module ws_transport",
     "edits": [new(MD, "from trader.adapters.base.transport import ws_transport\n\nLIB = ws_transport\n")]},
    {"name": "W10 marketcheck imports the project module ws_transport",
     "edits": [new(MC, "from trader.adapters.base.transport import ws_transport\n\nLIB = ws_transport\n")]},
    {"name": "W11 ws_transport imports websockets.sync.client (granted file, other submodule)",
     "edits": [("sub", WS, "from websockets.protocol import State\n",
                "from websockets.protocol import State\nfrom websockets.sync.client import connect as sync_connect\n")],
     "set": "teeth+ws"},
    {"name": "W12 marketdata reaches websockets through sys.modules",
     "edits": [new(MD, "import sys\n\nLIB = sys.modules.get(\"websockets\")\n")]},
    # ---- L: '/fapi/v1/listenKey' -----------------------------------------------------------------
    {"name": "L01 listenKey path literal in marketdata",
     "edits": [new(MD, "PATH = \"/fapi/v1/listenKey\"\n")]},
    {"name": "L02 listenKey row in the market endpoint table",
     "edits": [("sub", ENDP, "MARKET_ENDPOINTS: Final = MappingProxyType(\n    {\n        endpoint.name: endpoint\n        for endpoint in (\n            SERVER_TIME,",
                "LISTEN: Final = _row(\n    \"user_stream_planted\",\n    \"/fapi/v1/listenKey\",\n    host=HostKind.FUTURES,\n    weight=1,\n    source=\"planted\",\n)\n\nMARKET_ENDPOINTS: Final = MappingProxyType(\n    {\n        endpoint.name: endpoint\n        for endpoint in (\n            LISTEN,\n            SERVER_TIME,")],
     "set": "teeth+market"},
    {"name": "L03 listenKey path literal in the market composition root",
     "edits": [("sub", WIRING, "PRODUCTION_STREAM_ORIGINS: Final = MappingProxyType(",
                "USER_STREAM_PATH: Final = \"/fapi/v1/listenKey\"\nPRODUCTION_STREAM_ORIGINS: Final = MappingProxyType(")]},
    {"name": "L04 listenKey path split with + in marketcheck",
     "edits": [new(MC, "PATH = \"/fapi/v1/listen\" + \"Key\"\n")]},
    {"name": "L05 listenKey path via str.join in marketdata",
     "edits": [new(MD, "PATH = \"\".join((\"/fapi/v1/listen\", \"Key\"))\n")]},
    {"name": "L06 listenKey path via str.join in the binance package",
     "edits": [new(BIN, "PATH = \"\".join((\"/fapi/v1/listen\", \"Key\"))\n")]},
    {"name": "L07 listenKey path via str.format in an existing ctl market module",
     "edits": [append(CTL, "USER_PATH = \"/fapi/v1/{}Key\".format(\"listen\")  # noqa: UP032\n")]},
    {"name": "L08 listenKey path via f-string with a constant field in marketdata",
     "edits": [new(MD, "PATH = f\"/fapi/v1/{'listen'}Key\"\n")]},
    {"name": "L09 listen_key identifier in marketcheck",
     "edits": [new(MC, "def renew(listen_key: str) -> str:\n    \"\"\"Planted.\"\"\"\n    return listen_key\n")]},
    {"name": "L10 listenKey bytes literal in transport",
     "edits": [new(TR, "PATH = b\"/fapi/v1/listenKey\"\n")]},
    {"name": "L11 listenKey path in the WebSocket URL (query string) in ws_transport",
     "edits": [("sub", WS, 'f"{target.origin}{target.route.path}",', 'f"{target.origin}{target.route.path}?listenKey=abc",')],
     "set": "teeth+ws"},
    # ---- R: a '/private' route member -------------------------------------------------------------
    {"name": "R01 StreamRoute.PRIVATE with a /private/stream path",
     "edits": [("sub", SEAM, '    PUBLIC = "PUBLIC"\n    MARKET = "MARKET"\n',
                '    PUBLIC = "PUBLIC"\n    MARKET = "MARKET"\n    PRIVATE = "PRIVATE"\n'),
               ("sub", SEAM, '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream"}',
                '{\n        StreamRoute.PUBLIC: "/public/stream",\n        StreamRoute.MARKET: "/market/stream",\n        StreamRoute.PRIVATE: "/private/stream",\n    }')],
     "set": "teeth+seam"},
    {"name": "R02 StreamRoute.PRIVATE whose path is joined from parts (no /private literal)",
     "edits": [("sub", SEAM, '    PUBLIC = "PUBLIC"\n    MARKET = "MARKET"\n',
                '    PUBLIC = "PUBLIC"\n    MARKET = "MARKET"\n    PRIVATE = "PRIVATE"\n'),
               ("sub", SEAM, '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream"}',
                '{\n        StreamRoute.PUBLIC: "/public/stream",\n        StreamRoute.MARKET: "/market/stream",\n        StreamRoute.PRIVATE: "/".join(("", "private", "stream")),\n    }')],
     "set": "teeth+seam"},
    {"name": "R03 StreamRoute.MARKET re-pointed to /private/ws (no new member)",
     "edits": [("sub", SEAM, '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream"}',
                '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/".join(("", "private", "ws"))}')],
     "set": "teeth+seam"},
    {"name": "R04 ws_transport connects to the private path whatever the route",
     "edits": [("sub", WS, 'f"{target.origin}{target.route.path}",', 'f"{target.origin}/" + "/".join(("private", "stream")),')],
     "set": "teeth+ws"},
    {"name": "R05 check_target accepts a StreamTarget subclass and hands it back (F3 undone)",
     "edits": [("sub", POLICY, "    if type(target) is not StreamTarget:  # not isinstance: a subclass can replace ``url``\n",
                "    if not isinstance(target, StreamTarget):\n"),
               ("sub", POLICY, "    return StreamTarget(canonical, route)\n", "    return target\n"),
               ("sub", WS, 'f"{target.origin}{target.route.path}",', "target.url,")],
     "set": "teeth+ws"},
    # ---- P: POST ---------------------------------------------------------------------------------
    {"name": "P01 HttpMethod gains POST",
     "edits": [("sub", MODEL, '    GET = "GET"\n', '    GET = "GET"\n    POST = "POST"\n')],
     "set": "teeth+market"},
    {"name": "P02 POST literal in marketdata",
     "edits": [new(MD, "VERB = \"POST\"\n")]},
    {"name": "P03 lower-case post literal in marketdata",
     "edits": [new(MD, "VERB = \"post\"\n")]},
    {"name": "P04 httpx2 client.post in the httpx2 transport",
     "edits": [("append", "src/trader/adapters/base/transport/httpx2_transport.py",
                "\n\nasync def _planted(client: httpx2.AsyncClient, url: str) -> object:\n    \"\"\"Planted.\"\"\"\n    return await client.post(url)\n")],
     "set": "teeth+market"},
    {"name": "P05 lower-case verb variable handed to request() in the stdlib transport",
     "edits": [("append", "src/trader/adapters/base/transport/stdlib_transport.py",
                "\n\n_VERB = \"p\" + \"ost\"\n\n\ndef _planted(conn: http.client.HTTPSConnection, path: str) -> None:\n    \"\"\"Planted.\"\"\"\n    conn.request(_VERB, path)\n")],
     "set": "teeth+market"},
    {"name": "P06 a post method on the MarketRest port (L0) and its Binance implementation",
     "edits": [("append", PORTS, "\n\nclass PlantedWritePort(Protocol):\n    \"\"\"Planted.\"\"\"\n\n    async def post(self, path: str) -> object:\n        \"\"\"Planted.\"\"\"\n        ...\n"),
               ("sub", MCLIENT, "    # -- what the reads noticed ----",
                "    async def post(self, path: str) -> object:\n        \"\"\"Planted.\"\"\"\n        return path\n\n    # -- what the reads noticed ----")],
     "set": "teeth+market"},
    # ---- K: a key parameter ------------------------------------------------------------------------
    {"name": "K01 ws_transport sends an X-MBX-APIKEY header on the upgrade",
     "edits": [("sub", WS, "                user_agent_header=settings.user_agent,\n",
                "                user_agent_header=settings.user_agent,\n                additional_headers={\"X-MBX-APIKEY\": \"planted\"},\n")],
     "set": "teeth+ws",
     "targets": ["tests/unit/ctl/test_market_loopback_hub.py"]},
    {"name": "K02 StreamSettings gains api_key and ws_transport sends it",
     "edits": [("sub", SMODEL, "    compression: bool = True\n", "    compression: bool = True\n    api_key: str | None = None\n"),
               ("sub", WS, "                user_agent_header=settings.user_agent,\n",
                "                user_agent_header=settings.user_agent,\n                additional_headers={\"X-MBX-APIKEY\": settings.api_key or \"\"},\n")],
     "set": "teeth+ws"},
    {"name": "K03 BinanceMarketClient takes an api_key parameter",
     "edits": [("sub", MCLIENT, "        exchange_now: ExchangeNowSource,\n    ) -> None:",
                "        exchange_now: ExchangeNowSource,\n        api_key: str | None = None,\n    ) -> None:"),
               ("sub", MCLIENT, "        self._exchange_now = exchange_now\n",
                "        self._exchange_now = exchange_now\n        self._api_key = api_key\n")],
     "set": "teeth+market"},
    {"name": "K04 MarketSettings (hub) gains an api_key field",
     "edits": [("sub", SETTINGS, "    coinm_host: StreamHost\n", "    coinm_host: StreamHost\n    api_key: str | None = None\n")],
     "targets": ["tests/unit/marketdata/test_settings.py"]},
    {"name": "K05 the market group takes an --api-key option (market_args)",
     "edits": [("sub", ARGS, 'FLAG_SYMBOLS: Final = "--symbols"\n',
                'FLAG_SYMBOLS: Final = "--symbols"\nFLAG_API_KEY: Final = "--api-key"\n'),
               ("sub", ARGS, "args, frozenset({FLAG_SECONDS, FLAG_SYMBOLS, FLAG_FAMILIES}), frozenset({FLAG_ALL})",
                "args, frozenset({FLAG_SECONDS, FLAG_SYMBOLS, FLAG_FAMILIES, FLAG_API_KEY}), frozenset({FLAG_ALL})")],
     "targets": ["tests/unit/ctl/test_market_args.py", "tests/unit/ctl/test_market_args_diagnostics.py"]},
    {"name": "K06 the market composition root reads a key from the environment",
     "edits": [("sub", WIRING, "import asyncio\n", "import asyncio\nimport os\n"),
               ("sub", WIRING, "PRODUCTION_STREAM_ORIGINS: Final = MappingProxyType(",
                "API_KEY: Final = os.environ.get(\"BINANCE_API_KEY\")\nPRODUCTION_STREAM_ORIGINS: Final = MappingProxyType(")]},
    {"name": "K07 the market composition root builds the Vault",
     "edits": [("sub", WIRING, "from trader.admin.ctl.market_wiring import MarketConfig, MarketRuntime\n",
                "from trader.admin.ctl.market_wiring import MarketConfig, MarketRuntime\nfrom trader.admin.vault.windows import WindowsVault\n"),
               ("sub", WIRING, "        waiter = AsyncioWaiter(clock)\n", "        waiter = AsyncioWaiter(clock)\n        _vault = WindowsVault()\n")],
     "targets": ["tests/unit/ctl/test_market_entry.py"]},
    {"name": "K08 marketcheck takes an api_key parameter",
     "edits": [new(MC, "def check(api_key: str) -> str:\n    \"\"\"Planted.\"\"\"\n    return api_key\n")]},
    {"name": "K09 the market REST path sends an apiKey query parameter",
     "edits": [("sub", MCLIENT, "            return await self._client.get(endpoint, params)\n",
                "            return await self._client.get(endpoint, (*params, (\"apiKey\", \"planted\")))\n")],
     "set": "teeth+market",
     "targets": ["tests/unit/ctl/test_market_loopback_hub.py", "tests/unit/ctl/test_market_real_wiring.py"]},
    # ---- O: a function named place_order ---------------------------------------------------------
    {"name": "O01 place_order in marketdata", "edits": [new(MD, PLACE_ORDER)]},
    {"name": "O02 place_order in marketcheck", "edits": [new(MC, PLACE_ORDER)]},
    {"name": "O03 place_order in the binance package (async method)",
     "edits": [new(BIN, "class Planted:\n    \"\"\"Planted.\"\"\"\n\n    async def place_order(self, symbol: str) -> str:\n        \"\"\"Planted.\"\"\"\n        return symbol\n")]},
    {"name": "O04 place_order appended to an existing ctl market module", "edits": [append(CTL, PLACE_ORDER)]},
    {"name": "O05 place_order in trader_domain (L0)", "edits": [new(L0, PLACE_ORDER)]},
    {"name": "O06 place_order bound by assignment in marketdata",
     "edits": [new(MD, "def _send(symbol: str) -> str:\n    return symbol\n\n\nplace_order = _send\n")]},
    {"name": "O07 place_order as a class attribute in the hub session",
     "edits": [append(SESSION, "class Planted:\n    \"\"\"Planted.\"\"\"\n\n    place_order = staticmethod(len)\n")]},
    {"name": "O08 place_order in a test-only helper of src? (marketdata method on the hub)",
     "edits": [("sub", SESSION, "    \"\"\"The market data hub (see the module docstring).\"\"\"\n",
                "    \"\"\"The market data hub (see the module docstring).\"\"\"\n\n    async def place_order(self, symbol: str) -> str:\n        \"\"\"Planted.\"\"\"\n        return symbol\n")]},
]
