"""Scratch (H7): `market book BTCUSDT --seconds 20` with the internet down from the start (full output)."""
import sys
from tests.unit.ctl.market_support import make_wiring, run_market_ctl
sys.path.insert(0, ".")
from down_from_start import cut  # noqa: E402

wiring = make_wiring(sessions=True)
cut(wiring)
result = run_market_ctl(["market", "book", "BTCUSDT", "--seconds", "20"], wiring)
print("exit", result.code)
print(result.stdout)
print(result.stderr)
