"""Put the review copy first on sys.path (scripts run with python -I -X utf8)."""

import sys

WORK = "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/work"
for p in (WORK + "/src", WORK, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv"):
    if p not in sys.path:
        sys.path.insert(0, p)
