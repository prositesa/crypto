"""The three T12 rows whose text no longer exists, re-expressed for the finished code."""

import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
from spec_t12 import TESTS  # noqa: E402

TIMEOUT = 900
MUTANTS = [
    ("S3' unwanted request still sent", "src/trader/marketdata/snapshots.py",
     "            if not wanted(request):\n                return False\n", "", TESTS),
    ("I1' sink only for real-time rows", "src/trader/marketdata/ingest.py",
     "        sink = self._book_top_sink\n        if sink is not None:\n            self._call_sink(\n                SINK_KIND_BOOK_TOP",
     "        sink = self._book_top_sink\n        if sink is not None and not throttled:\n            self._call_sink(\n                SINK_KIND_BOOK_TOP", TESTS),
    ("I4' supervisor drops the book top sink", "src/trader/marketdata/supervisor.py",
     "                parts.depth_sink,\n                parts.book_top_sink,\n                parts.sink_failure,",
     "                parts.depth_sink,\n                None,\n                parts.sink_failure,", TESTS),
]
