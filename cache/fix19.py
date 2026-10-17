from pathlib import Path

p = Path("tests/unit/ctl/test_market_real_wiring.py")
s = p.read_text(encoding="utf-8")
s = s.replace(
    "    real_http, real_streams = wiring_module.create_transport, wiring_module.create_stream_transport\n",
    "    real_http, real_streams = create_transport, create_stream_transport\n",
)
s = s.replace(
    "    real = wiring_module.create_stream_transport\n",
    "    real = create_stream_transport\n",
)
s = s.replace(
    "    real = wiring_module.create_transport\n",
    "    real = create_transport\n",
)
s = s.replace(
    "from trader.adapters.base.transport import StreamSettings, TransportKind\n",
    "from trader.adapters.base.transport import (\n    StreamSettings,\n    TransportKind,\n    create_stream_transport,\n    create_transport,\n)\n",
)
p.write_text(s, encoding="utf-8", newline="\n")
