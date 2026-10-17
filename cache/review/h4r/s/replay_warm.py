"""The T18 weekend recording through the WHOLE hub, with the activity rate warm (H4).

The shipped replay runs 78 s with data.activity_window_s = 300 s, so the rate EWMA is ~23 percent
warm and every adaptive silence limit is about 4x too long. Here the window is shortened to 10 s
(the EWMA is then warm within the recording, as the shipped one is after about 10 minutes of a real
day); everything else is the registry default. Reported: per symbol, the seconds after the 20 s
warm-up that its BOOK_TOP input is STALE, and the gate.
"""
import collections
from tests.integration.marketdata.recording import load_recording
from tests.integration.marketdata.replay import Replay
from trader_domain.market_quality import DataState, InputKind

for label, overrides in (("shipped defaults", {}), ("activity_window_s=10", {"activity_window_s": 10})):
    result = Replay(load_recording("weekend"), policy_overrides=overrides).run()
    stale = collections.Counter(); closed = collections.Counter(); seen = collections.Counter()
    for second in result.trace.seconds:
        if second < 20_000:
            continue
        for symbol, verdict in result.trace.symbols[second].items():
            if verdict.excluded:
                continue
            seen[symbol] += 1
            top = next((i for i in verdict.inputs if i.kind is InputKind.BOOK_TOP), None)
            if top is not None and top.state is DataState.STALE:
                stale[symbol] += 1
            if not verdict.gate_open:
                closed[symbol] += 1
    print(f"== {label}: seconds judged {len(result.trace.seconds)}; symbols with a STALE book top: {len(stale)}")
    for symbol, n in stale.most_common(12):
        print(f"   {symbol.encode('ascii', 'backslashreplace').decode():16s} BOOK_TOP STALE {n}/{seen[symbol]} s, gate closed {closed[symbol]}/{seen[symbol]} s")
