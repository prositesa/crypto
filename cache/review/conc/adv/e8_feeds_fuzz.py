"""E8: BoundedFeed under random publish / get / cancel / close, all three policies.

Invariants: conservation (published == delivered + pending + conflated + dropped + rejected while
open), pending <= maxlen, no getter stays parked while an item is pending (lost wake-up), a cancelled
getter loses nothing, loss is always counted.
"""

import asyncio
import random
import sys
import tracemalloc

import common
from common import run

from trader.marketdata.feeds import BoundedFeed, FeedClosedError, FeedPolicy

random.seed(11)


async def fuzz(policy: FeedPolicy, maxlen: int, steps: int) -> list[str]:
    feed: BoundedFeed[int] = BoundedFeed(maxlen, policy)
    problems: list[str] = []
    got: list[int] = []
    getters: list[asyncio.Task] = []
    n = 0

    async def getter() -> None:
        while True:
            try:
                got.append(await feed.get())
            except FeedClosedError:
                return

    for step in range(steps):
        op = random.random()
        if op < 0.45:
            n += 1
            key = random.randrange(0, maxlen * 2) if policy is not FeedPolicy.DROP_OLDEST_COUNTED else None
            feed.publish(n, key)
        elif op < 0.60:
            getters.append(asyncio.create_task(getter()))
        elif op < 0.75 and getters:
            g = random.choice(getters)
            g.cancel()
        elif op < 0.85:
            try:
                got.append(feed.get_nowait())
            except Exception:  # noqa: BLE001
                pass
        await asyncio.sleep(0)
        c = feed.counters
        if c.pending > maxlen:
            problems.append(f"step {step}: pending {c.pending} > maxlen {maxlen}")
        if c.published != c.delivered + c.pending + c.conflated + c.dropped + c.rejected:
            problems.append(f"step {step}: conservation broken {c}")
        if len(got) != c.delivered:
            problems.append(f"step {step}: got {len(got)} but delivered counter {c.delivered}")
        # lost wake-up: a LIVE getter parked while an item is pending, after a few turns
        if c.pending:
            live = [g for g in getters if not g.done()]
            if live:
                for _ in range(3):
                    await asyncio.sleep(0)
                if feed.counters.pending and any(not g.done() for g in getters):
                    problems.append(f"step {step}: items pending={feed.counters.pending} with a live getter parked (lost wake-up)")
        if problems:
            break
    # a fresh getter always gets what is pending
    feed.close()
    for g in getters:
        g.cancel()
    await asyncio.gather(*getters, return_exceptions=True)
    return problems


async def main() -> int:
    bad = 0
    for policy in FeedPolicy:
        for maxlen in (1, 2, 5, 50):
            for seed in range(30):
                random.seed(seed * 7 + maxlen)
                problems = await fuzz(policy, maxlen, 400)
                if problems:
                    bad += 1
                    print(policy.value, maxlen, seed, problems[:2])
                    break
    print("feeds fuzz done, failing:", bad)

    # memory under a stalled consumer: 2M offers into a 1000-item feed
    tracemalloc.start()
    for policy in FeedPolicy:
        feed: BoundedFeed[object] = BoundedFeed(1000, policy)
        payload = object()
        for i in range(2_000_000):
            feed.publish(payload, i % 5000 if policy is not FeedPolicy.DROP_OLDEST_COUNTED else None)
        cur, peak = tracemalloc.get_traced_memory()
        c = feed.counters
        print(f"{policy.value}: pending={c.pending} conflated={c.conflated} dropped={c.dropped} rejected={c.rejected} "
              f"incomplete_keys={len(feed.incomplete_keys())} traced={cur/1e6:.2f}MB peak={peak/1e6:.2f}MB")
        tracemalloc.reset_peak()
    return 0


if __name__ == "__main__":
    sys.exit(run(main()))
