p = "PLAN.md"
s = open(p, encoding="utf-8").read()
reps = [
("| :164 | full available balance | 4.4 (availableMargin) |",
 "| :164 | full available balance | 4.4 (marginEquity − initialMarginWithOrders, equal to availableMargin while no order rests) |"),
("  - Rate-limit scope (key, account or IP) is U-KR-11. The governor assumes per-IP and counts every signed Kraken call from the relay IP.",
 "  - Rate-limit scope (key, account or IP) is U-KR-11. The governor assumes per-IP and counts every signed Kraken call from the relay IP. Public endpoints have no cost (DOC ratelimits), but while trader-vps also leaves through the relay its keyless traffic shares that IP with Cloudflare (the shared-IP entry hold of 4.8)."),
]
for a, b in reps:
    assert s.count(a) == 1, a[:70]
    s = s.replace(a, b)
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
