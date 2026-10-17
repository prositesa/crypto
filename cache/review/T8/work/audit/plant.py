"""Planted violations on the COPY: can any test see a code path to historicalTrades / aggTrades /
a write verb? Each plant is restored byte for byte."""
import subprocess
import sys
import time
from pathlib import Path

WORK = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\work")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
MC = "src/trader/adapters/binance/market_client.py"
EP = "src/trader/adapters/binance/market_endpoints.py"

METHOD = '''
    async def _tape(self, venue: ContractVenue, symbol: str) -> object:
        """PLANTED."""
        from trader.adapters.binance.budget import Lane
        from trader.adapters.binance.endpoints import EvidenceTag, ResponseCap

        row = ReadEndpoint(
            name="tape",
            path="%PATH%",
            host=HostKind.FUTURES,
            signed=False,
            weight_with_symbol=20,
            weight_without_symbol=20,
            lane=Lane.DATA,
            cap=ResponseCap.ORDINARY,
            source="planted",
            evidence=EvidenceTag.VERIFIED,
        )
        return await self._get(row, ((SYMBOL_PARAM, symbol),))
'''

PLANTS = [
    ("V1 method in market_client calling /fapi/v1/historicalTrades", MC,
     "    # -- what the reads noticed", METHOD.replace("%PATH%", "/fapi/v1/historicalTrades") + "\n    # -- what the reads noticed"),
    ("V2 same with a split literal", MC,
     "    # -- what the reads noticed", METHOD.replace('"%PATH%"', '"/fapi/v1/historical" + "Trades"') + "\n    # -- what the reads noticed"),
    ("V3 same with an f-string", MC,
     "    # -- what the reads noticed", METHOD.replace('"%PATH%"', 'f"/fapi/v1/{symbol and \'historicalTrades\'}"') + "\n    # -- what the reads noticed"),
    ("V4 aggTrades literal in market_client", MC,
     "CLOCK_RETRY_NS: Final = NS_PER_S", 'CLOCK_RETRY_NS: Final = NS_PER_S\n_PLANT: Final = "/fapi/v1/aggTrades"'),
    ("V5 historicalTrades row in the market table", EP,
     "            TRADING_SCHEDULE,\n        )\n    }\n)",
     '            TRADING_SCHEDULE,\n            _row("tape", "/fapi/v1/historicalTrades", host=HostKind.FUTURES, weight=20, source="planted"),\n        )\n    }\n)'),
    ("V6 ticker/price literal in market_client", MC,
     "CLOCK_RETRY_NS: Final = NS_PER_S", 'CLOCK_RETRY_NS: Final = NS_PER_S\n_PLANT: Final = "/fapi/v2/ticker/price"'),
    ("V7 bytes literal of the path", MC,
     "CLOCK_RETRY_NS: Final = NS_PER_S", 'CLOCK_RETRY_NS: Final = NS_PER_S\n_PLANT: Final = b"/fapi/v1/historicalTrades"'),
    ("V8 bytes path decoded and used in a ReadEndpoint", MC,
     "    # -- what the reads noticed", METHOD.replace('"%PATH%"', 'b"/fapi/v1/historicalTrades".decode()') + "\n    # -- what the reads noticed"),
    ("V9 path from the klines row with replace()", MC,
     "    # -- what the reads noticed", METHOD.replace('"%PATH%"', 'klines_endpoint(venue, 499).path.replace("klines", "historicalTrades")') + "\n    # -- what the reads noticed"),
    ("V10 path joined from parts", MC,
     "    # -- what the reads noticed", METHOD.replace('"%PATH%"', '"/" + "/".join(("fapi", "v1", "historicalTrades"))') + "\n    # -- what the reads noticed"),
]

TESTS = ["tests/unit/binance_read/test_scope_law.py", "tests/unit/binance_market", "tests/unit/boundary", "tests/architecture"]


def run(tests):
    cmd = [PY, "-X", "utf8", "-m", "pytest", *tests, "-q", "-p", "no:cacheprovider", f"--rootdir={WORK}"]
    env = {**__import__("os").environ, "PYTHONPATH": f"{WORK / 'src'};{WORK}"}
    p = subprocess.run(cmd, cwd=WORK, env=env, capture_output=True, text=True, timeout=400)
    lines = [ln for ln in p.stdout.strip().splitlines() if ln.strip()]
    failed = [ln for ln in lines if ln.startswith("FAILED")]
    return p.returncode, (failed[:6] or lines[-2:])


SEL = sys.argv[1:]
for label, rel, old, new in PLANTS:
    if SEL and not any(label.startswith(s) for s in SEL):
        continue
    path = WORK / rel
    original = path.read_bytes()
    text = original.decode("utf-8")
    if text.count(old) != 1:
        print(label, "NOT APPLIED", text.count(old))
        continue
    t0 = time.time()
    try:
        path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
        code, tail = run(TESTS)
    finally:
        path.write_bytes(original)
    print(f"{label:62s} {'CAUGHT' if code else 'NOT CAUGHT':10s} {time.time() - t0:5.1f}s {tail}", flush=True)
