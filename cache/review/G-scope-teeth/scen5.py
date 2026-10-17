MD = "src/trader/marketdata/leak.py"
BIN = "src/trader/adapters/binance/leak.py"
TP = "src/trader/adapters/base/transport"

SCENARIOS = [
    dict(name="X00 control: marketdata imports asyncio and trader_domain.stream_seam (must pass)", edits=[("new", MD, "import asyncio\n\nfrom trader_domain.stream_seam import StreamRoute\n\nX = (asyncio, StreamRoute)\n")]),
    dict(name="X01 marketdata importlib.import_module('trader.adapters.binance')", edits=[("new", MD, "import importlib\n\nm = importlib.import_module('trader.adapters.binance')\n")]),
    dict(name="X02 marketdata __import__ of ws_transport", edits=[("new", MD, "m = __import__('trader.adapters.base.transport.ws_transport')\n")]),
    dict(name="X03 marketdata relative import of adapters", edits=[("new", MD, "from .. import adapters\n")]),
    dict(name="X04 marketdata relative import of ws_transport", edits=[("new", MD, "from ..adapters.base.transport import ws_transport\n")]),
    dict(name="X05 binance pkg uses the factory create_stream_transport", edits=[("new", BIN, "from trader.adapters.base.transport import create_stream_transport\n")]),
    dict(name="X06 marketdata importlib.import_module('trader.config')", edits=[("new", MD, "import importlib\n\nm = importlib.import_module('trader.config')\n")]),
    dict(name="X07 binance imports ws_transport via relative import", edits=[("new", BIN, "from ..base.transport import ws_transport\n")]),
    dict(name="X08 match-class keyword listen_key (kwd_attrs)", edits=[("new", MD, "def f(x: object) -> None:\n    match x:\n        case dict(listen_key=1):\n            pass\n")]),
    dict(name="X09 transport pkg: lower-case .put( call in stdlib_transport", edits=[("append", f"{TP}/stdlib_transport.py", "\n\ndef _w(conn: object) -> None:\n    conn.put('x')  # type: ignore[attr-defined]\n")]),
    dict(name="X10 transport pkg: lower-case .delete( call in ws_transport", edits=[("append", f"{TP}/ws_transport.py", "\n\ndef _w(conn: object) -> None:\n    conn.delete('x')  # type: ignore[attr-defined]\n")]),
]
