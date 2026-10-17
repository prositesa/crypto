"""R3: two books of one link that keep breaking together: does the hourly allowance still hold?

The common-cause rule refunds the rebuilds of a burst and the link is asked to restart ONCE per
generation. If that connection is not actually ended (the restart was refused, or arrives late),
every later joint break of the same generation is again a common cause: refunded, immediate.
"""

import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import _boot  # noqa: E402,F401
from tests.unit.marketdata.bookkit import BTC, ETH, PUBLIC, make_sync_world, ok, snapshot  # noqa: E402
from trader.marketdata.resync import ResyncPolicy, ResyncSettings  # noqa: E402
from trader_domain.clock import NS_PER_S  # noqa: E402
from collections import Counter  # noqa: E402

# 1) the policy alone: two symbols on one link, joint breaks every 30 s for one hour
policy = ResyncPolicy(ResyncSettings(max_per_hour=6, cooloff_ns=600 * NS_PER_S, common_fraction=0.5))
verdicts = Counter()
t = 0
for i in range(120):
    t = i * 30 * NS_PER_S
    for sym, off in ((BTC, 0), (ETH, 1)):
        d = policy.request(sym, PUBLIC, t + off * NS_PER_S, 2)
        verdicts[(d.verdict.value, d.common_cause)] += 1
print("policy, 2 books on the link, joint breaks every 30 s for 1 h:", dict(verdicts),
      "in window BTC", policy.in_window(BTC, t), "ETH", policy.in_window(ETH, t))
policy = ResyncPolicy(ResyncSettings(max_per_hour=6, cooloff_ns=600 * NS_PER_S, common_fraction=0.5))
verdicts = Counter()
for i in range(120):
    d = policy.request(BTC, PUBLIC, i * 30 * NS_PER_S, 2)
    verdicts[(d.verdict.value, d.common_cause)] += 1
print("policy, the same book alone breaking every 30 s for 1 h:", dict(verdicts))

# 2) the synchroniser: the fault sink is told but the connection is NOT ended (same generation)
sw = make_sync_world()  # BTC and ETH on fstream/public, registry defaults
sync = sw.sync
asked = []
sync.set_fault_sink(lambda link, gen, syms: asked.append((link, gen, syms)))
sync.link_live(PUBLIC, 1)
next_id = {BTC: 200, ETH: 200}
requests = 0
for cycle in range(120):  # one joint break every 30 s
    for sym in (BTC, ETH):
        sw.feed(sym, next_id[sym], next_id[sym] + 5, next_id[sym] - 1)  # straddles the snapshot below
    for req in sync.poll(sw.now):
        requests += 1
        sync.snapshot_arrived(req, ok(snapshot(next_id[req.symbol] + 2)))
    # both books now SYNCED at next_id+5; a hole in both chains (pu does not match): joint GAP
    for sym in (BTC, ETH):
        sw.feed(sym, next_id[sym] + 20, next_id[sym] + 25, next_id[sym] + 10)
        next_id[sym] += 100
    sw.advance(30)
c = sync.counters
print("synchroniser, sink told but connection kept, 1 h:", "snapshots requested", requests,
      "desyncs", c.desyncs, "resyncs scheduled", c.resyncs_scheduled, "limited", c.resyncs_limited,
      "common cause events", c.common_cause_events, "restarts asked", len(asked),
      "policy", sync.resync_policy.counters)
