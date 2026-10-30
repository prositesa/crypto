from decimal import Decimal as D

from tests.safebox import guard_support as gs
from trader_safebox.guard.backstops import (
    Answer,
    B1Engine,
    MemoryStars,
    Protected,
    ProtectionLocks,
)
from trader_safebox.wire import Venue

S = 1_000_000_000
T0 = gs.NOW_NS
SYM = gs.SYMBOL


def pos(**kw):
    base = {"grew_at_ns": T0}
    base.update(kw)
    return gs.held(**base)


# 1. Duplicate B1 (c) closes: marks every second after 15 s, reads answered after the next mark
b1 = B1Engine(MemoryStars(), ProtectionLocks())
b1.track(Protected(venue=Venue.BINANCE, position=pos(), tick=D("0.01")))
key = (Venue.BINANCE, SYM)
reads = []
for t in range(0, 18):
    r = b1.mark(key, D("98.9"), T0 + t * S)
    if r:
        reads.append((t, r.trigger.value))
print("confirm reads requested by B1(c):", reads)
acts = []
for i in range(3):
    b1.mark(key, D("98.9"), T0 + (18 + i) * S)  # next tick before the read lands
    acts += b1.confirmed(key, pos(mark="98.9"), T0 + (18 + i) * S)
print("close actions sent (no ACK yet):", [(a.form.value, str(a.qty)) for a in acts])

# 2. A failed (transport) B1 stop is never retried until growth
b1 = B1Engine(MemoryStars(), ProtectionLocks())
b1.track(Protected(venue=Venue.BYBIT, position=pos(stops=()), tick=D("0.01")))
key = (Venue.BYBIT, SYM)
b1.poll(T0 + 10 * S)
a = b1.confirmed(key, pos(stops=()), T0 + 10 * S)
print("first stop:", [(x.form.value, str(x.qty)) for x in a])
print("answer FAILED ->", b1.answered(key, a[0], Answer.FAILED, T0 + 11 * S))
later = []
polls = 0
for t in (20, 40, 80, 300):
    rs = b1.poll(T0 + t * S)
    polls += len(rs)
    for _r in rs:
        later += b1.confirmed(key, pos(stops=()), T0 + t * S)
print("confirm reads:", polls, "retries after FAILED, position still uncovered:", later)
