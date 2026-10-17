"""LA-MV1 follow-up: page 2 of Bybit linear status=Closed (delisted), by cursor. One keyless GET."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture  # noqa: E402

raw = Path(sys.argv[1])
p1 = json.loads(json.loads((raw / "instruments_linear_status_closed.json").read_text(encoding="utf-8"))["body_text"])
cur = p1["result"]["nextPageCursor"]
n = 2
while cur and n <= 3:
    b = capture.get(raw, f"instruments_linear_status_closed_p{n}", "https://api.bybit.com", "/v5/market/instruments-info",
                    {"category": "linear", "status": "Closed", "limit": "1000", "cursor": cur})
    cur = ((b or {}).get("result") or {}).get("nextPageCursor") or ""
    n += 1
print("next cursor after last page:", repr(cur))
