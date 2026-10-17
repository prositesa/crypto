p = "PLAN.md"
s = open(p, encoding="utf-8").read()
reps = [
("تتأخر ضغطة GO LIVE بنحو 21-31 ساعة عمل إضافية",
 "تتأخر ضغطة GO LIVE بنحو 21-32 ساعة عمل إضافية"),
("| Q-KR2 | Collateral in the Kraken derivatives wallet | USDT, like the other exchanges (0 % conversion fee; a 0.5 % haircut, about 1 USD of margin on 200). Option: USD, which he converts himself once (no haircut and no USDT exposure on that account). Never other coins |",
 "| Q-KR2 | Collateral in the Kraken derivatives wallet | USDT, like the other exchanges (0 % conversion fee; the haircut is read live from collateralValue: 0.5 % is unverified (U-KR-8), and Kraken's Unified Wallet FAQ lists USDT at 2 %; about 1-4 USD of margin on 200). Option: USD, which he converts himself once (no haircut and no USDT exposure on that account). Never other coins, USDC included |"),
("| Q-KR8 | The two-leg adverse-widening limit | 1 % (class H). The cascade arm is tested within it; widening it is his decision |",
 "| Q-KR8 | The two-leg adverse-widening OUTER BOUND (his number; each two-leg strategy picks its own exit inside it after the Lab proves it, readme :171) | 5 % (class H, editable from the safe-box page). Each two-leg lineage starts at 1 % and may move only inside 0.5-5 %. Note: at a 1 % exit the 2025-10-10 replay stops about half the cascade trades (mean −159..+120 bps instead of +368 held); the held winners first moved up to 10,800 bps against the position, past the leg stops, so no exit width restores the held result. No answer needed unless he wants a different bound |"),
("| Q-KR10 | Start recording now: all Kraken trades and liquidations, Kraken tickers every 60 s, other venues' funding every 5 min, and the four-venue top of book for 13 coins (about 20-30 GB a day of internet traffic, 0.3-0.5 GB a day of disk, 90-day prune) | Yes. If his internet plan has a data cap: the top of book for 6 coins only |",
 "| Q-KR10 | DECIDED (readme :153 his line is 300 Mbit/s with no monthly cap; :169 record everything; :174 Kraken recorder streams and history archive). Recording runs now: all Kraken trades and liquidations, Kraken tickers every 60 s, other venues' funding every 5 min, and the four-venue top of book for 13 coins (about 20-60 GB a day of internet traffic, 0.3-0.5 GB a day of disk, kept under the 10 % reserve rule of readme :169, no age prune) | Yes, 13 coins (no question) |"),
("| Q-KR11 | The Kraken history archive (about 8-11 GB, about 2 days to fetch, then about 6 min a day), for personal research only, the same class of terms risk he accepted for Bybit | Yes |",
 "| Q-KR11 | DECIDED (readme :174 \"history archive with automatic updates\"). The Kraken history archive (about 8-11 GB, about 3 days to fetch, then about 6-12 min a day), for personal research only, the same class of terms risk he accepted for Bybit | Yes (no question) |"),
("| Q-KR15 | Kraken's own notices | Instrument-list changes always (keyless); Kraken's maintenance notifications after the key is connected |",
 "| Q-KR15 | DECIDED (readme :163 one announcements reader for every exchange; :174). Kraken's own notices | Instrument-list changes always (keyless); Kraken's maintenance notifications after the key is connected; before connect, maintenance shows only as VENUE_DOWN (KC27) |"),
("| Q-KR16 | If only Kraken is late at GO LIVE time | Wait for all four (his decision to launch together). Alternative he may choose: launch three, and Kraken joins by itself when its checks pass |",
 "| Q-KR16 | If only Kraken is late at GO LIVE time | Wait for all four (his decision to launch together). Alternative he may choose: launch three, and Kraken joins by itself when its checks pass. Shown to him in Arabic (section 1 item 11 (هـ)), with the added delay (section 1 item 1) |\n| Q-KR17 | Pause new entries on all four venues while USDT/USD is off by 3 % or more? | No. Each exchange stops alone (P4 AMENDMENT 7, readme :168), and a pause would not protect the USDT balance: the loss of USDT value happens whether the bot trades or not. The 2 % e-mail tells him to act (convert or withdraw, or choose USD collateral on Kraken, Q-KR2) |"),
]
for a, b in reps:
    assert s.count(a) == 1, a[:70]
    s = s.replace(a, b)
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok", len(reps))
