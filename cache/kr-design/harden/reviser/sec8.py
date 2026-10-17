import sys
p = "PLAN.md"
s = open(p, encoding="utf-8").read()
reps = [
("| Safe box | HMAC-SHA512 sign 3.3 / 5.9 µs p50 / p99 on the laptop (SAFE BOX E22), at most about 40 µs on the router | LIVE laptop × 5-6.3 |",
 "| Safe box | HMAC-SHA512 sign 3.3 / 5.9 µs p50 / p99 on the laptop (SAFE BOX E22), at most about 40 µs on the router. The guard's own Kraken reads add the instruments list (about 818 kB) hourly, about 20 MB a day, and the PF_USDTUSD read every 60 s | LIVE laptop × 5-6.3; LIVE sizes |"),
("| Kraken private budget | product at most 250 cost per 10 s; recon polls about 8 cost a minute; account-log at most 10 per 10 min | DOC costs |",
 "| Kraken private budget | product at most 250 cost per 10 s; recon polls about 8 cost a minute (fills without lastFillTime, cost 2); the guard's margin view at most 2 cost per 15 s; history pool: account-log with count ≤ 25 (cost 1) at most 10 per 10 min, all history reads capped at 50 tokens per 10 min | DOC costs (ratelimits guide) |"),
("| XV tops (RC-KR4) | stored 0.3-0.5 GB a day gzip, 90-day prune (about 30-45 GB); CPU about 0.1-0.2 core; INBOUND about 20-30 GB a day | ESTIMATE from LIVE 194 KB/s for two Kraken books |",
 "| XV tops (RC-KR4) | stored 0.3-0.5 GB a day gzip, no age prune (about 110-180 GB a year; the 1 s summaries about 15-25 GB a year); CPU about 0.25-0.4 core quiet, about 0.85-1.1 core in a cascade, spread over four processes (at most about 0.6 core in the kraken one); INBOUND about 20-60 GB a day, at most about 6 Mbit/s on average against his 300 Mbit/s line with no monthly cap | ESTIMATE from LIVE 194 KB/s for two Kraken books, LIVE per-stream rates and P10 AMENDMENT 1 per-message cost |"),
("| Archive (RC-KR2) | first fetch about 365k calls (about 51 h at 2 req/s, over 2-3 days), about 8-11 GB; daily about 740 calls (about 6 min), about 25-35 MB | COMPUTED or ESTIMATE |",
 "| Archive (RC-KR2) | first fetch about 365k calls (about 63 h at 1 req/s for the first 24 h then 2 req/s; about 101 h if it stays at 1 req/s), about 8-11 GB, funding first; daily about 740 calls (about 6-12 min), about 25-35 MB stored plus about 0.2 GB of raw funding download | COMPUTED or ESTIMATE |"),
("| Disk total | about 0.5 GB a day new tape plus about 11 GB once; NVMe 869 GB free; the 10 % reserve rule of readme :169 is untouched | ESTIMATE |",
 "| Disk total | about 0.45-0.7 GB a day new Kraken and XV tape (RC-KR3 0.14-0.17 + RC-KR4 0.3-0.5, plus the 1 s summaries), about 165-245 GB a year, plus about 11 GB once. With the Binance and MV tape (P10 :2329, MV :1993) about 1.25-2.1 GB a day in all, so the 10 % reserve is reached in about 1-1.7 years; the storage governor (readme :169) then recompresses first and drops only the oldest summarised raw days. Free space: 869 GB on 2026-10-15 13:07, before about 170 GB of archives landed (about 700 GB, ESTIMATE); LA-KR7 records a df reading. Until the governor exists, every writer runs the interim reserve guard (6.4) | ESTIMATE |"),
("| Agent time | 26 tasks plus 6 adversaries, the verifier and the fix round: about 25-35 h. On the main tree: KR0 and KR1 now (about 2 h); KR12, KR15, KR18, KR19, KR21, KR23 and KR24 on the critical path (about 6-8 h). The rest runs in the parallel lane | ESTIMATE at 45-60 min per task |",
 "| Agent time | 26 KR tasks, HX-KR1..6, MV-V-KR and the fix round: about 27-40 h in all. On the main tree, which is the GO LIVE path under ROADMAP section 3's one-tree, one-gate rule (ROADMAP :381): 19 KR tasks (KR0, 1, 4, 7, 9-13, 15-24), about 15-23 h at the ROADMAP section 5 pace (S 35-50, M 45-65, L 70-110 min); KR25 after BR-B8, 0.6-0.8 h; HX-KR1..6 (M each), 4.5-6.5 h; MV-V-KR, 1-1.5 h; the fix round. That is about 21-32 h, plus +40-80 s per gate leg on every later task. In the worktree lanes: KR2, KR6, KR8, KR14 (parallel, new files) and KR3, KR5 (the MV worktrees), about 5.5-8 h, plus gate contention per ROADMAP :415 | ESTIMATE at the ROADMAP pace |"),
("- Because Kraken launches together with the others, GO LIVE now waits for the Kraken lane too. Its tasks mirror the Bybit and OKX ones, so most of them can run beside them.",
 "- Because Kraken launches with the others, GO LIVE waits for the Kraken main-tree tasks: about 21-32 h added to the ROADMAP queue, about 2-4 calendar days at the ROADMAP's 12-16 productive hours a day and usage pauses (ROADMAP :471-491). Only the worktree-lane tasks run beside it. Section 1 item 1 tells him this, and Q-KR16 records the alternative."),
]
for a, b in reps:
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b)
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok", len(reps))
