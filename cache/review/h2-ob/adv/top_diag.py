"""Diagnose one long-lived top corruption: was the wrong level the TOP, and why no check fired."""

import json
import sys
from decimal import Decimal as Dec

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import _boot  # noqa: E402,F401
import replay_all  # noqa: E402
from replay_all import Replay, src_dq  # noqa: E402

name = sys.argv[1] if len(sys.argv) > 1 else "dq-rules/c3 PUNDIXUSDT"
k = int(sys.argv[2]) if len(sys.argv) > 2 else 40
src = next(s for s in src_dq() if s["name"] == name)

trace = []
orig_deliver = Replay.deliver


def deliver(self, text):
    out = orig_deliver(self, text)
    if self.corrupt_price is not None and self.healed is None:
        b = self.book()
        e = self.sync._active_entry(self.src["symbol"])  # noqa: SLF001
        tc = None if e is None or e.topcheck is None else e.topcheck.counters
        top = None if b is None else b.top()
        kind = json.loads(text)["data"].get("e")
        trace.append((round((self.sw.now - self.fault_ns) / 1e6), kind,
                      None if top is None else (str(top.bid), str(top.bid_quantity)),
                      top is not None and top.bid == self.corrupt_price,
                      None if tc is None else (tc.matched, tc.mismatched, tc.expired, tc.uncovered),
                      None if b is None else b.state.value))
    return out


Replay.deliver = deliver
r = Replay(src, fault=("top", k)).run()
print("corrupt price", "healed after", r["healed_after_events"], "events", r["healed_ms"], "ms; detected", r["detected_after_events"])
for row in trace[:80]:
    print("  ", row)
