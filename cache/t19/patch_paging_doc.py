from pathlib import Path

p = Path("src/trader_domain/candles.py")
s = p.read_text(encoding="utf-8")
old = """earlier is the newest one the older page can hold, so the two never overlap. UNVERIFIED live
    (wire finding W3 of the chunk A review): no captured klines request carries ``endTime``; the
    live smoke of the ctl (task T16) must show that a page with an ``endTime`` of a past bar
    returns 499 bars ending at that bar.
    \"\"\""""
new = """earlier is the newest one the older page can hold, so the two never overlap. LIVE 2026-10-11
    (the review of task T8, both hosts, 1m only): BTCUSDT and BTCUSD_PERP with ``limit=499`` and an
    ``endTime`` equal to the close time of a past bar returned 499 bars ending exactly at that bar
    (no forming bar), and ``endTime = firstOpen - 1`` returned the previous 499 bars, contiguous
    with the first page. Other timeframes are UNVERIFIED (wire finding W8).
    \"\"\""""
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")

p = Path("src/trader/marketdata/history.py")
s = p.read_text(encoding="utf-8")
old = """UNVERIFIED live (wire finding W3 of the chunk A review): no captured klines request carries an
``endTime``, so that a page with ``endTime = first open - 1`` returns the 499 bars before it, and
that the 3m and 4h bars open at multiples of their length from the epoch (finding W8), are readings
of the documents. If they are wrong the run says so loudly: a page whose bars all fail the bucket
check is counted (``bars_rejected``, with samples) and fails its series."""
new = """LIVE 2026-10-11 (the review of task T8, 1m on both hosts): a page with ``endTime = first open - 1``
returns the 499 bars before it, contiguous with the page after it (wire finding W3, verified).
UNVERIFIED live (finding W8): that the 3m and 4h bars open at multiples of their length from the
epoch is a reading of the documents. If it is wrong the run says so loudly: a page whose bars all
fail the bucket check is counted (``bars_rejected``, with samples) and fails its series."""
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
