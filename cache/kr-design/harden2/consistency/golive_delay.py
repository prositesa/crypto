"""Re-total the Kraken GO LIVE delay with the ROADMAP's own rules (read-only arithmetic)."""
S, M, L = (35, 50), (45, 65), (70, 110)          # ROADMAP :454-457, minutes
main = {"S": 4, "M": 11, "L": 4}                 # KR4,11,13,24 / KR0,1,7,10,12,17-21,23 / KR9,15,16,22
lo = main["S"]*S[0] + main["M"]*M[0] + main["L"]*L[0]
hi = main["S"]*S[1] + main["M"]*M[1] + main["L"]*L[1]
kr25 = (36, 48); hx = (6*M[0], 6*M[1]); ver = (60, 90)
plan_lo, plan_hi = (lo + kr25[0] + hx[0] + ver[0]) / 60, (hi + kr25[1] + hx[1] + ver[1]) / 60
print("plan's own total: %.1f-%.1f h" % (plan_lo, plan_hi))
muts = 189                                        # listed K*, X, FK, KB mutations (counted in PLAN.md)
hx6 = (muts * 2 * 1.0) / 60                       # HX-KR6 runs every list twice, ~1 min a run (ROADMAP :413)
hx6_extra = (hx6 - M[1]/60, hx6 - M[0]/60)        # replaces one M
fix = (M[0]/60, 3.5)                              # ROADMAP BT-BHfix M*; L5 fix round 3.5 h (ROADMAP :62, :492)
kr35 = (0, 2*S[1]/60)                             # KR3, KR5 fall to main if the MV worktree is gone
legs = (100*2*40/3600, 100*3*80/3600)             # +40-80 s per gate run, ~100 later tasks x 2-3 runs (section 8)
growth = (1.10, 1.20)                             # ROADMAP :463 leg growth after the port
lo2 = (plan_lo + hx6_extra[0] + fix[0] + kr35[0]) * growth[0] + legs[0]
hi2 = (plan_hi + hx6_extra[1] + fix[1] + kr35[1]) * growth[1] + legs[1]
print("HX-KR6 alone: %.1f h of mutation runs (plan counts it as one M)" % hx6)
print("re-totalled: %.0f-%.0f h" % (lo2, hi2))
for hpd in (16, 12, 8):
    print("  at %d productive h/day: %.1f-%.1f days" % (hpd, lo2/hpd, hi2/hpd))
