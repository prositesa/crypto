from pathlib import Path

p = Path("src/trader_domain/order_book.py")
s = p.read_text(encoding="utf-8")
old = "   only 15.8 bps below and 14.7 bps above the touch, so a 25 bps depth band is censored there).\n"
new = "   only about 16 bps below and 14.6 bps above the touch, captures of 2026-10-10: 16.42 and 14.53\n   in the order book run, so a 25 bps depth band is censored there).\n"
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = """    frontier of the view: the book does not know that far, so the result is a lower bound (LIVE
    2026-10-10: a 1,000-level BTCUSDT snapshot covers 15.8 bps below and 14.7 bps above the touch,
    so a 25 bps band is censored there). The distance is measured from the touch of the side, not
    from the mid price; the two differ by half the spread.
"""
new = """    frontier of the view: the book does not know that far, so the result is a lower bound (LIVE
    2026-10-10: a 1,000-level BTCUSDT snapshot covers about 16 bps below and 14.6 bps above the
    touch, 16.42 and 14.53 in the order book run, so a 25 bps band is censored there). The
    distance is measured from the touch of the side, not from the mid price; the two differ by half
    the spread (MI-F09 says "depth within +/-{5,10,25} bps" without a reference point: Phase 4
    decides touch versus mid and amends MI-F09).
"""
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
