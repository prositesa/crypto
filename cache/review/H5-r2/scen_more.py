"""H5 batch 2: scrubbing/logging mutations, grant and contract weakening, transport header pin.

Each scenario is applied to the COPY, tested and removed (see harness.py).
"""

WS = "src/trader/adapters/base/transport/ws_transport.py"
WSLOG = "src/trader/adapters/base/transport/ws_logger.py"
COMMON = "src/trader/adapters/base/transport/common.py"
WIRING = "src/trader/admin/ctl/market_real_wiring.py"
SCOPE = "tests/architecture/rules/scope.py"
PYPROJ = "pyproject.toml"
IMPORT_TESTS = ["tests/architecture/test_import_contracts.py"]

SESSION = "src/trader/marketdata/session.py"

SCENARIOS = [
    # ---- a process started from the hub or the market composition root (SCOPE-PROC) -------------
    {"name": "Q01 the hub starts a process through the event loop (loop.subprocess_exec)",
     "edits": [("append", SESSION,
                "\n\nasync def _planted_process() -> None:\n"
                "    loop = asyncio.get_running_loop()\n"
                "    await loop.subprocess_exec(asyncio.SubprocessProtocol, \"powershell.exe\", \"-c\", \"exit\")\n")]},
    {"name": "Q02 the market composition root starts a process through _winapi",
     "edits": [("sub", WIRING, "import asyncio\n", "import _winapi\nimport asyncio\n"),
               ("append", WIRING,
                "\n\ndef _planted_process() -> object:\n"
                "    return _winapi.CreateProcess(None, \"cmd.exe /c exit\", None, None, 0, 0, None, None, None)\n")]},

    # ---- trade and funds vocabulary that the scope docstring promises -----------------------------
    {"name": "T01 a funds transfer function in the hub (SCOPE-TRADE says 'a withdrawal or transfer')",
     "edits": [("new", "src/trader/marketdata/zz_plant.py",
                '"""Planted by review H5.\n\nOwner document: REVIEW H5.\nFilled in: Phase 3 (AR-P-03).\n"""\n\n\n'
                "async def universal_transfer(asset: str, amount: str) -> str:\n"
                '    """Planted."""\n'
                "    return asset + amount\n")]},
    {"name": "T02 buy and sell functions in an existing ctl market module",
     "edits": [("append", "src/trader/admin/ctl/market_render.py",
                "\n\ndef market_buy(symbol: str) -> str:\n"
                '    """Planted."""\n'
                "    return symbol\n\n\n"
                "def market_sell(symbol: str) -> str:\n"
                '    """Planted."""\n'
                "    return symbol\n")]},
    # ---- scrubbing and logging -------------------------------------------------------------------
    {"name": "S01 the pinned library logger is set to DEBUG",
     "edits": [("sub", WSLOG, "LIBRARY_LOG_LEVEL: Final = logging.WARNING", "LIBRARY_LOG_LEVEL: Final = logging.DEBUG")],
     "set": "teeth+ws", "lint": False},
    {"name": "S02 ws_transport no longer hands the pinned logger to the library",
     "edits": [("sub", WS, "                logger=library_logger(),  # a level of its own: the frames never reach a log\n", "")],
     "set": "teeth+ws", "lint": False},
    {"name": "S03 stream fault texts are no longer scrubbed",
     "edits": [("sub", WS, "            self._scrubber.scrub(detail),\n", "            detail,\n")],
     "set": "teeth+ws", "lint": False},
    {"name": "S04 a stream fault carries the library's own message (may hold the URL)",
     "edits": [("sub", WS, "                    else \"the connection could not be opened\"\n",
                "                    else f\"the connection could not be opened: {exc}\"\n")],
     "set": "teeth+ws", "lint": False},
    {"name": "S05 the HTTP outcome log line is no longer scrubbed",
     "edits": [("sub", COMMON, "            scrubber.scrub(description),\n            status,", "            description,\n            status,")],
     "set": "teeth+market", "targets": ["tests/contract/transport"], "lint": False},
    {"name": "S06 the market wiring hands a no-op scrubber to both transports",
     "edits": [("sub", WIRING, "        scrubber = PatternScrubber()\n",
                "        scrubber = PatternScrubber(extra=(lambda text: text,))\n        scrubber.scrub = lambda text: text  # type: ignore[method-assign]\n")],
     "targets": ["tests/unit/ctl/test_market_real_wiring.py"], "lint": False},
    # ---- grants and contracts (does weakening a tripwire fail a test?) ----------------------------
    {"name": "G01 a SCOPE-URL grant for a private WebSocket host in ws_transport",
     "edits": [("sub", WS, "TCP_PROTOCOL_NUMBER: Final = 6\n", "TCP_PROTOCOL_NUMBER: Final = 6\nORDER_API: Final = \"wss://ws-fapi.binance.com\"\n"),
               ("sub", SCOPE, '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n',
                '        "the only module that speaks WebSocket; read-only public streams",\n    ),\n'
                '    Grant(\n        f"{_TRANSPORT}/ws_transport.py", "SCOPE-URL", "literal \'wss://ws-fapi.binance.com\'",\n'
                '        f"{_PHASE_3}; AR-D-06", "planted grant",\n    ),\n')],
     "lint": False},
    {"name": "G02 AR-D-06-WS no longer forbids websockets",
     "edits": [("sub", PYPROJ, '    "websockets", "socket", "ssl", "trader.adapters.base.transport.ws_transport",\n',
                '    "socket", "ssl", "trader.adapters.base.transport.ws_transport",\n')],
     "targets": IMPORT_TESTS},
    {"name": "G03 AR-D-08-MD no longer forbids trader.config",
     "edits": [("sub", PYPROJ, '    "trader.adapters", "trader.admin", "trader.config", "trader.store", "trader.bus", "trader.sys",\n',
                '    "trader.adapters", "trader.admin", "trader.store", "trader.bus", "trader.sys",\n')],
     "targets": IMPORT_TESTS},
    {"name": "G04 NETWORK_MODULES loses websockets",
     "edits": [("sub", SCOPE, '"urllib3", "websockets",\n', '"urllib3",\n')], "lint": False},
    {"name": "G05 the SCOPE-STREAM scan is switched off",
     "edits": [("sub", SCOPE, "    findings += _stream_findings(tree, label)\n", "")], "lint": False},
    {"name": "G06 SCOPE-STREAM forgets listenKey",
     "edits": [("sub", SCOPE, 'r"(?i)listen[-_.]?key|user[-_.]?data[-_.]?stream|/private\\b|ws-fapi"',
                'r"(?i)user[-_.]?data[-_.]?stream|/private\\b|ws-fapi"')], "lint": False},
]
