"""Probe of finding 1: a constant non-terminating Brier difference."""
import decimal
from tests.unit.brain.test_paired_eval import pair, label, evaluate, LEANS_UP, ABSTAIN, UP, FLAT, scored
for n, outcome in ((2, UP), (3, UP), (4, UP), (5, UP), (6, FLAT)):
    records = [r for i in range(n) for r in pair(i, LEANS_UP, ABSTAIN)]
    try:
        report = evaluate(records, [label(i, outcome) for i in range(n)])
        print(n, outcome, "OK", scored(report).brier)
    except decimal.InvalidOperation as exc:
        print(n, outcome, "CRASH", type(exc).__name__)
