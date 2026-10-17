"""Survivors of the T4/T12 tables, re-run against the WHOLE marketdata unit directory, the
T18 replay suite and the domain order-book tests."""

import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import spec_t12  # noqa: E402
import spec_t4  # noqa: E402

TIMEOUT = 1200
WIDE = ["tests/unit/marketdata", "tests/integration/marketdata", "tests/unit/domain/test_order_book.py",
        "tests/unit/domain/test_order_book_hardening.py"]
WANT = ("N03", "N23", "B08", "B10", "X01")
MUTANTS = [(label, path, old, new, WIDE) for label, path, old, new, _ in spec_t4.MUTANTS + spec_t12.MUTANTS
           if label.startswith(WANT)]
