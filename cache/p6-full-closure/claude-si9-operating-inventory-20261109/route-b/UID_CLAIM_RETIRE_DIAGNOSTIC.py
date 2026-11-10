from pathlib import Path

p = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1/docs/HANDOFF.md")
lines = p.read_text(encoding="utf-8").splitlines()
hits = [i for i, line in enumerate(lines) if line.startswith("ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: FINAL RouteB SOURCE freeze637")]
assert len(hits) == 1
lines[hits[0]] = "ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: CLAIM BEFORE SOURCEEDIT Root actualDIAG-SI9B-DELTA17-6377513F-ARM-A terminal60PASS1FAIL/CLEAN source637held; realLinuxchild6/file1PASS, no60replay. Single oldsame-shape refusal test has actualzeroeffects/correctguardrefusal but aggregate repeats ws-out/leaf from owned+O6joins. ExactSourcelease ONLY _si9b_retire sorted(set(existingaggregate)) +actualnativeASTpinupdate(asserts135held), testpayload/assert unchanged/allguardcalls-order held; samefixrule/ledger/inverse/static2 thenRootONLYfailed1. Historical637packet93d30d18/reviewc9b9/actualRED preserved, notfullGREEN. OwnSourcebranch release effective for this tinyrepair only; E11KITsoleowner/newU1configIDfix, UIDreadonlyKITreview resumes afterfreeze. No ownPG/native/router/useract. Driveractual modeled2pass/9mutants reused; allfullP6/actualRootACK/window/cleanup remainOPEN."
row = [i for i, line in enumerate(lines) if line.startswith("| P6 SI9 authenticated initialization and recovery |")]
assert len(row) == 1
lines[row[0]] = "| P6 SI9 authenticated initialization and recovery | Root coordinator; UID/uid_peer_causal_repair RouteB source-driver /win-naji; E11 KIT /Recon review | Actual637delta61:60PASS1FAIL/CLEAN; child6/file1PASS. CLAIM tinyretire aggregate sortedset+ASTpin only beforeedit; guards/order/testexact. Rootfailed1 next/no60replay. E11KITconfigIDfix soleowner; UIDreadonlyreview resumesafterfreeze. Historical637/93d30 retained; no fullREADY/window. |"
p.write_text("\n".join(lines) + "\n", encoding="utf-8")
