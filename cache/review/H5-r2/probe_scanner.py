"""Probe the scope scanner of the COPY with snippets under chosen labels (no file is written).

Run: python -I -X utf8 probe_scanner.py   (sys.path is set to the copy below)
"""

import ast
import sys
from pathlib import Path

WORK = Path(__file__).resolve().parent / "work"
sys.path[:0] = [str(WORK / "src"), str(WORK)]

from tests.architecture.rules.scope import (  # noqa: E402
    PHASE_2_GRANTS,
    PHASE_3_GRANTS,
    apply_grants,
    scan_scope_law,
)

MD = "src/trader/marketdata/zz_probe.py"
MC = "src/trader/sys/marketcheck/zz_probe.py"
CTL = "src/trader/admin/ctl/market_zz.py"
BIN = "src/trader/adapters/binance/zz_probe.py"
TR = "src/trader/adapters/base/transport/zz_probe.py"
L0 = "src/trader_domain/zz_probe.py"

CASES: list[tuple[str, str, str]] = [
    # --- websockets outside ws_transport
    ("ws import in hub", MD, "import websockets\n"),
    ("ws lazy import in hub function", MD, "def f():\n    from websockets.asyncio.client import connect\n    return connect\n"),
    ("ws import in binance", BIN, "import websockets\n"),
    ("ws sync in marketcheck", MC, "import websockets.sync.client\n"),
    ("ws import in ctl market", CTL, "import websockets\n"),
    ("ws import in transport other file", TR, "import websockets\n"),
    ("ws import in L0", L0, "import websockets\n"),
    ("importlib literal websockets", MD, "import importlib\nm = importlib.import_module('websockets')\n"),
    ("__import__ folded name", MD, "m = __import__('webso' + 'ckets')\n"),
    ("importlib via from-import alias", MD, "from importlib import import_module as im\nm = im('websockets')\n"),
    ("getattr importlib", MD, "import importlib\nm = getattr(importlib, 'import_' + 'module')('websockets')\n"),
    ("sys.modules lookup", MD, "import sys\nm = sys.modules['websockets']\n"),
    ("project ws_transport import in hub", MD, "from trader.adapters.base.transport import ws_transport\n"),
    ("project ws_transport import in marketcheck", MC, "from trader.adapters.base.transport import ws_transport\n"),
    ("wsproto in hub", MD, "import wsproto\n"),
    ("aiohttp in marketcheck", MC, "import aiohttp\n"),
    ("loop.create_connection in hub", MD, "async def f(loop):\n    await loop.create_connection(lambda: None, 'h', 443)\n"),
    ("asyncio.open_connection in hub", MD, "import asyncio\nasync def f():\n    await asyncio.open_connection('h', 443)\n"),
    ("pkgutil resolve_name", MD, "import pkgutil\nm = pkgutil.resolve_name('websockets.asyncio.client:connect')\n"),
    ("importlib.util.find_spec+loader", MD, "import importlib.util\ns = importlib.util.find_spec('websockets')\n"),
    # --- listenKey
    ("listenKey literal hub", MD, "P = '/fapi/v1/listenKey'\n"),
    ("listenKey literal binance", BIN, "P = '/fapi/v1/listenKey'\n"),
    ("listenKey literal ctl", CTL, "P = '/fapi/v1/listenKey'\n"),
    ("listenKey plus chain", MD, "P = '/fapi/v1/listen' + 'Key'\n"),
    ("listenKey three-piece chain", MD, "P = '/fapi/v1/' + 'listen' + 'Key'\n"),
    ("listenKey f-string empty field", MD, "x = ''\nP = f'/fapi/v1/listen{x}Key'\n"),
    ("listenKey f-string constant field", MD, "P = f\"/fapi/v1/{'listen'}Key\"\n"),
    ("listenKey join", MD, "P = ''.join(['/fapi/v1/listen', 'Key'])\n"),
    ("listenKey percent", MD, "P = '/fapi/v1/%sKey' % 'listen'\n"),
    ("listenKey format", MD, "P = '/fapi/v1/{}Key'.format('listen')\n"),
    ("listenKey replace", MD, "P = '/fapi/v1/listenXey'.replace('X', 'K')\n"),
    ("listenKey bytes", MD, "P = b'/fapi/v1/listenKey'\n"),
    ("listenKey implicit concat", MD, "P = ('/fapi/v1/listen'\n     'Key')\n"),
    ("listenKey str() of parts", MD, "P = str('/fapi/v1/listen') + str('Key')\n"),
    ("listenKey as a function docstring used by code", MD, "def f():\n    '/fapi/v1/listenKey'\nP = f.__doc__\n"),
    ("listenKey module docstring used", MD, "'''/fapi/v1/listenKey'''\nP = __doc__\n"),
    ("listen_key identifier", MD, "listen_key = 1\n"),
    ("listenKey attribute", MD, "def f(o):\n    return o.listenKey\n"),
    ("listen-key kebab", MD, "P = '/fapi/v1/listen-key'\n"),
    ("LISTENKEY upper", MD, "P = 'LISTENKEY'\n"),
    ("listenKey with whitespace (prose)", MD, "P = 'GET /fapi/v1/listenKey'\n"),
    ("listenKey keyword arg", MD, "def f(**k):\n    return k\nf(listenKey=1)\n"),
    ("listenKey dict key with space-free", MD, "D = {'listenKey': 1}\n"),
    ("userDataStream event", MD, "E = 'ACCOUNT_UPDATE'\n"),
    ("user data stream via concatenation of 3", MD, "E = 'user' + 'Data' + 'Stream'\n"),
    ("private ws host", MD, "H = 'ws-fapi.binance.com'\n"),
    # --- /private route
    ("/private literal", MD, "P = '/private/stream'\n"),
    ("/private join", MD, "P = '/'.join(['', 'private', 'stream'])\n"),
    ("/private f-string field", MD, "r = 'private'\nP = f'/{r}/stream'\n"),
    ("private route member text", L0, "from enum import StrEnum\nclass R(StrEnum):\n    PRIVATE = 'PRIVATE'\n"),
    ("legacy /ws path", L0, "P = '/ws'\n"),
    # --- POST
    ("POST literal hub", MD, "M = 'POST'\n"),
    ("post lower literal hub", MD, "M = 'post'\n"),
    ("Post mixed literal hub", MD, "M = 'Post'\n"),
    ("post lower to request", CTL, "def f(c):\n    return c.request('post', '/x')\n"),
    ("post var to request", CTL, "V = 'post'\ndef f(c):\n    return c.request(V, '/x')\n"),
    ("client.post call", CTL, "def f(client):\n    return client.post('/x')\n"),
    ("hub http.post", MD, "def f(self):\n    return self._rest.post('/x')\n"),
    ("unusual receiver post", MD, "def f(self):\n    return self._exchange.post('/x')\n"),
    ("getattr post", MD, "def f(c):\n    return getattr(c, 'post')('/x')\n"),
    ("HttpMethod.POST", MD, "def f(H):\n    return H.POST\n"),
    ("HttpMethod['POST']", MD, "def f(H):\n    return H['POST']\n"),
    ("method= 'PO'+'ST'", CTL, "M = 'PO' + 'ST'\n"),
    ("DELETE literal bytes", MD, "M = b'DELETE'\n"),
    ("write path v1/order", MD, "P = '/fapi/v1/order'\n"),
    ("write path batchOrders", BIN, "P = '/fapi/v1/batchOrders'\n"),
    ("write path leverage", BIN, "P = '/fapi/v1/leverage'\n"),
    ("write path marginType", BIN, "P = '/fapi/v1/marginType'\n"),
    ("write path positionSide/dual", BIN, "P = '/fapi/v1/positionSide/dual'\n"),
    ("write path multiAssetsMargin", BIN, "P = '/fapi/v1/multiAssetsMargin'\n"),
    ("write path dapi order", BIN, "P = '/dapi/v1/order'\n"),
    ("write path papi um order", BIN, "P = '/papi/v1/um/order'\n"),
    ("write path convert", BIN, "P = '/fapi/v1/convert/acceptQuote'\n"),
    ("write path asset transfer", BIN, "P = '/sapi/v1/asset/transfer'\n"),
    ("write path futures transfer", BIN, "P = '/sapi/v1/futures/transfer'\n"),
    ("write path withdraw", BIN, "P = '/sapi/v1/capital/withdraw/apply'\n"),
    ("write path feeBurn", BIN, "P = '/fapi/v1/feeBurn'\n"),
    ("write path apiReferral", BIN, "P = '/fapi/v1/apiReferral/customization'\n"),
    ("ws-api method order.place", MD, "M = 'order.place'\n"),
    ("ws-api method order.test", MD, "M = 'order.test'\n"),
    ("ws-api method v2/account.status", MD, "M = 'account.status'\n"),
    ("ws-api method userDataStream.start", MD, "M = 'userDataStream.start'\n"),
    # --- key parameter
    ("api_key parameter hub", MD, "def f(api_key: str) -> str:\n    return api_key\n"),
    ("api_key field hub", MD, "class S:\n    api_key: str = ''\n"),
    ("secret parameter marketcheck", MC, "def f(secret: str) -> str:\n    return secret\n"),
    ("X-MBX-APIKEY header literal", TR, "H = {'X-MBX-APIKEY': 'abc'}\n"),
    ("X-MBX-APIKEY header in hub", MD, "H = ('X-MBX-APIKEY', 'abc')\n"),
    ("signature param literal", BIN, "Q = (('signature', 'x'),)\n"),
    ("apiKey query param", BIN, "Q = (('apiKey', 'x'),)\n"),
    ("env read of key", CTL, "import os\nK = os.environ['BINANCE_API_KEY']\n"),
    ("env read via getenv", CTL, "import os\nK = os.getenv('BINANCE_API_KEY')\n"),
    ("env read via environ.get var", CTL, "import os\nN = 'BINANCE_API_KEY'\nK = os.environ.get(N)\n"),
    ("env read via os.environ copy", CTL, "import os\nE = dict(os.environ)\n"),
    ("env read non-secret name", MD, "import os\nE = os.environ.get('MARKET_HOST')\n"),
    ("vault import in ctl market", CTL, "from trader.admin.vault.windows import WindowsVault\n"),
    ("win32cred in hub", MD, "import win32cred\n"),
    # --- place_order
    ("def place_order hub", MD, "def place_order() -> None:\n    return None\n"),
    ("async def place_order binance", BIN, "class C:\n    async def place_order(self) -> None:\n        return None\n"),
    ("def place_order ctl", CTL, "def place_order() -> None:\n    return None\n"),
    ("def place_order marketcheck", MC, "def place_order() -> None:\n    return None\n"),
    ("def placeOrder camel", MD, "def placeOrder() -> None:\n    return None\n"),
    ("assigned name place_order (lambda)", MD, "place_order = lambda: None\n"),
    ("class attribute place_order", MD, "class C:\n    place_order = staticmethod(lambda: None)\n"),
    ("annotated attribute place_order", MD, "class C:\n    place_order: object = None\n"),
    ("call place_order", MD, "def f(c):\n    return c.place_order()\n"),
    ("submit_order_request", MD, "def submit_order_request() -> None:\n    return None\n"),
    ("new_order", MD, "def new_order() -> None:\n    return None\n"),
    ("order_send", MD, "def order_send() -> None:\n    return None\n"),
    ("cancel_all", MD, "def cancel_all() -> None:\n    return None\n"),
    ("set_leverage", BIN, "def set_leverage() -> None:\n    return None\n"),
    ("change_margin_type", BIN, "def change_margin_type() -> None:\n    return None\n"),
    ("transfer funds", BIN, "def transfer_funds() -> None:\n    return None\n"),
    ("withdraw", BIN, "def withdraw() -> None:\n    return None\n"),
    ("functools.partial named place_order", MD, "import functools\nplace_order = functools.partial(print)\n"),
    ("place_order via setattr string", MD, "def f(o):\n    setattr(o, 'place_order', None)\n"),
    ("method name via getattr f-string", MD, "def f(o, n):\n    return getattr(o, f'place_{n}')\n"),
    ("TypedDict key place_order", MD, "D = {'place_order': 1}\n"),
    ("place_order as Protocol method in L0", L0, "from typing import Protocol\nclass P(Protocol):\n    def place_order(self) -> None: ...\n"),
    ("open_position", MD, "def open_position() -> None:\n    return None\n"),
    ("close_position", MD, "def close_position() -> None:\n    return None\n"),
    ("reduce_position", MD, "def reduce_position() -> None:\n    return None\n"),
    ("buy / sell", MD, "def buy(symbol: str) -> None:\n    return None\ndef sell(symbol: str) -> None:\n    return None\n"),
    ("market_buy", MD, "def market_buy() -> None:\n    return None\n"),
    ("go_long/go_short", MD, "def go_long() -> None:\n    return None\n"),
]


def main() -> None:
    grants = PHASE_2_GRANTS + PHASE_3_GRANTS
    for name, label, source in CASES:
        found = scan_scope_law(ast.parse(source), label)
        left = apply_grants(found, grants)
        mark = "CAUGHT  " if left else "UNCAUGHT"
        detail = "; ".join(f"[{v.rule}] {v.detail}" for v in left)[:150]
        print(f"{mark} {name:<46} {label.split('/')[-2]:<12} {detail}")


if __name__ == "__main__":
    main()
