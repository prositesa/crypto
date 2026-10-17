from pathlib import Path

p = Path("tests/unit/domain/test_market_quality_aggregation.py")
s = p.read_text(encoding="utf-8")
old = '    "REST_RTT_SAMPLES",\n    "MAX_REST_HOSTS",\n'
new = ('    "REST_RTT_SAMPLES",\n    "VERDICT_PERIOD_MS",\n    "NEGATIVE_LAG_TOLERANCE_DIVISOR",\n'
       '    "NEGATIVE_LAG_MIN_TOLERANCE_MS",\n    "MAX_REST_HOSTS",\n')
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
