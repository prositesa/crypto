import json
from pathlib import Path
spec = [dict(id="S7_adapter_loses_server_time_ms", file="src/trader/adapters/binance/adapter.py",
  old="    async def server_time_ms(self) -> int:", new="    async def server_time_ms_renamed(self) -> int:",
  tests=["tests/unit/exchange_core/test_read_only_guard.py::test_the_real_adapters_of_the_binance_package_are_read_only"])]
Path(r"C:\Users\NSDAA\CRYPTO\.cache\review-tests\spec5.json").write_text(json.dumps(spec), encoding="utf-8")
