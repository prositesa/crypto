"""H6 r2: one reconnect of everything N s after a cold start, per-second detail.

argv: <cut_at_s> <history: 1|0> [weight_per_min]
Prints per second (from cut-2 to cut+50): books SYNCED of 25, pool own weight in 60 s, refusals so
far, and the count of watched symbols whose gate is closed with NTC.MISSING_ORDER_BOOK.
"""

import sys
from collections import Counter

import simcore
from simcore import WATCH, S, Sim, run_async
from tests.unit.marketdata.candlekit import make_history_settings


async def scenario(cut_at: int, history: bool, per_min: int | None) -> tuple[Sim, list[str]]:
    sim = Sim(history=history)
    if history and per_min is not None:
        # same rig, other pace (only used to show the effect of the pace)
        raise SystemExit("pace override not supported in this script")
    lines: list[str] = []
    rig = sim.rig
    async with rig.hub:
        await sim.seconds(cut_at)
        sim.cut_all()
        for _ in range(80):
            await sim.second()
            elapsed = (rig.clock.monotonic_ns() - sim.t0) // S
            missing = 0
            for symbol in WATCH:
                verdict = rig.hub.view.verdict(symbol)
                if any(code.value.endswith("MISSING_ORDER_BOOK") for code in verdict.ntc_codes):
                    missing += 1
            refused = Counter(r[2] for r in sim.ledger if not r[4])
            lines.append(
                f"t={elapsed:3d}s synced={sim.books_synced():2d}/25 missing_book_ntc={missing:2d} "
                f"pool60={sim.budget.snapshot().own_in_window:4d} refused={dict(refused)}"
            )
    return sim, lines


def main() -> None:
    cut_at = int(sys.argv[1])
    history = sys.argv[2] == "1"
    sim, lines = run_async(scenario(cut_at, history, None))
    for line in lines:
        print(line)
    report = sim.report(f"cut@{cut_at} history={history}")
    for key in ("sliding_60s_peak", "refused_calls", "refused_by_read", "weight_by_kind"):
        print(key, report[key])


del simcore
main()
