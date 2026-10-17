"""H6 r2: two bootstrap runs back to back; does the pace of intel.history.weight_per_min hold?

The hub starts watching the first N symbols (book.watch_symbols); at t=<add_at> s the owner calls
hub.watch() with the rest of the 25. The keeper reads the history of the second group in a SECOND
run (the first one is still going), which starts with a new WeightPacer.
argv: <first_group_size> <add_at_s>
"""

import sys
from collections import Counter

import simcore
from simcore import S, Sim, run_async

ALL = list(simcore.WATCH)


def sliding_peak(rows: list[tuple[int, int]]) -> tuple[int, int]:
    best, at = 0, 0
    for i, (t, _) in enumerate(rows):
        total = sum(w for (u, w) in rows[: i + 1] if t - u < 60 * S)
        if total > best:
            best, at = total, t
    return best, at


async def scenario(first: int, add_at: int) -> Sim:
    simcore.WATCH = ALL[:first]
    sim = Sim(history=True)
    simcore.WATCH = ALL  # frames are pushed for all 25 (books of the late group can sync)
    rig = sim.rig
    async with rig.hub:
        await sim.seconds(add_at)
        result = rig.hub.watch(ALL[first:])
        print("watch() added", len(result.added))
        await sim.seconds(240)
        from trader_domain.order_book import BookState
        print("not SYNCED at the end:", [
            (s, None if rig.hub.view.symbol(s) is None else rig.hub.view.symbol(s).book_state)
            for s in simcore.WATCH
            if rig.hub.view.symbol(s) is None or rig.hub.view.symbol(s).book_state is not BookState.SYNCED
        ])
    return sim


def main() -> None:
    first, add_at = int(sys.argv[1]), int(sys.argv[2])
    sim = run_async(scenario(first, add_at))
    pages = [(r[0], r[3]) for r in sim.ledger if r[4] and r[5] == "klines_page"]
    peak, at = sliding_peak(pages)
    print(f"bootstrap pages admitted: {len(pages)}, weight {sum(w for _, w in pages)}")
    print(f"bootstrap weight in the busiest sliding 60 s: {peak} (window ending t={(at - sim.t0) // S}s); "
          "intel.history.weight_per_min = 600")
    everything = [(r[0], r[3]) for r in sim.ledger if r[4]]
    print("whole pool, busiest sliding 60 s:", sliding_peak(everything)[0])
    print("refused:", dict(Counter(r[2] for r in sim.ledger if not r[4])))
    keeper = sim.rig.hub.diagnostics().keeper
    print("keeper:", keeper)


main()


def detail() -> None:
    first, add_at = int(sys.argv[1]), int(sys.argv[2])
    sim = run_async(scenario(first, add_at))
    print("timeline (s, books synced of 25, pool60):", [t for t in sim.timeline if t[0] % 5 == 0][:30])
    refused = [((r[0] - sim.t0) // S, r[2], r[5]) for r in sim.ledger if not r[4]]
    print("refused (t, read):", refused)


if len(sys.argv) > 3:
    detail()
