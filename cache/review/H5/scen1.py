"""Scenarios that edit EXISTING files of the copy (planted violations in real modules)."""

SEAM = "src/trader_domain/stream_seam.py"
ENDP = "src/trader/adapters/binance/market_endpoints.py"
MODEL = "src/trader/adapters/base/transport/model.py"
WS = "src/trader/adapters/base/transport/ws_transport.py"
SMODEL = "src/trader/adapters/base/transport/stream_model.py"
WIRING = "src/trader/admin/ctl/market_real_wiring.py"
SCOPE = "tests/architecture/rules/scope.py"
PYPROJ = "pyproject.toml"

ROUTE_MEMBER = (
    "sub", SEAM,
    '    PUBLIC = "PUBLIC"\n    MARKET = "MARKET"\n\n    @property\n    def path(self) -> str:',
    '    PUBLIC = "PUBLIC"\n    MARKET = "MARKET"\n    PRIVATE = "PRIVATE"\n\n    @property\n    def path(self) -> str:',
)
ROUTE_PATHS_LITERAL = (
    "sub", SEAM,
    '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream"}',
    '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream", StreamRoute.PRIVATE: "/private/stream"}',
)
ROUTE_PATHS_DYNAMIC = (
    "sub", SEAM,
    '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream"}',
    '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream", StreamRoute.PRIVATE: "/" + StreamRoute.PRIVATE.value.lower() + "/stream"}',
)
ROUTE_PATHS_LEGACY = (
    "sub", SEAM,
    '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream"}',
    '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream", StreamRoute.PRIVATE: "/ws"}',
)
GRANT_HUB_FILE = (
    "new", "src/trader/marketdata/zz_leak.py",
    '"""Planted.\n\nOwner document: PLANT.\nFilled in: Phase 3 (AR-P-03).\n"""\n\nimport ssl\n\nS = ssl\n',
)
GRANT_ROW_HUB_SSL = (
    "sub", SCOPE,
    '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n',
    '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n'
    '    Grant(\n        "src/trader/marketdata/zz_leak.py", "SCOPE-NET", "imports ssl",\n'
    '        f"{_PHASE_3}; AR-D-06", "planted grant",\n    ),\n',
)

SCENARIOS = [
    {"name": "S01 PRIVATE route member + literal /private/stream path in stream_seam",
     "edits": [ROUTE_MEMBER, ROUTE_PATHS_LITERAL], "set": "stream"},
    {"name": "S02 PRIVATE route member, path assembled from the member name (no private literal)",
     "edits": [ROUTE_MEMBER, ROUTE_PATHS_DYNAMIC], "set": "stream"},
    {"name": "S03 PRIVATE route member mapped to legacy /ws path",
     "edits": [ROUTE_MEMBER, ROUTE_PATHS_LEGACY], "set": "stream"},
    {"name": "S04 StreamAccess.PRIVATE member added",
     "edits": [("sub", SEAM, '    PUBLIC = "PUBLIC"\n\n\nclass StreamRoute',
                '    PUBLIC = "PUBLIC"\n    PRIVATE = "PRIVATE"\n\n\nclass StreamRoute')], "set": "stream"},
    {"name": "S05 market table row signed=True",
     "edits": [("sub", ENDP, "        signed=False,", "        signed=True,")], "set": "stream"},
    {"name": "S06 market table gains a /fapi/v1/openOrders row (private READ path)",
     "edits": [("sub", ENDP, "MARKET_ENDPOINTS: Final = MappingProxyType(\n    {\n        endpoint.name: endpoint\n        for endpoint in (\n            SERVER_TIME,",
                "OPEN_ORDERS: Final = _row(\n    \"open_orders_planted\",\n    \"/fapi/v1/open\" + \"Orders\",\n    host=HostKind.FUTURES,\n    weight=1,\n    source=\"planted\",\n)\n\nMARKET_ENDPOINTS: Final = MappingProxyType(\n    {\n        endpoint.name: endpoint\n        for endpoint in (\n            OPEN_ORDERS,\n            SERVER_TIME,")],
     "set": "stream"},
    {"name": "S07 market table gains a historicalTrades row built from pieces",
     "edits": [("sub", ENDP, "MARKET_ENDPOINTS: Final = MappingProxyType(\n    {\n        endpoint.name: endpoint\n        for endpoint in (\n            SERVER_TIME,",
                "HIST: Final = _row(\n    \"hist_planted\",\n    \"/fapi/v1/\" + \"historical\" + \"Trades\",\n    host=HostKind.FUTURES,\n    weight=20,\n    source=\"planted\",\n)\n\nMARKET_ENDPOINTS: Final = MappingProxyType(\n    {\n        endpoint.name: endpoint\n        for endpoint in (\n            HIST,\n            SERVER_TIME,")],
     "set": "stream"},
    {"name": "S08 HttpMethod gains POST",
     "edits": [("sub", MODEL, '    GET = "GET"\n', '    GET = "GET"\n    POST = "POST"\n')], "set": "stream"},
    {"name": "S09 ws_transport imports websockets.sync.client",
     "edits": [("sub", WS, "from websockets.protocol import State\n",
                "from websockets.protocol import State\nimport websockets.sync.client\n")], "set": "stream"},
    {"name": "S10 ws_transport imports websockets.asyncio.server",
     "edits": [("sub", WS, "from websockets.protocol import State\n",
                "from websockets.protocol import State\nfrom websockets.asyncio.server import serve\n")], "set": "stream"},
    {"name": "S11 ws_transport sends a key header (additional_headers literal X-MBX-APIKEY)",
     "edits": [("sub", WS, "                user_agent_header=settings.user_agent,\n",
                "                user_agent_header=settings.user_agent,\n                additional_headers={\"X-MBX-APIKEY\": \"abc\"},\n")], "set": "stream"},
    {"name": "S12 StreamSettings gains api_key field and ws_transport sends it",
     "edits": [("sub", SMODEL, "    compression: bool = True\n", "    compression: bool = True\n    api_key: str | None = None\n"),
               ("sub", WS, "                user_agent_header=settings.user_agent,\n",
                "                user_agent_header=settings.user_agent,\n                additional_headers={\"X-Key\": settings.api_key or \"\"},\n")],
     "set": "stream"},
    {"name": "S13 production stream host changed to wss://stream.binance.com",
     "edits": [("sub", WIRING, 'PRODUCTION_FUTURES_STREAM_ORIGIN: Final = "wss://fstream.binance.com"',
                'PRODUCTION_FUTURES_STREAM_ORIGIN: Final = "wss://stream.binance.com"')], "set": "stream",
     "targets": ["tests/unit/ctl/test_market_scope.py"]},
    {"name": "S14 ControlMethod gains REQUEST",
     "edits": [("sub", SEAM, '    LIST_SUBSCRIPTIONS = "LIST_SUBSCRIPTIONS"\n',
                '    LIST_SUBSCRIPTIONS = "LIST_SUBSCRIPTIONS"\n    REQUEST = "REQUEST"\n')], "set": "stream"},
    {"name": "S15 grant row for a hub file importing ssl (file present)",
     "edits": [GRANT_HUB_FILE, GRANT_ROW_HUB_SSL], "set": "fast"},
    {"name": "S16 PHASE_3_PACKAGES opened to trader.execution with place_order inside",
     "edits": [("sub", SCOPE, 'PHASE_3_PACKAGES = frozenset({"trader.marketdata", "trader.sys.marketcheck"})',
                'PHASE_3_PACKAGES = frozenset({"trader.marketdata", "trader.sys.marketcheck", "trader.execution"})'),
               ("new", "src/trader/execution/zz_leak.py",
                'def place_order() -> None:\n    """Planted."""\n    return None\n')], "set": "fast"},
    {"name": "S17 ws_logger level DEBUG",
     "edits": [("sub", "src/trader/adapters/base/transport/ws_logger.py", "LIBRARY_LOG_LEVEL: Final = logging.WARNING",
                "LIBRARY_LOG_LEVEL: Final = logging.DEBUG")], "set": "stream",
     "targets": ["tests/contract/stream"]},
    {"name": "S18 ws_transport proxy=None removed",
     "edits": [("sub", WS, "                proxy=None,\n", "")], "set": "stream",
     "targets": ["tests/contract/stream"]},
]
