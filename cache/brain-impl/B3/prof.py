import cProfile, pstats, sys
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src"); sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain")
from decimal import Decimal
from tests.unit.brain.score_builders import T0, hours
from trader_domain.brain_targets import MIN_TARGET_BARS, HOUR_MS, frozen_targets_of
closes = [Decimal(1000 + (i * 37) % 61 - (i * 11) % 23) for i in range(MIN_TARGET_BARS + 8)]
END = T0 + 300 * HOUR_MS
bars = hours(closes, end_ms=END)
pr = cProfile.Profile(); pr.enable()
for _ in range(100): frozen_targets_of(bars, END)
pr.disable(); pstats.Stats(pr).sort_stats("cumulative").print_stats(14)
