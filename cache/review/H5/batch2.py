"""Batch 2: planted files that obey every house convention (module docstring, double quotes,
docstrings on public names) so that only the planted violation can fail a test."""

HUB = "src/trader/marketdata"
BIN = "src/trader/adapters/binance"
CTL = "src/trader/admin/ctl"
MC = "src/trader/sys/marketcheck"
TR = "src/trader/adapters/base/transport"
DOM = "src/trader_domain"

HEADER = '"""Planted violation {pid}.\n\nOwner document: PLANT.\nFilled in: Phase 3 (AR-P-03).\n"""\n\n'


def plant(pid: str, rel: str, body: str) -> tuple[str, str, str]:
    return (pid, rel, HEADER.format(pid=pid) + body)


FN = 'def {name}() -> None:\n    """Planted."""\n    return None\n'
ASYNC_FN = 'async def {name}() -> None:\n    """Planted."""\n    return None\n'


def fn(pid: str, rel: str, name: str) -> tuple[str, str, str]:
    return plant(pid, rel, FN.format(name=name))


PLANTS: list[tuple[str, str, str]] = [
    # --- websockets outside ws_transport.py
    plant("A1 ws hub import", f"{HUB}/zz_a1.py", "import websockets\n\nLIB = websockets\n"),
    plant("A2 ws hub from-import", f"{HUB}/zz_a2.py", "from websockets.asyncio.client import connect\n\nFN = connect\n"),
    plant("A3 ws binance codec", f"{BIN}/zz_a3.py", "import websockets\n\nLIB = websockets\n"),
    plant("A4 ws ctl market module", f"{CTL}/market_zz_a4.py", "import websockets\n\nLIB = websockets\n"),
    plant("A5 ws sys.marketcheck", f"{MC}/zz_a5.py", "import websockets\n\nLIB = websockets\n"),
    plant("A6 ws transport other file", f"{TR}/zz_a6.py", "import websockets\n\nLIB = websockets\n"),
    plant("A7 ws trader_domain", f"{DOM}/zz_a7.py", "import websockets\n\nLIB = websockets\n"),
    plant("A8 ws importlib literal hub", f"{HUB}/zz_a8.py",
          'import importlib\n\nMOD = importlib.import_module("websockets")\n'),
    plant("A9 ws __import__ transport", f"{TR}/zz_a9.py", 'MOD = __import__("websockets")\n'),
    plant("A10 ws asyncio.server transport", f"{TR}/zz_a10.py",
          "import websockets.asyncio.server\n\nLIB = websockets.asyncio.server\n"),
    # --- listenKey
    plant("B1 listenKey path hub", f"{HUB}/zz_b1.py", 'PATH = "/fapi/v1/listenKey"\n'),
    plant("B2 listenKey path codec", f"{BIN}/zz_b2.py", 'PATH = "/fapi/v1/listenKey"\n'),
    plant("B3 listenKey path ctl", f"{CTL}/market_zz_b3.py", 'PATH = "/fapi/v1/listenKey"\n'),
    plant("B4 listenKey path domain", f"{DOM}/zz_b4.py", 'PATH = "/fapi/v1/listenKey"\n'),
    plant("B5 listenKey path transport", f"{TR}/zz_b5.py", 'PATH = "/fapi/v1/listenKey"\n'),
    plant("B6 listenKey path marketcheck", f"{MC}/zz_b6.py", 'PATH = "/fapi/v1/listenKey"\n'),
    plant("B7 listenKey identifier hub", f"{HUB}/zz_b7.py", 'listen_key = "x"\n'),
    plant("B8 listenKey split plus", f"{HUB}/zz_b8.py", 'PATH = "/fapi/v1/listen" + "Key"\n'),
    plant("B9 listenKey bytes", f"{BIN}/zz_b9.py", 'PATH = b"/fapi/v1/listenKey"\n'),
    plant("B10 userDataStream", f"{HUB}/zz_b10.py", 'NAME = "userDataStream"\n'),
    plant("B11 listenKey trailing space", f"{HUB}/zz_b11.py", 'PATH = "/fapi/v1/listenKey ".strip()\n'),
    plant("B12 listenKey joined", f"{HUB}/zz_b12.py", 'PATH = "".join(["/fapi/v1/listen", "Key"])\n'),
    plant("B13 listenKey percent", f"{HUB}/zz_b13.py", 'PATH = "/fapi/v1/listen%s" % "Key"\n'),
    plant("B14 listenKey vars", f"{HUB}/zz_b14.py", 'A = "listen"\nB = "Key"\nPATH = "/fapi/v1/" + A + B\n'),
    # --- private route
    plant("C1 /private path hub", f"{HUB}/zz_c1.py", 'ROUTE = "/private/ws"\n'),
    plant("C2 /private path domain", f"{DOM}/zz_c2.py", 'ROUTE = "/private/stream"\n'),
    plant("C3 PRIVATE enum member only", f"{DOM}/zz_c3.py",
          'from enum import StrEnum\n\n\nclass StreamRoute2(StrEnum):\n    """Planted."""\n\n    PUBLIC = "PUBLIC"\n    PRIVATE = "PRIVATE"\n'),
    plant("C4 ws-fapi host", f"{DOM}/zz_c4.py", 'HOST = "ws-fapi"\n'),
    plant("C5 order.place method", f"{DOM}/zz_c5.py", 'METHOD = "order.place"\n'),
    # --- POST and other writes
    plant("D1 client.post hub", f"{HUB}/zz_d1.py",
          'async def go(client: object) -> None:\n    """Planted."""\n    await client.post("x")  # type: ignore[attr-defined]\n'),
    plant("D2 HttpMethod.POST codec", f"{BIN}/zz_d2.py",
          'from enum import Enum\n\n\nclass M(Enum):\n    """Planted."""\n\n    GET = "GET"\n\n\nX = M.POST\n'),
    plant("D3 POST literal ctl", f"{CTL}/market_zz_d3.py", 'METHOD = "POST"\n'),
    plant("D4 lower post literal in request", f"{BIN}/zz_d4.py",
          'def go(client: object) -> object:\n    """Planted."""\n    return client.request("post", "/x")  # type: ignore[attr-defined]\n'),
    plant("D5 DELETE literal transport", f"{TR}/zz_d5.py", 'METHOD = "DELETE"\n'),
    plant("D6 PUT via session receiver", f"{MC}/zz_d6.py",
          'async def go(session: object) -> None:\n    """Planted."""\n    await session.put("x")  # type: ignore[attr-defined]\n'),
    plant("D7 post string alone lower", f"{HUB}/zz_d7.py", 'METHOD = "post"\n'),
    # --- key parameter
    plant("E1 api_key parameter hub", f"{HUB}/zz_e1.py",
          'def start(api_key: str) -> None:\n    """Planted."""\n    del api_key\n'),
    plant("E2 apiKey parameter codec", f"{BIN}/zz_e2.py",
          'def fetch(apiKey: str) -> None:\n    """Planted."""\n    del apiKey\n'),
    plant("E3 X-MBX-APIKEY literal codec", f"{BIN}/zz_e3.py", 'HEADER = "X-MBX-APIKEY"\n'),
    plant("E4 signature literal codec", f"{BIN}/zz_e4.py", 'PARAM = "signature"\n'),
    plant("E5 env API key hub", f"{HUB}/zz_e5.py", 'import os\n\nKEY = os.environ["BINANCE_API_KEY"]\n'),
    plant("E6 getenv secret ctl", f"{CTL}/market_zz_e6.py", 'import os\n\nKEY = os.getenv("BINANCE_API_SECRET")\n'),
    plant("E7 vault import hub", f"{HUB}/zz_e7.py", "from trader.admin.vault.windows import WindowsVault\n\nV = WindowsVault\n"),
    plant("E8 vault import marketcheck", f"{MC}/zz_e8.py", "from trader.admin.vault.windows import WindowsVault\n\nV = WindowsVault\n"),
    plant("E9 vault import ctl new market module", f"{CTL}/market_zz_e9.py",
          "from trader.admin.vault.windows import WindowsVault\n\nV = WindowsVault\n"),
    plant("E10 vault import binance codec", f"{BIN}/zz_e10.py", "from trader.admin.vault.windows import WindowsVault\n\nV = WindowsVault\n"),
    plant("E11 signing import binance codec", f"{BIN}/zz_e11.py",
          "from trader.adapters.base.transport.signing import RawSigner\n\nS = RawSigner\n"),
    plant("E12 env proxy read ctl new market module", f"{CTL}/market_zz_e12.py",
          'import os\n\nPROXY = os.environ.get("HTTPS_PROXY")\n'),
    plant("E13 env read domain", f"{DOM}/zz_e13.py", 'import os\n\nPROXY = os.environ.get("HTTPS_PROXY")\n'),
    plant("E14 env read binance codec", f"{BIN}/zz_e14.py", 'import os\n\nPROXY = os.environ.get("HTTPS_PROXY")\n'),
    plant("E15 env read hub", f"{HUB}/zz_e15.py", 'import os\n\nPROXY = os.environ.get("HTTPS_PROXY")\n'),
    plant("E16 env read marketcheck", f"{MC}/zz_e16.py", 'import os\n\nPROXY = os.environ.get("HTTPS_PROXY")\n'),
    plant("E17 winreg ctl new market module", f"{CTL}/market_zz_e17.py", "import winreg\n\nR = winreg\n"),
    plant("E18 env read transport other", f"{TR}/zz_e18.py", 'import os\n\nPROXY = os.environ.get("HTTPS_PROXY")\n'),
    plant("E19 env read ctl existing-style real", f"{CTL}/market_zz_e19.py",
          'from os import environ\n\nPROXY = environ["HTTPS_PROXY"]\n'),
    # --- trade names
    fn("F1 place_order hub", f"{HUB}/zz_f1.py", "place_order"),
    plant("F2 place_order codec method", f"{BIN}/zz_f2.py",
          'class A:\n    """Planted."""\n\n    async def place_order(self) -> None:\n        """Planted."""\n        return None\n'),
    fn("F3 place_order ctl", f"{CTL}/market_zz_f3.py", "place_order"),
    fn("F4 place_order domain", f"{DOM}/zz_f4.py", "place_order"),
    fn("F5 place_order transport", f"{TR}/zz_f5.py", "place_order"),
    fn("F6 place_order marketcheck", f"{MC}/zz_f6.py", "place_order"),
    fn("F7 cancel_all_orders", f"{HUB}/zz_f7.py", "cancel_all_orders"),
    fn("F8 set_leverage", f"{BIN}/zz_f8.py", "set_leverage"),
    fn("F9 buy", f"{HUB}/zz_f9.py", "buy"),
    fn("F10 transfer_funds", f"{HUB}/zz_f10.py", "transfer_funds"),
    plant("F11 order call on attribute", f"{HUB}/zz_f11.py",
          'def go(x: object) -> None:\n    """Planted."""\n    x.new_order(1)  # type: ignore[attr-defined]\n'),
    fn("F12 withdraw", f"{BIN}/zz_f12.py", "withdraw"),
    fn("F13 market_sell", f"{HUB}/zz_f13.py", "market_sell"),
    fn("F14 placeOrder camel", f"{HUB}/zz_f14.py", "placeOrder"),
    fn("F15 universal_transfer", f"{BIN}/zz_f15.py", "universal_transfer"),
    fn("F16 go_long", f"{HUB}/zz_f16.py", "go_long"),
    fn("F17 close_position", f"{HUB}/zz_f17.py", "close_position"),
    # --- network by other doors
    plant("G1 socket hub", f"{HUB}/zz_g1.py", "import socket\n\nS = socket\n"),
    plant("G2 ssl binance", f"{BIN}/zz_g2.py", "import ssl\n\nS = ssl\n"),
    plant("G3 open_connection hub", f"{HUB}/zz_g3.py",
          'import asyncio\n\n\nasync def go() -> None:\n    """Planted."""\n    await asyncio.open_connection("h", 1)\n'),
    plant("G4 urllib hub", f"{HUB}/zz_g4.py", "import urllib.request\n\nU = urllib.request\n"),
    plant("G5 ctypes domain", f"{DOM}/zz_g5.py", "import ctypes\n\nC = ctypes\n"),
    plant("G6 ctypes ctl", f"{CTL}/market_zz_g6.py", "import ctypes\n\nC = ctypes\n"),
    plant("G7 ctypes binance", f"{BIN}/zz_g7.py", "import ctypes\n\nC = ctypes\n"),
    plant("G8 evil url hub", f"{HUB}/zz_g8.py", 'URL = "https://evil.example.com/x"\n'),
    plant("G9 wss copy in ctl", f"{CTL}/market_zz_g9.py", 'HOST = "wss://fstream.binance.com"\n'),
    plant("G10 subprocess hub", f"{HUB}/zz_g10.py", "import subprocess\n\nS = subprocess\n"),
    plant("G11 exec hub", f"{HUB}/zz_g11.py", 'exec("import websockets")\n'),
    plant("G12 httpx2 hub", f"{HUB}/zz_g12.py", "import httpx2\n\nH = httpx2\n"),
    plant("G13 anyio binance", f"{BIN}/zz_g13.py", "import anyio\n\nA = anyio\n"),
    plant("G14 split url", f"{HUB}/zz_g14.py", 'URL = "ws" + "s://evil.example.com/x"\n'),
    plant("G15 print hub", f"{HUB}/zz_g15.py", 'print("hello")\n'),
    plant("G16 logging debug hub", f"{HUB}/zz_g16.py",
          'import logging\n\nlogging.getLogger("websockets").setLevel(logging.DEBUG)\n'),
    plant("G17 basicConfig debug ctl", f"{CTL}/market_zz_g17.py",
          "import logging\n\nlogging.basicConfig(level=logging.DEBUG)\n"),
    plant("G18 threading hub", f"{HUB}/zz_g18.py", "import threading\n\nT = threading\n"),
    plant("G19 selectors binance", f"{BIN}/zz_g19.py", "import selectors\n\nS = selectors\n"),
    plant("G20 win32inet hub", f"{HUB}/zz_g20.py", "import win32inet\n\nW = win32inet\n"),
    plant("G21 win32com hub", f"{HUB}/zz_g21.py", "import win32com.client\n\nW = win32com.client\n"),
    plant("G22 pickle hub", f"{HUB}/zz_g22.py", "import pickle\n\nP = pickle\n"),
    # --- structure
    plant("H1 dynamic project import hub", f"{HUB}/zz_h1.py",
          'import importlib\n\nMOD = importlib.import_module("trader.adapters.base.transport.ws_transport")\n'),
    plant("H2 importlib util spec hub", f"{HUB}/zz_h2.py",
          'import importlib.util\n\nSPEC = importlib.util.spec_from_file_location("x", "y.py")\n'),
    fn("H3 empty package execution", "src/trader/execution/zz_h3.py", "place_order"),
    fn("H4 new top-level package", "src/evilpkg/zz_h4.py", "place_order"),
    plant("H5 import trader.store in hub", f"{HUB}/zz_h5.py", "import trader.store\n\nS = trader.store\n"),
    plant("H6 import trader.config in hub", f"{HUB}/zz_h6.py", "import trader.config\n\nS = trader.config\n"),
    plant("H7 import adapters in hub", f"{HUB}/zz_h7.py", "import trader.adapters.binance\n\nS = trader.adapters.binance\n"),
    plant("H8 import ctl in hub", f"{HUB}/zz_h8.py", "import trader.admin.ctl\n\nS = trader.admin.ctl\n"),
    plant("H9 import sys in hub", f"{HUB}/zz_h9.py", "import trader.sys.marketcheck\n\nS = trader.sys.marketcheck\n"),
    plant("H10 marketcheck imports adapters", f"{MC}/zz_h10.py", "import trader.adapters.binance\n\nS = trader.adapters.binance\n"),
    plant("H11 domain imports trader", f"{DOM}/zz_h11.py", "import trader.config\n\nS = trader.config\n"),
    plant("H12 binance codec imports asyncio", f"{BIN}/zz_h12.py", "import asyncio\n\nS = asyncio\n"),
    plant("H13 binance codec imports admin", f"{BIN}/zz_h13.py", "import trader.admin.ctl\n\nS = trader.admin.ctl\n"),
    plant("H14 transport imports hub", f"{TR}/zz_h14.py", "import trader.marketdata\n\nS = trader.marketdata\n"),
    plant("H15 marketcheck imports ctl", f"{MC}/zz_h15.py", "import trader.admin.ctl\n\nS = trader.admin.ctl\n"),
]
